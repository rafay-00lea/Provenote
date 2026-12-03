"""
Tests for M7 Grounded AI Assistant Hardening (FR-066, FR-068, FR-069, FR-072, FR-074, FR-075, FR-076, AT-15, AT-16).
"""
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlmodel import Session, select

from app.core.config import settings
from app.models.ai import AIInteraction, AIInteractionSource
from app.models.knowledge import KnowledgeItem
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.services.ai_service import MockAIProvider, get_ai_provider, set_ai_provider
from tests.conftest import make_auth_headers


def _get_owner_workspace(session: Session, user: User) -> Workspace:
    ws = session.exec(select(Workspace).where(Workspace.owner_id == user.id)).first()
    assert ws is not None
    return ws


def test_at16_malicious_foreign_citation_removed_or_fails_safely(
    client: TestClient, test_user: User, session: Session
):
    """FR-066 & AT-16: mock provider injects foreign/unretrieved ID -> stripped or safe insufficient-evidence."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Redis Caching", "content": "Redis uses 60s TTL for session caching."},
        headers=headers,
    ).json()

    foreign_id = uuid.uuid4()
    provider = MockAIProvider(model_name="mock-citation-test")
    set_ai_provider(provider)
    try:
        # Case 1: Mixed valid + malicious foreign ID -> foreign ID stripped, valid kept
        provider.fixed_response = "Redis uses 60s TTL."
        provider.fixed_cited_ids = [foreign_id, uuid.UUID(note["id"])]
        res1 = client.post(
            f"/api/workspaces/{ws.id}/ai/query",
            json={"question": "What TTL does Redis use?"},
            headers=headers,
        )
        assert res1.status_code == 200
        d1 = res1.json()
        assert d1["has_sufficient_evidence"] is True
        assert d1["invalid_citations_removed"] == 1
        assert [c["id"] for c in d1["citations"]] == [note["id"]]

        # Interaction source log marks valid=True and invalid=False
        srcs = session.exec(
            select(AIInteractionSource).where(
                AIInteractionSource.interaction_id == uuid.UUID(d1["interaction_id"])
            )
        ).all()
        assert any(s.entity_id == foreign_id and s.validated is False for s in srcs)
        assert any(s.entity_id == uuid.UUID(note["id"]) and s.validated is True for s in srcs)

        # Case 2: ONLY malicious/foreign ID -> fails safely with insufficient evidence
        provider.fixed_cited_ids = [foreign_id]
        res2 = client.post(
            f"/api/workspaces/{ws.id}/ai/query",
            json={"question": "What TTL does Redis use?"},
            headers=headers,
        )
        assert res2.status_code == 200
        d2 = res2.json()
        assert d2["has_sufficient_evidence"] is False
        assert d2["citations"] == []
        assert d2["validated_sources"] is False
        assert "Insufficient evidence" in d2["answer"]
    finally:
        set_ai_provider(MockAIProvider(model_name="mock-provider"))


def test_fr068_scope_filters_and_time_cutoff_never_returns_later_versions(
    client: TestClient, test_user: User, session: Session
):
    """FR-068: scope filters (note, tag, decision) and as_of cutoff never return later versions."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    t_v1 = datetime(2025, 1, 10, 12, 0, tzinfo=timezone.utc)
    t_cutoff = datetime(2025, 2, 1, 12, 0, tzinfo=timezone.utc)
    t_v2 = datetime(2025, 3, 1, 12, 0, tzinfo=timezone.utc)

    root_id = uuid.uuid4()
    v1 = KnowledgeItem(
        id=root_id,
        workspace_id=ws.id,
        title="Cache Spec",
        content="Cache engine is Memcached.",
        root_item_id=root_id,
        version_number=1,
        tags='["alpha"]',
        created_at=t_v1,
        updated_at=t_v1,
        valid_from=t_v1,
        valid_until=t_v2,
    )
    v2_id = uuid.uuid4()
    v2 = KnowledgeItem(
        id=v2_id,
        workspace_id=ws.id,
        title="Cache Spec",
        content="Cache engine switched to DragonflyDB V2_LATER_TOKEN.",
        root_item_id=root_id,
        version_number=2,
        tags='["alpha"]',
        created_at=t_v2,
        updated_at=t_v2,
        valid_from=t_v2,
    )
    v1.superseded_by_id = None
    session.add(v1)
    session.flush()
    session.add(v2)
    session.flush()
    v1.superseded_by_id = v2_id
    session.add(v1)

    beta_note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Beta Cache", "content": "Cache engine is KeyDB.", "tags": ["beta"]},
        headers=headers,
    ).json()
    dec = client.post(
        f"/api/workspaces/{ws.id}/decisions/",
        json={
            "title": "Decision Cache",
            "decision_question": "Which cache?",
            "selected_outcome": "Redis",
            "rationale": "Mature persistence.",
        },
        headers=headers,
    ).json()
    session.commit()

    # as_of cutoff before v2 MUST return v1 and never v2
    r_cutoff = client.post(
        f"/api/workspaces/{ws.id}/ai/query",
        json={
            "question": "What cache engine is used?",
            "scope_type": "note",
            "scope_id": str(root_id),
            "as_of": t_cutoff.isoformat(),
        },
        headers=headers,
    )
    assert r_cutoff.status_code == 200
    dc = r_cutoff.json()
    assert dc["has_sufficient_evidence"] is True
    assert [c["id"] for c in dc["citations"]] == [str(root_id)]
    assert dc["citations"][0]["version_number"] == 1
    assert "V2_LATER_TOKEN" not in dc["answer"]

    # Querying specifically for V2_LATER_TOKEN as_of t_cutoff returns insufficient evidence
    r_later = client.post(
        f"/api/workspaces/{ws.id}/ai/query",
        json={
            "question": "What is V2_LATER_TOKEN?",
            "as_of": t_cutoff.isoformat(),
        },
        headers=headers,
    )
    assert r_later.status_code == 200
    assert r_later.json()["has_sufficient_evidence"] is False

    # Tag scope excludes alpha & decisions
    r_tag = client.post(
        f"/api/workspaces/{ws.id}/ai/query",
        json={"question": "What cache engine?", "scope_type": "tag", "scope_tag": "beta"},
        headers=headers,
    )
    assert r_tag.status_code == 200
    assert [c["id"] for c in r_tag.json()["citations"]] == [beta_note["id"]]

    # Decision scope excludes notes
    r_dec = client.post(
        f"/api/workspaces/{ws.id}/ai/query",
        json={"question": "Which cache?", "scope_type": "decision", "scope_id": dec["id"]},
        headers=headers,
    )
    assert r_dec.status_code == 200
    assert [c["id"] for c in r_dec.json()["citations"]] == [dec["id"]]


def test_fr069_summarize_labelled_ai_generated_with_citations(
    client: TestClient, test_user: User, session: Session
):
    """FR-069: summarize note, tag set, or decision with AI-generated label & validated citations."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    note = client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Observability", "content": "Emit OpenTelemetry traces.", "tags": ["ops"]},
        headers=headers,
    ).json()

    res = client.post(
        f"/api/workspaces/{ws.id}/ai/summarize",
        json={"scope_type": "note", "scope_id": note["root_item_id"]},
        headers=headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["is_ai_generated"] is True
    assert "AI-generated" in body["label"]
    assert body["has_sufficient_evidence"] is True
    assert body["validated_sources"] is True
    assert [c["id"] for c in body["citations"]] == [note["id"]]
    assert body["interaction_id"] is not None


def test_fr072_policy_off_sends_nothing_and_fr074_outage_keeps_core_features(
    client: TestClient, test_user: User, session: Session, monkeypatch
):
    """FR-072 & FR-074 (AT-15): policy-off sends 0 outbound calls; outage reports 503 while core routes work."""
    ws = _get_owner_workspace(session, test_user)
    headers = make_auth_headers(test_user)

    client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        json={"title": "Policy Note", "content": "Workspace policy note content."},
        headers=headers,
    )

    provider = MockAIProvider(model_name="mock-policy")
    set_ai_provider(provider)
    try:
        # Policy OFF -> 403 and zero outbound calls
        monkeypatch.setattr(settings, "AI_PROVIDER", "disabled")
        blocked = client.post(
            f"/api/workspaces/{ws.id}/ai/query",
            json={"question": "What is in policy note?"},
            headers=headers,
        )
        assert blocked.status_code == 403
        assert provider.recorded_calls == []

        # Policy ON + Provider outage -> 503, core note & decision creation still work
        monkeypatch.setattr(settings, "AI_PROVIDER", "mock")
        provider.should_fail = True
        outage = client.post(
            f"/api/workspaces/{ws.id}/ai/query",
            json={"question": "What is in policy note?"},
            headers=headers,
        )
        assert outage.status_code == 503

        core_note = client.post(
            f"/api/workspaces/{ws.id}/knowledge/",
            json={"title": "Created During Outage", "content": "Core features remain available."},
            headers=headers,
        )
        assert core_note.status_code == 201
    finally:
        set_ai_provider(MockAIProvider(model_name="mock-provider"))


def test_fr075_fr076_interaction_log_feedback_and_authorization(
    client: TestClient, test_user: User, session: Session
):
    """FR-075, FR-076: interaction log contains model_id, prompt_version, sources, outcome, latency, no secrets;
    feedback recorded; viewer allowed, outsider denied, cross-workspace 404."""
    ws_a = _get_owner_workspace(session, test_user)
    headers_owner = make_auth_headers(test_user)

    client.post(
        f"/api/workspaces/{ws_a.id}/knowledge/",
        json={"title": "PostgreSQL Persistence", "content": "PostgreSQL 16 is primary DB."},
        headers=headers_owner,
    )

    viewer = User(email="ai-viewer@example.com", hashed_password="x", full_name="Viewer")
    outsider = User(email="ai-outsider@example.com", hashed_password="x", full_name="Outsider")
    session.add(viewer)
    session.add(outsider)
    session.flush()
    session.add(WorkspaceMember(workspace_id=ws_a.id, user_id=viewer.id, role=WorkspaceRole.VIEWER.value))
    ws_b = Workspace(name="Other WS", type="personal", owner_id=outsider.id)
    session.add(ws_b)
    session.commit()

    headers_viewer = make_auth_headers(viewer)
    headers_outsider = make_auth_headers(outsider)

    ask = client.post(
        f"/api/workspaces/{ws_a.id}/ai/query",
        json={"question": "What is primary DB?"},
        headers=headers_viewer,
    )
    assert ask.status_code == 200
    interaction_id = ask.json()["interaction_id"]
    assert interaction_id is not None

    fb = client.post(
        f"/api/workspaces/{ws_a.id}/ai/interactions/{interaction_id}/feedback",
        json={"rating": "down", "unsupported_claim": True, "notes": "Needs exact version citation"},
        headers=headers_viewer,
    )
    assert fb.status_code == 201
    assert fb.json()["unsupported_claim"] is True

    logs = client.get(f"/api/workspaces/{ws_a.id}/ai/interactions", headers=headers_viewer)
    assert logs.status_code == 200
    assert "SECRET_KEY" not in logs.text
    assert "OPENAI_API_KEY" not in logs.text
    entry = logs.json()[0]
    assert entry["model_id"]
    assert entry["prompt_version"] == "v1.0"
    assert entry["outcome"] == "success"
    assert isinstance(entry["latency_ms"], int)
    assert len(entry["sources"]) >= 1
    assert entry["feedback_count"] == 1

    # Outsider denied & cross-workspace feedback 404
    assert (
        client.get(f"/api/workspaces/{ws_a.id}/ai/interactions", headers=headers_outsider).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/workspaces/{ws_b.id}/ai/interactions/{interaction_id}/feedback",
            json={"rating": "up", "unsupported_claim": False},
            headers=headers_outsider,
        ).status_code
        == 404
    )


def test_m7_migration_sqlite(tmp_path, monkeypatch):
    """Verify M7 migration f6a7b8c9d0e1 upgrades & downgrades cleanly."""
    db_file = tmp_path / "m7_migration.db"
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

    command.stamp(cfg, "e5f6a7b8c9d0")
    command.upgrade(cfg, "head")
    assert {"ai_interaction", "ai_interaction_source", "ai_feedback"}.issubset(
        set(inspect(eng).get_table_names())
    )

    command.downgrade(cfg, "e5f6a7b8c9d0")
    assert not (
        {"ai_interaction", "ai_interaction_source", "ai_feedback"} & set(inspect(eng).get_table_names())
    )

    command.upgrade(cfg, "head")
    assert {"ai_interaction", "ai_interaction_source", "ai_feedback"}.issubset(
        set(inspect(eng).get_table_names())
    )
    eng.dispose()
