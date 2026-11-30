"""WhatsApp: edit template wording and make new templates on the platform

Revision ID: c3f8a1d6e9b2
Revises: b5e2d7a9c4f1
Create Date: 2026-11-30 23:30:00.000000

2026-11-30 (Shailesh): templates can be edited, and new ones made and sent
by hand, from Payments > WhatsApp > Templates. Production does the same at
startup (ensure_whatsapp_template_columns + create_all).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3f8a1d6e9b2"
down_revision: Union[str, Sequence[str], None] = "b5e2d7a9c4f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TEMPLATE_COLUMNS = (
    sa.Column("custom", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("title", sa.String(120), nullable=True),
    sa.Column("body", sa.Text(), nullable=True),
    sa.Column("footer", sa.String(60), nullable=True),
    sa.Column("button_text", sa.String(25), nullable=True),
    sa.Column("examples_json", sa.Text(), nullable=True),
    sa.Column("edits_json", sa.Text(), nullable=True),
    sa.Column("updated_by_user_id", sa.String(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
)


def upgrade() -> None:
    Inspector = sa.inspect(op.get_bind())
    Tables = set(Inspector.get_table_names())
    if "whatsapp_template_states" in Tables:
        Existing = {Column["name"] for Column in Inspector.get_columns("whatsapp_template_states")}
        for Column in TEMPLATE_COLUMNS:
            if Column.name not in Existing:
                op.add_column("whatsapp_template_states", Column.copy())
    if "whatsapp_settings" in Tables:
        Existing = {Column["name"] for Column in Inspector.get_columns("whatsapp_settings")}
        if "marketing_rate_milli_paise" not in Existing:
            op.add_column("whatsapp_settings", sa.Column("marketing_rate_milli_paise", sa.Integer(), nullable=False, server_default="78460"))
    if "whatsapp_broadcasts" not in Tables:
        op.create_table(
            "whatsapp_broadcasts",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("template", sa.String(60), nullable=False),
            sa.Column("audience", sa.String(20), nullable=False),
            sa.Column("audience_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("values_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("students", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("messages", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("test_mode", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by_user_id", sa.String(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_whatsapp_broadcasts_template", "whatsapp_broadcasts", ["template"])
        op.create_index("ix_whatsapp_broadcasts_created_at", "whatsapp_broadcasts", ["created_at"])


def downgrade() -> None:
    op.drop_table("whatsapp_broadcasts")
    with op.batch_alter_table("whatsapp_settings") as Batch:
        Batch.drop_column("marketing_rate_milli_paise")
    with op.batch_alter_table("whatsapp_template_states") as Batch:
        for Column in reversed(TEMPLATE_COLUMNS):
            Batch.drop_column(Column.name)
