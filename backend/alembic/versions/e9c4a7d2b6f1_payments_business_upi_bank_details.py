"""Payments: the business's UPI ID and bank account on invoices

Revision ID: e9c4a7d2b6f1
Revises: d5b8e2f4a7c1
Create Date: 2026-12-02 15:00:00.000000

2026-12-02 (Shailesh: "lets not complicate things and keep it simple"):
unpaid invoices carry the business's own UPI QR and bank account, and the
office confirms each payment. Adds those details to the business profile and
removes the per-student Razorpay Smart Collect accounts from d5b8e2f4a7c1,
which were never switched on. Production does the same at startup
(ensure_pay_details_columns).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e9c4a7d2b6f1"
down_revision: Union[str, Sequence[str], None] = "d5b8e2f4a7c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    sa.Column("pay_details_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("upi_id", sa.String(120), nullable=True),
    sa.Column("bank_account_name", sa.String(120), nullable=True),
    sa.Column("bank_account_number", sa.String(40), nullable=True),
    sa.Column("bank_ifsc", sa.String(11), nullable=True),
    sa.Column("bank_branch", sa.String(200), nullable=True),
)


def upgrade() -> None:
    Inspector = sa.inspect(op.get_bind())
    Tables = set(Inspector.get_table_names())
    if "payment_business_profile" in Tables:
        Existing = {Column["name"] for Column in Inspector.get_columns("payment_business_profile")}
        for Column in COLUMNS:
            if Column.name not in Existing:
                op.add_column("payment_business_profile", Column.copy())
    if "payment_online_settings" in Tables:
        Existing = {Column["name"] for Column in Inspector.get_columns("payment_online_settings")}
        if "bank_transfer_enabled" in Existing:
            op.drop_column("payment_online_settings", "bank_transfer_enabled")
    if "payment_collect_accounts" in Tables:
        op.drop_table("payment_collect_accounts")


def downgrade() -> None:
    for Column in reversed(COLUMNS):
        op.drop_column("payment_business_profile", Column.name)
