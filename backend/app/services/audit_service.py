"""
audit_service.py — append-only audit event emitter (FR-117).

Two emission modes:
  1. emit_audit_event(session, ...)
     Writes in the SAME transaction (`session.add` only; caller commits).
     If the action fails or rolls back, the audit row rolls back too.
  2. emit_isolated_audit_event(session, ...)
     Opens a SEPARATE session on `session.get_bind()` and commits immediately
     before the caller raises an exception (e.g. 401 / 403 / 404). Ensures
     denial/failure audit rows persist even when the request aborts.

Security contract (NFR-006):
  - `details` MUST be a dict whose keys belong to ALLOWED_AUDIT_DETAIL_KEYS.
  - Unknown keys raise ValueError.
  - NEVER store passwords, tokens, API keys, raw emails, or note/decision body text.
"""
import json
import uuid
from datetime import datetime, timezone
from typing import Any
from sqlmodel import Session
from app.models.decision import AuditEvent

ALLOWED_AUDIT_DETAIL_KEYS: frozenset[str] = frozenset({
    "role",
    "previous_role",
    "reason",
    "status",
    "previous_status",
    "required_role",
    "workspace_type",
    "version_number",
    "updated_fields",
    "relationship_label",
})

ALLOWED_OUTCOMES: frozenset[str] = frozenset({"success", "denied", "failure"})


def sanitize_audit_details(details: dict[str, Any] | None) -> str:
    """Validate audit detail keys against ALLOWED_AUDIT_DETAIL_KEYS and serialize to JSON."""
    if not details:
        return ""
    if not isinstance(details, dict):
        raise ValueError("Audit details must be a dict of allowlisted metadata keys")

    cleaned: dict[str, Any] = {}
    for key, val in details.items():
        if key not in ALLOWED_AUDIT_DETAIL_KEYS:
            raise ValueError(f"Disallowed audit detail key: {key!r}")
        if isinstance(val, list):
            if not all(isinstance(item, str) for item in val):
                raise ValueError(f"Audit detail list for {key!r} must contain strings only")
            cleaned[key] = list(val)
        elif isinstance(val, (str, int, float, bool)) or val is None:
            cleaned[key] = val
        else:
            raise ValueError(f"Disallowed value type for audit detail key {key!r}")

    return json.dumps(cleaned, sort_keys=True)


def _build_audit_event(
    *,
    workspace_id: uuid.UUID | None,
    action: str,
    changed_by: uuid.UUID,
    target_type: str | None,
    target_id: uuid.UUID | None,
    outcome: str,
    details: dict[str, Any] | None,
    entity_id: uuid.UUID | None = None,
) -> AuditEvent:
    if outcome not in ALLOWED_OUTCOMES:
        raise ValueError(f"Invalid audit outcome: {outcome!r}")
    now = datetime.now(timezone.utc)
    return AuditEvent(
        workspace_id=workspace_id,
        entity_type=target_type or "system",
        entity_id=entity_id,
        action=action,
        changed_by=changed_by,
        details=sanitize_audit_details(details),
        created_at=now,
        occurred_at=now,
        target_type=target_type,
        target_id=target_id,
        outcome=outcome,
    )


def emit_audit_event(
    session: Session,
    *,
    workspace_id: uuid.UUID | None,
    action: str,
    changed_by: uuid.UUID,
    target_type: str | None = None,
    target_id: uuid.UUID | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
    entity_id: uuid.UUID | None = None,
) -> AuditEvent:
    """Append an AuditEvent in the caller's current transaction (does NOT commit)."""
    event = _build_audit_event(
        workspace_id=workspace_id,
        action=action,
        changed_by=changed_by,
        target_type=target_type,
        target_id=target_id,
        outcome=outcome,
        details=details,
        entity_id=entity_id,
    )
    session.add(event)
    return event


def emit_isolated_audit_event(
    session: Session,
    *,
    workspace_id: uuid.UUID | None,
    action: str,
    changed_by: uuid.UUID,
    target_type: str | None = None,
    target_id: uuid.UUID | None = None,
    outcome: str = "denied",
    details: dict[str, Any] | None = None,
    entity_id: uuid.UUID | None = None,
) -> AuditEvent:
    """Write and commit an AuditEvent in a separate session before raising an error.

    Ensures denial / failure audit rows persist even if the request session rolls back.
    """
    event = _build_audit_event(
        workspace_id=workspace_id,
        action=action,
        changed_by=changed_by,
        target_type=target_type,
        target_id=target_id,
        outcome=outcome,
        details=details,
        entity_id=entity_id,
    )
    bind = session.get_bind()
    with Session(bind) as isolated_session:
        isolated_session.add(event)
        isolated_session.commit()
        isolated_session.refresh(event)
    return event
