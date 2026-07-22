"""Add is_admin flag to users for curator access."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "007_user_is_admin"
down_revision: Union[str, None] = "006_sos_guidance_requests"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("users", "is_admin")
