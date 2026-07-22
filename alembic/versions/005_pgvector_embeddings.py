"""Enable pgvector embeddings and cosine index when the extension is available."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "005_pgvector_embeddings"
down_revision: Union[str, None] = "004_knowledge_base"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EMBEDDING_DIMENSION = 1536


def upgrade() -> None:
    bind = op.get_bind()
    extension_available = bind.execute(
        sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
    ).fetchone()
    if not extension_available:
        return

    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    column_type = bind.execute(
        sa.text(
            """
            SELECT udt_name
            FROM information_schema.columns
            WHERE table_name = 'knowledge_embeddings'
              AND column_name = 'vector'
            """
        )
    ).scalar()

    if column_type == "jsonb":
        op.execute(
            sa.text(
                f"""
                ALTER TABLE knowledge_embeddings
                ALTER COLUMN vector TYPE vector({EMBEDDING_DIMENSION})
                USING (
                    CASE
                        WHEN vector IS NULL THEN NULL
                        ELSE (vector::text)::vector({EMBEDDING_DIMENSION})
                    END
                )
                """
            )
        )

    op.execute(
        sa.text(
            """
            CREATE INDEX IF NOT EXISTS ix_knowledge_embeddings_vector_cosine
            ON knowledge_embeddings
            USING hnsw (vector vector_cosine_ops)
            """
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    extension_available = bind.execute(
        sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
    ).fetchone()
    if not extension_available:
        return

    op.execute("DROP INDEX IF EXISTS ix_knowledge_embeddings_vector_cosine")

    column_type = bind.execute(
        sa.text(
            """
            SELECT udt_name
            FROM information_schema.columns
            WHERE table_name = 'knowledge_embeddings'
              AND column_name = 'vector'
            """
        )
    ).scalar()

    if column_type == "vector":
        op.execute(
            """
            ALTER TABLE knowledge_embeddings
            ALTER COLUMN vector TYPE jsonb
            USING to_jsonb(vector::text)
            """
        )
