"""
API & Integration tests for M8 Contradiction Detection (FR-078..FR-084, AT-17).
"""
import uuid
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete as sa_delete, inspect, text, update as sa_update
from sqlmodel import Session, create_engine, select

from app.core.config import settings
from app.models.contradiction import (
    ContradictionCandidate,
    ContradictionReview,
)
from app.models.decision import AuditEvent
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewActionLog, ReviewFlag
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceRole
from app.services.ai_service import MockAIProvider, get_ai_provider, set_ai_provider
from app.services.contradiction_service import ContradictionService
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_at17_scan_confirm_dismiss_memory_and_sources_unchanged(
    client: TestClient, test_user: User, session: Session
):
    """SRS AT-17: seeded contradictory pair -> confirm & dismiss -> sources unchanged,
    confirmed creates ReviewFlag+AuditEvent, dismissed not re-raised until source changes."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Disable AI to test deterministic rule creation deterministically
    old_provider_setting = settings.AI_PROVIDER
    settings.AI_PROVIDER = "disabled"
    try:
        n1 = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={
                "title": "Cache Architecture Policy",
                "content": "Always use Redis caching for API gateway responses.\nBudget: 5000 USD",
                "tags": ["cache"],
            },
            headers=headers,
        ).json()

        # Saving n2 triggers post-save hook automatically!
        n2 = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={
                "title": "Cache Security Policy",
                "content": "Do not use Redis caching for gateway responses due to PII.",
                "tags": ["cache"],
            },
            headers=headers,
        ).json()

        n3 = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={
                "title": "Cache Budget Estimate",
                "content": "Budget: 9000 USD for distributed caching.",
                "tags": ["cache"],
            },
            headers=headers,
        ).json()

        # On-demand scan returns existing suggested candidates cleanly
        scan_res = client.post(f"/api/workspaces/{ws.id}/contradictions/scan", headers=headers)
        assert scan_res.status_code == 200

        cands = client.get(f"/api/workspaces/{ws.id}/contradictions", headers=headers).json()
        assert len(cands) >= 2
        assert all(c["is_suggestion"] is True and c["suggestion_label"] == "suggestion" for c in cands)
        assert all(c["explanation"] and c["type"] and c["confidence"] for c in cands)

        # Pick polarity candidate (between n1 and n2) to confirm, and numeric candidate to dismiss
        c_confirm = next(c for c in cands if c["type"] == "direct")
        c_dismiss = next(c for c in cands if c["type"] == "numeric")

        # Rationale required (empty whitespace -> 422)
        assert (
            client.post(
                f"/api/workspaces/{ws.id}/contradictions/{c_confirm['id']}/review",
                json={"action": "confirm", "rationale": "   "},
                headers=headers,
            ).status_code
            == 422
        )

        # Confirm -> creates ReviewFlag (contradicts) + ReviewActionLog + ContradictionReview + AuditEvent
        r_conf = client.post(
            f"/api/workspaces/{ws.id}/contradictions/{c_confirm['id']}/review",
            json={"action": "confirm", "rationale": "Verified conflict between gateway and security notes"},
            headers=headers,
        )
        assert r_conf.status_code == 200
        conf_data = r_conf.json()
        assert conf_data["status"] == "confirmed"
        assert conf_data["review_flag_id"] is not None
        assert len(conf_data["reviews"]) == 1

        flag = session.get(ReviewFlag, uuid.UUID(conf_data["review_flag_id"]))
        assert flag is not None
        assert "contradicts" in flag.reason
        assert flag.status == "confirmed"
        assert session.exec(select(ReviewActionLog).where(ReviewActionLog.flag_id == flag.id)).first() is not None
        assert session.exec(
            select(AuditEvent).where(
                AuditEvent.target_id == uuid.UUID(c_confirm["id"]),
                AuditEvent.action == "contradiction_confirm",
            )
        ).first() is not None

        # Dismiss the numeric candidate
        r_dis = client.post(
            f"/api/workspaces/{ws.id}/contradictions/{c_dismiss['id']}/review",
            json={"action": "dismiss", "rationale": "5000 USD vs 9000 USD belong to different quarters"},
            headers=headers,
        )
        assert r_dis.status_code == 200
        assert r_dis.json()["status"] == "dismissed"

        # Neither source note was automatically modified or archived
        for nid in (n1["id"], n2["id"], n3["id"]):
            rec = session.get(KnowledgeItem, uuid.UUID(nid))
            assert rec.superseded_by_id is None
            assert rec.is_archived is False

        # Re-scanning unchanged workspace MUST NOT re-raise dismissed pair!
        rescan = client.post(f"/api/workspaces/{ws.id}/contradictions/scan", headers=headers).json()
        assert all(c["id"] != c_dismiss["id"] for c in rescan["candidates"])
        suggested_only = client.get(
            f"/api/workspaces/{ws.id}/contradictions",
            params={"status": "suggested"},
            headers=headers,
        ).json()
        assert suggested_only == []

        # Edit n3 -> version 2 -> dismissed pair now re-raises for new version!
        client.put(
            f"/api/workspaces/{ws.id}/knowledge/{n3['id']}",
            json={
                "title": "Cache Budget Estimate",
                "content": "Budget: 9500 USD for distributed caching.",
                "tags": ["cache"],
            },
            headers=headers,
        )
        suggested_after_edit = client.get(
            f"/api/workspaces/{ws.id}/contradictions",
            params={"status": "suggested"},
            headers=headers,
        ).json()
        assert any(c["type"] == "numeric" for c in suggested_after_edit)
    finally:
        settings.AI_PROVIDER = old_provider_setting


def test_resolve_with_and_without_supersession_and_defer(
    client: TestClient, test_user: User, session: Session, monkeypatch: pytest.MonkeyPatch
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)
    monkeypatch.setattr(settings, "AI_PROVIDER", "disabled")

    n_old = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Old Auth Spec",
            "content": "Always allow legacy cookies on API endpoints.",
            "tags": ["auth"],
        },
        headers=headers,
    ).json()
    n_new = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "New Auth Spec",
            "content": "Never allow legacy cookies on API endpoints.",
            "tags": ["auth"],
        },
        headers=headers,
    ).json()

    cand = client.get(
        f"/api/workspaces/{ws.id}/contradictions", params={"status": "suggested"}, headers=headers
    ).json()[0]

    # Defer keeps both sources untouched
    r_def = client.post(
        f"/api/workspaces/{ws.id}/contradictions/{cand['id']}/review",
        json={"action": "defer", "rationale": "Wait for security sign-off"},
        headers=headers,
    )
    assert r_def.status_code == 200
    assert r_def.json()["status"] == "deferred"

    # Resolve WITH explicit user-chosen supersession -> marks n_old superseded_by_id = n_new.id
    r_res = client.post(
        f"/api/workspaces/{ws.id}/contradictions/{cand['id']}/review",
        json={
            "action": "resolve",
            "rationale": "New Auth Spec supersedes Old Auth Spec",
            "supersede_source_id": n_old["id"],
        },
        headers=headers,
    )
    assert r_res.status_code == 200
    assert r_res.json()["status"] == "resolved"
    assert r_res.json()["supersede_note_id"] == n_old["id"]

    old_orm = session.get(KnowledgeItem, uuid.UUID(n_old["id"]))
    assert str(old_orm.superseded_by_id) == n_new["id"]


def test_ai_policy_mock_vs_disabled_and_save_hook_resilience(
    client: TestClient, test_user: User, session: Session, monkeypatch: pytest.MonkeyPatch
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    original = get_ai_provider()
    mock = MockAIProvider()
    set_ai_provider(mock)
    try:
        # 1. Policy OFF -> AI provider never called even on scan
        monkeypatch.setattr(settings, "AI_PROVIDER", "disabled")
        a = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={"title": "Queue Worker Policy", "content": "Enable batch workers.", "tags": ["queue"]},
            headers=headers,
        ).json()
        b = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={"title": "Queue Worker Limits", "content": "Disable batch workers under load.", "tags": ["queue"]},
            headers=headers,
        ).json()
        assert len(mock.recorded_calls) == 0
        c_rule = client.get(f"/api/workspaces/{ws.id}/contradictions", headers=headers).json()[0]
        assert c_rule["method"] == "rule"

        # 2. Policy ON with mock -> sends ONLY two excerpts; no-rule AI candidate forced to confidence='low'
        monkeypatch.setattr(settings, "AI_PROVIDER", "mock")
        mock.reset()
        mock.fixed_contradiction_result = {
            "contradicts": True,
            "confidence": "high",  # should be downgraded to 'low' when no rule evidence exists!
            "explanation": "Semantic tension noted by mock AI.",
        }
        c_note_1 = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={"title": "Deployment Target One", "content": "Deploy services on regional clusters.", "tags": ["deploy"]},
            headers=headers,
        ).json()
        c_note_2 = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={"title": "Deployment Target Two", "content": "Prefer single global cluster for services.", "tags": ["deploy"]},
            headers=headers,
        ).json()
        assert len(mock.recorded_calls) >= 1
        call = mock.recorded_calls[-1]
        assert set(call.keys()) == {"mode", "statement_a", "statement_b"}
        ai_cands = [
            c for c in client.get(f"/api/workspaces/{ws.id}/contradictions", headers=headers).json()
            if c["method"] == "ai"
        ]
        assert len(ai_cands) == 1
        assert ai_cands[0]["confidence"] == "low"

        # 3. Post-save hook resilience: if ContradictionService raises, note save STILL returns 201!
        def boom(*args, **kwargs):
            raise RuntimeError("Detector crashed unexpectedly")

        monkeypatch.setattr(ContradictionService, "scan_workspace", boom)
        res_safe = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={"title": "Must Still Save", "content": "Note save cannot break."},
            headers=headers,
        )
        assert res_safe.status_code == 201
    finally:
        set_ai_provider(original)


def test_authorization_cross_workspace_and_non_disclosing_placeholder(
    client: TestClient, test_user: User, second_user: User, session: Session, monkeypatch: pytest.MonkeyPatch
):
    ws_a = _get_user_workspace(session, test_user)
    ws_b = _get_user_workspace(session, second_user)
    headers_a = make_auth_headers(test_user)
    headers_b = make_auth_headers(second_user)
    monkeypatch.setattr(settings, "AI_PROVIDER", "disabled")

    client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "A1", "content": "Always encrypt logs.", "tags": ["sec"]},
        headers=headers_a,
    )
    client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "A2", "content": "Never encrypt debug logs.", "tags": ["sec"]},
        headers=headers_a,
    )

    cand = client.get(f"/api/workspaces/{ws_a.id}/contradictions", headers=headers_a).json()[0]

    # Non-member/outsider denied
    assert client.get(f"/api/workspaces/{ws_a.id}/contradictions", headers=headers_b).status_code == 403
    assert client.post(f"/api/workspaces/{ws_a.id}/contradictions/scan", headers=headers_b).status_code == 403
    # Cross-workspace candidate lookup denied 404
    assert client.get(f"/api/workspaces/{ws_b.id}/contradictions/{cand['id']}", headers=headers_b).status_code == 404

    # Add second_user as VIEWER -> can read, denied on scan and review
    client.post(
        f"/api/workspaces/{ws_a.id}/members",
        json={"email": second_user.email, "role": WorkspaceRole.VIEWER.value},
        headers=headers_a,
    )
    assert client.get(f"/api/workspaces/{ws_a.id}/contradictions", headers=headers_b).status_code == 200
    assert client.post(f"/api/workspaces/{ws_a.id}/contradictions/scan", headers=headers_b).status_code == 403
    assert (
        client.post(
            f"/api/workspaces/{ws_a.id}/contradictions/{cand['id']}/review",
            json={"action": "dismiss", "rationale": "Viewer attempt"},
            headers=headers_b,
        ).status_code
        == 403
    )

    # Unreadable source placeholder: candidate pointing to cross-workspace/missing source masks statement & title
    foreign_id = uuid.uuid4()
    masked_cand = ContradictionCandidate(
        workspace_id=ws_a.id,
        source_a_type="note",
        source_a_id=uuid.UUID(cand["source_a_id"]),
        source_a_version=1,
        statement_a="Readable statement",
        source_b_type="note",
        source_b_id=foreign_id,
        source_b_version=1,
        statement_b="TOP_SECRET_CROSS_WORKSPACE_TEXT",
        type="direct",
        confidence="low",
        explanation="Test placeholder",
        method="rule",
    )
    session.add(masked_cand)
    session.commit()

    detail = client.get(
        f"/api/workspaces/{ws_a.id}/contradictions/{masked_cand.id}", headers=headers_a
    ).json()
    assert detail["source_b_readable"] is False
    assert detail["source_b_title"] == "[Restricted source]"
    assert "TOP_SECRET_CROSS_WORKSPACE_TEXT" not in detail["statement_b"]


def test_contradiction_review_append_only_and_migration_sqlite(
    client: TestClient, test_user: User, session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    ws = _get_user_workspace(session, test_user)
    cand = ContradictionCandidate(
        workspace_id=ws.id,
        source_a_type="note",
        source_a_id=uuid.uuid4(),
        source_a_version=1,
        statement_a="A",
        source_b_type="note",
        source_b_id=uuid.uuid4(),
        source_b_version=1,
        statement_b="B",
        explanation="E",
    )
    session.add(cand)
    session.flush()
    rev = ContradictionReview(
        candidate_id=cand.id,
        workspace_id=ws.id,
        actor_id=test_user.id,
        action="dismiss",
        rationale="False alarm",
    )
    session.add(rev)
    session.commit()

    # ORM update/delete & bulk update/delete blocked
    rev.rationale = "tampered"
    session.add(rev)
    with pytest.raises(RuntimeError, match="append-only"):
        session.flush()
    session.rollback()

    with pytest.raises(RuntimeError, match="append-only"):
        session.exec(sa_delete(ContradictionReview).where(ContradictionReview.id == rev.id))
    session.rollback()

    with pytest.raises(RuntimeError, match="append-only"):
        session.exec(sa_update(ContradictionReview).where(ContradictionReview.id == rev.id).values(rationale="x"))
    session.rollback()

    # Alembic upgrade & downgrade on SQLite (b2c3d4e5f6a7 -> c3d4e5f6a7b8 -> b2c3d4e5f6a7)
    db_path = tmp_path / "m8_mig.db"
    db_url = f"sqlite:///{db_path}"
    backend_dir = Path(__file__).resolve().parent.parent
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)

    cfg = Config()
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    eng = create_engine(db_url)
    with eng.begin() as conn:
        for tbl in ("user", "workspace", "knowledge_item", "review_flag"):
            conn.execute(text(f'CREATE TABLE "{tbl}" (id CHAR(32) PRIMARY KEY)'))

    command.stamp(cfg, "b2c3d4e5f6a7")
    command.upgrade(cfg, "head")
    tables_up = set(inspect(eng).get_table_names())
    assert {"contradiction_candidate", "contradiction_review"}.issubset(tables_up)

    command.downgrade(cfg, "b2c3d4e5f6a7")
    tables_down = set(inspect(eng).get_table_names())
    assert not ({"contradiction_candidate", "contradiction_review"} & tables_down)
    eng.dispose()
