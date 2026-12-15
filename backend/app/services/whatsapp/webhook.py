"""Meta's WhatsApp webhook (2026-11-29, WhatsApp Release 1).

Meta calls https://mock.mathpath.in/api/whatsapp/webhook:
  * GET once, when the webhook is set up: we echo `hub.challenge` if
    `hub.verify_token` matches WHATSAPP_WEBHOOK_VERIFY_TOKEN.
  * POST for every event, signed with the app secret (X-Hub-Signature-256);
    an unsigned or wrongly signed call is refused and nothing is read.

Events handled:
  * statuses     sent / delivered / read / failed ticks for our messages.
  * messages     a parent wrote to the MathPath number. STOP (or
                 UNSUBSCRIBE) stops every message to that number; anything
                 else gets one automatic reply a day pointing to the centre.
  * message_template_status_update
                 Meta approved, rejected, paused or disabled a template.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import config
from app.models.whatsapp import WhatsAppInbound, WhatsAppMessage, WhatsAppNumber, WhatsAppTemplateState
from app.services.whatsapp import client as wa_client
from app.services.whatsapp import numbers as wa_numbers
from app.services.whatsapp import outbox

logger = logging.getLogger(__name__)

STOP_WORDS = {"stop", "unsubscribe", "stop all", "stopall", "cancel", "end", "quit"}
START_WORDS = {"start", "subscribe", "unstop"}
STATUS_RANK = {"QUEUED": 0, "SENDING": 0, "SENT": 1, "DELIVERED": 2, "READ": 3}
AUTO_REPLY_EVERY = timedelta(hours=24)


def StopReply() -> str:
    return "You will no longer receive fee and progress updates from MathPath on WhatsApp. To start again, reply START or tell us at the centre."


def StartReply() -> str:
    return "Thank you. You will receive fee and progress updates from MathPath on WhatsApp again."


def AutoReply(CentrePhone: str) -> str:
    return (
        "Thank you for your message. This number only sends automatic fee and progress updates from MathPath. "
        "It is not a chat, so please do not reply here: no one will read or answer messages sent to this number. "
        f"For any queries, please call the centre on {CentrePhone}.\n\n"
        "To stop these updates, reply STOP."
    )


def VerifySubscription(Mode: str | None, Token: str | None, Challenge: str | None) -> str | None:
    Expected = config.WHATSAPP_WEBHOOK_VERIFY_TOKEN
    if Mode == "subscribe" and Expected and Token == Expected and Challenge is not None:
        return Challenge
    return None


def _Time(Value: Any) -> datetime:
    try:
        return datetime.fromtimestamp(int(Value), tz=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return datetime.now(timezone.utc)


def _E164(Value: Any) -> str | None:
    Digits = "".join(Ch for Ch in str(Value or "") if Ch.isdigit())
    return f"+{Digits}" if 8 <= len(Digits) <= 15 else None


def _ApplyStatus(Db: Session, Status: dict) -> None:
    Wamid = str(Status.get("id") or "")
    Row = Db.query(WhatsAppMessage).filter(WhatsAppMessage.wamid == Wamid).first() if Wamid else None
    if Row is None:
        return
    Kind = str(Status.get("status") or "").upper()
    When = _Time(Status.get("timestamp"))
    Numbers = Db.query(WhatsAppNumber).filter(WhatsAppNumber.e164 == Row.to_e164).all() if not Row.test_mode else []
    if Kind == "FAILED":
        Error = ((Status.get("errors") or [{}])[0]) or {}
        Code = str(Error.get("code") or "") or None
        Detail = ((Error.get("error_data") or {}).get("details")) or Error.get("title") or Error.get("message") or "Meta could not deliver this message."
        Row.status = "FAILED"
        Row.failed_at = When
        Row.error_code = (Code or "")[:20] or None
        Row.error_text = str(Detail)[:1000]
        if Code == wa_client.NOT_ON_WHATSAPP:
            for Item in Numbers:
                Item.on_whatsapp = "NO"
                Item.last_error = str(Detail)[:500]
        return
    if Kind not in STATUS_RANK:
        return
    if Kind == "DELIVERED":
        Row.delivered_at = Row.delivered_at or When
    if Kind == "READ":
        Row.delivered_at = Row.delivered_at or When
        Row.read_at = Row.read_at or When
    # Ticks can arrive out of order; never step back (read stays read).
    if Row.status != "FAILED" and STATUS_RANK[Kind] >= STATUS_RANK.get(Row.status, 0):
        Row.status = Kind
    if Kind in ("DELIVERED", "READ"):
        for Item in Numbers:
            Item.on_whatsapp = "YES"
            Item.last_error = None
            Item.last_delivered_at = When
            if Kind == "READ":
                Item.last_read_at = When


def _ApplyInbound(Db: Session, Message: dict, Replies: list[tuple[str, str]]) -> None:
    Wamid = str(Message.get("id") or "")
    From = _E164(Message.get("from"))
    if not Wamid or not From:
        return
    if Db.query(WhatsAppInbound.id).filter(WhatsAppInbound.wamid == Wamid).first():
        return  # Meta sends a webhook again when it is unsure we got it
    Kind = str(Message.get("type") or "text")[:20]
    Text = None
    if Kind == "text":
        Text = str((Message.get("text") or {}).get("body") or "")
    elif Kind == "button":
        Text = str((Message.get("button") or {}).get("text") or "")
    elif Kind == "interactive":
        Reply = (Message.get("interactive") or {})
        Text = str((Reply.get("button_reply") or Reply.get("list_reply") or {}).get("title") or "")
    Slot = Db.query(WhatsAppNumber).filter(WhatsAppNumber.e164 == From).order_by(WhatsAppNumber.created_at).first()
    Settings_ = outbox.GetSettings(Db)
    Word = " ".join((Text or "").strip().lower().split()).strip(".! ")
    Previous = (
        Db.query(WhatsAppInbound)
        .filter(WhatsAppInbound.from_e164 == From, WhatsAppInbound.auto_replied.is_(True))
        .order_by(WhatsAppInbound.received_at.desc())
        .first()
    )
    Now = datetime.now(timezone.utc)
    Reply: str | None = None
    if Word in STOP_WORDS:
        wa_numbers.MarkStopped(Db, From, "Parent replied STOP on WhatsApp")
        Reply = StopReply()
    elif Word in START_WORDS:
        for Item in Db.query(WhatsAppNumber).filter(WhatsAppNumber.e164 == From, WhatsAppNumber.stopped.is_(True)).all():
            Item.stopped = False
            Item.stopped_at = None
            Item.stopped_reason = None
        Reply = StartReply()
    elif Previous is None or Now - _Aware(Previous.received_at) >= AUTO_REPLY_EVERY:
        Reply = AutoReply(outbox.CentrePhone(Settings_))
    # Replies only while WhatsApp is switched on; in test mode, only to the test phones.
    if Reply and (not Settings_.enabled or (Settings_.test_mode and From not in outbox.TestNumbers(Settings_))):
        Reply = None
    Row = WhatsAppInbound(wamid=Wamid[:200], from_e164=From, student_id=Slot.student_id if Slot else None, kind=Kind,
                          text=(Text or None) and Text[:4000], auto_replied=Reply is not None, received_at=Now)
    try:
        with Db.begin_nested():
            Db.add(Row)
            Db.flush()
    except IntegrityError:
        return
    if Reply:
        Replies.append((From, Reply))


def _Aware(Value: datetime | None) -> datetime:
    if Value is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)


def _ApplyTemplateStatus(Db: Session, Value: dict) -> None:
    Name = str(Value.get("message_template_name") or "")
    if not Name:
        return
    Row = Db.get(WhatsAppTemplateState, Name) or WhatsAppTemplateState(name=Name)
    Row.meta_id = str(Value.get("message_template_id") or Row.meta_id or "")[:60] or None
    Row.status = str(Value.get("event") or Row.status or "PENDING").upper()[:20]
    Other = Value.get("other_info") if isinstance(Value.get("other_info"), dict) else {}
    Reason = Value.get("reason") or Other.get("description")
    Row.reason = None if str(Reason or "").upper() in ("", "NONE") else str(Reason)[:1000]
    Row.synced_at = datetime.now(timezone.utc)
    Db.add(Row)
    Db.flush()
    if Row.status == "APPROVED":
        from app.services.whatsapp.admin import AutoSwitchOn

        AutoSwitchOn(Db)


def HandleEvent(Db: Session, Body: bytes, Signature: str | None, *, Client: wa_client.Client | None = None) -> tuple[int, dict]:
    """Apply one webhook call; returns (HTTP status, body)."""
    if not wa_client.WebhookSignatureIsValid(Body, Signature):
        return 401, {"status": "bad_signature"}
    try:
        Payload = json.loads(Body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return 400, {"status": "bad_json"}
    if not isinstance(Payload, dict) or Payload.get("object") != "whatsapp_business_account":
        return 200, {"status": "ignored"}
    Replies: list[tuple[str, str]] = []
    for Entry in Payload.get("entry") or []:
        for Change in (Entry or {}).get("changes") or []:
            Field = (Change or {}).get("field")
            Value = (Change or {}).get("value") or {}
            try:
                with Db.begin_nested():
                    if Field == "messages":
                        for Status in Value.get("statuses") or []:
                            _ApplyStatus(Db, Status or {})
                        for Message in Value.get("messages") or []:
                            _ApplyInbound(Db, Message or {}, Replies)
                    elif Field == "message_template_status_update":
                        _ApplyTemplateStatus(Db, Value)
            except Exception:
                logger.exception("WhatsApp webhook: could not apply a %s change", Field)
    outbox.GetSettings(Db).last_webhook_at = datetime.now(timezone.utc)
    Db.commit()
    # Replies go after the commit: a slow Meta never holds the database.
    if Replies and wa_client.KeysReady():
        Sender = Client or wa_client.GetClient()
        for To, Text in Replies:
            try:
                Sender.SendText(To, Text)
            except wa_client.WhatsAppError:
                logger.warning("WhatsApp auto-reply to %s failed", To[-4:])
    return 200, {"status": "ok"}
