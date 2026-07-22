"""Add knowledge base tables (JSONB vector placeholder until pgvector is available)."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "004_knowledge_base"
down_revision: Union[str, None] = "003_conversations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    extension_available = bind.execute(
        sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
    ).fetchone()

    if extension_available:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("subcategory", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_name", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=False),
        sa.Column("safety_level", sa.String(length=50), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_knowledge_documents_category"),
        "knowledge_documents",
        ["category"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_documents_subcategory"),
        "knowledge_documents",
        ["subcategory"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_documents_safety_level"),
        "knowledge_documents",
        ["safety_level"],
        unique=False,
    )

    vector_column: sa.Column = sa.Column("vector", JSONB(), nullable=True)
    if extension_available:
        op.execute(
            sa.text(
                """
                CREATE TABLE knowledge_embeddings (
                    id SERIAL PRIMARY KEY,
                    document_id INTEGER NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
                    vector vector(1536),
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
        )
    else:
        op.create_table(
            "knowledge_embeddings",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("document_id", sa.Integer(), nullable=False),
            vector_column,
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["document_id"],
                ["knowledge_documents.id"],
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id"),
        )

    op.create_index(
        op.f("ix_knowledge_embeddings_document_id"),
        "knowledge_embeddings",
        ["document_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_knowledge_embeddings_document_id"),
        table_name="knowledge_embeddings",
    )
    op.drop_table("knowledge_embeddings")
    op.drop_index(
        op.f("ix_knowledge_documents_safety_level"),
        table_name="knowledge_documents",
    )
    op.drop_index(
        op.f("ix_knowledge_documents_subcategory"),
        table_name="knowledge_documents",
    )
    op.drop_index(
        op.f("ix_knowledge_documents_category"),
        table_name="knowledge_documents",
    )
    op.drop_table("knowledge_documents")
