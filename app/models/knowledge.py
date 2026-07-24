from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

CONTENT_TYPE_SKILL_MASTERED = "skill_mastered"
CONTENT_TYPE_SKILL_WORKING_ON = "skill_working_on"
CONTENT_TYPE_TOP_OF_MIND = "top_of_mind"

KNOWLEDGE_CONTENT_TYPES = frozenset(
    {
        CONTENT_TYPE_SKILL_MASTERED,
        CONTENT_TYPE_SKILL_WORKING_ON,
        CONTENT_TYPE_TOP_OF_MIND,
    }
)
from app.db.types import EMBEDDING_DIMENSION, EmbeddingVector


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(100), index=True)
    subcategory: Mapped[str] = mapped_column(String(100), index=True)
    title: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    source_name: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str] = mapped_column(String(2048))
    safety_level: Mapped[str] = mapped_column(String(50), index=True)
    content_type: Mapped[str] = mapped_column(
        String(50),
        index=True,
        default=CONTENT_TYPE_TOP_OF_MIND,
        server_default=CONTENT_TYPE_TOP_OF_MIND,
    )
    age_min_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    age_max_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    embeddings: Mapped[list["KnowledgeEmbedding"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
    )


class KnowledgeEmbedding(Base):
    __tablename__ = "knowledge_embeddings"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        index=True,
    )
    vector: Mapped[list[float] | None] = mapped_column(
        EmbeddingVector(EMBEDDING_DIMENSION),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="embeddings")
