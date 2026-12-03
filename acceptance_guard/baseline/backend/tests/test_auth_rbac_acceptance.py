import logging
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace
from tests.conftest import make_auth_headers

def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws

def test_fixed_1_valid_login_succeeds(client: TestClient, test_user: User):
    """FIXED ACCEPTANCE TEST 1: Valid login succeeds."""
    response = client.post(
        "/api/auth/login",
        json={"email": test_user.email, "password": "ValidPassword123!"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert len(data["access_token"]) > 20

def test_fixed_2_invalid_password_is_rejected(client: TestClient, test_user: User):
    """FIXED ACCEPTANCE TEST 2: Invalid password is rejected."""
    response = client.post(
        "/api/auth/login",
        json={"email": test_user.email, "password": "WrongPassword999!"},
    )
    assert response.status_code == 401
    assert "Incorrect email or password" in response.json()["detail"]

def test_fixed_3_unauthenticated_protected_requests_are_rejected(client: TestClient):
    """FIXED ACCEPTANCE TEST 3: Unauthenticated protected requests are rejected."""
    # 1. No Authorization header
    r_no_auth = client.get("/api/auth/me")
    assert r_no_auth.status_code == 401
    assert "not provided" in r_no_auth.json()["detail"]

    # 2. Invalid Bearer token
    r_bad_token = client.get("/api/workspaces/", headers={"Authorization": "Bearer bad.token.here"})
    assert r_bad_token.status_code == 401
    assert "Invalid or expired" in r_bad_token.json()["detail"]

    # 3. Protected creation without token
    r_create_no_auth = client.post("/api/workspaces/", json={"name": "No Auth Lab"})
    assert r_create_no_auth.status_code == 401

def test_fixed_4_workspace_a_users_cannot_read_workspace_b_records(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """FIXED ACCEPTANCE TEST 4: Workspace A users cannot read Workspace B records."""
    ws_b = _get_user_workspace(session, second_user)
    headers_b = make_auth_headers(second_user)
    headers_a = make_auth_headers(test_user)

    # User B creates knowledge item in Workspace B
    k_res = client.post(
        f"/api/workspaces/{ws_b.id}/knowledge/",
        json={"title": "Workspace B Knowledge", "content": "Confidential B documentation."},
        headers=headers_b,
    )
    k_id = k_res.json()["id"]

    # User B creates decision in Workspace B
    d_res = client.post(
        f"/api/workspaces/{ws_b.id}/decisions/",
        json={
            "title": "Workspace B Decision",
            "decision_question": "Should B adopt Microservices?",
            "selected_outcome": "Modular Monolith",
            "rationale": "Team constraints.",
        },
        headers=headers_b,
    )
    d_id = d_res.json()["id"]

    # User A (Workspace A) attempts to READ Workspace B records
    r1 = client.get(f"/api/workspaces/{ws_b.id}", headers=headers_a)
    assert r1.status_code == 403
    assert "do not have access" in r1.json()["detail"]

    r2 = client.get(f"/api/workspaces/{ws_b.id}/knowledge/", headers=headers_a)
    assert r2.status_code == 403

    r3 = client.get(f"/api/workspaces/{ws_b.id}/knowledge/{k_id}", headers=headers_a)
    assert r3.status_code == 403

    r4 = client.get(f"/api/workspaces/{ws_b.id}/decisions", headers=headers_a)
    assert r4.status_code == 403

    r5 = client.get(f"/api/workspaces/{ws_b.id}/decisions/{d_id}", headers=headers_a)
    assert r5.status_code == 403

def test_fixed_5_workspace_a_users_cannot_modify_workspace_b_records(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """FIXED ACCEPTANCE TEST 5: Workspace A users cannot modify Workspace B records."""
    ws_b = _get_user_workspace(session, second_user)
    headers_b = make_auth_headers(second_user)
    headers_a = make_auth_headers(test_user)

    # Setup records in Workspace B
    k_res = client.post(
        f"/api/workspaces/{ws_b.id}/knowledge/",
        json={"title": "Workspace B Initial Doc", "content": "Initial content"},
        headers=headers_b,
    )
    k_id = k_res.json()["id"]

    d_res = client.post(
        f"/api/workspaces/{ws_b.id}/decisions/",
        json={
            "title": "Workspace B Tech Stack",
            "decision_question": "Framework?",
            "selected_outcome": "FastAPI",
            "rationale": "High performance.",
        },
        headers=headers_b,
    )
    d_id = d_res.json()["id"]

    # User A attempts to MODIFY Workspace B metadata
    r_patch_ws = client.patch(
        f"/api/workspaces/{ws_b.id}",
        json={"name": "Hacked Workspace Title"},
        headers=headers_a,
    )
    assert r_patch_ws.status_code == 403

    # User A attempts to CREATE a knowledge item in Workspace B
    r_create_k = client.post(
        f"/api/workspaces/{ws_b.id}/knowledge/",
        json={"title": "Injected Document", "content": "Unauthorized injection"},
        headers=headers_a,
    )
    assert r_create_k.status_code == 403

    # User A attempts to UPDATE a knowledge item in Workspace B
    r_update_k = client.put(
        f"/api/workspaces/{ws_b.id}/knowledge/{k_id}",
        json={"title": "Tampered Doc", "content": "Tampered content"},
        headers=headers_a,
    )
    assert r_update_k.status_code == 403

    # User A attempts to CREATE a decision in Workspace B
    r_create_d = client.post(
        f"/api/workspaces/{ws_b.id}/decisions/",
        json={
            "title": "Injected Decision",
            "decision_question": "Question?",
            "selected_outcome": "Outcome",
            "rationale": "Rationale",
        },
        headers=headers_a,
    )
    assert r_create_d.status_code == 403

    # User A attempts to UPDATE a decision in Workspace B
    r_update_d = client.put(
        f"/api/workspaces/{ws_b.id}/decisions/{d_id}",
        json={"title": "Tampered Decision"},
        headers=headers_a,
    )
    assert r_update_d.status_code == 403

    # User A attempts to CHANGE decision status in Workspace B
    r_status_d = client.patch(
        f"/api/workspaces/{ws_b.id}/decisions/{d_id}/status",
        json={"status": "revoked"},
        headers=headers_a,
    )
    assert r_status_d.status_code == 403

def test_fixed_6_unauthorized_actions_are_logged(
    client: TestClient, test_user: User, second_user: User, session: Session, caplog: pytest.LogCaptureFixture
):
    """FIXED ACCEPTANCE TEST 6: Unauthorized actions are logged."""
    ws_b = _get_user_workspace(session, second_user)
    headers_a = make_auth_headers(test_user)

    with caplog.at_level(logging.WARNING, logger="security"):
        # 1. Unauthenticated request -> should trigger authentication warning
        client.get("/api/auth/me")

        # 2. Failed login attempt -> should trigger login warning
        client.post(
            "/api/auth/login",
            json={"email": test_user.email, "password": "WrongPassword!"},
        )

        # 3. Cross-workspace unauthorized access -> should trigger workspace access warning
        client.get(f"/api/workspaces/{ws_b.id}", headers=headers_a)

    warning_messages = [record.message for record in caplog.records if record.levelno >= logging.WARNING]
    assert len(warning_messages) >= 3

    # Verify specific log contents
    assert any("Authentication failed" in msg for msg in warning_messages)
    assert any("Failed login attempt" in msg for msg in warning_messages)
    assert any("Unauthorized workspace access" in msg for msg in warning_messages)
