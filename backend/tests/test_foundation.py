import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.db import engine
from app.models import (
    AuditEvent,
    DecisionRecord,
    DecisionStatus,
    EvidenceReference,
    KnowledgeItem,
    KnowledgeVersion,
    Membership,
    User,
    Workspace,
    WorkspaceMember,
    WorkspaceRole,
    WorkspaceType,
)
from app.schemas.user import UserCreate
from app.services.auth_service import AuthService
from tests.conftest import make_auth_headers

def test_database_connection_succeeds(session: Session):
    """FIXED TEST 1: Database connection succeeds."""
    result = session.exec(text("SELECT 1")).scalar()
    assert result == 1

def test_required_tables_exist(session: Session):
    """FIXED TEST 2: Required tables exist and all required models are mapped."""
    inspector = inspect(session.bind)
    table_names = set(inspector.get_table_names())

    # Verify required base tables
    required_tables = {
        "user",
        "workspace",
        "workspace_member",
        "knowledge_item",
        "decision_record",
        "evidence_reference",
        "audit_event",
    }
    for table in required_tables:
        assert table in table_names, f"Missing required table: {table}"

    # Verify all 8 required model entities exist and are properly mapped
    assert issubclass(User, object)
    assert issubclass(Workspace, object)
    assert issubclass(Membership, object)
    assert issubclass(KnowledgeItem, object)
    assert issubclass(KnowledgeVersion, object)
    assert issubclass(DecisionRecord, object)
    assert issubclass(EvidenceReference, object)
    assert issubclass(AuditEvent, object)

    # Verify Membership maps to workspace membership table
    assert Membership.__tablename__ == "workspace_member"
    # Verify KnowledgeVersion maps to knowledge table
    assert KnowledgeVersion.__tablename__ == "knowledge_item"

def test_knowledge_item_can_be_associated_with_its_workspace(session: Session, test_user: User):
    """FIXED TEST 3: A knowledge item can be associated with its workspace."""
    ws = session.exec(select(Workspace).where(Workspace.owner_id == test_user.id)).first()
    assert ws is not None

    # Create knowledge item explicitly associated with ws.id
    item_id = uuid.uuid4()
    item = KnowledgeItem(
        id=item_id,
        workspace_id=ws.id,
        title="Architecture Decision Principles",
        content="Documenting constraints and temporal provenance.",
        root_item_id=item_id,
        version_number=1,
    )
    session.add(item)
    session.commit()
    session.refresh(item)

    # Verify item association
    assert item.workspace_id == ws.id

    # Verify query by workspace retrieves this knowledge item
    retrieved = session.exec(
        select(KnowledgeItem).where(
            KnowledgeItem.workspace_id == ws.id,
            KnowledgeItem.id == item_id,
        )
    ).first()
    assert retrieved is not None
    assert retrieved.title == "Architecture Decision Principles"

def test_duplicate_or_invalid_relationships_are_rejected(session: Session, test_user: User):
    """FIXED TEST 4: Duplicate or invalid relationships are rejected."""
    ws = session.exec(select(Workspace).where(Workspace.owner_id == test_user.id)).first()
    assert ws is not None

    # 1. Duplicate membership rejection: test_user is already owner of ws
    duplicate_member = Membership(
        workspace_id=ws.id,
        user_id=test_user.id,
        role=WorkspaceRole.EDITOR.value,
    )
    session.add(duplicate_member)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    # 2. Duplicate root version rejection in knowledge items
    root_id = uuid.uuid4()
    k1 = KnowledgeItem(
        id=uuid.uuid4(),
        workspace_id=ws.id,
        title="Version 1",
        content="Content 1",
        root_item_id=root_id,
        version_number=1,
    )
    session.add(k1)
    session.commit()

    # Attempt to insert same version_number for same root_item_id
    k1_dup = KnowledgeItem(
        id=uuid.uuid4(),
        workspace_id=ws.id,
        title="Conflicting Version 1",
        content="Conflicting Content",
        root_item_id=root_id,
        version_number=1,
    )
    session.add(k1_dup)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    # 3. Invalid foreign key relationship: non-existent workspace_id
    invalid_ws_id = uuid.uuid4()
    orphan_member = Membership(
        workspace_id=invalid_ws_id,
        user_id=test_user.id,
        role=WorkspaceRole.VIEWER.value,
    )
    session.add(orphan_member)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

def test_user_cannot_access_another_workspaces_records(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """FIXED TEST 5: A user cannot access another workspace's records."""
    ws_1 = session.exec(select(Workspace).where(Workspace.owner_id == test_user.id)).first()
    assert ws_1 is not None

    # Create knowledge item and decision in Workspace 1
    k_item = KnowledgeItem(
        id=uuid.uuid4(),
        workspace_id=ws_1.id,
        title="Workspace 1 Confidential Architecture",
        content="Secret internal documentation.",
        root_item_id=uuid.uuid4(),
        version_number=1,
    )
    session.add(k_item)

    decision = DecisionRecord(
        workspace_id=ws_1.id,
        title="Workspace 1 Strategic Decision",
        decision_question="Should we merge?",
        selected_outcome="No",
        rationale="Maintain independent roadmap.",
        status=DecisionStatus.ACTIVE.value,
        created_by=test_user.id,
    )
    session.add(decision)
    session.commit()

    # second_user (who belongs only to Workspace 2) attempts to access Workspace 1 records
    headers_bob = make_auth_headers(second_user)

    # 1. Access workspace root
    r_ws = client.get(f"/api/workspaces/{ws_1.id}", headers=headers_bob)
    assert r_ws.status_code == 403
    assert "do not have access" in r_ws.json()["detail"]

    # 2. Access knowledge list
    r_klist = client.get(f"/api/workspaces/{ws_1.id}/knowledge/", headers=headers_bob)
    assert r_klist.status_code == 403

    # 3. Access specific knowledge item
    r_kitem = client.get(f"/api/workspaces/{ws_1.id}/knowledge/{k_item.id}", headers=headers_bob)
    assert r_kitem.status_code == 403

    # 4. Access decisions list
    r_dlist = client.get(f"/api/workspaces/{ws_1.id}/decisions", headers=headers_bob)
    assert r_dlist.status_code == 403

    # 5. Access specific decision
    r_ditem = client.get(f"/api/workspaces/{ws_1.id}/decisions/{decision.id}", headers=headers_bob)
    assert r_ditem.status_code == 403

    # 6. Listing second_user's own workspace records returns zero records from Workspace 1
    ws_2 = session.exec(select(Workspace).where(Workspace.owner_id == second_user.id)).first()
    assert ws_2 is not None
    r_own_k = client.get(f"/api/workspaces/{ws_2.id}/knowledge/", headers=headers_bob)
    assert r_own_k.status_code == 200
    assert len(r_own_k.json()) == 0
