import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_guidance_logger
from app.models.child import ChildProfile
from app.models.conversation import Conversation, PARENTPAL_DISCLAIMER
from app.models.user import User
from app.services.child_service import ChildProfileNotFoundError, get_child_profile
from app.services.guidance_safety import SafetyViolationError, validate_guidance_question
from app.services.openai_service import OpenAIServiceError, generate_guidance_completion

logger = get_guidance_logger()

SYSTEM_PROMPT = """You are ParentPal, a supportive AI parenting assistant.
Provide practical, age-appropriate guidance based on child development science.
Do not diagnose medical conditions, prescribe medication, or provide emergency instructions.
Respond ONLY with valid JSON using these keys:
- summary (string)
- developmental_context (string)
- suggested_actions (array of strings)
- watch_out_for (array of strings)
- when_to_seek_help (array of strings)
Keep tone warm, clear, and non-alarmist unless safety concerns require escalation language.
"""


class GuidanceConfigurationError(Exception):
    """Raised when guidance cannot run due to missing configuration."""


def _format_age(age_months: int) -> str:
    years = age_months // 12
    remaining_months = age_months % 12
    if remaining_months == 0:
        return f"{years} year{'s' if years != 1 else ''} ({age_months} months)"
    return f"{years} year{'s' if years != 1 else ''} {remaining_months} month{'s' if remaining_months != 1 else ''} ({age_months} months)"


def build_guidance_prompt(child: ChildProfile, question: str) -> str:
    preferences = json.dumps(child.preferences or {}, sort_keys=True)
    focus_areas = ", ".join(child.development_focus_areas or []) or "none specified"
    return (
        f"Child name: {child.name}\n"
        f"Child age: {_format_age(child.age_months)}\n"
        f"Preferences: {preferences}\n"
        f"Development focus areas: {focus_areas}\n\n"
        f"Parent question:\n{question.strip()}"
    )


def _normalize_guidance_payload(raw: dict[str, Any]) -> dict[str, Any]:
    def as_string_list(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    return {
        "summary": str(raw.get("summary", "")).strip(),
        "developmental_context": str(raw.get("developmental_context", "")).strip(),
        "suggested_actions": as_string_list(raw.get("suggested_actions")),
        "watch_out_for": as_string_list(raw.get("watch_out_for")),
        "when_to_seek_help": as_string_list(raw.get("when_to_seek_help")),
        "disclaimer": PARENTPAL_DISCLAIMER,
    }


def ask_guidance(
    db: Session,
    *,
    user: User,
    child_id: int,
    question: str,
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.openai_api_key:
        logger.error("Guidance request blocked: OPENAI_API_KEY is not configured")
        raise GuidanceConfigurationError("OpenAI API key is not configured")

    validate_guidance_question(question)

    try:
        child = get_child_profile(db, user.id, child_id)
    except ChildProfileNotFoundError as exc:
        logger.warning(
            "Guidance child lookup failed user_id=%s child_id=%s",
            user.id,
            child_id,
        )
        raise

    logger.info(
        "Guidance request started user_id=%s child_id=%s question_length=%s",
        user.id,
        child_id,
        len(question),
    )

    try:
        completion = generate_guidance_completion(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=build_guidance_prompt(child, question),
        )
    except OpenAIServiceError:
        logger.exception(
            "OpenAI guidance call failed user_id=%s child_id=%s",
            user.id,
            child_id,
        )
        raise

    guidance_payload = _normalize_guidance_payload(completion["parsed"])
    if not guidance_payload["summary"]:
        raise OpenAIServiceError("OpenAI returned an incomplete guidance response")

    conversation = Conversation(
        user_id=user.id,
        child_id=child.id,
        question=question.strip(),
        response_payload=guidance_payload,
        model=completion["model"],
        prompt_tokens=completion["prompt_tokens"],
        completion_tokens=completion["completion_tokens"],
        total_tokens=completion["total_tokens"],
        latency_ms=completion["latency_ms"],
        estimated_cost_usd=completion["estimated_cost_usd"],
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    logger.info(
        "Guidance request completed conversation_id=%s user_id=%s child_id=%s "
        "latency_ms=%s total_tokens=%s estimated_cost_usd=%s",
        conversation.id,
        user.id,
        child_id,
        completion["latency_ms"],
        completion["total_tokens"],
        completion["estimated_cost_usd"],
    )

    return {
        "conversation_id": conversation.id,
        **guidance_payload,
        "metrics": {
            "latency_ms": completion["latency_ms"],
            "model": completion["model"],
            "prompt_tokens": completion["prompt_tokens"],
            "completion_tokens": completion["completion_tokens"],
            "total_tokens": completion["total_tokens"],
            "estimated_cost_usd": completion["estimated_cost_usd"],
        },
    }
