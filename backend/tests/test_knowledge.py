import uuid
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers

def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws

def test_1_authorized_user_can_create_knowledge_item(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    payload = {
        "title": "Database Schema Design",
        "content": "Initial architecture proposal using PostgreSQL and SQLModel.",
    }
    response = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json=payload,
        headers=headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == payload["title"]
    assert data["content"] == payload["content"]
    assert data["workspace_id"] == str(ws.id)
    assert data["version_number"] == 1
    assert data["root_item_id"] == data["id"]
    assert data["superseded_by_id"] is None
    assert data["valid_until"] is None
    assert data["is_latest"] is True

def test_2_authorized_user_can_retrieve_item(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    create_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Temporal Architecture", "content": "Bitemporal modeling notes."},
        headers=headers,
    )
    item_id = create_res.json()["id"]

    get_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{item_id}",
        headers=headers,
    )
    assert get_res.status_code == 200
    data = get_res.json()
    assert data["id"] == item_id
    assert data["title"] == "Temporal Architecture"
    assert data["content"] == "Bitemporal modeling notes."
    assert data["version_number"] == 1

def test_3_updating_item_creates_version_2(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Version 1
    create_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Cache Policy", "content": "Version 1: Use Redis with 10m TTL."},
        headers=headers,
    )
    v1_id = create_res.json()["id"]

    # Update to Version 2
    update_res = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Cache Policy", "content": "Version 2: Use Redis with 30m TTL."},
        headers=headers,
    )
    assert update_res.status_code == 200
    v2_data = update_res.json()
    assert v2_data["id"] != v1_id
    assert v2_data["root_item_id"] == v1_id
    assert v2_data["version_number"] == 2
    assert v2_data["content"] == "Version 2: Use Redis with 30m TTL."
    assert v2_data["superseded_by_id"] is None
    assert v2_data["is_latest"] is True

def test_4_version_1_content_remains_unchanged_after_update(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    original_title = "Authentication Strategy"
    original_content = "V1: Basic HTTP Authentication"
    create_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": original_title, "content": original_content},
        headers=headers,
    )
    v1_id = create_res.json()["id"]

    # Update to V2
    update_res = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Updated Auth Strategy", "content": "V2: JWT with Argon2"},
        headers=headers,
    )
    v2_id = update_res.json()["id"]

    # Retrieve Version 1 directly
    get_v1_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        headers=headers,
    )
    assert get_v1_res.status_code == 200
    v1_data = get_v1_res.json()
    # Content and title of historical version MUST NOT be overwritten
    assert v1_data["title"] == original_title
    assert v1_data["content"] == original_content
    assert v1_data["version_number"] == 1
    # Lineage pointers
    assert v1_data["superseded_by_id"] == v2_id
    assert v1_data["valid_until"] is not None
    assert v1_data["is_latest"] is False

def test_5_version_history_returns_both_versions_in_correct_order(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create V1
    c1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "API Protocol", "content": "RESTful endpoints."},
        headers=headers,
    )
    v1_id = c1.json()["id"]

    # Create V2
    c2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "API Protocol", "content": "RESTful + SSE streaming."},
        headers=headers,
    )
    v2_id = c2.json()["id"]

    # Fetch history via v1_id
    h1 = client.get(f"/api/workspaces/{ws.id}/knowledge/{v1_id}/history", headers=headers)
    assert h1.status_code == 200
    history = h1.json()
    assert len(history) == 2
    assert history[0]["version_number"] == 1
    assert history[0]["id"] == v1_id
    assert history[1]["version_number"] == 2
    assert history[1]["id"] == v2_id

    # Fetch history via v2_id gives the identical complete lineage
    h2 = client.get(f"/api/workspaces/{ws.id}/knowledge/{v2_id}/history", headers=headers)
    assert h2.status_code == 200
    assert len(h2.json()) == 2

def test_6_historical_version_retrieval_returns_original_content(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # V1
    r1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Service Specs", "content": "Version 1 Baseline Content"},
        headers=headers,
    )
    v1_id = r1.json()["id"]

    # V2
    r2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Service Specs", "content": "Version 2 Intermediate Content"},
        headers=headers,
    )
    v2_id = r2.json()["id"]

    # V3
    r3 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v2_id}",
        json={"title": "Service Specs", "content": "Version 3 Final Content"},
        headers=headers,
    )
    v3_id = r3.json()["id"]

    # Check V1 content remains intact
    check_v1 = client.get(f"/api/workspaces/{ws.id}/knowledge/{v1_id}", headers=headers)
    assert check_v1.json()["content"] == "Version 1 Baseline Content"
    assert check_v1.json()["version_number"] == 1

    # Check V2 content remains intact
    check_v2 = client.get(f"/api/workspaces/{ws.id}/knowledge/{v2_id}", headers=headers)
    assert check_v2.json()["content"] == "Version 2 Intermediate Content"
    assert check_v2.json()["version_number"] == 2

    # Check Latest returns V3
    latest_res = client.get(f"/api/workspaces/{ws.id}/knowledge/{v1_id}/latest", headers=headers)
    assert latest_res.json()["id"] == v3_id
    assert latest_res.json()["content"] == "Version 3 Final Content"
    assert latest_res.json()["version_number"] == 3

def test_7_version_comparison_returns_correct_differences(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    v1_content = "Line 1: Python\nLine 2: Flask\nLine 3: PostgreSQL"
    v2_content = "Line 1: Python\nLine 2: FastAPI\nLine 3: PostgreSQL"

    c1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Tech Stack Document", "content": v1_content},
        headers=headers,
    )
    v1_id = c1.json()["id"]

    c2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Tech Stack Document - Updated", "content": v2_content},
        headers=headers,
    )
    v2_id = c2.json()["id"]

    diff_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/compare/{v2_id}",
        headers=headers,
    )
    assert diff_res.status_code == 200
    diff = diff_res.json()
    assert diff["title_changed"] is True
    assert "- Tech Stack Document" in diff["title_diff"]
    assert "+ Tech Stack Document - Updated" in diff["title_diff"]
    assert diff["content_changed"] is True
    assert diff["lines_added"] == 1
    assert diff["lines_removed"] == 1
    assert "-Line 2: Flask" in diff["content_diff"]
    assert "+Line 2: FastAPI" in diff["content_diff"]

def test_8_viewer_cannot_create_or_update_knowledge(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    owner_headers = make_auth_headers(test_user)
    viewer_headers = make_auth_headers(second_user)

    # Add second_user as VIEWER
    client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": "viewer"},
        headers=owner_headers,
    )

    # VIEWER cannot create
    create_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Unauthorized Title", "content": "Unauthorized content"},
        headers=viewer_headers,
    )
    assert create_res.status_code == 403
    assert "Insufficient workspace permissions" in create_res.json()["detail"]

    # Owner creates item
    owner_create = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Owner Created Doc", "content": "Public to viewers."},
        headers=owner_headers,
    )
    item_id = owner_create.json()["id"]

    # VIEWER cannot update
    update_res = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{item_id}",
        json={"title": "Tampered Title", "content": "Tampered content"},
        headers=viewer_headers,
    )
    assert update_res.status_code == 403
    assert "Insufficient workspace permissions" in update_res.json()["detail"]

    # VIEWER CAN read
    read_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{item_id}",
        headers=viewer_headers,
    )
    assert read_res.status_code == 200
    assert read_res.json()["title"] == "Owner Created Doc"

def test_9_non_member_receives_http_403(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    non_member_headers = make_auth_headers(second_user)

    # Non-member cannot list
    list_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/",
        headers=non_member_headers,
    )
    assert list_res.status_code == 403
    assert "do not have access" in list_res.json()["detail"]

    # Non-member cannot create
    create_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Intruder Note", "content": "Forbidden"},
        headers=non_member_headers,
    )
    assert create_res.status_code == 403
    assert "do not have access" in create_res.json()["detail"]

def test_10_user_from_another_workspace_cannot_access_item(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    # test_user's workspace (Workspace A)
    ws_a = _get_user_workspace(session, test_user)
    headers_a = make_auth_headers(test_user)

    # Create knowledge item in Workspace A
    res = client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "Secret Project Alpha", "content": "Confidential data."},
        headers=headers_a,
    )
    item_id = res.json()["id"]

    # second_user's workspace (Workspace B)
    ws_b = _get_user_workspace(session, second_user)
    headers_b = make_auth_headers(second_user)

    # Case 1: second_user queries Workspace A directly -> 403 Forbidden
    res_direct = client.get(
        f"/api/workspaces/{ws_a.id}/knowledge/{item_id}",
        headers=headers_b,
    )
    assert res_direct.status_code == 403

    # Case 2: second_user queries their own Workspace B with Workspace A's item ID -> 404 Not Found
    res_cross = client.get(
        f"/api/workspaces/{ws_b.id}/knowledge/{item_id}",
        headers=headers_b,
    )
    assert res_cross.status_code == 404
    assert "not found in this workspace" in res_cross.json()["detail"]
