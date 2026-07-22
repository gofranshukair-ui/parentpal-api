from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.models.sos import SOS_EMERGENCY_PRIORITY_MESSAGE
from app.services.rag_service import RagSearchMatch, RagSearchMetrics, RagSearchResult
from app.services.sos_service import (
    build_low_confidence_fallback,
    build_sos_retrieval_query,
    retrieve_sos_matches,
)


MOCK_SOS_MATCH = RagSearchMatch(
    document_id=10,
    title="Aggressive hitting during playdates",
    content=(
        "Intervene immediately to keep all children safe. Separate gently, state the "
        "boundary clearly, and redirect to a calming activity."
    ),
    category="sos",
    subcategory="behavior",
    source_name="ParentPal SOS library",
    source_url="https://example.com/sos/hitting-playdates",
    safety_level="sensitive",
    similarity_score=0.88,
)

LOW_CONFIDENCE_MATCH = RagSearchMatch(
    document_id=11,
    title="Unrelated guidance",
    content="Some unrelated content.",
    category="sos",
    subcategory="sleep",
    source_name="ParentPal SOS library",
    source_url="https://example.com/sos/other",
    safety_level="sensitive",
    similarity_score=0.31,
)

MOCK_OPENAI_SOS_RESPONSE = {
    "parsed": {
        "retrieved_guidance_summary": (
            "Intervene immediately to keep children safe during hitting incidents."
        ),
        "immediate_steps": [
            "Separate the children gently",
            "State the boundary clearly",
        ],
        "what_not_to_do": [
            "Do not ignore aggressive behavior during playdates",
        ],
        "when_to_call_emergency_services": [
            "If a child is seriously injured",
        ],
    },
    "model": "gpt-4o",
    "prompt_tokens": 500,
    "completion_tokens": 120,
    "total_tokens": 620,
    "latency_ms": 900,
    "estimated_cost_usd": 0.0024,
}

CHILD_PAYLOAD = {
    "name": "Ava",
    "age_months": 30,
    "preferences": {"language": "en"},
    "development_focus_areas": ["social_emotional"],
}


@pytest.fixture(autouse=True)
def configure_openai_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    get_settings.cache_clear()


@pytest.fixture
def child_profile(client: TestClient, auth_headers: dict[str, str]) -> dict:
    response = client.post(
        "/api/v1/children",
        json=CHILD_PAYLOAD,
        headers=auth_headers,
    )
    assert response.status_code == 201
    return response.json()


def test_build_sos_retrieval_query_with_description() -> None:
    query = build_sos_retrieval_query(
        situation_category="behavior",
        user_description="My child hit another kid at a playdate",
    )
    assert "behavior" in query.lower()
    assert "playdate" in query.lower()


def test_build_low_confidence_fallback_includes_emergency_message() -> None:
    payload = build_low_confidence_fallback(matches=[LOW_CONFIDENCE_MATCH])
    assert payload["emergency_priority_message"] == SOS_EMERGENCY_PRIORITY_MESSAGE
    assert "professional help" in payload["retrieved_guidance_summary"].lower()
    assert len(payload["immediate_steps"]) >= 1


@patch("app.services.sos_service.search_knowledge_documents")
def test_retrieve_sos_matches_filters_to_sos_category(
    mock_search: object,
    db_session,
) -> None:
    mock_search.return_value = RagSearchResult(
        query="behavior",
        matches=[MOCK_SOS_MATCH],
        metrics=RagSearchMetrics(
            latency_ms=5,
            top_k=3,
            storage_mode="jsonb",
            match_count=1,
            min_score=0.88,
            max_score=0.88,
        ),
    )

    matches = retrieve_sos_matches(
        db_session,
        situation_category="behavior",
        user_description="Hitting during playdate",
    )

    assert len(matches) == 1
    assert matches[0].category == "sos"
    mock_search.assert_called_once()
    assert mock_search.call_args.kwargs["category"] == "sos"


@patch("app.services.sos_service.generate_guidance_completion", return_value=MOCK_OPENAI_SOS_RESPONSE)
@patch("app.services.sos_service.retrieve_sos_matches", return_value=[MOCK_SOS_MATCH])
def test_sos_guidance_success(
    _mock_retrieve: object,
    _mock_openai: object,
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
) -> None:
    response = client.post(
        "/api/v1/sos",
        json={
            "child_id": child_profile["id"],
            "situation_category": "behavior",
            "user_description": "My child hit another kid at a playdate",
        },
        headers=auth_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["emergency_priority_message"] == SOS_EMERGENCY_PRIORITY_MESSAGE
    assert "hitting" in payload["retrieved_guidance_summary"].lower()
    assert len(payload["immediate_steps"]) >= 1
    assert len(payload["what_not_to_do"]) >= 1
    assert len(payload["when_to_call_emergency_services"]) >= 1
    assert len(payload["sources"]) == 1
    assert payload["sources"][0]["title"] == MOCK_SOS_MATCH.title
    assert "ParentPal SOS guidance" in payload["disclaimer"]
    assert payload["metrics"]["model"] == "gpt-4o"
    assert payload["sos_request_id"] > 0


@patch("app.services.sos_service.retrieve_sos_matches", return_value=[LOW_CONFIDENCE_MATCH])
def test_sos_low_confidence_returns_fallback(
    _mock_retrieve: object,
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    with patch("app.services.sos_service.generate_guidance_completion") as mock_openai:
        response = client.post(
            "/api/v1/sos",
            json={
                "situation_category": "behavior",
                "user_description": "Unclear situation",
            },
            headers=auth_headers,
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["metrics"]["model"] == "fallback"
    assert "professional help" in payload["retrieved_guidance_summary"].lower()
    assert payload["emergency_priority_message"] == SOS_EMERGENCY_PRIORITY_MESSAGE
    mock_openai.assert_not_called()


@patch("app.services.sos_service.generate_guidance_completion", return_value=MOCK_OPENAI_SOS_RESPONSE)
@patch("app.services.sos_service.retrieve_sos_matches", return_value=[MOCK_SOS_MATCH])
def test_sos_persists_request(
    _mock_retrieve: object,
    _mock_openai: object,
    client: TestClient,
    auth_headers: dict[str, str],
    db_session,
) -> None:
    response = client.post(
        "/api/v1/sos",
        json={
            "situation_category": "behavior",
            "user_description": "Hitting at a playdate",
        },
        headers=auth_headers,
    )

    assert response.status_code == 200
    sos_request_id = response.json()["sos_request_id"]

    from app.models.sos import SosGuidanceRequest

    sos_request = db_session.get(SosGuidanceRequest, sos_request_id)
    assert sos_request is not None
    assert sos_request.situation_category == "behavior"
    assert sos_request.response_payload["emergency_priority_message"] == SOS_EMERGENCY_PRIORITY_MESSAGE


@patch("app.services.sos_service.generate_guidance_completion", return_value=MOCK_OPENAI_SOS_RESPONSE)
@patch("app.services.sos_service.retrieve_sos_matches", return_value=[MOCK_SOS_MATCH])
def test_sos_child_not_found(
    _mock_retrieve: object,
    _mock_openai: object,
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.post(
        "/api/v1/sos",
        json={
            "child_id": 999,
            "situation_category": "behavior",
        },
        headers=auth_headers,
    )

    assert response.status_code == 404


@patch("app.services.sos_service.generate_guidance_completion", return_value=MOCK_OPENAI_SOS_RESPONSE)
@patch("app.services.sos_service.retrieve_sos_matches", return_value=[MOCK_SOS_MATCH])
def test_sos_other_users_child_forbidden(
    _mock_retrieve: object,
    _mock_openai: object,
    client: TestClient,
    auth_headers: dict[str, str],
    other_user_headers: dict[str, str],
    child_profile: dict,
) -> None:
    response = client.post(
        "/api/v1/sos",
        json={
            "child_id": child_profile["id"],
            "situation_category": "behavior",
        },
        headers=other_user_headers,
    )

    assert response.status_code == 404


def test_sos_requires_auth(client: TestClient) -> None:
    response = client.post(
        "/api/v1/sos",
        json={"situation_category": "behavior"},
    )
    assert response.status_code == 401


@patch("app.services.sos_service.retrieve_sos_matches", return_value=[MOCK_SOS_MATCH])
def test_sos_missing_openai_key(
    _mock_retrieve: object,
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()

    response = client.post(
        "/api/v1/sos",
        json={
            "situation_category": "behavior",
            "user_description": "Hitting at a playdate",
        },
        headers=auth_headers,
    )

    assert response.status_code == 503
