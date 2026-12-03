"""The payments check (2026-12-03, Shailesh: "make sure no other
discrepancies as such is encountered").

Finds anything the rules say cannot happen. Payments Home runs it by itself
(at most every 10 minutes) and lists what it finds under Needs Attention;
`scripts/payments_integrity_check.py` runs it on the server. Read-only.

  1. invoices part-paid (paid something, still owe something);
  2. money held (a receipt's money on no invoice and not given back);
  3. invoices whose stored paid / discount / status do not match their live
     payments;
  4. receipts whose method lines do not add up to the receipt;
  5. live payments on a cancelled invoice, or from a cancelled receipt;
  6. more than one live monthly invoice for the same student and month.

Held money (2) is allowed (it is used on dues or given back, see Home) and
is listed for completeness; everything else is a fault.
"""
from __future__ import annotations

import logging
import time
from collections import defaultdict
from threading import Lock
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import PaymentAllocation, PaymentInvoice, PaymentMethodLine, PaymentReceipt, Student
from app.services.payments.money import FormatIndianRupees

logger = logging.getLogger(__name__)

PART_PAID = "1. Part-paid invoices"
HELD = "2. Money held"
STORED = "3. Stored figures differ from the payments"
LINES = "4. Method lines do not add up"
ON_CANCELLED_INVOICE = "5. Live payments on a cancelled invoice"
FROM_CANCELLED_RECEIPT = "5. Live allocations from a cancelled receipt"
DUPLICATE_MONTH = "6. More than one monthly invoice for a month"
FAULTS = (PART_PAID, STORED, LINES, ON_CANCELLED_INVOICE, FROM_CANCELLED_RECEIPT, DUPLICATE_MONTH)

PLAIN = {
    PART_PAID: ("part-paid invoice", "part-paid invoices"),
    STORED: ("invoice whose totals do not match its payments", "invoices whose totals do not match their payments"),
    LINES: ("receipt whose payment methods do not add up", "receipts whose payment methods do not add up"),
    ON_CANCELLED_INVOICE: ("cancelled invoice that still has payments on it", "cancelled invoices that still have payments on them"),
    FROM_CANCELLED_RECEIPT: ("cancelled receipt still paying an invoice", "cancelled receipts still paying invoices"),
    DUPLICATE_MONTH: ("student with two monthly invoices for one month", "students with two monthly invoices for one month"),
}


_WORDS = {"PAID": "paid", "PART_PAID": "part-paid", "PENDING": "unpaid", "CANCELLED": "cancelled"}


def Check(Db: Session) -> dict[str, list[str]]:
    from app.services.payments.receipts_service import _AllocatedByPayment

    Problems: dict[str, list[str]] = defaultdict(list)
    Codes = dict(Db.query(Student.id, Student.student_code).all())

    def _Code(StudentId: str) -> str:
        return Codes.get(StudentId) or StudentId

    Live: dict[str, tuple[int, int]] = {}
    for InvoiceId, Amount, Discount in (
        Db.query(PaymentAllocation.invoice_id, func.sum(PaymentAllocation.amount_paise), func.sum(PaymentAllocation.discount_paise))
        .join(PaymentReceipt, PaymentAllocation.payment_id == PaymentReceipt.id)
        .filter(PaymentAllocation.released_at.is_(None), PaymentReceipt.status == "RECORDED")
        .group_by(PaymentAllocation.invoice_id)
        .all()
    ):
        Live[InvoiceId] = (int(Amount or 0), int(Discount or 0))
    for Invoice in Db.query(PaymentInvoice).all():
        Paid, Discount = Live.get(Invoice.id, (0, 0))
        Code = _Code(Invoice.student_id)
        if Invoice.status == "CANCELLED":
            if Paid or Discount:
                Problems[ON_CANCELLED_INVOICE].append(f"{Invoice.invoice_number} ({Code}) {FormatIndianRupees(Paid + Discount)}")
            continue
        Settled = Paid + Discount
        Expected = "PAID" if Settled >= Invoice.amount_paise else ("PART_PAID" if Settled > 0 else "PENDING")
        if Settled and Settled < Invoice.amount_paise:
            Problems[PART_PAID].append(f"{Invoice.invoice_number} ({Code}): {FormatIndianRupees(Settled)} of {FormatIndianRupees(Invoice.amount_paise)}")
        if (Invoice.paid_paise or 0) != Paid or (Invoice.discount_paise or 0) != Discount or Invoice.status != Expected:
            Problems[STORED].append(
                f"{Invoice.invoice_number} ({Code}): shows {_WORDS.get(Invoice.status, Invoice.status)} {FormatIndianRupees(Invoice.paid_paise or 0)}, "
                f"payments say {_WORDS.get(Expected, Expected)} {FormatIndianRupees(Paid)}"
            )
    Receipts = Db.query(PaymentReceipt.id, PaymentReceipt.receipt_number, PaymentReceipt.student_id, PaymentReceipt.amount_paise).filter(PaymentReceipt.status == "RECORDED").all()
    Used = _AllocatedByPayment(Db, [Row[0] for Row in Receipts])
    LineTotals = dict(
        Db.query(PaymentMethodLine.payment_id, func.sum(PaymentMethodLine.amount_paise))
        .join(PaymentReceipt, PaymentMethodLine.payment_id == PaymentReceipt.id)
        .filter(PaymentReceipt.status == "RECORDED")
        .group_by(PaymentMethodLine.payment_id)
        .all()
    )
    for PaymentId, Number, StudentId, Amount in Receipts:
        Spare = Amount - Used.get(PaymentId, 0)
        if Spare > 0:
            Problems[HELD].append(f"{Number} ({_Code(StudentId)}): {FormatIndianRupees(Spare)}")
        Lines = int(LineTotals.get(PaymentId) or 0)
        if Lines != Amount:
            Problems[LINES].append(f"{Number}: lines {FormatIndianRupees(Lines)}, receipt {FormatIndianRupees(Amount)}")
    for Number, StudentId in (
        Db.query(PaymentReceipt.receipt_number, PaymentReceipt.student_id)
        .join(PaymentAllocation, PaymentAllocation.payment_id == PaymentReceipt.id)
        .filter(PaymentReceipt.status == "CANCELLED", PaymentAllocation.released_at.is_(None))
        .distinct()
        .all()
    ):
        Problems[FROM_CANCELLED_RECEIPT].append(f"{Number} ({_Code(StudentId)})")
    for StudentId, Period, Count in (
        Db.query(PaymentInvoice.student_id, PaymentInvoice.period_key, func.count(PaymentInvoice.id))
        .filter(PaymentInvoice.billing_type == "MONTHLY", PaymentInvoice.status != "CANCELLED", PaymentInvoice.period_key.isnot(None))
        .group_by(PaymentInvoice.student_id, PaymentInvoice.period_key)
        .having(func.count(PaymentInvoice.id) > 1)
        .all()
    ):
        Problems[DUPLICATE_MONTH].append(f"{_Code(StudentId)} {Period}: {Count}")
    return dict(Problems)


_Cache: dict[str, Any] = {"at": 0.0, "value": None}
_CacheLock = Lock()
CACHE_SECONDS = 600


def ForgetCheck() -> None:
    with _CacheLock:
        _Cache["at"] = 0.0


def HomeAttention(Db: Session) -> list[dict[str, Any]]:
    """The faults (not held money) for Payments Home, checked at most every
    10 minutes. Never raises: Home must always open."""
    with _CacheLock:
        if _Cache["value"] is not None and time.monotonic() - _Cache["at"] < CACHE_SECONDS:
            return _Cache["value"]
    try:
        Problems = Check(Db)
    except Exception:
        Db.rollback()
        logger.exception("Payments check failed")
        return []
    Items = []
    for Key in FAULTS:
        Found = Problems.get(Key) or []
        if Found:
            One, Many = PLAIN[Key]
            Items.append({"key": Key, "count": len(Found), "text": f"{len(Found)} {One if len(Found) == 1 else Many}", "examples": Found[:3]})
    if Items:
        logger.error("Payments check found: %s", "; ".join(f"{Item['key']}: {Item['count']}" for Item in Items))
    with _CacheLock:
        _Cache["at"] = time.monotonic()
        _Cache["value"] = Items
    return Items
