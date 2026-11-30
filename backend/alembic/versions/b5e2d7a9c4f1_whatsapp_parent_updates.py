"""WhatsApp parent updates: settings, parent numbers, the outbox, template
states and messages from parents

Revision ID: b5e2d7a9c4f1
Revises: a8d3f1c6e2b4
Create Date: 2026-11-29 18:00:00.000000

2026-11-29 (WhatsApp Release 1, approved by the client): fee and payment
messages to parents on WhatsApp, sent straight to Meta's Cloud API.
Production does the same at startup (create_all); this does it for an
Alembic-managed database.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b5e2d7a9c4f1"
down_revision: Union[str, Sequence[str], None] = "a8d3f1c6e2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    Tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "whatsapp_settings" not in Tables:
        op.create_table(
            "whatsapp_settings",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("test_mode", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("test_numbers", sa.Text(), nullable=True),
            sa.Column("template_switches_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("quiet_start", sa.String(5), nullable=False, server_default="21:30"),
            sa.Column("quiet_end", sa.String(5), nullable=False, server_default="07:30"),
            sa.Column("centre_phone", sa.String(30), nullable=True),
            sa.Column("mock_benchmark_percent", sa.Integer(), nullable=False, server_default="70"),
            sa.Column("rate_milli_paise", sa.Integer(), nullable=False, server_default="11500"),
            sa.Column("daily_recipient_limit", sa.Integer(), nullable=False, server_default="250"),
            sa.Column("last_webhook_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_by_user_id", sa.String(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
    if "whatsapp_numbers" not in Tables:
        op.create_table(
            "whatsapp_numbers",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("student_id", sa.String(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("slot", sa.String(10), nullable=False),
            sa.Column("raw", sa.String(40), nullable=True),
            sa.Column("e164", sa.String(20), nullable=True),
            sa.Column("consent", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("consent_by_user_id", sa.String(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("on_whatsapp", sa.String(10), nullable=False, server_default="UNKNOWN"),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("stopped", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("stopped_reason", sa.String(120), nullable=True),
            sa.Column("last_delivered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("student_id", "slot", name="uq_whatsapp_numbers_student_slot"),
        )
        op.create_index("ix_whatsapp_numbers_student_id", "whatsapp_numbers", ["student_id"])
        op.create_index("ix_whatsapp_numbers_e164", "whatsapp_numbers", ["e164"])
    if "whatsapp_messages" not in Tables:
        op.create_table(
            "whatsapp_messages",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("dedupe_key", sa.String(200), nullable=False, unique=True),
            sa.Column("student_id", sa.String(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("template", sa.String(60), nullable=False),
            sa.Column("to_e164", sa.String(20), nullable=False),
            sa.Column("params_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("document_kind", sa.String(20), nullable=True),
            sa.Column("document_ref_id", sa.String(), nullable=True),
            sa.Column("button_student_id", sa.String(), nullable=True),
            sa.Column("status", sa.String(12), nullable=False, server_default="QUEUED"),
            sa.Column("test_mode", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("wamid", sa.String(200), nullable=True, unique=True),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("error_code", sa.String(20), nullable=True),
            sa.Column("error_text", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        )
        for Column in ("student_id", "template", "to_e164", "status", "next_attempt_at", "created_at"):
            op.create_index(f"ix_whatsapp_messages_{Column}", "whatsapp_messages", [Column])
    if "whatsapp_template_states" not in Tables:
        op.create_table(
            "whatsapp_template_states",
            sa.Column("name", sa.String(60), primary_key=True),
            sa.Column("meta_id", sa.String(60), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="NOT_SUBMITTED"),
            sa.Column("category", sa.String(20), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "whatsapp_inbound" not in Tables:
        op.create_table(
            "whatsapp_inbound",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("wamid", sa.String(200), nullable=False, unique=True),
            sa.Column("from_e164", sa.String(20), nullable=False),
            sa.Column("student_id", sa.String(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("kind", sa.String(20), nullable=False, server_default="text"),
            sa.Column("text", sa.Text(), nullable=True),
            sa.Column("auto_replied", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        for Column in ("from_e164", "student_id", "received_at"):
            op.create_index(f"ix_whatsapp_inbound_{Column}", "whatsapp_inbound", [Column])


def downgrade() -> None:
    for Table in ("whatsapp_inbound", "whatsapp_template_states", "whatsapp_messages", "whatsapp_numbers", "whatsapp_settings"):
        op.drop_table(Table)
