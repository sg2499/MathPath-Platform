"""Payment events -> WhatsApp messages (2026-11-29, WhatsApp Release 1).

Each function here is called by the payment code at the moment the event
happens, inside the same database transaction, and only queues rows in
the outbox (see outbox.py). Every call runs inside its own savepoint and
catches every error: a problem with WhatsApp can never stop an invoice,
a payment or a cancellation from being saved.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Callable

from sqlalchemy.orm import Session

from app.models.models import Student
from app.models.whatsapp import WhatsAppMessage
from app.models.payments import OnlinePaymentOrder, PaymentAllocation, PaymentInvoice, PaymentInvoiceLine, PaymentMethodLine, PaymentReceipt
from app.services.payments.money import FormatIndianRupees
from app.services.whatsapp import outbox
from app.services.whatsapp.sender import INDIA

logger = logging.getLogger(__name__)


def _Safely(Db: Session, What: str, Work: Callable[[], None]) -> None:
    try:
        with Db.begin_nested():
            Work()
    except Exception:  # never let WhatsApp break a payment
        logger.exception("WhatsApp: could not queue %s", What)


def Rupees(Paise: int) -> str:
    """110000 -> '1,100.00' (the template already has the ₹ sign)."""
    return FormatIndianRupees(int(Paise or 0)).replace("₹", "")


def DayText(Value: date | datetime | None) -> str:
    if Value is None:
        return ""
    if isinstance(Value, datetime):
        Value = (Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)).astimezone(INDIA).date()
    return f"{Value.day} {Value.strftime('%b %Y')}"


def TimeText(Value: datetime) -> str:
    Local = Value.astimezone(INDIA)
    Hour = Local.hour % 12 or 12
    return f"{DayText(Local)}, {Hour}:{Local.minute:02d} {'am' if Local.hour < 12 else 'pm'}"


def StudentName(StudentRow: Student) -> str:
    return ((StudentRow.user.full_name if StudentRow.user else "") or StudentRow.student_code or "").strip()


def StudentBalanceDue(Db: Session, StudentId: str) -> int:
    from app.services.payments.receipts_service import InvoiceBalance

    Db.flush()
    return sum(
        InvoiceBalance(Row)
        for Row in Db.query(PaymentInvoice).filter(PaymentInvoice.student_id == StudentId, PaymentInvoice.status != "CANCELLED").all()
    )


def InvoiceItems(Db: Session, Invoice: PaymentInvoice) -> str:
    from app.services.payments.invoices_service import PeriodLabel

    Names = [Name for (Name,) in Db.query(PaymentInvoiceLine.name).filter(PaymentInvoiceLine.invoice_id == Invoice.id).order_by(PaymentInvoiceLine.line_no).all()]
    Names = list(dict.fromkeys(Name.strip() for Name in Names if Name and Name.strip()))
    if len(Names) > 1:
        Text = ", ".join(Names[:4]) + (f" and {len(Names) - 4} more" if len(Names) > 4 else "")
    else:
        Text = (Names[0] if Names else Invoice.fee_name) or "Fee"
        Period = PeriodLabel(Invoice.billing_month, Invoice.billing_year)
        if Period and Period not in Text:
            Text = f"{Text}, {Period}"
    return Text[:200]


def _Base(StudentRow: Student) -> dict[str, str]:
    return {"student_name": StudentName(StudentRow), "student_id": StudentRow.student_code or ""}


def _PaidHow(Db: Session, Payment: PaymentReceipt) -> str:
    from app.services.payments.receipts_service import PaidHow

    Methods = [Row.method for Row in Db.query(PaymentMethodLine.method).filter(PaymentMethodLine.payment_id == Payment.id).order_by(PaymentMethodLine.line_order).all()]
    return PaidHow(Payment.channel, Methods)


def _AgainstText(Db: Session, Payment: PaymentReceipt) -> str:
    Rows = (
        Db.query(PaymentInvoice.invoice_number, PaymentAllocation.amount_paise)
        .join(PaymentInvoice, PaymentAllocation.invoice_id == PaymentInvoice.id)
        .filter(PaymentAllocation.payment_id == Payment.id, PaymentAllocation.released_at.is_(None))
        .order_by(PaymentInvoice.invoice_number)
        .all()
    )
    Numbers = list(dict.fromkeys(Number for Number, _ in Rows))
    Advance = max(0, Payment.amount_paise - sum(int(Amount or 0) for _, Amount in Rows))
    if not Numbers:
        return "Held for the next invoice"
    Text = ", ".join(Numbers[:6]) + (f" and {len(Numbers) - 6} more" if len(Numbers) > 6 else "")
    return f"{Text} (₹{Rupees(Advance)} held)" if Advance > 0 else Text


# ---------------------------------------------------------------------------
# The events
# ---------------------------------------------------------------------------

def InvoicesIssued(Db: Session, InvoiceIdsByStudent: dict[str, list[str]], *, DemoToTestPhones: bool = False) -> None:
    def Work() -> None:
        for StudentId in sorted(InvoiceIdsByStudent):
            StudentRow = Db.get(Student, StudentId)
            if StudentRow is None:
                continue
            Invoices = Db.query(PaymentInvoice).filter(PaymentInvoice.id.in_(InvoiceIdsByStudent[StudentId])).order_by(PaymentInvoice.invoice_number).all()
            from app.services.payments.receipts_service import InvoiceBalance

            for Invoice in Invoices:
                # An invoice settled the moment it is raised (paid at the
                # counter, or from advance) gets no "please pay" message; the
                # money receipt names it instead.
                if Invoice.status == "CANCELLED" or InvoiceBalance(Invoice) <= 0:
                    continue
                outbox.Enqueue(
                    Db, "invoice_issued", StudentRow,
                    {**_Base(StudentRow), "invoice_no": Invoice.invoice_number, "invoice_items": InvoiceItems(Db, Invoice),
                     "amount": Rupees(Invoice.amount_paise), "due_date": DayText(Invoice.due_date or Invoice.invoice_date)},
                    f"invoice:{Invoice.id}",
                    DocumentKind="INVOICE", DocumentRefId=Invoice.id, ButtonStudentId=StudentRow.id, DemoToTestPhones=DemoToTestPhones,
                )

    _Safely(Db, "invoice_issued", Work)


def ReceiptParams(Db: Session, Payment: PaymentReceipt, StudentRow: Student) -> dict[str, str]:
    """The receipt message's fields, as the receipt now stands (read again by
    the sender as it sends, so an edit in the 5 minutes is included)."""
    return {**_Base(StudentRow), "amount": Rupees(Payment.amount_paise), "payment_date": DayText(Payment.payment_date),
            "payment_mode": _PaidHow(Db, Payment), "receipt_no": Payment.receipt_number, "invoice_nos": _AgainstText(Db, Payment),
            "balance_due": Rupees(StudentBalanceDue(Db, StudentRow.id))}


def PaymentRecorded(Db: Session, Payment: PaymentReceipt) -> None:
    def Work() -> None:
        StudentRow = Db.get(Student, Payment.student_id)
        if StudentRow is None or Payment.status != "RECORDED":
            return
        outbox.Enqueue(
            Db, "payment_receipt", StudentRow,
            ReceiptParams(Db, Payment, StudentRow),
            f"receipt:{Payment.id}",
            DocumentKind="RECEIPT", DocumentRefId=Payment.id,
        )

    _Safely(Db, "payment_receipt", Work)


def OnlinePaymentFailed(Db: Session, Order: OnlinePaymentOrder) -> None:
    def Work() -> None:
        StudentRow = Db.get(Student, Order.student_id)
        if StudentRow is None:
            return
        Settings_ = outbox.GetSettings(Db)
        outbox.Enqueue(
            Db, "online_payment_failed", StudentRow,
            {**_Base(StudentRow), "amount": Rupees(Order.amount_paise), "attempt_time": TimeText(datetime.now(INDIA)),
             "payment_ref": Order.razorpay_order_id, "centre_phone": outbox.CentrePhone(Settings_)},
            f"online_failed:{Order.id}",
            ButtonStudentId=StudentRow.id,
        )

    _Safely(Db, "online_payment_failed", Work)


def _Withdraw(Db: Session, Key: str) -> bool:
    """Drops the event's messages that have not gone yet (they wait a few
    minutes). Returns True when one did reach Meta."""
    Rows = Db.query(WhatsAppMessage).filter(WhatsAppMessage.event_key.in_([Key, f"test:{Key}"])).all()
    Went = any(Row.sent_at is not None for Row in Rows)
    for Row in Rows:
        if Row.status == "QUEUED" and Row.sent_at is None:
            Db.delete(Row)
    Db.flush()
    return Went


def _Waiting(Db: Session, Key: str) -> bool:
    """The event's message is still waiting to go (nothing reached Meta)."""
    Rows = Db.query(WhatsAppMessage.status, WhatsAppMessage.sent_at).filter(WhatsAppMessage.event_key.in_([Key, f"test:{Key}"])).all()
    return bool(Rows) and all(Status == "QUEUED" and Sent is None for Status, Sent in Rows)


def WithdrawInvoiceMessages(Db: Session, Invoice: PaymentInvoice) -> bool:
    """2026-12-03: drops the invoice's "invoice issued" messages that have not
    gone yet (they wait 10 minutes). Returns True when one did reach Meta, so
    the parent needs the cancellation."""
    return _Withdraw(Db, f"invoice:{Invoice.id}")


def InvoiceCancelled(Db: Session, Invoice: PaymentInvoice) -> None:
    def Work() -> None:
        StudentRow = Db.get(Student, Invoice.student_id)
        if StudentRow is None:
            return
        # Cancelled before its message went: the parent hears nothing at all.
        if not WithdrawInvoiceMessages(Db, Invoice):
            return
        outbox.Enqueue(
            Db, "invoice_cancelled", StudentRow,
            {**_Base(StudentRow), "invoice_no": Invoice.invoice_number, "invoice_date": DayText(Invoice.invoice_date),
             "amount": Rupees(Invoice.amount_paise), "balance_due": Rupees(StudentBalanceDue(Db, StudentRow.id))},
            f"invoice_cancelled:{Invoice.id}",
        )

    _Safely(Db, "invoice_cancelled", Work)


def ReceiptCancelled(Db: Session, Payment: PaymentReceipt) -> None:
    def Work() -> None:
        StudentRow = Db.get(Student, Payment.student_id)
        if StudentRow is None:
            return
        # 2026-12-03: cancelled before its receipt went (receipts wait 5
        # minutes): the parent hears nothing at all.
        if not _Withdraw(Db, f"receipt:{Payment.id}"):
            return
        outbox.Enqueue(
            Db, "receipt_cancelled", StudentRow,
            {**_Base(StudentRow), "receipt_no": Payment.receipt_number, "receipt_date": DayText(Payment.payment_date),
             "amount": Rupees(Payment.amount_paise), "balance_due": Rupees(StudentBalanceDue(Db, StudentRow.id)),
             "centre_phone": outbox.CentrePhone(outbox.GetSettings(Db))},
            f"receipt_cancelled:{Payment.id}",
        )

    _Safely(Db, "receipt_cancelled", Work)


def ReceiptCorrected(Db: Session, Payment: PaymentReceipt) -> None:
    def Work() -> None:
        StudentRow = Db.get(Student, Payment.student_id)
        if StudentRow is None or Payment.status != "RECORDED":
            return
        # 2026-12-03: edited before its receipt went: that one message goes
        # with the corrected figures (the sender reads them as it sends), and
        # no "receipt corrected" follows.
        if _Waiting(Db, f"receipt:{Payment.id}"):
            return
        Stamp = (Payment.edited_at or datetime.now(INDIA)).strftime("%Y%m%d%H%M%S%f")
        outbox.Enqueue(
            Db, "receipt_corrected", StudentRow,
            {**_Base(StudentRow), "receipt_no": Payment.receipt_number, "amount": Rupees(Payment.amount_paise),
             "payment_mode": _PaidHow(Db, Payment), "payment_date": DayText(Payment.payment_date),
             "balance_due": Rupees(StudentBalanceDue(Db, StudentRow.id))},
            f"receipt_corrected:{Payment.id}:{Stamp}",
            DocumentKind="RECEIPT", DocumentRefId=Payment.id,
        )

    _Safely(Db, "receipt_corrected", Work)
