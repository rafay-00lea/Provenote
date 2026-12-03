"""
API & Integration tests for M9 Knowledge Gap Identification (FR-085..FR-088, AT-18).
"""
import uuid
from datetime import datetime, timezone
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete as sa_delete, inspect, text, update as sa_update
from sqlmodel import Session, create_engine, select

from app.core.config import settings
from app.models.decision import AuditEvent, DecisionRecord
from app.models.gap import GapReview, KnowledgeGap
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewFlag
from app.models.task import Task
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_at18_incomplete_decision_broken_link_scan_idempotence_and_accept_task_note(
    client: TestClient, test_user: User, session: Session
):
    """SRS AT-18: decision without evidence + unresolved [[link]] -> scan lists both ->
    accept creates task linked to gap & accept note creates linked stub note; scans idempotent."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Seed incomplete decision (no evidence, no review_date)
    dec = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Adopt Event Bus",
            "decision_question": "Kafka or RabbitMQ?",
            "selected_outcome": "Kafka",
            "rationale": "High throughput",
        },
        headers=headers,
    ).json()

    # Decision completeness endpoint checks missing elements (FR-085)
    comp = client.get(
        f"/api/workspaces/{ws.id}/decisions/{dec['id']}/completeness", headers=headers
    )
    assert comp.status_code == 200
    assert comp.json()["is_complete"] is False
    assert "missing evidence" in comp.json()["missing_elements"]
    assert "missing review date" in comp.json()["missing_elements"]

    # Seed note with broken [[Dead Letter Policy]] link
    client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Messaging Overview",
            "content": "Failures route per [[Dead Letter Policy]].",
        },
        headers=headers,
    )

    # Explicit POST /gaps/scan (not run on note save)
    assert client.get(f"/api/workspaces/{ws.id}/gaps", headers=headers).json() == []

    scan1 = client.post(f"/api/workspaces/{ws.id}/gaps/scan", headers=headers)
    assert scan1.status_code == 200
    s1_data = scan1.json()
    assert s1_data["new_gaps"] == 2
    kinds = {g["kind"]: g for g in s1_data["gaps"]}
    assert "incomplete_decision" in kinds
    assert "broken_link" in kinds
    assert "missing evidence" in kinds["incomplete_decision"]["explanation"]

    # Re-running scan is strictly idempotent (0 new gaps)
    scan2 = client.post(f"/api/workspaces/{ws.id}/gaps/scan", headers=headers).json()
    assert scan2["new_gaps"] == 0
    assert len(scan2["gaps"]) == 2

    # Accept incomplete_decision creating a Task via M11 source_type='gap'
    gap_dec = kinds["incomplete_decision"]
    acc_task = client.post(
        f"/api/workspaces/{ws.id}/gaps/{gap_dec['id']}/review",
        json={
            "action": "accept",
            "create": "task",
            "rationale": "Assign team to attach benchmarks",
        },
        headers=headers,
    )
    assert acc_task.status_code == 200
    acc_t_data = acc_task.json()
    assert acc_t_data["status"] == "accepted"
    assert acc_t_data["created_task_id"] is not None

    task_obj = session.get(Task, uuid.UUID(acc_t_data["created_task_id"]))
    assert task_obj is not None
    assert task_obj.source_type == "gap"
    assert str(task_obj.source_id) == gap_dec["id"]

    # Accept broken_link creating a stub Note linked to the gap
    gap_link = kinds["broken_link"]
    acc_note = client.post(
        f"/api/workspaces/{ws.id}/gaps/{gap_link['id']}/review",
        json={
            "action": "accept",
            "create": "note",
            "rationale": "Create defining note for Dead Letter Policy",
        },
        headers=headers,
    )
    assert acc_note.status_code == 200
    acc_n_data = acc_note.json()
    assert acc_n_data["status"] == "accepted"
    assert acc_n_data["created_note_id"] is not None
    note_obj = session.get(KnowledgeItem, uuid.UUID(acc_n_data["created_note_id"]))
    assert note_obj is not None
    assert "Dead Letter Policy" in note_obj.title
    assert gap_link["id"] in note_obj.source_references

    # Audit events logged for reviews
    assert session.exec(
        select(AuditEvent).where(AuditEvent.action == "gap_accept")
    ).first() is not None


def test_undefined_concept_sparse_topic_open_questions_auto_close_and_reviews(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Seed sparse target note ("Sharding Guide") with 1 tag and 2 incoming wiki links
    target_note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Sharding Guide", "content": "Hash partition keys.", "tags": ["partitioning"]},
        headers=headers,
    ).json()

    # Seed 2 notes mentioning undefined concept "Consistent Hashing" & linking [[Sharding Guide]] + open questions
    q_note_1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Storage Design Part 1",
            "content": (
                "See [[Sharding Guide]] and use Consistent Hashing.\n"
                "What shard count should we start with?\n"
            ),
            "tags": ["storage"],
        },
        headers=headers,
    ).json()

    q_note_2 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Storage Design Part 2",
            "content": (
                "Also refer to [[Sharding Guide]] for Consistent Hashing behavior.\n"
                "TODO research cross-region replication lag\n"
            ),
            "tags": ["storage"],
        },
        headers=headers,
    ).json()

    scan = client.post(f"/api/workspaces/{ws.id}/gaps/scan", headers=headers).json()
    kinds_present = {g["kind"] for g in scan["gaps"]}
    assert "undefined_concept" in kinds_present
    assert "sparse_topic" in kinds_present
    assert "open_question" in kinds_present

    # Empty rationale rejected
    some_gap = next(g for g in scan["gaps"] if g["kind"] != "open_question")
    assert (
        client.post(
            f"/api/workspaces/{ws.id}/gaps/{some_gap['id']}/review",
            json={"action": "dismiss", "rationale": "   "},
            headers=headers,
        ).status_code
        == 422
    )

    # Defer and dismiss actions
    assert (
        client.post(
            f"/api/workspaces/{ws.id}/gaps/{some_gap['id']}/review",
            json={"action": "defer", "rationale": "Revisit next sprint"},
            headers=headers,
        ).json()["status"]
        == "deferred"
    )

    # Auto-close test A: editing q_note_1 so the question is removed auto-closes it on re-scan
    client.put(
        f"/api/workspaces/{ws.id}/knowledge/{q_note_1['id']}",
        json={
            "title": q_note_1["title"],
            "content": "See [[Sharding Guide]] and use Consistent Hashing.\nStart with 16 shards.\n",
            "tags": ["storage"],
        },
        headers=headers,
    )

    # Auto-close test B: newer note linking [[Storage Design Part 2]] answers its open question
    client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Replication Benchmarks",
            "content": "Answers [[Storage Design Part 2]]: average lag is 45ms.",
        },
        headers=headers,
    )

    rescan = client.post(f"/api/workspaces/{ws.id}/gaps/scan", headers=headers).json()
    assert rescan["auto_closed_questions"] == 2
    open_qs = client.get(
        f"/api/workspaces/{ws.id}/gaps",
        params={"kind": "open_question", "status": "open"},
        headers=headers,
    ).json()
    assert open_qs == []


def test_gaps_authorization_cross_workspace_and_placeholder(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws_a = _get_user_workspace(session, test_user)
    ws_b = _get_user_workspace(session, second_user)
    headers_a = make_auth_headers(test_user)
    headers_b = make_auth_headers(second_user)

    client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "Secret Gap Note", "content": "See [[Unresolved Secret]]."},
        headers=headers_a,
    )
    client.post(f"/api/workspaces/{ws_a.id}/gaps/scan", headers=headers_a)
    gap_id = client.get(f"/api/workspaces/{ws_a.id}/gaps", headers=headers_a).json()[0]["id"]

    # Non-member/outsider denied
    assert client.get(f"/api/workspaces/{ws_a.id}/gaps", headers=headers_b).status_code == 403
    assert client.post(f"/api/workspaces/{ws_a.id}/gaps/scan", headers=headers_b).status_code == 403
    assert (
        client.post(
            f"/api/workspaces/{ws_b.id}/gaps/{gap_id}/review",
            json={"action": "dismiss", "rationale": "Cross WS attempt"},
            headers=headers_b,
        ).status_code
        == 404
    )

    # Viewer can read, cannot scan or review
    client.post(
        f"/api/workspaces/{ws_a.id}/members",
        json={"email": second_user.email, "role": WorkspaceRole.VIEWER.value},
        headers=headers_a,
    )
    assert client.get(f"/api/workspaces/{ws_a.id}/gaps", headers=headers_b).status_code == 200
    assert client.post(f"/api/workspaces/{ws_a.id}/gaps/scan", headers=headers_b).status_code == 403
    assert (
        client.post(
            f"/api/workspaces/{ws_a.id}/gaps/{gap_id}/review",
            json={"action": "dismiss", "rationale": "Viewer denied"},
            headers=headers_b,
        ).status_code
        == 403
    )

    # Unreadable evidence placeholder hides confidential titles
    restricted_gap = KnowledgeGap(
        workspace_id=ws_a.id,
        kind="broken_link",
        subject_type="note",
        subject_id=uuid.uuid4(),
        normalized_text="secret",
        title="Secret Gap Title",
        explanation="TOP_SECRET_EXPLANATION",
        suggested_action="Do something",
        evidence_json=f'[{{"entity_type": "note", "entity_id": "{uuid.uuid4()}", "title": "Foreign Secret Note"}}]',
    )
    session.add(restricted_gap)
    session.commit()

    listed = client.get(f"/api/workspaces/{ws_a.id}/gaps", headers=headers_a).json()
    masked = next(g for g in listed if g["id"] == str(restricted_gap.id))
    assert masked["subject_readable"] is False
    assert masked["title"] == "[Restricted gap]"
    assert "TOP_SECRET_EXPLANATION" not in masked["explanation"]
    assert masked["evidence"][0]["title"] == "[Restricted source]"


def test_gap_review_append_only_and_m9_migration_sqlite(
    session: Session, test_user: User, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    ws = _get_user_workspace(session, test_user)
    g = KnowledgeGap(
        workspace_id=ws.id,
        kind="open_question",
        subject_type="note",
        subject_id=uuid.uuid4(),
        normalized_text="q?",
        title="Question?",
        explanation="E",
        suggested_action="A",
    )
    session.add(g)
    session.flush()
    rev = GapReview(
        gap_id=g.id,
        workspace_id=ws.id,
        actor_id=test_user.id,
        action="dismiss",
        rationale="Not relevant",
    )
    session.add(rev)
    session.commit()

    rev.rationale = "tampered"
    session.add(rev)
    with pytest.raises(RuntimeError, match="append-only"):
        session.flush()
    session.rollback()

    with pytest.raises(RuntimeError, match="append-only"):
        session.exec(sa_delete(GapReview).where(GapReview.id == rev.id))
    session.rollback()

    with pytest.raises(RuntimeError, match="append-only"):
        session.exec(sa_update(GapReview).where(GapReview.id == rev.id).values(rationale="x"))
    session.rollback()

    # M9 Alembic migration upgrade & downgrade on SQLite
    db_path = tmp_path / "m9_mig.db"
    db_url = f"sqlite:///{db_path}"
    backend_dir = Path(__file__).resolve().parent.parent
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)

    cfg = Config()
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    eng = create_engine(db_url)
    with eng.begin() as conn:
        for tbl in ("user", "workspace", "knowledge_item", "task"):
            conn.execute(text(f'CREATE TABLE "{tbl}" (id CHAR(32) PRIMARY KEY)'))

    command.stamp(cfg, "c3d4e5f6a7b8")
    command.upgrade(cfg, "head")
    assert {"knowledge_gap", "gap_review"}.issubset(set(inspect(eng).get_table_names()))

    command.downgrade(cfg, "c3d4e5f6a7b8")
    assert not ({"knowledge_gap", "gap_review"} & set(inspect(eng).get_table_names()))
    eng.dispose()
