"""
M11 Task tests (FR-096, FR-097, FR-101, FR-102, FR-103, FR-105, AT-20).
"""
import uuid
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete as sa_delete, update as sa_update
from sqlmodel import Session, select

from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewFlag, ReviewFlagType
from app.models.task import Task, TaskEvent
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_task_crud_filters_and_assignee_membership(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Assigning non-member fails with 400
    r_bad_assignee = client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={"title": "Invalid assignee", "assignee_id": str(second_user.id)},
        headers=headers,
    )
    assert r_bad_assignee.status_code == 400
    assert "member" in r_bad_assignee.json()["detail"].lower()

    # Add second_user as viewer -> valid assignee
    client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": WorkspaceRole.VIEWER.value},
        headers=headers,
    )

    due_soon = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    due_later = (datetime.now(timezone.utc) + timedelta(days=14)).isoformat()

    t1 = client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={
            "title": "Write security audit report",
            "description": "Summarize RBAC checks",
            "priority": "high",
            "due_date": due_soon,
            "assignee_id": str(second_user.id),
        },
        headers=headers,
    )
    assert t1.status_code == 201
    t1_data = t1.json()
    assert t1_data["status"] == "todo"
    assert t1_data["priority"] == "high"
    assert t1_data["assignee_id"] == str(second_user.id)
    assert t1_data["is_due_soon"] is True

    t2 = client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={
            "title": "Long term refactor",
            "priority": "low",
            "due_date": due_later,
            "assignee_id": str(test_user.id),
        },
        headers=headers,
    )
    assert t2.status_code == 201

    # Filter by assignee_id and status
    by_assignee = client.get(
        f"/api/workspaces/{ws.id}/tasks",
        params={"assignee_id": str(second_user.id)},
        headers=headers,
    ).json()
    assert [t["id"] for t in by_assignee] == [t1_data["id"]]

    # Filter by due_before
    cutoff = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    due_filtered = client.get(
        f"/api/workspaces/{ws.id}/tasks",
        params={"due_before": cutoff},
        headers=headers,
    ).json()
    assert [t["id"] for t in due_filtered] == [t1_data["id"]]


def test_task_authorization_viewer_denied_and_cross_workspace(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws_a = _get_user_workspace(session, test_user)
    ws_b = _get_user_workspace(session, second_user)
    headers_a = make_auth_headers(test_user)
    headers_b = make_auth_headers(second_user)

    # Create task in ws_a
    t_res = client.post(
        f"/api/workspaces/{ws_a.id}/tasks",
        json={"title": "WS A secret task"},
        headers=headers_a,
    )
    t_id = t_res.json()["id"]

    # Non-member cannot read or write ws_a tasks
    assert client.get(f"/api/workspaces/{ws_a.id}/tasks", headers=headers_b).status_code == 403
    assert client.get(f"/api/workspaces/{ws_a.id}/tasks/{t_id}", headers=headers_b).status_code == 403
    assert client.post(
        f"/api/workspaces/{ws_a.id}/tasks",
        json={"title": "Injected"},
        headers=headers_b,
    ).status_code == 403

    # Add second_user as VIEWER to ws_a -> can read, cannot write/change status
    client.post(
        f"/api/workspaces/{ws_a.id}/members",
        json={"email": second_user.email, "role": WorkspaceRole.VIEWER.value},
        headers=headers_a,
    )
    assert client.get(f"/api/workspaces/{ws_a.id}/tasks", headers=headers_b).status_code == 200
    assert client.get(f"/api/workspaces/{ws_a.id}/tasks/{t_id}", headers=headers_b).status_code == 200
    assert client.post(
        f"/api/workspaces/{ws_a.id}/tasks",
        json={"title": "Viewer blocked"},
        headers=headers_b,
    ).status_code == 403
    assert client.patch(
        f"/api/workspaces/{ws_a.id}/tasks/{t_id}/status",
        json={"status": "done"},
        headers=headers_b,
    ).status_code == 403

    # Cross-workspace task lookup fails 404
    assert client.get(f"/api/workspaces/{ws_b.id}/tasks/{t_id}", headers=headers_b).status_code == 404


def test_from_source_note_decision_review_and_history_propagation(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    ws_b = _get_user_workspace(session, second_user)
    headers = make_auth_headers(test_user)

    # Create note, decision, and review flag in ws
    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Deployment Runbook", "content": "Verify staging TLS before cutover."},
        headers=headers,
    ).json()
    dec = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Adopt PgBouncer",
            "decision_question": "How to pool DB connections?",
            "selected_outcome": "Use PgBouncer in transaction mode",
            "rationale": "Reduces backend connection overhead.",
        },
        headers=headers,
    ).json()
    flag = ReviewFlag(
        workspace_id=ws.id,
        entity_type="knowledge_item",
        entity_id=uuid.UUID(note["id"]),
        flag_type=ReviewFlagType.STALE.value,
        reason="Review overdue",
    )
    session.add(flag)
    session.commit()
    session.refresh(flag)

    # Convert selected note text -> task
    note_task = client.post(
        f"/api/workspaces/{ws.id}/tasks/from-source",
        json={
            "source_type": "note",
            "source_id": note["id"],
            "selected_text": "Verify staging TLS before cutover",
        },
        headers=headers,
    )
    assert note_task.status_code == 201
    nt = note_task.json()
    assert nt["source_type"] == "note"
    assert nt["source_id"] == note["id"]
    assert nt["source_version"] == 1
    assert nt["source_title"] == "Deployment Runbook"

    # Source lists its linked tasks
    listed_for_note = client.get(
        f"/api/workspaces/{ws.id}/tasks",
        params={"source_type": "note", "source_id": note["id"]},
        headers=headers,
    ).json()
    assert [t["id"] for t in listed_for_note] == [nt["id"]]

    # Convert decision -> task, then move in_progress -> done
    dec_task = client.post(
        f"/api/workspaces/{ws.id}/tasks/from-source",
        json={"source_type": "decision", "source_id": dec["id"]},
        headers=headers,
    ).json()
    client.patch(
        f"/api/workspaces/{ws.id}/tasks/{dec_task['id']}/status",
        json={"status": "in_progress"},
        headers=headers,
    )
    client.patch(
        f"/api/workspaces/{ws.id}/tasks/{dec_task['id']}/status",
        json={"status": "done"},
        headers=headers,
    )

    # FR-105: Task detail shows created, status_changed, completed with actor & timestamp
    detail = client.get(
        f"/api/workspaces/{ws.id}/tasks/{dec_task['id']}", headers=headers
    ).json()
    assert [e["event"] for e in detail["events"]] == ["created", "status_changed", "completed"]
    assert all(e["actor_id"] == str(test_user.id) for e in detail["events"])

    # FR-105: Decision history also records task creation, status change, and completion
    dec_history = client.get(
        f"/api/workspaces/{ws.id}/decisions/{dec['id']}/history", headers=headers
    ).json()
    dec_actions = [h["action"] for h in dec_history]
    assert "task_created" in dec_actions
    assert "task_status_changed" in dec_actions
    assert "task_completed" in dec_actions

    # Convert review flag -> task
    rev_task = client.post(
        f"/api/workspaces/{ws.id}/tasks/from-source",
        json={"source_type": "review", "source_id": str(flag.id)},
        headers=headers,
    )
    assert rev_task.status_code == 201
    assert rev_task.json()["source_type"] == "review"

    # Cross-workspace source ID cannot be linked
    foreign_note = client.post(
        f"/api/workspaces/{ws_b.id}/knowledge/",
        json={"title": "Other WS", "content": "Hidden"},
        headers=make_auth_headers(second_user),
    ).json()
    bad_src = client.post(
        f"/api/workspaces/{ws.id}/tasks/from-source",
        json={"source_type": "note", "source_id": foreign_note["id"]},
        headers=headers,
    )
    assert bad_src.status_code == 404


def test_checklist_sync_creates_new_note_version_without_rewriting_history(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note_v1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Release Checklist",
            "content": "Steps:\n- [ ] Run DB backups\n- [ ] Tag release\n",
        },
        headers=headers,
    ).json()

    # Scan and accept "- [ ] Run DB backups"
    suggestions = client.post(
        f"/api/workspaces/{ws.id}/notes/{note_v1['id']}/task-suggestions/scan",
        headers=headers,
    ).json()
    backup_sug = next(s for s in suggestions if "Run DB backups" in s["text"])
    task = client.post(
        f"/api/workspaces/{ws.id}/task-suggestions/{backup_sug['id']}/accept",
        headers=headers,
    ).json()

    # Complete task and explicitly sync task -> note
    client.patch(
        f"/api/workspaces/{ws.id}/tasks/{task['id']}/status",
        json={"status": "done"},
        headers=headers,
    )
    sync_res = client.post(
        f"/api/workspaces/{ws.id}/tasks/{task['id']}/sync-checklist",
        json={"direction": "task_to_note"},
        headers=headers,
    )
    assert sync_res.status_code == 200
    sync_data = sync_res.json()
    assert sync_data["changed"] is True
    assert sync_data["note_version"] == 2

    # V1 remains untouched ([ ] unchecked); V2 has [x] checked!
    v1_after = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{note_v1['id']}", headers=headers
    ).json()
    assert "- [ ] Run DB backups" in v1_after["content"]

    v2 = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{sync_data['note_id']}", headers=headers
    ).json()
    assert v2["version_number"] == 2
    assert "- [x] Run DB backups" in v2["content"]
    assert "- [ ] Tag release" in v2["content"]

    # Now simulate user editing checklist back to unchecked -> v3, then sync note_to_task
    v3 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v2['id']}",
        json={
            "title": v2["title"],
            "content": "Steps:\n- [ ] Run DB backups\n- [ ] Tag release\n",
        },
        headers=headers,
    ).json()
    assert v3["version_number"] == 3
    sync_back = client.post(
        f"/api/workspaces/{ws.id}/tasks/{task['id']}/sync-checklist",
        json={"direction": "note_to_task"},
        headers=headers,
    ).json()
    assert sync_back["changed"] is True
    assert sync_back["task"]["status"] == "todo"


def test_reminders_and_task_event_append_only(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": WorkspaceRole.EDITOR.value},
        headers=headers,
    )

    due_2d = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    due_10d = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()

    # Due soon for test_user
    t_mine = client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={"title": "Due soon mine", "due_date": due_2d, "assignee_id": str(test_user.id)},
        headers=headers,
    ).json()
    # Due soon for second_user (must not appear in test_user's reminders)
    client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={"title": "Due soon Bob", "due_date": due_2d, "assignee_id": str(second_user.id)},
        headers=headers,
    )
    # Too far out (10 days)
    client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={"title": "Far future", "due_date": due_10d, "assignee_id": str(test_user.id)},
        headers=headers,
    )

    reminders = client.get(
        f"/api/workspaces/{ws.id}/tasks/reminders?days=3", headers=headers
    )
    assert reminders.status_code == 200
    assert [r["id"] for r in reminders.json()] == [t_mine["id"]]

    # Append-only guard on TaskEvent
    ev = session.exec(select(TaskEvent).where(TaskEvent.task_id == uuid.UUID(t_mine["id"]))).first()
    assert ev is not None
    ev.event = "tampered"
    session.add(ev)
    with pytest.raises(RuntimeError, match="append-only"):
        session.flush()
    session.rollback()

    with pytest.raises(RuntimeError, match="append-only"):
        session.exec(sa_delete(TaskEvent).where(TaskEvent.id == ev.id))
    session.rollback()

    with pytest.raises(RuntimeError, match="append-only"):
        session.exec(sa_update(TaskEvent).where(TaskEvent.id == ev.id).values(event="tampered"))
    session.rollback()
