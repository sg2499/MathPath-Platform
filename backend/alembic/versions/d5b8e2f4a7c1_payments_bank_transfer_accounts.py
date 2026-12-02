"""Payments: each student's own bank account and UPI ID (Razorpay Smart Collect)

Revision ID: d5b8e2f4a7c1
Revises: c3f8a1d6e9b2
Create Date: 2026-12-02 13:00:00.000000

2026-12-02 (Shailesh): invoices carry a UPI QR for the amount due and the
student's own bank account; payments into it are recorded by themselves as
Bank Transfer. Production does the same at startup
(ensure_bank_transfer_columns + create_all).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d5b8e2f4a7c1"
down_revision: Union[str, Sequence[str], None] = "c3f8a1d6e9b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    Inspector = sa.inspect(op.get_bind())
    Tables = set(Inspector.get_table_names())
    if "payment_online_settings" in Tables:
        Existing = {Column["name"] for Column in Inspector.get_columns("payment_online_settings")}
        if "bank_transfer_enabled" not in Existing:
            op.add_column("payment_online_settings", sa.Column("bank_transfer_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "payment_collect_accounts" not in Tables:
        op.create_table(
            "payment_collect_accounts",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("student_id", sa.String(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("key_mode", sa.String(10), nullable=False),
            sa.Column("razorpay_va_id", sa.String(40), nullable=False, unique=True),
            sa.Column("account_name", sa.String(120), nullable=True),
            sa.Column("account_number", sa.String(40), nullable=True),
            sa.Column("ifsc", sa.String(20), nullable=True),
            sa.Column("bank_name", sa.String(120), nullable=True),
            sa.Column("upi_id", sa.String(120), nullable=True),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_payment_collect_accounts_student_id", "payment_collect_accounts", ["student_id"])
        op.create_index("ux_payment_collect_accounts_student_mode", "payment_collect_accounts", ["student_id", "key_mode"], unique=True)


def downgrade() -> None:
    op.drop_index("ux_payment_collect_accounts_student_mode", table_name="payment_collect_accounts")
    op.drop_index("ix_payment_collect_accounts_student_id", table_name="payment_collect_accounts")
    op.drop_table("payment_collect_accounts")
    op.drop_column("payment_online_settings", "bank_transfer_enabled")
