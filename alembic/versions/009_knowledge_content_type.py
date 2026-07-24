"""Add content_type to knowledge documents for top-of-mind sections."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "009_knowledge_content_type"
down_revision: Union[str, None] = "008_knowledge_document_age_range"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "knowledge_documents",
        sa.Column(
            "content_type",
            sa.String(length=50),
            nullable=False,
            server_default="top_of_mind",
        ),
    )
    op.create_index(
        "ix_knowledge_documents_content_type_age",
        "knowledge_documents",
        ["content_type", "age_min_months", "age_max_months"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_knowledge_documents_content_type_age",
        table_name="knowledge_documents",
    )
    op.drop_column("knowledge_documents", "content_type")
