"""
Module: Version History & Historical Retrieval — Acceptance Tests
Tests: VH-01 through VH-08

FIXED ACCEPTANCE TESTS:
1. Create version V1.
2. Update the item and create V2.
3. Verify V1 content remains unchanged.
4. Request history before V2 timestamp.
5. Return V1 only.
6. Request history after V2 timestamp.
7. Return the appropriate latest version.
8. Reject unauthorized historical access.
"""
import uuid
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_1_create_version_v1(
    client: TestClient, test_user: User, session: Session
):
    """1. Create version V1: Authorized user creates an initial knowledge item."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    payload = {
        "title": "Architecture Overview",
        "content": "Initial baseline: Monolithic architecture with FastAPI.",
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
    assert data["version_number"] == 1
    assert data["root_item_id"] == data["id"]
    assert data["superseded_by_id"] is None
    assert data["valid_until"] is None
    assert data["is_latest"] is True
    assert data["created_at"] is not None
    assert data["valid_from"] is not None


def test_2_update_the_item_and_create_v2(
    client: TestClient, test_user: User, session: Session
):
    """2. Update the item and create V2: Editing creates a new version with incremented version number."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # V1
    c1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Data Storage Policy", "content": "V1: Local disk storage."},
        headers=headers,
    )
    assert c1.status_code == 201
    v1_id = c1.json()["id"]

    # V2
    c2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Data Storage Policy", "content": "V2: S3-compatible cloud object storage."},
        headers=headers,
    )
    assert c2.status_code == 200
    v2_data = c2.json()
    assert v2_data["id"] != v1_id
    assert v2_data["root_item_id"] == v1_id
    assert v2_data["version_number"] == 2
    assert v2_data["content"] == "V2: S3-compatible cloud object storage."
    assert v2_data["superseded_by_id"] is None
    assert v2_data["valid_until"] is None
    assert v2_data["is_latest"] is True


def test_3_verify_v1_content_remains_unchanged(
    client: TestClient, test_user: User, session: Session
):
    """3. Verify V1 content remains unchanged: Historical version content is permanently preserved."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    original_title = "Network Topology"
    original_content = "V1: Single VPC with public subnet."
    c1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": original_title, "content": original_content},
        headers=headers,
    )
    v1_id = c1.json()["id"]

    # Update to V2
    c2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Updated Network Topology", "content": "V2: Multi-VPC with private subnets and NAT."},
        headers=headers,
    )
    v2_id = c2.json()["id"]

    # Retrieve V1 directly
    get_v1 = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        headers=headers,
    )
    assert get_v1.status_code == 200
    v1_data = get_v1.json()
    assert v1_data["title"] == original_title
    assert v1_data["content"] == original_content
    assert v1_data["version_number"] == 1
    assert v1_data["superseded_by_id"] == v2_id
    assert v1_data["valid_until"] is not None
    assert v1_data["is_latest"] is False


def test_4_and_5_request_history_before_v2_timestamp_returns_v1_only(
    client: TestClient, test_user: User, session: Session
):
    """
    4. Request history before V2 timestamp.
    5. Return V1 only.
    """
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create V1
    c1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Rate Limit Specs", "content": "V1: 60 req/min."},
        headers=headers,
    )
    v1 = c1.json()
    v1_id = v1["id"]
    v1_timestamp = v1["created_at"]

    # Create V2
    c2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Rate Limit Specs", "content": "V2: 300 req/min with token bucket."},
        headers=headers,
    )
    v2 = c2.json()
    v2_timestamp = v2["created_at"]

    # Request history before V2 timestamp using 'before' parameter
    res_before = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/history",
        params={"before": v2_timestamp},
        headers=headers,
    )
    assert res_before.status_code == 200
    history_before = res_before.json()
    # 5. Return V1 only
    assert len(history_before) == 1
    assert history_before[0]["id"] == v1_id
    assert history_before[0]["version_number"] == 1
    assert history_before[0]["content"] == "V1: 60 req/min."

    # Also test with cutoff set to V1's timestamp
    res_cutoff = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/history",
        params={"cutoff": v1_timestamp},
        headers=headers,
    )
    assert res_cutoff.status_code == 200
    history_cutoff = res_cutoff.json()
    assert len(history_cutoff) == 1
    assert history_cutoff[0]["version_number"] == 1

    # Also test /latest with cutoff before V2 returns V1
    latest_as_of_v1 = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/latest",
        params={"before": v2_timestamp},
        headers=headers,
    )
    assert latest_as_of_v1.status_code == 200
    assert latest_as_of_v1.json()["version_number"] == 1
    assert latest_as_of_v1.json()["id"] == v1_id


def test_6_and_7_request_history_after_v2_timestamp_returns_latest_version(
    client: TestClient, test_user: User, session: Session
):
    """
    6. Request history after V2 timestamp.
    7. Return the appropriate latest version.
    """
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create V1
    c1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Logging Standards", "content": "V1: Print statements."},
        headers=headers,
    )
    v1_id = c1.json()["id"]

    # Create V2
    c2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Logging Standards", "content": "V2: Structured JSON logging."},
        headers=headers,
    )
    v2 = c2.json()
    v2_id = v2["id"]
    v2_timestamp = v2["created_at"]

    # 6. Request history after V2 timestamp
    res_after = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/history",
        params={"cutoff": v2_timestamp},
        headers=headers,
    )
    assert res_after.status_code == 200
    history = res_after.json()

    # 7. Return the appropriate latest version
    assert len(history) == 2
    assert history[0]["version_number"] == 1
    assert history[1]["version_number"] == 2
    assert history[1]["id"] == v2_id
    assert history[1]["content"] == "V2: Structured JSON logging."
    assert history[1]["is_latest"] is True

    # Calling /latest after V2 timestamp returns V2
    latest_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/latest",
        params={"cutoff": v2_timestamp},
        headers=headers,
    )
    assert latest_res.status_code == 200
    assert latest_res.json()["version_number"] == 2
    assert latest_res.json()["id"] == v2_id

    # Calling /as-of after V2 timestamp returns V2
    as_of_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/as-of",
        params={"as_of": v2_timestamp},
        headers=headers,
    )
    assert as_of_res.status_code == 200
    assert as_of_res.json()["version_number"] == 2
    assert as_of_res.json()["id"] == v2_id


def test_8_reject_unauthorized_historical_access(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """8. Reject unauthorized historical access: Enforce workspace boundary on history and previous versions."""
    ws = _get_user_workspace(session, test_user)
    owner_headers = make_auth_headers(test_user)
    non_member_headers = make_auth_headers(second_user)

    # Owner creates V1 and V2
    c1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Confidential Algorithm", "content": "V1: Proprietary model."},
        headers=owner_headers,
    )
    v1_id = c1.json()["id"]

    c2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Confidential Algorithm", "content": "V2: Improved model."},
        headers=owner_headers,
    )
    v2_id = c2.json()["id"]

    # 1. Non-member cannot access history -> 403 Forbidden
    history_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/history",
        headers=non_member_headers,
    )
    assert history_res.status_code == 403
    assert "do not have access" in history_res.json()["detail"]

    # 2. Non-member cannot open previous version V1 -> 403 Forbidden
    v1_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        headers=non_member_headers,
    )
    assert v1_res.status_code == 403

    # 3. Non-member cannot access latest version -> 403 Forbidden
    latest_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/latest",
        headers=non_member_headers,
    )
    assert latest_res.status_code == 403

    # 4. Unauthenticated request -> 401 Unauthorized
    unauth_history = client.get(f"/api/workspaces/{ws.id}/knowledge/{v1_id}/history")
    assert unauth_history.status_code == 401

    unauth_v1 = client.get(f"/api/workspaces/{ws.id}/knowledge/{v1_id}")
    assert unauth_v1.status_code == 401


def test_complete_version_history_and_historical_retrieval_flow(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """
    Unified end-to-end acceptance flow covering all 8 steps:
    1. Create version V1.
    2. Update the item and create V2.
    3. Verify V1 content remains unchanged.
    4. Request history before V2 timestamp.
    5. Return V1 only.
    6. Request history after V2 timestamp.
    7. Return the appropriate latest version.
    8. Reject unauthorized historical access.
    """
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)
    unauthorized_headers = make_auth_headers(second_user)

    # 1. Create version V1
    r1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Caching Architecture", "content": "V1: In-memory dictionary cache."},
        headers=headers,
    )
    assert r1.status_code == 201
    v1 = r1.json()
    v1_id = v1["id"]
    assert v1["version_number"] == 1
    assert v1["is_latest"] is True

    # 2. Update the item and create V2
    r2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Caching Architecture", "content": "V2: Distributed Redis cache with TTL."},
        headers=headers,
    )
    assert r2.status_code == 200
    v2 = r2.json()
    v2_id = v2["id"]
    assert v2["version_number"] == 2
    assert v2["root_item_id"] == v1_id
    assert v2["is_latest"] is True

    # 3. Verify V1 content remains unchanged
    v1_check = client.get(f"/api/workspaces/{ws.id}/knowledge/{v1_id}", headers=headers)
    assert v1_check.status_code == 200
    v1_fetched = v1_check.json()
    assert v1_fetched["content"] == "V1: In-memory dictionary cache."
    assert v1_fetched["version_number"] == 1
    assert v1_fetched["superseded_by_id"] == v2_id
    assert v1_fetched["is_latest"] is False

    # 4. Request history before V2 timestamp
    hist_before_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/history",
        params={"before": v2["created_at"]},
        headers=headers,
    )
    assert hist_before_res.status_code == 200
    hist_before = hist_before_res.json()

    # 5. Return V1 only
    assert len(hist_before) == 1
    assert hist_before[0]["id"] == v1_id
    assert hist_before[0]["version_number"] == 1
    assert hist_before[0]["content"] == "V1: In-memory dictionary cache."

    # 6. Request history after V2 timestamp
    hist_after_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/history",
        params={"cutoff": v2["created_at"]},
        headers=headers,
    )
    assert hist_after_res.status_code == 200
    hist_after = hist_after_res.json()

    # 7. Return the appropriate latest version
    assert len(hist_after) == 2
    latest_in_history = hist_after[-1]
    assert latest_in_history["id"] == v2_id
    assert latest_in_history["version_number"] == 2
    assert latest_in_history["content"] == "V2: Distributed Redis cache with TTL."

    # 8. Reject unauthorized historical access
    unauth_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}/history",
        headers=unauthorized_headers,
    )
    assert unauth_res.status_code == 403
    assert "do not have access" in unauth_res.json()["detail"]
