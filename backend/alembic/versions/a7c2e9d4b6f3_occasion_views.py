"""Festivals and special days: who has seen the day's cut scene

Revision ID: a7c2e9d4b6f3
Revises: e5f7b3c9d1a2
Create Date: 2026-12-25 13:30:00.000000

2026-12-25 (Shailesh). Production creates the table at startup (create_all);
this does it for an Alembic-managed database.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a7c2e9d4b6f3"
down_revision: Union[str, Sequence[str], None] = "e5f7b3c9d1a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "occasion_views",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("occasion_key", sa.String(40), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "occasion_key", "day", name="uq_occasion_view"),
    )


def downgrade() -> None:
    op.drop_table("occasion_views")
