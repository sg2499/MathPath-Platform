"""Bills for internal use that is paid for

Revision ID: e8b1f4a6c3d9
Revises: d4a9c2e7b1f6
Create Date: 2026-12-29 15:30:00.000000

2026-12-29 (Shailesh). Production gets the table from create_all at startup;
this does it for an Alembic-managed database.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e8b1f4a6c3d9"
down_revision: Union[str, Sequence[str], None] = "d4a9c2e7b1f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "internal_bills",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("internal_use_id", sa.String(), sa.ForeignKey("internal_uses.id"), nullable=False, unique=True),
        sa.Column("bill_number", sa.String(40), nullable=False, unique=True),
        sa.Column("bill_date", sa.Date(), nullable=False, index=True),
        sa.Column("billed_to", sa.String(150), nullable=False),
        sa.Column("phone", sa.String(30), nullable=True),
        sa.Column("centre_id", sa.String(), nullable=True, index=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("taxable_paise", sa.Integer(), nullable=False),
        sa.Column("cgst_paise", sa.Integer(), nullable=False),
        sa.Column("sgst_paise", sa.Integer(), nullable=False),
        sa.Column("gst_rate_bps", sa.Integer(), nullable=False),
        sa.Column("gst_included", sa.Boolean(), nullable=False),
        sa.Column("discount_reason", sa.Text(), nullable=True),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        sa.Column("payment_date", sa.Date(), nullable=True, index=True),
        sa.Column("method", sa.String(20), nullable=True),
        sa.Column("reference", sa.String(120), nullable=True),
        sa.Column("received_by_user_id", sa.String(), nullable=True),
        sa.Column("received_by_name", sa.String(150), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("refund_date", sa.Date(), nullable=True),
        sa.Column("refund_method", sa.String(20), nullable=True),
        sa.Column("refund_reference", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), index=True),
    )


def downgrade() -> None:
    op.drop_table("internal_bills")
