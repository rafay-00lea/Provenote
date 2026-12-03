"""
search_service.py — M6 Keyword & Time-Scoped Search (FR-058, FR-059, AT-06, AT-11).

Uses PostgreSQL full-text search (to_tsvector('simple', ...)) alongside parameterized ILIKE
when running on PostgreSQL, and portable parameterized LIKE/ILIKE fallback on SQLite.
Enforces workspace isolation, recorded-time as_of cutoff semantics, stable ordering, and pagination.
"""
from datetime import datetime, timezone
import html
import re
import uuid
from sqlalchemy import func, or_
from sqlmodel import Session, select
from app.models.decision import AuditEvent, DecisionRecord
from app.models.knowledge import KnowledgeItem
from app.models.task import Task
from app.models.user import User
from app.schemas.search import SearchResponse, SearchResultItem
from app.services.knowledge_service import _deserialize_list


def _norm_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_highlighted_snippet(text: str, query: str, max_len: int = 220) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    q = (query or "").strip()
    if not q:
        excerpt = raw[:max_len] + ("..." if len(raw) > max_len else "")
        return html.escape(excerpt)

    idx = raw.lower().find(q.lower())
    if idx == -1:
        # Try first whitespace token
        tokens = [t for t in q.split() if len(t) >= 2]
        for tok in tokens:
            idx = raw.lower().find(tok.lower())
            if idx != -1:
                break

    if idx != -1:
        start = max(0, idx - 60)
        end = min(len(raw), start + max_len)
        excerpt = ("..." if start > 0 else "") + raw[start:end] + ("..." if end < len(raw) else "")
    else:
        excerpt = raw[:max_len] + ("..." if len(raw) > max_len else "")

    escaped = html.escape(excerpt)
    pattern = re.compile(re.escape(html.escape(q)), re.IGNORECASE)
    if pattern.search(escaped):
        return pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", escaped)

    tokens = [t for t in q.split() if len(t) >= 2]
    for tok in tokens:
        tp = re.compile(re.escape(html.escape(tok)), re.IGNORECASE)
        if tp.search(escaped):
            escaped = tp.sub(lambda m: f"<mark>{m.group(0)}</mark>", escaped)
    return escaped


def _keyword_filter(session: Session, q: str, columns: list) -> object | None:
    """Build parameterized PostgreSQL FTS + ILIKE or portable SQLite LIKE predicate."""
    term = (q or "").strip()
    if not term:
        return None
    dialect = session.get_bind().dialect.name if session.get_bind() is not None else "sqlite"
    escaped = f"%{_escape_like(term)}%"
    like_clauses = [col.ilike(escaped, escape="\\") for col in columns]
    if dialect == "postgresql":
        ts_clauses = [
            func.to_tsvector("simple", col).op("@@")(func.plainto_tsquery("simple", term))
            for col in columns
        ]
        return or_(*(ts_clauses + like_clauses))
    return or_(*like_clauses)


class SearchService:
    @staticmethod
    def search_workspace(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        q: str = "",
        entity_type: str = "all",  # note | decision | task | all
        tag: str | None = None,
        author: str | None = None,
        status_filter: str | None = None,
        source: str | None = None,
        from_dt: datetime | None = None,
        to_dt: datetime | None = None,
        as_of: datetime | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> SearchResponse:
        norm_from = _norm_dt(from_dt)
        norm_to = _norm_dt(to_dt)
        norm_as_of = _norm_dt(as_of)
        norm_type = (entity_type or "all").strip().lower()
        tag_low = tag.strip().lower() if tag and tag.strip() else None
        status_low = status_filter.strip().lower() if status_filter and status_filter.strip() else None
        source_low = source.strip().lower() if source and source.strip() else None
        author_low = author.strip().lower() if author and author.strip() else None
        q_clean = (q or "").strip()

        results: list[SearchResultItem] = []
        author_ids: set[uuid.UUID] = set()

        # Preload users for author filter & display names
        all_users = session.exec(select(User)).all()
        user_by_id = {u.id: u for u in all_users}

        def _matches_author(uid: uuid.UUID | None) -> bool:
            if not author_low:
                return True
            if uid is None:
                return False
            if str(uid).lower() == author_low:
                return True
            u = user_by_id.get(uid)
            if not u:
                return False
            return author_low in (u.full_name or "").lower() or author_low in (u.email or "").lower()

        def _matches_time(created_at: datetime) -> bool:
            c = _norm_dt(created_at)
            if c is None:
                return True
            if norm_as_of is not None and c > norm_as_of:
                return False
            if norm_from is not None and c < norm_from:
                return False
            if norm_to is not None and c > norm_to:
                return False
            return True

        # 1. Knowledge notes
        if norm_type in ("all", "note"):
            stmt = select(KnowledgeItem).where(KnowledgeItem.workspace_id == workspace_id)
            if norm_as_of is None:
                stmt = stmt.where(KnowledgeItem.superseded_by_id.is_(None))
            kw = _keyword_filter(
                session,
                q_clean,
                [KnowledgeItem.title, KnowledgeItem.content, KnowledgeItem.tags],
            )
            if kw is not None:
                stmt = stmt.where(kw)
            raw_notes = list(session.exec(stmt).all())

            # If as_of is specified, pick latest version per root_item_id with created_at <= as_of
            if norm_as_of is not None:
                by_root: dict[uuid.UUID, KnowledgeItem] = {}
                for n in raw_notes:
                    nc = _norm_dt(n.created_at)
                    if nc is not None and nc > norm_as_of:
                        continue
                    prev = by_root.get(n.root_item_id)
                    if prev is None or n.version_number > prev.version_number:
                        by_root[n.root_item_id] = n
                notes = list(by_root.values())
            else:
                notes = raw_notes

            # Author lookup via AuditEvent
            note_ids = [n.id for n in notes]
            note_author_map: dict[uuid.UUID, uuid.UUID] = {}
            if note_ids:
                audits = session.exec(
                    select(AuditEvent).where(
                        AuditEvent.workspace_id == workspace_id,
                        AuditEvent.target_type == "knowledge",
                        AuditEvent.target_id.in_(note_ids),
                    )
                ).all()
                for a in audits:
                    if a.target_id:
                        note_author_map[a.target_id] = a.changed_by

            for n in notes:
                if not _matches_time(n.created_at):
                    continue
                n_tags = _deserialize_list(n.tags)
                if tag_low and not any(t.lower() == tag_low for t in n_tags):
                    continue
                n_status = (
                    "archived"
                    if n.is_archived
                    else ("superseded" if n.superseded_by_id else "active")
                )
                if status_low and n_status != status_low:
                    continue
                elif not status_low and n.is_archived:
                    continue
                n_sources = _deserialize_list(n.source_references)
                src_joined = ", ".join(n_sources)
                if source_low and source_low not in src_joined.lower():
                    continue
                uid = note_author_map.get(n.id)
                if not _matches_author(uid):
                    continue
                if uid:
                    author_ids.add(uid)
                results.append(
                    SearchResultItem(
                        id=n.id,
                        root_item_id=n.root_item_id,
                        type="note",
                        title=n.title,
                        snippet=_build_highlighted_snippet(
                            f"{n.title} — {n.content}", q_clean
                        ),
                        version_number=n.version_number,
                        status=n_status,
                        tags=n_tags,
                        author_id=uid,
                        author_name=user_by_id[uid].full_name if uid in user_by_id else None,
                        source=src_joined or None,
                        last_modified=_norm_dt(n.updated_at) or _norm_dt(n.created_at),
                        recorded_at=_norm_dt(n.created_at),
                    )
                )

        # 2. Decision records (skip if tag filter is specified since decisions have no tags)
        if norm_type in ("all", "decision") and not tag_low:
            stmt_d = select(DecisionRecord).where(DecisionRecord.workspace_id == workspace_id)
            kw_d = _keyword_filter(
                session,
                q_clean,
                [
                    DecisionRecord.title,
                    DecisionRecord.decision_question,
                    DecisionRecord.selected_outcome,
                    DecisionRecord.rationale,
                ],
            )
            if kw_d is not None:
                stmt_d = stmt_d.where(kw_d)
            for d in session.exec(stmt_d).all():
                if not _matches_time(d.created_at):
                    continue
                if status_low and d.status.lower() != status_low:
                    continue
                if source_low and source_low != "decision":
                    continue
                if not _matches_author(d.created_by):
                    continue
                author_ids.add(d.created_by)
                results.append(
                    SearchResultItem(
                        id=d.id,
                        type="decision",
                        title=d.title,
                        snippet=_build_highlighted_snippet(
                            f"Outcome: {d.selected_outcome}. {d.rationale}", q_clean
                        ),
                        version_number=1,
                        status=d.status,
                        tags=[],
                        author_id=d.created_by,
                        author_name=(
                            user_by_id[d.created_by].full_name
                            if d.created_by in user_by_id
                            else None
                        ),
                        source="decision",
                        last_modified=_norm_dt(d.updated_at) or _norm_dt(d.created_at),
                        recorded_at=_norm_dt(d.created_at),
                    )
                )

        # 3. Tasks (skip if tag filter is specified)
        if norm_type in ("all", "task") and not tag_low:
            stmt_t = select(Task).where(Task.workspace_id == workspace_id)
            kw_t = _keyword_filter(session, q_clean, [Task.title, Task.description])
            if kw_t is not None:
                stmt_t = stmt_t.where(kw_t)
            for t in session.exec(stmt_t).all():
                if not _matches_time(t.created_at):
                    continue
                if status_low and t.status.lower() != status_low:
                    continue
                if source_low and source_low not in (t.source_type or "").lower():
                    continue
                if not _matches_author(t.created_by):
                    continue
                author_ids.add(t.created_by)
                results.append(
                    SearchResultItem(
                        id=t.id,
                        type="task",
                        title=t.title,
                        snippet=_build_highlighted_snippet(
                            t.description or t.title, q_clean
                        ),
                        version_number=None,
                        status=t.status,
                        tags=[],
                        author_id=t.created_by,
                        author_name=(
                            user_by_id[t.created_by].full_name
                            if t.created_by in user_by_id
                            else None
                        ),
                        source=t.source_type,
                        last_modified=_norm_dt(t.updated_at) or _norm_dt(t.created_at),
                        recorded_at=_norm_dt(t.created_at),
                    )
                )

        # Stable deterministic ordering: newest last_modified first, then id asc
        results.sort(
            key=lambda item: (
                -(_norm_dt(item.last_modified) or datetime.min.replace(tzinfo=timezone.utc)).timestamp(),
                str(item.id),
            )
        )

        total = len(results)
        safe_page = max(1, page)
        safe_limit = max(1, min(limit, 100))
        start = (safe_page - 1) * safe_limit
        paged = results[start : start + safe_limit]

        time_basis = (
            f"recorded_at <= {norm_as_of.isoformat()}" if norm_as_of is not None else "latest_active"
        )

        return SearchResponse(
            query=q_clean,
            workspace_id=workspace_id,
            total=total,
            page=safe_page,
            limit=safe_limit,
            time_basis=time_basis,
            items=paged,
        )
