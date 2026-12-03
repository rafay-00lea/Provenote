"""
Tests for M5 Typed Links, [[Wiki Links]], and Backlinks (FR-051, FR-052, FR-053, AT-10).
"""
import uuid
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlmodel import Session, select

from app.core.config import settings

from app.models.decision import EvidenceReference
from app.models.graph import KnowledgeRelationship
from app.models.knowledge import KnowledgeItem
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_create_list_delete_explicit_typed_links_and_uniqueness(
    client: TestClient, test_user: User, session: Session
):
    """FR-051: create/list/delete typed links across notes, decisions, tasks, projects; enforce uniqueness."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Auth Design", "content": "Use short-lived JWTs."},
        headers=headers,
    ).json()
    dec = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "JWT Expiry Policy",
            "decision_question": "Token TTL?",
            "selected_outcome": "15m access token",
            "rationale": "Minimizes replay window.",
        },
        headers=headers,
    ).json()
    task = client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={"title": "Implement refresh rotation"},
        headers=headers,
    ).json()
    proj = client.post(
        f"/api/workspaces/{ws.id}/projects",
        json={"name": "Security Hardening", "goal": "Zero-trust auth"},
        headers=headers,
    ).json()

    # Self-link rejected
    self_res = client.post(
        f"/api/workspaces/{ws.id}/links",
        json={
            "from_type": "note",
            "from_id": note["root_item_id"],
            "to_type": "note",
            "to_id": note["root_item_id"],
            "type": "relates-to",
        },
        headers=headers,
    )
    assert self_res.status_code == 400

    # Create typed links across all entity types
    c1 = client.post(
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
    assert c1.status_code == 201
    link1 = c1.json()
    assert link1["type"] == "supports"
    assert link1["origin"] == "explicit"
    assert link1["created_by"] == str(test_user.id)
    assert link1["created_at"]

    # Duplicate link rejected (409)
    dup = client.post(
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
    assert dup.status_code == 409

    # Task depends-on decision & Project relates-to note
    c2 = client.post(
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
    assert c2.status_code == 201
    c3 = client.post(
        f"/api/workspaces/{ws.id}/links",
        json={
            "from_type": "project",
            "from_id": proj["id"],
            "to_type": "note",
            "to_id": note["root_item_id"],
            "type": "derived-from",
        },
        headers=headers,
    )
    assert c3.status_code == 201

    # Link appears on both endpoints
    dec_links = client.get(f"/api/workspaces/{ws.id}/links?entity={dec['id']}", headers=headers).json()
    assert {l["type"] for l in dec_links} >= {"supports", "depends-on"}

    # Delete explicit link
    del_res = client.delete(f"/api/workspaces/{ws.id}/links/{link1['id']}", headers=headers)
    assert del_res.status_code == 204
    after_links = client.get(f"/api/workspaces/{ws.id}/links?entity={dec['id']}", headers=headers).json()
    assert all(l["id"] != link1["id"] for l in after_links)


def test_wiki_link_create_and_remove_on_edit_plus_backlinks(
    client: TestClient, test_user: User, session: Session
):
    """FR-052: [[Title]] creates wiki_link edge & backlink; editing note updates/removes wiki links;
    unresolved [[Missing]] does not create a relationship (left for M9 gaps)."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    target = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Rate Limiter", "content": "Token bucket algorithm."},
        headers=headers,
    ).json()

    source = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "API Gateway",
            "content": "Uses [[Rate Limiter]] and unresolved [[Circuit Breaker]].",
        },
        headers=headers,
    ).json()

    # Resolved [[Rate Limiter]] appears in backlinks; unresolved [[Circuit Breaker]] does not
    backlinks = client.get(
        f"/api/workspaces/{ws.id}/notes/{target['root_item_id']}/backlinks", headers=headers
    ).json()
    assert len(backlinks) == 1
    assert backlinks[0]["origin"] == "wiki_link"
    assert backlinks[0]["from_id"] == source["root_item_id"]

    # M9 gap scanner still sees unresolved [[Circuit Breaker]]
    scan = client.post(f"/api/workspaces/{ws.id}/gaps/scan", headers=headers).json()
    assert any(g["kind"] == "broken_link" and "Circuit Breaker" in g["title"] for g in scan["gaps"])

    # Edit source note removing [[Rate Limiter]] -> stale wiki_link row is removed
    upd = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{source['id']}",
        json={"title": "API Gateway", "content": "Standalone gateway without rate limiting."},
        headers=headers,
    )
    assert upd.status_code == 200
    backlinks_after = client.get(
        f"/api/workspaces/{ws.id}/notes/{target['root_item_id']}/backlinks", headers=headers
    ).json()
    assert backlinks_after == []


def test_links_authorization_viewer_outsider_and_cross_workspace(
    client: TestClient, test_user: User, session: Session
):
    """FR-053: viewer read-only, outsider denied, cross-workspace link creation denied, restricted placeholder."""
    ws_a = _get_owner_workspace(session, test_user)
    headers_owner = make_auth_headers(test_user)

    note_a = client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "WS-A Note", "content": "Public note."},
        headers=headers_owner,
    ).json()
    dec_a = client.post(
        f"/api/workspaces/{ws_a.id}/decisions/",
        json={
            "title": "WS-A Decision",
            "decision_question": "Q?",
            "selected_outcome": "Yes",
            "rationale": "R",
        },
        headers=headers_owner,
    ).json()

    viewer = User(email="link-viewer@example.com", hashed_password="x", full_name="Viewer")
    outsider = User(email="link-outsider@example.com", hashed_password="x", full_name="Outsider")
    session.add(viewer)
    session.add(outsider)
    session.flush()
    session.add(WorkspaceMember(workspace_id=ws_a.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value))
    ws_b = Workspace(name="WS B", type="personal", owner_id=outsider.id)
    session.add(ws_b)
    session.flush()

    secret_b = KnowledgeItem(
        workspace_id=ws_b.id,
        title="TOP SECRET MERGER",
        content="Confidential.",
        root_item_id=uuid.uuid4(),
        version_number=1,
    )
    secret_b.root_item_id = secret_b.id
    session.add(secret_b)
    session.flush()
    # Historical cross-workspace EvidenceReference
    session.add(
        EvidenceReference(
            decision_id=uuid.UUID(dec_a["id"]),
            knowledge_item_id=secret_b.root_item_id,
            knowledge_version_id=secret_b.id,
            evidence_description="TOP SECRET MERGER",
            relationship_label="supports",
        )
    )
    session.commit()

    headers_viewer = make_auth_headers(viewer)
    headers_outsider = make_auth_headers(outsider)

    # Viewer can read links & backlinks, cannot create
    assert client.get(f"/api/workspaces/{ws_a.id}/links", headers=headers_viewer).status_code == 200
    assert (
        client.get(
            f"/api/workspaces/{ws_a.id}/notes/{note_a['id']}/backlinks", headers=headers_viewer
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/workspaces/{ws_a.id}/links",
            json={
                "from_type": "note",
                "from_id": note_a["root_item_id"],
                "to_type": "decision",
                "to_id": dec_a["id"],
                "type": "supports",
            },
            headers=headers_viewer,
        ).status_code
        == 403
    )

    # Restricted evidence endpoint masks secret_b title
    dec_links = client.get(
        f"/api/workspaces/{ws_a.id}/links?entity={dec_a['id']}", headers=headers_viewer
    )
    assert dec_links.status_code == 200
    assert "TOP SECRET MERGER" not in dec_links.text
    assert any(l["from_restricted"] and l["from_title"] == "Restricted record" for l in dec_links.json())

    # Outsider denied on WS-A
    assert client.get(f"/api/workspaces/{ws_a.id}/links", headers=headers_outsider).status_code == 403
    # Cross-workspace target cannot be linked into WS-A
    cross = client.post(
        f"/api/workspaces/{ws_a.id}/links",
        json={
            "from_type": "note",
            "from_id": note_a["root_item_id"],
            "to_type": "note",
            "to_id": str(secret_b.id),
            "type": "relates-to",
        },
        headers=headers_owner,
    )
    assert cross.status_code == 404


def test_m5_migration_sqlite(tmp_path, monkeypatch):
    """Verify M5 migration e5f6a7b8c9d0 upgrades & downgrades cleanly."""
    db_file = tmp_path / "m5_migration.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    alembic_dir = Path(__file__).resolve().parents[1] / "alembic"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)

    cfg = Config()
    cfg.set_main_option("script_location", str(alembic_dir))
    cfg.set_main_option("sqlalchemy.url", db_url)

    from sqlmodel import create_engine

    eng = create_engine(db_url)
    with eng.begin() as conn:
        for tbl in ("user", "workspace"):
            conn.execute(text(f'CREATE TABLE "{tbl}" (id CHAR(32) PRIMARY KEY)'))

    command.stamp(cfg, "d4e5f6a7b8c9")
    command.upgrade(cfg, "head")
    assert "knowledge_relationship" in inspect(eng).get_table_names()

    command.downgrade(cfg, "d4e5f6a7b8c9")
    assert "knowledge_relationship" not in inspect(eng).get_table_names()

    command.upgrade(cfg, "head")
    assert "knowledge_relationship" in inspect(eng).get_table_names()
    eng.dispose()
