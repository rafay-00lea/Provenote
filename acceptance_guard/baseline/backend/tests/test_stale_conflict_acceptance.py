"""
Module: Stale-Record and Conflict-Review Functionality — Acceptance Tests
Tests: SC-01 through SC-06

FIXED ACCEPTANCE TESTS:
1. An overdue review date produces a stale indicator.
2. A future review date does not produce an overdue indicator.
3. A conflict candidate is labelled as a suggestion.
4. Dismissing a flag records the action.
5. Unauthorized review actions are rejected.
6. AI suggestions never automatically modify source records.
"""
import uuid
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_1_overdue_review_date_produces_stale_indicator(
    client: TestClient, test_user: User, session: Session
):
    """1. An overdue review date produces a stale indicator."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    past_date = (datetime.now(timezone.utc) - timedelta(days=15)).isoformat()

    # Create knowledge item with past review date
    create_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Legacy Payment Gateway Integration",
            "content": "Using Stripe API version 2021-08-18. Scheduled for review every 6 months.",
            "review_date": past_date,
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    item_id = create_res.json()["id"]

    # 1. Fetch item directly - verify stale indicator
    get_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{item_id}",
        headers=headers,
    )
    assert get_res.status_code == 200
    data = get_res.json()
    assert data["is_stale"] is True
    assert data["stale_reason"] is not None
    assert "overdue" in data["stale_reason"].lower() or "past due" in data["stale_reason"].lower()

    # 2. Scan workspace stale reviews endpoint
    scan_res = client.get(
        f"/api/workspaces/{ws.id}/reviews/stale",
        headers=headers,
    )
    assert scan_res.status_code == 200
    stale_flags = scan_res.json()
    assert len(stale_flags) >= 1

    matched = [f for f in stale_flags if f["entity_id"] == item_id]
    assert len(matched) == 1
    assert matched[0]["flag_type"] == "stale"
    assert "past due" in matched[0]["reason"].lower() or "overdue" in matched[0]["reason"].lower()


def test_2_future_review_date_does_not_produce_overdue_indicator(
    client: TestClient, test_user: User, session: Session
):
    """2. A future review date does not produce an overdue indicator."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    future_date = (datetime.now(timezone.utc) + timedelta(days=120)).isoformat()

    # Create knowledge item with future review date
    create_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Modern Cloud Architecture Roadmap",
            "content": "Fully updated specs for Q3. Next scheduled review in 4 months.",
            "review_date": future_date,
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    item_id = create_res.json()["id"]

    # 1. Fetch item directly - verify NOT stale
    get_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{item_id}",
        headers=headers,
    )
    assert get_res.status_code == 200
    data = get_res.json()
    assert data["is_stale"] is False
    assert data["stale_reason"] is None

    # 2. Ensure item does not appear in stale review scan
    scan_res = client.get(
        f"/api/workspaces/{ws.id}/reviews/stale",
        headers=headers,
    )
    assert scan_res.status_code == 200
    stale_flags = scan_res.json()
    assert not any(f["entity_id"] == item_id for f in stale_flags)


def test_3_conflict_candidate_is_labelled_as_suggestion(
    client: TestClient, test_user: User, session: Session
):
    """3. A conflict candidate is labelled as a suggestion."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create two contradictory knowledge items
    item_a = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Frontend Framework Policy",
            "content": "All team applications must be built using React 19.",
        },
        headers=headers,
    ).json()

    item_b = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Frontend Standard Guidelines",
            "content": "All team applications must be built using Vue 3 exclusively.",
        },
        headers=headers,
    ).json()

    # Register conflict candidate
    conflict_res = client.post(
        f"/api/workspaces/{ws.id}/reviews/conflicts",
        json={
            "entity_id": item_a["id"],
            "suggested_conflict_id": item_b["id"],
            "reason": "Direct conflict: React 19 policy contradicts Vue 3 exclusive guideline.",
        },
        headers=headers,
    )
    assert conflict_res.status_code == 201
    conflict_flag = conflict_res.json()

    # 3. Candidate MUST be explicitly labelled as a suggestion
    assert conflict_flag["is_suggestion"] is True
    assert conflict_flag["suggestion_label"] == "suggestion"
    assert conflict_flag["flag_type"] == "conflict"
    assert conflict_flag["status"] == "pending"
    assert conflict_flag["suggested_conflict_id"] == item_b["id"]
    assert "conflict" in conflict_flag["reason"].lower()


def test_4_dismissing_flag_records_action(
    client: TestClient, test_user: User, session: Session
):
    """4. Dismissing a flag records the action and reviewer."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create items and flag
    item_a = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Data Pipeline V1", "content": "Use batch ETL."},
        headers=headers,
    ).json()

    item_b = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Data Pipeline V2", "content": "Use streaming events."},
        headers=headers,
    ).json()

    conflict = client.post(
        f"/api/workspaces/{ws.id}/reviews/conflicts",
        json={
            "entity_id": item_a["id"],
            "suggested_conflict_id": item_b["id"],
            "reason": "Batch vs streaming architecture difference.",
        },
        headers=headers,
    ).json()
    flag_id = conflict["id"]

    # Dismiss the flag with notes
    dismiss_res = client.post(
        f"/api/workspaces/{ws.id}/reviews/{flag_id}/action",
        json={
            "action": "dismiss",
            "notes": "Reviewed: Both patterns are legitimate for different latency requirements.",
        },
        headers=headers,
    )
    assert dismiss_res.status_code == 200
    flag_data = dismiss_res.json()

    # 4. Action and reviewer are recorded on the flag
    assert flag_data["status"] == "dismissed"
    assert flag_data["action_taken"] == "dismiss"
    assert flag_data["reviewed_by"] == str(test_user.id)
    assert flag_data["reviewed_by_name"] == test_user.full_name
    assert flag_data["reviewed_at"] is not None
    assert "different latency requirements" in flag_data["action_notes"]

    # History audit log confirms recorded action
    history_res = client.get(
        f"/api/workspaces/{ws.id}/reviews/{flag_id}/history",
        headers=headers,
    )
    assert history_res.status_code == 200
    history = history_res.json()
    assert any(h["action"] == "dismiss" and h["reviewer_id"] == str(test_user.id) for h in history)


def test_5_unauthorized_review_actions_are_rejected(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """5. Unauthorized review actions are rejected."""
    ws = _get_user_workspace(session, test_user)
    owner_headers = make_auth_headers(test_user)
    viewer_headers = make_auth_headers(second_user)

    # Add second_user as VIEWER to workspace
    client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": "viewer"},
        headers=owner_headers,
    )

    # Owner creates knowledge item and conflict flag
    item_a = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Access Control Spec", "content": "RBAC architecture."},
        headers=owner_headers,
    ).json()

    item_b = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Access Control ABAC", "content": "ABAC architecture."},
        headers=owner_headers,
    ).json()

    flag = client.post(
        f"/api/workspaces/{ws.id}/reviews/conflicts",
        json={
            "entity_id": item_a["id"],
            "suggested_conflict_id": item_b["id"],
            "reason": "RBAC vs ABAC models.",
        },
        headers=owner_headers,
    ).json()
    flag_id = flag["id"]

    # 1. VIEWER cannot dismiss flag -> 403 Forbidden
    viewer_dismiss = client.post(
        f"/api/workspaces/{ws.id}/reviews/{flag_id}/dismiss",
        headers=viewer_headers,
    )
    assert viewer_dismiss.status_code == 403
    assert "Insufficient workspace permissions" in viewer_dismiss.json()["detail"]

    # 2. VIEWER cannot apply action -> 403 Forbidden
    viewer_action = client.post(
        f"/api/workspaces/{ws.id}/reviews/{flag_id}/action",
        json={"action": "confirm", "notes": "Unauthorized attempt"},
        headers=viewer_headers,
    )
    assert viewer_action.status_code == 403

    # 3. Unauthenticated request -> 401 Unauthorized
    unauth_res = client.post(f"/api/workspaces/{ws.id}/reviews/{flag_id}/dismiss")
    assert unauth_res.status_code == 401

    # 4. VIEWER CAN read the flag
    viewer_read = client.get(
        f"/api/workspaces/{ws.id}/reviews/{flag_id}",
        headers=viewer_headers,
    )
    assert viewer_read.status_code == 200
    assert viewer_read.json()["id"] == flag_id


def test_6_ai_suggestions_never_automatically_modify_source_records(
    client: TestClient, test_user: User, session: Session
):
    """6. AI suggestions never automatically modify source records."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    original_title_a = "Primary API Rate Limit"
    original_content_a = "Enforce 100 req/sec limit on public gateway."

    original_title_b = "Burst API Rate Limit"
    original_content_b = "Allow burst traffic up to 1000 req/sec without throttling."

    # Create original records
    item_a = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": original_title_a, "content": original_content_a},
        headers=headers,
    ).json()

    item_b = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": original_title_b, "content": original_content_b},
        headers=headers,
    ).json()

    # Generate conflict suggestion
    suggestion = client.post(
        f"/api/workspaces/{ws.id}/reviews/conflicts",
        json={
            "entity_id": item_a["id"],
            "suggested_conflict_id": item_b["id"],
            "reason": "AI suggestion: 100 req/sec gateway limit may conflict with 1000 req/sec burst policy.",
        },
        headers=headers,
    ).json()
    flag_id = suggestion["id"]

    # Confirm the suggestion (acknowledging the suggestion exists)
    client.post(
        f"/api/workspaces/{ws.id}/reviews/{flag_id}/confirm",
        headers=headers,
    )

    # 6. Verify Source Record A remains 100% UNCHANGED
    check_a = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{item_a['id']}",
        headers=headers,
    ).json()
    assert check_a["title"] == original_title_a
    assert check_a["content"] == original_content_a
    assert check_a["version_number"] == 1
    assert check_a["superseded_by_id"] is None
    assert check_a["is_latest"] is True

    # Verify Source Record B remains 100% UNCHANGED
    check_b = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{item_b['id']}",
        headers=headers,
    ).json()
    assert check_b["title"] == original_title_b
    assert check_b["content"] == original_content_b
    assert check_b["version_number"] == 1
    assert check_b["superseded_by_id"] is None
    assert check_b["is_latest"] is True

    # Dismiss the suggestion
    client.post(
        f"/api/workspaces/{ws.id}/reviews/{flag_id}/dismiss",
        headers=headers,
    )

    # Verify records STILL remain untouched after dismissal
    check_a_after = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{item_a['id']}",
        headers=headers,
    ).json()
    assert check_a_after["content"] == original_content_a
    assert check_a_after["version_number"] == 1
