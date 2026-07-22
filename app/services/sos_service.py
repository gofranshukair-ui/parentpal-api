import json
import time
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_guidance_logger
from app.models.child import ChildProfile
from app.models.sos import SOS_DISCLAIMER, SOS_EMERGENCY_PRIORITY_MESSAGE, SosGuidanceRequest
from app.models.user import User
from app.services.child_service import ChildProfileNotFoundError, get_child_profile
from app.services.openai_service import OpenAIServiceError, generate_guidance_completion
from app.services.rag_service import RagSearchError, RagSearchMatch, search_knowledge_documents

logger = get_guidance_logger()

SOS_CATEGORY = "sos"

SOS_SYSTEM_PROMPT = """You are ParentPal SOS assistant.
Summarize ONLY the curated SOS guidance documents provided in the user message.
Do NOT invent medical advice, diagnoses, treatments, or steps that are not supported by the sources.
If the sources do not fully address the situation, state that clearly in the summary.
Respond ONLY with valid JSON using these keys:
- retrieved_guidance_summary (string)
- immediate_steps (array of strings)
- what_not_to_do (array of strings)
- when_to_call_emergency_services (array of strings)
Keep language calm, direct, and action-oriented.
"""


class SosConfigurationError(Exception):
    """Raised when SOS guidance cannot run due to missing configuration."""


class SosRetrievalError(Exception):
    """Raised when SOS knowledge retrieval fails."""


def build_sos_retrieval_query(
    *,
    situation_category: str,
    user_description: str | None,
) -> str:
    category_label = situation_category.replace("_", " ").strip()
    if user_description and user_description.strip():
        return f"{category_label}. {user_description.strip()}"
    return category_label


def _filter_matches_by_subcategory(
    matches: list[RagSearchMatch],
    situation_category: str,
) -> list[RagSearchMatch]:
    subcategory_matches = [
        match for match in matches if match.subcategory == situation_category
    ]
    return subcategory_matches or matches


def _matches_are_confident(
    matches: list[RagSearchMatch],
    *,
    threshold: float,
) -> bool:
    return bool(matches) and matches[0].similarity_score >= threshold


def _format_age(age_months: int) -> str:
    years = age_months // 12
    remaining_months = age_months % 12
    if remaining_months == 0:
        return f"{years} year{'s' if years != 1 else ''} ({age_months} months)"
    return (
        f"{years} year{'s' if years != 1 else ''} "
        f"{remaining_months} month{'s' if remaining_months != 1 else ''} "
        f"({age_months} months)"
    )


def build_sos_summarization_prompt(
    *,
    matches: list[RagSearchMatch],
    situation_category: str,
    user_description: str | None,
    child: ChildProfile | None,
) -> str:
    sources = []
    for index, match in enumerate(matches, start=1):
        sources.append(
            f"Source {index}:\n"
            f"Title: {match.title}\n"
            f"Category: {match.category}/{match.subcategory}\n"
            f"Safety level: {match.safety_level}\n"
            f"Content: {match.content}\n"
            f"Source: {match.source_name} ({match.source_url})"
        )

    child_context = "Child context: not provided"
    if child is not None:
        preferences = json.dumps(child.preferences or {}, sort_keys=True)
        child_context = (
            f"Child name: {child.name}\n"
            f"Child age: {_format_age(child.age_months)}\n"
            f"Preferences: {preferences}"
        )

    description = user_description.strip() if user_description else "Not provided"
    return (
        f"Situation category: {situation_category}\n"
        f"Parent description: {description}\n\n"
        f"{child_context}\n\n"
        "Curated SOS sources:\n"
        f"{chr(10).join(sources)}\n\n"
        "Summarize the sources above without adding new guidance."
    )


def _matches_to_sources(matches: list[RagSearchMatch]) -> list[dict[str, Any]]:
    return [
        {
            "document_id": match.document_id,
            "title": match.title,
            "source_name": match.source_name,
            "source_url": match.source_url,
            "similarity_score": match.similarity_score,
        }
        for match in matches
    ]


def _normalize_sos_payload(raw: dict[str, Any]) -> dict[str, Any]:
    def as_string_list(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    return {
        "retrieved_guidance_summary": str(raw.get("retrieved_guidance_summary", "")).strip(),
        "immediate_steps": as_string_list(raw.get("immediate_steps")),
        "what_not_to_do": as_string_list(raw.get("what_not_to_do")),
        "when_to_call_emergency_services": as_string_list(
            raw.get("when_to_call_emergency_services")
        ),
    }


def build_low_confidence_fallback(
    *,
    matches: list[RagSearchMatch],
) -> dict[str, Any]:
    return {
        "emergency_priority_message": SOS_EMERGENCY_PRIORITY_MESSAGE,
        "retrieved_guidance_summary": (
            "We could not find closely matching curated SOS guidance for this situation. "
            "ParentPal recommends seeking professional help rather than relying on automated guidance."
        ),
        "immediate_steps": [
            "Stay with your child and ensure they are in a safe environment.",
            "Contact your pediatrician, urgent care, or local emergency services if you are unsure what to do.",
        ],
        "what_not_to_do": [
            "Do not rely on ParentPal as a substitute for professional emergency assessment.",
        ],
        "when_to_call_emergency_services": [
            "If the child is in immediate danger, not breathing, unresponsive, seriously injured, or deteriorating quickly.",
            "If you feel the situation is beyond your ability to manage safely at home.",
        ],
        "sources": _matches_to_sources(matches),
        "disclaimer": SOS_DISCLAIMER,
    }


def retrieve_sos_matches(
    db: Session,
    *,
    situation_category: str,
    user_description: str | None,
) -> list[RagSearchMatch]:
    settings = get_settings()
    query = build_sos_retrieval_query(
        situation_category=situation_category,
        user_description=user_description,
    )

    try:
        search_result = search_knowledge_documents(
            db,
            query=query,
            top_k=settings.sos_default_top_k,
            category=SOS_CATEGORY,
        )
    except RagSearchError as exc:
        raise SosRetrievalError("Unable to retrieve SOS guidance") from exc

    return _filter_matches_by_subcategory(search_result.matches, situation_category)


def request_sos_guidance(
    db: Session,
    *,
    user: User,
    situation_category: str,
    user_description: str | None = None,
    child_id: int | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    started = time.perf_counter()

    child: ChildProfile | None = None
    if child_id is not None:
        try:
            child = get_child_profile(db, user.id, child_id)
        except ChildProfileNotFoundError:
            logger.warning(
                "SOS child lookup failed user_id=%s child_id=%s",
                user.id,
                child_id,
            )
            raise

    logger.info(
        "SOS request started user_id=%s child_id=%s situation_category=%s description_length=%s",
        user.id,
        child_id,
        situation_category,
        len(user_description or ""),
    )

    matches = retrieve_sos_matches(
        db,
        situation_category=situation_category,
        user_description=user_description,
    )
    top_confidence = matches[0].similarity_score if matches else None

    if not _matches_are_confident(
        matches,
        threshold=settings.sos_confidence_threshold,
    ):
        guidance_payload = build_low_confidence_fallback(matches=matches)
        latency_ms = int((time.perf_counter() - started) * 1000)
        sos_request = SosGuidanceRequest(
            user_id=user.id,
            child_id=child.id if child else None,
            situation_category=situation_category,
            user_description=user_description,
            response_payload=guidance_payload,
            retrieval_confidence=top_confidence,
            model="fallback",
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            latency_ms=latency_ms,
            estimated_cost_usd=0,
        )
        db.add(sos_request)
        db.commit()
        db.refresh(sos_request)

        logger.info(
            "SOS low-confidence fallback sos_request_id=%s user_id=%s confidence=%s",
            sos_request.id,
            user.id,
            top_confidence,
        )
        return {
            "sos_request_id": sos_request.id,
            **guidance_payload,
            "metrics": {
                "latency_ms": latency_ms,
                "model": "fallback",
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
            },
        }

    if not settings.openai_api_key:
        logger.error("SOS request blocked: OPENAI_API_KEY is not configured")
        raise SosConfigurationError("OpenAI API key is not configured")

    try:
        completion = generate_guidance_completion(
            system_prompt=SOS_SYSTEM_PROMPT,
            user_prompt=build_sos_summarization_prompt(
                matches=matches,
                situation_category=situation_category,
                user_description=user_description,
                child=child,
            ),
        )
    except OpenAIServiceError:
        logger.exception(
            "OpenAI SOS summarization failed user_id=%s child_id=%s",
            user.id,
            child_id,
        )
        raise

    guidance_payload = _normalize_sos_payload(completion["parsed"])
    if not guidance_payload["retrieved_guidance_summary"]:
        raise OpenAIServiceError("OpenAI returned an incomplete SOS response")

    guidance_payload = {
        "emergency_priority_message": SOS_EMERGENCY_PRIORITY_MESSAGE,
        **guidance_payload,
        "sources": _matches_to_sources(matches),
        "disclaimer": SOS_DISCLAIMER,
    }

    sos_request = SosGuidanceRequest(
        user_id=user.id,
        child_id=child.id if child else None,
        situation_category=situation_category,
        user_description=user_description,
        response_payload=guidance_payload,
        retrieval_confidence=top_confidence,
        model=completion["model"],
        prompt_tokens=completion["prompt_tokens"],
        completion_tokens=completion["completion_tokens"],
        total_tokens=completion["total_tokens"],
        latency_ms=completion["latency_ms"],
        estimated_cost_usd=completion["estimated_cost_usd"],
    )
    db.add(sos_request)
    db.commit()
    db.refresh(sos_request)

    logger.info(
        "SOS request completed sos_request_id=%s user_id=%s child_id=%s "
        "confidence=%s latency_ms=%s total_tokens=%s",
        sos_request.id,
        user.id,
        child_id,
        top_confidence,
        completion["latency_ms"],
        completion["total_tokens"],
    )

    return {
        "sos_request_id": sos_request.id,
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
