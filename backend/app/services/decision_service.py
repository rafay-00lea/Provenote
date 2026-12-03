import json
import uuid
from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.models.decision import AuditEvent, DecisionRecord, DecisionStatus, EvidenceReference
from app.models.knowledge import KnowledgeItem
from app.models.user import User
from app.schemas.decision import (
    AuditEventRead,
    DecisionCreate,
    DecisionDetailRead,
    DecisionRead,
    DecisionStatusUpdate,
    DecisionUpdate,
    EvidenceCreate,
    EvidenceRead,
)

class DecisionService:
    @staticmethod
    def create_decision(
        session: Session,
        workspace_id: uuid.UUID,
        decision_in: DecisionCreate,
        current_user: User,
    ) -> DecisionRecord:
        now = datetime.now(timezone.utc)
        decision = DecisionRecord(
            workspace_id=workspace_id,
            title=decision_in.title,
            decision_question=decision_in.decision_question,
            selected_outcome=decision_in.selected_outcome,
            rationale=decision_in.rationale,
            status=decision_in.status.value,
            owner_id=decision_in.owner_id or current_user.id,
            decision_date=decision_in.decision_date or now,
            created_by=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(decision)
        session.flush()

        audit = AuditEvent(
            workspace_id=workspace_id,
            entity_type="decision",
            entity_id=decision.id,
            action="created",
            changed_by=current_user.id,
            details=f"Decision created with initial status '{decision.status}'",
            created_at=now,
            occurred_at=now,
            target_type="decision",
            target_id=decision.id,
            outcome="success",
        )
        session.add(audit)
        session.commit()
        session.refresh(decision)
        return decision

    @staticmethod
    def list_decisions(
        session: Session,
        workspace_id: uuid.UUID,
        status_filter: DecisionStatus | None = None,
    ) -> list[DecisionRead]:
        query = select(DecisionRecord).where(DecisionRecord.workspace_id == workspace_id)
        if status_filter:
            query = query.where(DecisionRecord.status == status_filter.value)
        query = query.order_by(DecisionRecord.created_at.desc())
        decisions = session.exec(query).all()

        if not decisions:
            return []

        user_ids = list({d.created_by for d in decisions})
        users = session.exec(select(User).where(User.id.in_(user_ids))).all()
        user_map = {u.id: u.full_name for u in users}

        decision_ids = [d.id for d in decisions]
        evidence_refs = session.exec(
            select(EvidenceReference).where(EvidenceReference.decision_id.in_(decision_ids))
        ).all()
        evidence_count_map: dict[uuid.UUID, int] = {}
        for er in evidence_refs:
            evidence_count_map[er.decision_id] = evidence_count_map.get(er.decision_id, 0) + 1

        results = []
        for d in decisions:
            read = DecisionRead.model_validate(d)
            read.created_by_name = user_map.get(d.created_by)
            read.evidence_count = evidence_count_map.get(d.id, 0)
            results.append(read)
        return results

    @staticmethod
    def get_decision(
        session: Session, workspace_id: uuid.UUID, decision_id: uuid.UUID
    ) -> DecisionRecord:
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
        return decision

    @staticmethod
    def get_decision_detail(
        session: Session, workspace_id: uuid.UUID, decision_id: uuid.UUID
    ) -> DecisionDetailRead:
        decision = DecisionService.get_decision(session, workspace_id, decision_id)

        creator = session.get(User, decision.created_by)
        evidence_list = DecisionService.list_evidence(session, workspace_id, decision_id)
        audit_history = DecisionService.get_decision_history(session, workspace_id, decision_id)

        detail = DecisionDetailRead.model_validate(decision)
        detail.created_by_name = creator.full_name if creator else None
        detail.evidence = evidence_list
        detail.evidence_count = len(evidence_list)
        detail.audit_history = audit_history
        return detail

    @staticmethod
    def update_decision(
        session: Session,
        workspace_id: uuid.UUID,
        decision_id: uuid.UUID,
        update_in: DecisionUpdate,
        current_user: User,
    ) -> DecisionDetailRead:
        decision = DecisionService.get_decision(session, workspace_id, decision_id)
        now = datetime.now(timezone.utc)

        changes = []
        diff_meta: dict[str, str] = {}
        if update_in.title is not None and update_in.title != decision.title:
            changes.append(f"title changed to '{update_in.title}'")
            decision.title = update_in.title
        if (
            update_in.decision_question is not None
            and update_in.decision_question != decision.decision_question
        ):
            changes.append("decision_question updated")
            decision.decision_question = update_in.decision_question
        if (
            update_in.selected_outcome is not None
            and update_in.selected_outcome != decision.selected_outcome
        ):
            diff_meta["previous_outcome"] = decision.selected_outcome
            diff_meta["new_outcome"] = update_in.selected_outcome
            changes.append(f"selected_outcome updated to '{update_in.selected_outcome}'")
            decision.selected_outcome = update_in.selected_outcome
        if update_in.rationale is not None and update_in.rationale != decision.rationale:
            diff_meta["previous_rationale"] = decision.rationale
            diff_meta["new_rationale"] = update_in.rationale
            changes.append("rationale updated")
            decision.rationale = update_in.rationale
        if update_in.owner_id is not None and update_in.owner_id != decision.owner_id:
            changes.append(f"owner changed to '{update_in.owner_id}'")
            decision.owner_id = update_in.owner_id
        if update_in.decision_date is not None and update_in.decision_date != decision.decision_date:
            changes.append("decision_date updated")
            decision.decision_date = update_in.decision_date

        if changes:
            decision.updated_at = now
            session.add(decision)
            details_text = f"Decision details updated: {'; '.join(changes)}"
            if diff_meta:
                details_text = f"{details_text}\n[diff:{json.dumps(diff_meta, sort_keys=True)}]"

            audit = AuditEvent(
                workspace_id=workspace_id,
                entity_type="decision",
                entity_id=decision.id,
                action="updated",
                changed_by=current_user.id,
                details=details_text,
                created_at=now,
                occurred_at=now,
                target_type="decision",
                target_id=decision.id,
                outcome="success",
            )
            session.add(audit)
            session.commit()
            session.refresh(decision)

        return DecisionService.get_decision_detail(session, workspace_id, decision_id)

    @staticmethod
    def update_decision_status(
        session: Session,
        workspace_id: uuid.UUID,
        decision_id: uuid.UUID,
        status_in: DecisionStatusUpdate,
        current_user: User,
    ) -> DecisionDetailRead:
        decision = DecisionService.get_decision(session, workspace_id, decision_id)
        old_status = decision.status
        new_status = status_in.status.value

        if old_status != new_status or status_in.superseded_by_decision_id is not None:
            now = datetime.now(timezone.utc)
            if status_in.superseded_by_decision_id is not None:
                if status_in.superseded_by_decision_id == decision.id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="A decision cannot supersede itself",
                    )
                successor = session.exec(
                    select(DecisionRecord).where(
                        DecisionRecord.id == status_in.superseded_by_decision_id,
                        DecisionRecord.workspace_id == workspace_id,
                    )
                ).first()
                if not successor:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Successor decision not found in this workspace",
                    )

            decision.status = new_status
            decision.updated_at = now
            session.add(decision)

            detail_parts = [f"Status changed from '{old_status}' to '{new_status}'"]
            if status_in.reason and status_in.reason.strip():
                detail_parts.append(f"Reason: {status_in.reason.strip()}")
            if status_in.superseded_by_decision_id is not None:
                detail_parts.append(f"[superseded_by:{status_in.superseded_by_decision_id}]")

            audit = AuditEvent(
                workspace_id=workspace_id,
                entity_type="decision",
                entity_id=decision.id,
                action="status_changed",
                changed_by=current_user.id,
                details="; ".join(detail_parts),
                created_at=now,
                occurred_at=now,
                target_type="decision",
                target_id=decision.id,
                outcome="success",
            )
            session.add(audit)
            session.commit()
            session.refresh(decision)

        return DecisionService.get_decision_detail(session, workspace_id, decision_id)

    @staticmethod
    def attach_evidence(
        session: Session,
        workspace_id: uuid.UUID,
        decision_id: uuid.UUID,
        evidence_in: EvidenceCreate,
        current_user: User,
    ) -> EvidenceRead:
        decision = DecisionService.get_decision(session, workspace_id, decision_id)

        # Retrieve knowledge item version
        knowledge_item = session.get(KnowledgeItem, evidence_in.knowledge_version_id)
        if not knowledge_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge item version not found",
            )

        # Enforce workspace isolation
        if knowledge_item.workspace_id != workspace_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot link evidence from another workspace",
            )

        # Check if already linked
        existing = session.exec(
            select(EvidenceReference).where(
                EvidenceReference.decision_id == decision.id,
                EvidenceReference.knowledge_version_id == knowledge_item.id,
            )
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This knowledge item version is already linked as evidence for this decision",
            )

        now = datetime.now(timezone.utc)
        evidence = EvidenceReference(
            decision_id=decision.id,
            knowledge_item_id=knowledge_item.root_item_id,
            knowledge_version_id=knowledge_item.id,
            evidence_description=evidence_in.evidence_description,
            relationship_label=evidence_in.relationship_label,
            created_at=now,
        )
        session.add(evidence)
        session.flush()

        audit = AuditEvent(
            workspace_id=workspace_id,
            entity_type="decision",
            entity_id=decision.id,
            action="evidence_attached",
            changed_by=current_user.id,
            details=f"Attached evidence from '{knowledge_item.title}' (version {knowledge_item.version_number})",
            created_at=now,
            occurred_at=now,
            target_type="decision",
            target_id=decision.id,
            outcome="success",
        )
        session.add(audit)
        session.commit()
        session.refresh(evidence)

        return EvidenceRead(
            id=evidence.id,
            decision_id=evidence.decision_id,
            knowledge_item_id=evidence.knowledge_item_id,
            knowledge_version_id=evidence.knowledge_version_id,
            knowledge_item_title=knowledge_item.title,
            version_number=knowledge_item.version_number,
            evidence_description=evidence.evidence_description,
            relationship_label=evidence.relationship_label,
            is_latest_version=(knowledge_item.superseded_by_id is None),
            created_at=evidence.created_at,
        )

    @staticmethod
    def list_evidence(
        session: Session, workspace_id: uuid.UUID, decision_id: uuid.UUID
    ) -> list[EvidenceRead]:
        decision = DecisionService.get_decision(session, workspace_id, decision_id)

        evidence_refs = session.exec(
            select(EvidenceReference)
            .where(EvidenceReference.decision_id == decision.id)
            .order_by(EvidenceReference.created_at.asc())
        ).all()

        if not evidence_refs:
            return []

        version_ids = [er.knowledge_version_id for er in evidence_refs]
        items = session.exec(
            select(KnowledgeItem).where(KnowledgeItem.id.in_(version_ids))
        ).all()
        item_map = {item.id: item for item in items}

        results = []
        for er in evidence_refs:
            item = item_map.get(er.knowledge_version_id)
            results.append(
                EvidenceRead(
                    id=er.id,
                    decision_id=er.decision_id,
                    knowledge_item_id=er.knowledge_item_id,
                    knowledge_version_id=er.knowledge_version_id,
                    knowledge_item_title=item.title if item else None,
                    version_number=item.version_number if item else None,
                    evidence_description=er.evidence_description,
                    relationship_label=er.relationship_label,
                    is_latest_version=(item.superseded_by_id is None) if item else False,
                    created_at=er.created_at,
                )
            )
        return results

    @staticmethod
    def get_decision_history(
        session: Session, workspace_id: uuid.UUID, decision_id: uuid.UUID
    ) -> list[AuditEventRead]:
        decision = DecisionService.get_decision(session, workspace_id, decision_id)

        events = session.exec(
            select(AuditEvent)
            .where(
                AuditEvent.workspace_id == workspace_id,
                AuditEvent.entity_id == decision.id,
            )
            .order_by(AuditEvent.created_at.asc())
        ).all()

        if not events:
            return []

        user_ids = list({e.changed_by for e in events})
        users = session.exec(select(User).where(User.id.in_(user_ids))).all()
        user_map = {u.id: u.full_name for u in users}

        results = []
        for e in events:
            read = AuditEventRead.model_validate(e)
            read.changed_by_name = user_map.get(e.changed_by)
            results.append(read)
        return results
