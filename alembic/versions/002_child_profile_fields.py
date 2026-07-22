"""Update child profiles schema for user_id and JSON fields."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002_child_profile_fields"
down_revision: Union[str, None] = "001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "child_profiles",
        "parent_id",
        new_column_name="user_id",
        existing_type=sa.Integer(),
    )
    op.drop_index("ix_child_profiles_parent_id", table_name="child_profiles")
    op.create_index(
        op.f("ix_child_profiles_user_id"),
        "child_profiles",
        ["user_id"],
        unique=False,
    )
    op.drop_column("child_profiles", "date_of_birth")
    op.drop_column("child_profiles", "notes")
    op.add_column(
        "child_profiles",
        sa.Column("age_months", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "child_profiles",
        sa.Column(
            "preferences",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
    )
    op.add_column(
        "child_profiles",
        sa.Column(
            "development_focus_areas",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'::json"),
        ),
    )
    op.alter_column("child_profiles", "age_months", server_default=None)
    op.alter_column("child_profiles", "preferences", server_default=None)
    op.alter_column("child_profiles", "development_focus_areas", server_default=None)


def downgrade() -> None:
    op.add_column(
        "child_profiles",
        sa.Column("notes", sa.String(length=1000), nullable=True),
    )
    op.add_column(
        "child_profiles",
        sa.Column("date_of_birth", sa.DateTime(timezone=True), nullable=True),
    )
    op.drop_column("child_profiles", "development_focus_areas")
    op.drop_column("child_profiles", "preferences")
    op.drop_column("child_profiles", "age_months")
    op.drop_index(op.f("ix_child_profiles_user_id"), table_name="child_profiles")
    op.alter_column(
        "child_profiles",
        "user_id",
        new_column_name="parent_id",
        existing_type=sa.Integer(),
    )
    op.create_index(
        op.f("ix_child_profiles_parent_id"),
        "child_profiles",
        ["parent_id"],
        unique=False,
    )
