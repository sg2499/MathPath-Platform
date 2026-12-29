"""Stock taken out for internal use

Revision ID: d4a9c2e7b1f6
Revises: c3f8a1d6e4b2
Create Date: 2026-12-29 14:30:00.000000

2026-12-29 (Shailesh). Production gets the table from create_all and the
column from ensure_internal_use_column at startup; this does it for an
Alembic-managed database.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d4a9c2e7b1f6"
down_revision: Union[str, Sequence[str], None] = "c3f8a1d6e4b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "internal_uses",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("entry_number", sa.String(40), nullable=False, unique=True),
        sa.Column("given_to", sa.String(150), nullable=False),
        sa.Column("purpose", sa.String(30), nullable=False, index=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("centre_id", sa.String(), nullable=False, index=True),
        sa.Column("use_date", sa.Date(), nullable=False, index=True),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        sa.Column("idempotency_key", sa.String(80), nullable=True, unique=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by_name", sa.String(150), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.String(), nullable=True),
        sa.Column("created_by_name", sa.String(150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), index=True),
    )
    op.add_column("stock_movements", sa.Column("internal_use_id", sa.String(), nullable=True))
    op.create_index("ix_stock_movements_internal_use_id", "stock_movements", ["internal_use_id"])


def downgrade() -> None:
    op.drop_index("ix_stock_movements_internal_use_id", table_name="stock_movements")
    op.drop_column("stock_movements", "internal_use_id")
    op.drop_table("internal_uses")
