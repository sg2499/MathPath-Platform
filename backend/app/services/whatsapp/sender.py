"""The WhatsApp sender (2026-11-29, WhatsApp Release 1).

A background loop calls `SendDue` every few seconds. It delivers the
queued `whatsapp_messages` rows to Meta, one at a time, committing after
each, so a crash loses at most the message in hand (which then goes again,
since Meta's message id is only stored on success).

  * Only one server worker sends: a Postgres advisory lock.
  * WhatsApp switched off: rows wait in the queue, nothing is lost.
  * Quiet hours (India time): non-urgent messages wait until the morning.
  * Meta's daily limit on different numbers: the sender stays under it
    and carries the rest over.
  * Meta slow or down: the row is tried again later (1, 5, 15, 60 minutes,
    then every 3 hours); after 24 hours it is marked failed with the reason.
  * A message Meta refuses for good (number not on WhatsApp, template
    paused ...) is marked failed at once, with Meta's reason.
"""
from __future__ import annotations

import json
import logging
import secrets
from datetime import datetime, time as dtime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.models.payments import PaymentLink
from app.models.whatsapp import WhatsAppMessage, WhatsAppNumber, WhatsAppTemplateState
from app.services.whatsapp import client as wa_client
from app.services.whatsapp import outbox
from app.services.whatsapp import templates as wa_templates

logger = logging.getLogger(__name__)

INDIA = ZoneInfo("Asia/Kolkata")
LOCK_KEY = 742019031
RETRY_MINUTES = [1, 5, 15, 60, 180]
GIVE_UP_AFTER = timedelta(hours=24)
BATCH = 40
PAY_LINK_MIN_DAYS_LEFT = 7
PAY_LINK_DAYS = 30
REVIEW_STATUSES = {"PENDING", "IN_APPEAL"}
HOLD_FOR_REVIEW = timedelta(minutes=10)


def _Now() -> datetime:
    return datetime.now(timezone.utc)


def _Aware(Value: datetime | None) -> datetime | None:
    if Value is None:
        return None
    return Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)


def _ParseClock(Value: str | None, Default: dtime) -> dtime:
    try:
        Hours, Minutes = str(Value or "").split(":")
        return dtime(int(Hours), int(Minutes))
    except (ValueError, TypeError):
        return Default


def QuietUntil(Settings_, Now: datetime) -> datetime | None:
    """When the current quiet period ends (UTC), or None outside it."""
    Start = _ParseClock(Settings_.quiet_start, dtime(21, 30))
    End = _ParseClock(Settings_.quiet_end, dtime(7, 30))
    if Start == End:
        return None
    Local = Now.astimezone(INDIA)
    Clock = Local.time()
    InQuiet = (Clock >= Start or Clock < End) if Start > End else (Start <= Clock < End)
    if not InQuiet:
        return None
    EndDay = Local.date() if Clock < End else Local.date() + timedelta(days=1)
    return datetime.combine(EndDay, End, tzinfo=INDIA).astimezone(timezone.utc)


def _Lock(Db: Session) -> Any:
    """One sender at a time across the server's workers.

    2026-12-02 fix: the lock is a Postgres *session* lock, so it must be
    taken and released on the same database connection. It used to be taken
    through the ORM session, which hands its connection back to the pool at
    every commit; the unlock then often ran on another connection, did
    nothing, and the lock stayed on an idle pooled connection until a
    restart, so messages waited in the queue (seen on live, 2 Dec, 20:21).
    Now a connection of its own holds it from start to finish.

    Returns the holder to pass to _Unlock, True where there is nothing to
    lock (SQLite in tests), or None when another worker is sending."""
    Bind = Db.get_bind()
    if Bind is None or Bind.dialect.name != "postgresql":
        return True
    Engine = getattr(Bind, "engine", Bind)
    Holder = Engine.connect()
    try:
        Got = bool(Holder.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}).scalar())
        Holder.commit()
    except Exception:
        Holder.close()
        raise
    if not Got:
        Holder.close()
        return None
    return Holder


def _Unlock(Holder: Any) -> None:
    if Holder is True or Holder is None:
        return
    try:
        Holder.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
        Holder.commit()
    except Exception:
        # Could not say it: drop the connection, which frees the lock.
        logger.warning("WhatsApp sender: unlock failed, dropping the connection")
        Holder.invalidate()
    finally:
        Holder.close()


def _RecipientsLast24h(Db: Session, Now: datetime) -> set[str]:
    Since = Now - timedelta(hours=24)
    Rows = (
        Db.query(WhatsAppMessage.to_e164)
        .filter(WhatsAppMessage.sent_at.isnot(None), WhatsAppMessage.sent_at >= Since)
        .distinct()
        .all()
    )
    return {Number for (Number,) in Rows}


def _PayToken(Db: Session, StudentId: str) -> str:
    """The student's live pay link (made fresh when the current one is
    near its end), for the Pay Online / Try Again button."""
    from app.services.payments.online_service import OnlinePaymentsLive

    if not OnlinePaymentsLive(Db):
        raise wa_client.WhatsAppError("Online payments are switched off, so the Pay Online button has nowhere to go.", Code="ONLINE_PAYMENTS_OFF")
    Now = _Now()
    Rows = (
        Db.query(PaymentLink)
        .filter(PaymentLink.student_id == StudentId, PaymentLink.status == "ACTIVE")
        .order_by(PaymentLink.created_at.desc())
        .all()
    )
    for Link in Rows:
        Ends = _Aware(Link.expires_at)
        if Ends is None or Ends > Now + timedelta(days=PAY_LINK_MIN_DAYS_LEFT):
            return Link.token
    Link = PaymentLink(token=secrets.token_urlsafe(24), student_id=StudentId, status="ACTIVE",
                       expires_at=Now + timedelta(days=PAY_LINK_DAYS), open_count=0, created_at=Now)
    Db.add(Link)
    Db.flush()
    return Link.token


def _Document(Db: Session, Row: WhatsAppMessage) -> tuple[bytes, str]:
    if Row.document_kind == "INVOICE":
        from app.services.payments.invoice_pdf import RenderInvoicesPdf
        from app.services.payments.invoices_service import InvoicesForPdf

        from app.services.payments.pay_details import PayDetails

        Rows = InvoicesForPdf(Db, InvoiceIds=[Row.document_ref_id])
        return RenderInvoicesPdf(Rows, Title=f"Tax Invoice {Rows[0].invoice_number}", PayDetails=PayDetails(Db)), f"{Rows[0].invoice_number}.pdf"
    if Row.document_kind == "RECEIPT":
        from app.services.payments.invoice_pdf import RenderReceiptsPdf
        from app.services.payments.receipts_service import PaymentPayload, PaymentsForPdf

        Rows = PaymentsForPdf(Db, PaymentIds=[Row.document_ref_id])
        Pdf = RenderReceiptsPdf([(json.loads(Item.snapshot_json), PaymentPayload(Db, Item, Names={})) for Item in Rows])
        return Pdf, f"{Rows[0].receipt_number}.pdf"
    raise wa_client.WhatsAppError(f"Unknown attachment {Row.document_kind}", Code="100")


def BuildComponents(Db: Session, Row: WhatsAppMessage, Client: wa_client.Client) -> list[dict]:
    # The wording as it now stands on Meta, so the fields sent match it.
    Template = wa_templates.Effective(Db, Row.template)
    if Template is None:
        raise wa_client.WhatsAppError(f"The template {Row.template} no longer exists.", Code="132001")
    Params = json.loads(Row.params_json or "{}")
    Components: list[dict] = []
    if Template.document:
        Content, FileName = _Document(Db, Row)
        MediaId = Client.UploadMedia(Content, FileName, "application/pdf")
        Components.append({"type": "header", "parameters": [{"type": "document", "document": {"id": MediaId, "filename": FileName}}]})
    Components.append({
        "type": "body",
        "parameters": [{"type": "text", "parameter_name": Name, "text": str(Params.get(Name, ""))} for Name in Template.Fields()],
    })
    if Template.button:
        Components.append({"type": "button", "sub_type": "url", "index": "0",
                           "parameters": [{"type": "text", "text": _PayToken(Db, Row.button_student_id)}]})
    return Components


def _ClockStart(Row: WhatsAppMessage, Now: datetime) -> datetime:
    """When the 24-hour give-up clock started: queued, or the last Send Again."""
    try:
        Retried = json.loads(Row.params_json or "{}").get("_retried_at")
        if Retried:
            return _Aware(datetime.fromisoformat(Retried)) or Now
    except (ValueError, TypeError):
        pass
    return _Aware(Row.created_at) or Now


# Every fee reminder, the retired ones included (a row may still be queued).
REMINDER_TEMPLATES = ("fee_due_reminder", "fee_overdue_first", "fee_overdue_second", "fee_overdue_final")


def _InvoiceSettled(Db: Session, Row: WhatsAppMessage) -> bool:
    """An "invoice issued" message whose invoice is cancelled or already paid."""
    if Row.template != "invoice_issued" or Row.document_kind != "INVOICE" or not Row.document_ref_id:
        return False
    from app.models.payments import PaymentInvoice
    from app.services.payments.receipts_service import InvoiceBalance

    Invoice = Db.get(PaymentInvoice, Row.document_ref_id)
    return Invoice is None or Invoice.status == "CANCELLED" or InvoiceBalance(Invoice) <= 0


def _Params(Row: WhatsAppMessage) -> dict[str, Any]:
    try:
        Value = json.loads(Row.params_json or "{}")
        return Value if isinstance(Value, dict) else {}
    except ValueError:
        return {}


def StillWanted(Db: Session, Row: WhatsAppMessage) -> bool:
    """2026-12-03: what a waiting message says is checked again as it goes.

      * an invoice message whose invoice was paid or cancelled meanwhile;
      * a receipt whose payment was cancelled meanwhile;
      * a fee reminder whose invoices were all paid meanwhile
    are not sent. A receipt edited meanwhile goes with the corrected figures,
    and a reminder with only what is still due."""
    if _InvoiceSettled(Db, Row):
        return False
    if Row.template == "level_promoted_invoice" and Row.document_kind == "INVOICE" and Row.document_ref_id:
        # 2026-12-15: the book invoice was cancelled or paid during the hold:
        # the parent still hears about the promotion, without the invoice.
        from app.models.payments import PaymentInvoice
        from app.services.payments.receipts_service import InvoiceBalance
        from app.services.whatsapp import outbox

        Invoice = Db.get(PaymentInvoice, Row.document_ref_id)
        if Invoice is None or Invoice.status == "CANCELLED" or InvoiceBalance(Invoice) <= 0:
            if not outbox.Usable(Db, "level_promoted"):
                return False
            Row.template = "level_promoted"
            Row.document_kind, Row.document_ref_id, Row.button_student_id = None, None, None
        return True
    if Row.template == "payment_receipt" and Row.document_kind == "RECEIPT" and Row.document_ref_id:
        from app.models.models import Student
        from app.models.payments import PaymentReceipt
        from app.services.whatsapp.events import ReceiptParams

        Payment = Db.get(PaymentReceipt, Row.document_ref_id)
        if Payment is None or Payment.status != "RECORDED":
            return False
        StudentRow = Db.get(Student, Payment.student_id)
        if StudentRow is not None:
            Row.params_json = json.dumps({**_Params(Row), **ReceiptParams(Db, Payment, StudentRow)}, ensure_ascii=False)
        return True
    if Row.template == "online_payment_failed" and (Row.event_key or "").split(":")[-2:-1] == ["online_failed"]:
        # 2026-12-09: paid since (a second try, or at the centre): not sent.
        from app.models.payments import OnlinePaymentOrder, PaymentInvoice
        from app.services.payments.receipts_service import InvoiceBalance

        Order = Db.get(OnlinePaymentOrder, Row.event_key.split(":")[-1])
        if Order is not None:
            try:
                Ids = [Item.get("invoiceId") for Item in json.loads(Order.invoices_json or "[]") if Item.get("invoiceId")]
            except ValueError:
                Ids = []
            Invoices = Db.query(PaymentInvoice).filter(PaymentInvoice.id.in_(Ids)).all() if Ids else []
            if Invoices and all(Invoice.status == "CANCELLED" or InvoiceBalance(Invoice) <= 0 for Invoice in Invoices):
                return False
    if Row.template in REMINDER_TEMPLATES:
        # 2026-12-09: a reminder goes only to a family that still owes, and
        # names only what is still owed.
        from app.models.models import Student
        from app.models.payments import PaymentInvoice
        from app.services.payments.receipts_service import InvoiceBalance
        from app.services.whatsapp.reminders import OwedParams, Remindable

        if not Remindable(Db.get(Student, Row.student_id) if Row.student_id else None) and not Row.test_mode:
            return False
        Params = _Params(Row)
        Ids = [Id for Id in str(Params.get("_invoice_ids") or "").split(",") if Id]
        if not Ids:
            return True  # queued before 3 Dec: sent as it is
        Open = [Invoice for Invoice in Db.query(PaymentInvoice).filter(PaymentInvoice.id.in_(Ids)).all()
                if Invoice.status != "CANCELLED" and InvoiceBalance(Invoice) > 0]
        if not Open:
            return False
        Today = datetime.now(INDIA).date()
        Fresh = OwedParams(Open, Today)
        Fresh.pop("pay_by_date", None)
        Params.update(Fresh)
        Row.params_json = json.dumps(Params, ensure_ascii=False)
    return True


def SendBy(Row: WhatsAppMessage) -> datetime | None:
    """The latest a message may still go (2026-12-03: the 9 pm practice sheet
    message is pointless after midnight), from its "_send_by" field."""
    try:
        Value = json.loads(Row.params_json or "{}").get("_send_by")
        return _Aware(datetime.fromisoformat(Value)) if Value else None
    except (ValueError, TypeError):
        return None


def _MarkNotOnWhatsApp(Db: Session, Number: str, Reason: str) -> None:
    for Item in Db.query(WhatsAppNumber).filter(WhatsAppNumber.e164 == Number).all():
        Item.on_whatsapp = "NO"
        Item.last_error = Reason[:500]


def _SendOne(Db: Session, Row: WhatsAppMessage, Client: wa_client.Client, Now: datetime) -> bool:
    Row.attempts = int(Row.attempts or 0) + 1
    try:
        Components = BuildComponents(Db, Row, Client)
        Row.wamid = Client.SendTemplate(Row.to_e164, Row.template, wa_templates.LANGUAGE, Components) or None
        Row.status = "SENT"
        Row.sent_at = Now
        Row.error_code = None
        Row.error_text = None
        Row.next_attempt_at = None
        return True
    except wa_client.WhatsAppError as Exc:
        Row.error_code = (Exc.code or "")[:20] or None
        Row.error_text = str(Exc)[:1000]
        GaveUp = Now - _ClockStart(Row, Now) >= GIVE_UP_AFTER
        if Exc.permanent or Exc.code == "ONLINE_PAYMENTS_OFF" or GaveUp:
            Row.status = "FAILED"
            Row.failed_at = Now
            Row.next_attempt_at = None
            if Exc.code == wa_client.NOT_ON_WHATSAPP and not Row.test_mode:
                _MarkNotOnWhatsApp(Db, Row.to_e164, str(Exc))
        else:
            Delay = RETRY_MINUTES[min(Row.attempts - 1, len(RETRY_MINUTES) - 1)]
            Row.status = "QUEUED"
            Row.next_attempt_at = Now + timedelta(minutes=Delay)
        return False
    except Exception as Exc:  # a bug or a missing record must not stop the queue
        logger.exception("WhatsApp message %s could not be prepared", Row.id)
        Row.status = "FAILED"
        Row.failed_at = Now
        Row.error_code = "PREPARE"
        Row.error_text = f"{Exc.__class__.__name__}: {Exc}"[:1000]
        Row.next_attempt_at = None
        return False


def SendDue(Db: Session, *, Client: wa_client.Client | None = None, Now: datetime | None = None, Limit: int = BATCH) -> int:
    """Send what is due now; returns how many went out."""
    Now = Now or _Now()
    if Client is None:
        if not wa_client.KeysReady():
            return 0
        Client = wa_client.GetClient()
    Holder = _Lock(Db)
    if not Holder:
        return 0
    try:
        Settings_ = outbox.GetSettings(Db)
        Db.commit()
        if not Settings_.enabled:
            return 0
        Quiet = QuietUntil(Settings_, Now)
        Due = (
            Db.query(WhatsAppMessage)
            .filter(WhatsAppMessage.status == "QUEUED", WhatsAppMessage.next_attempt_at <= Now)
            .order_by(WhatsAppMessage.next_attempt_at, WhatsAppMessage.created_at)
            .limit(Limit)
            .all()
        )
        Reached = _RecipientsLast24h(Db, Now)
        Cap = max(1, int(Settings_.daily_recipient_limit or 250))
        Sent = 0
        States = {State.name: State for State in Db.query(WhatsAppTemplateState).all()}
        for Row in Due:
            Template = wa_templates.Effective(Db, Row.template) or wa_templates.BY_NAME.get(Row.template)
            if not StillWanted(Db, Row):
                # 2026-12-03: paid or cancelled while its message waited: it
                # is not sent at all.
                Db.delete(Row)
                Db.commit()
                continue
            Deadline = SendBy(Row)
            if Deadline is not None and Now > Deadline:
                Row.status = "FAILED"
                Row.failed_at = Now
                Row.error_code = "TOO_LATE"
                Row.error_text = "Not sent: it could not go before its cut-off time, and would be out of date now."
                Row.next_attempt_at = None
                Db.commit()
                continue
            State = States.get(Row.template)
            if State is not None and State.status in REVIEW_STATUSES:
                # Meta is reviewing an edit of this template: the message waits
                # for the new wording (usually minutes), and gives up after a day.
                if Now - _ClockStart(Row, Now) >= GIVE_UP_AFTER:
                    Row.status = "FAILED"
                    Row.failed_at = Now
                    Row.error_code = "IN_REVIEW"
                    Row.error_text = "The template was with Meta for review for over a day."
                    Row.next_attempt_at = None
                else:
                    Row.next_attempt_at = Now + HOLD_FOR_REVIEW
                Db.commit()
                continue
            if Quiet is not None and Template is not None and not Template.quiet_hours_exempt:
                Row.next_attempt_at = Quiet
                Db.commit()
                continue
            if Row.to_e164 not in Reached and len(Reached) >= Cap:
                # Over Meta's daily limit on different numbers: try again in an hour.
                Row.next_attempt_at = Now + timedelta(hours=1)
                Db.commit()
                continue
            if _SendOne(Db, Row, Client, Now):
                Sent += 1
                Reached.add(Row.to_e164)
            Db.commit()
        return Sent
    except Exception:
        Db.rollback()
        raise
    finally:
        _Unlock(Holder)


def QueueCounts(Db: Session) -> dict[str, int]:
    return {Status: Count for Status, Count in Db.query(WhatsAppMessage.status, func.count(WhatsAppMessage.id)).group_by(WhatsAppMessage.status).all()}
