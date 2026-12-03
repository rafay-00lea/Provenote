"""
M11 Task Suggestion & AT-20 tests (FR-098, AT-20) + Alembic upgrade/downgrade on SQLite.
"""
import uuid
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, text
from sqlmodel import Session, create_engine, select

from app.core.config import settings
from app.models.task import Task, TaskSuggestion
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceRole
from app.services.ai_service import MockAIProvider, get_ai_provider, set_ai_provider
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_at20_scan_accept_reject_and_rejection_memory(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """SRS AT-20: checklist + TODO/ACTION scan, confirm creates task, reject never re-appears for same text+version."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Sprint Planning Note",
            "content": (
                "- [ ] Audit Postgres indexes\n"
                "TODO: Rotate staging API secrets\n"
                "ACTION: Schedule architecture review\n"
                "- [x] Already done checklist item should not propose\n"
            ),
        },
        headers=headers,
    ).json()

    # Scan note -> proposes 3 suggestions, creates ZERO tasks until confirmation
    scan1 = client.post(
        f"/api/workspaces/{ws.id}/notes/{note['id']}/task-suggestions/scan",
        headers=headers,
    )
    assert scan1.status_code == 200
    sugs = scan1.json()
    assert len(sugs) == 3
    assert all(s["is_suggestion"] is True and s["suggestion_label"] == "suggestion" for s in sugs)
    assert session.exec(select(Task).where(Task.workspace_id == ws.id)).all() == []

    # Accept the first suggestion -> creates Task linked to note v1
    acc = client.post(
        f"/api/workspaces/{ws.id}/task-suggestions/{sugs[0]['id']}/accept",
        headers=headers,
    )
    assert acc.status_code == 201
    created_task = acc.json()
    assert created_task["source_type"] == "note"
    assert created_task["source_id"] == note["id"]
    assert created_task["source_version"] == 1

    # Reject the second suggestion
    rej = client.post(
        f"/api/workspaces/{ws.id}/task-suggestions/{sugs[1]['id']}/reject",
        headers=headers,
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    # Re-scan same note + same version -> rejected item MUST NOT reappear!
    scan2 = client.post(
        f"/api/workspaces/{ws.id}/notes/{note['id']}/task-suggestions/scan",
        headers=headers,
    ).json()
    remaining_texts = [s["text"] for s in scan2]
    assert sugs[1]["text"] not in remaining_texts
    assert sugs[0]["text"] not in remaining_texts  # accepted also stays accepted
    assert sugs[2]["text"] in remaining_texts

    # Editing note creates v2 -> new version can re-evaluate action items
    note_v2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{note['id']}",
        json={"title": note["title"], "content": "TODO: Rotate staging API secrets\n"},
        headers=headers,
    ).json()
    scan_v2 = client.post(
        f"/api/workspaces/{ws.id}/notes/{note_v2['id']}/task-suggestions/scan",
        headers=headers,
    ).json()
    assert len(scan_v2) == 1
    assert scan_v2[0]["source_version"] == 2

    # Authorization: viewer cannot scan/accept/reject; outsider denied
    headers_b = make_auth_headers(second_user)
    assert client.post(
        f"/api/workspaces/{ws.id}/notes/{note_v2['id']}/task-suggestions/scan",
        headers=headers_b,
    ).status_code == 403
    client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": WorkspaceRole.VIEWER.value},
        headers=headers,
    )
    assert client.post(
        f"/api/workspaces/{ws.id}/notes/{note_v2['id']}/task-suggestions/scan",
        headers=headers_b,
    ).status_code == 403
    assert client.post(
        f"/api/workspaces/{ws.id}/task-suggestions/{scan_v2[0]['id']}/accept",
        headers=headers_b,
    ).status_code == 403


def test_task_suggestions_ai_policy_and_fallback(
    client: TestClient, test_user: User, session: Session, monkeypatch: pytest.MonkeyPatch
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Design Notes",
            "content": "Need to benchmark query latency before release.\n- [ ] Write migration\n",
        },
        headers=headers,
    ).json()

    # 1. Mock AI enabled -> proposes both rule item and mock AI item
    original_provider = get_ai_provider()
    mock = MockAIProvider()
    mock.fixed_task_suggestions = ["Benchmark query latency before release"]
    set_ai_provider(mock)
    monkeypatch.setattr(settings, "AI_PROVIDER", "mock")
    try:
        res_ai = client.post(
            f"/api/workspaces/{ws.id}/notes/{note['id']}/task-suggestions/scan",
            headers=headers,
        ).json()
        methods = {r["text"]: r["method"] for r in res_ai}
        assert methods["Write migration"] == "rule"
        assert methods["Benchmark query latency before release"] == "ai"
        assert len(mock.recorded_calls) == 1

        # 2. When AI provider fails, rule-based scanning still succeeds cleanly
        mock.reset()
        mock.should_fail = True
        note2 = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={"title": "Fallback Note", "content": "- [ ] Verify failover\n"},
            headers=headers,
        ).json()
        res_fallback = client.post(
            f"/api/workspaces/{ws.id}/notes/{note2['id']}/task-suggestions/scan",
            headers=headers,
        )
        assert res_fallback.status_code == 200
        assert [r["text"] for r in res_fallback.json()] == ["Verify failover"]

        # 3. When AI_PROVIDER='disabled', provider is NEVER called
        mock.reset()
        monkeypatch.setattr(settings, "AI_PROVIDER", "disabled")
        note3 = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={"title": "No AI Note", "content": "- [ ] Manual rule item\n"},
            headers=headers,
        ).json()
        res_no_ai = client.post(
            f"/api/workspaces/{ws.id}/notes/{note3['id']}/task-suggestions/scan",
            headers=headers,
        )
        assert res_no_ai.status_code == 200
        assert len(mock.recorded_calls) == 0
    finally:
        set_ai_provider(original_provider)


def test_m11_alembic_upgrade_and_downgrade_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "m11_mig.db"
    db_url = f"sqlite:///{db_path}"
    backend_dir = Path(__file__).resolve().parent.parent
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)

    cfg = Config()
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    eng = create_engine(db_url)
    with eng.begin() as conn:
        conn.execute(text('CREATE TABLE "user" (id CHAR(32) PRIMARY KEY)'))
        conn.execute(text('CREATE TABLE workspace (id CHAR(32) PRIMARY KEY)'))

    command.stamp(cfg, "a1b2c3d4e5f6")
    command.upgrade(cfg, "head")

    tables_up = set(inspect(eng).get_table_names())
    assert {"project", "project_link", "task", "task_event", "task_suggestion"}.issubset(tables_up)

    command.downgrade(cfg, "a1b2c3d4e5f6")
    tables_down = set(inspect(eng).get_table_names())
    assert not ({"project", "project_link", "task", "task_event", "task_suggestion"} & tables_down)
    eng.dispose()
