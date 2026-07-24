from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.conversation import PARENTPAL_DISCLAIMER
from app.models.knowledge import (
    CONTENT_TYPE_SKILL_MASTERED,
    CONTENT_TYPE_SKILL_WORKING_ON,
    CONTENT_TYPE_TOP_OF_MIND,
    KnowledgeDocument,
)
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

SAMPLE_ARTICLE_MATCH = RagSearchMatch(
    document_id=10,
    title="Language milestones at 24 months",
    content="By around 24 months, many toddlers use two-word phrases.",
    category="child_development",
    subcategory="language",
    source_name="ParentPal curated guidance",
    source_url="https://example.com/language-24-months",
    safety_level="general",
    similarity_score=0.82,
    age_min_months=18,
    age_max_months=30,
)

SAMPLE_RESULT = RagSearchResult(
    query="Top developmental priorities and common parent concerns for a 2 years (24 months) toddler child. Focus areas: language.",
    matches=[SAMPLE_ARTICLE_MATCH],
    metrics=RagSearchMetrics(
        latency_ms=45,
        top_k=3,
        storage_mode="jsonb",
        match_count=1,
        min_score=0.82,
        max_score=0.82,
    ),
)


def _make_document(
    *,
    title: str,
    content_type: str,
    age_min: int = 18,
    age_max: int = 30,
    subcategory: str = "language",
    document_id: int | None = None,
) -> KnowledgeDocument:
    document = KnowledgeDocument(
        category="child_development",
        subcategory=subcategory,
        title=title,
        content=f"Content for {title}.",
        source_name="ParentPal curated guidance",
        source_url=f"https://example.com/{content_type}/{title.replace(' ', '-').lower()}",
        safety_level="general",
        content_type=content_type,
        age_min_months=age_min,
        age_max_months=age_max,
    )
    if document_id is not None:
        document.id = document_id
    return document


@pytest.fixture
def seeded_milestone_docs(db_session: Session) -> None:
    db_session.add_all(
        [
            _make_document(
                title="Uses two-word phrases",
                content_type=CONTENT_TYPE_SKILL_MASTERED,
            ),
            _make_document(
                title="Points to familiar objects",
                content_type=CONTENT_TYPE_SKILL_MASTERED,
                subcategory="language",
            ),
            _make_document(
                title="Uses three- to four-word sentences",
                content_type=CONTENT_TYPE_SKILL_WORKING_ON,
            ),
            _make_document(
                title="Preschool mastered skill",
                content_type=CONTENT_TYPE_SKILL_MASTERED,
                age_min=54,
                age_max=66,
            ),
        ]
    )
    db_session.commit()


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
def test_top_of_mind_returns_three_sections(
    mock_search: object,
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
    seeded_milestone_docs: None,
) -> None:
    mock_search.return_value = SAMPLE_RESULT

    response = client.get(
        f"/api/v1/children/{child_profile['id']}/top-of-mind",
        headers=auth_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["mastered_skills"]) == 2
    assert len(payload["working_on_skills"]) == 1
    assert len(payload["articles"]) == 1
    assert payload["mastered_skills"][0]["domain"] == "language"
    assert payload["articles"][0]["title"] == "Language milestones at 24 months"
    assert payload["message"] is None

    mock_search.assert_called_once()
    call_kwargs = mock_search.call_args.kwargs
    assert call_kwargs["category"] == "child_development"
    assert call_kwargs["subcategory"] == "language"
    assert call_kwargs["safety_level"] == "general"
    assert call_kwargs["content_type"] == CONTENT_TYPE_TOP_OF_MIND
    assert call_kwargs["age_months"] == 24


@patch("app.services.top_of_mind_service.search_knowledge_documents")
def test_top_of_mind_deduplicates_article_documents(
    mock_search: object,
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
    seeded_milestone_docs: None,
) -> None:
    duplicate = RagSearchMatch(
        document_id=11,
        title="Language milestones at 24 months",
        content="Duplicate ingest of the same language article.",
        category="child_development",
        subcategory="language",
        source_name="ParentPal curated guidance",
        source_url="https://example.com/language-dup",
        safety_level="general",
        similarity_score=0.80,
        age_min_months=18,
        age_max_months=30,
    )
    mock_search.return_value = RagSearchResult(
        query="test query",
        matches=[
            SAMPLE_ARTICLE_MATCH,
            duplicate,
            RagSearchMatch(
                document_id=12,
                title="Bedtime routines for toddlers",
                content="Consistent bedtime routines help toddlers transition to sleep.",
                category="child_development",
                subcategory="sleep",
                source_name="ParentPal curated guidance",
                source_url="https://example.com/sleep",
                safety_level="general",
                similarity_score=0.75,
                age_min_months=12,
                age_max_months=36,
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
    assert len(payload["articles"]) == 2
    titles = [card["title"] for card in payload["articles"]]
    assert titles.count("Language milestones at 24 months") == 1


@patch("app.services.top_of_mind_service.search_knowledge_documents")
def test_top_of_mind_success(
    mock_search: object,
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
    seeded_milestone_docs: None,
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
    assert payload["disclaimer"] == PARENTPAL_DISCLAIMER
    assert payload["metrics"]["match_count"] == 1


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
def test_top_of_mind_empty_sections(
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
    assert payload["mastered_skills"] == []
    assert payload["working_on_skills"] == []
    assert payload["articles"] == []
    assert payload["message"] == "No curated content matched this age stage yet."
