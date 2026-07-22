from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.child import ChildProfile
from app.models.conversation import PARENTPAL_DISCLAIMER
from app.services.rag_service import RagSearchMatch, RagSearchMetrics, RagSearchResult, search_knowledge_documents

KNOWN_FOCUS_SUBCATEGORIES = frozenset({"language", "sleep", "social_emotional"})
SUMMARY_MAX_LENGTH = 300
EMPTY_MESSAGE = "No curated content matched this age stage yet."


@dataclass(frozen=True)
class AgeStage:
    age_months: int
    formatted_age: str
    stage_label: str


@dataclass(frozen=True)
class TopOfMindCard:
    document_id: int
    title: str
    summary: str
    subcategory: str
    source_name: str
    source_url: str
    similarity_score: float
    age_min_months: int | None
    age_max_months: int | None


@dataclass(frozen=True)
class TopOfMindResult:
    child_id: int
    child_name: str
    age_stage: AgeStage
    query: str
    cards: list[TopOfMindCard]
    message: str | None
    disclaimer: str
    metrics: RagSearchMetrics
    age_filter_applied: bool


def format_age(age_months: int) -> str:
    years = age_months // 12
    remaining_months = age_months % 12
    if remaining_months == 0:
        return f"{years} year{'s' if years != 1 else ''} ({age_months} months)"
    return (
        f"{years} year{'s' if years != 1 else ''} "
        f"{remaining_months} month{'s' if remaining_months != 1 else ''} "
        f"({age_months} months)"
    )


def resolve_stage_label(age_months: int) -> str:
    if age_months < 12:
        return "infant"
    if age_months < 36:
        return "toddler"
    if age_months < 60:
        return "preschooler"
    return "school_age"


def build_age_stage(age_months: int) -> AgeStage:
    return AgeStage(
        age_months=age_months,
        formatted_age=format_age(age_months),
        stage_label=resolve_stage_label(age_months),
    )


def build_top_of_mind_query(child: ChildProfile) -> str:
    age_stage = build_age_stage(child.age_months)
    focus_areas = ", ".join(child.development_focus_areas or []) or "general development"
    return (
        "Top developmental priorities and common parent concerns for a "
        f"{age_stage.formatted_age} {age_stage.stage_label} child. "
        f"Focus areas: {focus_areas}."
    )


def _resolve_subcategory_filter(child: ChildProfile) -> str | None:
    focus_areas = child.development_focus_areas or []
    if len(focus_areas) == 1 and focus_areas[0] in KNOWN_FOCUS_SUBCATEGORIES:
        return focus_areas[0]
    return None


def _truncate_summary(content: str) -> str:
    text = content.strip()
    if len(text) <= SUMMARY_MAX_LENGTH:
        return text
    return text[: SUMMARY_MAX_LENGTH - 3].rstrip() + "..."


def _match_to_card(match: RagSearchMatch) -> TopOfMindCard:
    return TopOfMindCard(
        document_id=match.document_id,
        title=match.title,
        summary=_truncate_summary(match.content),
        subcategory=match.subcategory,
        source_name=match.source_name,
        source_url=match.source_url,
        similarity_score=match.similarity_score,
        age_min_months=match.age_min_months,
        age_max_months=match.age_max_months,
    )


def _filter_matches(
    matches: list[RagSearchMatch],
    *,
    min_score: float | None,
) -> list[RagSearchMatch]:
    if min_score is None:
        return matches
    return [match for match in matches if match.similarity_score >= min_score]


def _dedupe_matches(matches: list[RagSearchMatch]) -> list[RagSearchMatch]:
    """Keep the highest-scoring match per title/subcategory pair."""
    best_by_key: dict[tuple[str, str], RagSearchMatch] = {}
    for match in matches:
        key = (match.subcategory, match.title)
        existing = best_by_key.get(key)
        if existing is None or match.similarity_score > existing.similarity_score:
            best_by_key[key] = match
    return sorted(best_by_key.values(), key=lambda item: item.similarity_score, reverse=True)


def get_top_of_mind(db: Session, child: ChildProfile) -> TopOfMindResult:
    settings = get_settings()
    query = build_top_of_mind_query(child)
    age_stage = build_age_stage(child.age_months)
    desired_count = settings.top_of_mind_top_k
    # Fetch extra candidates so duplicates from re-ingested docs do not fill all slots.
    search_top_k = max(desired_count * 10, desired_count)

    search_result: RagSearchResult = search_knowledge_documents(
        db,
        query=query,
        top_k=search_top_k,
        category="child_development",
        subcategory=_resolve_subcategory_filter(child),
        safety_level="general",
        age_months=child.age_months,
    )

    filtered_matches = _filter_matches(
        search_result.matches,
        min_score=settings.top_of_mind_min_score,
    )
    unique_matches = _dedupe_matches(filtered_matches)[:desired_count]
    cards = [_match_to_card(match) for match in unique_matches]
    message = EMPTY_MESSAGE if not cards else None

    return TopOfMindResult(
        child_id=child.id,
        child_name=child.name,
        age_stage=age_stage,
        query=search_result.query,
        cards=cards,
        message=message,
        disclaimer=PARENTPAL_DISCLAIMER,
        metrics=search_result.metrics,
        age_filter_applied=True,
    )
