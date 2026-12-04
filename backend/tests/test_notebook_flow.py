"""End-to-end integration test for M2 notebook/page flow and authorization boundaries."""

from sqlmodel import Session, select

from app.models.user import User
from app.models.workspace import WorkspaceMember, WorkspaceRole
from tests.conftest import make_auth_headers


def _register_and_login(client, email: str, full_name: str, password: str = "StrongPass123!") -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_full_notebook_page_flow_and_rbac(client, session: Session):
    # 1. Register owner, viewer, outsider & create team workspace
    owner_headers = _register_and_login(client, "flow-owner@example.com", "Flow Owner")
    viewer_headers = _register_and_login(client, "flow-viewer@example.com", "Flow Viewer")
    outsider_headers = _register_and_login(client, "flow-outsider@example.com", "Flow Outsider")

    ws_res = client.post(
        "/api/workspaces/",
        json={"name": "Flow Team WS", "type": "team", "description": "E2E notebook workspace"},
        headers=owner_headers,
    )
    assert ws_res.status_code == 201
    ws_id = ws_res.json()["id"]

    # Add viewer to workspace
    viewer_user = session.exec(select(User).where(User.email == "flow-viewer@example.com")).first()
    assert viewer_user is not None
    session.add(
        WorkspaceMember(workspace_id=ws_res.json()["id"] and __import__("uuid").UUID(ws_id), user_id=viewer_user.id, role=WorkspaceRole.VIEWER.value)
    )
    session.commit()

    # 2. Create notebook (viewer & outsider denied)
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/notebooks",
            json={"name": "Viewer Blocked"},
            headers=viewer_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/notebooks",
            json={"name": "Outsider Blocked"},
            headers=outsider_headers,
        ).status_code
        == 403
    )

    nb_res = client.post(
        f"/api/workspaces/{ws_id}/notebooks",
        json={"name": "Engineering Handbook", "description": "Core docs"},
        headers=owner_headers,
    )
    assert nb_res.status_code == 201
    nb_id = nb_res.json()["id"]

    # 3. Create parent page & nested child page
    parent_res = client.post(
        f"/api/workspaces/{ws_id}/pages",
        json={"title": "Platform Architecture", "notebook_id": nb_id, "template_key": "research"},
        headers=owner_headers,
    )
    assert parent_res.status_code == 201
    parent_root_id = parent_res.json()["root_item_id"]

    child_res = client.post(
        f"/api/workspaces/{ws_id}/pages",
        json={
            "title": "Caching Runbook",
            "notebook_id": nb_id,
            "parent_root_id": parent_root_id,
            "content": "Initial draft",
        },
        headers=owner_headers,
    )
    assert child_res.status_code == 201
    child_root_id = child_res.json()["root_item_id"]

    # 4. Save version with TipTap content_json (including checklist item)
    doc_v2 = {
        "type": "doc",
        "content": [
            {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Caching Runbook"}]},
            {
                "type": "taskList",
                "content": [
                    {
                        "type": "taskItem",
                        "attrs": {"checked": False},
                        "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Benchmark Redis failover latency"}]}],
                    }
                ],
            },
        ],
    }
    ver2 = client.post(
        f"/api/workspaces/{ws_id}/pages/{child_root_id}/versions",
        json={"content_json": doc_v2, "base_version_number": 1, "change_summary": "Added checklist"},
        headers=owner_headers,
    )
    assert ver2.status_code == 200
    v2_item = ver2.json()
    assert v2_item["version_number"] == 2

    # Viewer cannot save draft/version
    assert (
        client.put(
            f"/api/workspaces/{ws_id}/pages/{child_root_id}/draft",
            json={"content_json": doc_v2, "base_version_number": 2},
            headers=viewer_headers,
        ).status_code
        == 403
    )

    # 5. Tag page without creating empty version
    tagged = client.patch(
        f"/api/workspaces/{ws_id}/pages/{child_root_id}/tags",
        json={"tags": ["caching", "runbook"]},
        headers=owner_headers,
    )
    assert tagged.status_code == 200
    assert tagged.json()["version_number"] == 2
    assert (
        client.patch(
            f"/api/workspaces/{ws_id}/pages/{child_root_id}/tags",
            json={"tags": ["bad"]},
            headers=viewer_headers,
        ).status_code
        == 403
    )

    # 6. Create decision and link page -> decision
    dec = client.post(
        f"/api/workspaces/{ws_id}/decisions/",
        json={
            "title": "Adopt Redis Sentinel",
            "decision_question": "How should we ensure Redis HA?",
            "selected_outcome": "Use Redis Sentinel for HA",
            "rationale": "Low operational overhead",
        },
        headers=owner_headers,
    )
    assert dec.status_code == 201
    dec_id = dec.json()["id"]

    lnk = client.post(
        f"/api/workspaces/{ws_id}/links",
        json={
            "from_type": "note",
            "from_id": child_root_id,
            "to_type": "decision",
            "to_id": dec_id,
            "type": "supports",
        },
        headers=owner_headers,
    )
    assert lnk.status_code == 201

    # 7. Search finds derived text from content_json
    srch = client.get(
        f"/api/workspaces/{ws_id}/search",
        params={"q": "failover"},
        headers=viewer_headers,
    )
    assert srch.status_code == 200
    assert srch.json()["total"] >= 1
    assert (
        client.get(
            f"/api/workspaces/{ws_id}/search",
            params={"q": "failover"},
            headers=outsider_headers,
        ).status_code
        == 403
    )

    # 8. Convert checklist item to task and open source note
    sug_scan = client.post(
        f"/api/workspaces/{ws_id}/notes/{v2_item['id']}/task-suggestions/scan",
        headers=owner_headers,
    )
    assert sug_scan.status_code == 200
    sugs = sug_scan.json()
    assert any("Benchmark Redis failover latency" in s["text"] for s in sugs)
    sug_id = sugs[0]["id"]

    task_res = client.post(
        f"/api/workspaces/{ws_id}/task-suggestions/{sug_id}/accept",
        json={},
        headers=owner_headers,
    )
    assert task_res.status_code == 201
    task = task_res.json()
    assert task["source_type"] == "note"
    assert task["source_id"] is not None

    opened_source = client.get(
        f"/api/workspaces/{ws_id}/knowledge/{task['source_id']}",
        headers=viewer_headers,
    )
    assert opened_source.status_code == 200

    # 9. Edit twice (v3, v4) then restore v2 -> creates v5
    for idx, txt in enumerate(["Edit v3", "Edit v4"], start=2):
        ed = client.post(
            f"/api/workspaces/{ws_id}/pages/{child_root_id}/versions",
            json={
                "content_json": {
                    "type": "doc",
                    "content": [{"type": "paragraph", "content": [{"type": "text", "text": txt}]}],
                },
                "base_version_number": idx,
            },
            headers=owner_headers,
        )
        assert ed.status_code == 200
        assert ed.json()["version_number"] == idx + 1

    # Viewer denied restore; outsider denied restore
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/pages/{child_root_id}/restore",
            json={"version_number": 2, "base_version_number": 4},
            headers=viewer_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/pages/{child_root_id}/restore",
            json={"version_number": 2, "base_version_number": 4},
            headers=outsider_headers,
        ).status_code
        == 403
    )

    restored = client.post(
        f"/api/workspaces/{ws_id}/pages/{child_root_id}/restore",
        json={"version_number": 2, "base_version_number": 4},
        headers=owner_headers,
    )
    assert restored.status_code == 200
    assert restored.json()["version_number"] == 5
    assert "Benchmark Redis failover latency" in restored.json()["content"]
