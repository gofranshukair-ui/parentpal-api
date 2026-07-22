"""Add SOS guidance request history table."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "006_sos_guidance_requests"
down_revision: Union[str, None] = "005_pgvector_embeddings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sos_guidance_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("child_id", sa.Integer(), nullable=True),
        sa.Column("situation_category", sa.String(length=100), nullable=False),
        sa.Column("user_description", sa.Text(), nullable=True),
        sa.Column("response_payload", sa.JSON(), nullable=False),
        sa.Column("retrieval_confidence", sa.Numeric(precision=8, scale=6), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "estimated_cost_usd",
            sa.Numeric(precision=10, scale=6),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["child_id"], ["child_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_sos_guidance_requests_child_id"),
        "sos_guidance_requests",
        ["child_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_sos_guidance_requests_user_id"),
        "sos_guidance_requests",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_sos_guidance_requests_user_id"), table_name="sos_guidance_requests")
    op.drop_index(op.f("ix_sos_guidance_requests_child_id"), table_name="sos_guidance_requests")
    op.drop_table("sos_guidance_requests")
