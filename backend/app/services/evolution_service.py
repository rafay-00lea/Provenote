"""
evolution_service.py — M10 Idea & Decision Evolution Timeline (FR-091, FR-092, FR-094).

Aggregates chronological evolution events across existing tables without adding new DB tables:
  - KnowledgeItem versions & supersession chain
  - Linked / derived notes and reverse evidence references
  - DecisionRecord creation, field updates (highlighting outcome & rationale changes), status & supersession
  - ReviewFlag & ReviewActionLog events (`review_flag_*`)
  - Task conversions (`task_created_from_source`)
  - ContradictionCandidate & ContradictionReview (`contradiction_confirmed` / `contradiction_resolved`)
  - KnowledgeGap & GapReview (`gap_accepted`)

All linked entities are checked for workspace readability; unreadable or cross-workspace records
are masked with non-disclosing placeholders.
"""
from datetime import datetime, timezone
import json
import re
import uuid
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.models.contradiction import (
    ContradictionCandidate,
    ContradictionReview,
    ContradictionStatus,
)
from app.models.decision import AuditEvent, DecisionRecord, EvidenceReference
from app.models.gap import GapReview, KnowledgeGap
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewActionLog, ReviewFlag
from app.models.task import Task
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.evolution import (
    EvolutionEventRead,
    EvolutionHighlight,
    EvolutionSourceRef,
    EvolutionTimelineRead,
)
from app.services.knowledge_service import _deserialize_list

UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
DIFF_MARKER_RE = re.compile(r"\n?\[diff:(\{.*?\})\]\s*$", re.DOTALL)
SUPERSEDED_BY_RE = re.compile(
    r"\[superseded_by:([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\]"
)

ACTION_VERB_MAP: dict[str, str] = {
    "confirm": "confirmed",
    "confirmed": "confirmed",
    "dismiss": "dismissed",
    "dismissed": "dismissed",
    "defer": "deferred",
    "deferred": "deferred",
    "resolve": "resolved",
    "resolved": "resolved",
}


def _normalize_review_action(raw: str) -> str:
    slug = raw.strip().lower().replace(" ", "_")
    return ACTION_VERB_MAP.get(slug, slug)


# Tie-break order when multiple events occur at identical timestamps
EVENT_ORDER_PRIORITY: dict[str, int] = {
    "version_created": 10,
    "decision_created": 10,
    "superseded": 20,
    "derived_note_linked": 25,
    "linked_note": 25,
    "decision_updated": 30,
    "decision_status_changed": 35,
    "evidence_added": 40,
    "review_flag_created": 50,
    "review_flag_confirmed": 55,
    "review_flag_dismissed": 56,
    "review_flag_deferred": 57,
    "review_flag_resolved": 58,
    "contradiction_confirmed": 60,
    "contradiction_resolved": 65,
    "gap_accepted": 70,
    "task_created_from_source": 80,
}


def _norm_dt(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _can_read_workspace(session: Session, workspace_id: uuid.UUID, user: User | None) -> bool:
    if user is None:
        return False
    ws = session.get(Workspace, workspace_id)
    if not ws:
        return False
    if ws.owner_id == user.id:
        return True
    member = session.exec(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    ).first()
    return member is not None


def _resolve_linked_ref(
    session: Session,
    workspace_id: uuid.UUID,
    current_user: User | None,
    entity_type: str,
    entity_id: uuid.UUID | None,
    *,
    fallback_label: str = "Linked record",
) -> EvolutionSourceRef:
    """Resolve a linked note/decision/task/etc., returning a non-disclosing placeholder if unreadable."""
    if entity_id is None:
        return EvolutionSourceRef(
            entity_type=entity_type,
            entity_id=None,
            label=fallback_label,
            restricted=False,
        )

    if entity_type == "note":
        rec = session.get(KnowledgeItem, entity_id)
        if rec is None:
            return EvolutionSourceRef(
                entity_type="note",
                entity_id=None,
                label="Restricted linked record",
                restricted=True,
            )
        if rec.workspace_id != workspace_id or (
            current_user is not None and not _can_read_workspace(session, rec.workspace_id, current_user)
        ):
            return EvolutionSourceRef(
                entity_type="note",
                entity_id=None,
                label="Restricted linked record",
                restricted=True,
            )
        return EvolutionSourceRef(
            entity_type="note",
            entity_id=rec.id,
            version_number=rec.version_number,
            label=rec.title,
            restricted=False,
        )

    if entity_type == "decision":
        dec = session.get(DecisionRecord, entity_id)
        if dec is None:
            return EvolutionSourceRef(
                entity_type="decision",
                entity_id=None,
                label="Restricted linked record",
                restricted=True,
            )
        if dec.workspace_id != workspace_id or (
            current_user is not None and not _can_read_workspace(session, dec.workspace_id, current_user)
        ):
            return EvolutionSourceRef(
                entity_type="decision",
                entity_id=None,
                label="Restricted linked record",
                restricted=True,
            )
        return EvolutionSourceRef(
            entity_type="decision",
            entity_id=dec.id,
            label=dec.title,
            restricted=False,
        )

    return EvolutionSourceRef(
        entity_type=entity_type,
        entity_id=entity_id,
        label=fallback_label,
        restricted=False,
    )


def _actor_map(session: Session, actor_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not actor_ids:
        return {}
    users = session.exec(select(User).where(User.id.in_(list(actor_ids)))).all()
    return {u.id: u.full_name for u in users}


def _collect_review_events(
    session: Session,
    workspace_id: uuid.UUID,
    entity_ids: set[uuid.UUID],
    entity_types: set[str],
    current_user: User | None,
) -> tuple[list[EvolutionEventRead], set[uuid.UUID]]:
    flags = session.exec(
        select(ReviewFlag).where(
            ReviewFlag.workspace_id == workspace_id,
            ReviewFlag.entity_id.in_(list(entity_ids)),
            ReviewFlag.entity_type.in_(list(entity_types)),
        )
    ).all()

    events: list[EvolutionEventRead] = []
    actors: set[uuid.UUID] = set()
    if not flags:
        return events, actors

    flag_ids = [f.id for f in flags]
    logs = session.exec(
        select(ReviewActionLog)
        .where(
            ReviewActionLog.workspace_id == workspace_id,
            ReviewActionLog.flag_id.in_(flag_ids),
        )
        .order_by(ReviewActionLog.created_at.asc())
    ).all()
    logs_by_flag: dict[uuid.UUID, list[ReviewActionLog]] = {}
    for lg in logs:
        logs_by_flag.setdefault(lg.flag_id, []).append(lg)

    for fl in flags:
        conflict_note = ""
        if fl.suggested_conflict_id is not None:
            ref = _resolve_linked_ref(
                session, workspace_id, current_user, "note", fl.suggested_conflict_id
            )
            if ref.restricted:
                ref = _resolve_linked_ref(
                    session, workspace_id, current_user, "decision", fl.suggested_conflict_id
                )
            conflict_note = f" (related: {ref.label})"

        events.append(
            EvolutionEventRead(
                at=_norm_dt(fl.created_at),
                type="review_flag_created",
                actor_id=None,
                title=f"Review flag raised ({fl.flag_type})",
                detail=f"{fl.reason}{conflict_note}",
                source_ref=EvolutionSourceRef(
                    entity_type="review_flag",
                    entity_id=fl.id,
                    label=f"{fl.flag_type} flag",
                ),
            )
        )

        fl_logs = logs_by_flag.get(fl.id, [])
        if fl_logs:
            for lg in fl_logs:
                actors.add(lg.reviewer_id)
                action_slug = _normalize_review_action(lg.action)
                events.append(
                    EvolutionEventRead(
                        at=_norm_dt(lg.created_at),
                        type=f"review_flag_{action_slug}",
                        actor_id=lg.reviewer_id,
                        title=f"Review flag {action_slug}",
                        detail=lg.notes or fl.reason,
                        source_ref=EvolutionSourceRef(
                            entity_type="review_flag",
                            entity_id=fl.id,
                            label=f"{fl.flag_type} ({action_slug})",
                        ),
                    )
                )
        elif fl.reviewed_at is not None and fl.action_taken:
            if fl.reviewed_by:
                actors.add(fl.reviewed_by)
            action_slug = _normalize_review_action(fl.action_taken)
            events.append(
                EvolutionEventRead(
                    at=_norm_dt(fl.reviewed_at),
                    type=f"review_flag_{action_slug}",
                    actor_id=fl.reviewed_by,
                    title=f"Review flag {action_slug}",
                    detail=fl.action_notes or fl.reason,
                    source_ref=EvolutionSourceRef(
                        entity_type="review_flag",
                        entity_id=fl.id,
                        label=f"{fl.flag_type} ({action_slug})",
                    ),
                )
            )
    return events, actors


def _collect_task_events(
    session: Session,
    workspace_id: uuid.UUID,
    source_type: str,
    source_ids: set[uuid.UUID],
) -> tuple[list[EvolutionEventRead], set[uuid.UUID]]:
    tasks = session.exec(
        select(Task).where(
            Task.workspace_id == workspace_id,
            Task.source_type == source_type,
            Task.source_id.in_(list(source_ids)),
        )
    ).all()

    events: list[EvolutionEventRead] = []
    actors: set[uuid.UUID] = set()
    if not tasks:
        return events, actors

    for t in tasks:
        actors.add(t.created_by)
        events.append(
            EvolutionEventRead(
                at=_norm_dt(t.created_at),
                type="task_created_from_source",
                actor_id=t.created_by,
                title=f"Task created: {t.title}",
                detail=f"Follow-up task ({t.status}, priority: {t.priority}) converted from this {source_type}.",
                source_ref=EvolutionSourceRef(
                    entity_type="task",
                    entity_id=t.id,
                    label=t.title,
                ),
            )
        )
    return events, actors


def _collect_contradiction_events(
    session: Session,
    workspace_id: uuid.UUID,
    subject_ids: set[uuid.UUID],
    current_user: User | None,
) -> tuple[list[EvolutionEventRead], set[uuid.UUID]]:
    id_list = list(subject_ids)
    candidates = session.exec(
        select(ContradictionCandidate).where(
            ContradictionCandidate.workspace_id == workspace_id,
            (ContradictionCandidate.source_a_id.in_(id_list))
            | (ContradictionCandidate.source_b_id.in_(id_list)),
        )
    ).all()

    events: list[EvolutionEventRead] = []
    actors: set[uuid.UUID] = set()
    if not candidates:
        return events, actors

    cand_ids = [c.id for c in candidates]
    reviews = session.exec(
        select(ContradictionReview)
        .where(
            ContradictionReview.workspace_id == workspace_id,
            ContradictionReview.candidate_id.in_(cand_ids),
        )
        .order_by(ContradictionReview.at.asc())
    ).all()
    reviews_by_cand: dict[uuid.UUID, list[ContradictionReview]] = {}
    for rv in reviews:
        reviews_by_cand.setdefault(rv.candidate_id, []).append(rv)

    for c in candidates:
        if c.source_a_id in subject_ids:
            other_type, other_id = c.source_b_type, c.source_b_id
        else:
            other_type, other_id = c.source_a_type, c.source_a_id

        other_ref = _resolve_linked_ref(session, workspace_id, current_user, other_type, other_id)
        counterparty_label = (
            "Restricted linked record" if other_ref.restricted else other_ref.label
        )

        matched_reviews = [
            r for r in reviews_by_cand.get(c.id, []) if r.action in ("confirm", "resolve")
        ]
        for rv in matched_reviews:
            actors.add(rv.actor_id)
            ev_type = (
                "contradiction_confirmed" if rv.action == "confirm" else "contradiction_resolved"
            )
            verb = "Confirmed" if rv.action == "confirm" else "Resolved"
            events.append(
                EvolutionEventRead(
                    at=_norm_dt(rv.at),
                    type=ev_type,
                    actor_id=rv.actor_id,
                    title=f"{verb} contradiction vs {counterparty_label}",
                    detail=rv.rationale,
                    source_ref=EvolutionSourceRef(
                        entity_type="contradiction",
                        entity_id=c.id if not other_ref.restricted else None,
                        label=counterparty_label,
                        restricted=other_ref.restricted,
                    ),
                )
            )

        if not matched_reviews and c.status in (
            ContradictionStatus.CONFIRMED.value,
            ContradictionStatus.RESOLVED.value,
        ):
            ev_type = (
                "contradiction_confirmed"
                if c.status == ContradictionStatus.CONFIRMED.value
                else "contradiction_resolved"
            )
            events.append(
                EvolutionEventRead(
                    at=_norm_dt(c.created_at),
                    type=ev_type,
                    actor_id=None,
                    title=f"{c.status.title()} contradiction vs {counterparty_label}",
                    detail=c.explanation if not other_ref.restricted else "Restricted linked record",
                    source_ref=EvolutionSourceRef(
                        entity_type="contradiction",
                        entity_id=c.id if not other_ref.restricted else None,
                        label=counterparty_label,
                        restricted=other_ref.restricted,
                    ),
                )
            )
    return events, actors


def _collect_gap_events(
    session: Session,
    workspace_id: uuid.UUID,
    subject_ids: set[uuid.UUID],
    *,
    note_lineage_ids: set[uuid.UUID] | None = None,
) -> tuple[list[EvolutionEventRead], set[uuid.UUID]]:
    id_list = list(subject_ids)
    stmt = select(KnowledgeGap).where(KnowledgeGap.workspace_id == workspace_id)
    if note_lineage_ids:
        all_note_ids = list(note_lineage_ids)
        stmt = stmt.where(
            (KnowledgeGap.subject_id.in_(id_list))
            | (KnowledgeGap.created_note_id.in_(all_note_ids))
        )
    else:
        stmt = stmt.where(KnowledgeGap.subject_id.in_(id_list))

    gaps = session.exec(stmt).all()
    events: list[EvolutionEventRead] = []
    actors: set[uuid.UUID] = set()
    if not gaps:
        return events, actors

    gap_ids = [g.id for g in gaps]
    reviews = session.exec(
        select(GapReview)
        .where(
            GapReview.workspace_id == workspace_id,
            GapReview.gap_id.in_(gap_ids),
            GapReview.action == "accept",
        )
        .order_by(GapReview.at.asc())
    ).all()
    gap_map = {g.id: g for g in gaps}

    for rv in reviews:
        gap = gap_map.get(rv.gap_id)
        if not gap:
            continue
        actors.add(rv.actor_id)
        created_suffix = (
            f" -> created {rv.created_entity_type}" if rv.created_entity_type else ""
        )
        events.append(
            EvolutionEventRead(
                at=_norm_dt(rv.at),
                type="gap_accepted",
                actor_id=rv.actor_id,
                title=f"Knowledge gap accepted: {gap.title}",
                detail=f"{rv.rationale}{created_suffix}",
                source_ref=EvolutionSourceRef(
                    entity_type="gap",
                    entity_id=gap.id,
                    label=gap.title,
                ),
            )
        )
    return events, actors


def _parse_decision_update_audit(details: str) -> tuple[str, EvolutionHighlight | None]:
    """Extract clean human message and optional outcome/rationale diff highlight from AuditEvent.details."""
    if not details:
        return ("", None)

    diff_meta: dict[str, str] = {}
    clean_details = details
    m = DIFF_MARKER_RE.search(details)
    if m:
        clean_details = details[: m.start()].strip()
        try:
            parsed = json.loads(m.group(1))
            if isinstance(parsed, dict):
                diff_meta = {k: str(v) for k, v in parsed.items() if v is not None}
        except json.JSONDecodeError:
            diff_meta = {}

    outcome_changed = (
        "previous_outcome" in diff_meta
        or "new_outcome" in diff_meta
        or "selected_outcome updated" in clean_details
    )
    rationale_changed = (
        "previous_rationale" in diff_meta
        or "new_rationale" in diff_meta
        or "rationale updated" in clean_details
    )
    if not outcome_changed and not rationale_changed:
        return (clean_details, None)

    return (
        clean_details,
        EvolutionHighlight(
            outcome_changed=outcome_changed,
            rationale_changed=rationale_changed,
            previous_outcome=diff_meta.get("previous_outcome"),
            new_outcome=diff_meta.get("new_outcome"),
            previous_rationale=diff_meta.get("previous_rationale"),
            new_rationale=diff_meta.get("new_rationale"),
        ),
    )


class EvolutionService:
    @staticmethod
    def get_note_evolution(
        session: Session,
        workspace_id: uuid.UUID,
        root_item_id: uuid.UUID,
        current_user: User | None = None,
    ) -> EvolutionTimelineRead:
        versions = list(
            session.exec(
                select(KnowledgeItem)
                .where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.root_item_id == root_item_id,
                )
                .order_by(KnowledgeItem.version_number.asc(), KnowledgeItem.created_at.asc())
            ).all()
        )
        # Allow passing a specific version id as fallback, resolving its root_item_id
        if not versions:
            single = session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.id == root_item_id,
                )
            ).first()
            if not single:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Knowledge item lineage not found in this workspace",
                )
            root_item_id = single.root_item_id
            versions = list(
                session.exec(
                    select(KnowledgeItem)
                    .where(
                        KnowledgeItem.workspace_id == workspace_id,
                        KnowledgeItem.root_item_id == root_item_id,
                    )
                    .order_by(KnowledgeItem.version_number.asc(), KnowledgeItem.created_at.asc())
                ).all()
            )

        version_ids = {v.id for v in versions}
        lineage_ids = version_ids | {root_item_id}
        version_by_id = {v.id: v for v in versions}
        latest_title = versions[-1].title

        events: list[EvolutionEventRead] = []
        actor_ids: set[uuid.UUID] = set()

        # Lookup audit events for knowledge versions (provides actor_id & stored change summary/reason)
        k_audits = session.exec(
            select(AuditEvent).where(
                AuditEvent.workspace_id == workspace_id,
                AuditEvent.target_type == "knowledge",
                AuditEvent.target_id.in_(list(version_ids)),
            )
        ).all()
        audit_by_version: dict[uuid.UUID, AuditEvent] = {}
        for a in k_audits:
            if a.target_id and a.action in ("knowledge_created", "knowledge_updated"):
                audit_by_version[a.target_id] = a

        # 1) Version created & supersession events
        prev_version: KnowledgeItem | None = None
        for v in versions:
            aud = audit_by_version.get(v.id)
            actor_id = aud.changed_by if aud else None
            if actor_id:
                actor_ids.add(actor_id)
            change_summary = ""
            if aud and aud.details:
                try:
                    parsed = json.loads(aud.details)
                    if isinstance(parsed, dict) and parsed.get("reason"):
                        change_summary = f" — {parsed['reason']}"
                except json.JSONDecodeError:
                    pass

            events.append(
                EvolutionEventRead(
                    at=_norm_dt(v.created_at),
                    type="version_created",
                    actor_id=actor_id,
                    title=f"Version {v.version_number} created: {v.title}",
                    detail=f"Recorded version v{v.version_number}{change_summary}",
                    source_ref=EvolutionSourceRef(
                        entity_type="note",
                        entity_id=v.id,
                        version_number=v.version_number,
                        previous_version_id=prev_version.id if prev_version else None,
                        label=f"{v.title} (v{v.version_number})",
                    ),
                )
            )
            prev_version = v

            if v.superseded_by_id is not None:
                successor = version_by_id.get(v.superseded_by_id)
                sup_ref = _resolve_linked_ref(
                    session, workspace_id, current_user, "note", v.superseded_by_id
                )
                sup_at = _norm_dt(v.valid_until or (successor.created_at if successor else v.updated_at))
                events.append(
                    EvolutionEventRead(
                        at=sup_at,
                        type="superseded",
                        actor_id=actor_id,
                        title=f"v{v.version_number} superseded by {sup_ref.label}",
                        detail=f"Version v{v.version_number} marked superseded (previous content preserved).",
                        source_ref=EvolutionSourceRef(
                            entity_type="note",
                            entity_id=sup_ref.entity_id,
                            version_number=successor.version_number if successor and not sup_ref.restricted else None,
                            previous_version_id=v.id,
                            label=sup_ref.label,
                            restricted=sup_ref.restricted,
                        ),
                    )
                )

        # 2) Linked / derived notes (FR-092, AT-19) + restricted cross-workspace reference placeholders
        seen_link_keys: set[tuple[str, str]] = set()
        lineage_titles_lower = {v.title.strip().lower() for v in versions if v.title.strip()}
        lineage_str_ids = {str(uid) for uid in lineage_ids}

        # Outgoing UUID source_references on versions in this lineage
        for v in versions:
            for ref_str in _deserialize_list(v.source_references):
                for m_id in UUID_RE.findall(ref_str):
                    if m_id in lineage_str_ids:
                        continue
                    target_uuid = uuid.UUID(m_id)
                    key = ("out", str(target_uuid))
                    if key in seen_link_keys:
                        continue
                    seen_link_keys.add(key)
                    target_ref = _resolve_linked_ref(
                        session, workspace_id, current_user, "note", target_uuid
                    )
                    if target_ref.restricted and session.get(DecisionRecord, target_uuid) is not None:
                        target_ref = _resolve_linked_ref(
                            session, workspace_id, current_user, "decision", target_uuid
                        )
                    events.append(
                        EvolutionEventRead(
                            at=_norm_dt(v.created_at),
                            type="derived_note_linked",
                            actor_id=None,
                            title=f"Linked reference in v{v.version_number}: {target_ref.label}",
                            detail=(
                                "Restricted linked record"
                                if target_ref.restricted
                                else f"Referenced from v{v.version_number} ({ref_str[:120]})"
                            ),
                            source_ref=target_ref,
                        )
                    )

        # Incoming derived/linked notes within this workspace
        other_notes = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == workspace_id,
                KnowledgeItem.root_item_id != root_item_id,
                KnowledgeItem.superseded_by_id.is_(None),
            )
        ).all()
        for other in other_notes:
            other_refs = _deserialize_list(other.source_references)
            matched = False
            for r in other_refs:
                if any(sid in r for sid in lineage_str_ids) or r.strip().lower() in lineage_titles_lower:
                    matched = True
                    break
            if not matched:
                # Also detect [[Title]] wiki-links inside note content
                for title_low in lineage_titles_lower:
                    if f"[[{title_low}]]" in other.content.lower():
                        matched = True
                        break
            if matched and ("in", str(other.root_item_id)) not in seen_link_keys:
                seen_link_keys.add(("in", str(other.root_item_id)))
                events.append(
                    EvolutionEventRead(
                        at=_norm_dt(other.created_at),
                        type="derived_note_linked",
                        actor_id=None,
                        title=f"Derived note linked: {other.title}",
                        detail=f"Note '{other.title}' (v{other.version_number}) links or derives from this lineage.",
                        source_ref=EvolutionSourceRef(
                            entity_type="note",
                            entity_id=other.id,
                            version_number=other.version_number,
                            label=other.title,
                        ),
                    )
                )

        # Evidence references linking decisions -> this note lineage
        ev_refs = session.exec(
            select(EvidenceReference).where(
                (EvidenceReference.knowledge_version_id.in_(list(version_ids)))
                | (EvidenceReference.knowledge_item_id == root_item_id)
            )
        ).all()
        for er in ev_refs:
            dec_ref = _resolve_linked_ref(session, workspace_id, current_user, "decision", er.decision_id)
            events.append(
                EvolutionEventRead(
                    at=_norm_dt(er.created_at),
                    type="evidence_added",
                    actor_id=None,
                    title=f"Cited as evidence ({er.relationship_label}): {dec_ref.label}",
                    detail=(
                        "Restricted linked record"
                        if dec_ref.restricted
                        else (er.evidence_description or f"Attached to decision '{dec_ref.label}'")
                    ),
                    source_ref=dec_ref,
                )
            )

        # 3) Review flags, tasks, contradictions, accepted gaps
        rev_events, rev_actors = _collect_review_events(
            session, workspace_id, lineage_ids, {"knowledge_item", "note"}, current_user
        )
        events.extend(rev_events)
        actor_ids.update(rev_actors)

        task_events, task_actors = _collect_task_events(session, workspace_id, "note", lineage_ids)
        events.extend(task_events)
        actor_ids.update(task_actors)

        cont_events, cont_actors = _collect_contradiction_events(
            session, workspace_id, lineage_ids, current_user
        )
        events.extend(cont_events)
        actor_ids.update(cont_actors)

        gap_events, gap_actors = _collect_gap_events(
            session, workspace_id, lineage_ids, note_lineage_ids=lineage_ids
        )
        events.extend(gap_events)
        actor_ids.update(gap_actors)

        # Populate actor names and sort chronologically
        names = _actor_map(session, actor_ids)
        for ev in events:
            if ev.actor_id and not ev.actor_name:
                ev.actor_name = names.get(ev.actor_id)

        events.sort(
            key=lambda e: (
                _norm_dt(e.at),
                EVENT_ORDER_PRIORITY.get(e.type, 50),
                e.title,
                str(e.source_ref.entity_id or ""),
            )
        )

        return EvolutionTimelineRead(
            subject_type="note",
            subject_id=root_item_id,
            workspace_id=workspace_id,
            title=latest_title,
            total_events=len(events),
            has_history_beyond_initial=len(versions) > 1 or len(events) > 1,
            events=events,
        )

    @staticmethod
    def get_decision_evolution(
        session: Session,
        workspace_id: uuid.UUID,
        decision_id: uuid.UUID,
        current_user: User | None = None,
    ) -> EvolutionTimelineRead:
        decision = session.exec(
            select(DecisionRecord).where(
                DecisionRecord.id == decision_id,
                DecisionRecord.workspace_id == workspace_id,
            )
        ).first()
        if not decision:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Decision record not found in this workspace",
            )

        events: list[EvolutionEventRead] = []
        actor_ids: set[uuid.UUID] = {decision.created_by}
        subject_set = {decision.id}

        audits = session.exec(
            select(AuditEvent)
            .where(
                AuditEvent.workspace_id == workspace_id,
                AuditEvent.entity_id == decision.id,
            )
            .order_by(AuditEvent.created_at.asc())
        ).all()

        evidence_rows = session.exec(
            select(EvidenceReference)
            .where(EvidenceReference.decision_id == decision.id)
            .order_by(EvidenceReference.created_at.asc())
        ).all()
        ev_by_index = list(evidence_rows)
        ev_matched_ids: set[uuid.UUID] = set()
        ev_audit_idx = 0

        saw_created = False
        saw_superseded_link = False

        for aud in audits:
            actor_ids.add(aud.changed_by)
            at_dt = _norm_dt(aud.occurred_at or aud.created_at)

            if aud.action == "created":
                saw_created = True
                events.append(
                    EvolutionEventRead(
                        at=at_dt,
                        type="decision_created",
                        actor_id=aud.changed_by,
                        title=f"Decision created: {decision.title}",
                        detail=aud.details,
                        source_ref=EvolutionSourceRef(
                            entity_type="decision",
                            entity_id=decision.id,
                            label=decision.title,
                        ),
                    )
                )
            elif aud.action == "updated":
                clean_detail, highlight = _parse_decision_update_audit(aud.details)
                title = "Decision details updated"
                if highlight and (highlight.outcome_changed or highlight.rationale_changed):
                    changed_parts = []
                    if highlight.outcome_changed:
                        changed_parts.append("outcome")
                    if highlight.rationale_changed:
                        changed_parts.append("rationale")
                    title = f"Updated {', '.join(changed_parts)}"
                events.append(
                    EvolutionEventRead(
                        at=at_dt,
                        type="decision_updated",
                        actor_id=aud.changed_by,
                        title=title,
                        detail=clean_detail,
                        source_ref=EvolutionSourceRef(
                            entity_type="decision",
                            entity_id=decision.id,
                            label=decision.title,
                        ),
                        highlights=highlight,
                    )
                )
            elif aud.action == "status_changed":
                sup_match = SUPERSEDED_BY_RE.search(aud.details or "")
                clean_detail = SUPERSEDED_BY_RE.sub("", aud.details or "").strip("; ")
                events.append(
                    EvolutionEventRead(
                        at=at_dt,
                        type="decision_status_changed",
                        actor_id=aud.changed_by,
                        title="Decision status changed",
                        detail=clean_detail,
                        source_ref=EvolutionSourceRef(
                            entity_type="decision",
                            entity_id=decision.id,
                            label=decision.title,
                        ),
                    )
                )
                if sup_match or "'superseded'" in (aud.details or "").lower():
                    saw_superseded_link = True
                    target_id = uuid.UUID(sup_match.group(1)) if sup_match else None
                    sup_ref = (
                        _resolve_linked_ref(session, workspace_id, current_user, "decision", target_id)
                        if target_id is not None
                        else EvolutionSourceRef(
                            entity_type="decision",
                            entity_id=decision.id,
                            label=decision.title,
                        )
                    )
                    sup_title = (
                        f"Superseded by {sup_ref.label}"
                        if target_id is not None
                        else "Decision marked superseded"
                    )
                    events.append(
                        EvolutionEventRead(
                            at=at_dt,
                            type="superseded",
                            actor_id=aud.changed_by,
                            title=sup_title,
                            detail=clean_detail,
                            source_ref=sup_ref,
                        )
                    )
            elif aud.action == "evidence_attached":
                matched_ev = ev_by_index[ev_audit_idx] if ev_audit_idx < len(ev_by_index) else None
                ev_audit_idx += 1
                if matched_ev:
                    ev_matched_ids.add(matched_ev.id)
                    note_ref = _resolve_linked_ref(
                        session,
                        workspace_id,
                        current_user,
                        "note",
                        matched_ev.knowledge_version_id,
                    )
                    events.append(
                        EvolutionEventRead(
                            at=at_dt,
                            type="evidence_added",
                            actor_id=aud.changed_by,
                            title=f"Evidence added ({matched_ev.relationship_label}): {note_ref.label}",
                            detail=(
                                "Restricted linked record"
                                if note_ref.restricted
                                else (matched_ev.evidence_description or aud.details)
                            ),
                            source_ref=note_ref,
                        )
                    )
                else:
                    events.append(
                        EvolutionEventRead(
                            at=at_dt,
                            type="evidence_added",
                            actor_id=aud.changed_by,
                            title="Evidence added",
                            detail=aud.details,
                            source_ref=EvolutionSourceRef(
                                entity_type="evidence",
                                entity_id=None,
                                label="Evidence attachment",
                            ),
                        )
                    )

        if not saw_created:
            events.append(
                EvolutionEventRead(
                    at=_norm_dt(decision.created_at),
                    type="decision_created",
                    actor_id=decision.created_by,
                    title=f"Decision created: {decision.title}",
                    detail=f"Initial status '{decision.status}'",
                    source_ref=EvolutionSourceRef(
                        entity_type="decision",
                        entity_id=decision.id,
                        label=decision.title,
                    ),
                )
            )

        # Fallback for directly inserted EvidenceReference rows lacking audit events
        for er in ev_by_index:
            if er.id in ev_matched_ids:
                continue
            note_ref = _resolve_linked_ref(
                session, workspace_id, current_user, "note", er.knowledge_version_id
            )
            events.append(
                EvolutionEventRead(
                    at=_norm_dt(er.created_at),
                    type="evidence_added",
                    actor_id=None,
                    title=f"Evidence added ({er.relationship_label}): {note_ref.label}",
                    detail=(
                        "Restricted linked record"
                        if note_ref.restricted
                        else (er.evidence_description or f"Attached {note_ref.label}")
                    ),
                    source_ref=note_ref,
                )
            )

        # Predecessor decisions pointing to THIS decision as `[superseded_by:<decision.id>]`
        incoming_sup_audits = session.exec(
            select(AuditEvent).where(
                AuditEvent.workspace_id == workspace_id,
                AuditEvent.action == "status_changed",
                AuditEvent.details.contains(f"[superseded_by:{decision.id}]"),
            )
        ).all()
        for inc in incoming_sup_audits:
            if inc.entity_id is None or inc.entity_id == decision.id:
                continue
            actor_ids.add(inc.changed_by)
            pred_ref = _resolve_linked_ref(
                session, workspace_id, current_user, "decision", inc.entity_id
            )
            events.append(
                EvolutionEventRead(
                    at=_norm_dt(inc.occurred_at or inc.created_at),
                    type="superseded",
                    actor_id=inc.changed_by,
                    title=f"Supersedes prior decision: {pred_ref.label}",
                    detail="Linked as successor decision in the supersession chain.",
                    source_ref=pred_ref,
                )
            )

        if decision.status == "superseded" and not saw_superseded_link:
            events.append(
                EvolutionEventRead(
                    at=_norm_dt(decision.updated_at),
                    type="superseded",
                    actor_id=None,
                    title="Decision superseded",
                    detail="Decision status is superseded.",
                    source_ref=EvolutionSourceRef(
                        entity_type="decision",
                        entity_id=decision.id,
                        label=decision.title,
                    ),
                )
            )

        # Review flags, tasks, contradictions, accepted gaps
        rev_events, rev_actors = _collect_review_events(
            session, workspace_id, subject_set, {"decision_record", "decision"}, current_user
        )
        events.extend(rev_events)
        actor_ids.update(rev_actors)

        task_events, task_actors = _collect_task_events(
            session, workspace_id, "decision", subject_set
        )
        events.extend(task_events)
        actor_ids.update(task_actors)

        cont_events, cont_actors = _collect_contradiction_events(
            session, workspace_id, subject_set, current_user
        )
        events.extend(cont_events)
        actor_ids.update(cont_actors)

        gap_events, gap_actors = _collect_gap_events(session, workspace_id, subject_set)
        events.extend(gap_events)
        actor_ids.update(gap_actors)

        names = _actor_map(session, actor_ids)
        for ev in events:
            if ev.actor_id and not ev.actor_name:
                ev.actor_name = names.get(ev.actor_id)

        events.sort(
            key=lambda e: (
                _norm_dt(e.at),
                EVENT_ORDER_PRIORITY.get(e.type, 50),
                e.title,
                str(e.source_ref.entity_id or ""),
            )
        )

        return EvolutionTimelineRead(
            subject_type="decision",
            subject_id=decision.id,
            workspace_id=workspace_id,
            title=decision.title,
            total_events=len(events),
            has_history_beyond_initial=len(events) > 1,
            events=events,
        )
