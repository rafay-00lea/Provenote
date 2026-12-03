"""
Pure unit tests for M9 knowledge gap rules (FR-085, FR-086, FR-087) + negative cases.
"""
import uuid
from app.models.decision import DecisionRecord
from app.services.gap_service import (
    evaluate_decision_completeness,
    extract_capitalized_concepts,
    extract_open_questions,
    extract_wiki_links,
)


def test_decision_completeness_detects_missing_and_complete_cases():
    ws_id = uuid.uuid4()
    uid = uuid.uuid4()

    incomplete = DecisionRecord(
        workspace_id=ws_id,
        title="Cache Strategy",
        decision_question="Which cache?",
        selected_outcome="Redis",
        rationale="TBD",
        owner_id=None,
        created_by=uid,
    )
    res_bad = evaluate_decision_completeness(
        incomplete, evidence_count=0, has_review_date=False
    )
    assert res_bad.is_complete is False
    assert res_bad.missing_elements == [
        "missing rationale",
        "missing evidence",
        "missing owner",
        "missing review date",
    ]

    complete = DecisionRecord(
        workspace_id=ws_id,
        title="Cache Strategy",
        decision_question="Which cache?",
        selected_outcome="Redis",
        rationale="Benchmarks proved sub-millisecond reads.",
        owner_id=uid,
        created_by=uid,
    )
    res_ok = evaluate_decision_completeness(
        complete, evidence_count=2, has_review_date=True
    )
    assert res_ok.is_complete is True
    assert res_ok.missing_elements == []


def test_wiki_links_and_concepts_ignore_code_blocks_and_urls():
    content = (
        "See [[Circuit Breaker]] and [[Rate Limiter]].\n"
        "We also discuss Event Sourcing in depth.\n"
        "```python\n"
        "# [[Ignored In Code]] and Secret Code Concept\n"
        "url = 'https://example.com/[[NotALink]]?x=1'\n"
        "```\n"
        "Inline `[[Inline Ignored]]` and https://docs.example.com/Query?param=IgnoredConcept\n"
    )
    links = extract_wiki_links(content)
    assert links == ["Circuit Breaker", "Rate Limiter"]

    concepts = extract_capitalized_concepts(content)
    assert "Event Sourcing" in concepts
    assert "Secret Code Concept" not in concepts


def test_open_questions_rule_and_negative_code_url_ignores():
    content = (
        "Normal architectural statement.\n"
        "- What isolation level should we set for batch billing jobs?\n"
        "Q: How many read replicas do we need under peak load\n"
        "TODO research pgvector vs ivfflat latency\n"
        "https://example.com/search?query=why+is+this+ignored?\n"
        "Inline check `is_ready?` must be ignored.\n"
        "```bash\n"
        "# Is this question inside code fence ignored?\n"
        "Q: Also ignored inside code block\n"
        "```\n"
        "Short?\n"
    )
    qs = extract_open_questions(content)
    assert qs == [
        "What isolation level should we set for batch billing jobs?",
        "How many read replicas do we need under peak load",
        "pgvector vs ivfflat latency",
    ]
