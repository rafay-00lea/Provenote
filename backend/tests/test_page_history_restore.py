"""Tests for M2 P5 — Page history, restore version, as-of guard, and archived pages."""

from datetime import datetime, timedelta, timezone
import uuid
from sqlmodel import Session, select

from app.models.knowledge import KnowledgeItem
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    member = session.exec(select(WorkspaceMember).where(WorkspaceMember.user_id == user.id)).first()
    assert member is not None
    ws = session.get(Workspace, member.workspace_id)
    assert ws is not None
    return ws


def test_restore_version_creates_new_version_preserves_history_and_checks_auth(
    client, test_user, session
):
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    v1_doc = {
        "type": "doc",
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Original v1 text"}]}],
    }
    created = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "History Note", "content_json": v1_doc},
        headers=headers,
    )
    assert created.status_code == 201
    v1 = created.json()
    root_id = v1["root_item_id"]

    v2_doc = {
        "type": "doc",
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Updated v2 text"}]}],
    }
    v2_res = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/versions",
        json={"content_json": v2_doc, "base_version_number": 1, "change_summary": "Second edit"},
        headers=headers,
    )
    assert v2_res.status_code == 200
    v2 = v2_res.json()
    assert v2["version_number"] == 2

    # Stale base_version_number -> 409
    stale = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/restore",
        json={"version_number": 1, "base_version_number": 1},
        headers=headers,
    )
    assert stale.status_code == 409

    # Restore v1 cleanly -> creates v3 with v1 content_json & content
    restored = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/restore",
        json={"version_number": 1, "base_version_number": 2},
        headers=headers,
    )
    assert restored.status_code == 200
    v3 = restored.json()
    assert v3["version_number"] == 3
    assert v3["id"] != v1["id"]
    assert v3["content"] == "Original v1 text"
    assert v3["content_json"] == v1_doc

    # History has all 3 versions; v1 and v2 untouched; v3 has change_summary "Restored v1"
    hist = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v3['id']}/history", headers=headers
    )
    assert hist.status_code == 200
    items = hist.json()
    assert [i["version_number"] for i in items] == [1, 2, 3]
    assert items[0]["content"] == "Original v1 text"
    assert items[1]["content"] == "Updated v2 text"
    assert items[2]["change_summary"] == "Restored v1"
    assert items[2]["changed_by_name"] == test_user.full_name

    # Viewer denied restore; outsider denied for revision id
    viewer = User(email="hist-viewer@example.com", hashed_password="x", full_name="Viewer")
    outsider = User(email="hist-outsider@example.com", hashed_password="x", full_name="Outsider")
    other_ws = Workspace(name="Other WS", type="personal")
    session.add_all([viewer, outsider])
    session.flush()
    other_ws.owner_id = outsider.id
    session.add(other_ws)
    session.flush()
    session.add(
        WorkspaceMember(workspace_id=ws.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value)
    )
    session.add(
        WorkspaceMember(workspace_id=other_ws.id, user_id=outsider.id, role=WorkspaceRole.OWNER.value)
    )
    session.commit()

    assert (
        client.post(
            f"/api/workspaces/{ws.id}/pages/{root_id}/restore",
            json={"version_number": 1, "base_version_number": 3},
            headers=make_auth_headers(viewer),
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/workspaces/{ws.id}/knowledge/{v1['id']}",
            headers=make_auth_headers(outsider),
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/workspaces/{other_ws.id}/knowledge/{v1['id']}",
            headers=make_auth_headers(outsider),
        ).status_code
        == 404
    )


def test_as_of_never_returns_later_versions_and_unknown_time_not_fabricated(
    client, test_user, session
):
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    p = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "AsOf Note", "content": "State at T1"},
        headers=headers,
    ).json()
    root_id = p["root_item_id"]

    # Update to v2
    v2 = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/versions",
        json={
            "content_json": {
                "type": "doc",
                "content": [{"type": "paragraph", "content": [{"type": "text", "text": "State at T2"}]}],
            },
            "base_version_number": 1,
        },
        headers=headers,
    ).json()

    # Adjust DB created_at timestamps deterministically
    db_v1 = session.get(KnowledgeItem, uuid.UUID(p["latest_item_id"]))
    db_v2 = session.get(KnowledgeItem, uuid.UUID(v2["id"]))
    t1 = datetime(2026, 1, 10, 12, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 20, 12, 0, 0, tzinfo=timezone.utc)
    db_v1.created_at = t1
    db_v2.created_at = t2
    session.add_all([db_v1, db_v2])
    session.commit()

    # Query between T1 and T2 -> returns v1 only, never v2
    mid = (t1 + timedelta(days=2)).isoformat()
    res_mid = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v2['id']}",
        params={"as_of": mid},
        headers=headers,
    )
    assert res_mid.status_code == 200
    assert res_mid.json()["version_number"] == 1
    assert res_mid.json()["content"] == "State at T1"

    # Query before T1 -> 404 (not fabricated!)
    before_t1 = (t1 - timedelta(days=1)).isoformat()
    res_before = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v2['id']}",
        params={"as_of": before_t1},
        headers=headers,
    )
    assert res_before.status_code == 404
    assert "No version recorded before this time" in res_before.json()["detail"]


def test_archived_pages_list_and_restore_page(client, test_user, session):
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    p = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "Archive Me", "content": "Hello"},
        headers=headers,
    ).json()
    root_id = p["root_item_id"]

    assert (
        client.post(f"/api/workspaces/{ws.id}/pages/{root_id}/archive", headers=headers).status_code
        == 200
    )

    archived = client.get(f"/api/workspaces/{ws.id}/pages/archived", headers=headers)
    assert archived.status_code == 200
    assert any(a["root_item_id"] == root_id for a in archived.json())

    assert (
        client.post(
            f"/api/workspaces/{ws.id}/pages/{root_id}/restore-page", headers=headers
        ).status_code
        == 200
    )
    archived_after = client.get(f"/api/workspaces/{ws.id}/pages/archived", headers=headers).json()
    assert not any(a["root_item_id"] == root_id for a in archived_after)
