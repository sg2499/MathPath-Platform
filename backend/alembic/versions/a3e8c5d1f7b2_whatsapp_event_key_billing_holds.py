"""WhatsApp Message Log events, held monthly drafts, Close Out Day removed

Revision ID: a3e8c5d1f7b2
Revises: e9c4a7d2b6f1
Create Date: 2026-12-03 12:00:00.000000

2026-12-03 (Shailesh): the Message Log shows one row per event (event_key),
a student with unpaid or missing earlier months is held back from the
automatic monthly drafts with the reason (hold_reason), and Close Out Day is
removed (payment_day_closes dropped). Production does the same at startup
(ensure_whatsapp_log_and_billing_holds).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a3e8c5d1f7b2"
down_revision: Union[str, Sequence[str], None] = "e9c4a7d2b6f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    Inspector = sa.inspect(op.get_bind())
    Tables = set(Inspector.get_table_names())
    if "whatsapp_messages" in Tables:
        Existing = {Column["name"] for Column in Inspector.get_columns("whatsapp_messages")}
        if "event_key" not in Existing:
            op.add_column("whatsapp_messages", sa.Column("event_key", sa.String(200), nullable=True))
            op.create_index("ix_whatsapp_messages_event_key", "whatsapp_messages", ["event_key"])
    if "payment_invoice_drafts" in Tables:
        Existing = {Column["name"] for Column in Inspector.get_columns("payment_invoice_drafts")}
        if "hold_reason" not in Existing:
            op.add_column("payment_invoice_drafts", sa.Column("hold_reason", sa.Text(), nullable=True))
    if "payment_day_closes" in Tables:
        op.drop_table("payment_day_closes")


def downgrade() -> None:
    op.drop_column("payment_invoice_drafts", "hold_reason")
    op.drop_index("ix_whatsapp_messages_event_key", table_name="whatsapp_messages")
    op.drop_column("whatsapp_messages", "event_key")
