"""
API & Integration tests for M10 Evolution Timeline (FR-091, FR-092, FR-094, AT-09, AT-19).
"""
import uuid
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.contradiction import (
    ContradictionCandidate,
    ContradictionConfidence,
    ContradictionMethod,
    ContradictionReview,
    ContradictionStatus,
    ContradictionType,
)
from app.models.decision import DecisionRecord, EvidenceReference
from app.models.gap import GapKind, GapReview, GapStatus, KnowledgeGap
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewActionLog, ReviewFlag, ReviewFlagType, ReviewStatus
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_note_evolution_ordering_and_all_event_types(
    client: TestClient, test_user: User, session: Session
):
    """AT-19 & FR-092: 3-version note lineage + derived note + review, task, contradiction, gap -> ordered events."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create v1 -> v2 (with change summary) -> v3
    r1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Caching Strategy",
            "content": "Initial draft: Use Redis cache with 60s TTL. Q: Should we shard keys?",
            "tags": ["cache"],
        },
        headers=headers,
    )
    assert r1.status_code == 201
    v1 = r1.json()
    root_id = v1["root_item_id"]

    r2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1['id']}",
        json={
            "title": "Caching Strategy",
            "content": "Updated: Use Redis Cluster with 120s TTL. Q: Should we shard keys?",
            "tags": ["cache", "redis"],
            "reason": "Clarified cluster topology and doubled TTL",
        },
        headers=headers,
    )
    assert r2.status_code == 200
    v2 = r2.json()

    r3 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v2['id']}",
        json={
            "title": "Caching Strategy",
            "content": "Final: Use Redis Cluster with 120s TTL and consistent hashing.",
            "tags": ["cache", "redis"],
            "reason": "Settled key sharding scheme",
        },
        headers=headers,
    )
    assert r3.status_code == 200
    v3 = r3.json()

    # Derived note referencing root_id (FR-092, AT-19)
    derived = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Redis Benchmark Notes",
            "content": "Follow-up benchmark derived from [[Caching Strategy]].",
            "source_references": [f"derived_from:{root_id}"],
        },
        headers=headers,
    )
    assert derived.status_code == 201

    # Convert note to follow-up task (M11 -> task_created_from_source)
    task_res = client.post(
        f"/api/workspaces/{ws.id}/tasks/from-source",
        json={
            "source_type": "note",
            "source_id": v3["id"],
            "selected_text": "Configure Redis eviction alerts",
            "title": "Configure Redis eviction alerts",
        },
        headers=headers,
    )
    assert task_res.status_code == 201

    # Create conflicting note and raise/confirm a review flag on v3 (review_flag_created + review_flag_confirmed)
    other_note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Legacy Cache Rule", "content": "Never use Redis caching in production."},
        headers=headers,
    ).json()

    flag_res = client.post(
        f"/api/workspaces/{ws.id}/reviews/conflicts",
        json={
            "entity_type": "knowledge_item",
            "entity_id": v3["id"],
            "suggested_conflict_id": other_note["id"],
            "reason": "Potential overlap with legacy Memcached policy",
        },
        headers=headers,
    )
    assert flag_res.status_code == 201
    flag_id = flag_res.json()["id"]
    rev_act = client.post(
        f"/api/workspaces/{ws.id}/reviews/{flag_id}/action",
        json={"action": "confirm", "notes": "Confirmed overlap to track"},
        headers=headers,
    )
    assert rev_act.status_code == 200

    # Contradiction candidate confirmed + resolved
    cand = ContradictionCandidate(
        workspace_id=ws.id,
        source_a_type="note",
        source_a_id=uuid.UUID(v3["id"]),
        source_a_version=3,
        statement_a="Use Redis Cluster",
        source_b_type="note",
        source_b_id=uuid.UUID(other_note["id"]),
        source_b_version=1,
        statement_b="Never use Redis caching",
        type=ContradictionType.DIRECT.value,
        confidence=ContradictionConfidence.HIGH.value,
        explanation="Opposite Redis directives.",
        method=ContradictionMethod.RULE.value,
        status=ContradictionStatus.RESOLVED.value,
    )
    session.add(cand)
    session.flush()
    t_now = datetime.now(timezone.utc)
    session.add(
        ContradictionReview(
            candidate_id=cand.id,
            workspace_id=ws.id,
            actor_id=test_user.id,
            action="confirm",
            rationale="Verified conflicting cache rules",
            at=t_now + timedelta(seconds=1),
        )
    )
    session.add(
        ContradictionReview(
            candidate_id=cand.id,
            workspace_id=ws.id,
            actor_id=test_user.id,
            action="resolve",
            rationale="Superseded legacy Memcached/never-Redis rule",
            at=t_now + timedelta(seconds=2),
        )
    )

    # Gap accepted on v1/lineage
    gap = KnowledgeGap(
        workspace_id=ws.id,
        kind=GapKind.OPEN_QUESTION.value,
        subject_type="note",
        subject_id=uuid.UUID(v1["id"]),
        subject_version=1,
        normalized_text="should we shard keys?",
        title="Open question: Should we shard keys?",
        explanation="Unanswered question captured in v1.",
        suggested_action="Answer or create follow-up note.",
        status=GapStatus.ACCEPTED.value,
        resolved_at=t_now + timedelta(seconds=3),
    )
    session.add(gap)
    session.flush()
    session.add(
        GapReview(
            gap_id=gap.id,
            workspace_id=ws.id,
            actor_id=test_user.id,
            action="accept",
            rationale="Create sharding task",
            created_entity_type="task",
            created_entity_id=uuid.UUID(task_res.json()["id"]),
            at=t_now + timedelta(seconds=3),
        )
    )
    session.commit()

    resp = client.get(f"/api/workspaces/{ws.id}/evolution/note/{root_id}", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["subject_type"] == "note"
    assert body["subject_id"] == root_id
    assert body["has_history_beyond_initial"] is True

    events = body["events"]
    timestamps = [datetime.fromisoformat(e["at"].replace("Z", "+00:00")) for e in events]
    assert timestamps == sorted(timestamps)

    types = [e["type"] for e in events]
    assert types.count("version_created") == 3
    assert types.count("superseded") == 2
    assert "derived_note_linked" in types
    assert "review_flag_created" in types
    assert "review_flag_confirmed" in types
    assert "task_created_from_source" in types
    assert "contradiction_confirmed" in types
    assert "contradiction_resolved" in types
    assert "gap_accepted" in types

    # Version 2 preserves change summary and points to v1 for "Compare with previous"
    v_events = [e for e in events if e["type"] == "version_created"]
    assert v_events[0]["source_ref"]["previous_version_id"] is None
    assert v_events[1]["source_ref"]["previous_version_id"] == v1["id"]
    assert "Clarified cluster topology" in v_events[1]["detail"]
    assert v_events[2]["source_ref"]["previous_version_id"] == v2["id"]


def test_note_evolution_single_version_no_history_beyond_v1(
    client: TestClient, test_user: User, session: Session
):
    """UC-13 edge case: single v1 note states has_history_beyond_initial=False."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Seed Thought", "content": "Initial note only."},
        headers=headers,
    ).json()

    resp = client.get(f"/api/workspaces/{ws.id}/evolution/note/{note['id']}", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["has_history_beyond_initial"] is False
    assert len(data["events"]) == 1
    assert data["events"][0]["type"] == "version_created"


def test_decision_evolution_ordering_supersession_and_highlights(
    client: TestClient, test_user: User, session: Session
):
    """FR-091, FR-094 & AT-09: decision status history, supersession link, evidence, reviews, tasks,
    contradictions, gaps, and highlighted outcome/rationale diffs."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "PG16 Benchmark", "content": "PostgreSQL passes all concurrency checks."},
        headers=headers,
    ).json()

    dec_a = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Primary OLTP Database",
            "decision_question": "Which primary relational DB should we run?",
            "selected_outcome": "MySQL 8.0",
            "rationale": "Familiar team tooling.",
        },
        headers=headers,
    ).json()
    dec_b = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Primary OLTP Database v2",
            "decision_question": "Successor DB decision after vector & JSONB evaluation",
            "selected_outcome": "PostgreSQL 16",
            "rationale": "Superior JSONB and extension ecosystem.",
        },
        headers=headers,
    ).json()

    # Update outcome and rationale (FR-094)
    upd = client.put(
        f"/api/workspaces/{ws.id}/decisions/{dec_a['id']}",
        json={
            "selected_outcome": "PostgreSQL 16",
            "rationale": "Switched due to PG16 benchmark performance and transactional DDL.",
        },
        headers=headers,
    )
    assert upd.status_code == 200

    # Attach evidence (evidence_added)
    ev = client.post(
        f"/api/workspaces/{ws.id}/decisions/{dec_a['id']}/evidence",
        json={
            "knowledge_version_id": note["id"],
            "evidence_description": "Benchmark latency table",
            "relationship_label": "supports",
        },
        headers=headers,
    )
    assert ev.status_code == 201

    # Add review flag + resolve
    fl = ReviewFlag(
        workspace_id=ws.id,
        entity_type="decision_record",
        entity_id=uuid.UUID(dec_a["id"]),
        flag_type=ReviewFlagType.CONFLICT.value,
        status=ReviewStatus.RESOLVED.value,
        reason="Check license compatibility",
        reviewed_by=test_user.id,
        action_taken="resolve",
        action_notes="Verified PostgreSQL license is permissive",
        reviewed_at=datetime.now(timezone.utc),
    )
    session.add(fl)
    session.flush()
    session.add(
        ReviewActionLog(
            flag_id=fl.id,
            workspace_id=ws.id,
            reviewer_id=test_user.id,
            action="resolve",
            notes="Verified PostgreSQL license is permissive",
        )
    )

    # Task converted from decision
    t = client.post(
        f"/api/workspaces/{ws.id}/tasks/from-source",
        json={
            "source_type": "decision",
            "source_id": dec_a["id"],
            "selected_text": "Provision PG16 cluster",
            "title": "Provision PG16 cluster",
        },
        headers=headers,
    )
    assert t.status_code == 201

    # Contradiction confirmed + Gap accepted on decision
    cand = ContradictionCandidate(
        workspace_id=ws.id,
        source_a_type="decision",
        source_a_id=uuid.UUID(dec_a["id"]),
        source_a_version=1,
        statement_a="PostgreSQL 16",
        source_b_type="note",
        source_b_id=uuid.UUID(note["id"]),
        source_b_version=1,
        statement_b="Legacy check mismatch",
        type=ContradictionType.DECISION_VS_EVIDENCE.value,
        confidence=ContradictionConfidence.MEDIUM.value,
        explanation="Needs signoff",
        method=ContradictionMethod.RULE.value,
        status=ContradictionStatus.CONFIRMED.value,
    )
    session.add(cand)
    session.flush()
    session.add(
        ContradictionReview(
            candidate_id=cand.id,
            workspace_id=ws.id,
            actor_id=test_user.id,
            action="confirm",
            rationale="Confirmed migration tradeoff",
        )
    )

    gap = KnowledgeGap(
        workspace_id=ws.id,
        kind=GapKind.INCOMPLETE_DECISION.value,
        subject_type="decision",
        subject_id=uuid.UUID(dec_a["id"]),
        normalized_text="missing review date",
        title="Incomplete decision: Primary OLTP Database",
        explanation="Decision missing review date.",
        suggested_action="Set review date.",
        status=GapStatus.ACCEPTED.value,
    )
    session.add(gap)
    session.flush()
    session.add(
        GapReview(
            gap_id=gap.id,
            workspace_id=ws.id,
            actor_id=test_user.id,
            action="accept",
            rationale="Scheduled annual architecture review",
        )
    )
    session.commit()

    # Supersede Decision A linking successor Decision B with reason (AT-09 & FR-091)
    sup = client.patch(
        f"/api/workspaces/{ws.id}/decisions/{dec_a['id']}/status",
        json={
            "status": "superseded",
            "reason": "Replaced by formalized PG16 decision",
            "superseded_by_decision_id": dec_b["id"],
        },
        headers=headers,
    )
    assert sup.status_code == 200

    res_a = client.get(f"/api/workspaces/{ws.id}/evolution/decision/{dec_a['id']}", headers=headers)
    assert res_a.status_code == 200
    body_a = res_a.json()
    events_a = body_a["events"]

    ts_a = [datetime.fromisoformat(e["at"].replace("Z", "+00:00")) for e in events_a]
    assert ts_a == sorted(ts_a)

    types_a = [e["type"] for e in events_a]
    for expected in (
        "decision_created",
        "decision_updated",
        "evidence_added",
        "review_flag_created",
        "review_flag_resolved",
        "task_created_from_source",
        "contradiction_confirmed",
        "gap_accepted",
        "decision_status_changed",
        "superseded",
    ):
        assert expected in types_a

    # FR-094 highlights outcome & rationale changes
    upd_ev = [e for e in events_a if e["type"] == "decision_updated"][0]
    assert upd_ev["highlights"]["outcome_changed"] is True
    assert upd_ev["highlights"]["rationale_changed"] is True
    assert upd_ev["highlights"]["previous_outcome"] == "MySQL 8.0"
    assert upd_ev["highlights"]["new_outcome"] == "PostgreSQL 16"
    assert "Familiar team tooling." in upd_ev["highlights"]["previous_rationale"]
    assert "PG16 benchmark" in upd_ev["highlights"]["new_rationale"]

    # Reason included in status change event
    status_ev = [e for e in events_a if e["type"] == "decision_status_changed"][0]
    assert "Replaced by formalized PG16 decision" in status_ev["detail"]

    # Predecessor links to successor AND successor links back to predecessor (AT-09)
    sup_ev_a = [e for e in events_a if e["type"] == "superseded"][0]
    assert sup_ev_a["source_ref"]["entity_id"] == dec_b["id"]

    res_b = client.get(f"/api/workspaces/{ws.id}/evolution/decision/{dec_b['id']}", headers=headers)
    assert res_b.status_code == 200
    sup_ev_b = [e for e in res_b.json()["events"] if e["type"] == "superseded"]
    assert len(sup_ev_b) == 1
    assert sup_ev_b[0]["source_ref"]["entity_id"] == dec_a["id"]


def test_evolution_placeholders_for_unreadable_linked_records(
    client: TestClient, test_user: User, session: Session
):
    """UC-07 & security rule: cross-workspace/unreadable linked records appear as non-disclosing placeholders."""
    ws_a = _get_owner_workspace(session, test_user)
    headers_a = make_auth_headers(test_user)

    # Create outsider + Workspace B containing secret note
    outsider = User(
        email="secret-b@example.com",
        hashed_password="x",
        full_name="Secret Owner",
    )
    session.add(outsider)
    session.flush()
    ws_b = Workspace(name="Secret B", type="personal", owner_id=outsider.id)
    session.add(ws_b)
    session.flush()
    secret_note = KnowledgeItem(
        workspace_id=ws_b.id,
        title="CONFIDENTIAL ACQUISITION PLAN",
        content="Secret acquisition target XYZ.",
        root_item_id=uuid.uuid4(),
        version_number=1,
    )
    secret_note.root_item_id = secret_note.id
    session.add(secret_note)
    session.commit()
    session.refresh(secret_note)

    # Note in Workspace A pointing to secret_note UUID & cross-workspace Evidence/Contradiction
    note_a = client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={
            "title": "Public Architecture Note",
            "content": "Standard notes.",
            "source_references": [f"derived_from:{secret_note.id}"],
        },
        headers=headers_a,
    ).json()

    dec_a = client.post(
        f"/api/workspaces/{ws_a.id}/decisions/",
        json={
            "title": "Public Decision",
            "decision_question": "Q?",
            "selected_outcome": "Option A",
            "rationale": "Standard rationale",
        },
        headers=headers_a,
    ).json()

    # Cross-workspace evidence + contradiction candidate rows (historical/restricted reference)
    session.add(
        EvidenceReference(
            decision_id=uuid.UUID(dec_a["id"]),
            knowledge_item_id=secret_note.root_item_id,
            knowledge_version_id=secret_note.id,
            evidence_description="CONFIDENTIAL ACQUISITION PLAN leak",
            relationship_label="supports",
        )
    )
    cand = ContradictionCandidate(
        workspace_id=ws_a.id,
        source_a_type="decision",
        source_a_id=uuid.UUID(dec_a["id"]),
        source_a_version=1,
        statement_a="Option A",
        source_b_type="note",
        source_b_id=secret_note.id,
        source_b_version=1,
        statement_b="Secret acquisition target XYZ",
        type=ContradictionType.DIRECT.value,
        confidence=ContradictionConfidence.LOW.value,
        explanation="CONFIDENTIAL ACQUISITION PLAN secret",
        method=ContradictionMethod.RULE.value,
        status=ContradictionStatus.CONFIRMED.value,
    )
    session.add(cand)
    session.commit()

    note_evo = client.get(f"/api/workspaces/{ws_a.id}/evolution/note/{note_a['id']}", headers=headers_a)
    assert note_evo.status_code == 200
    note_raw = note_evo.text
    assert "CONFIDENTIAL ACQUISITION PLAN" not in note_raw
    assert "Secret acquisition target XYZ" not in note_raw
    restricted_events = [e for e in note_evo.json()["events"] if e["source_ref"]["restricted"]]
    assert len(restricted_events) >= 1
    assert restricted_events[0]["source_ref"]["entity_id"] is None
    assert restricted_events[0]["source_ref"]["label"] == "Restricted linked record"

    dec_evo = client.get(f"/api/workspaces/{ws_a.id}/evolution/decision/{dec_a['id']}", headers=headers_a)
    assert dec_evo.status_code == 200
    dec_raw = dec_evo.text
    assert "CONFIDENTIAL ACQUISITION PLAN" not in dec_raw
    assert "Secret acquisition target XYZ" not in dec_raw
    dec_restricted = [e for e in dec_evo.json()["events"] if e["source_ref"]["restricted"]]
    assert len(dec_restricted) >= 2


def test_evolution_authorization_viewer_outsider_and_cross_workspace(
    client: TestClient, test_user: User, session: Session
):
    """Authorization first: viewer can read; outsider gets 403; cross-workspace denied (403/404)."""
    ws_a = _get_owner_workspace(session, test_user)
    headers_owner = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "Auth Note", "content": "Visible to members."},
        headers=headers_owner,
    ).json()
    dec = client.post(
        f"/api/workspaces/{ws_a.id}/decisions/",
        json={
            "title": "Auth Decision",
            "decision_question": "Allow viewer?",
            "selected_outcome": "Yes",
            "rationale": "Read-only timeline access.",
        },
        headers=headers_owner,
    ).json()

    viewer = User(email="evo-viewer@example.com", hashed_password="x", full_name="Viewer")
    outsider = User(email="evo-outsider@example.com", hashed_password="x", full_name="Outsider")
    session.add(viewer)
    session.add(outsider)
    session.flush()
    session.add(
        WorkspaceMember(
            workspace_id=ws_a.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value
        )
    )
    ws_b = Workspace(name="Outsider WS", type="personal", owner_id=outsider.id)
    session.add(ws_b)
    session.commit()

    headers_viewer = make_auth_headers(viewer)
    headers_outsider = make_auth_headers(outsider)

    # Viewer can read both timelines
    assert (
        client.get(f"/api/workspaces/{ws_a.id}/evolution/note/{note['id']}", headers=headers_viewer).status_code
        == 200
    )
    assert (
        client.get(f"/api/workspaces/{ws_a.id}/evolution/decision/{dec['id']}", headers=headers_viewer).status_code
        == 200
    )

    # Unauthenticated denied
    assert client.get(f"/api/workspaces/{ws_a.id}/evolution/note/{note['id']}").status_code == 401

    # Outsider denied (403)
    assert (
        client.get(f"/api/workspaces/{ws_a.id}/evolution/note/{note['id']}", headers=headers_outsider).status_code
        == 403
    )
    assert (
        client.get(f"/api/workspaces/{ws_a.id}/evolution/decision/{dec['id']}", headers=headers_outsider).status_code
        == 403
    )

    # Cross-workspace mismatch denied (404 when querying ws_a entity via ws_b route)
    assert (
        client.get(f"/api/workspaces/{ws_b.id}/evolution/note/{note['id']}", headers=headers_outsider).status_code
        == 404
    )
    assert (
        client.get(f"/api/workspaces/{ws_b.id}/evolution/decision/{dec['id']}", headers=headers_outsider).status_code
        == 404
    )
