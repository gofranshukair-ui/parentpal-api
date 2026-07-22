import json
import time
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import String, and_, cast, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_guidance_logger
from app.db.types import (
    configure_embedding_storage,
    detect_embedding_storage,
    embedding_storage_uses_pgvector,
)
from app.models.knowledge import KnowledgeDocument, KnowledgeEmbedding
from app.services.embedding_service import (
    EmbeddingServiceError,
    _cosine_similarity,
    generate_embedding,
)
from app.services.openai_service import OpenAIServiceError

logger = get_guidance_logger()

StorageMode = Literal["pgvector", "jsonb"]


@dataclass(frozen=True)
class RagSearchMatch:
    document_id: int
    title: str
    content: str
    category: str
    subcategory: str
    source_name: str
    source_url: str
    safety_level: str
    similarity_score: float
    age_min_months: int | None = None
    age_max_months: int | None = None


@dataclass(frozen=True)
class RagSearchMetrics:
    latency_ms: int
    top_k: int
    storage_mode: StorageMode
    match_count: int
    min_score: float | None
    max_score: float | None


@dataclass(frozen=True)
class RagSearchResult:
    query: str
    matches: list[RagSearchMatch]
    metrics: RagSearchMetrics


class RagSearchError(Exception):
    """Raised when RAG search cannot be completed."""


def search_knowledge_documents(
    db: Session,
    *,
    query: str,
    top_k: int | None = None,
    category: str | None = None,
    subcategory: str | None = None,
    safety_level: str | None = None,
    age_months: int | None = None,
) -> RagSearchResult:
    settings = get_settings()
    limit = top_k or settings.rag_default_top_k
    started = time.perf_counter()
    detect_embedding_storage(db)

    try:
        query_embedding = generate_embedding(query)
    except (EmbeddingServiceError, OpenAIServiceError) as exc:
        raise RagSearchError("Unable to generate query embedding") from exc

    storage_mode: StorageMode = "pgvector" if embedding_storage_uses_pgvector() else "jsonb"

    try:
        if storage_mode == "pgvector":
            try:
                matches = _search_with_pgvector(
                    db,
                    query_embedding=query_embedding,
                    top_k=limit,
                    category=category,
                    subcategory=subcategory,
                    safety_level=safety_level,
                    age_months=age_months,
                )
            except (SQLAlchemyError, TypeError, ValueError) as exc:
                logger.warning(
                    "pgvector search failed; falling back to in-process search: %s",
                    exc,
                )
                configure_embedding_storage(False)
                storage_mode = "jsonb"
                matches = _search_in_process(
                    db,
                    query_embedding=query_embedding,
                    top_k=limit,
                    category=category,
                    subcategory=subcategory,
                    safety_level=safety_level,
                    age_months=age_months,
                )
        else:
            matches = _search_in_process(
                db,
                query_embedding=query_embedding,
                top_k=limit,
                category=category,
                subcategory=subcategory,
                safety_level=safety_level,
                age_months=age_months,
            )
    except (SQLAlchemyError, TypeError, ValueError) as exc:
        raise RagSearchError("Knowledge search failed") from exc

    latency_ms = int((time.perf_counter() - started) * 1000)
    scores = [match.similarity_score for match in matches]

    metrics = RagSearchMetrics(
        latency_ms=latency_ms,
        top_k=limit,
        storage_mode=storage_mode,
        match_count=len(matches),
        min_score=min(scores) if scores else None,
        max_score=max(scores) if scores else None,
    )

    logger.info(
        "RAG search completed query_length=%s top_k=%s category=%s subcategory=%s "
        "safety_level=%s age_months=%s matches=%s storage_mode=%s",
        len(query),
        limit,
        category,
        subcategory,
        safety_level,
        age_months,
        len(matches),
        storage_mode,
    )

    return RagSearchResult(query=query, matches=matches, metrics=metrics)


def _search_with_pgvector(
    db: Session,
    *,
    query_embedding: list[float],
    top_k: int,
    category: str | None,
    subcategory: str | None,
    safety_level: str | None,
    age_months: int | None,
) -> list[RagSearchMatch]:
    distance_expr = KnowledgeEmbedding.vector.cosine_distance(query_embedding)
    similarity_expr = (1 - distance_expr).label("similarity_score")

    stmt = (
        select(KnowledgeDocument, similarity_expr)
        .join(KnowledgeEmbedding, KnowledgeEmbedding.document_id == KnowledgeDocument.id)
        .where(KnowledgeEmbedding.vector.is_not(None))
    )
    stmt = _apply_document_filters(stmt, category, subcategory, safety_level, age_months)
    stmt = stmt.order_by(distance_expr.asc()).limit(top_k)
    rows = db.execute(stmt).all()
    return [_row_to_match(document, float(similarity)) for document, similarity in rows]


def _search_in_process(
    db: Session,
    *,
    query_embedding: list[float],
    top_k: int,
    category: str | None,
    subcategory: str | None,
    safety_level: str | None,
    age_months: int | None,
) -> list[RagSearchMatch]:
    """Score embeddings in Python. Works for both pgvector and JSONB storage."""
    vector_text = cast(KnowledgeEmbedding.vector, String).label("vector_text")
    stmt = (
        select(KnowledgeDocument, vector_text)
        .join(KnowledgeEmbedding, KnowledgeEmbedding.document_id == KnowledgeDocument.id)
        .where(KnowledgeEmbedding.vector.is_not(None))
    )
    stmt = _apply_document_filters(stmt, category, subcategory, safety_level, age_months)

    scored: list[RagSearchMatch] = []
    for document, raw_vector in db.execute(stmt).all():
        vector = _vector_as_list(raw_vector)
        if vector is None:
            continue
        similarity = _cosine_similarity(query_embedding, vector)
        scored.append(_row_to_match(document, similarity))

    scored.sort(key=lambda match: match.similarity_score, reverse=True)
    return scored[:top_k]


def _vector_as_list(vector: Any) -> list[float] | None:
    if vector is None:
        return None
    if isinstance(vector, list):
        return [float(value) for value in vector]
    if isinstance(vector, str):
        text = vector.strip()
        if not text:
            return None
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return None
        if isinstance(parsed, list):
            return [float(value) for value in parsed]
        return None
    if hasattr(vector, "tolist"):
        return [float(value) for value in vector.tolist()]
    return None


def _apply_document_filters(
    stmt,
    category: str | None,
    subcategory: str | None,
    safety_level: str | None,
    age_months: int | None,
):
    if category:
        stmt = stmt.where(KnowledgeDocument.category == category)
    if subcategory:
        stmt = stmt.where(KnowledgeDocument.subcategory == subcategory)
    if safety_level:
        stmt = stmt.where(KnowledgeDocument.safety_level == safety_level)
    if age_months is not None:
        stmt = stmt.where(_age_range_matches(KnowledgeDocument, age_months))
    return stmt


def _age_range_matches(document_model, age_months: int):
    """Match universal docs (no range) or docs whose range includes age_months."""
    return or_(
        and_(
            document_model.age_min_months.is_(None),
            document_model.age_max_months.is_(None),
        ),
        and_(
            document_model.age_min_months.is_not(None),
            document_model.age_max_months.is_not(None),
            document_model.age_min_months <= age_months,
            document_model.age_max_months >= age_months,
        ),
    )


def _row_to_match(document: KnowledgeDocument, similarity_score: float) -> RagSearchMatch:
    return RagSearchMatch(
        document_id=document.id,
        title=document.title,
        content=document.content,
        category=document.category,
        subcategory=document.subcategory,
        source_name=document.source_name,
        source_url=document.source_url,
        safety_level=document.safety_level,
        similarity_score=round(similarity_score, 6),
        age_min_months=document.age_min_months,
        age_max_months=document.age_max_months,
    )


def matches_to_dict(matches: list[RagSearchMatch]) -> list[dict[str, Any]]:
    return [
        {
            "document_id": match.document_id,
            "title": match.title,
            "content": match.content,
            "category": match.category,
            "subcategory": match.subcategory,
            "source_name": match.source_name,
            "source_url": match.source_url,
            "safety_level": match.safety_level,
            "similarity_score": match.similarity_score,
        }
        for match in matches
    ]
