"""Tests for M2 P4 — Tags UI support & Built-in Templates (FR-025)."""

from sqlmodel import Session, select

from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    member = session.exec(select(WorkspaceMember).where(WorkspaceMember.user_id == user.id)).first()
    assert member is not None
    ws = session.get(Workspace, member.workspace_id)
    assert ws is not None
    return ws


def test_templates_list_and_copy_does_not_mutate_template(client, test_user, session):
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    res = client.get(f"/api/workspaces/{ws.id}/templates", headers=headers)
    assert res.status_code == 200
    templates = res.json()
    keys = {t["key"] for t in templates}
    assert {"meeting", "research", "idea", "decision", "project_brief", "journal"}.issubset(keys)

    meeting_before = next(t for t in templates if t["key"] == "meeting")["content_json"]

    # Create a page from the 'meeting' template
    created = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "Weekly Sync", "template_key": "meeting"},
        headers=headers,
    )
    assert created.status_code == 201
    page = created.json()

    # Mutate the created page's content_json via version endpoint
    mutated_doc = {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "Customized meeting text"}]}
        ],
    }
    ver = client.post(
        f"/api/workspaces/{ws.id}/pages/{page['root_item_id']}/versions",
        json={"content_json": mutated_doc, "base_version_number": 1},
        headers=headers,
    )
    assert ver.status_code == 200

    # Built-in template remains completely unmutated
    res_after = client.get(f"/api/workspaces/{ws.id}/templates", headers=headers)
    assert res_after.status_code == 200
    meeting_after = next(t for t in res_after.json() if t["key"] == "meeting")["content_json"]
    assert meeting_after == meeting_before


def test_tags_update_without_empty_version_and_tree_filter(client, test_user, session):
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    p1 = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "Tagged Page", "content": "Hello"},
        headers=headers,
    ).json()
    p2 = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "Other Page", "content": "World"},
        headers=headers,
    ).json()

    # Update tags via PATCH /pages/{root_id}/tags -> does NOT bump version_number
    tag_res = client.patch(
        f"/api/workspaces/{ws.id}/pages/{p1['root_item_id']}/tags",
        json={"tags": ["architecture", "Architecture", "mvp"]},
        headers=headers,
    )
    assert tag_res.status_code == 200
    updated = tag_res.json()
    assert updated["version_number"] == 1
    assert updated["tags"] == ["architecture", "mvp"]

    # Tree filter by tag returns only matching page
    tree = client.get(
        f"/api/workspaces/{ws.id}/page-tree?tag=architecture", headers=headers
    ).json()
    titles = [p["title"] for grp in tree["notebooks"] for p in grp["pages"]]
    assert "Tagged Page" in titles
    assert "Other Page" not in titles

    # Viewer cannot update tags
    viewer = User(email="tag-viewer@example.com", hashed_password="x", full_name="Tag Viewer")
    session.add(viewer)
    session.flush()
    session.add(
        WorkspaceMember(workspace_id=ws.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value)
    )
    session.commit()
    assert (
        client.patch(
            f"/api/workspaces/{ws.id}/pages/{p1['root_item_id']}/tags",
            json={"tags": ["hacked"]},
            headers=make_auth_headers(viewer),
        ).status_code
        == 403
    )
