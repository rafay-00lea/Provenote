import uuid
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole, WorkspaceType
from tests.conftest import make_auth_headers

def test_list_workspaces_shows_personal_workspace(client: TestClient, test_user: User):
    headers = make_auth_headers(test_user)
    response = client.get("/api/workspaces/", headers=headers)
    assert response.status_code == 200
    workspaces = response.json()
    assert len(workspaces) == 1
    assert "Personal Workspace" in workspaces[0]["name"]
    assert workspaces[0]["current_user_role"] == WorkspaceRole.OWNER.value

def test_create_team_workspace(client: TestClient, test_user: User):
    headers = make_auth_headers(test_user)
    payload = {
        "name": "Knowledge Engineering Lab",
        "description": "Collaborative decision tracking for the lab.",
        "type": "team",
    }
    response = client.post("/api/workspaces/", json=payload, headers=headers)
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Knowledge Engineering Lab"
    assert data["type"] == "team"
    assert data["current_user_role"] == WorkspaceRole.OWNER.value

    # List should now show 2 workspaces
    list_res = client.get("/api/workspaces/", headers=headers)
    assert len(list_res.json()) == 2

def test_get_workspace_detail(client: TestClient, test_user: User, session: Session):
    headers = make_auth_headers(test_user)
    # Get user's personal workspace
    ws = session.exec(select(Workspace).where(Workspace.owner_id == test_user.id)).first()
    assert ws is not None

    response = client.get(f"/api/workspaces/{ws.id}", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(ws.id)
    assert len(data["members"]) == 1
    assert data["members"][0]["user_id"] == str(test_user.id)
    assert data["members"][0]["role"] == WorkspaceRole.OWNER.value

def test_workspace_isolation_non_member(client: TestClient, test_user: User, second_user: User, session: Session):
    # test_user's workspace
    ws = session.exec(select(Workspace).where(Workspace.owner_id == test_user.id)).first()
    assert ws is not None

    # second_user attempts to access test_user's workspace
    second_headers = make_auth_headers(second_user)
    response = client.get(f"/api/workspaces/{ws.id}", headers=second_headers)
    assert response.status_code == 403
    assert "do not have access" in response.json()["detail"]

def test_add_and_update_member(client: TestClient, test_user: User, second_user: User, session: Session):
    headers = make_auth_headers(test_user)
    ws = session.exec(select(Workspace).where(Workspace.owner_id == test_user.id)).first()
    assert ws is not None

    # test_user (OWNER) invites second_user as EDITOR
    add_payload = {
        "email": second_user.email,
        "role": "editor",
    }
    add_res = client.post(f"/api/workspaces/{ws.id}/members", json=add_payload, headers=headers)
    assert add_res.status_code == 201
    member_data = add_res.json()
    assert member_data["user_id"] == str(second_user.id)
    assert member_data["role"] == "editor"

    # Now second_user can access the workspace as EDITOR
    second_headers = make_auth_headers(second_user)
    get_res = client.get(f"/api/workspaces/{ws.id}", headers=second_headers)
    assert get_res.status_code == 200
    assert get_res.json()["current_user_role"] == "editor"

    # second_user as EDITOR can update the workspace name
    update_res = client.patch(
        f"/api/workspaces/{ws.id}",
        json={"name": "Updated Workspace Title"},
        headers=second_headers,
    )
    assert update_res.status_code == 200
    assert update_res.json()["name"] == "Updated Workspace Title"

def test_viewer_permission_restriction(client: TestClient, test_user: User, second_user: User, session: Session):
    headers = make_auth_headers(test_user)
    ws = session.exec(select(Workspace).where(Workspace.owner_id == test_user.id)).first()
    assert ws is not None

    # Add second_user as VIEWER
    client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": "viewer"},
        headers=headers,
    )

    second_headers = make_auth_headers(second_user)
    
    # VIEWER can view
    view_res = client.get(f"/api/workspaces/{ws.id}", headers=second_headers)
    assert view_res.status_code == 200

    # VIEWER cannot update workspace (requires EDITOR)
    patch_res = client.patch(
        f"/api/workspaces/{ws.id}",
        json={"name": "Disallowed Title"},
        headers=second_headers,
    )
    assert patch_res.status_code == 403
    assert "Insufficient workspace permissions" in patch_res.json()["detail"]

    # VIEWER cannot add members (requires OWNER)
    add_res = client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": "third@example.com", "role": "viewer"},
        headers=second_headers,
    )
    assert add_res.status_code == 403

def test_remove_member_and_cannot_remove_owner(client: TestClient, test_user: User, second_user: User, session: Session):
    headers = make_auth_headers(test_user)
    ws = session.exec(select(Workspace).where(Workspace.owner_id == test_user.id)).first()
    assert ws is not None

    # Add second user
    client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": "editor"},
        headers=headers,
    )

    # Owner cannot remove themselves
    del_owner_res = client.delete(f"/api/workspaces/{ws.id}/members/{test_user.id}", headers=headers)
    assert del_owner_res.status_code == 400
    assert "Cannot remove the workspace owner" in del_owner_res.json()["detail"]

    # Owner removes second user
    del_member_res = client.delete(f"/api/workspaces/{ws.id}/members/{second_user.id}", headers=headers)
    assert del_member_res.status_code == 204

    # Second user no longer has access
    second_headers = make_auth_headers(second_user)
    after_res = client.get(f"/api/workspaces/{ws.id}", headers=second_headers)
    assert after_res.status_code == 403
