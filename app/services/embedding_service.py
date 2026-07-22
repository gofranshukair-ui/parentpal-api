import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import get_guidance_logger
from app.db.types import EMBEDDING_DIMENSION, detect_embedding_storage, pgvector_extension_enabled
from app.models.knowledge import KnowledgeDocument, KnowledgeEmbedding
from app.services.openai_service import OpenAIServiceError, get_openai_client

logger = get_guidance_logger()


class EmbeddingServiceError(Exception):
    """Raised when embedding generation or storage fails."""


def build_document_embedding_text(document: KnowledgeDocument) -> str:
    text = (
        f"Title: {document.title}\n"
        f"Category: {document.category}/{document.subcategory}\n"
        f"Safety level: {document.safety_level}\n"
    )
    if document.age_min_months is not None and document.age_max_months is not None:
        text += f"Age range: {document.age_min_months}-{document.age_max_months} months\n"
    text += f"Content: {document.content}"
    return text


def generate_embeddings(
    texts: list[str],
    *,
    settings: Settings | None = None,
) -> list[list[float]]:
    if not texts:
        return []

    settings = settings or get_settings()
    if not settings.openai_api_key:
        raise EmbeddingServiceError("OpenAI API key is not configured")

    client = get_openai_client(settings)
    try:
        response = client.embeddings.create(
            model=settings.openai_embedding_model,
            input=texts,
            dimensions=settings.openai_embedding_dimensions,
        )
    except Exception as exc:
        raise EmbeddingServiceError("OpenAI embedding request failed") from exc

    return [item.embedding for item in response.data]


def generate_embedding(text: str, *, settings: Settings | None = None) -> list[float]:
    embeddings = generate_embeddings([text], settings=settings)
    return embeddings[0]


def upsert_document_embedding(
    db: Session,
    document: KnowledgeDocument,
    vector: list[float],
) -> KnowledgeEmbedding:
    detect_embedding_storage(db)

    if len(vector) != EMBEDDING_DIMENSION:
        raise EmbeddingServiceError(
            f"Expected {EMBEDDING_DIMENSION} dimensions, received {len(vector)}"
        )

    embedding = db.scalar(
        select(KnowledgeEmbedding).where(KnowledgeEmbedding.document_id == document.id)
    )
    if embedding is None:
        embedding = KnowledgeEmbedding(document_id=document.id, vector=vector)
        db.add(embedding)
    else:
        embedding.vector = vector

    db.commit()
    db.refresh(embedding)
    return embedding


def embed_knowledge_documents(
    db: Session,
    *,
    document_ids: list[int] | None = None,
    settings: Settings | None = None,
) -> int:
    detect_embedding_storage(db)

    stmt = select(KnowledgeDocument).order_by(KnowledgeDocument.id.asc())
    if document_ids:
        stmt = stmt.where(KnowledgeDocument.id.in_(document_ids))

    documents = list(db.scalars(stmt).all())
    if not documents:
        return 0

    texts = [build_document_embedding_text(document) for document in documents]
    vectors = generate_embeddings(texts, settings=settings)

    embedded_count = 0
    for document, vector in zip(documents, vectors, strict=True):
        upsert_document_embedding(db, document, vector)
        embedded_count += 1

    logger.info("Generated embeddings for %s knowledge document(s)", embedded_count)
    return embedded_count


def _pgvector_enabled(db: Session) -> bool:
    return pgvector_extension_enabled(db)


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    dot_product = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot_product / (left_norm * right_norm)
