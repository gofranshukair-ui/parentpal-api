from unittest.mock import patch

import pytest

from app.services.rag_generation_service import generate_rag_answer
from app.services.rag_service import RagSearchMatch, RagSearchMetrics, RagSearchResult

MOCK_MATCH = RagSearchMatch(
    document_id=1,
    title="Bedtime routines",
    content="Use a consistent routine.",
    category="child_development",
    subcategory="sleep",
    source_name="ParentPal",
    source_url="https://example.com/sleep",
    safety_level="general",
    similarity_score=0.88,
)

MOCK_SEARCH_RESULT = RagSearchResult(
    query="bedtime help",
    matches=[MOCK_MATCH],
    metrics=RagSearchMetrics(
        latency_ms=20,
        top_k=5,
        storage_mode="jsonb",
        match_count=1,
        min_score=0.88,
        max_score=0.88,
    ),
)

MOCK_OPENAI = {
    "parsed": {
        "answer_summary": "A consistent bedtime routine helps toddlers settle.",
        "key_points": ["Keep the routine calm", "Repeat nightly"],
        "sources_used": ["Bedtime routines"],
    },
    "model": "gpt-4o",
    "prompt_tokens": 300,
    "completion_tokens": 80,
    "total_tokens": 380,
    "latency_ms": 500,
    "estimated_cost_usd": 0.001,
}


@patch("app.services.rag_generation_service.generate_guidance_completion", return_value=MOCK_OPENAI)
@patch(
    "app.services.rag_generation_service.search_knowledge_documents",
    return_value=MOCK_SEARCH_RESULT,
)
def test_generate_rag_answer_success(
    _mock_search: object,
    _mock_openai: object,
    db_session,
) -> None:
    result = generate_rag_answer(db_session, query="How do I help with bedtime?")
    assert result.low_confidence is False
    assert "bedtime routine" in result.answer_summary.lower()
    assert len(result.key_points) == 2


@patch(
    "app.services.rag_generation_service.search_knowledge_documents",
    return_value=RagSearchResult(
        query="unknown topic",
        matches=[],
        metrics=RagSearchMetrics(
            latency_ms=10,
            top_k=5,
            storage_mode="jsonb",
            match_count=0,
            min_score=None,
            max_score=None,
        ),
    ),
)
def test_generate_rag_answer_low_confidence_fallback(
    _mock_search: object,
    db_session,
) -> None:
    result = generate_rag_answer(db_session, query="unknown topic xyz")
    assert result.low_confidence is True
    assert result.metrics is None
    assert "curated guidance" in result.answer_summary.lower()
