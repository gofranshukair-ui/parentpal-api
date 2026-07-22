from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings

MOCK_OPENAI_RESPONSE = {
    "parsed": {
        "summary": "Bedtime struggles are common at this age.",
        "developmental_context": "At 24 months, children test boundaries while needing predictable routines.",
        "suggested_actions": [
            "Keep a consistent bedtime routine",
            "Use calm, brief responses to protests",
        ],
        "watch_out_for": [
            "Escalating tantrums lasting more than 20 minutes nightly",
        ],
        "when_to_seek_help": [
            "If sleep disruption affects daily functioning for several weeks",
        ],
    },
    "model": "gpt-4o",
    "prompt_tokens": 420,
    "completion_tokens": 180,
    "total_tokens": 600,
    "latency_ms": 850,
    "estimated_cost_usd": 0.00285,
}

CHILD_PAYLOAD = {
    "name": "Ava",
    "age_months": 24,
    "preferences": {"language": "en", "bedtime": "19:30"},
    "development_focus_areas": ["language", "sleep"],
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


def test_ask_guidance_success(
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
) -> None:
    with patch(
        "app.services.guidance_service.generate_guidance_completion",
        return_value=MOCK_OPENAI_RESPONSE,
    ):
        response = client.post(
            "/api/v1/guidance/ask",
            json={
                "child_id": child_profile["id"],
                "question": "How can I help my toddler settle at bedtime?",
            },
            headers=auth_headers,
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"] == MOCK_OPENAI_RESPONSE["parsed"]["summary"]
    assert payload["developmental_context"] == MOCK_OPENAI_RESPONSE["parsed"]["developmental_context"]
    assert len(payload["suggested_actions"]) == 2
    assert "ParentPal does not diagnose" in payload["disclaimer"]
    assert payload["metrics"]["model"] == "gpt-4o"
    assert payload["metrics"]["latency_ms"] == 850
    assert payload["metrics"]["total_tokens"] == 600
    assert payload["conversation_id"] > 0


def test_ask_guidance_persists_conversation(
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
    db_session,
) -> None:
    question = "What activities support language development?"
    with patch(
        "app.services.guidance_service.generate_guidance_completion",
        return_value=MOCK_OPENAI_RESPONSE,
    ):
        response = client.post(
            "/api/v1/guidance/ask",
            json={"child_id": child_profile["id"], "question": question},
            headers=auth_headers,
        )

    assert response.status_code == 200
    conversation_id = response.json()["conversation_id"]

    from app.models.conversation import Conversation

    conversation = db_session.get(Conversation, conversation_id)
    assert conversation is not None
    assert conversation.question == question
    assert conversation.response_payload["summary"] == MOCK_OPENAI_RESPONSE["parsed"]["summary"]
    assert conversation.prompt_tokens == 420


def test_ask_guidance_child_not_found(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    with patch("app.services.guidance_service.generate_guidance_completion"):
        response = client.post(
            "/api/v1/guidance/ask",
            json={"child_id": 999, "question": "How do I handle tantrums?"},
            headers=auth_headers,
        )

    assert response.status_code == 404


def test_ask_guidance_other_users_child_forbidden(
    client: TestClient,
    auth_headers: dict[str, str],
    other_user_headers: dict[str, str],
    child_profile: dict,
) -> None:
    with patch("app.services.guidance_service.generate_guidance_completion"):
        response = client.post(
            "/api/v1/guidance/ask",
            json={
                "child_id": child_profile["id"],
                "question": "How do I handle tantrums?",
            },
            headers=other_user_headers,
        )

    assert response.status_code == 404


def test_ask_guidance_emergency_question_blocked(
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
) -> None:
    with patch("app.services.guidance_service.generate_guidance_completion") as mock_openai:
        response = client.post(
            "/api/v1/guidance/ask",
            json={
                "child_id": child_profile["id"],
                "question": "My child is not breathing, what should I do?",
            },
            headers=auth_headers,
        )

    assert response.status_code == 400
    assert "emergency" in response.json()["detail"].lower()
    mock_openai.assert_not_called()


def test_ask_guidance_requires_auth(client: TestClient, child_profile: dict) -> None:
    response = client.post(
        "/api/v1/guidance/ask",
        json={
            "child_id": child_profile["id"],
            "question": "How do I handle tantrums?",
        },
    )
    assert response.status_code == 401


def test_ask_guidance_missing_openai_key(
    client: TestClient,
    auth_headers: dict[str, str],
    child_profile: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    response = client.post(
        "/api/v1/guidance/ask",
        json={
            "child_id": child_profile["id"],
            "question": "How do I handle tantrums?",
        },
        headers=auth_headers,
    )

    assert response.status_code == 503
