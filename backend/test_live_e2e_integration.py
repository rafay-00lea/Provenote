"""
Live End-to-End Integration Verification against PostgreSQL.
Verifies all 12 target items using real database persistence.
"""
import uuid
import datetime
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.main import app
from app.core.db import engine
from app.models.user import User
from app.models.workspace import Workspace
from app.models.knowledge import KnowledgeItem
from app.models.decision import DecisionRecord
from app.models.review import ReviewFlag

def run_integration_verification():
    client = TestClient(app)
    results = {}

    print("=== STARTING 12-POINT LIVE INTEGRATION VERIFICATION ===")

    # Generate unique test email identifiers
    uid = uuid.uuid4().hex[:8]
    email_a = f"alice_{uid}@example.com"
    email_b = f"bob_{uid}@example.com"
    password = "IntegrationPassword123!"

    # 1. Registration and login
    print("\n[1] Verifying Registration and Login...")
    reg_resp = client.post("/api/auth/register", json={
        "email": email_a,
        "full_name": "Alice Integration",
        "password": password,
    })
    assert reg_resp.status_code == 201, f"Reg failed: {reg_resp.text}"
    user_a_data = reg_resp.json()
    user_a_id = user_a_data["id"]

    # Login with valid password
    login_resp = client.post("/api/auth/login", json={
        "email": email_a,
        "password": password,
    })
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    token_a = login_resp.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Verify invalid login fails
    bad_login = client.post("/api/auth/login", json={
        "email": email_a,
        "password": "WrongPassword999!",
    })
    assert bad_login.status_code == 401
    results["1_registration_and_login"] = "PASS"
    print("  -> PASS: Registration succeeds, valid login returns JWT, invalid password returns 401.")

    # 2. Personal workspace
    print("\n[2] Verifying Personal Workspace...")
    ws_resp = client.get("/api/workspaces/", headers=headers_a)
    assert ws_resp.status_code == 200
    workspaces = ws_resp.json()
    personal_ws = next((w for w in workspaces if w.get("type") == "personal"), None)
    assert personal_ws is not None, "Personal workspace was not created automatically"
    ws_a_id = personal_ws["id"]
    results["2_personal_workspace"] = "PASS"
    print(f"  -> PASS: User automatically provisioned with personal workspace '{personal_ws['name']}' (ID: {ws_a_id}).")

    # 3. Team workspace access boundaries
    print("\n[3] Verifying Team Workspace Access Boundaries...")
    team_resp = client.post("/api/workspaces/", headers=headers_a, json={
        "name": f"Team Alpha {uid}",
        "description": "Cross-functional architecture workspace",
        "type": "team",
    })
    assert team_resp.status_code == 201
    team_ws_id = team_resp.json()["id"]

    # Register User B
    reg_b = client.post("/api/auth/register", json={
        "email": email_b,
        "full_name": "Bob Reviewer",
        "password": password,
    })
    assert reg_b.status_code == 201
    user_b_id = reg_b.json()["id"]
    login_b = client.post("/api/auth/login", json={"email": email_b, "password": password})
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    # User B should NOT be able to access Team Alpha before being added
    unauth_ws = client.get(f"/api/workspaces/{team_ws_id}", headers=headers_b)
    assert unauth_ws.status_code == 403, f"Expected 403 for non-member, got {unauth_ws.status_code}"

    # Add User B as Viewer
    add_member = client.post(f"/api/workspaces/{team_ws_id}/members", headers=headers_a, json={
        "email": email_b,
        "role": "viewer",
    })
    assert add_member.status_code == 201

    # User B can now read workspace
    view_ws = client.get(f"/api/workspaces/{team_ws_id}", headers=headers_b)
    assert view_ws.status_code == 200

    # User B as Viewer CANNOT create knowledge items in team workspace
    viewer_create = client.post(f"/api/workspaces/{team_ws_id}/knowledge/", headers=headers_b, json={
        "title": "Unauthorized Item",
        "content": "Viewer should be blocked",
    })
    assert viewer_create.status_code == 403, f"Expected 403 for viewer create, got {viewer_create.status_code}"
    results["3_team_workspace_boundaries"] = "PASS"
    print("  -> PASS: Non-members blocked with 403; Viewers can read but cannot create records.")

    # 4. Knowledge creation and editing
    print("\n[4] Verifying Knowledge Creation and Editing...")
    # Missing title validation
    fail_k = client.post(f"/api/workspaces/{team_ws_id}/knowledge/", headers=headers_a, json={
        "title": "",
        "content": "No title provided",
    })
    assert fail_k.status_code in (400, 422), "Title validation failed"

    # Create valid knowledge item (V1)
    past_date = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)).isoformat()
    create_k = client.post(f"/api/workspaces/{team_ws_id}/knowledge/", headers=headers_a, json={
        "title": "Database Engine Architectural Specification",
        "content": "PostgreSQL 16 was selected for ACID compliance and JSONB semi-structured indexing.",
        "tags": ["database", "postgres", "storage"],
        "source_references": ["RFC-204", "https://postgresql.org"],
        "review_date": past_date,
    })
    assert create_k.status_code == 201
    k_v1 = create_k.json()
    k_v1_id = k_v1["id"]
    assert k_v1["version_number"] == 1
    results["4_knowledge_creation_and_editing"] = "PASS"
    print("  -> PASS: Required title validation enforced; Knowledge item created as version 1.")

    # 5. Immutable version history
    print("\n[5] Verifying Immutable Version History...")
    # Edit knowledge item -> creates V2
    edit_k = client.put(f"/api/workspaces/{team_ws_id}/knowledge/{k_v1_id}", headers=headers_a, json={
        "title": "Database Engine Architectural Specification",
        "content": "PostgreSQL 16 with SQLModel ORM and Alembic transactional migrations.",
        "tags": ["database", "postgres", "sqlmodel", "orm"],
        "source_references": ["RFC-204", "RFC-305"],
    })
    assert edit_k.status_code == 200
    k_v2 = edit_k.json()
    k_v2_id = k_v2["id"]
    assert k_v2["version_number"] == 2
    assert k_v2_id != k_v1_id, "New version must have unique primary key"

    # Verify V1 content remains untouched in database
    get_v1 = client.get(f"/api/workspaces/{team_ws_id}/knowledge/{k_v1_id}", headers=headers_a)
    assert get_v1.status_code == 200
    assert "ACID compliance and JSONB semi-structured indexing" in get_v1.json()["content"]
    assert get_v1.json()["superseded_by_id"] == k_v2_id

    # Verify version history chronological retrieval
    hist_resp = client.get(f"/api/workspaces/{team_ws_id}/knowledge/{k_v2_id}/history", headers=headers_a)
    assert hist_resp.status_code == 200
    hist_items = hist_resp.json()
    assert len(hist_items) >= 2
    results["5_immutable_version_history"] = "PASS"
    print(f"  -> PASS: V1 is immutable (preserved in DB with superseded_by_id={k_v2_id}); V2 has new content; history returns both versions.")

    # 6. Decision creation
    print("\n[6] Verifying Decision Creation...")
    dec_date = datetime.datetime.now(datetime.timezone.utc).isoformat()
    # Reject missing required fields
    bad_dec = client.post(f"/api/workspaces/{team_ws_id}/decisions/", headers=headers_a, json={
        "question": "",
        "outcome": "",
    })
    assert bad_dec.status_code in (400, 422)

    create_dec = client.post(f"/api/workspaces/{team_ws_id}/decisions/", headers=headers_a, json={
        "title": "Select Database Engine",
        "decision_question": "Which database engine should be used for the system?",
        "selected_outcome": "Adopt PostgreSQL 16 with SQLModel ORM",
        "rationale": "PostgreSQL provides robust transaction semantics, schema migration support via Alembic, and strong data consistency.",
        "owner_id": user_a_id,
        "decision_date": dec_date,
        "status": "active",
    })
    assert create_dec.status_code == 201, f"Failed create decision: {create_dec.text}"
    dec_data = create_dec.json()
    dec_id = dec_data["id"]
    assert dec_data["decision_question"] == "Which database engine should be used for the system?"
    assert dec_data["status"] == "active"
    results["6_decision_creation"] = "PASS"
    print(f"  -> PASS: Required fields enforced; Decision created with active status (ID: {dec_id}).")

    # 7. Evidence provenance
    print("\n[7] Verifying Evidence Provenance...")
    # Link knowledge version 1 as evidence
    ev_resp = client.post(f"/api/workspaces/{team_ws_id}/decisions/{dec_id}/evidence", headers=headers_a, json={
        "knowledge_version_id": k_v1_id,
        "relationship_label": "supports",
        "evidence_description": "ACID compliance and JSONB semi-structured indexing.",
    })
    assert ev_resp.status_code == 201, f"Failed to attach evidence: {ev_resp.text}"
    ev_data = ev_resp.json()
    assert ev_data["relationship_label"] == "supports"
    assert ev_data["knowledge_version_id"] == k_v1_id
    assert ev_data["created_at"] is not None

    # List evidence for decision
    ev_list = client.get(f"/api/workspaces/{team_ws_id}/decisions/{dec_id}/evidence", headers=headers_a)
    assert ev_list.status_code == 200
    assert len(ev_list.json()) >= 1
    results["7_evidence_provenance"] = "PASS"
    print("  -> PASS: Evidence linked with relationship_label='supports', creator and recorded timestamp stored.")

    # 8. Historical retrieval
    print("\n[8] Verifying Historical Retrieval...")
    # Request history before V2 timestamp using 'before' parameter
    v2_timestamp = k_v2["created_at"]
    hist_before = client.get(
        f"/api/workspaces/{team_ws_id}/knowledge/{k_v1_id}/history",
        params={"before": v2_timestamp},
        headers=headers_a,
    )
    assert hist_before.status_code == 200
    items_before = hist_before.json()
    assert len(items_before) == 1
    assert items_before[0]["version_number"] == 1
    assert "ACID compliance and JSONB" in items_before[0]["content"]

    # Request latest version
    latest_resp = client.get(
        f"/api/workspaces/{team_ws_id}/knowledge/{k_v1_id}/latest",
        headers=headers_a,
    )
    assert latest_resp.status_code == 200
    assert latest_resp.json()["version_number"] == 2
    results["8_historical_retrieval"] = "PASS"
    print("  -> PASS: Cutoff before V2 returns V1 only; latest request returns V2.")

    # 9. AI answers with citations
    print("\n[9] Verifying AI Answers with Citations...")
    ai_resp = client.post(f"/api/workspaces/{team_ws_id}/ai/query", headers=headers_a, json={
        "question": "What database engine was selected for PostgreSQL?",
    })
    assert ai_resp.status_code == 200
    ai_json = ai_resp.json()
    assert ai_json["has_sufficient_evidence"] is True
    assert len(ai_json["citations"]) >= 1
    citation = ai_json["citations"][0]
    assert citation["workspace_id"] == team_ws_id
    assert "PostgreSQL" in ai_json["answer"]
    results["9_ai_answers_with_citations"] = "PASS"
    print(f"  -> PASS: Evidence-based answer returned citing '{citation['title']}' v{citation['version_number']}.")

    # 10. Insufficient-evidence handling
    print("\n[10] Verifying Insufficient-Evidence Handling...")
    ai_insufficient = client.post(f"/api/workspaces/{team_ws_id}/ai/query", headers=headers_a, json={
        "question": "What is the quantum encryption protocol key length?",
    })
    assert ai_insufficient.status_code == 200
    ai_bad_json = ai_insufficient.json()
    assert ai_bad_json["has_sufficient_evidence"] is False
    assert "Insufficient evidence" in ai_bad_json["answer"]
    assert len(ai_bad_json["citations"]) == 0

    # Ensure records from another workspace never enter retrieval
    ai_cross_ws = client.post(f"/api/workspaces/{ws_a_id}/ai/query", headers=headers_a, json={
        "question": "What database engine was selected for PostgreSQL?",
    })
    assert ai_cross_ws.status_code == 200
    # User A personal workspace does not have that record
    assert ai_cross_ws.json()["has_sufficient_evidence"] is False
    results["10_insufficient_evidence_handling"] = "PASS"
    print("  -> PASS: Unsupported question yields 'Insufficient evidence'; cross-workspace records never enter retrieval.")

    # 11. Staleness indicators
    print("\n[11] Verifying Staleness Indicators...")
    # Scan for stale records in team workspace
    scan_resp = client.get(f"/api/workspaces/{team_ws_id}/reviews/stale", headers=headers_a)
    assert scan_resp.status_code == 200
    stale_flags = scan_resp.json()
    assert len(stale_flags) >= 1
    stale_flag = stale_flags[0]
    assert stale_flag["flag_type"] == "stale"
    assert "past due" in stale_flag["reason"].lower() or "overdue" in stale_flag["reason"].lower()

    # Dismiss stale flag via action endpoint
    dismiss_resp = client.post(
        f"/api/workspaces/{team_ws_id}/reviews/{stale_flag['id']}/action",
        headers=headers_a,
        json={"action": "dismiss", "notes": "Reviewed and acknowledged."},
    )
    assert dismiss_resp.status_code == 200
    assert dismiss_resp.json()["status"] == "dismissed"

    # Verify action log was recorded
    history_resp = client.get(f"/api/workspaces/{team_ws_id}/reviews/{stale_flag['id']}/history", headers=headers_a)
    assert history_resp.status_code == 200
    assert len(history_resp.json()) >= 1
    assert history_resp.json()[0]["action"] == "dismiss"
    results["11_staleness_indicators"] = "PASS"
    print(f"  -> PASS: Overdue review date generated stale flag; dismissing recorded review action log by user.")

    # 12. Error handling
    print("\n[12] Verifying Controlled Error Handling...")
    # Unauthenticated request
    no_auth = client.get("/api/workspaces/")
    assert no_auth.status_code == 401, f"Expected 401, got {no_auth.status_code}"

    # Invalid token
    bad_token = client.get("/api/workspaces/", headers={"Authorization": "Bearer badtoken"})
    assert bad_token.status_code == 401

    # Non-existent resource
    fake_id = uuid.uuid4()
    not_found = client.get(f"/api/workspaces/{team_ws_id}/knowledge/{fake_id}", headers=headers_a)
    assert not_found.status_code == 404

    # Unauthorized modification by viewer
    unauth_mod = client.put(f"/api/workspaces/{team_ws_id}/knowledge/{k_v2_id}", headers=headers_b, json={
        "title": "Hacked Title",
        "content": "Malicious payload",
    })
    assert unauth_mod.status_code == 403
    results["12_error_handling"] = "PASS"
    print("  -> PASS: 401 for missing/invalid token, 404 for non-existent resource, 403 for unauthorized viewer edits.")

    # Database verification
    print("\n[DB] Verifying Database Row Persistence in PostgreSQL...")
    with Session(engine) as session:
        db_user = session.exec(select(User).where(User.email == email_a)).first()
        assert db_user is not None
        db_ws = session.exec(select(Workspace).where(Workspace.id == team_ws_id)).first()
        assert db_ws is not None
        db_k = session.exec(select(KnowledgeItem).where(KnowledgeItem.id == k_v2_id)).first()
        assert db_k is not None
        db_d = session.exec(select(DecisionRecord).where(DecisionRecord.id == dec_id)).first()
        assert db_d is not None
        db_flags = session.exec(select(ReviewFlag).where(ReviewFlag.workspace_id == team_ws_id)).all()
        assert len(db_flags) >= 1
    print("  -> PASS: Verified users, workspaces, knowledge items, decisions, and review flags persisted directly into PostgreSQL tables.")

    print("\n=======================================================")
    print("FINAL INTEGRATION SUMMARY (ALL 12 POINTS):")
    for k, v in results.items():
        print(f"  {k:35}: {v}")
    print("=======================================================\n")
    return True

if __name__ == "__main__":
    run_integration_verification()
