"""
dashboard_service.py — M13 Personal Dashboard & Authorized Activity Feed (FR-113, FR-114, AT-25).
"""
from datetime import datetime, timezone
import uuid
from sqlmodel import Session, select
from app.models.contradiction import ContradictionCandidate, ContradictionStatus
from app.models.decision import AuditEvent, DecisionRecord
from app.models.gap import GapStatus, KnowledgeGap
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewFlag, ReviewStatus
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.schemas.dashboard import (
    DashboardActivityItem,
    DashboardCounts,
    DashboardNoteItem,
    DashboardResponse,
)


def _norm_dt(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class DashboardService:
    @staticmethod
    def get_dashboard(session: Session, workspace_id: uuid.UUID) -> DashboardResponse:
        notes = list(
            session.exec(
                select(KnowledgeItem)
                .where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.superseded_by_id.is_(None),
                    KnowledgeItem.is_archived == False,  # noqa: E712
                )
                .order_by(KnowledgeItem.updated_at.desc(), KnowledgeItem.created_at.desc())
            ).all()
        )
        decisions = list(
            session.exec(
                select(DecisionRecord).where(DecisionRecord.workspace_id == workspace_id)
            ).all()
        )
        open_tasks = list(
            session.exec(
                select(Task).where(
                    Task.workspace_id == workspace_id,
                    Task.status != TaskStatus.DONE.value,
                )
            ).all()
        )
        pending_reviews = list(
            session.exec(
                select(ReviewFlag).where(
                    ReviewFlag.workspace_id == workspace_id,
                    ReviewFlag.status == ReviewStatus.PENDING.value,
                )
            ).all()
        )
        open_contradictions = list(
            session.exec(
                select(ContradictionCandidate).where(
                    ContradictionCandidate.workspace_id == workspace_id,
                    ContradictionCandidate.status == ContradictionStatus.SUGGESTED.value,
                )
            ).all()
        )
        open_gaps = list(
            session.exec(
                select(KnowledgeGap).where(
                    KnowledgeGap.workspace_id == workspace_id,
                    KnowledgeGap.status == GapStatus.OPEN.value,
                )
            ).all()
        )

        counts = DashboardCounts(
            notes=len(notes),
            decisions=len(decisions),
            open_tasks=len(open_tasks),
            pending_reviews=len(pending_reviews),
            open_contradictions=len(open_contradictions),
            open_gaps=len(open_gaps),
        )

        recent_notes = [
            DashboardNoteItem(
                id=n.id,
                root_item_id=n.root_item_id,
                title=n.title,
                version_number=n.version_number,
                updated_at=_norm_dt(n.updated_at),
            )
            for n in notes[:5]
        ]

        # Authorized activity feed: 10 latest non-denied events in this workspace
        audits = list(
            session.exec(
                select(AuditEvent)
                .where(
                    AuditEvent.workspace_id == workspace_id,
                    (AuditEvent.outcome.is_(None)) | (AuditEvent.outcome != "denied"),
                )
                .order_by(AuditEvent.created_at.desc())
                .limit(25)
            ).all()
        )
        actor_ids = list({a.changed_by for a in audits})
        actor_map: dict[uuid.UUID, str] = {}
        if actor_ids:
            for u in session.exec(select(User).where(User.id.in_(actor_ids))).all():
                actor_map[u.id] = u.full_name

        activity_feed: list[DashboardActivityItem] = []
        for a in audits:
            if len(activity_feed) >= 10:
                break
            summary = f"{a.action.replace('_', ' ')}"
            if a.target_type:
                summary = f"{a.target_type}: {summary}"
            activity_feed.append(
                DashboardActivityItem(
                    id=a.id,
                    at=_norm_dt(a.occurred_at or a.created_at),
                    action=a.action,
                    target_type=a.target_type,
                    target_id=a.target_id or a.entity_id,
                    actor_id=a.changed_by,
                    actor_name=actor_map.get(a.changed_by),
                    summary=summary,
                )
            )

        return DashboardResponse(
            workspace_id=workspace_id,
            counts=counts,
            recent_notes=recent_notes,
            activity_feed=activity_feed,
        )
