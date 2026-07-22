from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.models.conversation import PARENTPAL_DISCLAIMER
from app.services.rag_service import RagSearchMatch, RagSearchMetrics, RagSearchResult
from app.services.top_of_mind_service import (
    build_top_of_mind_query,
    resolve_stage_label,
)

CHILD_PAYLOAD = {
    "name": "Ava",
    "age_months": 24,
    "preferences": {"language": "en"},
    "development_focus_areas": ["language"],
}

SAMPLE_MATCH = RagSearchMatch(
    document_id=1,
    title="Language milestones at 24 months",
    content="By around 24 months, many toddlers use two-word phrases.",
    category="child_development",
    subcategory="language",
    source_name="ParentPal curated guidance",
    source_url="https://example.com/language-24-months",
    safety_level="general",
    similarity_score=0.82,
)

SAMPLE_RESULT = RagSearchResult(
    query="Top developmental priorities and common parent concerns for a 2 years (24 months) toddler child. Focus areas: language.",
    matches=[SAMPLE_MATCH],
    metrics=RagSearchMetrics(
        latency_ms=45,
        top_k=3,
        storage_mode="jsonb",
        match_count=1,
        min_score=0.82,
        max_score=0.82,
    ),
)


@pytest.fixture
def child_profile(client: TestClient, auth_headers: dict[str, str]) -> dict:
    response = client.post(
        "/api/v1/children",
        json=CHILD_PAYLOAD,
        headers=auth_headers,
    )
    assert response.status_code == 201
    return response.json()


def test_resolve_stage_label() -> None:
    assert resolve_stage_label(6) == "infant"
    assert resolve_stage_label(24) == "toddler"
    assert resolve_stage_label(48) == "preschooler"
    assert resolve_stage_label(72) == "school_age"


def test_build_top_of_mind_query_includes_age_and_stage() -> None:
    class Child:
        age_months = 24
        development_focus_areas = ["language"]

    query = build_top_of_mind_query(Child())  # type: ignore[arg-type]
    assert "2 years (24 months)" in query
    assert "toddler" in query
    assert "language" in query


@patch("app.services.top_of_mind_service.search_knowledge_documents")
def test_top_of_mind_deduplicates_repeated_documents(
    mock_search: object,
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
) -> None:
    duplicate = RagSearchMatch(
        document_id=7,
        title="Language milestones at 24 months",
        content="Duplicate ingest of the same language article.",
        category="child_development",
        subcategory="language",
        source_name="ParentPal curated guidance",
        source_url="https://example.com/language-dup",
        safety_level="general",
        similarity_score=0.80,
    )
    mock_search.return_value = RagSearchResult(
        query="test query",
        matches=[
            SAMPLE_MATCH,
            duplicate,
            RagSearchMatch(
                document_id=2,
                title="Bedtime routines for toddlers",
                content="Consistent bedtime routines help toddlers transition to sleep.",
                category="child_development",
                subcategory="sleep",
                source_name="ParentPal curated guidance",
                source_url="https://example.com/sleep",
                safety_level="general",
                similarity_score=0.75,
            ),
        ],
        metrics=SAMPLE_RESULT.metrics,
    )

    response = client.get(
        f"/api/v1/children/{child_profile['id']}/top-of-mind",
        headers=auth_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["cards"]) == 2
    titles = [card["title"] for card in payload["cards"]]
    assert titles.count("Language milestones at 24 months") == 1


@patch("app.services.top_of_mind_service.search_knowledge_documents")
def test_top_of_mind_success(
    mock_search: object,
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
) -> None:
    mock_search.return_value = SAMPLE_RESULT

    response = client.get(
        f"/api/v1/children/{child_profile['id']}/top-of-mind",
        headers=auth_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["child_id"] == child_profile["id"]
    assert payload["child_name"] == "Ava"
    assert payload["age_stage"]["age_months"] == 24
    assert payload["age_stage"]["stage_label"] == "toddler"
    assert payload["age_filter_applied"] is True
    assert len(payload["cards"]) == 1
    assert payload["cards"][0]["title"] == "Language milestones at 24 months"
    assert payload["message"] is None
    assert payload["disclaimer"] == PARENTPAL_DISCLAIMER
    assert payload["metrics"]["match_count"] == 1

    mock_search.assert_called_once()
    call_kwargs = mock_search.call_args.kwargs
    assert call_kwargs["category"] == "child_development"
    assert call_kwargs["subcategory"] == "language"
    assert call_kwargs["safety_level"] == "general"
    assert call_kwargs["top_k"] >= 3
    assert call_kwargs["age_months"] == 24


def test_top_of_mind_child_not_found(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.get(
        "/api/v1/children/999/top-of-mind",
        headers=auth_headers,
    )
    assert response.status_code == 404


@patch("app.services.top_of_mind_service.search_knowledge_documents")
def test_top_of_mind_empty_matches(
    mock_search: object,
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
) -> None:
    mock_search.return_value = RagSearchResult(
        query="test query",
        matches=[],
        metrics=RagSearchMetrics(
            latency_ms=10,
            top_k=3,
            storage_mode="jsonb",
            match_count=0,
            min_score=None,
            max_score=None,
        ),
    )

    response = client.get(
        f"/api/v1/children/{child_profile['id']}/top-of-mind",
        headers=auth_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["cards"] == []
    assert payload["message"] == "No curated content matched this age stage yet."
