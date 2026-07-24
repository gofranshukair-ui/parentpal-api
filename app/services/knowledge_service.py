import json
from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.types import detect_embedding_storage, embedding_storage_uses_pgvector
from app.models.knowledge import KnowledgeDocument, KnowledgeEmbedding
from app.schemas.knowledge import KnowledgeDocumentIngestRecord
from app.services.embedding_service import EmbeddingServiceError, embed_knowledge_documents


class KnowledgeDocumentNotFoundError(Exception):
    """Raised when a knowledge document cannot be found."""


class KnowledgeIngestError(Exception):
    """Raised when knowledge ingestion fails validation."""


@dataclass(frozen=True)
class KnowledgeStats:
    total_documents: int
    documents_with_embeddings: int
    documents_missing_embeddings: int
    storage_mode: Literal["pgvector", "jsonb"]


@dataclass(frozen=True)
class KnowledgeDocumentListItem:
    id: int
    category: str
    subcategory: str
    title: str
    safety_level: str
    source_name: str
    has_embedding: bool
    age_min_months: int | None
    age_max_months: int | None
    content_type: str


@dataclass(frozen=True)
class KnowledgeDocumentListResult:
    items: list[KnowledgeDocumentListItem]
    total: int
    limit: int
    offset: int


def get_knowledge_stats(db: Session) -> KnowledgeStats:
    detect_embedding_storage(db)
    total_documents = db.scalar(select(func.count()).select_from(KnowledgeDocument)) or 0
    documents_with_embeddings = (
        db.scalar(
            select(func.count(func.distinct(KnowledgeEmbedding.document_id))).where(
                KnowledgeEmbedding.vector.is_not(None)
            )
        )
        or 0
    )
    storage_mode: Literal["pgvector", "jsonb"] = (
        "pgvector" if embedding_storage_uses_pgvector() else "jsonb"
    )
    return KnowledgeStats(
        total_documents=total_documents,
        documents_with_embeddings=documents_with_embeddings,
        documents_missing_embeddings=total_documents - documents_with_embeddings,
        storage_mode=storage_mode,
    )


def list_documents(
    db: Session,
    *,
    category: str | None = None,
    subcategory: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> KnowledgeDocumentListResult:
    stmt = select(KnowledgeDocument).order_by(KnowledgeDocument.id.desc())
    count_stmt = select(func.count()).select_from(KnowledgeDocument)

    if category:
        stmt = stmt.where(KnowledgeDocument.category == category)
        count_stmt = count_stmt.where(KnowledgeDocument.category == category)
    if subcategory:
        stmt = stmt.where(KnowledgeDocument.subcategory == subcategory)
        count_stmt = count_stmt.where(KnowledgeDocument.subcategory == subcategory)

    total = db.scalar(count_stmt) or 0
    documents = list(db.scalars(stmt.offset(offset).limit(limit)).all())

    embedded_ids = set(
        db.scalars(
            select(KnowledgeEmbedding.document_id).where(
                KnowledgeEmbedding.document_id.in_([doc.id for doc in documents]),
                KnowledgeEmbedding.vector.is_not(None),
            )
        ).all()
    ) if documents else set()

    items = [
        KnowledgeDocumentListItem(
            id=document.id,
            category=document.category,
            subcategory=document.subcategory,
            title=document.title,
            safety_level=document.safety_level,
            source_name=document.source_name,
            has_embedding=document.id in embedded_ids,
            age_min_months=document.age_min_months,
            age_max_months=document.age_max_months,
            content_type=document.content_type,
        )
        for document in documents
    ]

    return KnowledgeDocumentListResult(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


def create_document(db: Session, record: KnowledgeDocumentIngestRecord) -> KnowledgeDocument:
    document = KnowledgeDocument(
        category=record.category,
        subcategory=record.subcategory,
        title=record.title,
        content=record.content,
        source_name=record.source_name,
        source_url=str(record.source_url),
        safety_level=record.safety_level,
        content_type=record.content_type,
        age_min_months=record.age_min_months,
        age_max_months=record.age_max_months,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def delete_document(db: Session, document_id: int) -> None:
    document = db.get(KnowledgeDocument, document_id)
    if document is None:
        raise KnowledgeDocumentNotFoundError
    db.delete(document)
    db.commit()


def _validate_jsonl_record(raw: dict, *, line_number: int) -> KnowledgeDocumentIngestRecord:
    required = (
        "category",
        "subcategory",
        "title",
        "content",
        "source_name",
        "source_url",
        "safety_level",
    )
    missing = [field for field in required if field not in raw]
    if missing:
        raise KnowledgeIngestError(f"Line {line_number}: missing fields: {', '.join(missing)}")
    try:
        return KnowledgeDocumentIngestRecord.model_validate(raw)
    except ValidationError as exc:
        raise KnowledgeIngestError(f"Line {line_number}: {exc}") from exc


def ingest_jsonl_content(db: Session, content: str) -> int:
    inserted = 0
    for line_number, line in enumerate(content.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise KnowledgeIngestError(f"Line {line_number}: invalid JSON") from exc
        if not isinstance(payload, dict):
            raise KnowledgeIngestError(f"Line {line_number}: expected JSON object")
        record = _validate_jsonl_record(payload, line_number=line_number)
        create_document(db, record)
        inserted += 1
    return inserted


def embed_documents(db: Session, document_ids: list[int] | None = None) -> int:
    try:
        return embed_knowledge_documents(db, document_ids=document_ids)
    except EmbeddingServiceError as exc:
        raise KnowledgeIngestError(str(exc)) from exc
