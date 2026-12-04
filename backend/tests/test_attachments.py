"""Tests for M2 P4 — Local-disk Page Attachments (upload, list, download, delete, security)."""

from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlmodel import Session, select

from app.core.config import settings
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    member = session.exec(select(WorkspaceMember).where(WorkspaceMember.user_id == user.id)).first()
    assert member is not None
    ws = session.get(Workspace, member.workspace_id)
    assert ws is not None
    return ws


def test_attachments_upload_download_delete_and_security(client, test_user, session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path / "storage"))

    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    page = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "Attachment Page", "content": "Body"},
        headers=headers,
    ).json()
    root_id = page["root_item_id"]

    # 1. Reject disallowed extension (.exe / .svg)
    bad_ext = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/attachments",
        files={"file": ("evil.svg", b"<svg></svg>", "image/svg+xml")},
        headers=headers,
    )
    assert bad_ext.status_code == 400

    # 2. Reject extension/MIME mismatch
    bad_mime = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/attachments",
        files={"file": ("image.png", b"not-png", "text/plain")},
        headers=headers,
    )
    assert bad_mime.status_code == 400

    # 3. Reject > 5 MB
    oversize = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/attachments",
        files={"file": ("big.txt", b"a" * (5 * 1024 * 1024 + 1), "text/plain")},
        headers=headers,
    )
    assert oversize.status_code == 413

    # 4. Path traversal filename is sanitized safely
    up = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/attachments",
        files={"file": ("../../etc/passwd.txt", b"hello attachment", "text/plain")},
        headers=headers,
    )
    assert up.status_code == 201
    att = up.json()
    assert "/" not in att["filename"]
    assert "\\" not in att["filename"]
    assert ".." not in att["filename"]
    assert att["filename"].endswith(".txt")

    # 5. List attachments
    listed = client.get(
        f"/api/workspaces/{ws.id}/pages/{root_id}/attachments", headers=headers
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    # 6. Authorized download succeeds with attachment Content-Disposition and nosniff
    dl = client.get(
        f"/api/workspaces/{ws.id}/pages/{root_id}/attachments/{att['id']}/download",
        headers=headers,
    )
    assert dl.status_code == 200
    assert dl.content == b"hello attachment"
    assert dl.headers["content-disposition"].startswith("attachment;")
    assert dl.headers["x-content-type-options"] == "nosniff"

    # 7. Viewer can download but CANNOT upload or delete
    viewer = User(email="att-viewer@example.com", hashed_password="x", full_name="Viewer")
    outsider = User(email="att-outsider@example.com", hashed_password="x", full_name="Outsider")
    session.add_all([viewer, outsider])
    session.flush()
    other_ws = Workspace(name="Other WS", type="personal", owner_id=outsider.id)
    session.add(other_ws)
    session.flush()
    session.add(
        WorkspaceMember(workspace_id=ws.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value)
    )
    session.add(
        WorkspaceMember(workspace_id=other_ws.id, user_id=outsider.id, role=WorkspaceRole.OWNER.value)
    )
    session.commit()

    viewer_headers = make_auth_headers(viewer)
    outsider_headers = make_auth_headers(outsider)

    assert (
        client.get(
            f"/api/workspaces/{ws.id}/pages/{root_id}/attachments/{att['id']}/download",
            headers=viewer_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/workspaces/{ws.id}/pages/{root_id}/attachments",
            files={"file": ("v.txt", b"hi", "text/plain")},
            headers=viewer_headers,
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/workspaces/{ws.id}/pages/{root_id}/attachments/{att['id']}",
            headers=viewer_headers,
        ).status_code
        == 403
    )

    # 8. Outsider / cross-workspace denied
    assert (
        client.get(
            f"/api/workspaces/{ws.id}/pages/{root_id}/attachments/{att['id']}/download",
            headers=outsider_headers,
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/workspaces/{other_ws.id}/pages/{root_id}/attachments/{att['id']}/download",
            headers=outsider_headers,
        ).status_code
        == 404
    )

    # 9. Delete removes attachment and makes download return 404
    d_res = client.delete(
        f"/api/workspaces/{ws.id}/pages/{root_id}/attachments/{att['id']}",
        headers=headers,
    )
    assert d_res.status_code == 204
    assert (
        client.get(
            f"/api/workspaces/{ws.id}/pages/{root_id}/attachments/{att['id']}/download",
            headers=headers,
        ).status_code
        == 404
    )


def test_p4_migration_sqlite(tmp_path, monkeypatch):
    db_file = tmp_path / "p4_migration.db"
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

    command.stamp(cfg, "b8c9d0e1f2a3")
    command.upgrade(cfg, "head")
    assert "attachment" in inspect(eng).get_table_names()

    command.downgrade(cfg, "b8c9d0e1f2a3")
    assert "attachment" not in inspect(eng).get_table_names()

    command.upgrade(cfg, "head")
    assert "attachment" in inspect(eng).get_table_names()
