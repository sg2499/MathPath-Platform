"""Fee reminders on WhatsApp (2026-11-29, WhatsApp Release 1).

Once a day, from 10:00 India time, every unpaid invoice with a due date is
checked:

  due in 1 to 3 days        fee_due_reminder
  1 to 6 days overdue       fee_overdue_first
  7 to 14 days overdue      fee_overdue_second
  15 to 21 days overdue     fee_overdue_final

A student's invoices with the same due date go in one message. Each stage
is sent once per student per due date (the outbox key), so running the
check twice, or on two server workers, never sends twice, and a day the
server was down is made up the next day. An invoice overdue for more than
21 days is never reminded automatically: switching WhatsApp on does not
send old debts a burst of reminders.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.models import Student
from app.models.payments import PaymentInvoice
from app.services.whatsapp import events, outbox
from app.services.whatsapp.sender import INDIA

logger = logging.getLogger(__name__)

RUN_FROM_HOUR = 10
FINAL_PAY_WITHIN_DAYS = 7


def Stage(DueDate: date, Today: date) -> tuple[str, int] | None:
    """(template, days overdue) for an unpaid invoice due on DueDate."""
    Late = (Today - DueDate).days
    if -3 <= Late <= -1:
        return "fee_due_reminder", 0
    if 1 <= Late <= 6:
        return "fee_overdue_first", Late
    if 7 <= Late <= 14:
        return "fee_overdue_second", Late
    if 15 <= Late <= 21:
        return "fee_overdue_final", Late
    return None


def QueueReminders(Db: Session, *, Today: date | None = None) -> int:
    """Queue today's reminders; returns how many messages were queued."""
    from app.services.payments.receipts_service import InvoiceBalance

    Today = Today or datetime.now(INDIA).date()
    Settings_ = outbox.GetSettings(Db)
    if not Settings_.enabled:
        Db.commit()
        return 0
    Rows = (
        Db.query(PaymentInvoice)
        .filter(
            PaymentInvoice.status.in_(("PENDING", "PART_PAID")),
            PaymentInvoice.due_date.isnot(None),
            PaymentInvoice.due_date >= Today - timedelta(days=21),
            PaymentInvoice.due_date <= Today + timedelta(days=3),
        )
        .order_by(PaymentInvoice.invoice_number)
        .all()
    )
    Groups: dict[tuple[str, date], list[PaymentInvoice]] = defaultdict(list)
    for Invoice in Rows:
        if InvoiceBalance(Invoice) > 0 and Stage(Invoice.due_date, Today):
            Groups[(Invoice.student_id, Invoice.due_date)].append(Invoice)
    Queued = 0
    for (StudentId, DueDate), Invoices in sorted(Groups.items()):
        StudentRow = Db.get(Student, StudentId)
        if StudentRow is None or not StudentRow.is_active:
            continue
        Template, Late = Stage(DueDate, Today)
        Numbers = [Row.invoice_number for Row in Invoices]
        Params = {
            **events._Base(StudentRow),
            "amount_due": events.Rupees(sum(InvoiceBalance(Row) for Row in Invoices)),
            "due_date": events.DayText(DueDate),
            "invoice_nos": ", ".join(Numbers[:6]) + (f" and {len(Numbers) - 6} more" if len(Numbers) > 6 else ""),
            "days_overdue": str(Late),
            "pay_by_date": events.DayText(Today + timedelta(days=FINAL_PAY_WITHIN_DAYS)),
            "centre_phone": outbox.CentrePhone(Settings_),
            # 2026-12-03: read again by the sender as it sends, so a parent
            # who pays meanwhile is not reminded.
            "_invoice_ids": ",".join(Row.id for Row in Invoices),
        }
        try:
            with Db.begin_nested():
                Queued += len(outbox.Enqueue(Db, Template, StudentRow, Params, f"{Template}:{StudentId}:{DueDate.isoformat()}", ButtonStudentId=StudentId))
        except Exception:
            logger.exception("WhatsApp reminder for %s could not be queued", StudentId)
    Db.commit()
    return Queued


def ReminderTimeReached(Now: datetime | None = None) -> bool:
    Local = (Now or datetime.now(timezone.utc)).astimezone(INDIA)
    return Local.hour >= RUN_FROM_HOUR
