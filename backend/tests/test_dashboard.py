"""
Tests for M13 Personal Dashboard & Authorized Activity Feed (FR-113, FR-114, AT-25).
"""
import uuid
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.contradiction import (
    ContradictionCandidate,
    ContradictionConfidence,
    ContradictionMethod,
    ContradictionStatus,
    ContradictionType,
)
from app.models.decision import AuditEvent
from app.models.gap import GapKind, GapStatus, KnowledgeGap
from app.models.review import ReviewFlag, ReviewFlagType, ReviewStatus
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_dashboard_counts_and_10_latest_activity_events(
    client: TestClient, test_user: User, session: Session
):
    """FR-113 & FR-114: counts equal stored open/pending/active items; activity feed capped at 10."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create 2 notes, 1 decision, 2 tasks (1 open, 1 done)
    n1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Dash Note 1", "content": "Content 1."},
        headers=headers,
    ).json()
    client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Dash Note 2", "content": "Content 2."},
        headers=headers,
    )
    client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Dash Decision",
            "decision_question": "Q?",
            "selected_outcome": "Yes",
            "rationale": "R",
        },
        headers=headers,
    )
    t_open = client.post(
        f"/api/workspaces/{ws.id}/tasks", json={"title": "Open Task"}, headers=headers
    ).json()
    t_done = client.post(
        f"/api/workspaces/{ws.id}/tasks", json={"title": "Done Task"}, headers=headers
    ).json()
    done_res = client.patch(
        f"/api/workspaces/{ws.id}/tasks/{t_done['id']}/status",
        json={"status": "done"},
        headers=headers,
    )
    assert done_res.status_code == 200

    # 1 pending review + 1 resolved review
    session.add(
        ReviewFlag(
            workspace_id=ws.id,
            entity_type="knowledge_item",
            entity_id=uuid.UUID(n1["id"]),
            flag_type=ReviewFlagType.STALE.value,
            status=ReviewStatus.PENDING.value,
            reason="Overdue review",
        )
    )
    session.add(
        ReviewFlag(
            workspace_id=ws.id,
            entity_type="knowledge_item",
            entity_id=uuid.UUID(n1["id"]),
            flag_type=ReviewFlagType.STALE.value,
            status=ReviewStatus.RESOLVED.value,
            reason="Already resolved",
        )
    )

    # 1 suggested contradiction + 1 dismissed contradiction
    session.add(
        ContradictionCandidate(
            workspace_id=ws.id,
            source_a_type="note",
            source_a_id=uuid.UUID(n1["id"]),
            source_a_version=1,
            statement_a="A",
            source_b_type="note",
            source_b_id=uuid.UUID(t_open["id"]),
            source_b_version=1,
            statement_b="B",
            type=ContradictionType.DIRECT.value,
            confidence=ContradictionConfidence.LOW.value,
            explanation="Open conflict",
            method=ContradictionMethod.RULE.value,
            status=ContradictionStatus.SUGGESTED.value,
        )
    )
    session.add(
        ContradictionCandidate(
            workspace_id=ws.id,
            source_a_type="note",
            source_a_id=uuid.UUID(n1["id"]),
            source_a_version=2,
            statement_a="A2",
            source_b_type="note",
            source_b_id=uuid.UUID(t_done["id"]),
            source_b_version=1,
            statement_b="B2",
            type=ContradictionType.DIRECT.value,
            confidence=ContradictionConfidence.LOW.value,
            explanation="Dismissed conflict",
            method=ContradictionMethod.RULE.value,
            status=ContradictionStatus.DISMISSED.value,
        )
    )

    # 1 open gap + 1 closed gap
    session.add(
        KnowledgeGap(
            workspace_id=ws.id,
            kind=GapKind.OPEN_QUESTION.value,
            subject_type="note",
            subject_id=uuid.UUID(n1["id"]),
            normalized_text="q1?",
            title="Open question: q1?",
            explanation="Unanswered.",
            suggested_action="Answer.",
            status=GapStatus.OPEN.value,
        )
    )
    session.add(
        KnowledgeGap(
            workspace_id=ws.id,
            kind=GapKind.OPEN_QUESTION.value,
            subject_type="note",
            subject_id=uuid.UUID(n1["id"]),
            normalized_text="q2?",
            title="Closed question: q2?",
            explanation="Answered.",
            suggested_action="None.",
            status=GapStatus.CLOSED.value,
        )
    )
    # Add extra audit events + 1 denied audit event (must NOT appear in feed)
    for idx in range(8):
        session.add(
            AuditEvent(
                workspace_id=ws.id,
                entity_type="knowledge",
                action=f"extra_action_{idx}",
                changed_by=test_user.id,
                details="{}",
                target_type="knowledge",
                target_id=uuid.UUID(n1["id"]),
                outcome="success",
            )
        )
    session.add(
        AuditEvent(
            workspace_id=ws.id,
            entity_type="workspace",
            action="access_denied_secret",
            changed_by=test_user.id,
            details="{}",
            target_type="workspace",
            target_id=ws.id,
            outcome="denied",
        )
    )
    session.commit()

    res = client.get(f"/api/workspaces/{ws.id}/dashboard", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["counts"] == {
        "notes": 2,
        "decisions": 1,
        "open_tasks": 1,
        "pending_reviews": 1,
        "open_contradictions": 1,
        "open_gaps": 1,
    }
    assert len(data["recent_notes"]) == 2
    assert len(data["activity_feed"]) <= 10
    assert all(ev["action"] != "access_denied_secret" for ev in data["activity_feed"])


def test_dashboard_viewer_permitted_and_cross_workspace_denied(
    client: TestClient, test_user: User, session: Session
):
    """AT-25: viewer sees permitted workspace counts; outsider/cross-workspace denied (403)."""
    ws_a = _get_owner_workspace(session, test_user)
    headers_owner = make_auth_headers(test_user)

    client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "WS-A Item", "content": "Visible to viewer."},
        headers=headers_owner,
    )

    viewer = User(email="d-viewer@example.com", hashed_password="x", full_name="Viewer")
    outsider = User(email="d-outsider@example.com", hashed_password="x", full_name="Outsider")
    session.add(viewer)
    session.add(outsider)
    session.flush()
    session.add(WorkspaceMember(workspace_id=ws_a.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value))
    ws_b = Workspace(name="Other WS", type="personal", owner_id=outsider.id)
    session.add(ws_b)
    session.commit()

    headers_viewer = make_auth_headers(viewer)
    headers_outsider = make_auth_headers(outsider)

    v_res = client.get(f"/api/workspaces/{ws_a.id}/dashboard", headers=headers_viewer)
    assert v_res.status_code == 200
    assert v_res.json()["counts"]["notes"] == 1

    assert client.get(f"/api/workspaces/{ws_a.id}/dashboard", headers=headers_outsider).status_code == 403
    o_res = client.get(f"/api/workspaces/{ws_b.id}/dashboard", headers=headers_outsider)
    assert o_res.status_code == 200
    assert o_res.json()["counts"]["notes"] == 0
