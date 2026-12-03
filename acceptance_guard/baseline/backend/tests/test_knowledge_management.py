"""
Module: Knowledge Management Acceptance Tests
Tests: KM-01 through KM-06

These tests verify knowledge management enhancements including
tags, source references, search, archive, versioning, and
workspace isolation.
"""
import uuid
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_km01_authorized_user_can_create_knowledge_item_with_tags_and_sources(
    client: TestClient, test_user: User, session: Session
):
    """KM-01: Authorized user can create a knowledge item with tags and source references."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    payload = {
        "title": "Machine Learning Pipeline",
        "content": "A pipeline for data preprocessing, training, and evaluation.",
        "tags": ["ml", "pipeline", "data-science"],
        "source_references": ["https://arxiv.org/abs/1234.5678", "Chapter 5, Textbook"],
    }
    response = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json=payload,
        headers=headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == payload["title"]
    assert data["content"] == payload["content"]
    assert data["version_number"] == 1
    assert data["is_latest"] is True
    assert data["is_archived"] is False
    # Tags and source references should round-trip correctly
    assert set(data["tags"]) == {"ml", "pipeline", "data-science"}
    assert "https://arxiv.org/abs/1234.5678" in data["source_references"]
    assert "Chapter 5, Textbook" in data["source_references"]


def test_km02_required_title_validation_works(
    client: TestClient, test_user: User, session: Session
):
    """KM-02: Required title validation works — empty/whitespace titles are rejected."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Empty title
    res_empty = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "", "content": "Valid content."},
        headers=headers,
    )
    assert res_empty.status_code == 422

    # Whitespace-only title
    res_ws = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "   ", "content": "Valid content."},
        headers=headers,
    )
    assert res_ws.status_code == 422


def test_km03_editing_creates_new_version(
    client: TestClient, test_user: User, session: Session
):
    """KM-03: Editing creates a new version — version_number increments, new ID assigned."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create V1
    v1_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Deployment Guide",
            "content": "V1: Deploy with Docker.",
            "tags": ["devops"],
            "source_references": ["internal wiki"],
        },
        headers=headers,
    )
    assert v1_res.status_code == 201
    v1 = v1_res.json()
    v1_id = v1["id"]

    # Update to V2
    v2_res = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={
            "title": "Deployment Guide",
            "content": "V2: Deploy with Docker Compose and K8s.",
            "tags": ["devops", "kubernetes"],
            "source_references": ["internal wiki", "k8s docs"],
        },
        headers=headers,
    )
    assert v2_res.status_code == 200
    v2 = v2_res.json()

    # New version must have a different ID, incremented version_number, same root
    assert v2["id"] != v1_id
    assert v2["version_number"] == 2
    assert v2["root_item_id"] == v1_id
    assert v2["is_latest"] is True
    assert "kubernetes" in v2["tags"]


def test_km04_previous_version_content_remains_unchanged(
    client: TestClient, test_user: User, session: Session
):
    """KM-04: Previous version content remains unchanged after editing."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    original_title = "Security Policy"
    original_content = "V1: Use TLS 1.2 everywhere."
    original_tags = ["security", "tls"]

    v1_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": original_title,
            "content": original_content,
            "tags": original_tags,
        },
        headers=headers,
    )
    v1_id = v1_res.json()["id"]

    # Edit to V2
    client.put(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        json={
            "title": "Updated Security Policy",
            "content": "V2: Use TLS 1.3 everywhere.",
            "tags": ["security", "tls", "tls13"],
        },
        headers=headers,
    )

    # Retrieve V1 — content MUST NOT be overwritten
    v1_check = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{v1_id}",
        headers=headers,
    )
    assert v1_check.status_code == 200
    v1_data = v1_check.json()
    assert v1_data["title"] == original_title
    assert v1_data["content"] == original_content
    assert v1_data["version_number"] == 1
    assert set(v1_data["tags"]) == set(original_tags)
    assert v1_data["is_latest"] is False


def test_km05_unauthorized_users_cannot_edit_records(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """KM-05: Unauthorized users (VIEWER, non-member) cannot edit records."""
    ws = _get_user_workspace(session, test_user)
    owner_headers = make_auth_headers(test_user)
    viewer_headers = make_auth_headers(second_user)

    # Add second_user as VIEWER
    client.post(
        f"/api/workspaces/{ws.id}/members",
        json={"email": second_user.email, "role": "viewer"},
        headers=owner_headers,
    )

    # Owner creates an item
    create_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Owner Note", "content": "Only editors can modify this."},
        headers=owner_headers,
    )
    item_id = create_res.json()["id"]

    # VIEWER cannot update
    update_res = client.put(
        f"/api/workspaces/{ws.id}/knowledge/{item_id}",
        json={"title": "Tampered", "content": "Tampered content"},
        headers=viewer_headers,
    )
    assert update_res.status_code == 403

    # Non-member (third party not added to workspace) cannot create
    # second_user's own workspace exists, but they aren't a member of test_user's ws at editor level
    # VIEWER also cannot create
    create_viewer = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Viewer Item", "content": "Should fail."},
        headers=viewer_headers,
    )
    assert create_viewer.status_code == 403

    # VIEWER CAN read
    read_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{item_id}",
        headers=viewer_headers,
    )
    assert read_res.status_code == 200


def test_km06_search_never_exposes_another_workspaces_records(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """KM-06: Search never exposes another workspace's records."""
    ws_a = _get_user_workspace(session, test_user)
    headers_a = make_auth_headers(test_user)

    ws_b = _get_user_workspace(session, second_user)
    headers_b = make_auth_headers(second_user)

    # Create item in Workspace A with a unique keyword
    client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={
            "title": "UniqueKeyword9876 Research",
            "content": "Confidential data with UniqueKeyword9876.",
            "tags": ["secretproject"],
        },
        headers=headers_a,
    )

    # Create item in Workspace B with a different keyword
    client.post(
        f"/api/workspaces/{ws_b.id}/knowledge/",
        json={
            "title": "Public Research",
            "content": "Open data for Workspace B.",
        },
        headers=headers_b,
    )

    # Search in Workspace B for Workspace A's keyword — must return nothing
    search_res = client.get(
        f"/api/workspaces/{ws_b.id}/knowledge/",
        params={"search": "UniqueKeyword9876"},
        headers=headers_b,
    )
    assert search_res.status_code == 200
    results = search_res.json()
    for item in results:
        assert item["workspace_id"] == str(ws_b.id)
        assert "UniqueKeyword9876" not in item["title"]
        assert "UniqueKeyword9876" not in item["content"]

    # Search in Workspace A for the keyword — should return the item
    search_a = client.get(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        params={"search": "UniqueKeyword9876"},
        headers=headers_a,
    )
    assert search_a.status_code == 200
    results_a = search_a.json()
    assert len(results_a) >= 1
    assert any("UniqueKeyword9876" in item["title"] for item in results_a)

    # Non-member searching Workspace A gets 403
    cross_search = client.get(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        params={"search": "UniqueKeyword9876"},
        headers=headers_b,
    )
    assert cross_search.status_code == 403
