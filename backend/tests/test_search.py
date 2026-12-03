"""
Tests for M6 Keyword & Time-Scoped Search (FR-058, FR-059, AT-06, AT-11).
"""
import uuid
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.knowledge import KnowledgeItem
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_search_filters_latest_only_snippet_and_pagination(
    client: TestClient, test_user: User, session: Session
):
    """FR-058: type, tag, author, status, source filters, highlighted snippets, latest-only default, pagination."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    n1 = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "PostgreSQL Tuning",
            "content": "Set shared_buffers to 25% of RAM for PostgreSQL.",
            "tags": ["db", "postgres"],
            "source_references": ["pg-docs"],
        },
        headers=headers,
    ).json()
    # Update n1 to v2 -> default search returns v2 only, not v1
    client.put(
        f"/api/workspaces/{ws.id}/knowledge/{n1['id']}",
        json={
            "title": "PostgreSQL Tuning v2",
            "content": "Set shared_buffers to 30% of RAM for PostgreSQL 16.",
            "tags": ["db", "postgres"],
            "source_references": ["pg-docs"],
        },
        headers=headers,
    )

    dec = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Adopt PostgreSQL 16",
            "decision_question": "Primary DB?",
            "selected_outcome": "PostgreSQL 16",
            "rationale": "Strong indexing and FTS.",
            "status": "active",
        },
        headers=headers,
    ).json()

    task = client.post(
        f"/api/workspaces/{ws.id}/tasks",
        json={"title": "Benchmark PostgreSQL vacuum", "description": "Run pgbench."},
        headers=headers,
    ).json()

    # Search all types -> 3 latest records with <mark> snippet
    res_all = client.get(f"/api/workspaces/{ws.id}/search?q=PostgreSQL", headers=headers)
    assert res_all.status_code == 200
    body = res_all.json()
    assert body["total"] == 3
    assert body["time_basis"] == "latest_active"
    assert {i["type"] for i in body["items"]} == {"note", "decision", "task"}
    note_hit = [i for i in body["items"] if i["type"] == "note"][0]
    assert note_hit["version_number"] == 2
    assert "<mark>PostgreSQL</mark>" in note_hit["snippet"]

    # Type filter
    res_dec = client.get(f"/api/workspaces/{ws.id}/search?q=PostgreSQL&type=decision", headers=headers).json()
    assert res_dec["total"] == 1
    assert res_dec["items"][0]["id"] == dec["id"]

    # Tag & source filters
    res_tag = client.get(
        f"/api/workspaces/{ws.id}/search?q=PostgreSQL&tag=postgres&source=pg-docs", headers=headers
    ).json()
    assert res_tag["total"] == 1
    assert res_tag["items"][0]["type"] == "note"

    # Status & author filters
    res_task = client.get(
        f"/api/workspaces/{ws.id}/search?q=PostgreSQL&type=task&status=todo&author={test_user.full_name}",
        headers=headers,
    ).json()
    assert res_task["total"] == 1
    assert res_task["items"][0]["id"] == task["id"]

    # Pagination: limit=2, page=1 & page=2
    p1 = client.get(f"/api/workspaces/{ws.id}/search?q=PostgreSQL&page=1&limit=2", headers=headers).json()
    p2 = client.get(f"/api/workspaces/{ws.id}/search?q=PostgreSQL&page=2&limit=2", headers=headers).json()
    assert len(p1["items"]) == 2
    assert len(p2["items"]) == 1
    assert p1["items"][0]["id"] != p2["items"][0]["id"]


def test_search_as_of_cutoff_never_returns_later_versions(
    client: TestClient, test_user: User, session: Session
):
    """AT-06 & FR-059: v1 recorded before cutoff, v2 after cutoff -> search as_of cutoff returns v1 only."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    t1 = datetime(2025, 1, 5, 10, 0, tzinfo=timezone.utc)
    t_cutoff = datetime(2025, 2, 1, 10, 0, tzinfo=timezone.utc)
    t2 = datetime(2025, 3, 1, 10, 0, tzinfo=timezone.utc)

    root_id = uuid.uuid4()
    v1 = KnowledgeItem(
        id=root_id,
        workspace_id=ws.id,
        title="Search Cutoff Spec",
        content="Engine alpha_v1_keyword.",
        root_item_id=root_id,
        version_number=1,
        created_at=t1,
        updated_at=t1,
        valid_from=t1,
        valid_until=t2,
    )
    v2_id = uuid.uuid4()
    v2 = KnowledgeItem(
        id=v2_id,
        workspace_id=ws.id,
        title="Search Cutoff Spec",
        content="Engine beta_v2_keyword.",
        root_item_id=root_id,
        version_number=2,
        created_at=t2,
        updated_at=t2,
        valid_from=t2,
    )
    session.add(v1)
    session.flush()
    session.add(v2)
    session.flush()
    v1.superseded_by_id = v2_id
    session.add(v1)
    session.commit()

    # Query at cutoff for alpha_v1_keyword -> returns v1
    r1 = client.get(
        f"/api/workspaces/{ws.id}/search",
        params={"q": "alpha_v1_keyword", "as_of": t_cutoff.isoformat()},
        headers=headers,
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["total"] == 1
    assert d1["items"][0]["version_number"] == 1
    assert "recorded_at <=" in d1["time_basis"]

    # Query at cutoff for beta_v2_keyword -> must NOT return v2
    r2 = client.get(
        f"/api/workspaces/{ws.id}/search",
        params={"q": "beta_v2_keyword", "as_of": t_cutoff.isoformat()},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["total"] == 0


def test_search_urdu_unicode_and_sql_injection_harmless(
    client: TestClient, test_user: User, session: Session
):
    """Unicode/Urdu text match works; SQL-injection-style input is harmless."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "آرکیٹیکچر فیصلہ", "content": "یہ نظام ڈیٹا بیس کے لیے محفوظ ہے۔"},
        headers=headers,
    )

    urdu = client.get(
        f"/api/workspaces/{ws.id}/search",
        params={"q": "ڈیٹا بیس"},
        headers=headers,
    )
    assert urdu.status_code == 200
    assert urdu.json()["total"] == 1
    assert "<mark>ڈیٹا بیس</mark>" in urdu.json()["items"][0]["snippet"]

    sqli = client.get(
        f"/api/workspaces/{ws.id}/search",
        params={"q": "'; DROP TABLE knowledge_item; --"},
        headers=headers,
    )
    assert sqli.status_code == 200
    assert sqli.json()["total"] == 0

    # Verify table still intact
    after = client.get(
        f"/api/workspaces/{ws.id}/search",
        params={"q": "فیصلہ"},
        headers=headers,
    )
    assert after.status_code == 200
    assert after.json()["total"] == 1


def test_search_authorization_viewer_outsider_and_cross_workspace(
    client: TestClient, test_user: User, session: Session
):
    """Authorization first: viewer can search; outsider gets 403; cross-workspace records never leak."""
    ws_a = _get_owner_workspace(session, test_user)
    headers_owner = make_auth_headers(test_user)

    client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "WS-A Confidential", "content": "Internal keyword_alpha."},
        headers=headers_owner,
    )

    viewer = User(email="s-viewer@example.com", hashed_password="x", full_name="Viewer")
    outsider = User(email="s-outsider@example.com", hashed_password="x", full_name="Outsider")
    session.add(viewer)
    session.add(outsider)
    session.flush()
    session.add(WorkspaceMember(workspace_id=ws_a.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value))
    ws_b = Workspace(name="WS B", type="personal", owner_id=outsider.id)
    session.add(ws_b)
    session.commit()

    headers_viewer = make_auth_headers(viewer)
    headers_outsider = make_auth_headers(outsider)

    assert (
        client.get(f"/api/workspaces/{ws_a.id}/search?q=keyword_alpha", headers=headers_viewer).json()["total"]
        == 1
    )
    assert (
        client.get(f"/api/workspaces/{ws_a.id}/search?q=keyword_alpha", headers=headers_outsider).status_code
        == 403
    )
    assert (
        client.get(f"/api/workspaces/{ws_b.id}/search?q=keyword_alpha", headers=headers_outsider).json()["total"]
        == 0
    )
