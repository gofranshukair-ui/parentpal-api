"""Add age range fields to knowledge documents for structured age matching."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "008_knowledge_document_age_range"
down_revision: Union[str, None] = "007_user_is_admin"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "knowledge_documents",
        sa.Column("age_min_months", sa.Integer(), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("age_max_months", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("knowledge_documents", "age_max_months")
    op.drop_column("knowledge_documents", "age_min_months")
