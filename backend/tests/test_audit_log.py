"""
Tests for FR-117: General append-only audit log.
Covers auth, workspace, knowledge, denial (403/404) auditing, transaction isolation,
ORM + bulk statement append-only guards, allowlisted detail fields, secret/body scan,
GET /api/workspaces/{id}/audit RBAC/pagination/filtering/ordering/indexes, and
Alembic upgrade/backfill/non-destructive downgrade.
"""
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete as sa_delete
from sqlalchemy import inspect, text, update as sa_update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.decision import AuditEvent, DecisionRecord, DecisionStatus
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceRole
from app.schemas.knowledge import KnowledgeItemCreate
from app.services.audit_service import (
    emit_audit_event,
    emit_isolated_audit_event,
)
from app.services.knowledge_service import KnowledgeService
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


@pytest.fixture(name="file_db_engine")
def file_db_engine_fixture(tmp_path: Path):
    """Separate file-backed SQLite engine so two independent Sessions use
    distinct DB connections (unlike conftest's StaticPool)."""
    db_file = tmp_path / "isolated_tx_test.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


# ---------------------------------------------------------------------------
# 1. Auth auditing & failed-login redaction
# ---------------------------------------------------------------------------

def test_registration_creates_audit_event(client: TestClient, session: Session):
    res = client.post(
        "/api/auth/register",
        json={
            "email": "newaudituser@example.com",
            "full_name": "Audit Reg User",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 201
    user_id = uuid.UUID(res.json()["id"])

    events = session.exec(
        select(AuditEvent).where(
            AuditEvent.changed_by == user_id,
            AuditEvent.action == "user_registered",
        )
    ).all()
    assert len(events) == 1
    ev = events[0]
    assert ev.target_type == "auth"
    assert ev.target_id == user_id
    assert ev.entity_id is None
    assert ev.outcome == "success"
    assert ev.workspace_id is not None
    assert ev.occurred_at is not None


def test_login_success_creates_audit_event(
    client: TestClient, test_user: User, session: Session
):
    res = client.post(
        "/api/auth/login",
        json={"email": test_user.email, "password": "ValidPassword123!"},
    )
    assert res.status_code == 200

    ev = session.exec(
        select(AuditEvent).where(
            AuditEvent.changed_by == test_user.id,
            AuditEvent.action == "login_success",
        )
    ).first()
    assert ev is not None
    assert ev.workspace_id is None
    assert ev.entity_id is None
    assert ev.target_type == "auth"
    assert ev.target_id == test_user.id
    assert ev.outcome == "success"


def test_login_failure_wrong_password_persists_audit_and_redacts_logger(
    client: TestClient,
    test_user: User,
    session: Session,
    caplog: pytest.LogCaptureFixture,
):
    wrong_pw = "SuperWrongSecret999!"
    with caplog.at_level(logging.WARNING, logger="security"):
        res = client.post(
            "/api/auth/login",
            json={"email": test_user.email, "password": wrong_pw},
        )
    assert res.status_code == 401
    assert res.json()["detail"] == "Incorrect email or password"

    # Failure row exists even though HTTPException(401) was raised
    ev = session.exec(
        select(AuditEvent).where(
            AuditEvent.changed_by == test_user.id,
            AuditEvent.action == "login_failure",
        )
    ).first()
    assert ev is not None
    assert ev.outcome == "failure"
    assert ev.workspace_id is None
    assert ev.entity_id is None

    # Security logger MUST NOT log raw email or password
    log_text = "\n".join(r.message for r in caplog.records)
    assert "Failed login attempt" in log_text
    assert test_user.email not in log_text
    assert wrong_pw not in log_text


def test_login_failure_unknown_email_same_response_no_db_row_no_email_logged(
    client: TestClient,
    session: Session,
    caplog: pytest.LogCaptureFixture,
):
    unknown_email = "does_not_exist@example.com"
    secret_pw = "AttemptedPw!123"
    before_count = len(session.exec(select(AuditEvent)).all())

    with caplog.at_level(logging.WARNING, logger="security"):
        res = client.post(
            "/api/auth/login",
            json={"email": unknown_email, "password": secret_pw},
        )
    assert res.status_code == 401
    assert res.json()["detail"] == "Incorrect email or password"

    after_count = len(session.exec(select(AuditEvent)).all())
    assert after_count == before_count

    log_text = "\n".join(r.message for r in caplog.records)
    assert "Failed login attempt" in log_text
    assert unknown_email not in log_text
    assert secret_pw not in log_text


# ---------------------------------------------------------------------------
# 2. Workspace & Knowledge lifecycle auditing
# ---------------------------------------------------------------------------

def test_workspace_and_member_lifecycle_creates_audit_events(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    headers = make_auth_headers(test_user)

    # Create team workspace
    ws_res = client.post(
        "/api/workspaces/",
        json={"name": "Security Audit Lab", "type": "team"},
        headers=headers,
    )
    assert ws_res.status_code == 201
    ws_id = uuid.UUID(ws_res.json()["id"])

    # Update workspace
    upd_res = client.patch(
        f"/api/workspaces/{ws_id}",
        json={"name": "Security Audit Lab v2"},
        headers=headers,
    )
    assert upd_res.status_code == 200

    # Add member
    add_res = client.post(
        f"/api/workspaces/{ws_id}/members",
        json={"email": second_user.email, "role": "editor"},
        headers=headers,
    )
    assert add_res.status_code == 201

    # Remove member
    rem_res = client.delete(
        f"/api/workspaces/{ws_id}/members/{second_user.id}",
        headers=headers,
    )
    assert rem_res.status_code == 204

    rows = session.exec(
        select(AuditEvent)
        .where(AuditEvent.workspace_id == ws_id)
        .order_by(AuditEvent.occurred_at.asc(), AuditEvent.id.asc())
    ).all()
    actions = [r.action for r in rows]
    assert actions == [
        "workspace_created",
        "workspace_updated",
        "member_added",
        "member_removed",
    ]
    assert all(r.entity_id is None for r in rows)
    assert all(r.outcome == "success" for r in rows)
    assert json.loads(rows[1].details) == {"updated_fields": ["name"]}
    assert json.loads(rows[2].details) == {"role": "editor"}
    assert json.loads(rows[3].details) == {"previous_role": "editor"}


def test_knowledge_lifecycle_creates_audit_events(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    k1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Policy V1", "content": "SECRET_NOTE_BODY_TEXT_DO_NOT_LOG"},
        headers=headers,
    )
    assert k1.status_code == 201
    k1_id = uuid.UUID(k1.json()["id"])

    k2 = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{k1_id}",
        json={"title": "Policy V2", "content": "UPDATED_SECRET_NOTE_BODY"},
        headers=headers,
    )
    assert k2.status_code == 200
    k2_id = uuid.UUID(k2.json()["id"])

    arch = client.patch(
        f"/api/workspaces/{ws.id}/knowledge/{k2_id}/archive",
        headers=headers,
    )
    assert arch.status_code == 200

    rows = session.exec(
        select(AuditEvent)
        .where(
            AuditEvent.workspace_id == ws.id,
            AuditEvent.target_type == "knowledge",
        )
        .order_by(AuditEvent.occurred_at.asc(), AuditEvent.id.asc())
    ).all()
    assert [r.action for r in rows] == [
        "knowledge_created",
        "knowledge_updated",
        "knowledge_archived",
    ]
    assert rows[0].target_id == k1_id
    assert rows[1].target_id == k2_id
    assert rows[2].target_id == k2_id
    assert all(r.entity_id is None for r in rows)


# ---------------------------------------------------------------------------
# 3. Condition 1: entity_id FK preserved & nullable
# ---------------------------------------------------------------------------

def test_entity_id_keeps_fk_and_is_nullable(session: Session, test_user: User):
    inspector = inspect(session.bind)
    fks = inspector.get_foreign_keys("audit_event")
    entity_fk = [fk for fk in fks if fk["constrained_columns"] == ["entity_id"]]
    assert len(entity_fk) == 1
    assert entity_fk[0]["referred_table"] == "decision_record"

    # Non-decision row with entity_id=None succeeds
    ws = _get_user_workspace(session, test_user)
    ev = emit_audit_event(
        session=session,
        workspace_id=ws.id,
        action="workspace_updated",
        changed_by=test_user.id,
        target_type="workspace",
        target_id=ws.id,
        outcome="success",
    )
    session.commit()
    assert ev.entity_id is None

    # Decision row referencing nonexistent DecisionRecord fails FK constraint
    bad_ev = AuditEvent(
        workspace_id=ws.id,
        entity_type="decision",
        entity_id=uuid.uuid4(),
        action="created",
        changed_by=test_user.id,
        target_type="decision",
        target_id=uuid.uuid4(),
        outcome="success",
    )
    session.add(bad_ev)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


# ---------------------------------------------------------------------------
# 4. Condition 2: Denial isolation vs Success transaction rollback
# ---------------------------------------------------------------------------

def test_denial_403_and_404_persists_after_http_exception(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    owner_headers = make_auth_headers(test_user)
    outsider_headers = make_auth_headers(second_user)

    # 1. 403 not_a_member
    r_outsider = client.get(f"/api/workspaces/{ws.id}/knowledge/", headers=outsider_headers)
    assert r_outsider.status_code == 403

    # 2. Add second_user as viewer, then trigger 403 insufficient_role
    add_res = client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": "viewer"},
        headers=owner_headers,
    )
    assert add_res.status_code == 201
    r_viewer_write = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Denied", "content": "Nope"},
        headers=outsider_headers,
    )
    assert r_viewer_write.status_code == 403

    # 3. 404 nonexistent workspace from workspace access check
    missing_ws_id = uuid.uuid4()
    r_missing = client.get(
        f"/api/workspaces/{missing_ws_id}/knowledge/", headers=outsider_headers
    )
    assert r_missing.status_code == 404

    denials = session.exec(
        select(AuditEvent)
        .where(
            AuditEvent.changed_by == second_user.id,
            AuditEvent.outcome == "denied",
        )
        .order_by(AuditEvent.occurred_at.asc(), AuditEvent.id.asc())
    ).all()
    assert len(denials) == 3
    assert json.loads(denials[0].details)["reason"] == "not_a_member"
    assert denials[0].workspace_id == ws.id

    d1_details = json.loads(denials[1].details)
    assert d1_details["reason"] == "insufficient_role"
    assert d1_details["role"] == "viewer"
    assert d1_details["required_role"] == "editor"

    assert json.loads(denials[2].details)["reason"] == "workspace_not_found"
    assert denials[2].workspace_id is None
    assert denials[2].target_id == missing_ws_id


def test_isolated_denial_survives_outer_rollback_and_success_rolls_back(
    file_db_engine,
):
    """Proves transaction semantics with two separate DB connections:
    - Denial row written via emit_isolated_audit_event persists when outer session rolls back.
    - Success row written via emit_audit_event disappears when action session rolls back.
    """
    # Seed user + workspace
    with Session(file_db_engine) as seed_session:
        user = User(
            email="tx@example.com",
            full_name="TX User",
            hashed_password="hashed",
        )
        seed_session.add(user)
        seed_session.flush()
        ws = Workspace(name="TX WS", type="personal", owner_id=user.id)
        seed_session.add(ws)
        seed_session.commit()
        user_id, ws_id = user.id, ws.id

    # A. Denial row persists even if outer session has uncommitted work and rolls back
    with Session(file_db_engine) as req_session:
        ws_obj = req_session.get(Workspace, ws_id)
        ws_obj.name = "UNCOMMITTED_NAME_SHOULD_ROLL_BACK"
        req_session.add(ws_obj)

        emit_isolated_audit_event(
            session=req_session,
            workspace_id=ws_id,
            action="access_denied",
            changed_by=user_id,
            target_type="workspace",
            target_id=ws_id,
            outcome="denied",
            details={"reason": "insufficient_role"},
        )
        req_session.rollback()

    with Session(file_db_engine) as verify_session:
        ws_after = verify_session.get(Workspace, ws_id)
        assert ws_after.name == "TX WS"  # outer change rolled back
        denial_rows = verify_session.exec(
            select(AuditEvent).where(AuditEvent.outcome == "denied")
        ).all()
        assert len(denial_rows) == 1

    # B. Success audit row rolls back if the action rolls back
    with Session(file_db_engine) as action_session:
        # Simulate mid-action failure after emit_audit_event added a success row
        emit_audit_event(
            session=action_session,
            workspace_id=ws_id,
            action="knowledge_created",
            changed_by=user_id,
            target_type="knowledge",
            target_id=uuid.uuid4(),
            outcome="success",
        )
        action_session.rollback()

    # Also prove KnowledgeService.create_item rolls back audit row if commit fails
    with Session(file_db_engine) as svc_session:
        original_commit = svc_session.commit

        def failing_commit():
            raise RuntimeError("Simulated DB commit failure")

        svc_session.commit = failing_commit  # type: ignore[method-assign]
        with pytest.raises(RuntimeError, match="Simulated DB commit failure"):
            KnowledgeService.create_item(
                svc_session,
                ws_id,
                KnowledgeItemCreate(title="Rollback Note", content="Body"),
                changed_by=user_id,
            )
        svc_session.commit = original_commit  # type: ignore[method-assign]
        svc_session.rollback()

    with Session(file_db_engine) as verify_session:
        success_rows = verify_session.exec(
            select(AuditEvent).where(AuditEvent.action == "knowledge_created")
        ).all()
        assert len(success_rows) == 0


# ---------------------------------------------------------------------------
# 5. Condition 3: Append-only guard (ORM + bulk update/delete)
# ---------------------------------------------------------------------------

def test_append_only_blocks_orm_and_bulk_mutations(
    session: Session, test_user: User
):
    ws = _get_user_workspace(session, test_user)
    ev = emit_audit_event(
        session=session,
        workspace_id=ws.id,
        action="workspace_updated",
        changed_by=test_user.id,
        target_type="workspace",
        target_id=ws.id,
        outcome="success",
    )
    session.commit()
    session.refresh(ev)
    ev_id = ev.id

    # 1. ORM update
    ev.action = "tampered"
    session.add(ev)
    with pytest.raises(RuntimeError, match="append-only"):
        session.flush()
    session.rollback()

    # 2. ORM delete
    ev_loaded = session.get(AuditEvent, ev_id)
    session.delete(ev_loaded)
    with pytest.raises(RuntimeError, match="append-only"):
        session.flush()
    session.rollback()

    # 3. Bulk ORM update(AuditEvent)
    with pytest.raises(RuntimeError, match="append-only"):
        session.exec(
            sa_update(AuditEvent)
            .where(AuditEvent.id == ev_id)
            .values(action="tampered")
        )
    session.rollback()

    # 4. Bulk ORM delete(AuditEvent)
    with pytest.raises(RuntimeError, match="append-only"):
        session.exec(sa_delete(AuditEvent).where(AuditEvent.id == ev_id))
    session.rollback()

    # 5. Core Table update/delete via Session
    with pytest.raises(RuntimeError, match="append-only"):
        session.execute(
            sa_update(AuditEvent.__table__)
            .where(AuditEvent.__table__.c.id == ev_id)
            .values(action="tampered")
        )
    session.rollback()

    with pytest.raises(RuntimeError, match="append-only"):
        session.execute(
            sa_delete(AuditEvent.__table__).where(AuditEvent.__table__.c.id == ev_id)
        )
    session.rollback()

    # 6. Legacy Query.delete() / Query.update()
    with pytest.raises(RuntimeError, match="append-only"):
        session.query(AuditEvent).filter(AuditEvent.id == ev_id).delete()
    session.rollback()

    with pytest.raises(RuntimeError, match="append-only"):
        session.query(AuditEvent).filter(AuditEvent.id == ev_id).update(
            {"action": "tampered"}
        )
    session.rollback()

    # Row must still be completely untouched
    still_there = session.get(AuditEvent, ev_id)
    assert still_there is not None
    assert still_there.action == "workspace_updated"


# ---------------------------------------------------------------------------
# 6. Condition 4: Allowlist + full DB scan for secrets/tokens/API keys/body text
# ---------------------------------------------------------------------------

def test_audit_details_allowlist_rejects_disallowed_keys(
    session: Session, test_user: User
):
    for bad_key in ("password", "token", "api_key", "email", "content", "rationale"):
        with pytest.raises(ValueError, match="Disallowed audit detail key"):
            emit_audit_event(
                session=session,
                workspace_id=None,
                action="login_success",
                changed_by=test_user.id,
                target_type="auth",
                target_id=test_user.id,
                details={bad_key: "leaked"},
            )


def test_scan_all_audit_rows_for_secrets_tokens_api_keys_and_body_text(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    secret_pw = "ValidPassword123!"
    api_key_sentinel = "sk-live-secret-api-key-987654321"
    note_body_sentinel = f"CONFIDENTIAL_NOTE_BODY_SENTINEL_{api_key_sentinel}"
    decision_q_sentinel = "UNIQUE_DECISION_QUESTION_BODY_TEXT"
    decision_r_sentinel = "UNIQUE_DECISION_RATIONALE_BODY_TEXT"

    # Exercise auth, workspace, member, knowledge, decision, and denial paths
    login_res = client.post(
        "/api/auth/login",
        json={"email": test_user.email, "password": secret_pw},
    )
    assert login_res.status_code == 200
    jwt_token = login_res.json()["access_token"]

    client.post(
        "/api/auth/login",
        json={"email": test_user.email, "password": "WrongPasswordSecret!"},
    )
    client.patch(
        f"/api/workspaces/{ws.id}",
        json={"name": "Scanned Lab", "description": "Secret description text"},
        headers=headers,
    )
    k_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Security Note", "content": note_body_sentinel},
        headers=headers,
    )
    k_id = k_res.json()["id"]
    client.put(
        f"/api/workspaces/{ws.id}/knowledge/{k_id}",
        json={"title": "Security Note v2", "content": note_body_sentinel},
        headers=headers,
    )
    client.patch(f"/api/workspaces/{ws.id}/knowledge/{k_id}/archive", headers=headers)
    client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Decision Title",
            "decision_question": decision_q_sentinel,
            "selected_outcome": "PostgreSQL",
            "rationale": decision_r_sentinel,
        },
        headers=headers,
    )
    client.get(
        f"/api/workspaces/{ws.id}/audit",
        headers=make_auth_headers(second_user),
    )

    forbidden_substrings = [
        secret_pw,
        "WrongPasswordSecret!",
        jwt_token,
        api_key_sentinel,
        note_body_sentinel,
        decision_q_sentinel,
        decision_r_sentinel,
        test_user.email,
        second_user.email,
        "Secret description text",
    ]
    all_rows = session.exec(select(AuditEvent)).all()
    assert len(all_rows) >= 8
    for row in all_rows:
        combined = f"{row.action}|{row.target_type}|{row.outcome}|{row.details}"
        for forbidden in forbidden_substrings:
            assert forbidden not in combined, (
                f"Forbidden substring {forbidden!r} leaked into AuditEvent {row.id}: {combined}"
            )


# ---------------------------------------------------------------------------
# 7. Condition 5: GET /api/workspaces/{id}/audit RBAC, schema, order, pagination, index
# ---------------------------------------------------------------------------

def test_audit_endpoint_rbac_owner_only_and_cross_workspace(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws_a = _get_user_workspace(session, test_user)
    ws_b = _get_user_workspace(session, second_user)
    headers_a = make_auth_headers(test_user)
    headers_b = make_auth_headers(second_user)

    # Cross-workspace read is denied
    r_cross = client.get(f"/api/workspaces/{ws_a.id}/audit", headers=headers_b)
    assert r_cross.status_code == 403

    # Add second_user as EDITOR -> still forbidden on /audit (Owner-only in Task 1)
    client.post(
        f"/api/workspaces/{ws_a.id}/members",
        json={"email": second_user.email, "role": WorkspaceRole.EDITOR.value},
        headers=headers_a,
    )
    r_editor = client.get(f"/api/workspaces/{ws_a.id}/audit", headers=headers_b)
    assert r_editor.status_code == 403

    # Owner of ws_a -> allowed, and only sees ws_a events (no ws_b events)
    r_owner = client.get(f"/api/workspaces/{ws_a.id}/audit", headers=headers_a)
    assert r_owner.status_code == 200
    body = r_owner.json()
    assert body["limit"] == 50
    assert body["offset"] == 0
    assert body["total"] >= 3
    assert all(item["workspace_id"] == str(ws_a.id) for item in body["items"])
    assert all(item["workspace_id"] != str(ws_b.id) for item in body["items"])

    # Schema checks: actor_id present, occurred_at present, NO email exposed
    for item in body["items"]:
        assert "actor_id" in item
        assert "occurred_at" in item
        assert "email" not in item
        assert "user_email" not in item
        assert "changed_by_name" not in item


def test_audit_endpoint_limit_bounds_filters_and_stable_order(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # max limit 100 enforced
    assert client.get(
        f"/api/workspaces/{ws.id}/audit?limit=101", headers=headers
    ).status_code == 422
    assert client.get(
        f"/api/workspaces/{ws.id}/audit?limit=100", headers=headers
    ).status_code == 200

    # Insert tied timestamps to verify deterministic tie-breaking: occurred_at DESC, id ASC
    tied_ts = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
    older_ts = tied_ts - timedelta(hours=2)
    newer_ts = tied_ts + timedelta(hours=2)

    ev_older = AuditEvent(
        workspace_id=ws.id,
        entity_type="workspace",
        action="workspace_updated",
        changed_by=test_user.id,
        target_type="workspace",
        target_id=ws.id,
        outcome="success",
        created_at=older_ts,
        occurred_at=older_ts,
    )
    ev_tied_low = AuditEvent(
        id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        workspace_id=ws.id,
        entity_type="knowledge",
        action="knowledge_created",
        changed_by=second_user.id,
        target_type="knowledge",
        target_id=uuid.uuid4(),
        outcome="success",
        created_at=tied_ts,
        occurred_at=tied_ts,
    )
    ev_tied_high = AuditEvent(
        id=uuid.UUID("ffffffff-ffff-ffff-ffff-ffffffffffff"),
        workspace_id=ws.id,
        entity_type="knowledge",
        action="knowledge_created",
        changed_by=second_user.id,
        target_type="knowledge",
        target_id=uuid.uuid4(),
        outcome="success",
        created_at=tied_ts,
        occurred_at=tied_ts,
    )
    ev_newer = AuditEvent(
        workspace_id=ws.id,
        entity_type="workspace",
        action="access_denied",
        changed_by=second_user.id,
        target_type="workspace",
        target_id=ws.id,
        outcome="denied",
        created_at=newer_ts,
        occurred_at=newer_ts,
    )
    session.add_all([ev_older, ev_tied_high, ev_tied_low, ev_newer])
    session.commit()

    # Filter by actor_id + date range + pagination
    res = client.get(
        f"/api/workspaces/{ws.id}/audit",
        params={
            "actor_id": str(second_user.id),
            "date_from": (older_ts + timedelta(minutes=1)).isoformat(),
            "date_to": newer_ts.isoformat(),
            "limit": 2,
            "offset": 0,
        },
        headers=headers,
    )
    assert res.status_code == 200
    page1 = res.json()
    assert page1["total"] == 3
    assert [i["id"] for i in page1["items"]] == [
        str(ev_newer.id),
        str(ev_tied_low.id),  # lower UUID comes first when occurred_at ties
    ]

    page2 = client.get(
        f"/api/workspaces/{ws.id}/audit",
        params={
            "actor_id": str(second_user.id),
            "date_from": (older_ts + timedelta(minutes=1)).isoformat(),
            "date_to": newer_ts.isoformat(),
            "limit": 2,
            "offset": 2,
        },
        headers=headers,
    ).json()
    assert [i["id"] for i in page2["items"]] == [str(ev_tied_high.id)]

    # Filter by outcome + target_type + action
    denied_res = client.get(
        f"/api/workspaces/{ws.id}/audit",
        params={"outcome": "denied", "target_type": "workspace", "action": "access_denied"},
        headers=headers,
    ).json()
    assert denied_res["total"] >= 1
    assert all(i["outcome"] == "denied" for i in denied_res["items"])


def test_workspace_occurred_at_composite_index_exists(session: Session):
    inspector = inspect(session.bind)
    indexes = inspector.get_indexes("audit_event")
    matching = [
        idx for idx in indexes
        if idx["column_names"] == ["workspace_id", "occurred_at"]
    ]
    assert len(matching) == 1
    assert matching[0]["name"] == "ix_audit_event_workspace_occurred_at"


# ---------------------------------------------------------------------------
# 8. Condition 6: Alembic upgrade + backfill + non-destructive downgrade
# ---------------------------------------------------------------------------

def test_alembic_upgrade_backfill_and_non_destructive_downgrade_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "alembic_audit_test.db"
    db_url = f"sqlite:///{db_path}"

    backend_dir = Path(__file__).resolve().parent.parent
    monkeypatch.setenv("DATABASE_URL", db_url)
    # Also patch settings.DATABASE_URL because alembic/env.py reads app.core.config.settings
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)

    # Use in-memory Config() (config_file_name=None) so alembic/env.py does NOT
    # invoke fileConfig(..., disable_existing_loggers=True) and silence loggers.
    cfg = Config()
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    # Seed the exact pre-a1b2c3d4e5f6 table schema for audit_event + referenced tables,
    # then stamp revision 4bb3c43a7983 (an older baseline migration 0c8b3bb115d5 uses
    # bare op.create_foreign_key which SQLite does not support outside batch mode).
    eng = create_engine(db_url)
    user_id = uuid.uuid4().hex
    ws_id = uuid.uuid4().hex
    dec_id = uuid.uuid4().hex
    legacy_audit_id = uuid.uuid4().hex
    now_str = "2026-11-20 10:00:00"

    with eng.begin() as conn:
        conn.execute(text(
            'CREATE TABLE "user" (id CHAR(32) PRIMARY KEY, email VARCHAR NOT NULL, '
            'full_name VARCHAR NOT NULL, hashed_password VARCHAR NOT NULL, '
            'is_active BOOLEAN NOT NULL, is_superuser BOOLEAN NOT NULL, '
            'created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)'
        ))
        conn.execute(text(
            'CREATE TABLE workspace (id CHAR(32) PRIMARY KEY, name VARCHAR NOT NULL, '
            'description VARCHAR, type VARCHAR NOT NULL, '
            'owner_id CHAR(32) NOT NULL REFERENCES "user"(id), '
            'created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)'
        ))
        conn.execute(text(
            'CREATE TABLE decision_record (id CHAR(32) PRIMARY KEY, '
            'workspace_id CHAR(32) NOT NULL REFERENCES workspace(id), '
            'title VARCHAR(255) NOT NULL, decision_question VARCHAR NOT NULL, '
            'selected_outcome VARCHAR NOT NULL, rationale VARCHAR NOT NULL, '
            'status VARCHAR NOT NULL, created_by CHAR(32) NOT NULL REFERENCES "user"(id), '
            'created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)'
        ))
        conn.execute(text(
            'CREATE TABLE audit_event ('
            'id CHAR(32) NOT NULL PRIMARY KEY, '
            'workspace_id CHAR(32) NOT NULL REFERENCES workspace(id), '
            'entity_type VARCHAR NOT NULL, '
            'entity_id CHAR(32) NOT NULL REFERENCES decision_record(id), '
            'action VARCHAR NOT NULL, '
            'changed_by CHAR(32) NOT NULL REFERENCES "user"(id), '
            'details VARCHAR NOT NULL, '
            'created_at DATETIME NOT NULL)'
        ))
        conn.execute(text("CREATE INDEX ix_audit_event_workspace_id ON audit_event (workspace_id)"))
        conn.execute(text("CREATE INDEX ix_audit_event_entity_id ON audit_event (entity_id)"))
        conn.execute(text("CREATE INDEX ix_audit_event_changed_by ON audit_event (changed_by)"))

        conn.execute(
            text(
                'INSERT INTO "user" (id, email, full_name, hashed_password, is_active, is_superuser, created_at, updated_at) '
                "VALUES (:id, 'mig@example.com', 'Mig User', 'h', 1, 0, :ts, :ts)"
            ),
            {"id": user_id, "ts": now_str},
        )
        conn.execute(
            text(
                "INSERT INTO workspace (id, name, type, owner_id, created_at, updated_at) "
                "VALUES (:id, 'Mig WS', 'personal', :uid, :ts, :ts)"
            ),
            {"id": ws_id, "uid": user_id, "ts": now_str},
        )
        conn.execute(
            text(
                "INSERT INTO decision_record (id, workspace_id, title, decision_question, selected_outcome, rationale, status, created_by, created_at, updated_at) "
                "VALUES (:id, :wid, 'T', 'Q', 'O', 'R', 'proposed', :uid, :ts, :ts)"
            ),
            {"id": dec_id, "wid": ws_id, "uid": user_id, "ts": now_str},
        )
        conn.execute(
            text(
                "INSERT INTO audit_event (id, workspace_id, entity_type, entity_id, action, changed_by, details, created_at) "
                "VALUES (:id, :wid, 'decision', :did, 'created', :uid, 'initial', :ts)"
            ),
            {"id": legacy_audit_id, "wid": ws_id, "did": dec_id, "uid": user_id, "ts": now_str},
        )

    command.stamp(cfg, "4bb3c43a7983")

    # 2. Upgrade to head (a1b2c3d4e5f6)
    command.upgrade(cfg, "head")

    inspector = inspect(eng)
    cols = {c["name"]: c for c in inspector.get_columns("audit_event")}
    assert {"target_type", "target_id", "outcome", "occurred_at"}.issubset(cols.keys())
    assert cols["entity_id"]["nullable"] is True
    assert cols["workspace_id"]["nullable"] is True

    # Entity FK preserved
    fks = [fk for fk in inspector.get_foreign_keys("audit_event") if fk["constrained_columns"] == ["entity_id"]]
    assert len(fks) == 1
    assert fks[0]["referred_table"] == "decision_record"

    # Composite index exists
    idxs = [i for i in inspector.get_indexes("audit_event") if i["name"] == "ix_audit_event_workspace_occurred_at"]
    assert len(idxs) == 1
    assert idxs[0]["column_names"] == ["workspace_id", "occurred_at"]

    # Backfill verified, then insert non-decision & auth rows (entity_id NULL, workspace_id NULL)
    with eng.begin() as conn:
        row = conn.execute(
            text("SELECT target_type, target_id, outcome, occurred_at FROM audit_event WHERE id = :id"),
            {"id": legacy_audit_id},
        ).fetchone()
        assert row is not None
        assert row[0] == "decision"
        assert row[1] == dec_id
        assert row[2] == "success"
        assert row[3] is not None

        conn.execute(
            text(
                "INSERT INTO audit_event (id, workspace_id, entity_type, entity_id, action, changed_by, details, created_at, target_type, target_id, outcome, occurred_at) "
                "VALUES (:id, :wid, 'workspace', NULL, 'workspace_created', :uid, '', :ts, 'workspace', :wid, 'success', :ts)"
            ),
            {"id": uuid.uuid4().hex, "wid": ws_id, "uid": user_id, "ts": now_str},
        )
        conn.execute(
            text(
                "INSERT INTO audit_event (id, workspace_id, entity_type, entity_id, action, changed_by, details, created_at, target_type, target_id, outcome, occurred_at) "
                "VALUES (:id, NULL, 'auth', NULL, 'login_success', :uid, '', :ts, 'auth', :uid, 'success', :ts)"
            ),
            {"id": uuid.uuid4().hex, "uid": user_id, "ts": now_str},
        )

    # 3. Downgrade 1 revision -> must NOT delete any audit rows, leaves entity_id nullable
    command.downgrade(cfg, "4bb3c43a7983")

    inspector_after = inspect(eng)
    cols_after = {c["name"]: c for c in inspector_after.get_columns("audit_event")}
    for dropped_col in ("target_type", "target_id", "outcome", "occurred_at"):
        assert dropped_col not in cols_after
    assert cols_after["entity_id"]["nullable"] is True

    with eng.connect() as conn:
        total_rows = conn.execute(text("SELECT COUNT(*) FROM audit_event")).scalar()
        assert total_rows == 3  # ZERO audit rows deleted on downgrade!
    eng.dispose()


# ---------------------------------------------------------------------------
# 9. Existing decision-history response preserved
# ---------------------------------------------------------------------------

def test_existing_decision_history_route_unchanged(
    client: TestClient, test_user: User, session: Session
):
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    d_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Compat Decision",
            "decision_question": "Keep history schema unchanged?",
            "selected_outcome": "Yes",
            "rationale": "Out of scope to alter decision-history responses.",
        },
        headers=headers,
    )
    d_id = d_res.json()["id"]

    h_res = client.get(f"/api/workspaces/{ws.id}/decisions/{d_id}/history", headers=headers)
    assert h_res.status_code == 200
    events = h_res.json()
    assert len(events) == 1
    assert set(events[0].keys()) == {
        "id",
        "workspace_id",
        "entity_type",
        "entity_id",
        "action",
        "changed_by",
        "changed_by_name",
        "details",
        "created_at",
    }
