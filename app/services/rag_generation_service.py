from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_guidance_logger
from app.models.conversation import PARENTPAL_DISCLAIMER
from app.services.openai_service import OpenAIServiceError, generate_guidance_completion
from app.services.rag_service import RagSearchError, RagSearchMatch, RagSearchMetrics, search_knowledge_documents

logger = get_guidance_logger()

RAG_ANSWER_SYSTEM_PROMPT = """You are ParentPal knowledge assistant.
Answer ONLY using the curated knowledge documents provided in the user message.
Do NOT invent medical advice, diagnoses, or facts not supported by the sources.
If the sources do not fully address the question, state that clearly.
Respond ONLY with valid JSON using these keys:
- answer_summary (string)
- key_points (array of strings)
- sources_used (array of strings — titles of sources you relied on)
Keep language warm, clear, and practical for parents.
"""


@dataclass(frozen=True)
class RagAnswerMetrics:
    retrieval: RagSearchMetrics
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    generation_latency_ms: int
    estimated_cost_usd: float


@dataclass(frozen=True)
class RagAnswerResult:
    query: str
    answer_summary: str
    key_points: list[str]
    sources_used: list[str]
    matches: list[RagSearchMatch]
    low_confidence: bool
    disclaimer: str
    metrics: RagAnswerMetrics | None


class RagGenerationError(Exception):
    """Raised when RAG answer generation cannot be completed."""


class RagGenerationConfigurationError(Exception):
    """Raised when RAG generation is not configured."""


def build_rag_answer_prompt(*, query: str, matches: list[RagSearchMatch]) -> str:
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
    return (
        f"Parent question:\n{query.strip()}\n\n"
        "Curated knowledge sources:\n"
        f"{chr(10).join(sources)}\n\n"
        "Answer using only the sources above."
    )


def _normalize_answer_payload(raw: dict[str, Any]) -> dict[str, Any]:
    def as_string_list(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    return {
        "answer_summary": str(raw.get("answer_summary", "")).strip(),
        "key_points": as_string_list(raw.get("key_points")),
        "sources_used": as_string_list(raw.get("sources_used")),
    }


def generate_rag_answer(
    db: Session,
    *,
    query: str,
    top_k: int | None = None,
    category: str | None = None,
    subcategory: str | None = None,
    safety_level: str | None = None,
    age_months: int | None = None,
) -> RagAnswerResult:
    settings = get_settings()

    try:
        search_result = search_knowledge_documents(
            db,
            query=query,
            top_k=top_k,
            category=category,
            subcategory=subcategory,
            safety_level=safety_level,
            age_months=age_months,
        )
    except RagSearchError as exc:
        raise RagGenerationError("Unable to retrieve knowledge for answer") from exc

    matches = search_result.matches
    top_score = matches[0].similarity_score if matches else None
    low_confidence = (
        not matches
        or top_score is None
        or top_score < settings.rag_answer_confidence_threshold
    )

    if low_confidence or not settings.rag_generation_enabled:
        return RagAnswerResult(
            query=query,
            answer_summary=(
                "No closely matching curated guidance was found for this question. "
                "Please consult a qualified professional for personalized advice."
            ),
            key_points=[
                "ParentPal answers are limited to curated knowledge base content.",
                "Consider rephrasing your question or browsing related topics.",
            ],
            sources_used=[],
            matches=matches,
            low_confidence=True,
            disclaimer=PARENTPAL_DISCLAIMER,
            metrics=None,
        )

    if not settings.openai_api_key:
        raise RagGenerationConfigurationError("OpenAI API key is not configured")

    try:
        completion = generate_guidance_completion(
            system_prompt=RAG_ANSWER_SYSTEM_PROMPT,
            user_prompt=build_rag_answer_prompt(query=query, matches=matches),
        )
    except OpenAIServiceError as exc:
        raise RagGenerationError("Unable to generate RAG answer") from exc

    payload = _normalize_answer_payload(completion["parsed"])
    if not payload["answer_summary"]:
        raise RagGenerationError("OpenAI returned an incomplete RAG answer")

    metrics = RagAnswerMetrics(
        retrieval=search_result.metrics,
        model=completion["model"],
        prompt_tokens=completion["prompt_tokens"],
        completion_tokens=completion["completion_tokens"],
        total_tokens=completion["total_tokens"],
        generation_latency_ms=completion["latency_ms"],
        estimated_cost_usd=completion["estimated_cost_usd"],
    )

    logger.info(
        "RAG answer generated query_length=%s matches=%s top_score=%s tokens=%s",
        len(query),
        len(matches),
        top_score,
        completion["total_tokens"],
    )

    return RagAnswerResult(
        query=query,
        answer_summary=payload["answer_summary"],
        key_points=payload["key_points"],
        sources_used=payload["sources_used"],
        matches=matches,
        low_confidence=False,
        disclaimer=PARENTPAL_DISCLAIMER,
        metrics=metrics,
    )
