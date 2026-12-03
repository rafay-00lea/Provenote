import uuid
from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewActionLog, ReviewFlag, ReviewFlagType, ReviewStatus
from app.models.user import User
from app.schemas.review import (
    ConflictCandidateCreate,
    ReviewActionLogRead,
    ReviewActionRequest,
    ReviewFlagRead,
)


class ReviewService:
    @staticmethod
    def scan_stale_records(
        session: Session, workspace_id: uuid.UUID
    ) -> list[ReviewFlagRead]:
        """
        Scan workspace for active knowledge items past their configured review date.
        Creates or updates a pending ReviewFlag for each overdue record with a clear reason.
        """
        now = datetime.now(timezone.utc)

        # Query active knowledge items with a configured review_date
        query = select(KnowledgeItem).where(
            KnowledgeItem.workspace_id == workspace_id,
            KnowledgeItem.superseded_by_id.is_(None),
            KnowledgeItem.is_archived == False,  # noqa: E712
            KnowledgeItem.review_date.is_not(None),  # type: ignore
        )
        items = session.exec(query).all()

        flags: list[ReviewFlag] = []
        for item in items:
            if item.review_date and item.review_date <= now:
                # Check if a pending or deferred flag already exists
                existing_flag = session.exec(
                    select(ReviewFlag).where(
                        ReviewFlag.workspace_id == workspace_id,
                        ReviewFlag.entity_id == item.id,
                        ReviewFlag.flag_type == ReviewFlagType.STALE.value,
                        ReviewFlag.status.in_([ReviewStatus.PENDING.value, ReviewStatus.DEFERRED.value]),
                    )
                ).first()

                reason = (
                    f"Configured review date ({item.review_date.strftime('%Y-%m-%d')}) "
                    f"is past due. Content may be outdated."
                )

                if existing_flag:
                    existing_flag.reason = reason
                    existing_flag.review_date = item.review_date
                    existing_flag.updated_at = now
                    session.add(existing_flag)
                    flags.append(existing_flag)
                else:
                    new_flag = ReviewFlag(
                        workspace_id=workspace_id,
                        entity_type="knowledge_item",
                        entity_id=item.id,
                        flag_type=ReviewFlagType.STALE.value,
                        status=ReviewStatus.PENDING.value,
                        reason=reason,
                        is_suggestion=False,
                        suggestion_label="stale_record",
                        review_date=item.review_date,
                        created_at=now,
                        updated_at=now,
                    )
                    session.add(new_flag)
                    flags.append(new_flag)

        session.commit()
        for f in flags:
            session.refresh(f)

        return [ReviewService._to_read(session, f) for f in flags]

    @staticmethod
    def list_review_flags(
        session: Session,
        workspace_id: uuid.UUID,
        flag_type: str | None = None,
        status_filter: str | None = None,
    ) -> list[ReviewFlagRead]:
        """List review flags for a workspace with optional type and status filtering."""
        query = select(ReviewFlag).where(ReviewFlag.workspace_id == workspace_id)
        if flag_type:
            query = query.where(ReviewFlag.flag_type == flag_type)
        if status_filter:
            query = query.where(ReviewFlag.status == status_filter)
        query = query.order_by(ReviewFlag.created_at.desc())
        flags = session.exec(query).all()
        return [ReviewService._to_read(session, f) for f in flags]

    @staticmethod
    def get_review_flag(
        session: Session, workspace_id: uuid.UUID, flag_id: uuid.UUID
    ) -> ReviewFlag:
        """Retrieve a specific review flag by ID within the workspace."""
        flag = session.exec(
            select(ReviewFlag).where(
                ReviewFlag.id == flag_id,
                ReviewFlag.workspace_id == workspace_id,
            )
        ).first()
        if not flag:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Review flag not found in this workspace",
            )
        return flag

    @staticmethod
    def create_conflict_suggestion(
        session: Session,
        workspace_id: uuid.UUID,
        conflict_in: ConflictCandidateCreate,
        current_user: User,
    ) -> ReviewFlagRead:
        """
        Create a conflict candidate flag labelled explicitly as a suggestion.
        NEVER automatically changes factual status or content of source records.
        """
        # Verify primary entity exists in this workspace
        primary_item = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.id == conflict_in.entity_id,
                KnowledgeItem.workspace_id == workspace_id,
            )
        ).first()
        if not primary_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target knowledge record not found in this workspace",
            )

        # Verify suggested conflicting entity exists in this workspace
        conflicting_item = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.id == conflict_in.suggested_conflict_id,
                KnowledgeItem.workspace_id == workspace_id,
            )
        ).first()
        if not conflicting_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conflicting candidate record not found in this workspace",
            )

        now = datetime.now(timezone.utc)
        flag = ReviewFlag(
            workspace_id=workspace_id,
            entity_type=conflict_in.entity_type,
            entity_id=conflict_in.entity_id,
            flag_type=ReviewFlagType.CONFLICT.value,
            status=ReviewStatus.PENDING.value,
            reason=conflict_in.reason,
            is_suggestion=True,
            suggestion_label="suggestion",
            suggested_conflict_id=conflict_in.suggested_conflict_id,
            suggested_conflict_title=conflicting_item.title,
            created_at=now,
            updated_at=now,
        )
        session.add(flag)
        session.commit()
        session.refresh(flag)

        # Record action in action log as initially detected
        log_entry = ReviewActionLog(
            flag_id=flag.id,
            workspace_id=workspace_id,
            reviewer_id=current_user.id,
            action="suggested",
            notes=f"AI/System detected candidate conflict with '{conflicting_item.title}'",
            created_at=now,
        )
        session.add(log_entry)
        session.commit()

        return ReviewService._to_read(session, flag)

    @staticmethod
    def apply_review_action(
        session: Session,
        workspace_id: uuid.UUID,
        flag_id: uuid.UUID,
        action_in: ReviewActionRequest,
        current_user: User,
    ) -> ReviewFlagRead:
        """
        Apply a review action (confirm, dismiss, defer, resolve) to a review flag.
        Records the reviewer and action.
        NEVER automatically alters the factual status or content of source records.
        """
        valid_actions = {"confirm", "dismiss", "defer", "resolve"}
        clean_action = action_in.action.strip().lower()
        if clean_action not in valid_actions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid review action '{action_in.action}'. Must be one of: {', '.join(sorted(valid_actions))}",
            )

        flag = ReviewService.get_review_flag(session, workspace_id, flag_id)
        now = datetime.now(timezone.utc)

        # Map action to status
        status_map = {
            "confirm": ReviewStatus.CONFIRMED.value,
            "dismiss": ReviewStatus.DISMISSED.value,
            "defer": ReviewStatus.DEFERRED.value,
            "resolve": ReviewStatus.RESOLVED.value,
        }

        flag.status = status_map[clean_action]
        flag.action_taken = clean_action
        flag.reviewed_by = current_user.id
        flag.reviewed_at = now
        flag.action_notes = action_in.notes
        flag.updated_at = now

        # If action is defer and defer_until is provided, update review_date on the target item
        if clean_action == "defer" and action_in.defer_until:
            flag.review_date = action_in.defer_until
            target_item = session.get(KnowledgeItem, flag.entity_id)
            if target_item and target_item.workspace_id == workspace_id:
                target_item.review_date = action_in.defer_until
                session.add(target_item)

        session.add(flag)

        # Record action in audit log
        log_entry = ReviewActionLog(
            flag_id=flag.id,
            workspace_id=workspace_id,
            reviewer_id=current_user.id,
            action=clean_action,
            notes=action_in.notes,
            created_at=now,
        )
        session.add(log_entry)

        session.commit()
        session.refresh(flag)

        return ReviewService._to_read(session, flag)

    @staticmethod
    def get_review_history(
        session: Session, workspace_id: uuid.UUID, flag_id: uuid.UUID
    ) -> list[ReviewActionLogRead]:
        """Retrieve audit history of actions taken on a review flag."""
        # Verify flag belongs to workspace
        ReviewService.get_review_flag(session, workspace_id, flag_id)

        query = (
            select(ReviewActionLog)
            .where(
                ReviewActionLog.workspace_id == workspace_id,
                ReviewActionLog.flag_id == flag_id,
            )
            .order_by(ReviewActionLog.created_at.asc())
        )
        logs = session.exec(query).all()

        results: list[ReviewActionLogRead] = []
        for entry in logs:
            reviewer = session.get(User, entry.reviewer_id)
            read = ReviewActionLogRead.model_validate(entry)
            read.reviewer_name = reviewer.full_name if reviewer else None
            results.append(read)
        return results

    @staticmethod
    def _to_read(session: Session, flag: ReviewFlag) -> ReviewFlagRead:
        read = ReviewFlagRead.model_validate(flag)
        if flag.reviewed_by:
            reviewer = session.get(User, flag.reviewed_by)
            read.reviewed_by_name = reviewer.full_name if reviewer else None
        return read
