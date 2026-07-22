from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.services.embedding_service import _cosine_similarity, build_document_embedding_text
from app.services.rag_service import (
    RagSearchError,
    RagSearchMatch,
    RagSearchMetrics,
    RagSearchResult,
    search_knowledge_documents,
)


SAMPLE_MATCH = RagSearchMatch(
    document_id=1,
    title="Bedtime routines for toddlers",
    content="Consistent bedtime routines help toddlers transition to sleep.",
    category="child_development",
    subcategory="sleep",
    source_name="ParentPal curated guidance",
    source_url="https://example.com/sleep",
    safety_level="general",
    similarity_score=0.91,
)

SAMPLE_RESULT = RagSearchResult(
    query="How do I handle bedtime?",
    matches=[SAMPLE_MATCH],
    metrics=RagSearchMetrics(
        latency_ms=12,
        top_k=3,
        storage_mode="pgvector",
        match_count=1,
        min_score=0.91,
        max_score=0.91,
    ),
)


def test_cosine_similarity_identical_vectors() -> None:
    vector = [1.0, 0.0, 0.0]
    assert _cosine_similarity(vector, vector) == pytest.approx(1.0)


def test_build_document_embedding_text() -> None:
    class Document:
        title = "Bedtime routines"
        category = "child_development"
        subcategory = "sleep"
        safety_level = "general"
        content = "Keep a calm routine."
        age_min_months = 12
        age_max_months = 36

    text = build_document_embedding_text(Document())  # type: ignore[arg-type]
    assert "Bedtime routines" in text
    assert "child_development/sleep" in text
    assert "Age range: 12-36 months" in text


@patch("app.services.rag_service._search_with_pgvector")
@patch("app.services.rag_service.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("app.services.rag_service.embedding_storage_uses_pgvector", return_value=True)
@patch("app.services.rag_service.detect_embedding_storage", return_value=False)
def test_search_knowledge_documents_uses_pgvector(
    _mock_detect: object,
    _mock_pgvector: object,
    _mock_embed: object,
    mock_search: object,
    db_session,
) -> None:
    mock_search.return_value = [SAMPLE_MATCH]

    result = search_knowledge_documents(
        db_session,
        query="How do I handle bedtime?",
        category="child_development",
        subcategory="sleep",
        safety_level="general",
        top_k=3,
    )

    assert len(result.matches) == 1
    assert result.matches[0].similarity_score == 0.91
    assert result.metrics.match_count == 1
    assert result.metrics.storage_mode == "pgvector"
    mock_search.assert_called_once()


@patch("app.routers.rag.search_knowledge_documents")
def test_rag_search_endpoint(
    mock_search: object,
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    mock_search.return_value = SAMPLE_RESULT

    response = client.post(
        "/api/v1/rag/search",
        json={
            "query": "bedtime routines for toddlers",
            "category": "child_development",
            "subcategory": "sleep",
            "safety_level": "general",
            "top_k": 3,
        },
        headers=auth_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["query"] == SAMPLE_RESULT.query
    assert len(payload["matches"]) == 1
    assert payload["matches"][0]["title"] == SAMPLE_MATCH.title
    assert payload["metrics"]["match_count"] == 1


@patch(
    "app.routers.rag.search_knowledge_documents",
    side_effect=RagSearchError("Unable to generate query embedding"),
)
def test_rag_search_endpoint_service_error(
    _mock_search: object,
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.post(
        "/api/v1/rag/search",
        json={"query": "bedtime help"},
        headers=auth_headers,
    )

    assert response.status_code == 503


def test_rag_search_requires_auth(client: TestClient) -> None:
    response = client.post(
        "/api/v1/rag/search",
        json={"query": "bedtime help"},
    )
    assert response.status_code == 401
