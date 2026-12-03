from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers

def test_health_endpoint(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "project" in data

def test_register_user_success(client: TestClient, session: Session):
    payload = {
        "email": "researcher@university.edu",
        "full_name": "Dr. Elena Rostova",
        "password": "SecurePassword456!",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "researcher@university.edu"
    assert data["full_name"] == "Dr. Elena Rostova"
    assert "id" in data
    assert "password" not in data
    assert "hashed_password" not in data

    # Verify user exists in database
    user = session.exec(select(User).where(User.email == "researcher@university.edu")).first()
    assert user is not None
    assert user.is_active is True

    # Verify default personal workspace was created for the user
    workspaces = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).all()
    assert len(workspaces) == 1
    assert "Personal Workspace" in workspaces[0].name
    assert workspaces[0].type == "personal"

    # Verify user is owner member of that workspace
    member = session.exec(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspaces[0].id,
            WorkspaceMember.user_id == user.id,
        )
    ).first()
    assert member is not None
    assert member.role == WorkspaceRole.OWNER.value

def test_register_user_duplicate_email(client: TestClient):
    payload = {
        "email": "duplicate@university.edu",
        "full_name": "First User",
        "password": "Password123!",
    }
    r1 = client.post("/api/auth/register", json=payload)
    assert r1.status_code == 201

    r2 = client.post("/api/auth/register", json=payload)
    assert r2.status_code == 409
    assert "already exists" in r2.json()["detail"]

def test_register_user_validation_errors(client: TestClient):
    # Short password (< 8 chars)
    r1 = client.post("/api/auth/register", json={
        "email": "valid@email.com",
        "full_name": "Valid Name",
        "password": "short",
    })
    assert r1.status_code == 422

    # Invalid email
    r2 = client.post("/api/auth/register", json={
        "email": "not-an-email",
        "full_name": "Valid Name",
        "password": "ValidPassword123!",
    })
    assert r2.status_code == 422

    # Empty name
    r3 = client.post("/api/auth/register", json={
        "email": "name@email.com",
        "full_name": "   ",
        "password": "ValidPassword123!",
    })
    assert r3.status_code == 422

def test_login_success(client: TestClient, test_user: User):
    response = client.post("/api/auth/login", json={
        "email": "alice@example.com",
        "password": "ValidPassword123!",
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"

def test_login_wrong_password(client: TestClient, test_user: User):
    response = client.post("/api/auth/login", json={
        "email": "alice@example.com",
        "password": "IncorrectPassword999!",
    })
    assert response.status_code == 401
    assert "Incorrect email or password" in response.json()["detail"]

def test_login_nonexistent_user(client: TestClient):
    response = client.post("/api/auth/login", json={
        "email": "nobody@example.com",
        "password": "SomePassword123!",
    })
    assert response.status_code == 401

def test_get_me_authenticated(client: TestClient, test_user: User):
    headers = make_auth_headers(test_user)
    response = client.get("/api/auth/me", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == test_user.email
    assert data["full_name"] == test_user.full_name
    assert data["id"] == str(test_user.id)

def test_get_me_unauthorized(client: TestClient):
    # No header
    r1 = client.get("/api/auth/me")
    assert r1.status_code == 401

    # Invalid token
    r2 = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.token.here"})
    assert r2.status_code == 401
