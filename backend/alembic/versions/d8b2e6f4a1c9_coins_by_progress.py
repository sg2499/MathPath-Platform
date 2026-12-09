"""Coins by progress: reward tiers and the coin rules

Revision ID: d8b2e6f4a1c9
Revises: a3e8c5d1f7b2
Create Date: 2026-12-09 13:30:00.000000

2026-12-09 (Shailesh): coins come mostly from progress (lessons mastered,
steady weeks, levels passed, top 3 in a mock), and the best rewards open
at the senior levels. reward_items.tier (1 to 4, set from the price when the
column is added) and coin_settings (one row of admin-changeable rules).
Production does the same at startup (create_all and
ensure_reward_tier_column); this does it for an Alembic-managed database.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d8b2e6f4a1c9"
down_revision: Union[str, Sequence[str], None] = "a3e8c5d1f7b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "reward_items" in tables and "tier" not in {column["name"] for column in inspector.get_columns("reward_items")}:
        op.add_column("reward_items", sa.Column("tier", sa.Integer(), nullable=False, server_default="1"))
        op.execute(
            "UPDATE reward_items SET tier = CASE WHEN price_coins <= 2800 THEN 1 WHEN price_coins <= 3900 THEN 2 "
            "WHEN price_coins <= 5300 THEN 3 ELSE 4 END"
        )
    if "coin_settings" not in tables:
        op.create_table(
            "coin_settings",
            sa.Column("id", sa.String(length=20), primary_key=True),
            sa.Column("settings_json", sa.Text(), nullable=False),
            sa.Column("milestones_from", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_by_user_id", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "coin_settings" in tables:
        op.drop_table("coin_settings")
    if "reward_items" in tables and "tier" in {column["name"] for column in inspector.get_columns("reward_items")}:
        op.drop_column("reward_items", "tier")
