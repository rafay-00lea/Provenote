"""
M11 Project & AT-21 tests (FR-099, FR-100, FR-104, AT-21).
"""
import uuid
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.review import ReviewFlag, ReviewFlagType
from app.models.task import Task
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_project_crud_grouping_and_open_reviews_progress(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Project Spec", "content": "Architecture notes"},
        headers=headers,
    ).json()
    dec = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Select Cache",
            "decision_question": "Redis vs local?",
            "selected_outcome": "Redis",
            "rationale": "Shared across workers",
        },
        headers=headers,
    ).json()

    # Create a pending review flag on the linked note
    flag = ReviewFlag(
        workspace_id=ws.id,
        entity_type="knowledge_item",
        entity_id=uuid.UUID(note["id"]),
        flag_type=ReviewFlagType.STALE.value,
        reason="Overdue review",
    )
    session.add(flag)
    session.commit()

    # Create project
    proj_res = client.post(
        f"/api/workspaces/{ws.id}/projects",
        json={"name": "Cache Rollout", "goal": "Deploy Redis cleanly"},
        headers=headers,
    )
    assert proj_res.status_code == 201
    proj = proj_res.json()

    # Link note and decision
    assert client.post(
        f"/api/workspaces/{ws.id}/projects/{proj['id']}/links",
        json={"entity_type": "note", "entity_id": note["id"]},
        headers=headers,
    ).status_code == 201
    assert client.post(
        f"/api/workspaces/{ws.id}/projects/{proj['id']}/links",
        json={"entity_type": "decision", "entity_id": dec["id"]},
        headers=headers,
    ).status_code == 201

    # Add 2 tasks: 1 done, 1 todo -> 50% progress
    t1 = client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={"title": "Provision Redis", "project_id": proj["id"]},
        headers=headers,
    ).json()
    t2 = client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={"title": "Configure eviction", "project_id": proj["id"]},
        headers=headers,
    ).json()
    client.patch(
        f"/api/workspaces/{ws.id}/tasks/{t1['id']}/status",
        json={"status": "done"},
        headers=headers,
    )

    detail = client.get(
        f"/api/workspaces/{ws.id}/projects/{proj['id']}", headers=headers
    )
    assert detail.status_code == 200
    d = detail.json()
    assert d["total_tasks"] == 2
    assert d["done_tasks"] == 1
    assert d["progress_percent"] == 50
    assert d["open_review_count"] == 1
    assert len(d["linked_items"]) == 2
    assert {li["title"] for li in d["linked_items"]} == {"Project Spec", "Select Cache"}

    # Cross-workspace outsider & viewer authorization checks
    headers_b = make_auth_headers(second_user)
    assert client.get(f"/api/workspaces/{ws.id}/projects", headers=headers_b).status_code == 403
    client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": WorkspaceRole.VIEWER.value},
        headers=headers,
    )
    assert client.get(f"/api/workspaces/{ws.id}/projects/{proj['id']}", headers=headers_b).status_code == 200
    assert client.post(
        f"/api/workspaces/{ws.id}/projects",
        json={"name": "Viewer denied"},
        headers=headers_b,
    ).status_code == 403


def test_at21_convert_idea_note_to_project_accept_breakdown_and_progress(
    client: TestClient, test_user: User, session: Session
):
    """SRS AT-21: Idea note -> Convert to project -> accept breakdown -> move task to Done."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    idea_note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Q3 Knowledge Graph Initiative",
            "content": (
                "Goal: Connect notes and decisions.\n"
                "- [ ] Define edge schema\n"
                "- [ ] Build graph API\n"
            ),
        },
        headers=headers,
    ).json()

    # Convert note into project
    conv_res = client.post(
        f"/api/workspaces/{ws.id}/projects/from-note",
        json={"note_id": idea_note["id"]},
        headers=headers,
    )
    assert conv_res.status_code == 201
    conv = conv_res.json()
    assert conv["is_suggestion"] is True
    assert conv["suggestion_label"] == "suggestion"
    proj_id = conv["project"]["id"]
    suggestions = conv["suggested_tasks"]
    assert len(suggestions) == 2

    # Critical FR-100 check: ZERO tasks created before user confirms!
    assert session.exec(select(Task).where(Task.project_id == uuid.UUID(proj_id))).all() == []

    # Accept both breakdown suggestions
    t1 = client.post(
        f"/api/workspaces/{ws.id}/task-suggestions/{suggestions[0]['id']}/accept",
        headers=headers,
    ).json()
    t2 = client.post(
        f"/api/workspaces/{ws.id}/task-suggestions/{suggestions[1]['id']}/accept",
        headers=headers,
    ).json()
    assert t1["project_id"] == proj_id
    assert t2["project_id"] == proj_id

    # Move one task to Done -> progress equals stored statuses (1/2 = 50%)
    client.patch(
        f"/api/workspaces/{ws.id}/tasks/{t1['id']}/status",
        json={"status": "done"},
        headers=headers,
    )
    proj_detail = client.get(
        f"/api/workspaces/{ws.id}/projects/{proj_id}", headers=headers
    ).json()
    assert proj_detail["total_tasks"] == 2
    assert proj_detail["done_tasks"] == 1
    assert proj_detail["progress_percent"] == 50
    assert len(proj_detail["linked_items"]) == 1
    assert proj_detail["linked_items"][0]["entity_id"] == idea_note["id"]
