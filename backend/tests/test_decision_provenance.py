"""
Module: Decision Records & Evidence Provenance — Acceptance Tests
Tests: DR-01 through DR-07

These tests verify decision record creation, validation, evidence linking,
display of creator/timestamps, cross-workspace rejection, and audit history.
"""
import uuid
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_dr01_create_decision_with_valid_required_fields(
    client: TestClient, test_user: User, session: Session
):
    """DR-01: Create a decision with valid required fields."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    payload = {
        "title": "Select Authentication Protocol",
        "decision_question": "Which authentication mechanism should we use for the API?",
        "selected_outcome": "JWT with Argon2 password hashing",
        "rationale": "Stateless tokens simplify horizontal scaling and work well with SPAs.",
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
    assert data["owner_id"] == str(test_user.id)
    assert data["decision_date"] is not None
    assert "id" in data
    assert "created_at" in data
    assert "updated_at" in data


def test_dr02_reject_decision_with_missing_required_fields(
    client: TestClient, test_user: User, session: Session
):
    """DR-02: Reject a decision with missing required fields."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Missing title
    r1 = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "decision_question": "Should we use NoSQL?",
            "selected_outcome": "No",
            "rationale": "Relational fits our model.",
        },
        headers=headers,
    )
    assert r1.status_code == 422

    # Missing rationale
    r2 = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Cache Policy",
            "decision_question": "Redis or Memcached?",
            "selected_outcome": "Redis",
        },
        headers=headers,
    )
    assert r2.status_code == 422

    # Whitespace-only title
    r3 = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "   ",
            "decision_question": "Cache?",
            "selected_outcome": "Redis",
            "rationale": "Fast.",
        },
        headers=headers,
    )
    assert r3.status_code == 422

    # Missing decision_question
    r4 = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Some Decision",
            "selected_outcome": "Something",
            "rationale": "Because reasons.",
        },
        headers=headers,
    )
    assert r4.status_code == 422


def test_dr03_attach_accessible_evidence(
    client: TestClient, test_user: User, session: Session
):
    """DR-03: Attach accessible evidence (a knowledge version from the same workspace)."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create knowledge item
    k_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Database Benchmarks", "content": "PostgreSQL handled 10K req/sec."},
        headers=headers,
    )
    assert k_res.status_code == 201
    k_id = k_res.json()["id"]

    # Create decision
    d_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "DBMS Selection",
            "decision_question": "Which DBMS for production?",
            "selected_outcome": "PostgreSQL 16",
            "rationale": "Validated by benchmark data.",
        },
        headers=headers,
    )
    d_id = d_res.json()["id"]

    # Attach knowledge version as evidence with a relationship label
    ev_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/evidence",
        json={
            "knowledge_version_id": k_id,
            "evidence_description": "Benchmark results supporting throughput.",
            "relationship_label": "supports",
        },
        headers=headers,
    )
    assert ev_res.status_code == 201
    ev = ev_res.json()
    assert ev["decision_id"] == d_id
    assert ev["knowledge_version_id"] == k_id
    assert ev["knowledge_item_title"] == "Database Benchmarks"
    assert ev["version_number"] == 1
    assert ev["relationship_label"] == "supports"
    assert ev["evidence_description"] == "Benchmark results supporting throughput."


def test_dr04_display_linked_evidence(
    client: TestClient, test_user: User, session: Session
):
    """DR-04: Display linked evidence with correct version details."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create knowledge V1 and V2
    k1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Rate Limiting Policy", "content": "V1: 100 rpm per IP."},
        headers=headers,
    ).json()
    v1_id = k1["id"]

    k2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={"title": "Rate Limiting Policy", "content": "V2: 500 rpm with API key."},
        headers=headers,
    ).json()
    v2_id = k2["id"]

    # Decision linked to V1
    d_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Initial Rate Limit Config",
            "decision_question": "What default rate limit?",
            "selected_outcome": "100 rpm",
            "rationale": "Based on V1 policy.",
        },
        headers=headers,
    )
    d_id = d_res.json()["id"]

    client.post(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/evidence",
        json={"knowledge_version_id": v1_id, "evidence_description": "Original policy", "relationship_label": "justifies"},
        headers=headers,
    )

    # Retrieve evidence list
    ev_list = client.get(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/evidence",
        headers=headers,
    ).json()
    assert len(ev_list) == 1
    assert ev_list[0]["knowledge_version_id"] == v1_id
    assert ev_list[0]["version_number"] == 1
    assert ev_list[0]["is_latest_version"] is False  # V2 superseded V1
    assert ev_list[0]["relationship_label"] == "justifies"
    assert ev_list[0]["knowledge_item_title"] == "Rate Limiting Policy"

    # Retrieve full decision detail — evidence should also appear there
    detail = client.get(
        f"/api/workspaces/{ws.id}/decisions/{d_id}",
        headers=headers,
    ).json()
    assert len(detail["evidence"]) == 1
    assert detail["evidence"][0]["knowledge_version_id"] == v1_id


def test_dr05_display_creator_and_recorded_timestamp(
    client: TestClient, test_user: User, session: Session
):
    """DR-05: Display creator and recorded timestamp on decision detail."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    d_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Logging Framework",
            "decision_question": "Which logging library?",
            "selected_outcome": "Python stdlib logging",
            "rationale": "No extra dependency and sufficient for MVP.",
        },
        headers=headers,
    )
    assert d_res.status_code == 201
    d_id = d_res.json()["id"]

    # Get full detail
    detail = client.get(
        f"/api/workspaces/{ws.id}/decisions/{d_id}",
        headers=headers,
    ).json()

    # Creator info
    assert detail["created_by"] == str(test_user.id)
    assert detail["created_by_name"] == test_user.full_name

    # Timestamps
    assert detail["created_at"] is not None
    assert detail["updated_at"] is not None
    assert detail["decision_date"] is not None

    # Audit history shows creation event with the creator
    assert len(detail["audit_history"]) >= 1
    creation_event = detail["audit_history"][0]
    assert creation_event["action"] == "created"
    assert creation_event["changed_by"] == str(test_user.id)
    assert creation_event["changed_by_name"] == test_user.full_name
    assert creation_event["created_at"] is not None


def test_dr06_reject_unauthorized_evidence_references(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """DR-06: Reject unauthorized evidence references (cross-workspace linking)."""
    ws_a = _get_user_workspace(session, test_user)
    ws_b = _get_user_workspace(session, second_user)
    headers_a = make_auth_headers(test_user)
    headers_b = make_auth_headers(second_user)

    # test_user creates knowledge in Workspace A
    k_res = client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "Private Research Notes", "content": "Confidential."},
        headers=headers_a,
    )
    ws_a_kid = k_res.json()["id"]

    # second_user creates decision in Workspace B
    d_res = client.post(
        f"/api/workspaces/{ws_b.id}/decisions/",
        json={
            "title": "Cross-Workspace Test",
            "decision_question": "Can we reference outside evidence?",
            "selected_outcome": "Attempting unauthorized link",
            "rationale": "Testing boundary.",
        },
        headers=headers_b,
    )
    ws_b_did = d_res.json()["id"]

    # Attempt to link Workspace A's knowledge to Workspace B's decision → rejected
    tamper = client.post(
        f"/api/workspaces/{ws_b.id}/decisions/{ws_b_did}/evidence",
        json={
            "knowledge_version_id": ws_a_kid,
            "evidence_description": "Unauthorized cross-workspace link",
        },
        headers=headers_b,
    )
    assert tamper.status_code == 400
    assert "Cannot link evidence from another workspace" in tamper.json()["detail"]

    # Linking non-existent knowledge version → rejected
    fake_id = str(uuid.uuid4())
    missing = client.post(
        f"/api/workspaces/{ws_b.id}/decisions/{ws_b_did}/evidence",
        json={
            "knowledge_version_id": fake_id,
            "evidence_description": "Ghost reference",
        },
        headers=headers_b,
    )
    assert missing.status_code == 404
    assert "not found" in missing.json()["detail"]


def test_dr07_preserve_original_decision_history_when_changes_occur(
    client: TestClient, test_user: User, session: Session
):
    """DR-07: Preserve the original decision history when changes occur."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # 1. Create decision
    d = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Deployment Strategy",
            "decision_question": "Docker Compose or Kubernetes?",
            "selected_outcome": "Docker Compose",
            "rationale": "Simpler for MVP with limited resources.",
            "status": "proposed",
        },
        headers=headers,
    ).json()
    d_id = d["id"]

    # 2. Update metadata
    client.put(
        f"/api/workspaces/{ws.id}/decisions/{d_id}",
        json={"selected_outcome": "Docker Compose + CI/CD Pipeline"},
        headers=headers,
    )

    # 3. Change status to active
    client.patch(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/status",
        json={"status": "active"},
        headers=headers,
    )

    # 4. Attach evidence
    k_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Infra Cost Analysis", "content": "VM costs $20/month."},
        headers=headers,
    )
    client.post(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/evidence",
        json={"knowledge_version_id": k_res.json()["id"], "evidence_description": "Cost data"},
        headers=headers,
    )

    # Verify audit history
    h_res = client.get(
        f"/api/workspaces/{ws.id}/decisions/{d_id}/history",
        headers=headers,
    )
    assert h_res.status_code == 200
    events = h_res.json()
    assert len(events) == 4

    actions = [e["action"] for e in events]
    assert actions == ["created", "updated", "status_changed", "evidence_attached"]

    # Every event has the correct actor
    assert all(e["changed_by"] == str(test_user.id) for e in events)

    # Events are chronologically ordered
    for i in range(len(events) - 1):
        assert events[i]["created_at"] <= events[i + 1]["created_at"]

    # First event preserves original creation details
    assert "proposed" in events[0]["details"]

    # Update event records what changed
    assert "selected_outcome" in events[1]["details"]

    # Status change event records transition
    assert "proposed" in events[2]["details"]
    assert "active" in events[2]["details"]
