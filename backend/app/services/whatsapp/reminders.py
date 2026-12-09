"""Fee reminders on WhatsApp (2026-12-09, Shailesh).

"their should ideally be 2 reminders one after the 15th of every month which
would be the first reminder and the second which would be the final reminder
on 25th of every month where the fees becomes over due ... make sure no
reminder messages are sent to the parents if they have already paid the
fees". Monthly fees are invoiced on the 1st and due on the 15th.

  16th   fee_overdue_first   to every family that still owes an invoice due
                             by the 15th
  25th   fee_overdue_final   to every family that still owes an invoice due
                             before the 25th

One message per student names everything still owed (older months too). On
those days the list is made from 10:00 India time and waits until 17:00, so
the office has the day to record UPI, bank and cash payments: Payments Home
shows it, and the office can take a family off it (Don't Send) when it knows
they have paid. As each message goes, the sender reads the invoices again: a
family that has paid everything is not sent anything, and one that paid part
of what was owed is reminded only of the rest. Demo students and inactive
students are never reminded. No late fee is ever mentioned (that is applied
by hand).

Each student gets each reminder once a month (the outbox key), so running
the job twice, or on two server workers, never sends twice. A reminder day
the server missed is not made up later.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.models.models import Student
from app.models.payments import PaymentInvoice
from app.services.demo_students import IsDemoStudent
from app.services.whatsapp import events, outbox
from app.services.whatsapp.sender import INDIA

logger = logging.getLogger(__name__)

RUN_FROM_HOUR = 10
SEND_AT = (17, 0)
# Kept for scripts/dec3_cleanup_and_resend.py (the 3 Dec resend).
FINAL_PAY_WITHIN_DAYS = 7
REMINDER_DAYS = {16: "fee_overdue_first", 25: "fee_overdue_final"}
REMINDER_TEMPLATES = tuple(REMINDER_DAYS.values())


def Stage(Today: date) -> str | None:
    """The reminder sent on this day of the month, if any."""
    return REMINDER_DAYS.get(Today.day)


def SendTime(Today: date) -> datetime:
    return datetime(Today.year, Today.month, Today.day, SEND_AT[0], SEND_AT[1], tzinfo=INDIA)


def OwedParams(Invoices: list[PaymentInvoice], Today: date) -> dict[str, str]:
    """What a reminder says about the invoices still owed (read again by the
    sender as it sends)."""
    from app.services.payments.receipts_service import InvoiceBalance

    Ordered = sorted(Invoices, key=lambda Row: (Row.due_date or Today, Row.invoice_number))
    Oldest = Ordered[0].due_date or Today
    Numbers = [Row.invoice_number for Row in Ordered]
    return {
        "amount_due": events.Rupees(sum(InvoiceBalance(Row) for Row in Ordered)),
        "due_date": events.DayText(Oldest),
        "invoice_nos": ", ".join(Numbers[:6]) + (f" and {len(Numbers) - 6} more" if len(Numbers) > 6 else ""),
        "days_overdue": str(max(0, (Today - Oldest).days)),
        # The final reminder asks for the dues by the 25th itself.
        "pay_by_date": events.DayText(Today),
        "_invoice_ids": ",".join(Row.id for Row in Ordered),
    }


def Owed(Db: Session, Today: date) -> dict[str, list[PaymentInvoice]]:
    """Every student's unpaid invoices that were due before today."""
    from app.services.payments.receipts_service import InvoiceBalance

    Rows = (
        Db.query(PaymentInvoice)
        .filter(
            PaymentInvoice.status.in_(("PENDING", "PART_PAID")),
            PaymentInvoice.due_date.isnot(None),
            PaymentInvoice.due_date < Today,
        )
        .order_by(PaymentInvoice.invoice_number)
        .all()
    )
    By: dict[str, list[PaymentInvoice]] = defaultdict(list)
    for Invoice in Rows:
        if InvoiceBalance(Invoice) > 0:
            By[Invoice.student_id].append(Invoice)
    return By


def Remindable(StudentRow: Student | None) -> bool:
    return StudentRow is not None and bool(StudentRow.is_active) and not IsDemoStudent(StudentRow)


def QueueReminders(Db: Session, *, Today: date | None = None) -> int:
    """Make today's reminder list (on the 16th and the 25th); the messages
    wait until 17:00. Returns how many messages were queued."""
    Today = Today or datetime.now(INDIA).date()
    Template = Stage(Today)
    Settings_ = outbox.GetSettings(Db)
    if Template is None or not Settings_.enabled:
        Db.commit()
        return 0
    GoesAt = max(SendTime(Today).astimezone(timezone.utc), datetime.now(timezone.utc))
    Queued = 0
    for StudentId, Invoices in sorted(Owed(Db, Today).items()):
        StudentRow = Db.get(Student, StudentId)
        if not Remindable(StudentRow):
            continue
        Params = {**events._Base(StudentRow), **OwedParams(Invoices, Today), "centre_phone": outbox.CentrePhone(Settings_)}
        try:
            with Db.begin_nested():
                Queued += len(outbox.Enqueue(Db, Template, StudentRow, Params, f"{Template}:{StudentId}:{Today:%Y-%m}",
                                             ButtonStudentId=StudentId, GoesAt=GoesAt))
        except Exception:
            logger.exception("WhatsApp reminder for %s could not be queued", StudentId)
    Db.commit()
    return Queued


def ReminderTimeReached(Now: datetime | None = None) -> bool:
    Local = (Now or datetime.now(timezone.utc)).astimezone(INDIA)
    return Local.hour >= RUN_FROM_HOUR
