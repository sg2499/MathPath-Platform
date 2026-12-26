"""Festivals: what an admin has changed, and the switch for all of them

Revision ID: c3f8a1d6e4b2
Revises: a7c2e9d4b6f3
Create Date: 2026-12-26 08:00:00.000000

2026-12-26 (Shailesh). Production creates the tables at startup (create_all);
this does it for an Alembic-managed database.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c3f8a1d6e4b2"
down_revision: Union[str, Sequence[str], None] = "a7c2e9d4b6f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "occasion_settings",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("occasion_key", sa.String(40), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("main_from", sa.Date(), nullable=False),
        sa.Column("main_to", sa.Date(), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_on", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("scene_on", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("wishes_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_by_user_id", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("occasion_key", "year", name="uq_occasion_setting"),
    )
    op.create_table(
        "occasion_switch",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("is_on", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_by_user_id", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("occasion_switch")
    op.drop_table("occasion_settings")
