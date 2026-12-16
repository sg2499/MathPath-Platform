"""Announcements on the dashboards

Revision ID: d4e6a2b8c1f7
Revises: c3a8e1f5b9d2
Create Date: 2026-12-16 12:00:00.000000

2026-12-16 (Shailesh): a poster an admin puts up for a while (the first is
the Parent Referral Program), and each user's "Don't show again". Production
creates the tables at startup (create_all); this does it for an
Alembic-managed database.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d4e6a2b8c1f7"
down_revision: Union[str, Sequence[str], None] = "c3a8e1f5b9d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("tagline", sa.Text(), nullable=True),
        sa.Column("points_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("thumb_url", sa.Text(), nullable=True),
        sa.Column("image_width", sa.Integer(), nullable=True),
        sa.Column("image_height", sa.Integer(), nullable=True),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("show_before_start", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("audiences_json", sa.Text(), nullable=False, server_default='["STUDENT","TEACHER","ADMIN"]'),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("created_by_user_id", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by_user_id", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_table(
        "announcement_dismissals",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("announcement_id", sa.String(), sa.ForeignKey("announcements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("announcement_id", "user_id", name="uq_announcement_dismissal"),
    )
    op.create_index("ix_announcement_dismissals_announcement_id", "announcement_dismissals", ["announcement_id"])
    op.create_index("ix_announcement_dismissals_user_id", "announcement_dismissals", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_announcement_dismissals_user_id", table_name="announcement_dismissals")
    op.drop_index("ix_announcement_dismissals_announcement_id", table_name="announcement_dismissals")
    op.drop_table("announcement_dismissals")
    op.drop_table("announcements")
