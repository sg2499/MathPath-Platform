"""WhatsApp parent updates (2026-11-29, Shailesh; client approved 29 Nov).

Plan: `claude/mathpath-whatsapp-integration-scan-nov28.md` in the project
and the Claude Doc "MathPath WhatsApp Integration — Plan of Action".
Messages go straight to Meta's WhatsApp Cloud API; MathPath pays Meta per
delivered message, with no provider in between.

  * whatsapp_settings         one row ("default"): the master switch, test
                              mode, quiet hours, a switch per template, the
                              centre phone number, the mock benchmark.
  * whatsapp_numbers          one row per parent number slot of a student
                              (FATHER / MOTHER): the number with its country
                              code, the parent's consent, whether Meta says
                              it is on WhatsApp, and whether the parent
                              asked to stop.
  * whatsapp_messages         the outbox: one row per message per number,
                              written in the same database step as the event
                              (an invoice, a receipt ...). `dedupe_key` is
                              unique, so the same message can never be queued
                              twice. The sender loop delivers the rows and
                              Meta's webhook fills in the ticks.
  * whatsapp_template_states  what Meta says about each template (approved,
                              rejected, paused; utility or marketing).
  * whatsapp_inbound          messages parents send to the MathPath number.
"""
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from app.database import Base
from app.models.models import uuid_str


class WhatsAppSettings(Base):
    __tablename__ = "whatsapp_settings"
    id = Column(String, primary_key=True, default="default")
    # Nothing is queued at all while this is off.
    enabled = Column(Boolean, nullable=False, default=False)
    # While on, every message goes only to `test_numbers` (Shailesh's own
    # phones), never to a parent.
    test_mode = Column(Boolean, nullable=False, default=True)
    test_numbers = Column(Text, nullable=True)  # comma separated, with country code
    # {"invoice_issued": true, ...}; a template missing here is off.
    template_switches_json = Column(Text, nullable=False, default="{}")
    quiet_start = Column(String(5), nullable=False, default="21:30")  # India time
    quiet_end = Column(String(5), nullable=False, default="07:30")
    centre_phone = Column(String(30), nullable=True)
    mock_benchmark_percent = Column(Integer, nullable=False, default=70)
    # Meta's price per message, in paise x 1000 (0.115 rupees = 11500), to
    # estimate the month's cost on the log page.
    rate_milli_paise = Column(Integer, nullable=False, default=11500)
    # Meta's price for a Marketing message to an Indian number (₹0.7846 = 78460),
    # for the cost shown before a hand-sent Marketing template goes out.
    marketing_rate_milli_paise = Column(Integer, nullable=False, default=78460)
    # Meta's limit on different numbers messaged in 24 hours (250 for a new
    # number, then 2,000, 10,000 ...). The sender keeps under it and carries
    # the rest over, so nobody is skipped. Raise it when Meta raises the tier.
    daily_recipient_limit = Column(Integer, nullable=False, default=250)
    last_webhook_at = Column(DateTime(timezone=True), nullable=True)
    updated_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class WhatsAppNumber(Base):
    __tablename__ = "whatsapp_numbers"
    __table_args__ = (UniqueConstraint("student_id", "slot", name="uq_whatsapp_numbers_student_slot"),)
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id"), nullable=False, index=True)
    slot = Column(String(10), nullable=False)  # FATHER | MOTHER
    # As typed on the student record, and with its country code ("+919812345678").
    # e164 is empty when the number cannot be read (it then shows on Numbers To Fix).
    raw = Column(String(40), nullable=True)
    e164 = Column(String(20), nullable=True, index=True)
    consent = Column(Boolean, nullable=False, default=False)
    consent_at = Column(DateTime(timezone=True), nullable=True)
    consent_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    # UNKNOWN until the first message; NO when Meta says it is not on WhatsApp.
    on_whatsapp = Column(String(10), nullable=False, default="UNKNOWN")
    last_error = Column(Text, nullable=True)
    stopped = Column(Boolean, nullable=False, default=False)
    stopped_at = Column(DateTime(timezone=True), nullable=True)
    stopped_reason = Column(String(120), nullable=True)
    last_delivered_at = Column(DateTime(timezone=True), nullable=True)
    last_read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class WhatsAppMessage(Base):
    __tablename__ = "whatsapp_messages"
    id = Column(String, primary_key=True, default=uuid_str)
    dedupe_key = Column(String(200), unique=True, nullable=False)
    # 2026-12-03: the event the message belongs to (the dedupe key without
    # the number), so the Message Log shows one row per event with every
    # parent number's ticks under it.
    event_key = Column(String(200), nullable=True, index=True)
    student_id = Column(String, ForeignKey("students.id"), nullable=True, index=True)
    template = Column(String(60), nullable=False, index=True)
    to_e164 = Column(String(20), nullable=False, index=True)
    params_json = Column(Text, nullable=False, default="{}")
    # A PDF sent as the message header: INVOICE / RECEIPT, and which one.
    document_kind = Column(String(20), nullable=True)
    document_ref_id = Column(String, nullable=True)
    # The pay-link button: the student whose live pay link it opens.
    button_student_id = Column(String, nullable=True)
    # QUEUED -> SENT -> DELIVERED -> READ, or FAILED. SENDING while the
    # sender holds it.
    status = Column(String(12), nullable=False, default="QUEUED", index=True)
    test_mode = Column(Boolean, nullable=False, default=False)
    wamid = Column(String(200), unique=True, nullable=True)
    attempts = Column(Integer, nullable=False, default=0)
    next_attempt_at = Column(DateTime(timezone=True), nullable=True, index=True)
    error_code = Column(String(20), nullable=True)
    error_text = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    failed_at = Column(DateTime(timezone=True), nullable=True)


class WhatsAppTemplateState(Base):
    __tablename__ = "whatsapp_template_states"
    name = Column(String(60), primary_key=True)
    meta_id = Column(String(60), nullable=True)
    # APPROVED | PENDING | REJECTED | PAUSED | DISABLED | NOT_SUBMITTED
    status = Column(String(20), nullable=False, default="NOT_SUBMITTED")
    category = Column(String(20), nullable=True)  # UTILITY | MARKETING | AUTHENTICATION
    reason = Column(Text, nullable=True)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    synced_at = Column(DateTime(timezone=True), nullable=True)
    # 2026-11-30 (Shailesh: "the templates ... can be changed later or new
    # templates ... added later ... this functionality also has to be there
    # on the platform"). For the built-in templates these hold an edited
    # wording (empty = the wording in templates.py); a template made on the
    # platform (custom = true) lives here entirely.
    custom = Column(Boolean, nullable=False, default=False)
    title = Column(String(120), nullable=True)
    body = Column(Text, nullable=True)
    footer = Column(String(60), nullable=True)
    button_text = Column(String(25), nullable=True)
    examples_json = Column(Text, nullable=True)  # {"holiday_date": "25 Dec 2026", ...}
    # When each edit went to Meta (ISO times), for Meta's limit of one edit a
    # day and 10 in 30 days on an approved template.
    edits_json = Column(Text, nullable=True)
    updated_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class WhatsAppBroadcast(Base):
    """A template made on the platform, sent by hand to chosen students
    (2026-11-30): who it went to, with which values, and by whom."""
    __tablename__ = "whatsapp_broadcasts"
    id = Column(String, primary_key=True, default=uuid_str)
    template = Column(String(60), nullable=False, index=True)
    audience = Column(String(20), nullable=False)  # ALL | CENTRE | BATCH | STUDENTS
    audience_json = Column(Text, nullable=False, default="{}")
    values_json = Column(Text, nullable=False, default="{}")
    students = Column(Integer, nullable=False, default=0)
    messages = Column(Integer, nullable=False, default=0)
    test_mode = Column(Boolean, nullable=False, default=False)
    created_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class WhatsAppInbound(Base):
    __tablename__ = "whatsapp_inbound"
    id = Column(String, primary_key=True, default=uuid_str)
    wamid = Column(String(200), unique=True, nullable=False)
    from_e164 = Column(String(20), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id"), nullable=True, index=True)
    kind = Column(String(20), nullable=False, default="text")
    text = Column(Text, nullable=True)
    auto_replied = Column(Boolean, nullable=False, default=False)
    received_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
