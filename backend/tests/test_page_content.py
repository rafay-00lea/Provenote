"""
Tests for M2 P2 Structured Content, Drafts & Conflict Protection (FR-014, FR-016, FR-030, NFR-019).
"""
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, text
from sqlmodel import Session, select

from app.core.config import settings
from app.models.decision import AuditEvent
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.services.content_service import derive_text, validate_content_json
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_derive_text_all_blocks_urdu_and_wiki_links():
    """Pure unit test for derive_text covering every TipTap block type, Urdu text, links, and [[wiki links]]."""
    doc = {
        "type": "doc",
        "content": [
            {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Architecture"}]},
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "See "},
                    {
                        "type": "text",
                        "text": "Official Docs",
                        "marks": [{"type": "link", "attrs": {"href": "https://example.com"}}],
                    },
                    {"type": "text", "text": " and [[Caching Strategy]] — اردو متن۔"},
                ],
            },
            {
                "type": "bulletList",
                "content": [
                    {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Bullet one"}]}]}
                ],
            },
            {
                "type": "orderedList",
                "content": [
                    {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Step one"}]}]}
                ],
            },
            {
                "type": "taskList",
                "content": [
                    {
                        "type": "taskItem",
                        "attrs": {"checked": False},
                        "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Open item"}]}],
                    },
                    {
                        "type": "taskItem",
                        "attrs": {"checked": True},
                        "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Done item"}]}],
                    },
                ],
            },
            {
                "type": "blockquote",
                "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Quoted insight"}]}],
            },
            {
                "type": "codeBlock",
                "attrs": {"language": "python"},
                "content": [{"type": "text", "text": "print('ok')"}],
            },
        ],
    }
    validate_content_json(doc)
    txt = derive_text(doc)
    assert "## Architecture" in txt
    assert "See Official Docs and [[Caching Strategy]] — اردو متن۔" in txt
    assert "- Bullet one" in txt
    assert "1. Step one" in txt
    assert "- [ ] Open item" in txt
    assert "- [x] Done item" in txt
    assert "> Quoted insight" in txt
    assert "```python\nprint('ok')\n```" in txt


def test_validate_content_json_rejects_unsafe_links_unknown_nodes_and_oversize():
    """Reject javascript:/data: links, unknown node types, and payloads > 1 MB."""
    from fastapi import HTTPException

    unsafe = {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": "click",
                        "marks": [{"type": "link", "attrs": {"href": "javascript:alert(1)"}}],
                    }
                ],
            }
        ],
    }
    with pytest.raises(HTTPException) as exc1:
        validate_content_json(unsafe)
    assert exc1.value.status_code == 422

    unknown = {"type": "doc", "content": [{"type": "scriptTag", "content": []}]}
    with pytest.raises(HTTPException) as exc2:
        validate_content_json(unknown)
    assert exc2.value.status_code == 422

    huge = {
        "type": "doc",
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": "x" * 1_050_000}]}],
    }
    with pytest.raises(HTTPException) as exc3:
        validate_content_json(huge)
    assert exc3.value.status_code == 413


def test_draft_overwrite_and_author_only_isolation(
    client: TestClient, test_user: User, session: Session
):
    """PUT /draft overwrites caller's draft with no version/audit spam; readable only by its author."""
    ws = _get_owner_workspace(session, test_user)
    headers_a = make_auth_headers(test_user)

    editor_b = User(email="draft-b@example.com", hashed_password="x", full_name="Editor B")
    session.add(editor_b)
    session.flush()
    session.add(WorkspaceMember(workspace_id=ws.id, user_id=editor_b.id, role=WorkspaceRole.EDITOR.value))
    session.commit()
    headers_b = make_auth_headers(editor_b)

    page = client.post(
        f"/api/workspaces/{ws.id}/pages",
        json={"title": "Draft Page", "content": "Initial."},
        headers=headers_a,
    ).json()
    root_id = page["root_item_id"]

    audits_before = len(session.exec(select(AuditEvent).where(AuditEvent.workspace_id == ws.id)).all())

    d1 = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Draft 1"}]}]}
    d2 = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Draft 2"}]}]}

    r1 = client.put(
        f"/api/workspaces/{ws.id}/pages/{root_id}/draft",
        json={"content_json": d1, "base_version_number": 1},
        headers=headers_a,
    )
    assert r1.status_code == 200
    r2 = client.put(
        f"/api/workspaces/{ws.id}/pages/{root_id}/draft",
        json={"content_json": d2, "base_version_number": 1},
        headers=headers_a,
    )
    assert r2.status_code == 200
    assert r2.json()["content_json"] == d2

    # No audit spam & no extra version
    audits_after = len(session.exec(select(AuditEvent).where(AuditEvent.workspace_id == ws.id)).all())
    assert audits_after == audits_before
    assert len(client.get(f"/api/workspaces/{ws.id}/knowledge/{root_id}/history", headers=headers_a).json()) == 1

    # Author A reads Draft 2; Editor B cannot read Author A's draft (404)
    assert client.get(f"/api/workspaces/{ws.id}/pages/{root_id}/draft", headers=headers_a).json()["content_json"] == d2
    assert client.get(f"/api/workspaces/{ws.id}/pages/{root_id}/draft", headers=headers_b).status_code == 404


def test_versions_hash_dedup_draft_cleanup_and_two_session_conflict_409(
    client: TestClient, test_user: User, session: Session
):
    """FR-030 (T-015): stale base -> 409 {latest_version_number, latest_version_id} with no write;
    identical hash creates no duplicate version; saving version deletes caller's draft."""
    ws = _get_owner_workspace(session, test_user)
    headers_a = make_auth_headers(test_user)

    editor_b = User(email="sess-b@example.com", hashed_password="x", full_name="Session B")
    session.add(editor_b)
    session.flush()
    session.add(WorkspaceMember(workspace_id=ws.id, user_id=editor_b.id, role=WorkspaceRole.EDITOR.value))
    session.commit()
    headers_b = make_auth_headers(editor_b)

    doc_v1 = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Version 1"}]}]}
    item_v1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Spec Doc", "content_json": doc_v1},
        headers=headers_a,
    ).json()
    root_id = item_v1["root_item_id"]

    # Author A saves draft on base v1
    client.put(
        f"/api/workspaces/{ws.id}/pages/{root_id}/draft",
        json={"content_json": doc_v1, "base_version_number": 1},
        headers=headers_a,
    )

    # Identical content_json -> no new version created, draft cleaned up
    same_res = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/versions",
        json={"content_json": doc_v1, "base_version_number": 1},
        headers=headers_a,
    )
    assert same_res.status_code == 200
    assert same_res.json()["version_number"] == 1
    assert client.get(f"/api/workspaces/{ws.id}/pages/{root_id}/draft", headers=headers_a).status_code == 404

    # Session B updates v1 -> v2
    doc_v2 = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Session B v2"}]}]}
    res_b = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/versions",
        json={"content_json": doc_v2, "base_version_number": 1, "change_summary": "Session B edit"},
        headers=headers_b,
    )
    assert res_b.status_code == 200
    v2 = res_b.json()
    assert v2["version_number"] == 2

    # Session A attempts to save using stale base_version_number=1 -> 409 with latest info, no write
    doc_a = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Stale A edit"}]}]}
    conflict = client.post(
        f"/api/workspaces/{ws.id}/pages/{root_id}/versions",
        json={"content_json": doc_a, "base_version_number": 1},
        headers=headers_a,
    )
    assert conflict.status_code == 409
    detail = conflict.json()["detail"]
    assert detail["latest_version_number"] == 2
    assert detail["latest_version_id"] == v2["id"]

    # Confirm v2 remains intact & no v3 written
    hist = client.get(f"/api/workspaces/{ws.id}/knowledge/{root_id}/history", headers=headers_a).json()
    assert len(hist) == 2
    assert hist[-1]["content"] == "Session B v2"


def test_viewer_denied_writes_and_derived_text_task_search_gap_integration(
    client: TestClient, test_user: User, session: Session
):
    """Viewer denied draft/version writes; checklist & wiki link in content_json trigger M11 task scan, M9 gaps, and M6 search."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    viewer = User(email="p2-viewer@example.com", hashed_password="x", full_name="Viewer")
    session.add(viewer)
    session.flush()
    session.add(WorkspaceMember(workspace_id=ws.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value))
    session.commit()
    headers_viewer = make_auth_headers(viewer)

    doc = {
        "type": "doc",
        "content": [
            {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Rollout Plan"}]},
            {
                "type": "taskList",
                "content": [
                    {
                        "type": "taskItem",
                        "attrs": {"checked": False},
                        "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Verify backup restore drill"}]}],
                    }
                ],
            },
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": "Depends on [[Disaster Recovery Policy]]."}],
            },
        ],
    }
    created = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Rollout Plan", "content_json": doc},
        headers=headers,
    )
    assert created.status_code == 201
    item = created.json()
    assert "- [ ] Verify backup restore drill" in item["content"]

    # Viewer denied writes
    assert (
        client.put(
            f"/api/workspaces/{ws.id}/pages/{item['root_item_id']}/draft",
            json={"content_json": doc, "base_version_number": 1},
            headers=headers_viewer,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/workspaces/{ws.id}/pages/{item['root_item_id']}/versions",
            json={"content_json": doc, "base_version_number": 1},
            headers=headers_viewer,
        ).status_code
        == 403
    )

    # M11 task suggestion scan detects derived "- [ ] Verify backup restore drill"
    sug = client.post(
        f"/api/workspaces/{ws.id}/notes/{item['id']}/task-suggestions/scan", headers=headers
    )
    assert sug.status_code == 200
    assert any("Verify backup restore drill" in s["text"] for s in sug.json())

    # M9 gap scan detects derived [[Disaster Recovery Policy]]
    gaps = client.post(f"/api/workspaces/{ws.id}/gaps/scan", headers=headers).json()["gaps"]
    assert any(g["kind"] == "broken_link" and "Disaster Recovery Policy" in g["title"] for g in gaps)

    # M6 search finds derived text
    srch = client.get(f"/api/workspaces/{ws.id}/search?q=restore", headers=headers).json()
    assert srch["total"] >= 1


def test_p2_migration_sqlite(tmp_path, monkeypatch):
    """Verify M2 P2 migration b8c9d0e1f2a3 upgrades & downgrades cleanly."""
    db_file = tmp_path / "p2_migration.db"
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
        conn.execute(
            text("CREATE TABLE knowledge_item (id CHAR(32) PRIMARY KEY, title VARCHAR(255), content TEXT)")
        )

    command.stamp(cfg, "a7b8c9d0e1f2")
    command.upgrade(cfg, "head")
    assert "note_draft" in inspect(eng).get_table_names()
    cols = {c["name"] for c in inspect(eng).get_columns("knowledge_item")}
    assert "content_json" in cols

    command.downgrade(cfg, "a7b8c9d0e1f2")
    assert "note_draft" not in inspect(eng).get_table_names()
    cols_down = {c["name"] for c in inspect(eng).get_columns("knowledge_item")}
    assert "content_json" not in cols_down

    command.upgrade(cfg, "head")
    assert "note_draft" in inspect(eng).get_table_names()
    eng.dispose()
