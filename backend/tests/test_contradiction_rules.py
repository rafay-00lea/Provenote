"""
Pure-function unit tests for M8 contradiction detection rules, pairing, and temporal guard.
"""
import uuid
from datetime import datetime, timedelta, timezone
import pytest

from app.services.contradiction_service import (
    SourceSnapshot,
    check_temporal_guard,
    detect_decision_vs_evidence,
    detect_numeric_contradiction,
    detect_polarity_contradiction,
    should_pair_records,
)


def _snap(
    *,
    source_type: str = "note",
    title: str = "Topic",
    text: str = "",
    outcome_text: str = "",
    tags: tuple[str, ...] = (),
    superseded_by_id: uuid.UUID | None = None,
    valid_from: datetime | None = None,
    valid_until: datetime | None = None,
    created_at: datetime | None = None,
    source_id: uuid.UUID | None = None,
    root_id: uuid.UUID | None = None,
) -> SourceSnapshot:
    sid = source_id or uuid.uuid4()
    return SourceSnapshot(
        source_type=source_type,
        source_id=sid,
        root_id=root_id or sid,
        version=1,
        title=title,
        text=text,
        outcome_text=outcome_text,
        tags=frozenset(tags),
        superseded_by_id=superseded_by_id,
        valid_from=valid_from,
        valid_until=valid_until,
        created_at=created_at or datetime.now(timezone.utc),
    )


def test_pairing_requires_tag_or_two_shared_keywords_and_skips_same_lineage():
    root = uuid.uuid4()
    v1 = _snap(title="Cache Policy", text="Use Redis caching", root_id=root)
    v2 = _snap(title="Cache Policy", text="Do not use Redis caching", root_id=root)
    assert should_pair_records(v1, v2) is False

    shared_tag_a = _snap(title="Alpha", text="Short note", tags=("infra",))
    shared_tag_b = _snap(title="Beta", text="Other note", tags=("infra",))
    assert should_pair_records(shared_tag_a, shared_tag_b) is True

    shared_kw_a = _snap(title="Postgres Tuning", text="Configure connection pooling settings.")
    shared_kw_b = _snap(title="Postgres Pool", text="Avoid connection pooling on edge proxies.")
    assert should_pair_records(shared_kw_a, shared_kw_b) is True

    unrelated_a = _snap(title="Lunch Menu", text="Pizza on Friday.")
    unrelated_b = _snap(title="Kubernetes Ingress", text="Configure TLS certificates.")
    assert should_pair_records(unrelated_a, unrelated_b) is False


@pytest.mark.parametrize(
    ("stmt_a", "stmt_b"),
    [
        ("We should use Redis for session storage.", "We must not use Redis for session storage."),
        ("Enable telemetry on production workers.", "Disable telemetry on production workers."),
        ("The security team approved external OAuth.", "The security team rejected external OAuth."),
        ("Allow public uploads for workspace files.", "Forbid public uploads for workspace files."),
        ("Always enforce strict TLS verification.", "Never enforce strict TLS verification."),
        ("Increase cache retention across services.", "Decrease cache retention across services."),
    ],
)
def test_polarity_opposites_match_each_rule(stmt_a: str, stmt_b: str):
    match = detect_polarity_contradiction(stmt_a, stmt_b)
    assert match is not None
    assert match.contradiction_type == "direct"
    assert match.confidence == "high"
    assert match.statement_a
    assert match.statement_b


def test_polarity_non_matches_avoid_false_positives():
    # Congruent statements
    assert (
        detect_polarity_contradiction(
            "Enable telemetry on production workers.",
            "Teams should enable telemetry on staging workers too.",
        )
        is None
    )
    # Opposing verbs on completely unrelated topics sharing 0 topic keywords
    assert (
        detect_polarity_contradiction(
            "Enable caching for GraphQL responses.",
            "Disable darkmode for mobile onboarding.",
        )
        is None
    )


def test_numeric_mismatch_and_non_match():
    match = detect_numeric_contradiction(
        "Q3 plan sets budget: 5000 USD for cloud infrastructure.",
        "Updated finance sheet says budget: 8000 USD for infrastructure.",
    )
    assert match is not None
    assert match.contradiction_type == "numeric"
    assert "budget" in match.explanation.lower()

    # Matching numeric values do NOT trigger
    assert (
        detect_numeric_contradiction(
            "Q3 budget: 5000 USD for infra.",
            "Finance confirms budget: 5000 USD for infra.",
        )
        is None
    )


def test_decision_outcome_vs_newer_note():
    t0 = datetime(2026, 5, 1, tzinfo=timezone.utc)
    t1 = t0 + timedelta(days=2)

    dec = _snap(
        source_type="decision",
        title="Session Cache Engine",
        text="Session Cache Engine. Selected outcome: Use Redis Cluster.",
        outcome_text="Selected outcome: Use Redis Cluster.",
        created_at=t0,
    )
    newer_contradicting = _snap(
        source_type="note",
        title="Redis Incident Review",
        text="Postmortem: Redis Cluster is no longer suitable; do not use Redis Cluster in multi-tenant mode.",
        created_at=t1,
    )
    match = detect_decision_vs_evidence(dec, newer_contradicting)
    assert match is not None
    assert match.contradiction_type == "decision_vs_evidence"

    # Older note before decision does not raise decision_vs_evidence
    older_note = _snap(
        source_type="note",
        title="Old Redis Note",
        text="Do not use Redis Cluster before v7.",
        created_at=t0 - timedelta(days=5),
    )
    assert detect_decision_vs_evidence(dec, older_note) is None


def test_temporal_guard_prevents_flagging_separated_intervals_or_supersession():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t1 = datetime(2026, 2, 1, tzinfo=timezone.utc)
    t2 = datetime(2026, 3, 1, tzinfo=timezone.utc)

    past = _snap(valid_from=t0, valid_until=t1)
    future = _snap(valid_from=t2, valid_until=None)
    note = check_temporal_guard(past, future)
    assert note is not None
    assert "do not overlap" in note.lower()

    b_id = uuid.uuid4()
    superseded = _snap(superseded_by_id=b_id)
    replacement = _snap(source_id=b_id)
    assert check_temporal_guard(superseded, replacement) is not None
