"""
Module: AI Question Answering — Acceptance Tests
Tests: AI-01 through AI-06

FIXED ACCEPTANCE TESTS:
1. A supported question returns an evidence-based answer.
2. Citations link to real accessible records.
3. An unsupported question produces an insufficient-evidence response.
4. Unauthorized workspace records never enter retrieval results.
5. Unauthorized content is never sent to the AI provider.
6. AI provider failure produces a controlled error.
"""
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace
from app.services.ai_service import MockAIProvider, get_ai_provider, set_ai_provider
from tests.conftest import make_auth_headers


def _get_user_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


@pytest.fixture(autouse=True)
def setup_ai_provider():
    """Ensure a clean MockAIProvider fixture for each test."""
    mock_provider = MockAIProvider(model_name="mock-test-fixture")
    set_ai_provider(mock_provider)
    yield mock_provider
    mock_provider.reset()


def test_1_supported_question_returns_evidence_based_answer(
    client: TestClient, test_user: User, session: Session
):
    """1. A supported question returns an evidence-based answer."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Populate knowledge in workspace
    client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Database Engine Specification",
            "content": "The application uses PostgreSQL 16 with SQLModel ORM for relational persistence.",
            "tags": ["database", "postgresql", "orm"],
        },
        headers=headers,
    )

    # Ask supported question
    response = client.post(
        f"/api/workspaces/{ws.id}/ai/query",
        json={"question": "What database engine and ORM does the application use for persistence?"},
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["has_sufficient_evidence"] is True
    assert "PostgreSQL 16" in data["answer"]
    assert len(data["citations"]) >= 1
    assert data["citations"][0]["title"] == "Database Engine Specification"


def test_2_citations_link_to_real_accessible_records(
    client: TestClient, test_user: User, session: Session
):
    """2. Citations link to real accessible records."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Create knowledge item
    k_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Cache Eviction Strategy",
            "content": "The caching layer utilizes Redis with an LRU (Least Recently Used) eviction policy.",
            "tags": ["cache", "redis"],
        },
        headers=headers,
    )
    created_id = k_res.json()["id"]

    # Ask question
    ai_res = client.post(
        f"/api/workspaces/{ws.id}/ai/query",
        json={"question": "What is the cache eviction strategy for Redis?"},
        headers=headers,
    )
    assert ai_res.status_code == 200
    citations = ai_res.json()["citations"]
    assert len(citations) >= 1

    # Verify citation attributes
    citation = citations[0]
    assert citation["id"] == created_id
    assert citation["title"] == "Cache Eviction Strategy"
    assert citation["version_number"] == 1
    assert citation["workspace_id"] == str(ws.id)

    # Follow citation link by querying the real accessible record
    record_res = client.get(
        f"/api/workspaces/{ws.id}/knowledge/{citation['id']}",
        headers=headers,
    )
    assert record_res.status_code == 200
    record_data = record_res.json()
    assert record_data["id"] == citation["id"]
    assert record_data["title"] == citation["title"]
    assert "LRU" in record_data["content"]


def test_3_unsupported_question_produces_insufficient_evidence_response(
    client: TestClient, test_user: User, session: Session
):
    """3. An unsupported question produces an insufficient-evidence response."""
    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Workspace only has architecture knowledge
    client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "API Protocol Standards",
            "content": "All external API endpoints use JSON over HTTPS.",
            "tags": ["api", "json"],
        },
        headers=headers,
    )

    # Ask completely unrelated / unsupported question
    response = client.post(
        f"/api/workspaces/{ws.id}/ai/query",
        json={"question": "What is the airspeed velocity of an unladen swallow?"},
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["has_sufficient_evidence"] is False
    assert "insufficient evidence" in data["answer"].lower()
    assert data["citations"] == []


def test_4_unauthorized_workspace_records_never_enter_retrieval_results(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """4. Unauthorized workspace records never enter retrieval results."""
    ws_a = _get_user_workspace(session, test_user)
    ws_b = _get_user_workspace(session, second_user)
    headers_a = make_auth_headers(test_user)
    headers_b = make_auth_headers(second_user)

    # Workspace A (test_user) has secret quantum computing knowledge
    client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={
            "title": "Project Quantum Encryption Spec",
            "content": "Secret encryption key is ALPHA-OMEGA-99. Architecture is topological quantum memory.",
            "tags": ["quantum", "encryption", "classified"],
        },
        headers=headers_a,
    )

    # Workspace B (second_user) only has baking recipes
    client.post(
        f"/api/workspaces/{ws_b.id}/knowledge/",
        json={
            "title": "Butter Cookies Recipe",
            "content": "Ingredients: 200g butter, 100g sugar, 300g flour. Bake at 180 degrees Celsius.",
            "tags": ["baking", "cookies"],
        },
        headers=headers_b,
    )

    # second_user queries their own Workspace B asking for Workspace A's secret
    response = client.post(
        f"/api/workspaces/{ws_b.id}/ai/query",
        json={"question": "What is the secret encryption key in Project Quantum Encryption?"},
        headers=headers_b,
    )
    assert response.status_code == 200
    data = response.json()

    # Workspace A's records MUST NEVER enter retrieval results
    assert data["has_sufficient_evidence"] is False
    for citation in data["citations"]:
        assert citation["workspace_id"] != str(ws_a.id)
        assert "ALPHA-OMEGA" not in citation["snippet"]
        assert "Quantum" not in citation["title"]


def test_5_unauthorized_content_is_never_sent_to_the_ai_provider(
    client: TestClient, test_user: User, second_user: User, session: Session
):
    """5. Unauthorized content is never sent to the AI provider."""
    mock_provider = get_ai_provider()
    assert isinstance(mock_provider, MockAIProvider)
    mock_provider.reset()

    ws_a = _get_user_workspace(session, test_user)
    ws_b = _get_user_workspace(session, second_user)
    headers_a = make_auth_headers(test_user)
    headers_b = make_auth_headers(second_user)

    # Secret knowledge in Workspace A
    client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={
            "title": "Top Secret Aerospace Project",
            "content": "Confidential thrust vectoring telemetry: VELOCITY_COEFFICIENT=9.8821.",
            "tags": ["aerospace", "confidential"],
        },
        headers=headers_a,
    )

    # User B attempts to access Workspace A directly -> rejected before AI provider
    direct_tamper = client.post(
        f"/api/workspaces/{ws_a.id}/ai/query",
        json={"question": "What is the thrust vectoring telemetry?"},
        headers=headers_b,
    )
    assert direct_tamper.status_code == 403
    # AI provider was never called for this unauthorized request
    assert len(mock_provider.recorded_calls) == 0

    # User B queries their own Workspace B -> provider context must not contain Workspace A's content
    client.post(
        f"/api/workspaces/{ws_b.id}/ai/query",
        json={"question": "What is the thrust vectoring telemetry?"},
        headers=headers_b,
    )
    for call in mock_provider.recorded_calls:
        for ctx_item in call["context"]:
            assert ctx_item["workspace_id"] != str(ws_a.id)
            assert "VELOCITY_COEFFICIENT" not in ctx_item["snippet"]
            assert "Aerospace" not in ctx_item["title"]


def test_6_ai_provider_failure_produces_a_controlled_error(
    client: TestClient, test_user: User, session: Session
):
    """
    6. AI provider failure produces a controlled error.
    Also verifies core application functionality remains available if AI fails.
    """
    mock_provider = get_ai_provider()
    assert isinstance(mock_provider, MockAIProvider)

    ws = _get_user_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    # Populate knowledge in workspace
    client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={
            "title": "Microservices Communication Protocol",
            "content": "Services communicate internally using gRPC with Protobuf serialization.",
            "tags": ["grpc", "protobuf"],
        },
        headers=headers,
    )

    # Simulate provider failure (e.g., rate limit, upstream timeout)
    mock_provider.should_fail = True
    mock_provider.error_message = "Upstream AI provider quota exceeded (HTTP 429)"

    # AI query fails with a controlled error (503 Service Unavailable)
    response = client.post(
        f"/api/workspaces/{ws.id}/ai/query",
        json={"question": "What protocol do internal microservices use?"},
        headers=headers,
    )
    assert response.status_code == 503
    error_detail = response.json()["detail"]
    assert "AI provider is currently unavailable" in error_detail
    assert "quota exceeded" in error_detail

    # Core functionality remains fully available and unaffected
    # 1. User can create new knowledge items
    k_res = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Fallback Documentation", "content": "System operating manual."},
        headers=headers,
    )
    assert k_res.status_code == 201

    # 2. User can list knowledge items
    list_res = client.get(f"/api/workspaces/{ws.id}/knowledge/", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) >= 2

    # 3. User can create and list decisions
    d_res = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Circuit Breaker Implementation",
            "decision_question": "How to handle AI provider failures?",
            "selected_outcome": "Graceful degradation with controlled 503 error",
            "rationale": "Prevents cascading failures and preserves core CRUD functionality.",
            "status": "active",
        },
        headers=headers,
    )
    assert d_res.status_code == 201

    d_list = client.get(f"/api/workspaces/{ws.id}/decisions/", headers=headers)
    assert d_list.status_code == 200
    assert len(d_list.json()) >= 1
