"""
gap_service.py — M9 Knowledge Gap Identification (FR-085 .. FR-088).

Pure detection helpers (stateless, ignores code blocks and URLs):
  * strip_code_and_urls
  * evaluate_decision_completeness (FR-085)
  * extract_wiki_links
  * extract_capitalized_concepts
  * extract_open_questions (FR-087)
  * detect_workspace_gaps_pure

Orchestrator (`GapService`):
  * scan_workspace (idempotent upsert via uq_knowledge_gap_key + auto-close answered open_question)
  * get_decision_completeness
  * list_gaps (grouped/filtered, non-disclosing placeholder for unreadable records)
  * review_gap (accept->task via M11 TaskService or stub note via KnowledgeService; dismiss; defer)
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
import uuid
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.models.decision import DecisionRecord, EvidenceReference
from app.models.gap import GapKind, GapReview, GapStatus, KnowledgeGap
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewFlag
from app.models.task import TaskSourceType
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.gap import (
    DecisionCompletenessRead,
    GapEvidenceItem,
    GapReviewRead,
    GapReviewRequest,
    GapScanResponse,
    KnowledgeGapRead,
)
from app.schemas.knowledge import KnowledgeItemCreate
from app.schemas.task import TaskFromSourceCreate
from app.services.audit_service import emit_audit_event
from app.services.knowledge_service import KnowledgeService, _deserialize_list
from app.services.task_service import TaskService

FENCED_CODE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
WIKI_LINK_RE = re.compile(r"\[\[([^\]\n]{1,120})\]\]")
CAP_CONCEPT_RE = re.compile(r"\b([A-Z][a-zA-Z0-9]{2,}(?:\s+[A-Z][a-zA-Z0-9]{2,}){1,2})\b")
OPEN_QUESTION_PREFIX_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:Q:|Question:|TODO\s+research\s*[:\-]?)\s*(.+?)\s*$",
    re.IGNORECASE,
)

STOP_CONCEPTS = frozenset({
    "the system",
    "this document",
    "decision record",
    "knowledge base",
    "next steps",
    "open questions",
    "action items",
})


def _norm_text(text: str) -> str:
    return " ".join(text.strip().lower().split())


def _norm_dt(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def strip_code_and_urls(text: str) -> str:
    """Remove fenced code blocks, inline code spans, and HTTP/HTTPS URLs before scanning."""
    cleaned = FENCED_CODE_RE.sub(" ", text)
    cleaned = INLINE_CODE_RE.sub(" ", cleaned)
    cleaned = URL_RE.sub(" ", cleaned)
    return cleaned


def evaluate_decision_completeness(
    decision: DecisionRecord,
    *,
    evidence_count: int,
    has_review_date: bool,
) -> DecisionCompletenessRead:
    """FR-085: Check rationale, evidence, owner, and review date on a decision."""
    rat = (decision.rationale or "").strip()
    has_rationale = bool(rat) and rat.lower() not in ("tbd", "todo", "n/a", "none")
    has_evidence = evidence_count > 0
    has_owner = decision.owner_id is not None

    missing: list[str] = []
    if not has_rationale:
        missing.append("missing rationale")
    if not has_evidence:
        missing.append("missing evidence")
    if not has_owner:
        missing.append("missing owner")
    if not has_review_date:
        missing.append("missing review date")

    return DecisionCompletenessRead(
        decision_id=decision.id,
        has_rationale=has_rationale,
        has_evidence=has_evidence,
        has_owner=has_owner,
        has_review_date=has_review_date,
        is_complete=len(missing) == 0,
        missing_elements=missing,
    )


def extract_wiki_links(content: str) -> list[str]:
    """Extract unique [[Target]] references outside code blocks & URLs."""
    cleaned = strip_code_and_urls(content)
    seen: set[str] = set()
    targets: list[str] = []
    for match in WIKI_LINK_RE.finditer(cleaned):
        raw = " ".join(match.group(1).strip().split())
        norm = raw.lower()
        if raw and norm not in seen:
            seen.add(norm)
            targets.append(raw)
    return targets


def extract_capitalized_concepts(content: str) -> list[str]:
    """Conservative extraction of multi-word TitleCase concepts outside code & URLs."""
    cleaned = strip_code_and_urls(content)
    seen: set[str] = set()
    found: list[str] = []
    for match in CAP_CONCEPT_RE.finditer(cleaned):
        phrase = " ".join(match.group(1).strip().split())
        norm = phrase.lower()
        if norm in STOP_CONCEPTS or norm in seen:
            continue
        seen.add(norm)
        found.append(phrase)
    return found


def extract_open_questions(content: str) -> list[str]:
    """FR-087: Capture lines ending with '?' or starting with 'Q:' / 'TODO research',
    strictly ignoring text inside code blocks and URLs."""
    cleaned = strip_code_and_urls(content)
    seen: set[str] = set()
    questions: list[str] = []
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        candidate: str | None = None
        m_prefix = OPEN_QUESTION_PREFIX_RE.match(line)
        if m_prefix:
            candidate = m_prefix.group(1).strip()
        elif line.endswith("?") and len(line) >= 8:
            candidate = line.lstrip("-* ").strip()
        if candidate:
            norm = _norm_text(candidate)
            if norm and norm not in seen:
                seen.add(norm)
                questions.append(candidate)
    return questions


@dataclass(frozen=True)
class DetectedGap:
    kind: str
    subject_type: str
    subject_id: uuid.UUID
    subject_version: int | None
    normalized_text: str
    title: str
    explanation: str
    suggested_action: str
    evidence: list[dict]


def _serialize_evidence(evidence: list[dict]) -> str:
    return json.dumps(evidence)


def _deserialize_evidence(raw: str) -> list[GapEvidenceItem]:
    try:
        items = json.loads(raw)
        if not isinstance(items, list):
            return []
        return [GapEvidenceItem(**item) for item in items]
    except Exception:
        return []


def _can_read_workspace(session: Session, workspace_id: uuid.UUID, user: User) -> bool:
    if user.is_superuser:
        return True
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


def _gap_to_read(
    session: Session,
    workspace_id: uuid.UUID,
    gap: KnowledgeGap,
    current_user: User | None = None,
    reviews: list[GapReviewRead] | None = None,
) -> KnowledgeGapRead:
    ws_ok = _can_read_workspace(session, workspace_id, current_user) if current_user else True
    raw_ev = _deserialize_evidence(gap.evidence_json)
    safe_ev: list[GapEvidenceItem] = []

    for ev in raw_ev:
        if not ws_ok:
            safe_ev.append(
                GapEvidenceItem(
                    entity_type=ev.entity_type,
                    entity_id=ev.entity_id,
                    title="[Restricted source]",
                    readable=False,
                )
            )
            continue
        if ev.entity_type == "note":
            rec = session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.id == ev.entity_id,
                    KnowledgeItem.workspace_id == workspace_id,
                )
            ).first()
            if rec:
                safe_ev.append(
                    GapEvidenceItem(entity_type="note", entity_id=rec.id, title=rec.title, readable=True)
                )
            else:
                safe_ev.append(
                    GapEvidenceItem(entity_type="note", entity_id=ev.entity_id, title="[Restricted source]", readable=False)
                )
        elif ev.entity_type == "decision":
            dec = session.exec(
                select(DecisionRecord).where(
                    DecisionRecord.id == ev.entity_id,
                    DecisionRecord.workspace_id == workspace_id,
                )
            ).first()
            if dec:
                safe_ev.append(
                    GapEvidenceItem(entity_type="decision", entity_id=dec.id, title=dec.title, readable=True)
                )
            else:
                safe_ev.append(
                    GapEvidenceItem(entity_type="decision", entity_id=ev.entity_id, title="[Restricted source]", readable=False)
                )

    subject_readable = ws_ok and all(e.readable for e in safe_ev) if safe_ev else ws_ok
    title = gap.title if subject_readable else "[Restricted gap]"
    explanation = gap.explanation if subject_readable else "[Restricted explanation — insufficient permissions]"

    return KnowledgeGapRead(
        id=gap.id,
        workspace_id=gap.workspace_id,
        kind=gap.kind,
        subject_type=gap.subject_type,
        subject_id=gap.subject_id,
        subject_version=gap.subject_version,
        subject_readable=subject_readable,
        title=title,
        explanation=explanation,
        suggested_action=gap.suggested_action,
        evidence=safe_ev,
        status=gap.status,
        created_task_id=gap.created_task_id,
        created_note_id=gap.created_note_id,
        created_at=gap.created_at,
        resolved_at=gap.resolved_at,
        reviews=reviews or [],
    )


class GapService:
    @staticmethod
    def get_decision_completeness(
        session: Session, workspace_id: uuid.UUID, decision_id: uuid.UUID
    ) -> DecisionCompletenessRead:
        dec = session.exec(
            select(DecisionRecord).where(
                DecisionRecord.id == decision_id,
                DecisionRecord.workspace_id == workspace_id,
            )
        ).first()
        if not dec:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Decision record not found in this workspace",
            )
        ev_count = len(
            session.exec(
                select(EvidenceReference.id).where(EvidenceReference.decision_id == dec.id)
            ).all()
        )
        has_rev_flag = (
            session.exec(
                select(ReviewFlag).where(
                    ReviewFlag.workspace_id == workspace_id,
                    ReviewFlag.entity_id == dec.id,
                    ReviewFlag.review_date.is_not(None),  # type: ignore
                )
            ).first()
            is not None
        )
        has_review_date = has_rev_flag or (getattr(dec, "review_date", None) is not None)
        return evaluate_decision_completeness(
            dec, evidence_count=ev_count, has_review_date=has_review_date
        )

    @staticmethod
    def scan_workspace(
        session: Session,
        workspace_id: uuid.UUID,
        current_user: User | None = None,
    ) -> GapScanResponse:
        """Idempotently detect workspace knowledge gaps (FR-085..FR-087)."""
        now = datetime.now(timezone.utc)
        notes = list(
            session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.superseded_by_id.is_(None),
                    KnowledgeItem.is_archived == False,  # noqa: E712
                )
            ).all()
        )
        decisions = list(
            session.exec(
                select(DecisionRecord).where(DecisionRecord.workspace_id == workspace_id)
            ).all()
        )
        ev_refs = list(
            session.exec(
                select(EvidenceReference).where(
                    EvidenceReference.decision_id.in_([d.id for d in decisions])
                )
            ).all()
            if decisions
            else []
        )
        review_flags = list(
            session.exec(
                select(ReviewFlag).where(
                    ReviewFlag.workspace_id == workspace_id,
                    ReviewFlag.review_date.is_not(None),  # type: ignore
                )
            ).all()
        )

        ev_count_by_dec: dict[uuid.UUID, int] = {}
        ev_count_by_note_root: dict[uuid.UUID, int] = {}
        ev_sources_by_note_root: dict[uuid.UUID, list[dict]] = {}
        dec_map = {d.id: d for d in decisions}

        for er in ev_refs:
            ev_count_by_dec[er.decision_id] = ev_count_by_dec.get(er.decision_id, 0) + 1
            ev_count_by_note_root[er.knowledge_item_id] = (
                ev_count_by_note_root.get(er.knowledge_item_id, 0) + 1
            )
            d = dec_map.get(er.decision_id)
            if d:
                ev_sources_by_note_root.setdefault(er.knowledge_item_id, []).append(
                    {"entity_type": "decision", "entity_id": str(d.id), "title": d.title}
                )

        review_date_entity_ids = {rf.entity_id for rf in review_flags}
        note_by_title_lower = {_norm_text(n.title): n for n in notes}
        note_by_root = {n.root_item_id: n for n in notes}

        detected: list[DetectedGap] = []
        complete_decision_ids: set[uuid.UUID] = set()
        active_questions_by_root: dict[uuid.UUID, set[str]] = {}

        # 1. Incomplete decisions (FR-085)
        for d in decisions:
            comp = evaluate_decision_completeness(
                d,
                evidence_count=ev_count_by_dec.get(d.id, 0),
                has_review_date=(d.id in review_date_entity_ids),
            )
            if comp.is_complete:
                complete_decision_ids.add(d.id)
            else:
                missing_str = ", ".join(comp.missing_elements)
                detected.append(
                    DetectedGap(
                        kind=GapKind.INCOMPLETE_DECISION.value,
                        subject_type="decision",
                        subject_id=d.id,
                        subject_version=None,
                        normalized_text="completeness",
                        title=f"Incomplete decision: {d.title}"[:255],
                        explanation=f"Decision '{d.title}' has completeness gaps: {missing_str}.",
                        suggested_action="Add missing rationale, evidence, owner, or review date.",
                        evidence=[{"entity_type": "decision", "entity_id": str(d.id), "title": d.title}],
                    )
                )

        # Track references for undefined_concept and sparse_topic
        tag_notes_map: dict[str, list[KnowledgeItem]] = {}
        phrase_notes_map: dict[str, tuple[str, list[KnowledgeItem]]] = {}
        title_ref_sources: dict[str, list[dict]] = {}

        for n in notes:
            ev_entry = {"entity_type": "note", "entity_id": str(n.id), "title": n.title}

            # 2. Broken [[wiki links]] (FR-086)
            for target in extract_wiki_links(n.content):
                norm_target = _norm_text(target)
                title_ref_sources.setdefault(norm_target, []).append(ev_entry)
                if norm_target not in note_by_title_lower:
                    detected.append(
                        DetectedGap(
                            kind=GapKind.BROKEN_LINK.value,
                            subject_type="note",
                            subject_id=n.root_item_id,
                            subject_version=n.version_number,
                            normalized_text=norm_target,
                            title=f"Broken link: [[{target}]]"[:255],
                            explanation=f"Note '{n.title}' references [[{target}]], which does not match any active note.",
                            suggested_action=f"Create defining note '{target}' or fix the link.",
                            evidence=[ev_entry],
                        )
                    )

            # 3. Open questions (FR-087)
            qs = extract_open_questions(n.content)
            active_questions_by_root[n.root_item_id] = {_norm_text(q) for q in qs}
            for q in qs:
                norm_q = _norm_text(q)
                detected.append(
                    DetectedGap(
                        kind=GapKind.OPEN_QUESTION.value,
                        subject_type="note",
                        subject_id=n.root_item_id,
                        subject_version=n.version_number,
                        normalized_text=norm_q,
                        title=q[:255],
                        explanation=f"Open question captured in '{n.title}' (v{n.version_number}).",
                        suggested_action="Answer in a note/decision or create a research task.",
                        evidence=[ev_entry],
                    )
                )

            # Tags & Capitalized concepts aggregation
            for tag in _deserialize_list(n.tags):
                norm_tag = _norm_text(tag)
                if norm_tag:
                    tag_notes_map.setdefault(norm_tag, []).append(n)
            for phrase in extract_capitalized_concepts(n.content):
                norm_p = _norm_text(phrase)
                if norm_p in phrase_notes_map:
                    existing_disp, lst = phrase_notes_map[norm_p]
                    if all(x.root_item_id != n.root_item_id for x in lst):
                        lst.append(n)
                else:
                    phrase_notes_map[norm_p] = (phrase, [n])

        # 4. Undefined concepts: tags or repeated TitleCase phrases in >= 2 notes with no defining note title
        seen_concepts: set[str] = set()
        for norm_tag, tag_notes in tag_notes_map.items():
            if len(tag_notes) >= 2 and norm_tag not in note_by_title_lower:
                seen_concepts.add(norm_tag)
                ev_list = [
                    {"entity_type": "note", "entity_id": str(x.id), "title": x.title}
                    for x in tag_notes
                ]
                detected.append(
                    DetectedGap(
                        kind=GapKind.UNDEFINED_CONCEPT.value,
                        subject_type="concept",
                        subject_id=uuid.uuid5(workspace_id, f"undefined_concept:{norm_tag}"),
                        subject_version=None,
                        normalized_text=norm_tag,
                        title=f"Undefined tag/concept: #{norm_tag}"[:255],
                        explanation=f"Tag '#{norm_tag}' appears across {len(tag_notes)} notes with no defining note titled '{norm_tag}'.",
                        suggested_action=f"Create an overview note titled '{norm_tag}'.",
                        evidence=ev_list,
                    )
                )

        for norm_p, (display_p, p_notes) in phrase_notes_map.items():
            if norm_p in seen_concepts or norm_p in note_by_title_lower:
                continue
            if len(p_notes) >= 2:
                seen_concepts.add(norm_p)
                ev_list = [
                    {"entity_type": "note", "entity_id": str(x.id), "title": x.title}
                    for x in p_notes
                ]
                detected.append(
                    DetectedGap(
                        kind=GapKind.UNDEFINED_CONCEPT.value,
                        subject_type="concept",
                        subject_id=uuid.uuid5(workspace_id, f"undefined_concept:{norm_p}"),
                        subject_version=None,
                        normalized_text=norm_p,
                        title=f"Undefined concept: {display_p}"[:255],
                        explanation=f"Concept '{display_p}' is referenced in {len(p_notes)} notes with no defining note.",
                        suggested_action=f"Create a defining note titled '{display_p}'.",
                        evidence=ev_list,
                    )
                )

        # 5. Sparse topics: used/defined in exactly 1 note while linked from >= 2 places
        for norm_title, target_note in note_by_title_lower.items():
            wiki_refs = [
                ref for ref in title_ref_sources.get(norm_title, [])
                if ref["entity_id"] != str(target_note.id)
            ]
            dec_refs = ev_sources_by_note_root.get(target_note.root_item_id, [])
            total_links = len(wiki_refs) + len(dec_refs)
            # Check how many notes share this topic's primary tag
            note_tags = [_norm_text(t) for t in _deserialize_list(target_note.tags)]
            tag_support = max((len(tag_notes_map.get(t, [])) for t in note_tags), default=1)
            if total_links >= 2 and tag_support <= 1:
                ev_list = [{"entity_type": "note", "entity_id": str(target_note.id), "title": target_note.title}] + wiki_refs + dec_refs
                detected.append(
                    DetectedGap(
                        kind=GapKind.SPARSE_TOPIC.value,
                        subject_type="note",
                        subject_id=target_note.root_item_id,
                        subject_version=target_note.version_number,
                        normalized_text=f"sparse:{norm_title}",
                        title=f"Sparse topic: {target_note.title}"[:255],
                        explanation=f"Topic '{target_note.title}' has only 1 supporting note despite {total_links} incoming references.",
                        suggested_action="Add supporting notes or empirical evidence for this topic.",
                        evidence=ev_list[:6],
                    )
                )

        # Also sparse tag: tag attached to exactly 1 note, while its title/links appear in >=2 places
        for norm_tag, t_notes in tag_notes_map.items():
            if len(t_notes) == 1 and norm_tag in note_by_title_lower:
                n = t_notes[0]
                if any(d.normalized_text == f"sparse:{norm_tag}" for d in detected):
                    continue
                total_refs = len(title_ref_sources.get(norm_tag, [])) + ev_count_by_note_root.get(n.root_item_id, 0)
                if total_refs >= 2:
                    ev_list = [{"entity_type": "note", "entity_id": str(n.id), "title": n.title}]
                    detected.append(
                        DetectedGap(
                            kind=GapKind.SPARSE_TOPIC.value,
                            subject_type="tag",
                            subject_id=uuid.uuid5(workspace_id, f"sparse_tag:{norm_tag}"),
                            subject_version=None,
                            normalized_text=norm_tag,
                            title=f"Sparse topic tag: #{norm_tag}"[:255],
                            explanation=f"Tag '#{norm_tag}' has only 1 supporting note while referenced {total_refs} times.",
                            suggested_action=f"Expand documentation tagged #{norm_tag}.",
                            evidence=ev_list,
                        )
                    )

        # Upsert idempotently
        existing_gaps = list(
            session.exec(
                select(KnowledgeGap).where(KnowledgeGap.workspace_id == workspace_id)
            ).all()
        )
        existing_by_key = {
            (g.kind, g.subject_id, g.normalized_text): g for g in existing_gaps
        }
        new_count = 0
        for dg in detected:
            key = (dg.kind, dg.subject_id, dg.normalized_text)
            if key in existing_by_key:
                prev = existing_by_key[key]
                # Refresh explanation/version if still open (never re-open accepted/dismissed/deferred)
                if prev.status == GapStatus.OPEN.value:
                    prev.explanation = dg.explanation
                    prev.evidence_json = _serialize_evidence(dg.evidence)
                    prev.subject_version = dg.subject_version
                    session.add(prev)
                continue
            gap_row = KnowledgeGap(
                workspace_id=workspace_id,
                kind=dg.kind,
                subject_type=dg.subject_type,
                subject_id=dg.subject_id,
                subject_version=dg.subject_version,
                normalized_text=dg.normalized_text,
                title=dg.title,
                explanation=dg.explanation,
                suggested_action=dg.suggested_action,
                evidence_json=_serialize_evidence(dg.evidence),
                status=GapStatus.OPEN.value,
                created_at=now,
            )
            session.add(gap_row)
            existing_by_key[key] = gap_row
            new_count += 1

        # Auto-close completed decisions & answered/removed open questions (FR-087)
        auto_closed_questions = 0
        for g in existing_gaps:
            if g.status != GapStatus.OPEN.value:
                continue
            if g.kind == GapKind.INCOMPLETE_DECISION.value and g.subject_id in complete_decision_ids:
                g.status = GapStatus.CLOSED.value
                g.resolved_at = now
                session.add(g)
            elif g.kind == GapKind.OPEN_QUESTION.value:
                still_in_note = g.normalized_text in active_questions_by_root.get(g.subject_id, set())
                q_note = note_by_root.get(g.subject_id)
                answered_by_link = False
                if q_note is not None:
                    q_time = _norm_dt(q_note.created_at)
                    for other_n in notes:
                        if other_n.root_item_id == g.subject_id:
                            continue
                        refs = _deserialize_evidence_or_strings(other_n.source_references)
                        ref_hit = (
                            str(q_note.id) in refs
                            or str(q_note.root_item_id) in refs
                            or f"[[{q_note.title.lower()}]]" in other_n.content.lower()
                        )
                        if ref_hit and _norm_dt(other_n.created_at) >= q_time:
                            answered_by_link = True
                            break
                if (not still_in_note) or answered_by_link:
                    g.status = GapStatus.CLOSED.value
                    g.resolved_at = now
                    session.add(g)
                    auto_closed_questions += 1

        session.commit()
        all_rows = list(
            session.exec(
                select(KnowledgeGap)
                .where(KnowledgeGap.workspace_id == workspace_id)
                .order_by(KnowledgeGap.created_at.desc())
            ).all()
        )
        open_count = sum(1 for r in all_rows if r.status == GapStatus.OPEN.value)
        return GapScanResponse(
            new_gaps=new_count,
            auto_closed_questions=auto_closed_questions,
            total_open=open_count,
            gaps=[_gap_to_read(session, workspace_id, r, current_user) for r in all_rows],
        )

    @staticmethod
    def list_gaps(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        kind_filter: GapKind | None = None,
        status_filter: GapStatus | None = None,
        current_user: User | None = None,
    ) -> list[KnowledgeGapRead]:
        query = select(KnowledgeGap).where(KnowledgeGap.workspace_id == workspace_id)
        if kind_filter is not None:
            query = query.where(KnowledgeGap.kind == kind_filter.value)
        if status_filter is not None:
            query = query.where(KnowledgeGap.status == status_filter.value)
        rows = list(session.exec(query.order_by(KnowledgeGap.created_at.desc())).all())
        return [_gap_to_read(session, workspace_id, r, current_user) for r in rows]

    @staticmethod
    def review_gap(
        session: Session,
        workspace_id: uuid.UUID,
        gap_id: uuid.UUID,
        req: GapReviewRequest,
        current_user: User,
    ) -> KnowledgeGapRead:
        gap = session.exec(
            select(KnowledgeGap).where(
                KnowledgeGap.id == gap_id,
                KnowledgeGap.workspace_id == workspace_id,
            )
        ).first()
        if not gap:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge gap not found in this workspace",
            )

        now = datetime.now(timezone.utc)
        created_entity_type: str | None = None
        created_entity_id: uuid.UUID | None = None

        if req.action == "accept":
            if req.create not in ("task", "note"):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="When action='accept', 'create' must be 'task' or 'note'",
                )
            if req.create == "task":
                # Reuse M11 TaskService.create_task_from_source(source_type="gap")
                task = TaskService.create_task_from_source(
                    session,
                    workspace_id,
                    TaskFromSourceCreate(
                        source_type=TaskSourceType.GAP,
                        source_id=gap.id,
                        source_version=gap.subject_version,
                        title=gap.title,
                        description=f"{gap.explanation}\n\nAction: {gap.suggested_action}\nRationale: {req.rationale}",
                        selected_text=gap.title,
                    ),
                    current_user,
                )
                gap.created_task_id = task.id
                created_entity_type = "task"
                created_entity_id = task.id
            else:
                # Create a stub note linked to this gap
                stub_title = gap.title.replace("Broken link: [[", "").rstrip("]")
                if stub_title.startswith("Undefined concept: "):
                    stub_title = stub_title.replace("Undefined concept: ", "", 1)
                elif stub_title.startswith("Undefined tag/concept: #"):
                    stub_title = stub_title.replace("Undefined tag/concept: #", "", 1)
                note = KnowledgeService.create_item(
                    session,
                    workspace_id,
                    KnowledgeItemCreate(
                        title=stub_title[:255],
                        content=(
                            f"# {stub_title}\n\n"
                            f"Created from knowledge gap ({gap.kind}): {gap.explanation}\n\n"
                            f"Rationale: {req.rationale}\n"
                        ),
                        source_references=[f"gap:{gap.id}"],
                    ),
                    changed_by=current_user.id,
                )
                gap.created_note_id = note.id
                created_entity_type = "note"
                created_entity_id = note.id
            gap.status = GapStatus.ACCEPTED.value
            gap.resolved_at = now
        elif req.action == "dismiss":
            gap.status = GapStatus.DISMISSED.value
            gap.resolved_at = now
        else:
            gap.status = GapStatus.DEFERRED.value

        session.add(gap)
        session.add(
            GapReview(
                gap_id=gap.id,
                workspace_id=workspace_id,
                actor_id=current_user.id,
                action=req.action,
                rationale=req.rationale,
                created_entity_type=created_entity_type,
                created_entity_id=created_entity_id,
                at=now,
            )
        )
        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action=f"gap_{req.action}",
            changed_by=current_user.id,
            target_type="gap",
            target_id=gap.id,
            outcome="success",
            details={"status": gap.status},
        )
        session.commit()
        session.refresh(gap)

        revs = list(
            session.exec(
                select(GapReview).where(GapReview.gap_id == gap.id).order_by(GapReview.at.asc())
            ).all()
        )
        rev_reads = [
            GapReviewRead(
                id=r.id,
                gap_id=r.gap_id,
                actor_id=r.actor_id,
                actor_name=current_user.full_name if r.actor_id == current_user.id else None,
                action=r.action,
                rationale=r.rationale,
                created_entity_type=r.created_entity_type,
                created_entity_id=r.created_entity_id,
                at=r.at,
            )
            for r in revs
        ]
        return _gap_to_read(session, workspace_id, gap, current_user, reviews=rev_reads)


def _deserialize_evidence_or_strings(raw: str) -> list[str]:
    return [str(x).lower() for x in _deserialize_list(raw)]
