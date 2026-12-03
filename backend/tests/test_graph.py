"""
Tests for M5 Knowledge Graph & Impact Analysis (FR-053, FR-056, FR-057, AT-10).
"""
import uuid
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.decision import EvidenceReference
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewFlag, ReviewFlagType, ReviewStatus
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_graph_reuses_existing_edges_and_applies_filters_and_limit(
    client: TestClient, test_user: User, session: Session
):
    """FR-056: graph reads KnowledgeRelationship + EvidenceReference + ReviewFlag('conflict') + ProjectLink + Task;
    respects type/tag/status filters and node limit <= 200."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    n2 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "CQRS Pattern", "content": "Separate read/write models.", "tags": ["arch", "cqrs"]},
        headers=headers,
    ).json()
    n1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Event Sourcing", "content": "See [[CQRS Pattern]].", "tags": ["arch"]},
        headers=headers,
    ).json()
    dec = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Adopt CQRS",
            "decision_question": "Use CQRS?",
            "selected_outcome": "Yes",
            "rationale": "Read scaling",
        },
        headers=headers,
    ).json()
    client.post(
        f"/api/workspaces/{ws.id}/decisions/{dec['id']}/evidence",
        json={"knowledge_version_id": n2["id"], "relationship_label": "supports"},
        headers=headers,
    )
    client.post(
        f"/api/workspaces/{ws.id}/tasks/from-source",
        json={
            "source_type": "decision",
            "source_id": dec["id"],
            "selected_text": "Build projection worker",
            "title": "Build projection worker",
        },
        headers=headers,
    )
    proj = client.post(
        f"/api/workspaces/{ws.id}/projects",
        json={"name": "CQRS Rollout", "goal": "Phase 1"},
        headers=headers,
    ).json()
    client.post(
        f"/api/workspaces/{ws.id}/projects/{proj['id']}/links",
        json={"entity_type": "decision", "entity_id": dec["id"]},
        headers=headers,
    )

    # Full graph includes nodes and reused edges
    g = client.get(f"/api/workspaces/{ws.id}/graph", headers=headers)
    assert g.status_code == 200
    gd = g.json()
    assert gd["total_nodes"] >= 5
    edge_origins = {e["origin"] for e in gd["edges"]}
    assert {"wiki_link", "evidence", "task_source", "project_link"} <= edge_origins

    # Filter by tag
    g_tag = client.get(f"/api/workspaces/{ws.id}/graph?tag=cqrs", headers=headers).json()
    assert [n["title"] for n in g_tag["nodes"]] == ["CQRS Pattern"]

    # Filter by entity type
    g_dec = client.get(f"/api/workspaces/{ws.id}/graph?types=decision", headers=headers).json()
    assert all(n["entity_type"] == "decision" for n in g_dec["nodes"])

    # Node limit caps result and sets truncated=True
    g_lim = client.get(f"/api/workspaces/{ws.id}/graph?limit=2", headers=headers).json()
    assert len(g_lim["nodes"]) <= 2
    assert g_lim["total_nodes"] <= 2
    assert g_lim["truncated"] is True


def test_graph_and_impact_non_disclosing_placeholders_at10(
    client: TestClient, test_user: User, session: Session
):
    """AT-10 & FR-053: restricted cross-workspace node referenced via EvidenceReference/ReviewFlag
    appears only as a non-disclosing placeholder in graph and impact traversal."""
    ws_a = _get_owner_workspace(session, test_user)
    headers_a = make_auth_headers(test_user)

    note_a = client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "Note A", "content": "Public note A."},
        headers=headers_a,
    ).json()
    dec_a = client.post(
        f"/api/workspaces/{ws_a.id}/decisions/",
        json={
            "title": "Decision A",
            "decision_question": "Q?",
            "selected_outcome": "Yes",
            "rationale": "R",
        },
        headers=headers_a,
    ).json()

    outsider = User(email="graph-secret@example.com", hashed_password="x", full_name="Secret")
    session.add(outsider)
    session.flush()
    ws_b = Workspace(name="Secret WS", type="personal", owner_id=outsider.id)
    session.add(ws_b)
    session.flush()
    secret_c = KnowledgeItem(
        workspace_id=ws_b.id,
        title="RESTRICTED PROJECT TITAN",
        content="Secret content never disclosed.",
        root_item_id=uuid.uuid4(),
        version_number=1,
    )
    secret_c.root_item_id = secret_c.id
    session.add(secret_c)
    session.flush()

    session.add(
        EvidenceReference(
            decision_id=uuid.UUID(dec_a["id"]),
            knowledge_item_id=secret_c.root_item_id,
            knowledge_version_id=secret_c.id,
            evidence_description="RESTRICTED PROJECT TITAN",
            relationship_label="supports",
        )
    )
    session.add(
        ReviewFlag(
            workspace_id=ws_a.id,
            entity_type="knowledge_item",
            entity_id=uuid.UUID(note_a["id"]),
            flag_type=ReviewFlagType.CONFLICT.value,
            status=ReviewStatus.PENDING.value,
            reason="Conflicts with restricted record",
            suggested_conflict_id=secret_c.id,
        )
    )
    session.commit()

    g = client.get(f"/api/workspaces/{ws_a.id}/graph", headers=headers_a)
    assert g.status_code == 200
    assert "RESTRICTED PROJECT TITAN" not in g.text
    assert "Secret content" not in g.text
    assert any(n["restricted"] and n["title"] == "Restricted record" for n in g.json()["nodes"])

    imp = client.get(f"/api/workspaces/{ws_a.id}/impact/decision/{dec_a['id']}", headers=headers_a)
    assert imp.status_code == 200
    assert "RESTRICTED PROJECT TITAN" not in imp.text
    assert any(a["restricted"] and a["title"] == "Restricted record" for a in imp.json()["affected"])


def test_impact_analysis_direct_neighbours_and_relationship_paths(
    client: TestClient, test_user: User, session: Session
):
    """FR-057: impact analysis returns directly linked records and explicit relationship_path strings."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Schema Spec", "content": "Normalized tables."},
        headers=headers,
    ).json()
    dec = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Use PostgreSQL",
            "decision_question": "DB?",
            "selected_outcome": "PG16",
            "rationale": "ACID",
        },
        headers=headers,
    ).json()
    task = client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={"title": "Write Alembic migration"},
        headers=headers,
    ).json()

    client.post(
        f"/api/workspaces/{ws.id}/links",
        json={
            "from_type": "note",
            "from_id": note["root_item_id"],
            "to_type": "decision",
            "to_id": dec["id"],
            "type": "supports",
        },
        headers=headers,
    )
    client.post(
        f"/api/workspaces/{ws.id}/links",
        json={
            "from_type": "task",
            "from_id": task["id"],
            "to_type": "decision",
            "to_id": dec["id"],
            "type": "depends-on",
        },
        headers=headers,
    )

    imp = client.get(f"/api/workspaces/{ws.id}/impact/decision/{dec['id']}", headers=headers)
    assert imp.status_code == 200
    data = imp.json()
    assert data["total_affected"] == 2
    titles = {a["title"] for a in data["affected"]}
    assert titles == {"Schema Spec", "Write Alembic migration"}
    paths = " | ".join(a["relationship_path"] for a in data["affected"])
    assert "--[supports]-->" in paths
    assert "--[depends-on]-->" in paths


def test_graph_and_impact_authorization(
    client: TestClient, test_user: User, session: Session
):
    """Viewer can traverse graph/impact; outsider gets 403; cross-workspace entity returns 404."""
    ws_a = _get_owner_workspace(session, test_user)
    headers_owner = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "Auth Graph Note", "content": "Visible to members."},
        headers=headers_owner,
    ).json()

    viewer = User(email="g-viewer@example.com", hashed_password="x", full_name="Viewer")
    outsider = User(email="g-outsider@example.com", hashed_password="x", full_name="Outsider")
    session.add(viewer)
    session.add(outsider)
    session.flush()
    session.add(WorkspaceMember(workspace_id=ws_a.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value))
    ws_b = Workspace(name="Outsider B", type="personal", owner_id=outsider.id)
    session.add(ws_b)
    session.commit()

    headers_viewer = make_auth_headers(viewer)
    headers_outsider = make_auth_headers(outsider)

    assert client.get(f"/api/workspaces/{ws_a.id}/graph", headers=headers_viewer).status_code == 200
    assert (
        client.get(
            f"/api/workspaces/{ws_a.id}/impact/note/{note['id']}", headers=headers_viewer
        ).status_code
        == 200
    )

    assert client.get(f"/api/workspaces/{ws_a.id}/graph", headers=headers_outsider).status_code == 403
    assert (
        client.get(
            f"/api/workspaces/{ws_a.id}/impact/note/{note['id']}", headers=headers_outsider
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/workspaces/{ws_b.id}/impact/note/{note['id']}", headers=headers_outsider
        ).status_code
        == 404
    )
