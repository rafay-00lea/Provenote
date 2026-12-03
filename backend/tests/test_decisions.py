import uuid
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.decision import DecisionStatus
from app.models.user import User
from app.models.workspace import Workspace
from tests.conftest import make_auth_headers

def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws

def test_dm_01_authorized_user_creates_decision_successfully(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    payload = {
        "title": "Select Primary Database Architecture",
        "decision_question": "Which relational database engine should power the temporal knowledge base?",
        "selected_outcome": "Adopt PostgreSQL 16 with SQLModel ORM",
        "rationale": "PostgreSQL provides robust transactional DDL, JSONB support, and mature connection pooling.",
        "status": "proposed",
    }
    response = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json=payload,
        headers=headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == payload["title"]
    assert data["decision_question"] == payload["decision_question"]
    assert data["selected_outcome"] == payload["selected_outcome"]
    assert data["rationale"] == payload["rationale"]
    assert data["status"] == "proposed"
    assert data["workspace_id"] == str(ws.id)
    assert data["created_by"] == str(test_user.id)
    assert "id" in data

def test_dm_02_missing_required_decision_fields_are_rejected(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Missing title
    r1 = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "decision_question": "How to handle cache?",
            "selected_outcome": "Redis",
            "rationale": "Fast in-memory cache",
        },
        headers=headers,
    )
    assert r1.status_code == 422

    # Empty whitespace title
    r2 = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "   ",
            "decision_question": "How to handle cache?",
            "selected_outcome": "Redis",
            "rationale": "Fast in-memory cache",
        },
        headers=headers,
    )
    assert r2.status_code == 422

    # Missing rationale
    r3 = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Cache Policy",
            "decision_question": "How to handle cache?",
            "selected_outcome": "Redis",
        },
        headers=headers,
    )
    assert r3.status_code == 422

def test_dm_03_authorized_user_retrieves_the_decision(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create decision
    create_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Authentication Architecture",
            "decision_question": "Session tokens vs JWT tokens?",
            "selected_outcome": "Stateless JWT with Argon2 password hashing",
            "rationale": "Simplifies backend scaling and aligns with mobile/SPA requirements.",
            "status": "active",
        },
        headers=headers,
    )
    decision_id = create_res.json()["id"]

    # Retrieve decision
    get_res = client.get(
        f"/api/workspaces/{ws.id}/decisions/{decision_id}",
        headers=headers,
    )
    assert get_res.status_code == 200
    data = get_res.json()
    assert data["id"] == decision_id
    assert data["title"] == "Authentication Architecture"
    assert data["status"] == "active"
    assert data["created_by_name"] == test_user.full_name
    assert "evidence" in data
    assert "audit_history" in data

def test_dm_04_decision_can_be_linked_to_an_existing_knowledge_version(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create knowledge item
    k_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Database Benchmarks 2026",
            "content": "PostgreSQL handled 10,000 req/sec in local tests.",
        },
        headers=headers,
    )
    k_item_id = k_res.json()["id"]

    # Create decision
    d_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Production DBMS Selection",
            "decision_question": "Which DBMS handles our throughput?",
            "selected_outcome": "PostgreSQL 16",
            "rationale": "Validated by internal benchmark numbers.",
        },
        headers=headers,
    )
    decision_id = d_res.json()["id"]

    # Attach knowledge version as evidence
    evidence_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/{decision_id}/evidence",
        json={
            "knowledge_version_id": k_item_id,
            "evidence_description": "Empirical benchmark supporting throughput capacity.",
        },
        headers=headers,
    )
    assert evidence_res.status_code == 201
    evidence_data = evidence_res.json()
    assert evidence_data["decision_id"] == decision_id
    assert evidence_data["knowledge_version_id"] == k_item_id
    assert evidence_data["knowledge_item_title"] == "Database Benchmarks 2026"
    assert evidence_data["version_number"] == 1

def test_dm_05_evidence_displays_the_correct_knowledge_version(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create knowledge item Version 1
    k1_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "API Rate Limiting Policy",
            "content": "Version 1: 100 requests per minute per IP.",
        },
        headers=headers,
    )
    v1_id = k1_res.json()["id"]

    # Update knowledge item to Version 2
    k2_res = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={
            "title": "API Rate Limiting Policy",
            "content": "Version 2: 500 requests per minute with API key.",
        },
        headers=headers,
    )
    v2_id = k2_res.json()["id"]

    # Decision A is linked to historical Version 1
    da_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Initial API Gateway Configuration",
            "decision_question": "What rate limit should be deployed initially?",
            "selected_outcome": "Set gateway limit to 100 rpm",
            "rationale": "Followed V1 rate limiting policy.",
        },
        headers=headers,
    )
    da_id = da_res.json()["id"]
    client.post(
        f"/api/workspaces/{ws.id}/decisions/{da_id}/evidence",
        json={"knowledge_version_id": v1_id, "evidence_description": "Initial policy document"},
        headers=headers,
    )

    # Decision B is linked to latest Version 2
    db_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Tiered Gateway Limits",
            "decision_question": "What is the authenticated rate limit?",
            "selected_outcome": "Set gateway limit to 500 rpm",
            "rationale": "Followed V2 rate limiting policy.",
        },
        headers=headers,
    )
    db_id = db_res.json()["id"]
    client.post(
        f"/api/workspaces/{ws.id}/decisions/{db_id}/evidence",
        json={"knowledge_version_id": v2_id, "evidence_description": "Revised policy document"},
        headers=headers,
    )

    # Verify Decision A evidence displays Version 1 and is not latest
    ev_a = client.get(f"/api/workspaces/{ws.id}/decisions/{da_id}/evidence", headers=headers).json()
    assert len(ev_a) == 1
    assert ev_a[0]["knowledge_version_id"] == v1_id
    assert ev_a[0]["version_number"] == 1
    assert ev_a[0]["is_latest_version"] is False

    # Verify Decision B evidence displays Version 2 and is latest
    ev_b = client.get(f"/api/workspaces/{ws.id}/decisions/{db_id}/evidence", headers=headers).json()
    assert len(ev_b) == 1
    assert ev_b[0]["knowledge_version_id"] == v2_id
    assert ev_b[0]["version_number"] == 2
    assert ev_b[0]["is_latest_version"] is True

def test_dm_06_linking_inaccessible_workspace_evidence_is_rejected(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws_a = _get_user_workspace(session, test_user)
    ws_b = _get_user_workspace(session, second_user)
    headers_a = make_auth_headers(test_user)
    headers_b = make_auth_headers(second_user)

    # test_user creates knowledge item in Workspace A
    k_res = client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "Private Research Data", "content": "Confidential lab notes."},
        headers=headers_a,
    )
    ws_a_knowledge_id = k_res.json()["id"]

    # second_user creates decision in Workspace B
    d_res = client.post(
        f"/api/workspaces/{ws_b.id}/decisions/",
        json={
            "title": "External Architecture",
            "decision_question": "Can we link cross-workspace evidence?",
            "selected_outcome": "Attempting illegal link",
            "rationale": "Testing security boundaries.",
        },
        headers=headers_b,
    )
    ws_b_decision_id = d_res.json()["id"]

    # second_user attempts to link Workspace A's knowledge version to Workspace B's decision
    tamper_res = client.post(
        f"/api/workspaces/{ws_b.id}/decisions/{ws_b_decision_id}/evidence",
        json={
            "knowledge_version_id": ws_a_knowledge_id,
            "evidence_description": "Unauthorized cross-workspace link",
        },
        headers=headers_b,
    )
    assert tamper_res.status_code == 400
    assert "Cannot link evidence from another workspace" in tamper_res.json()["detail"]

def test_dm_07_decision_changes_generate_audit_records(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # 1. Create decision
    c_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Hosting Provider",
            "decision_question": "Where should the backend run?",
            "selected_outcome": "Self-hosted Docker",
            "rationale": "Low cost and zero external telemetry.",
        },
        headers=headers,
    )
    d_id = c_res.json()["id"]

    # 2. Update metadata
    client.put(
        f"/api/workspaces/{ws.id}/decisions/{d_id}",
        json={"title": "Hosting Provider - Updated", "selected_outcome": "Docker on Dedicated VM"},
        headers=headers,
    )

    # 3. Update status
    client.patch(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/status",
        json={"status": "active"},
        headers=headers,
    )

    # 4. Attach evidence
    k_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Infrastructure Cost Analysis", "content": "VM costs $20/month."},
        headers=headers,
    )
    client.post(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/evidence",
        json={"knowledge_version_id": k_res.json()["id"], "evidence_description": "Cost sheet"},
        headers=headers,
    )

    # Verify audit history
    h_res = client.get(f"/api/workspaces/{ws.id}/decisions/{d_id}/history", headers=headers)
    assert h_res.status_code == 200
    events = h_res.json()
    assert len(events) == 4
    actions = [e["action"] for e in events]
    assert actions == ["created", "updated", "status_changed", "evidence_attached"]
    assert all(e["changed_by"] == str(test_user.id) for e in events)

def test_dm_08_viewer_cannot_create_or_modify_decisions(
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

    # VIEWER cannot create decision
    c_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Unauthorized Decision",
            "decision_question": "Can viewer create?",
            "selected_outcome": "No",
            "rationale": "RBAC violation",
        },
        headers=viewer_headers,
    )
    assert c_res.status_code == 403

    # Owner creates decision
    d_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Owner Approved Architecture",
            "decision_question": "Core tech stack?",
            "selected_outcome": "FastAPI + React",
            "rationale": "Fast development cycle.",
        },
        headers=owner_headers,
    )
    d_id = d_res.json()["id"]

    # VIEWER cannot update decision
    u_res = client.put(
        f"/api/workspaces/{ws.id}/decisions/{d_id}",
        json={"title": "Hacked Title"},
        headers=viewer_headers,
    )
    assert u_res.status_code == 403

    # VIEWER cannot change status
    s_res = client.patch(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/status",
        json={"status": "revoked"},
        headers=viewer_headers,
    )
    assert s_res.status_code == 403

    # VIEWER CAN read decision details
    r_res = client.get(f"/api/workspaces/{ws.id}/decisions/{d_id}", headers=viewer_headers)
    assert r_res.status_code == 200
    assert r_res.json()["title"] == "Owner Approved Architecture"

def test_dm_09_non_member_cannot_access_another_workspaces_decisions(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws_a = _get_user_workspace(session, test_user)
    headers_a = make_auth_headers(test_user)
    headers_b = make_auth_headers(second_user)

    # Create decision in Workspace A
    d_res = client.post(
        f"/api/workspaces/{ws_a.id}/decisions/",
        json={
            "title": "Confidential Commercial Decision",
            "decision_question": "Pricing model?",
            "selected_outcome": "Freemium",
            "rationale": "Market penetration strategy.",
        },
        headers=headers_a,
    )
    d_id = d_res.json()["id"]

    # Non-member (second_user) attempts to list Workspace A decisions -> 403
    list_res = client.get(f"/api/workspaces/{ws_a.id}/decisions", headers=headers_b)
    assert list_res.status_code == 403
    assert "do not have access" in list_res.json()["detail"]

    # Non-member attempts to read specific decision -> 403
    get_res = client.get(f"/api/workspaces/{ws_a.id}/decisions/{d_id}", headers=headers_b)
    assert get_res.status_code == 403

    # Non-member attempts to update decision -> 403
    put_res = client.put(
        f"/api/workspaces/{ws_a.id}/decisions/{d_id}",
        json={"title": "Malicious Modification"},
        headers=headers_b,
    )
    assert put_res.status_code == 403

def test_dm_10_decision_history_preserves_previous_recorded_changes(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # 1. Create decision
    d = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "State Management Policy",
            "decision_question": "How to handle frontend state?",
            "selected_outcome": "React Context",
            "rationale": "Simple and lightweight for MVP scope.",
            "status": "proposed",
        },
        headers=headers,
    ).json()
    d_id = d["id"]

    # 2. Update metadata
    client.put(
        f"/api/workspaces/{ws.id}/decisions/{d_id}",
        json={"selected_outcome": "React Context + Custom Hooks"},
        headers=headers,
    )

    # 3. Transition to under_review
    client.patch(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/status",
        json={"status": "under_review"},
        headers=headers,
    )

    # 4. Transition to active
    client.patch(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/status",
        json={"status": "active"},
        headers=headers,
    )

    # Retrieve decision history
    history_res = client.get(f"/api/workspaces/{ws.id}/decisions/{d_id}/history", headers=headers)
    assert history_res.status_code == 200
    history = history_res.json()
    assert len(history) == 4

    assert history[0]["action"] == "created"
    assert "proposed" in history[0]["details"]

    assert history[1]["action"] == "updated"
    assert "selected_outcome" in history[1]["details"]

    assert history[2]["action"] == "status_changed"
    assert "proposed' to 'under_review" in history[2]["details"]

    assert history[3]["action"] == "status_changed"
    assert "under_review' to 'active" in history[3]["details"]

    # Verify timestamps are ordered chronologically
    for i in range(len(history) - 1):
        assert history[i]["created_at"] <= history[i + 1]["created_at"]
