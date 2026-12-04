"""
Idempotent presentation seed script for decision-knowledge-mvp (BLOCK B6).
Uses existing services only (no app logic changes). Safe to run repeatedly.

Usage (from repo root):
    backend\\.venv\\Scripts\\python.exe -m backend.scripts.seed_presentation
  or from backend/:
    .venv\\Scripts\\python.exe scripts/seed_presentation.py
"""
from datetime import datetime, timezone
import sys
from pathlib import Path
from sqlmodel import Session, select

# Ensure `app` package is importable whether invoked from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import engine  # noqa: E402
from app.models.decision import DecisionRecord, DecisionStatus, EvidenceReference  # noqa: E402
from app.models.graph import KnowledgeRelationship, RelationshipEntityType, RelationshipType  # noqa: E402
from app.models.knowledge import KnowledgeItem  # noqa: E402
from app.models.notebook import Notebook  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole, WorkspaceType  # noqa: E402
from app.schemas.decision import DecisionCreate, EvidenceCreate  # noqa: E402
from app.schemas.graph import LinkCreate  # noqa: E402
from app.schemas.knowledge import KnowledgeItemCreate, KnowledgeItemUpdate  # noqa: E402
from app.schemas.notebook import NotebookCreate, PageCreate  # noqa: E402
from app.schemas.user import UserCreate  # noqa: E402
from app.schemas.workspace import WorkspaceCreate, WorkspaceMemberAdd  # noqa: E402
from app.services.auth_service import AuthService  # noqa: E402
from app.services.contradiction_service import ContradictionService  # noqa: E402
from app.services.decision_service import DecisionService  # noqa: E402
from app.services.gap_service import GapService  # noqa: E402
from app.services.graph_service import GraphService  # noqa: E402
from app.services.notebook_service import NotebookService  # noqa: E402
from app.services.knowledge_service import KnowledgeService  # noqa: E402
from app.services.task_service import TaskService  # noqa: E402
from app.services.workspace_service import WorkspaceService  # noqa: E402

DEMO_PASSWORD = "DemoPass123!"


def _get_or_create_user(session: Session, email: str, full_name: str) -> User:
    existing = session.exec(select(User).where(User.email == email.lower())).first()
    if existing:
        return existing
    return AuthService.register_user(
        session,
        UserCreate.model_construct(
            email=email.lower(), full_name=full_name, password=DEMO_PASSWORD
        ),
    )


def _get_or_create_workspace(
    session: Session, owner: User, name: str, ws_type: WorkspaceType, description: str
) -> Workspace:
    existing = session.exec(
        select(Workspace).where(Workspace.name == name, Workspace.owner_id == owner.id)
    ).first()
    if existing:
        return existing
    return WorkspaceService.create_workspace(
        session,
        WorkspaceCreate(name=name, type=ws_type, description=description),
        owner,
    )


def _ensure_member(session: Session, ws: Workspace, actor: User, member_user: User, role: WorkspaceRole) -> None:
    existing = session.exec(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ws.id,
            WorkspaceMember.user_id == member_user.id,
        )
    ).first()
    if not existing:
        WorkspaceService.add_member(
            session,
            ws.id,
            WorkspaceMemberAdd.model_construct(
                email=member_user.email, user_id=member_user.id, role=role
            ),
            changed_by=actor.id,
        )


def _get_or_create_note(
    session: Session,
    ws: Workspace,
    actor: User,
    *,
    title: str,
    content: str,
    tags: list[str],
) -> KnowledgeItem:
    existing = session.exec(
        select(KnowledgeItem)
        .where(
            KnowledgeItem.workspace_id == ws.id,
            KnowledgeItem.title == title,
            KnowledgeItem.superseded_by_id.is_(None),
        )
        .order_by(KnowledgeItem.version_number.desc())
    ).first()
    if existing:
        return existing
    item = KnowledgeService.create_item(
        session,
        ws.id,
        KnowledgeItemCreate(title=title, content=content, tags=tags),
        changed_by=actor.id,
    )
    GraphService.sync_wiki_links_for_note(session, ws.id, item, actor.id)
    return item


def _get_or_create_pricing_strategy_3_versions(
    session: Session, ws: Workspace, actor: User
) -> KnowledgeItem:
    existing = session.exec(
        select(KnowledgeItem)
        .where(
            KnowledgeItem.workspace_id == ws.id,
            KnowledgeItem.title == "Pricing strategy",
            KnowledgeItem.superseded_by_id.is_(None),
        )
        .order_by(KnowledgeItem.version_number.desc())
    ).first()
    if existing and existing.version_number >= 3:
        return existing

    if not existing:
        v1 = KnowledgeService.create_item(
            session,
            ws.id,
            KnowledgeItemCreate(
                title="Pricing strategy",
                content="v1 Flat-rate pricing: $49/seat/month across all customer segments.",
                tags=["pricing", "strategy"],
            ),
            changed_by=actor.id,
        )
    else:
        v1 = existing

    current = v1
    if current.version_number == 1:
        current = KnowledgeService.update_item(
            session,
            ws.id,
            current.id,
            KnowledgeItemUpdate(
                title="Pricing strategy",
                content="v2 Tiered pricing: Starter $29/seat and Pro $79/seat with annual discounts.",
                tags=["pricing", "strategy"],
                reason="Shifted from flat-rate to tiered pricing after user interviews",
            ),
            changed_by=actor.id,
        )
    if current.version_number == 2:
        current = KnowledgeService.update_item(
            session,
            ws.id,
            current.id,
            KnowledgeItemUpdate(
                title="Pricing strategy",
                content="v3 Hybrid usage-based pricing: $19 base + metered API usage for enterprise scale.",
                tags=["pricing", "strategy"],
                reason="Adopted hybrid usage-based approach for enterprise expansion",
            ),
            changed_by=actor.id,
        )
    GraphService.sync_wiki_links_for_note(session, ws.id, current, actor.id)
    return current


def _get_or_create_decision(
    session: Session,
    ws: Workspace,
    actor: User,
    *,
    title: str,
    question: str,
    outcome: str,
    rationale: str,
    status_val: DecisionStatus,
) -> DecisionRecord:
    existing = session.exec(
        select(DecisionRecord).where(
            DecisionRecord.workspace_id == ws.id,
            DecisionRecord.title == title,
        )
    ).first()
    if existing:
        return existing
    return DecisionService.create_decision(
        session,
        ws.id,
        DecisionCreate(
            title=title,
            decision_question=question,
            selected_outcome=outcome,
            rationale=rationale,
            status=status_val,
            owner_id=actor.id,
            decision_date=datetime.now(timezone.utc),
        ),
        actor,
    )


def _ensure_evidence(
    session: Session, ws: Workspace, actor: User, dec: DecisionRecord, note: KnowledgeItem
) -> None:
    existing = session.exec(
        select(EvidenceReference).where(
            EvidenceReference.decision_id == dec.id,
            EvidenceReference.knowledge_version_id == note.id,
        )
    ).first()
    if not existing:
        DecisionService.attach_evidence(
            session,
            ws.id,
            dec.id,
            EvidenceCreate(
                knowledge_version_id=note.id,
                evidence_description="Final v3 pricing strategy benchmark & customer feedback.",
                relationship_label="supports",
            ),
            actor,
        )


def _ensure_link(
    session: Session,
    ws: Workspace,
    actor: User,
    from_type: RelationshipEntityType,
    from_id,
    to_type: RelationshipEntityType,
    to_id,
    rel_type: RelationshipType,
) -> None:
    existing = session.exec(
        select(KnowledgeRelationship).where(
            KnowledgeRelationship.workspace_id == ws.id,
            KnowledgeRelationship.from_id == from_id,
            KnowledgeRelationship.to_id == to_id,
            KnowledgeRelationship.type == rel_type.value,
        )
    ).first()
    if not existing:
        GraphService.create_link(
            session,
            ws.id,
            LinkCreate(
                from_type=from_type,
                from_id=from_id,
                to_type=to_type,
                to_id=to_id,
                type=rel_type,
            ),
            actor,
        )


def seed_presentation() -> dict[str, int]:
    with Session(engine) as session:
        # 1. Local demo users
        editor = _get_or_create_user(session, "editor@demo.test", "Demo Editor")
        viewer = _get_or_create_user(session, "viewer@demo.test", "Demo Viewer")

        # 2. Team workspace + second workspace where viewer is NOT a member
        team_ws = _get_or_create_workspace(
            session,
            editor,
            "Product Team",
            WorkspaceType.TEAM,
            "Shared product & architecture workspace for live demo.",
        )
        _ensure_member(session, team_ws, editor, viewer, WorkspaceRole.VIEWER)

        private_ws = _get_or_create_workspace(
            session,
            editor,
            "Executive Private",
            WorkspaceType.PERSONAL,
            "Restricted workspace without viewer access.",
        )
        _get_or_create_note(
            session,
            private_ws,
            editor,
            title="Confidential M&A Roadmap",
            content="Secret acquisition target only visible to Executive Private owner.",
            tags=["confidential"],
        )

        # 3. Notes in Product Team
        pricing_v3 = _get_or_create_pricing_strategy_3_versions(session, team_ws, editor)
        pricing_budget = _get_or_create_note(
            session,
            team_ws,
            editor,
            title="Pricing budget",
            content="budget: 5000 USD allocated for Q1 pricing experiments.",
            tags=["pricing", "budget"],
        )
        pricing_review = _get_or_create_note(
            session,
            team_ws,
            editor,
            title="Pricing review",
            content="budget: 8000 USD required for Q1 pricing experiments.",
            tags=["pricing", "budget"],
        )
        cache_design = _get_or_create_note(
            session,
            team_ws,
            editor,
            title="Cache design",
            content="Use Redis for caching session tokens and hot lookups.",
            tags=["caching", "architecture"],
        )
        cache_decision_note = _get_or_create_note(
            session,
            team_ws,
            editor,
            title="Cache decision",
            content="Do not use Redis for caching session tokens.",
            tags=["caching", "architecture"],
        )
        checklist_note = _get_or_create_note(
            session,
            team_ws,
            editor,
            title="Launch Readiness Checklist",
            content=(
                "Release readiness items:\n"
                "- [ ] Finalize usage-based billing webhooks\n"
                "- [ ] Publish pricing FAQ on docs portal\n"
                "TODO: Run load test on checkout service\n"
            ),
            tags=["launch", "pricing"],
        )
        question_note = _get_or_create_note(
            session,
            team_ws,
            editor,
            title="Vendor Selection Notes",
            content=(
                "Evaluating payment processors alongside [[Vendor Evaluation]].\n"
                "Q: Which vendor supports instant multi-currency settlement?"
            ),
            tags=["vendors", "pricing"],
        )

        # 4. Decisions (one complete with rationale+evidence, one incomplete without evidence)
        dec_complete = _get_or_create_decision(
            session,
            team_ws,
            editor,
            title="Adopt Usage-Based Billing",
            question="Which billing model should launch in Q1?",
            outcome="Hybrid usage-based pricing ($19 base + metered API)",
            rationale="Aligns revenue with enterprise usage while lowering starter friction.",
            status_val=DecisionStatus.ACTIVE,
        )
        _ensure_evidence(session, team_ws, editor, dec_complete, pricing_v3)

        dec_incomplete = _get_or_create_decision(
            session,
            team_ws,
            editor,
            title="Defer GraphQL Migration",
            question="Should we migrate REST endpoints to GraphQL now?",
            outcome="Defer GraphQL until Q3",
            rationale="REST endpoints meet current latency SLAs.",
            status_val=DecisionStatus.PROPOSED,
        )

        # 5. Typed links
        _ensure_link(
            session,
            team_ws,
            editor,
            RelationshipEntityType.NOTE,
            pricing_v3.root_item_id,
            RelationshipEntityType.DECISION,
            dec_complete.id,
            RelationshipType.SUPPORTS,
        )
        _ensure_link(
            session,
            team_ws,
            editor,
            RelationshipEntityType.NOTE,
            cache_design.root_item_id,
            RelationshipEntityType.NOTE,
            cache_decision_note.root_item_id,
            RelationshipType.CONTRADICTS,
        )
        _ensure_link(
            session,
            team_ws,
            editor,
            RelationshipEntityType.NOTE,
            checklist_note.root_item_id,
            RelationshipEntityType.DECISION,
            dec_complete.id,
            RelationshipType.DEPENDS_ON,
        )
        _ensure_link(
            session,
            team_ws,
            editor,
            RelationshipEntityType.NOTE,
            question_note.root_item_id,
            RelationshipEntityType.NOTE,
            pricing_v3.root_item_id,
            RelationshipType.RELATES_TO,
        )
        _ensure_link(
            session,
            team_ws,
            editor,
            RelationshipEntityType.NOTE,
            pricing_budget.root_item_id,
            RelationshipEntityType.NOTE,
            pricing_review.root_item_id,
            RelationshipType.RELATES_TO,
        )

        # 6. Idempotent notebook, nested pages, and template-based page (M2)
        nb = session.exec(
            select(Notebook).where(
                Notebook.workspace_id == team_ws.id,
                Notebook.name == "Product Handbook",
                Notebook.archived_at.is_(None),
            )
        ).first()
        if not nb:
            nb_read = NotebookService.create_notebook(
                session,
                team_ws.id,
                NotebookCreate(name="Product Handbook", description="Core engineering & product pages"),
                editor,
            )
            nb = session.get(Notebook, nb_read.id)

        arch_parent = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == team_ws.id,
                KnowledgeItem.title == "Architecture Overview",
                KnowledgeItem.superseded_by_id.is_(None),
            )
        ).first()
        if not arch_parent:
            parent_page = NotebookService.create_page(
                session,
                team_ws.id,
                PageCreate(
                    title="Architecture Overview",
                    notebook_id=nb.id,
                    content="High-level system architecture and service boundaries.",
                ),
                editor,
            )
            parent_root_id = parent_page.root_item_id
        else:
            parent_root_id = arch_parent.root_item_id

        api_child = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == team_ws.id,
                KnowledgeItem.title == "API Contracts",
                KnowledgeItem.superseded_by_id.is_(None),
            )
        ).first()
        if not api_child:
            NotebookService.create_page(
                session,
                team_ws.id,
                PageCreate(
                    title="API Contracts",
                    notebook_id=nb.id,
                    parent_root_id=parent_root_id,
                    content="REST endpoints and schema versioning rules.",
                ),
                editor,
            )

        sync_page = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == team_ws.id,
                KnowledgeItem.title == "Weekly Product Sync",
                KnowledgeItem.superseded_by_id.is_(None),
            )
        ).first()
        if not sync_page:
            NotebookService.create_page(
                session,
                team_ws.id,
                PageCreate(
                    title="Weekly Product Sync",
                    notebook_id=nb.id,
                    template_key="meeting",
                ),
                editor,
            )

        # 7. Idempotent scans so demo opens with ready contradictions, gaps, and task suggestions
        ContradictionService.scan_workspace(session, team_ws.id, current_user=editor)
        GapService.scan_workspace(session, team_ws.id)
        TaskService.scan_note_suggestions(session, team_ws.id, checklist_note.id, editor)

        # Return summary counts for verification
        latest_notes = session.exec(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == team_ws.id,
                KnowledgeItem.superseded_by_id.is_(None),
            )
        ).all()
        decisions = session.exec(
            select(DecisionRecord).where(DecisionRecord.workspace_id == team_ws.id)
        ).all()
        rels = session.exec(
            select(KnowledgeRelationship).where(KnowledgeRelationship.workspace_id == team_ws.id)
        ).all()

        return {
            "notes": len(latest_notes),
            "decisions": len(decisions),
            "relationships": len(rels),
        }


if __name__ == "__main__":
    summary = seed_presentation()
    print(f"Presentation seed complete: {summary}")
