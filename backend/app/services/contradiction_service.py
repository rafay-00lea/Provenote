"""
contradiction_service.py — M8 Contradiction Detection (FR-078 .. FR-084).

Architecture:
  - Pure rule & pairing functions (stateless, easy to unit-test independently):
      * significant_tokens
      * should_pair_records
      * check_temporal_guard
      * detect_polarity_contradiction
      * detect_numeric_contradiction
      * detect_decision_vs_evidence
      * evaluate_pair_rules
  - Orchestrator (`ContradictionService`):
      * scan_workspace (pair cap 200, dismissal memory, optional policy-gated AI)
      * list_candidates / get_candidate_detail (non-disclosing placeholder for unreadable sources)
      * review_candidate (confirm|dismiss|defer|resolve with required rationale,
        reuses ReviewFlag / ReviewActionLog, optional explicit supersession on resolve,
        emits AuditEvent & append-only ContradictionReview row)
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import re
import uuid
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlmodel import Session, select
from app.core.config import settings
from app.models.contradiction import (
    ContradictionCandidate,
    ContradictionConfidence,
    ContradictionMethod,
    ContradictionReview,
    ContradictionStatus,
    ContradictionType,
)
from app.models.decision import AuditEvent, DecisionRecord
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewActionLog, ReviewFlag, ReviewFlagType, ReviewStatus
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.contradiction import (
    ContradictionCandidateRead,
    ContradictionDetailRead,
    ContradictionReviewRead,
    ContradictionReviewRequest,
    ContradictionScanResponse,
)
from app.services.ai_service import AIProviderError, _tokenize, get_ai_provider
from app.services.audit_service import emit_audit_event
from app.services.knowledge_service import _deserialize_list

MAX_PAIRS_PER_SCAN = 200

POLARITY_PAIRS: tuple[tuple[str, str], ...] = (
    (r"\b(?:use|using|adopt|adopted)\b", r"\b(?:do\s+not\s+use|not\s+use|avoid|reject|rejected)\b"),
    (r"\b(?:enable|enabled)\b", r"\b(?:disable|disabled)\b"),
    (r"\b(?:approve|approved)\b", r"\b(?:reject|rejected)\b"),
    (r"\b(?:allow|allowed)\b", r"\b(?:forbid|forbidden|disallow|disallowed|prohibit|prohibited)\b"),
    (r"\balways\b", r"\bnever\b"),
    (r"\b(?:increase|increased|raise|raised)\b", r"\b(?:decrease|decreased|reduce|reduced|lower|lowered)\b"),
)

# Matches "budget: 5000 USD", "timeout = 30 s", "max_retries is 3"
NUMERIC_PATTERN = re.compile(
    r"\b([a-zA-Z][a-zA-Z0-9_\-]{1,30})\s*(?::|=|\bis\b)\s*\$?\s*(\d+(?:\.\d+)?)\s*([a-zA-Z%/$]{0,12})"
)

DECISION_NEGATION_RE = re.compile(
    r"\b(?:no\s+longer|deprecated|replaced\s+by|contradicts|do\s+not\s+use|not\s+use|abandoned|revert)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SourceSnapshot:
    source_type: str  # "note" | "decision"
    source_id: uuid.UUID
    root_id: uuid.UUID
    version: int
    title: str
    text: str
    outcome_text: str
    tags: frozenset[str]
    superseded_by_id: uuid.UUID | None
    valid_from: datetime | None
    valid_until: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class RuleMatch:
    contradiction_type: str
    confidence: str
    explanation: str
    statement_a: str
    statement_b: str


def _norm_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def significant_tokens(text: str) -> set[str]:
    """Return meaningful lowercase tokens (length >= 3, excluding stopwords)."""
    return {t for t in _tokenize(text) if len(t) >= 3}


def _split_sentences(text: str) -> list[str]:
    raw = re.split(r"(?<=[.!?])\s+|\r?\n+", text.strip())
    return [s.strip() for s in raw if s and s.strip()]


def should_pair_records(a: SourceSnapshot, b: SourceSnapshot) -> bool:
    """Pair distinct records in the same workspace that share tags or >=2 significant tokens."""
    if a.source_id == b.source_id:
        return False
    if a.source_type == "note" and b.source_type == "note" and a.root_id == b.root_id:
        return False
    if a.tags and b.tags and (a.tags & b.tags):
        return True
    tokens_a = significant_tokens(f"{a.title} {a.text}")
    tokens_b = significant_tokens(f"{b.title} {b.text}")
    return len(tokens_a & tokens_b) >= 2


def check_temporal_guard(a: SourceSnapshot, b: SourceSnapshot) -> str | None:
    """FR-084: return annotation if superseded or effective validity intervals do not overlap."""
    if a.superseded_by_id == b.source_id or b.superseded_by_id == a.source_id:
        return "Temporal guard: one record supersedes the other; statements belong to different revisions."
    a_from, a_until = _norm_dt(a.valid_from), _norm_dt(a.valid_until)
    b_from, b_until = _norm_dt(b.valid_from), _norm_dt(b.valid_until)
    if a_until is not None and b_from is not None and a_until <= b_from:
        return "Temporal guard: effective intervals do not overlap (Statement A ended before Statement B began)."
    if b_until is not None and a_from is not None and b_until <= a_from:
        return "Temporal guard: effective intervals do not overlap (Statement B ended before Statement A began)."
    return None


def detect_polarity_contradiction(text_a: str, text_b: str) -> RuleMatch | None:
    """Detect opposing polarity verbs/adverbs across shared-topic sentences."""
    sents_a = _split_sentences(text_a) or [text_a.strip()]
    sents_b = _split_sentences(text_b) or [text_b.strip()]
    for sa in sents_a:
        toks_a = significant_tokens(sa)
        for sb in sents_b:
            toks_b = significant_tokens(sb)
            # Require at least one shared topic token between sentences to avoid unrelated false triggers
            if not (toks_a & toks_b):
                continue
            low_a = sa.lower()
            low_b = sb.lower()
            for pos_pat, neg_pat in POLARITY_PAIRS:
                if (re.search(pos_pat, low_a) and re.search(neg_pat, low_b)) or (
                    re.search(neg_pat, low_a) and re.search(pos_pat, low_b)
                ):
                    return RuleMatch(
                        contradiction_type=ContradictionType.DIRECT.value,
                        confidence=ContradictionConfidence.HIGH.value,
                        explanation="Opposing polarity detected on the same topic across statements.",
                        statement_a=sa[:400],
                        statement_b=sb[:400],
                    )
    return None


def detect_numeric_contradiction(text_a: str, text_b: str) -> RuleMatch | None:
    """Detect conflicting numeric values for the same labelled quantity."""
    def _extract_quantities(text: str) -> dict[str, tuple[float, str, str]]:
        found: dict[str, tuple[float, str, str]] = {}
        for line in _split_sentences(text):
            for match in NUMERIC_PATTERN.finditer(line):
                label = " ".join(match.group(1).lower().split())
                if label in ("version", "v", "step", "port"):
                    continue
                val = float(match.group(2))
                unit = match.group(3).strip().lower()
                found[label] = (val, unit, line[:400])
        return found

    qa = _extract_quantities(text_a)
    qb = _extract_quantities(text_b)
    for label, (val_a, unit_a, stmt_a) in qa.items():
        if label not in qb:
            continue
        val_b, unit_b, stmt_b = qb[label]
        if val_a != val_b:
            unit_note = ""
            if unit_a and unit_b and unit_a != unit_b:
                unit_note = f" (units differ: '{unit_a}' vs '{unit_b}')"
            return RuleMatch(
                contradiction_type=ContradictionType.NUMERIC.value,
                confidence=ContradictionConfidence.HIGH.value,
                explanation=f"Conflicting numeric value for '{label}': {val_a:g} {unit_a} vs {val_b:g} {unit_b}{unit_note}.".strip(),
                statement_a=stmt_a,
                statement_b=stmt_b,
            )
    return None


def detect_decision_vs_evidence(a: SourceSnapshot, b: SourceSnapshot) -> RuleMatch | None:
    """Detect tension between a decision's selected outcome and a newer note on the same subject."""
    if a.source_type == b.source_type:
        return None
    decision, note = (a, b) if a.source_type == "decision" else (b, a)
    if _norm_dt(note.created_at) < _norm_dt(decision.created_at):
        return None

    dec_text = f"{decision.title}. {decision.outcome_text}".strip()
    dec_tokens = significant_tokens(dec_text)
    note_tokens = significant_tokens(f"{note.title} {note.text}")
    if len(dec_tokens & note_tokens) < 1:
        return None

    polarity = detect_polarity_contradiction(dec_text, note.text)
    if polarity:
        stmt_a, stmt_b = (
            (polarity.statement_a, polarity.statement_b)
            if a.source_type == "decision"
            else (polarity.statement_b, polarity.statement_a)
        )
        return RuleMatch(
            contradiction_type=ContradictionType.DECISION_VS_EVIDENCE.value,
            confidence=ContradictionConfidence.HIGH.value,
            explanation="Newer note contradicts the selected decision outcome.",
            statement_a=stmt_a,
            statement_b=stmt_b,
        )

    numeric = detect_numeric_contradiction(dec_text, note.text)
    if numeric:
        stmt_a, stmt_b = (
            (numeric.statement_a, numeric.statement_b)
            if a.source_type == "decision"
            else (numeric.statement_b, numeric.statement_a)
        )
        return RuleMatch(
            contradiction_type=ContradictionType.DECISION_VS_EVIDENCE.value,
            confidence=numeric.confidence,
            explanation=f"Decision outcome numeric conflict with newer note: {numeric.explanation}",
            statement_a=stmt_a,
            statement_b=stmt_b,
        )

    for sent in _split_sentences(note.text):
        if DECISION_NEGATION_RE.search(sent) and (significant_tokens(sent) & dec_tokens):
            excerpt_dec = decision.outcome_text[:400] or dec_text[:400]
            stmt_a, stmt_b = (excerpt_dec, sent[:400]) if a.source_type == "decision" else (sent[:400], excerpt_dec)
            return RuleMatch(
                contradiction_type=ContradictionType.DECISION_VS_EVIDENCE.value,
                confidence=ContradictionConfidence.MEDIUM.value,
                explanation="Newer note questions or deprecates the selected decision outcome.",
                statement_a=stmt_a,
                statement_b=stmt_b,
            )
    return None


def evaluate_pair_rules(a: SourceSnapshot, b: SourceSnapshot) -> RuleMatch | None:
    """Run all deterministic rule checks in priority order for a single pair."""
    dec_match = detect_decision_vs_evidence(a, b)
    if dec_match:
        return dec_match
    num_match = detect_numeric_contradiction(a.text, b.text)
    if num_match:
        return num_match
    return detect_polarity_contradiction(a.text, b.text)


def _canonical_order(a: SourceSnapshot, b: SourceSnapshot) -> tuple[SourceSnapshot, SourceSnapshot]:
    return (a, b) if str(a.source_id) <= str(b.source_id) else (b, a)


def _decision_version(session: Session, decision_id: uuid.UUID) -> int:
    updates = session.exec(
        select(func.count(AuditEvent.id)).where(
            AuditEvent.entity_id == decision_id,
            AuditEvent.action.in_(["updated", "status_changed"]),
        )
    ).one()
    return 1 + int(updates or 0)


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


def _load_snapshots(session: Session, workspace_id: uuid.UUID) -> list[SourceSnapshot]:
    snapshots: list[SourceSnapshot] = []
    notes = session.exec(
        select(KnowledgeItem).where(
            KnowledgeItem.workspace_id == workspace_id,
            KnowledgeItem.superseded_by_id.is_(None),
            KnowledgeItem.is_archived == False,  # noqa: E712
        )
    ).all()
    for n in notes:
        snapshots.append(
            SourceSnapshot(
                source_type="note",
                source_id=n.id,
                root_id=n.root_item_id,
                version=n.version_number,
                title=n.title,
                text=f"{n.title}. {n.content}".strip(),
                outcome_text="",
                tags=frozenset(t.lower() for t in _deserialize_list(n.tags)),
                superseded_by_id=n.superseded_by_id,
                valid_from=n.valid_from,
                valid_until=n.valid_until,
                created_at=n.created_at,
            )
        )

    decisions = session.exec(
        select(DecisionRecord).where(DecisionRecord.workspace_id == workspace_id)
    ).all()
    for d in decisions:
        snapshots.append(
            SourceSnapshot(
                source_type="decision",
                source_id=d.id,
                root_id=d.id,
                version=_decision_version(session, d.id),
                title=d.title,
                text=f"{d.title}. {d.decision_question} Outcome: {d.selected_outcome}. {d.rationale}",
                outcome_text=f"Selected outcome: {d.selected_outcome}",
                tags=frozenset(),
                superseded_by_id=None,
                valid_from=None,
                valid_until=None,
                created_at=d.created_at,
            )
        )
    return snapshots


def _candidate_to_read(
    session: Session,
    workspace_id: uuid.UUID,
    c: ContradictionCandidate,
    current_user: User | None = None,
) -> ContradictionCandidateRead:
    ws_readable = _can_read_workspace(session, workspace_id, current_user) if current_user else True

    def _resolve_source(src_type: str, src_id: uuid.UUID) -> tuple[bool, str | None]:
        if not ws_readable:
            return (False, "[Restricted source]")
        if src_type == "note":
            rec = session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.id == src_id,
                    KnowledgeItem.workspace_id == workspace_id,
                )
            ).first()
            return (True, rec.title) if rec else (False, "[Restricted source]")
        rec_d = session.exec(
            select(DecisionRecord).where(
                DecisionRecord.id == src_id,
                DecisionRecord.workspace_id == workspace_id,
            )
        ).first()
        return (True, rec_d.title) if rec_d else (False, "[Restricted source]")

    a_ok, a_title = _resolve_source(c.source_a_type, c.source_a_id)
    b_ok, b_title = _resolve_source(c.source_b_type, c.source_b_id)

    return ContradictionCandidateRead(
        id=c.id,
        workspace_id=c.workspace_id,
        source_a_type=c.source_a_type,
        source_a_id=c.source_a_id,
        source_a_version=c.source_a_version,
        source_a_title=a_title,
        source_a_readable=a_ok,
        statement_a=c.statement_a if a_ok else "[Restricted statement — insufficient permissions]",
        source_b_type=c.source_b_type,
        source_b_id=c.source_b_id,
        source_b_version=c.source_b_version,
        source_b_title=b_title,
        source_b_readable=b_ok,
        statement_b=c.statement_b if b_ok else "[Restricted statement — insufficient permissions]",
        type=c.type,
        confidence=c.confidence,
        explanation=c.explanation,
        method=c.method,
        status=c.status,
        temporal_note=c.temporal_note,
        review_flag_id=c.review_flag_id,
        supersede_note_id=c.supersede_note_id,
        is_suggestion=c.is_suggestion,
        suggestion_label=c.suggestion_label,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


class ContradictionService:
    @staticmethod
    def scan_workspace(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        note_id: uuid.UUID | None = None,
        include_ai: bool = True,
        current_user: User | None = None,
    ) -> ContradictionScanResponse:
        """Orchestrate contradiction detection without altering any source record status."""
        snapshots = _load_snapshots(session, workspace_id)
        focus_snapshot: SourceSnapshot | None = None
        if note_id is not None:
            focus_snapshot = next(
                (s for s in snapshots if s.source_type == "note" and s.source_id == note_id),
                None,
            )
            if focus_snapshot is None:
                # Try resolving via root_item_id if an older version UUID was passed
                note_obj = session.exec(
                    select(KnowledgeItem).where(
                        KnowledgeItem.id == note_id,
                        KnowledgeItem.workspace_id == workspace_id,
                    )
                ).first()
                if not note_obj:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Note not found in this workspace",
                    )
                focus_snapshot = next(
                    (s for s in snapshots if s.source_type == "note" and s.root_id == note_obj.root_item_id),
                    None,
                )

        existing_rows = list(
            session.exec(
                select(ContradictionCandidate).where(
                    ContradictionCandidate.workspace_id == workspace_id
                )
            ).all()
        )
        existing_by_key = {
            (r.source_a_id, r.source_a_version, r.source_b_id, r.source_b_version): r
            for r in existing_rows
        }

        pairs_to_check: list[tuple[SourceSnapshot, SourceSnapshot]] = []
        if focus_snapshot is not None:
            for other in snapshots:
                if should_pair_records(focus_snapshot, other):
                    pairs_to_check.append(_canonical_order(focus_snapshot, other))
        else:
            for i in range(len(snapshots)):
                for j in range(i + 1, len(snapshots)):
                    if should_pair_records(snapshots[i], snapshots[j]):
                        pairs_to_check.append(_canonical_order(snapshots[i], snapshots[j]))
                    if len(pairs_to_check) >= MAX_PAIRS_PER_SCAN:
                        break
                if len(pairs_to_check) >= MAX_PAIRS_PER_SCAN:
                    break

        pairs_to_check = pairs_to_check[:MAX_PAIRS_PER_SCAN]
        ai_enabled = include_ai and settings.AI_PROVIDER.lower() not in ("disabled", "none", "off")
        provider = get_ai_provider() if ai_enabled else None

        temporal_annotations: list[str] = []
        created_or_active: list[ContradictionCandidate] = []
        seen_keys: set[tuple[uuid.UUID, int, uuid.UUID, int]] = set()
        now = datetime.now(timezone.utc)

        for raw_a, raw_b in pairs_to_check:
            a, b = _canonical_order(raw_a, raw_b)
            pair_key = (a.source_id, a.version, b.source_id, b.version)
            if pair_key in seen_keys:
                continue
            seen_keys.add(pair_key)

            # FR-083: dismissed/reviewed exact version pair is never re-raised
            if pair_key in existing_by_key:
                prev = existing_by_key[pair_key]
                if prev.status == ContradictionStatus.SUGGESTED.value:
                    created_or_active.append(prev)
                continue

            # FR-084: temporal guard skips flagging & returns annotation
            temporal_note = check_temporal_guard(a, b)
            if temporal_note is not None:
                temporal_annotations.append(f"{a.title} vs {b.title}: {temporal_note}")
                continue

            rule_match = evaluate_pair_rules(a, b)
            stmt_a = rule_match.statement_a if rule_match else _split_sentences(a.text)[0][:400]
            stmt_b = rule_match.statement_b if rule_match else _split_sentences(b.text)[0][:400]

            method = ContradictionMethod.RULE.value
            confidence = rule_match.confidence if rule_match else ContradictionConfidence.LOW.value
            explanation = rule_match.explanation if rule_match else ""
            c_type = rule_match.contradiction_type if rule_match else ContradictionType.DIRECT.value

            if ai_enabled and provider is not None:
                try:
                    ai_res = provider.classify_contradiction(stmt_a, stmt_b)
                except AIProviderError:
                    ai_res = None

                if ai_res:
                    ai_conf = ai_res.get("confidence", "low")
                    if ai_conf not in ("low", "medium", "high"):
                        ai_conf = "low"
                    ai_expl = str(ai_res.get("explanation", "")).strip()

                    if rule_match is not None:
                        method = ContradictionMethod.RULE_AI.value
                        confidence = ai_conf if ai_res.get("contradicts") else ContradictionConfidence.LOW.value
                        if ai_expl:
                            explanation = f"{explanation} ({ai_expl})"
                    elif ai_res.get("contradicts"):
                        # Without rule evidence, AI may ONLY create a 'low' confidence candidate
                        rule_match = RuleMatch(
                            contradiction_type=ContradictionType.DIRECT.value,
                            confidence=ContradictionConfidence.LOW.value,
                            explanation=ai_expl or "AI classifier flagged potential contradiction between excerpts.",
                            statement_a=stmt_a,
                            statement_b=stmt_b,
                        )
                        method = ContradictionMethod.AI.value
                        confidence = ContradictionConfidence.LOW.value
                        explanation = rule_match.explanation

            if rule_match is None:
                continue

            cand = ContradictionCandidate(
                workspace_id=workspace_id,
                source_a_type=a.source_type,
                source_a_id=a.source_id,
                source_a_version=a.version,
                statement_a=stmt_a,
                source_b_type=b.source_type,
                source_b_id=b.source_id,
                source_b_version=b.version,
                statement_b=stmt_b,
                type=c_type,
                confidence=confidence,
                explanation=explanation,
                method=method,
                status=ContradictionStatus.SUGGESTED.value,
                is_suggestion=True,
                suggestion_label="suggestion",
                created_at=now,
                updated_at=now,
            )
            session.add(cand)
            existing_by_key[pair_key] = cand
            created_or_active.append(cand)

        session.commit()
        for c in created_or_active:
            session.refresh(c)

        return ContradictionScanResponse(
            scanned_pairs=len(pairs_to_check),
            temporal_annotated_count=len(temporal_annotations),
            temporal_annotations=temporal_annotations,
            candidates=[
                _candidate_to_read(session, workspace_id, c, current_user)
                for c in created_or_active
            ],
        )

    @staticmethod
    def list_candidates(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        status_filter: ContradictionStatus | None = None,
        type_filter: ContradictionType | None = None,
        note_id: uuid.UUID | None = None,
        current_user: User | None = None,
    ) -> list[ContradictionCandidateRead]:
        query = select(ContradictionCandidate).where(
            ContradictionCandidate.workspace_id == workspace_id
        )
        if status_filter is not None:
            query = query.where(ContradictionCandidate.status == status_filter.value)
        if type_filter is not None:
            query = query.where(ContradictionCandidate.type == type_filter.value)
        if note_id is not None:
            query = query.where(
                (ContradictionCandidate.source_a_id == note_id)
                | (ContradictionCandidate.source_b_id == note_id)
            )
        rows = list(
            session.exec(query.order_by(ContradictionCandidate.created_at.desc())).all()
        )
        return [_candidate_to_read(session, workspace_id, r, current_user) for r in rows]

    @staticmethod
    def get_candidate_detail(
        session: Session,
        workspace_id: uuid.UUID,
        candidate_id: uuid.UUID,
        current_user: User | None = None,
    ) -> ContradictionDetailRead:
        cand = session.exec(
            select(ContradictionCandidate).where(
                ContradictionCandidate.id == candidate_id,
                ContradictionCandidate.workspace_id == workspace_id,
            )
        ).first()
        if not cand:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Contradiction candidate not found in this workspace",
            )
        base = _candidate_to_read(session, workspace_id, cand, current_user)
        revs = list(
            session.exec(
                select(ContradictionReview)
                .where(ContradictionReview.candidate_id == cand.id)
                .order_by(ContradictionReview.at.asc())
            ).all()
        )
        actor_ids = list({r.actor_id for r in revs})
        actor_map: dict[uuid.UUID, str] = {}
        if actor_ids:
            for u in session.exec(select(User).where(User.id.in_(actor_ids))).all():
                actor_map[u.id] = u.full_name
        rev_reads = [
            ContradictionReviewRead(
                id=r.id,
                candidate_id=r.candidate_id,
                actor_id=r.actor_id,
                actor_name=actor_map.get(r.actor_id),
                action=r.action,
                rationale=r.rationale,
                at=r.at,
            )
            for r in revs
        ]
        return ContradictionDetailRead(**base.model_dump(), reviews=rev_reads)

    @staticmethod
    def review_candidate(
        session: Session,
        workspace_id: uuid.UUID,
        candidate_id: uuid.UUID,
        req: ContradictionReviewRequest,
        current_user: User,
    ) -> ContradictionDetailRead:
        cand = session.exec(
            select(ContradictionCandidate).where(
                ContradictionCandidate.id == candidate_id,
                ContradictionCandidate.workspace_id == workspace_id,
            )
        ).first()
        if not cand:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Contradiction candidate not found in this workspace",
            )

        now = datetime.now(timezone.utc)
        action = req.action
        status_map = {
            "confirm": ContradictionStatus.CONFIRMED.value,
            "dismiss": ContradictionStatus.DISMISSED.value,
            "defer": ContradictionStatus.DEFERRED.value,
            "resolve": ContradictionStatus.RESOLVED.value,
        }
        cand.status = status_map[action]
        cand.updated_at = now

        # Reuse existing ReviewFlag + ReviewActionLog code (FR-082 "contradicts" link)
        flag: ReviewFlag | None = None
        if cand.review_flag_id is not None:
            flag = session.get(ReviewFlag, cand.review_flag_id)

        if action == "confirm" and flag is None:
            flag = ReviewFlag(
                workspace_id=workspace_id,
                entity_type="knowledge_item" if cand.source_a_type == "note" else "decision_record",
                entity_id=cand.source_a_id,
                flag_type=ReviewFlagType.CONFLICT.value,
                status=ReviewStatus.CONFIRMED.value,
                reason=f"contradicts ({cand.type}): {req.rationale}",
                is_suggestion=True,
                suggestion_label="suggestion",
                suggested_conflict_id=cand.source_b_id,
                suggested_conflict_title=None,
                reviewed_by=current_user.id,
                action_taken="confirm",
                action_notes=req.rationale,
                reviewed_at=now,
                created_at=now,
                updated_at=now,
            )
            session.add(flag)
            session.flush()
            cand.review_flag_id = flag.id

        if flag is not None:
            flag.status = status_map[action]
            flag.action_taken = action
            flag.reviewed_by = current_user.id
            flag.reviewed_at = now
            flag.action_notes = req.rationale
            flag.updated_at = now
            session.add(flag)
            session.add(
                ReviewActionLog(
                    flag_id=flag.id,
                    workspace_id=workspace_id,
                    reviewer_id=current_user.id,
                    action=action,
                    notes=req.rationale,
                    created_at=now,
                )
            )

        # Optional user-chosen supersession ONLY on resolve (FR-082)
        if action == "resolve" and req.supersede_source_id is not None:
            if req.supersede_source_id not in (cand.source_a_id, cand.source_b_id):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="supersede_source_id must reference one of the two sources in this candidate",
                )
            winning_id = (
                cand.source_b_id
                if req.supersede_source_id == cand.source_a_id
                else cand.source_a_id
            )
            old_note = session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.id == req.supersede_source_id,
                    KnowledgeItem.workspace_id == workspace_id,
                )
            ).first()
            winning_note = session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.id == winning_id,
                    KnowledgeItem.workspace_id == workspace_id,
                )
            ).first()
            if not old_note or not winning_note:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Supersession requires both sources to be notes in this workspace",
                )
            old_note.superseded_by_id = winning_note.id
            old_note.valid_until = now
            old_note.updated_at = now
            session.add(old_note)
            cand.supersede_note_id = old_note.id

        session.add(cand)
        session.add(
            ContradictionReview(
                candidate_id=cand.id,
                workspace_id=workspace_id,
                actor_id=current_user.id,
                action=action,
                rationale=req.rationale,
                at=now,
            )
        )
        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action=f"contradiction_{action}",
            changed_by=current_user.id,
            target_type="contradiction",
            target_id=cand.id,
            outcome="success",
            details={"status": cand.status},
        )
        session.commit()
        return ContradictionService.get_candidate_detail(
            session, workspace_id, cand.id, current_user
        )
