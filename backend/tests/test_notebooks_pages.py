"""
Tests for M2 Notebooks & Hierarchical Page Tree (FR-017, FR-026).
"""
import uuid
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlmodel import Session, select

from app.core.config import settings
from app.models.decision import AuditEvent
from app.models.notebook import PageNode
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_notebooks_pages_nesting_move_cycle_and_unfiled(
    client: TestClient, test_user: User, session: Session
):
    """FR-017: notebook CRUD, nested pages, cycle rejection, rename versioning, and legacy Unfiled notes."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Legacy note created directly via /knowledge/ (no PageNode) appears under Unfiled
    legacy = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Legacy Note", "content": "Old note without page_node."},
        headers=headers,
    ).json()

    nb = client.post(
        f"/api/workspaces/{ws.id}/notebooks",
        json={"name": "Engineering", "description": "Eng docs"},
        headers=headers,
    )
    assert nb.status_code == 201
    nb_id = nb.json()["id"]

    # Create parent page & subpage
    p1 = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "Architecture", "notebook_id": nb_id, "content": "Root arch doc."},
        headers=headers,
    )
    assert p1.status_code == 201
    p1_root = p1.json()["root_item_id"]

    p2 = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "Database", "parent_root_id": p1_root, "content": "PG16 notes."},
        headers=headers,
    )
    assert p2.status_code == 201
    p2_root = p2.json()["root_item_id"]

    # Tree shows Engineering > Architecture > Database AND Unfiled > Legacy Note
    tree = client.get(f"/api/workspaces/{ws.id}/page-tree", headers=headers)
    assert tree.status_code == 200
    groups = {g["name"]: g for g in tree.json()["notebooks"]}
    assert "Engineering" in groups
    assert "Unfiled" in groups
    assert groups["Engineering"]["pages"][0]["title"] == "Architecture"
    assert groups["Engineering"]["pages"][0]["children"][0]["title"] == "Database"
    assert groups["Unfiled"]["pages"][0]["root_item_id"] == legacy["root_item_id"]

    # Cycle rejected: moving p1 into itself or into descendant p2 -> 409, unchanged
    self_move = client.patch(
        f"/api/workspaces/{ws.id}/pages/{p1_root}/move",
        json={"notebook_id": nb_id, "parent_root_id": p1_root, "position": 0},
        headers=headers,
    )
    assert self_move.status_code == 409

    desc_move = client.patch(
        f"/api/workspaces/{ws.id}/pages/{p1_root}/move",
        json={"notebook_id": nb_id, "parent_root_id": p2_root, "position": 0},
        headers=headers,
    )
    assert desc_move.status_code == 409

    # Tree remains intact after rejected cycle moves
    tree_after_cycle = client.get(f"/api/workspaces/{ws.id}/page-tree", headers=headers).json()
    eng = [g for g in tree_after_cycle["notebooks"] if g["name"] == "Engineering"][0]
    assert eng["pages"][0]["root_item_id"] == p1_root
    assert eng["pages"][0]["children"][0]["root_item_id"] == p2_root

    # Moving legacy note into Engineering creates its PageNode and removes it from Unfiled
    moved_legacy = client.patch(
        f"/api/workspaces/{ws.id}/pages/{legacy['root_item_id']}/move",
        json={"notebook_id": nb_id, "parent_root_id": None, "position": 1},
        headers=headers,
    )
    assert moved_legacy.status_code == 200
    assert moved_legacy.json()["notebook_id"] == nb_id
    assert (
        session.exec(
            select(PageNode).where(PageNode.root_item_id == uuid.UUID(legacy["root_item_id"]))
        ).first()
        is not None
    )

    # Rename creates v2 only when title changes (same title = no new version)
    same_ren = client.patch(
        f"/api/workspaces/{ws.id}/pages/{p2_root}/rename",
        json={"title": "Database"},
        headers=headers,
    )
    assert same_ren.status_code == 200
    assert same_ren.json()["version_number"] == 1

    new_ren = client.patch(
        f"/api/workspaces/{ws.id}/pages/{p2_root}/rename",
        json={"title": "Database Design"},
        headers=headers,
    )
    assert new_ren.status_code == 200
    assert new_ren.json()["version_number"] == 2
    assert new_ren.json()["title"] == "Database Design"


def test_archive_restore_preserves_history_and_audit_entries(
    client: TestClient, test_user: User, session: Session
):
    """FR-026: archiving hides page from tree while keeping KnowledgeItem history & audit trail; restore restores."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    nb = client.post(f"/api/workspaces/{ws.id}/notebooks", json={"name": "Product"}, headers=headers).json()
    page = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "Roadmap", "notebook_id": nb["id"], "content": "Q1 milestones."},
        headers=headers,
    ).json()
    root_id = page["root_item_id"]

    # Archive page
    arch = client.post(f"/api/workspaces/{ws.id}/pages/{root_id}/archive", headers=headers)
    assert arch.status_code == 200
    assert arch.json()["archived_at"] is not None

    # Hidden from page-tree
    tree = client.get(f"/api/workspaces/{ws.id}/page-tree", headers=headers).json()
    assert tree["notebooks"][0]["pages"] == []

    # Knowledge history still preserved
    hist = client.get(f"/api/workspaces/{ws.id}/knowledge/{page['latest_item_id']}/history", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) == 1

    # Restore page
    rest = client.post(f"/api/workspaces/{ws.id}/pages/{root_id}/restore-page", headers=headers)
    assert rest.status_code == 200
    assert rest.json()["archived_at"] is None
    tree2 = client.get(f"/api/workspaces/{ws.id}/page-tree", headers=headers).json()
    assert len(tree2["notebooks"][0]["pages"]) == 1

    # Audit events emitted
    actions = {
        a.action
        for a in session.exec(select(AuditEvent).where(AuditEvent.workspace_id == ws.id)).all()
    }
    assert {"notebook_created", "page_created", "page_archived", "page_restored"} <= actions


def test_notebooks_pages_authorization_and_cross_workspace(
    client: TestClient, test_user: User, session: Session
):
    """Viewer read-only; outsider denied; cross-workspace notebook/parent rejected (404)."""
    ws_a = _get_owner_workspace(session, test_user)
    headers_owner = make_auth_headers(test_user)

    nb_a = client.post(f"/api/workspaces/{ws_a.id}/notebooks", json={"name": "WS-A NB"}, headers=headers_owner).json()
    p_a = client.post(
        f"/api/workspaces/{ws_a.id}/pages",
        json={"title": "WS-A Page", "notebook_id": nb_a["id"], "content": "Body."},
        headers=headers_owner,
    ).json()

    viewer = User(email="nb-viewer@example.com", hashed_password="x", full_name="Viewer")
    outsider = User(email="nb-outsider@example.com", hashed_password="x", full_name="Outsider")
    session.add(viewer)
    session.add(outsider)
    session.flush()
    session.add(WorkspaceMember(workspace_id=ws_a.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value))
    ws_b = Workspace(name="WS B", type="personal", owner_id=outsider.id)
    session.add(ws_b)
    session.commit()

    headers_viewer = make_auth_headers(viewer)
    headers_outsider = make_auth_headers(outsider)

    # Viewer can read, cannot write
    assert client.get(f"/api/workspaces/{ws_a.id}/notebooks", headers=headers_viewer).status_code == 200
    assert client.get(f"/api/workspaces/{ws_a.id}/page-tree", headers=headers_viewer).status_code == 200
    assert (
        client.post(f"/api/workspaces/{ws_a.id}/notebooks", json={"name": "Denied"}, headers=headers_viewer).status_code
        == 403
    )
    assert (
        client.post(f"/api/workspaces/{ws_a.id}/pages", json={"title": "Denied"}, headers=headers_viewer).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/workspaces/{ws_a.id}/pages/{p_a['root_item_id']}/move",
            json={"notebook_id": nb_a["id"]},
            headers=headers_viewer,
        ).status_code
        == 403
    )

    # Outsider denied on WS-A
    assert client.get(f"/api/workspaces/{ws_a.id}/page-tree", headers=headers_outsider).status_code == 403

    # Cross-workspace parent/notebook in WS-B referencing WS-A rejected (404)
    assert (
        client.post(
            f"/api/workspaces/{ws_b.id}/pages",
            json={"title": "Cross", "notebook_id": nb_a["id"]},
            headers=headers_outsider,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/workspaces/{ws_b.id}/pages",
            json={"title": "Cross", "parent_root_id": p_a["root_item_id"]},
            headers=headers_outsider,
        ).status_code
        == 404
    )


def test_m2_migration_sqlite(tmp_path, monkeypatch):
    """Verify M2 migration a7b8c9d0e1f2 upgrades & downgrades cleanly."""
    db_file = tmp_path / "m2_migration.db"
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

    command.stamp(cfg, "f6a7b8c9d0e1")
    command.upgrade(cfg, "head")
    assert {"notebook", "page_node"}.issubset(set(inspect(eng).get_table_names()))

    command.downgrade(cfg, "f6a7b8c9d0e1")
    assert not ({"notebook", "page_node"} & set(inspect(eng).get_table_names()))

    command.upgrade(cfg, "head")
    assert {"notebook", "page_node"}.issubset(set(inspect(eng).get_table_names()))
    eng.dispose()
