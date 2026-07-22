from __future__ import annotations

from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import TypeDecorator, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

EMBEDDING_DIMENSION = 1536

_pgvector_storage: bool | None = None


def configure_embedding_storage(use_pgvector: bool) -> None:
    global _pgvector_storage
    _pgvector_storage = use_pgvector


def embedding_storage_uses_pgvector() -> bool:
    return _pgvector_storage is True


def pgvector_extension_enabled(db: Session) -> bool:
    bind = db.get_bind()
    if bind.dialect.name != "postgresql":
        return False
    result = db.execute(
        text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
    ).fetchone()
    return result is not None


def detect_embedding_storage(db: Session) -> bool:
    """Detect whether knowledge_embeddings.vector uses native pgvector storage."""
    bind = db.get_bind()
    if bind.dialect.name != "postgresql":
        configure_embedding_storage(False)
        return False

    if not pgvector_extension_enabled(db):
        configure_embedding_storage(False)
        return False

    column_type = db.execute(
        text(
            """
            SELECT udt_name
            FROM information_schema.columns
            WHERE table_name = 'knowledge_embeddings'
              AND column_name = 'vector'
            """
        )
    ).scalar()

    use_pgvector = column_type == "vector"
    configure_embedding_storage(use_pgvector)
    return use_pgvector


class EmbeddingVector(TypeDecorator):
    """Store embeddings as pgvector when available, otherwise JSONB."""

    impl = JSONB
    cache_ok = True

    def __init__(self, dimensions: int = EMBEDDING_DIMENSION):
        self.dimensions = dimensions
        super().__init__()

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql" and embedding_storage_uses_pgvector():
            return dialect.type_descriptor(Vector(self.dimensions))
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSONB())

    def process_bind_param(self, value: list[float] | None, dialect) -> Any:
        if value is None:
            return None
        return [float(item) for item in value]

    def process_result_value(self, value: Any, dialect) -> list[float] | None:
        if value is None:
            return None
        if isinstance(value, list):
            return [float(item) for item in value]
        if hasattr(value, "tolist"):
            return [float(item) for item in value.tolist()]
        return [float(item) for item in value]
