"""Payments Phase 3 (2026-10-08): payments received at the counter, money
receipts, advances and each student's account.

  * RecordPayment -- tick invoices, split methods with references, optional
    discount (with a reason). Numbered MP-MRCPT-xxx. Since 3 Dec 2026
    (Shailesh: "either the parent pays it completely or does not") every
    ticked invoice is paid in full, and the money received must equal what
    is due on them: no part payments, and no extra kept as advance.
  * EditPayment -- everything can be changed, with a reason; the receipt
    keeps its number and the history keeps before and after.
  * CancelPayment -- with a reason; the receipt stays, marked Cancelled.
  * Advance -- a payment's money not applied to any invoice (only old
    payments carry any). It is applied only where it pays a whole invoice
    (oldest payment first, oldest invoice first), never part of one.

What an invoice has received is always worked out again from its live
allocations (RecomputeInvoice), never adjusted by hand, so it cannot drift.

Concurrency: every change locks the student's row first (then the
invoices), so two admins working on the same student at once are run one
after the other and can never overpay an invoice or spend one advance
twice. A double click is caught by the idempotency key.
"""
from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import (
    Level,
    PaymentAllocation,
    PaymentCentre,
    PaymentInvoice,
    PaymentMethodLine,
    PaymentNumberSequence,
    PaymentReceipt,
    PaymentRefund,
    Student,
    User,
)
from app.services.payments.audit import WritePaymentAudit
from app.services.payments.money import MAX_AMOUNT_PAISE, FormatIndianRupees, PaiseToRupeesString
from app.services.payments.numbering import EnsureNumberSequences, FormatDocumentNumber, TakeNextNumberFor

logger = logging.getLogger(__name__)

METHOD_LABELS = {
    "CASH": "Cash",
    "UPI": "UPI",
    "CHEQUE": "Cheque",
    "NET_BANKING": "Net Banking",
    # 2026-12-02: NEFT, IMPS or RTGS into the bank account on the invoice.
    "BANK_TRANSFER": "Bank Transfer",
    "CREDIT_CARD": "Credit Card",
    "DEBIT_CARD": "Debit Card",
    "RAZORPAY": "Razorpay",
    "OTHERS": "Others",
}
COUNTER_METHODS = ("CASH", "UPI", "CHEQUE", "NET_BANKING", "BANK_TRANSFER", "CREDIT_CARD", "DEBIT_CARD", "OTHERS")
REFERENCE_REQUIRED = ("UPI", "CHEQUE", "NET_BANKING", "BANK_TRANSFER")
MAX_METHOD_LINES = 6
MAX_ALLOCATIONS = 60
MAX_RECEIPTS_PER_PDF = 500
STATUS_LABELS = {"RECORDED": "Received", "CANCELLED": "Cancelled"}
STAFF_ROLES = ("SUPER_ADMIN", "ADMIN")


def _Today() -> date:
    from app.services.payments.invoices_service import TodayInIndia

    return TodayInIndia()


def _Paise(Value: Any, Label: str, *, AllowZero: bool = True) -> int:
    if isinstance(Value, bool):
        api_error(422, "AMOUNT_INVALID", f"{Label} is not a valid amount.")
    try:
        Number = int(Value)
    except (TypeError, ValueError):
        api_error(422, "AMOUNT_INVALID", f"{Label} is not a valid amount.")
    if isinstance(Value, float) and Value != Number:
        api_error(422, "AMOUNT_INVALID", f"{Label} is not a valid amount.")
    if Number < 0:
        api_error(422, "AMOUNT_NEGATIVE", f"{Label} cannot be negative.")
    if Number == 0 and not AllowZero:
        api_error(422, "AMOUNT_ZERO", f"{Label} must be more than zero.")
    if Number > MAX_AMOUNT_PAISE:
        api_error(422, "AMOUNT_TOO_LARGE", f"{Label} is too large.")
    return Number


def _Clean(Value: Any, Limit: int) -> str | None:
    Text = re.sub(r"\s+", " ", str(Value or "")).strip()
    return Text[:Limit] or None


# ----------------------------------------------------------------------------
# Live sums
# ----------------------------------------------------------------------------

def _LiveAllocationsQuery(db: Session):
    return (
        db.query(PaymentAllocation)
        .join(PaymentReceipt, PaymentAllocation.payment_id == PaymentReceipt.id)
        .filter(PaymentAllocation.released_at.is_(None), PaymentReceipt.status == "RECORDED")
    )


def RecomputeInvoice(db: Session, Invoice: PaymentInvoice) -> None:
    """paid / discount / status from the invoice's live allocations."""
    db.flush()
    Paid, Discount = (
        _LiveAllocationsQuery(db)
        .filter(PaymentAllocation.invoice_id == Invoice.id)
        .with_entities(func.coalesce(func.sum(PaymentAllocation.amount_paise), 0), func.coalesce(func.sum(PaymentAllocation.discount_paise), 0))
        .one()
    )
    Invoice.paid_paise = int(Paid or 0)
    Invoice.discount_paise = int(Discount or 0)
    if Invoice.status != "CANCELLED":
        Settled = Invoice.paid_paise + Invoice.discount_paise
        Invoice.status = "PAID" if Settled >= Invoice.amount_paise else ("PART_PAID" if Settled > 0 else "PENDING")
        if Invoice.status == "PART_PAID" and not ALLOW_OLD_STYLE_PAYMENTS:
            # 2026-12-03: cannot happen by the rules; logged here, and the
            # payments check lists it on Home.
            logger.error("Invoice %s became part-paid (%s of %s)", Invoice.invoice_number, Settled, Invoice.amount_paise)
    db.flush()


def InvoiceBalance(Invoice: PaymentInvoice) -> int:
    if Invoice.status == "CANCELLED":
        return 0
    return max(0, Invoice.amount_paise - (Invoice.paid_paise or 0) - (Invoice.discount_paise or 0))


def _AllocatedByPayment(db: Session, PaymentIds: list[str]) -> dict[str, int]:
    """What of each payment is spoken for: on invoices (live allocations), or
    given back (refunds of held money, 2026-12-03). The rest is held money."""
    if not PaymentIds:
        return {}
    Result: dict[str, int] = defaultdict(int)
    for PaymentId, Total in (
        db.query(PaymentAllocation.payment_id, func.coalesce(func.sum(PaymentAllocation.amount_paise), 0))
        .filter(PaymentAllocation.payment_id.in_(PaymentIds), PaymentAllocation.released_at.is_(None))
        .group_by(PaymentAllocation.payment_id)
        .all()
    ):
        Result[PaymentId] += int(Total or 0)
    for PaymentId, Total in (
        db.query(PaymentRefund.payment_id, func.coalesce(func.sum(PaymentRefund.amount_paise), 0))
        .filter(PaymentRefund.payment_id.in_(PaymentIds))
        .group_by(PaymentRefund.payment_id)
        .all()
    ):
        Result[PaymentId] += int(Total or 0)
    return dict(Result)


# 2026-12-03: part payments and money kept as advance are refused. Only code
# that rebuilds old-platform history (and tests that build such history) may
# switch this on; nothing a user does reaches it.
ALLOW_OLD_STYLE_PAYMENTS = False


def AdvanceRemaining(db: Session, Payment: PaymentReceipt) -> int:
    if Payment.status != "RECORDED":
        return 0
    return max(0, Payment.amount_paise - _AllocatedByPayment(db, [Payment.id]).get(Payment.id, 0))


def _PaymentsWithAdvance(db: Session, StudentId: str) -> list[tuple[PaymentReceipt, int]]:
    Payments = (
        db.query(PaymentReceipt)
        .filter(PaymentReceipt.student_id == StudentId, PaymentReceipt.status == "RECORDED")
        .order_by(PaymentReceipt.payment_date.asc(), PaymentReceipt.created_at.asc(), PaymentReceipt.receipt_number.asc())
        .all()
    )
    Allocated = _AllocatedByPayment(db, [Row.id for Row in Payments])
    return [(Row, Row.amount_paise - Allocated.get(Row.id, 0)) for Row in Payments if Row.amount_paise - Allocated.get(Row.id, 0) > 0]


def StudentAdvanceBalance(db: Session, StudentId: str) -> int:
    return sum(Left for _, Left in _PaymentsWithAdvance(db, StudentId))


def AdvanceBalances(db: Session, StudentIds: list[str]) -> dict[str, int]:
    """Advance per student, for many students in two queries."""
    if not StudentIds:
        return {}
    Payments = (
        db.query(PaymentReceipt.id, PaymentReceipt.student_id, PaymentReceipt.amount_paise)
        .filter(PaymentReceipt.student_id.in_(StudentIds), PaymentReceipt.status == "RECORDED")
        .all()
    )
    Allocated = _AllocatedByPayment(db, [Row[0] for Row in Payments])
    Result: dict[str, int] = defaultdict(int)
    for PaymentId, StudentId, Amount in Payments:
        Result[StudentId] += max(0, Amount - Allocated.get(PaymentId, 0))
    return {Key: Value for Key, Value in Result.items() if Value > 0}


def _LockStudent(db: Session, StudentId: str) -> Student:
    StudentRow = db.query(Student).filter(Student.id == StudentId).with_for_update().first()
    if not StudentRow:
        api_error(404, "STUDENT_NOT_FOUND", "That student was not found.")
    return StudentRow


# ----------------------------------------------------------------------------
# Advance
# ----------------------------------------------------------------------------

def PlanAdvance(Advances: list[int], Balances: list[int]) -> list[tuple[int, int, int]]:
    """FIFO, whole invoices only: (advance index, invoice index, amount)
    applications. 2026-12-03: advance never pays part of an invoice (it left
    December invoices part-paid for two students); it stops at the first
    invoice it cannot pay in full."""
    Plan = []
    Left = list(Advances)
    Need = list(Balances)
    AdvanceIndex = 0
    for InvoiceIndex in range(len(Need)):
        if Need[InvoiceIndex] <= 0:
            continue
        if sum(Left[AdvanceIndex:]) < Need[InvoiceIndex] and not ALLOW_OLD_STYLE_PAYMENTS:
            break
        while Need[InvoiceIndex] > 0 and AdvanceIndex < len(Left):
            Take = min(Left[AdvanceIndex], Need[InvoiceIndex])
            if Take > 0:
                Plan.append((AdvanceIndex, InvoiceIndex, Take))
                Left[AdvanceIndex] -= Take
                Need[InvoiceIndex] -= Take
            if Left[AdvanceIndex] == 0:
                AdvanceIndex += 1
    return Plan


def ApplyAdvance(db: Session, *, StudentId: str, Actor: User | None, InvoiceIds: list[str] | None = None, LockStudent: bool = True) -> int:
    """Applies the student's advance to their unpaid invoices (the given ones,
    or all), oldest invoice first. Never commits. Returns paise applied."""
    if LockStudent:
        _LockStudent(db, StudentId)
    Sources = _PaymentsWithAdvance(db, StudentId)
    if not Sources:
        return 0
    Query = db.query(PaymentInvoice).filter(
        PaymentInvoice.student_id == StudentId, PaymentInvoice.status.in_(("PENDING", "PART_PAID"))
    )
    if InvoiceIds is not None:
        if not InvoiceIds:
            return 0
        Query = Query.filter(PaymentInvoice.id.in_(InvoiceIds))
    Invoices = Query.order_by(PaymentInvoice.invoice_date.asc(), PaymentInvoice.invoice_number.asc()).with_for_update().all()
    Balances = [InvoiceBalance(Row) for Row in Invoices]
    Plan = PlanAdvance([Left for _, Left in Sources], Balances)
    if not Plan:
        return 0
    Applied = 0
    Touched: dict[str, PaymentInvoice] = {}
    PerPayment: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for SourceIndex, InvoiceIndex, Amount in Plan:
        Payment = Sources[SourceIndex][0]
        Invoice = Invoices[InvoiceIndex]
        db.add(PaymentAllocation(payment_id=Payment.id, invoice_id=Invoice.id, amount_paise=Amount, discount_paise=0, kind="ADVANCE", created_by_user_id=Actor.id if Actor else None))
        Touched[Invoice.id] = Invoice
        PerPayment[Payment.id].append({"invoiceNumber": Invoice.invoice_number, "amount": PaiseToRupeesString(Amount)})
        Applied += Amount
    db.flush()
    for Invoice in Touched.values():
        RecomputeInvoice(db, Invoice)
    for Payment, _ in Sources:
        if Payment.id in PerPayment:
            WritePaymentAudit(
                db, EntityType="PAYMENT", EntityId=Payment.id, Action="ADVANCE_APPLIED", Actor=Actor,
                After={"receiptNumber": Payment.receipt_number, "student": json.loads(Payment.snapshot_json)["student"]["name"], "appliedTo": PerPayment[Payment.id], "advanceLeft": PaiseToRupeesString(AdvanceRemaining(db, Payment))},
            )
    return Applied


# ----------------------------------------------------------------------------
# Request checking (record and edit)
# ----------------------------------------------------------------------------

def _ReceiptNumberingReady(db: Session) -> dict[str, Any]:
    EnsureNumberSequences(db)
    Sequence = db.get(PaymentNumberSequence, "RECEIPT")
    return {
        "numberingReady": bool(Sequence.is_configured),
        "nextNumber": FormatDocumentNumber(Sequence.prefix, Sequence.pad_width, Sequence.next_number) if Sequence.is_configured else None,
    }


def _CheckedPayment(db: Session, StudentRow: Student, Request: dict[str, Any], *, Editing: PaymentReceipt | None = None) -> dict[str, Any]:
    from app.services.payments.invoices_service import _ParseDate

    PaymentDate = _ParseDate(Request.get("paymentDate"), "Payment date") or _Today()
    if PaymentDate > _Today():
        api_error(422, "DATE_IN_FUTURE", "The payment date cannot be in the future.")
    if PaymentDate < date(2020, 1, 1):
        api_error(422, "DATE_INVALID", "The payment date looks wrong. Please check the year.")

    # Who received it: an admin (defaults to the person recording).
    ReceivedById = str(Request.get("receivedByUserId") or "").strip() or None
    Receiver = None
    if ReceivedById:
        Receiver = db.get(User, ReceivedById)
        if not Receiver or Receiver.role not in STAFF_ROLES:
            api_error(422, "RECEIVED_BY_INVALID", "Choose who received the payment from the list.")

    # Method lines.
    Methods = []
    for Index, Line in enumerate(Request.get("methods") or []):
        Method = str((Line or {}).get("method") or "").strip().upper()
        if Method not in COUNTER_METHODS and not (Editing and Editing.channel == "ONLINE" and Method == "RAZORPAY"):
            api_error(422, "METHOD_INVALID", "Choose how the money was paid for every line.")
        Amount = _Paise((Line or {}).get("amountPaise"), f"{METHOD_LABELS[Method]} amount", AllowZero=False)
        Reference = _Clean((Line or {}).get("reference"), 120)
        if Method in REFERENCE_REQUIRED and not Reference:
            api_error(422, "REFERENCE_REQUIRED", f"Enter the {METHOD_LABELS[Method]} reference number.")
        Methods.append({"method": Method, "amountPaise": Amount, "reference": Reference, "order": Index})
    if not Methods:
        if Request.get("heldPaise"):
            api_error(422, "HELD_COVERS_ALL", "Held money covers the ticked invoices in full, so no money is received: use Use Held Money instead.")
        api_error(422, "METHOD_REQUIRED", "Add how the money was paid (for example Cash or UPI).")
    if len(Methods) > MAX_METHOD_LINES:
        api_error(422, "TOO_MANY_METHODS", f"Use at most {MAX_METHOD_LINES} payment methods.")
    Total = sum(Line["amountPaise"] for Line in Methods)
    if Total > MAX_AMOUNT_PAISE:
        api_error(422, "AMOUNT_TOO_LARGE", "The total is too large.")

    # Invoices being paid.
    Lines: dict[str, dict[str, int]] = {}
    for Line in Request.get("allocations") or []:
        InvoiceId = str((Line or {}).get("invoiceId") or "").strip()
        if not InvoiceId:
            continue
        Amount = _Paise((Line or {}).get("amountPaise", 0), "Amount for an invoice")
        Discount = _Paise((Line or {}).get("discountPaise", 0), "Discount for an invoice")
        if Amount + Discount == 0:
            continue
        Previous = Lines.get(InvoiceId, {"amount": 0, "discount": 0})
        Lines[InvoiceId] = {"amount": Previous["amount"] + Amount, "discount": Previous["discount"] + Discount}
    if len(Lines) > MAX_ALLOCATIONS:
        api_error(422, "TOO_MANY_INVOICES", f"Pay at most {MAX_ALLOCATIONS} invoices at a time.")
    Invoices: dict[str, PaymentInvoice] = {}
    if Lines:
        Rows = db.query(PaymentInvoice).filter(PaymentInvoice.id.in_(list(Lines))).order_by(PaymentInvoice.id).with_for_update().all()
        Invoices = {Row.id: Row for Row in Rows}
    # This payment's own direct allocations do not count against the dues
    # while it is being edited.
    OwnDirect: dict[str, dict[str, int]] = defaultdict(lambda: {"amount": 0, "discount": 0})
    OwnAdvanceUsed = 0
    if Editing:
        for Allocation in db.query(PaymentAllocation).filter(PaymentAllocation.payment_id == Editing.id, PaymentAllocation.released_at.is_(None)).all():
            if Allocation.kind == "DIRECT":
                OwnDirect[Allocation.invoice_id]["amount"] += Allocation.amount_paise
                OwnDirect[Allocation.invoice_id]["discount"] += Allocation.discount_paise
            else:
                OwnAdvanceUsed += Allocation.amount_paise
    for InvoiceId, Line in Lines.items():
        Invoice = Invoices.get(InvoiceId)
        if not Invoice or Invoice.student_id != StudentRow.id:
            api_error(404, "INVOICE_NOT_FOUND", "One of the chosen invoices was not found for this student. Refresh and try again.")
        if Invoice.status == "CANCELLED":
            api_error(409, "INVOICE_CANCELLED", f"{Invoice.invoice_number} is cancelled and cannot be paid.")
        RecomputeInvoice(db, Invoice)
        Open = InvoiceBalance(Invoice) + OwnDirect[InvoiceId]["amount"] + OwnDirect[InvoiceId]["discount"]
        if Line["amount"] + Line["discount"] > Open:
            api_error(
                409, "MORE_THAN_DUE",
                f"{Invoice.invoice_number} has {FormatIndianRupees(Open)} due; {FormatIndianRupees(Line['amount'] + Line['discount'])} cannot be applied to it.",
            )
        if Line["amount"] + Line["discount"] < Open and not ALLOW_OLD_STYLE_PAYMENTS:
            # 2026-12-03: no part payments. An invoice is paid in full or left out.
            api_error(
                422, "PART_PAYMENT_NOT_ALLOWED",
                f"Part payments are not accepted: {Invoice.invoice_number} has {FormatIndianRupees(Open)} due. Receive all of it, or leave this invoice out.",
            )

    Applied = sum(Line["amount"] for Line in Lines.values())
    Discount = sum(Line["discount"] for Line in Lines.values())
    # 2026-12-03: held money (a cancelled invoice's payment, an online double
    # payment) can pay the ticked invoices together with the money received.
    Held = _Paise(Request.get("heldPaise", 0), "Held money used")
    if Held:
        if Editing:
            api_error(422, "HELD_ON_NEW_ONLY", "Held money is used when recording a new payment, not when editing one.")
        if not Lines:
            api_error(422, "NO_INVOICES_CHOSEN", "Tick the invoices the held money pays.")
        Available = StudentAdvanceBalance(db, StudentRow.id)
        if Held > Available:
            api_error(409, "HELD_NOT_AVAILABLE", f"Only {FormatIndianRupees(Available)} is held for this student now. Refresh and try again.")
        if Held > Applied:
            api_error(422, "HELD_MORE_THAN_DUE", f"{FormatIndianRupees(Held)} of held money is more than the {FormatIndianRupees(Applied)} due on the ticked invoices.")
    if Applied + OwnAdvanceUsed > Total + Held:
        if OwnAdvanceUsed:
            api_error(
                409, "ADVANCE_ALREADY_USED",
                f"{FormatIndianRupees(OwnAdvanceUsed)} of this payment's advance is already used on later invoices, "
                f"so the amount received must be at least {FormatIndianRupees(Applied + OwnAdvanceUsed)}.",
            )
        if Held:
            api_error(422, "METHODS_SHORT", f"The ticked invoices need {FormatIndianRupees(Applied - Held)} after {FormatIndianRupees(Held)} of held money; the payment methods add up to {FormatIndianRupees(Total)}.")
        api_error(422, "METHODS_SHORT", f"The payment methods add up to {FormatIndianRupees(Total)}, but {FormatIndianRupees(Applied)} is applied to invoices.")
    Advance = Total + Held - Applied - OwnAdvanceUsed
    if ALLOW_OLD_STYLE_PAYMENTS:
        if Advance > 0 and not Request.get("keepAdvance"):
            api_error(422, "EXTRA_NOT_ALLOWED", f"{FormatIndianRupees(Advance)} is more than is applied to the invoices.")
    elif Advance > 0 and not (Editing and Request.get("keepAdvance") and Advance <= AdvanceRemaining(db, Editing)):
        # 2026-12-03: no money is kept as advance any more. (Editing an old
        # payment that already carries advance may keep it.)
        if not Lines:
            api_error(422, "NO_INVOICES_CHOSEN", "Tick the invoices being paid. Money is recorded only against invoices, each paid in full.")
        api_error(
            422, "EXTRA_NOT_ALLOWED",
            f"The amount received is {FormatIndianRupees(Advance)} more than is due on the ticked invoices. It must be exactly {FormatIndianRupees(Applied + OwnAdvanceUsed - Held)}.",
        )
    DiscountReason = _Clean(Request.get("discountReason"), 300)
    if Discount and not DiscountReason:
        api_error(422, "DISCOUNT_REASON_REQUIRED", "Please give a reason for the discount.")

    return {
        "paymentDate": PaymentDate,
        "payBy": _Clean(Request.get("payBy"), 150),
        "receiver": Receiver,
        "note": _Clean(Request.get("note"), 500),
        "methods": Methods,
        "total": Total,
        "lines": Lines,
        "invoices": Invoices,
        "applied": Applied,
        "discount": Discount,
        "discountReason": DiscountReason if Discount else None,
        "advance": Advance,
        "held": Held,
    }


# ----------------------------------------------------------------------------
# Payloads
# ----------------------------------------------------------------------------

def _MethodSummary(Lines: list[PaymentMethodLine]) -> str:
    return ", ".join(f"{METHOD_LABELS.get(Line.method, Line.method)} {FormatIndianRupees(Line.amount_paise)}" for Line in Lines)


# 2026-11-27: how a payment was made, in the family's words. A UPI or bank
# transfer recorded at the counter was not necessarily paid at the centre.
PAID_HOW = {
    "CASH": "in cash",
    "UPI": "by UPI",
    "CHEQUE": "by cheque",
    "NET_BANKING": "by net banking",
    "BANK_TRANSFER": "by bank transfer",
    "CREDIT_CARD": "by credit card",
    "DEBIT_CARD": "by debit card",
    "RAZORPAY": "online",
}


def PaidHow(Channel: str | None, Methods: list[str]) -> str:
    """"online", "by UPI", "in cash and by UPI", or "at the centre" when the
    method says nothing more (Others, or no method recorded)."""
    if Channel == "ONLINE":
        return "online"
    Parts = list(dict.fromkeys(PAID_HOW.get(Method) for Method in Methods))
    if not Parts or None in Parts:
        return "at the centre"
    return Parts[0] if len(Parts) == 1 else ", ".join(Parts[:-1]) + " and " + Parts[-1]


def PaymentPayload(db: Session, Payment: PaymentReceipt, *, Names: dict[str, str] | None = None, Detailed: bool = True) -> dict[str, Any]:
    Snapshot = json.loads(Payment.snapshot_json)
    Lines = db.query(PaymentMethodLine).filter(PaymentMethodLine.payment_id == Payment.id).order_by(PaymentMethodLine.line_order).all()
    Names = Names if Names is not None else _UserNames(db, {Payment.created_by_user_id, Payment.edited_by_user_id, Payment.cancelled_by_user_id})
    Allocations = (
        db.query(PaymentAllocation, PaymentInvoice)
        .join(PaymentInvoice, PaymentAllocation.invoice_id == PaymentInvoice.id)
        .filter(PaymentAllocation.payment_id == Payment.id)
        .order_by(PaymentAllocation.created_at.asc(), PaymentInvoice.invoice_number.asc())
        .all()
    )
    Live = [(A, I) for A, I in Allocations if A.released_at is None]
    Advance = 0 if Payment.status != "RECORDED" else max(0, Payment.amount_paise - sum(A.amount_paise for A, _ in Live))
    from app.services.payments.invoices_service import PeriodLabel

    Payload = {
        "paymentId": Payment.id,
        "receiptNumber": Payment.receipt_number,
        "studentId": Payment.student_id,
        "studentName": Snapshot["student"]["name"],
        "studentCode": Snapshot["student"]["studentCode"],
        "centreName": (Snapshot.get("centre") or {}).get("name"),
        "paymentDate": Payment.payment_date.isoformat(),
        "payBy": Payment.pay_by,
        "receivedByUserId": Payment.received_by_user_id,
        "receivedByName": Payment.received_by_name,
        "amountPaise": Payment.amount_paise,
        "amountDisplay": FormatIndianRupees(Payment.amount_paise),
        "discountPaise": Payment.discount_paise,
        "discountDisplay": FormatIndianRupees(Payment.discount_paise),
        "discountReason": Payment.discount_reason,
        "advancePaise": Advance,
        "advanceDisplay": FormatIndianRupees(Advance),
        "note": Payment.note,
        "channel": Payment.channel,
        "status": Payment.status,
        "statusLabel": STATUS_LABELS.get(Payment.status, Payment.status),
        "methods": [
            {"method": Line.method, "methodLabel": METHOD_LABELS.get(Line.method, Line.method), "amountPaise": Line.amount_paise, "amountDisplay": FormatIndianRupees(Line.amount_paise), "reference": Line.reference}
            for Line in Lines
        ],
        "methodSummary": _MethodSummary(Lines),
        "paidHow": "Paid " + PaidHow(Payment.channel, [Line.method for Line in Lines]),
        "invoiceNumbers": sorted({I.invoice_number for _, I in Live}),
        "source": Payment.source,
        "createdAt": Payment.created_at.isoformat() if Payment.created_at else None,
        "createdByName": Names.get(Payment.created_by_user_id),
        "editedAt": Payment.edited_at.isoformat() if Payment.edited_at else None,
        "editedByName": Names.get(Payment.edited_by_user_id),
        "cancelledAt": Payment.cancelled_at.isoformat() if Payment.cancelled_at else None,
        "cancelledByName": Names.get(Payment.cancelled_by_user_id),
        "cancelReason": Payment.cancel_reason,
    }
    if Detailed:
        Payload["allocations"] = [
            {
                "allocationId": A.id,
                "invoiceId": I.id,
                "invoiceNumber": I.invoice_number,
                "feeName": I.fee_name,
                "periodLabel": PeriodLabel(I.billing_month, I.billing_year),
                "amountPaise": A.amount_paise,
                "amountDisplay": FormatIndianRupees(A.amount_paise),
                "discountPaise": A.discount_paise,
                "discountDisplay": FormatIndianRupees(A.discount_paise),
                "kind": A.kind,
                "released": A.released_at is not None,
                "releaseReason": A.release_reason,
                "invoiceStatus": I.status,
                "invoiceBalanceDisplay": FormatIndianRupees(InvoiceBalance(I)),
            }
            for A, I in Allocations
        ]
    return Payload


def _UserNames(db: Session, Ids: set[str | None]) -> dict[str, str]:
    Ids = {Id for Id in Ids if Id}
    if not Ids:
        return {}
    return {Row.id: Row.full_name for Row in db.query(User).filter(User.id.in_(Ids)).all()}


def _AuditShape(db: Session, Payment: PaymentReceipt) -> dict[str, Any]:
    Payload = PaymentPayload(db, Payment, Names={})
    return {
        "receiptNumber": Payment.receipt_number,
        "student": Payload["studentName"],
        "paymentDate": Payload["paymentDate"],
        "amount": PaiseToRupeesString(Payment.amount_paise),
        "discount": PaiseToRupeesString(Payment.discount_paise),
        "discountReason": Payment.discount_reason,
        "methods": Payload["methodSummary"],
        "appliedTo": ", ".join(
            f"{A['invoiceNumber']} {A['amountDisplay']}" + (f" + discount {A['discountDisplay']}" if A["discountPaise"] else "")
            for A in Payload["allocations"] if not A["released"]
        ) or None,
        "advance": PaiseToRupeesString(Payload["advancePaise"]),
        "payBy": Payment.pay_by,
        "receivedBy": Payment.received_by_name,
        "note": Payment.note,
        "status": Payment.status,
    }


# ----------------------------------------------------------------------------
# Record / edit / cancel
# ----------------------------------------------------------------------------

def _Snapshot(db: Session, StudentRow: Student) -> dict[str, Any]:
    from app.services.payments.invoices_service import _BusinessSnapshot, _CentreSnapshot, _StudentSnapshot

    UserRow = db.get(User, StudentRow.user_id)
    Centres = db.query(PaymentCentre).order_by(PaymentCentre.display_order.asc(), PaymentCentre.name.asc()).all()
    LevelRow = db.get(Level, StudentRow.current_level_id) if StudentRow.current_level_id else None
    return {
        "business": _BusinessSnapshot(db),
        "centre": _CentreSnapshot(db, StudentRow.centre_id, Centres),
        "student": _StudentSnapshot(StudentRow, UserRow, LevelRow),
    }


def _UseHeld(db: Session, StudentId: str, Plan: list[tuple[PaymentInvoice, int]], Actor: User | None, *, Exclude: str | None = None) -> int:
    """Puts the student's held money (oldest receipt first) on the given
    invoices, the given amount each. Never commits. Returns paise used."""
    Sources = [(Row, Left) for Row, Left in _PaymentsWithAdvance(db, StudentId) if Row.id != Exclude]
    Remaining = [Left for _, Left in Sources]
    Index = 0
    Used = 0
    PerPayment: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for Invoice, Amount in Plan:
        Need = Amount
        while Need > 0 and Index < len(Sources):
            Take = min(Need, Remaining[Index])
            if Take > 0:
                Source = Sources[Index][0]
                db.add(PaymentAllocation(payment_id=Source.id, invoice_id=Invoice.id, amount_paise=Take, discount_paise=0, kind="ADVANCE", created_by_user_id=Actor.id if Actor else None))
                PerPayment[Source.id].append({"invoiceNumber": Invoice.invoice_number, "amount": PaiseToRupeesString(Take)})
                Remaining[Index] -= Take
                Need -= Take
                Used += Take
            if Remaining[Index] <= 0:
                Index += 1
        if Need > 0:
            api_error(409, "HELD_NOT_AVAILABLE", "The held money changed a moment ago. Refresh and try again.")
    db.flush()
    for Source, _ in Sources:
        if Source.id in PerPayment:
            WritePaymentAudit(
                db, EntityType="PAYMENT", EntityId=Source.id, Action="ADVANCE_APPLIED", Actor=Actor,
                After={"receiptNumber": Source.receipt_number, "student": json.loads(Source.snapshot_json)["student"]["name"], "appliedTo": PerPayment[Source.id], "advanceLeft": PaiseToRupeesString(AdvanceRemaining(db, Source))},
            )
    return Used


def _WriteDetails(db: Session, Payment: PaymentReceipt, Checked: dict[str, Any], Actor: User | None) -> set[str]:
    """Method lines and direct allocations (held money first, oldest invoice
    first, when some is used). Returns the invoices touched."""
    for Line in Checked["methods"]:
        db.add(PaymentMethodLine(payment_id=Payment.id, method=Line["method"], amount_paise=Line["amountPaise"], reference=Line["reference"], line_order=Line["order"]))
    HeldLeft = int(Checked.get("held") or 0)
    HeldPlan: list[tuple[PaymentInvoice, int]] = []
    Ordered = sorted(Checked["lines"].items(), key=lambda Pair: (Checked["invoices"][Pair[0]].invoice_date, Checked["invoices"][Pair[0]].invoice_number))
    for InvoiceId, Line in Ordered:
        FromHeld = min(HeldLeft, Line["amount"])
        HeldLeft -= FromHeld
        if FromHeld:
            HeldPlan.append((Checked["invoices"][InvoiceId], FromHeld))
        if Line["amount"] - FromHeld or Line["discount"]:
            db.add(PaymentAllocation(payment_id=Payment.id, invoice_id=InvoiceId, amount_paise=Line["amount"] - FromHeld, discount_paise=Line["discount"], kind="DIRECT", created_by_user_id=Actor.id if Actor else None))
    db.flush()
    if HeldPlan:
        _UseHeld(db, Payment.student_id, HeldPlan, Actor, Exclude=Payment.id)
    return set(Checked["lines"])


def RecordPayment(db: Session, *, StudentId: str, Request: dict[str, Any], IdempotencyKey: str, Actor: User | None) -> dict[str, Any]:
    Key = (IdempotencyKey or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", Key):
        api_error(422, "IDEMPOTENCY_KEY_INVALID", "Refresh the page and try again.")
    Previous = db.query(PaymentReceipt).filter(PaymentReceipt.idempotency_key == Key).first()
    if Previous:
        return {**PaymentPayload(db, Previous), "replayed": True}
    StudentRow = _LockStudent(db, StudentId)
    Previous = db.query(PaymentReceipt).filter(PaymentReceipt.idempotency_key == Key).first()
    if Previous:
        db.rollback()
        return {**PaymentPayload(db, Previous), "replayed": True}
    Payment = RecordPaymentInTransaction(db, StudentRow=StudentRow, Request=Request, IdempotencyKey=Key, Actor=Actor)
    if Payment is None:
        Previous = db.query(PaymentReceipt).filter(PaymentReceipt.idempotency_key == Key).first()
        if Previous:
            return {**PaymentPayload(db, Previous), "replayed": True}
        # 2026-11-27: never a bare "Something went wrong".
        api_error(409, "PAYMENT_NOT_SAVED", "The payment was not saved. Refresh the page and try again.")
    from app.services.payments.online_service import NotifyPaymentReceived

    NotifyPaymentReceived(db, Payment)
    db.commit()
    return {**PaymentPayload(db, Payment), "replayed": False}


def RecordPaymentInTransaction(db: Session, *, StudentRow: Student, Request: dict[str, Any], IdempotencyKey: str | None, Actor: User | None) -> PaymentReceipt | None:
    """2026-11-27 (billing Release 2): the body of RecordPayment, without the
    commit, so an admission or a sale can raise its invoice and take its
    payment in one transaction. The student row must already be locked.
    Returns None when the idempotency key was used a moment ago (the caller's
    transaction has then been rolled back)."""
    Key = IdempotencyKey
    if not _ReceiptNumberingReady(db)["numberingReady"]:
        api_error(409, "PAYMENT_NUMBERING_NOT_SET", "The starting receipt number has not been set yet. Set it in Payments > Payment Settings > Document Numbering first.")
    Checked = _CheckedPayment(db, StudentRow, Request)
    Receiver = Checked["receiver"] or Actor
    Number = TakeNextNumberFor(db, "RECEIPT", StudentRow)
    Payment = PaymentReceipt(
        receipt_number=Number,
        student_id=StudentRow.id,
        payment_date=Checked["paymentDate"],
        pay_by=Checked["payBy"],
        received_by_user_id=Receiver.id if Receiver else None,
        received_by_name=Receiver.full_name if Receiver else None,
        amount_paise=Checked["total"],
        discount_paise=Checked["discount"],
        discount_reason=Checked["discountReason"],
        note=Checked["note"],
        channel="COUNTER",
        status="RECORDED",
        centre_id=StudentRow.centre_id,
        snapshot_json=json.dumps(_Snapshot(db, StudentRow), sort_keys=True),
        idempotency_key=Key,
        source="ADMIN",
        created_by_user_id=Actor.id if Actor else None,
    )
    db.add(Payment)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None
    for InvoiceId in _WriteDetails(db, Payment, Checked, Actor):
        RecomputeInvoice(db, Checked["invoices"][InvoiceId])
    WritePaymentAudit(db, EntityType="PAYMENT", EntityId=Payment.id, Action="CREATE", Actor=Actor, After=_AuditShape(db, Payment))
    return Payment


def _LockPayment(db: Session, PaymentId: str) -> PaymentReceipt:
    Payment = db.get(PaymentReceipt, PaymentId)
    if not Payment:
        api_error(404, "PAYMENT_NOT_FOUND", "That payment was not found.")
    _LockStudent(db, Payment.student_id)
    Payment = db.query(PaymentReceipt).filter(PaymentReceipt.id == PaymentId).with_for_update().one()
    db.refresh(Payment)
    return Payment


def _ReturnHeldFromUnsettled(db: Session, Invoices, Why: str) -> None:
    """2026-12-03: an invoice is paid in full or not at all. When a payment on
    an invoice is cancelled or edited away, any held money also on that
    invoice goes back to held, so the invoice is simply unpaid again (never
    part-paid). Call before recomputing the invoices. Never commits."""
    if ALLOW_OLD_STYLE_PAYMENTS:
        return
    db.flush()
    Now = datetime.now(timezone.utc)
    for Invoice in Invoices:
        if Invoice is None or Invoice.status == "CANCELLED":
            continue
        Live = _LiveAllocationsQuery(db).filter(PaymentAllocation.invoice_id == Invoice.id).all()
        Settled = sum(Row.amount_paise + Row.discount_paise for Row in Live)
        if 0 < Settled < Invoice.amount_paise:
            for Allocation in Live:
                if Allocation.kind == "ADVANCE":
                    Allocation.released_at = Now
                    Allocation.release_reason = Why[:200]
    db.flush()


def EditPayment(db: Session, *, PaymentId: str, Request: dict[str, Any], Reason: Any, Actor: User | None) -> dict[str, Any]:
    CleanReason = _Clean(Reason, 500)
    if not CleanReason:
        api_error(422, "REASON_REQUIRED", "Please give a reason for the change.")
    Payment = _LockPayment(db, PaymentId)
    if Payment.status == "CANCELLED":
        api_error(409, "PAYMENT_CANCELLED", f"{Payment.receipt_number} is cancelled and cannot be edited.")
    StudentRow = db.get(Student, Payment.student_id)
    Before = _AuditShape(db, Payment)
    Checked = _CheckedPayment(db, StudentRow, Request, Editing=Payment)
    if Payment.channel == "ONLINE" and Checked["total"] != Payment.amount_paise:
        # Razorpay holds the real amount; only where it is applied can change.
        api_error(422, "ONLINE_AMOUNT_FIXED", f"{Payment.receipt_number} was paid online: the amount received stays {FormatIndianRupees(Payment.amount_paise)}. To return money, refund it in Razorpay and cancel this payment.")
    Touched: dict[str, PaymentInvoice] = dict(Checked["invoices"])
    Now = datetime.now(timezone.utc)
    for Allocation in db.query(PaymentAllocation).filter(PaymentAllocation.payment_id == Payment.id, PaymentAllocation.released_at.is_(None), PaymentAllocation.kind == "DIRECT").all():
        Allocation.released_at = Now
        Allocation.release_reason = "Payment edited"
        Touched.setdefault(Allocation.invoice_id, db.get(PaymentInvoice, Allocation.invoice_id))
    for Line in db.query(PaymentMethodLine).filter(PaymentMethodLine.payment_id == Payment.id).all():
        db.delete(Line)  # the method lines are part of the payment; before/after is in the history
    db.flush()
    Receiver = Checked["receiver"]
    if Receiver is not None:
        Payment.received_by_user_id = Receiver.id
        Payment.received_by_name = Receiver.full_name
    Payment.payment_date = Checked["paymentDate"]
    Payment.pay_by = Checked["payBy"]
    Payment.amount_paise = Checked["total"]
    Payment.discount_paise = Checked["discount"]
    Payment.discount_reason = Checked["discountReason"]
    Payment.note = Checked["note"]
    Payment.edited_at = Now
    Payment.edited_by_user_id = Actor.id if Actor else None
    _WriteDetails(db, Payment, Checked, Actor)
    _ReturnHeldFromUnsettled(db, Touched.values(), f"Payment {Payment.receipt_number} edited: held money returned")
    for Invoice in Touched.values():
        RecomputeInvoice(db, Invoice)
    WritePaymentAudit(db, EntityType="PAYMENT", EntityId=Payment.id, Action="UPDATE", Actor=Actor, Before=Before, After=_AuditShape(db, Payment), Reason=CleanReason)
    from app.services.whatsapp import events as whatsapp_events

    whatsapp_events.ReceiptCorrected(db, Payment)
    db.commit()
    return PaymentPayload(db, Payment)


def CancelPayment(db: Session, *, PaymentId: str, Reason: Any, Actor: User | None) -> dict[str, Any]:
    CleanReason = _Clean(Reason, 500)
    if not CleanReason:
        api_error(422, "REASON_REQUIRED", "Please give a reason for cancelling this payment.")
    Payment = _LockPayment(db, PaymentId)
    if Payment.status == "CANCELLED":
        api_error(409, "PAYMENT_ALREADY_CANCELLED", f"{Payment.receipt_number} is already cancelled.")
    Live = db.query(PaymentAllocation).filter(PaymentAllocation.payment_id == Payment.id, PaymentAllocation.released_at.is_(None)).all()
    AdvanceUsed = [Row for Row in Live if Row.kind == "ADVANCE"]
    if AdvanceUsed:
        Numbers = sorted({db.get(PaymentInvoice, Row.invoice_id).invoice_number for Row in AdvanceUsed})
        api_error(
            409, "ADVANCE_ALREADY_USED",
            f"This payment's advance is already used on {', '.join(Numbers)}. Cancel those invoices first (their amount goes back to advance), or edit this payment instead.",
        )
    Before = _AuditShape(db, Payment)
    Now = datetime.now(timezone.utc)
    Touched = {}
    for Allocation in Live:
        Allocation.released_at = Now
        Allocation.release_reason = "Payment cancelled"
        Touched[Allocation.invoice_id] = db.get(PaymentInvoice, Allocation.invoice_id)
    Payment.status = "CANCELLED"
    Payment.cancelled_at = Now
    Payment.cancelled_by_user_id = Actor.id if Actor else None
    Payment.cancel_reason = CleanReason
    db.flush()
    _ReturnHeldFromUnsettled(db, Touched.values(), f"Payment {Payment.receipt_number} cancelled: held money returned")
    for Invoice in Touched.values():
        RecomputeInvoice(db, Invoice)
    WritePaymentAudit(db, EntityType="PAYMENT", EntityId=Payment.id, Action="CANCEL", Actor=Actor, Before=Before, After={**Before, "status": "CANCELLED"}, Reason=CleanReason)
    from app.services.whatsapp import events as whatsapp_events

    whatsapp_events.ReceiptCancelled(db, Payment)
    db.commit()
    return PaymentPayload(db, Payment)


def AdvanceWithDues(db: Session) -> list[dict[str, Any]]:
    """Students who hold advance and also have an unpaid invoice: money that
    could pay their dues today. Advance is otherwise only used on new invoices."""
    Owing = [
        Row[0]
        for Row in db.query(PaymentInvoice.student_id)
        .filter(PaymentInvoice.status.in_(("PENDING", "PART_PAID")))
        .distinct()
        .all()
    ]
    Balances = AdvanceBalances(db, Owing)
    if not Balances:
        return []
    Names = {Row.id: (UserRow.full_name, Row.student_code) for Row, UserRow in db.query(Student, User).join(User, Student.user_id == User.id).filter(Student.id.in_(list(Balances))).all()}
    DueBy: dict[str, list[int]] = defaultdict(list)
    Rows = (
        db.query(PaymentInvoice)
        .filter(PaymentInvoice.student_id.in_(list(Balances)), PaymentInvoice.status.in_(("PENDING", "PART_PAID")))
        .order_by(PaymentInvoice.invoice_date.asc(), PaymentInvoice.invoice_number.asc())
        .all()
    )
    for Row in Rows:
        DueBy[Row.student_id].append(InvoiceBalance(Row))
    Result = []
    for StudentId, Advance in Balances.items():
        # Only what pays whole invoices (2026-12-03).
        Usable = sum(Amount for _, _, Amount in PlanAdvance([Advance], DueBy.get(StudentId, [])))
        if Usable <= 0:
            continue
        Name, Code = Names.get(StudentId, ("", None))
        Result.append({"studentId": StudentId, "studentName": Name, "studentCode": Code, "advancePaise": Advance, "usablePaise": Usable})
    Result.sort(key=lambda Row: (-Row["usablePaise"], (Row["studentName"] or "").lower()))
    return Result


def ApplyAdvanceForAll(db: Session, *, Actor: User | None) -> dict[str, Any]:
    """Uses every student's advance on their unpaid invoices, oldest first, in
    one go. Each student's payments get their usual ADVANCE_APPLIED audit line."""
    # Students are locked in id order, like every other bulk payments job,
    # so this can run beside a monthly release without a deadlock.
    Students = sorted(AdvanceWithDues(db), key=lambda Row: Row["studentId"])
    Applied = 0
    Count = 0
    for Row in Students:
        Done = ApplyAdvance(db, StudentId=Row["studentId"], Actor=Actor)
        if Done:
            Applied += Done
            Count += 1
    if not Applied:
        db.rollback()
        api_error(409, "NOTHING_TO_APPLY", "No student has held money that pays a whole unpaid invoice.")
    db.commit()
    return {"students": Count, "appliedPaise": Applied, "appliedDisplay": FormatIndianRupees(Applied)}


def ApplyAdvanceNow(db: Session, *, StudentId: str, Actor: User | None) -> dict[str, Any]:
    Applied = ApplyAdvance(db, StudentId=StudentId, Actor=Actor)
    if not Applied:
        db.rollback()
        api_error(409, "NOTHING_TO_APPLY", "There is no held money, or it does not cover a whole unpaid invoice.")
    db.commit()
    return {"appliedPaise": Applied, "appliedDisplay": FormatIndianRupees(Applied)}


REFUND_METHODS = ("CASH", "UPI", "BANK_TRANSFER", "RAZORPAY", "CHEQUE", "OTHERS")


def UseHeldMoney(db: Session, *, StudentId: str, InvoiceIds: list[str], Actor: User | None) -> dict[str, Any]:
    """2026-12-03: held money pays the ticked invoices in full, with no money
    received now (Record Payment uses it together with money received)."""
    _LockStudent(db, StudentId)
    Ids = sorted({str(Id).strip() for Id in InvoiceIds or [] if str(Id).strip()})
    if not Ids:
        api_error(422, "NO_INVOICES_CHOSEN", "Tick the invoices the held money pays.")
    Invoices = (
        db.query(PaymentInvoice)
        .filter(PaymentInvoice.id.in_(Ids))
        .order_by(PaymentInvoice.invoice_date.asc(), PaymentInvoice.invoice_number.asc())
        .with_for_update()
        .all()
    )
    if len(Invoices) != len(Ids) or any(Row.student_id != StudentId for Row in Invoices):
        api_error(404, "INVOICE_NOT_FOUND", "One of the chosen invoices was not found for this student. Refresh and try again.")
    for Row in Invoices:
        RecomputeInvoice(db, Row)
        if Row.status == "CANCELLED" or InvoiceBalance(Row) <= 0:
            api_error(409, "INVOICE_NOT_DUE", f"{Row.invoice_number} has nothing due. Refresh and try again.")
    Need = sum(InvoiceBalance(Row) for Row in Invoices)
    Held = StudentAdvanceBalance(db, StudentId)
    if Held < Need:
        api_error(409, "HELD_NOT_ENOUGH", f"{FormatIndianRupees(Held)} is held; the ticked invoices need {FormatIndianRupees(Need)}. Record a payment for the rest: the held money is used there too.")
    Used = _UseHeld(db, StudentId, [(Row, InvoiceBalance(Row)) for Row in Invoices], Actor)
    for Row in Invoices:
        RecomputeInvoice(db, Row)
    db.commit()
    return {
        "appliedPaise": Used, "appliedDisplay": FormatIndianRupees(Used),
        "invoiceNumbers": [Row.invoice_number for Row in Invoices],
        "heldLeftPaise": StudentAdvanceBalance(db, StudentId), "heldLeftDisplay": FormatIndianRupees(StudentAdvanceBalance(db, StudentId)),
    }


def RefundHeldMoney(db: Session, *, StudentId: str, Request: dict[str, Any], Actor: User | None) -> dict[str, Any]:
    """2026-12-03: held money given back to the family. Taken from the newest
    receipts first; each receipt keeps the amount it received."""
    from app.services.payments.invoices_service import _ParseDate

    StudentRow = _LockStudent(db, StudentId)
    Held = StudentAdvanceBalance(db, StudentId)
    if Held <= 0:
        api_error(409, "NOTHING_HELD", "No money is held for this student.")
    Amount = _Paise(Request.get("amountPaise"), "Refund amount", AllowZero=False)
    if Amount > Held:
        api_error(422, "REFUND_MORE_THAN_HELD", f"Only {FormatIndianRupees(Held)} is held for this student.")
    Method = str(Request.get("method") or "").strip().upper()
    if Method not in REFUND_METHODS:
        api_error(422, "METHOD_INVALID", "Choose how the money was given back.")
    Reference = _Clean(Request.get("reference"), 120)
    if Method in ("UPI", "BANK_TRANSFER", "RAZORPAY", "CHEQUE") and not Reference:
        api_error(422, "REFERENCE_REQUIRED", f"Enter the {METHOD_LABELS.get(Method, Method.title())} reference of the refund.")
    Reason = _Clean(Request.get("reason"), 500)
    if not Reason:
        api_error(422, "REASON_REQUIRED", "Please say why the money is given back.")
    Day = _ParseDate(Request.get("refundDate"), "Refund date") or _Today()
    if Day > _Today():
        api_error(422, "DATE_IN_FUTURE", "The refund date cannot be in the future.")
    Left = Amount
    Made = []
    for Payment, Spare in reversed(_PaymentsWithAdvance(db, StudentId)):
        if Left <= 0:
            break
        Take = min(Spare, Left)
        Row = PaymentRefund(student_id=StudentId, payment_id=Payment.id, amount_paise=Take, refund_date=Day, method=Method, reference=Reference,
                            reason=Reason, created_by_user_id=Actor.id if Actor else None, created_by_name=Actor.full_name if Actor else None)
        db.add(Row)
        db.flush()
        Made.append(Row)
        WritePaymentAudit(db, EntityType="PAYMENT", EntityId=Payment.id, Action="HELD_REFUNDED", Actor=Actor,
                          After={"receiptNumber": Payment.receipt_number, "student": StudentRow.student_code, "amount": PaiseToRupeesString(Take),
                                 "method": METHOD_LABELS.get(Method, Method.title()), "reference": Reference, "refundDate": Day.isoformat()}, Reason=Reason)
        Left -= Take
    db.commit()
    return {"refundedPaise": Amount, "refundedDisplay": FormatIndianRupees(Amount),
            "heldLeftPaise": StudentAdvanceBalance(db, StudentId), "heldLeftDisplay": FormatIndianRupees(StudentAdvanceBalance(db, StudentId))}


def HeldMoneyOverview(db: Session) -> dict[str, Any] | None:
    """Home: every student holding money, so none is forgotten."""
    Payments = db.query(PaymentReceipt.id, PaymentReceipt.student_id, PaymentReceipt.amount_paise).filter(PaymentReceipt.status == "RECORDED").all()
    Used = _AllocatedByPayment(db, [Row[0] for Row in Payments])
    By: dict[str, int] = defaultdict(int)
    for PaymentId, StudentId, Amount in Payments:
        Spare = Amount - Used.get(PaymentId, 0)
        if Spare > 0:
            By[StudentId] += Spare
    if not By:
        return None
    Names = {Row.id: (UserRow.full_name, Row.student_code) for Row, UserRow in db.query(Student, User).join(User, Student.user_id == User.id).filter(Student.id.in_(list(By))).all()}
    Usable = {Row["studentId"]: Row["usablePaise"] for Row in AdvanceWithDues(db)}
    Rows = sorted(
        ({"studentId": StudentId, "studentName": Names.get(StudentId, ("", None))[0], "studentCode": Names.get(StudentId, ("", None))[1],
          "held": {"paise": Amount, "display": FormatIndianRupees(Amount)}, "canPayDuesPaise": Usable.get(StudentId, 0)} for StudentId, Amount in By.items()),
        key=lambda Row: (-Row["held"]["paise"], (Row["studentName"] or "").lower()),
    )
    Total = sum(By.values())
    return {"students": len(Rows), "total": {"paise": Total, "display": FormatIndianRupees(Total)}, "rows": Rows[:20],
            "usablePaise": sum(Usable.values()), "usableDisplay": FormatIndianRupees(sum(Usable.values()))}


def ReleaseInvoiceAllocations(db: Session, Invoice: PaymentInvoice) -> int:
    """For a cancelled invoice: what was paid on it goes back to its receipts
    as held money (used on the student's next invoice it covers in full, at
    Record Payment, or refunded). Returns paise moved. Never commits."""
    Now = datetime.now(timezone.utc)
    Moved = 0
    for Allocation in _LiveAllocationsQuery(db).filter(PaymentAllocation.invoice_id == Invoice.id).all():
        Allocation.released_at = Now
        Allocation.release_reason = f"Invoice {Invoice.invoice_number} cancelled"
        Moved += Allocation.amount_paise
    db.flush()
    return Moved


# ----------------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------------

def GetPayment(db: Session, PaymentId: str) -> dict[str, Any]:
    Payment = db.get(PaymentReceipt, PaymentId)
    if not Payment:
        api_error(404, "PAYMENT_NOT_FOUND", "That payment was not found.")
    return PaymentPayload(db, Payment)


def _FilteredPayments(db: Session, Filters: dict[str, Any]):
    from app.services.payments.invoices_service import _ParseDate

    Query = db.query(PaymentReceipt).join(Student, PaymentReceipt.student_id == Student.id).join(User, Student.user_id == User.id)
    Status = str(Filters.get("status") or "ALL").upper()
    if Status in STATUS_LABELS:
        Query = Query.filter(PaymentReceipt.status == Status)
    Method = str(Filters.get("method") or "").upper()
    if Method in METHOD_LABELS:
        Query = Query.filter(PaymentReceipt.id.in_(db.query(PaymentMethodLine.payment_id).filter(PaymentMethodLine.method == Method)))
    if Filters.get("receivedBy"):
        Query = Query.filter(PaymentReceipt.received_by_user_id == Filters["receivedBy"])
    if Filters.get("centreId"):
        Query = Query.filter(PaymentReceipt.centre_id == Filters["centreId"]) if Filters["centreId"] != "NONE" else Query.filter(PaymentReceipt.centre_id.is_(None))
    if Filters.get("studentId"):
        Query = Query.filter(PaymentReceipt.student_id == Filters["studentId"])
    DateFrom = _ParseDate(Filters.get("dateFrom"), "From date")
    DateTo = _ParseDate(Filters.get("dateTo"), "To date")
    if DateFrom:
        Query = Query.filter(PaymentReceipt.payment_date >= DateFrom)
    if DateTo:
        Query = Query.filter(PaymentReceipt.payment_date <= DateTo)
    Search = str(Filters.get("search") or "").strip()
    if Search:
        Like = f"%{Search.lower()}%"
        Query = Query.filter(
            or_(
                func.lower(User.full_name).like(Like),
                func.lower(Student.student_code).like(Like),
                func.lower(func.coalesce(Student.custom_id, "")).like(Like),
                func.lower(PaymentReceipt.receipt_number).like(Like),
                func.lower(func.coalesce(PaymentReceipt.pay_by, "")).like(Like),
                PaymentReceipt.id.in_(db.query(PaymentMethodLine.payment_id).filter(func.lower(func.coalesce(PaymentMethodLine.reference, "")).like(Like))),
            )
        )
    return Query


def ListPayments(db: Session, *, Filters: dict[str, Any], Page: int = 1, PageSize: int = 50) -> dict[str, Any]:
    Page = max(1, int(Page or 1))
    PageSize = max(1, min(int(PageSize or 50), 200))
    Query = _FilteredPayments(db, Filters)
    TotalCount = Query.count()
    Live = Query.filter(PaymentReceipt.status == "RECORDED")
    Received, Discount = Live.with_entities(func.coalesce(func.sum(PaymentReceipt.amount_paise), 0), func.coalesce(func.sum(PaymentReceipt.discount_paise), 0)).one()
    LiveIds = Live.with_entities(PaymentReceipt.id).subquery()
    ByMethod = (
        db.query(PaymentMethodLine.method, func.coalesce(func.sum(PaymentMethodLine.amount_paise), 0))
        .filter(PaymentMethodLine.payment_id.in_(db.query(LiveIds.c.id)))
        .group_by(PaymentMethodLine.method)
        .all()
    )
    Rows = Query.order_by(PaymentReceipt.payment_date.desc(), PaymentReceipt.receipt_number.desc()).offset((Page - 1) * PageSize).limit(PageSize).all()
    Names = _UserNames(db, {Row.created_by_user_id for Row in Rows} | {Row.edited_by_user_id for Row in Rows} | {Row.cancelled_by_user_id for Row in Rows})
    return {
        "page": Page,
        "pageSize": PageSize,
        "totalCount": TotalCount,
        "totals": {
            "receivedDisplay": FormatIndianRupees(int(Received or 0)),
            "discountDisplay": FormatIndianRupees(int(Discount or 0)),
            "byMethod": [
                {"method": Method, "methodLabel": METHOD_LABELS.get(Method, Method), "amountDisplay": FormatIndianRupees(int(Total or 0)), "amountPaise": int(Total or 0)}
                for Method, Total in sorted(ByMethod, key=lambda Row: -int(Row[1] or 0))
            ],
        },
        "payments": [PaymentPayload(db, Row, Names=Names, Detailed=False) for Row in Rows],
    }


def PaymentsForExport(db: Session, *, Filters: dict[str, Any]) -> list[dict[str, Any]]:
    Rows = _FilteredPayments(db, Filters).order_by(PaymentReceipt.payment_date.asc(), PaymentReceipt.receipt_number.asc()).all()
    return [PaymentPayload(db, Row, Names={}, Detailed=False) for Row in Rows]


def PaymentsForPdf(db: Session, *, PaymentIds: list[str] | None = None, Filters: dict[str, Any] | None = None) -> list[PaymentReceipt]:
    if PaymentIds:
        Ids = [Id for Id in dict.fromkeys(str(Id) for Id in PaymentIds) if Id]
        if len(Ids) > MAX_RECEIPTS_PER_PDF:
            api_error(422, "TOO_MANY_RECEIPTS", f"Choose at most {MAX_RECEIPTS_PER_PDF} receipts for one PDF.")
        Rows = db.query(PaymentReceipt).filter(PaymentReceipt.id.in_(Ids)).all()
        Order = {Id: Index for Index, Id in enumerate(Ids)}
        Rows.sort(key=lambda Row: Order.get(Row.id, 0))
    else:
        Query = _FilteredPayments(db, Filters or {})
        if Query.count() > MAX_RECEIPTS_PER_PDF:
            api_error(422, "TOO_MANY_RECEIPTS", f"That is more than {MAX_RECEIPTS_PER_PDF} receipts. Narrow the filters and try again.")
        Rows = Query.order_by(PaymentReceipt.receipt_number.asc()).all()
    if not Rows:
        api_error(404, "PAYMENT_NOT_FOUND", "No receipts to print.")
    return Rows


def ListStaff(db: Session) -> list[dict[str, Any]]:
    Rows = db.query(User).filter(User.role.in_(STAFF_ROLES), User.is_active == True).order_by(User.full_name.asc()).all()  # noqa: E712
    return [{"userId": Row.id, "name": Row.full_name} for Row in Rows]


# ----------------------------------------------------------------------------
# A student's account
# ----------------------------------------------------------------------------

ONLINE_IN_PROGRESS_MINUTES = 30


def OnlineInProgress(db: Session, StudentId: str) -> list[dict[str, Any]]:
    """2026-12-03: the parent opened the online payment in the last 30
    minutes and it has not finished: money taken at the counter now may be a
    second payment for the same invoice."""
    from datetime import timedelta

    from app.models import OnlinePaymentOrder

    Since = datetime.now(timezone.utc) - timedelta(minutes=ONLINE_IN_PROGRESS_MINUTES)
    Rows = (
        db.query(OnlinePaymentOrder)
        .filter(OnlinePaymentOrder.student_id == StudentId, OnlinePaymentOrder.status.in_(("CREATED", "ATTENTION")), OnlinePaymentOrder.created_at >= Since)
        .order_by(OnlinePaymentOrder.created_at.desc())
        .all()
    )
    Result = []
    for Row in Rows:
        try:
            Numbers = [Item.get("invoiceNumber") for Item in json.loads(Row.invoices_json or "[]") if Item.get("invoiceNumber")]
        except ValueError:
            Numbers = []
        Started = Row.created_at if Row.created_at is None or Row.created_at.tzinfo else Row.created_at.replace(tzinfo=timezone.utc)
        Result.append({"orderRef": Row.id, "status": Row.status, "amountDisplay": FormatIndianRupees(Row.amount_paise),
                       "invoiceNumbers": Numbers, "startedAt": Started.isoformat() if Started else None})
    return Result


def StudentAccount(db: Session, StudentId: str) -> dict[str, Any]:
    from app.services.payments.invoices_service import InvoicePayload, TodayInIndia

    StudentRow = db.get(Student, StudentId)
    if not StudentRow:
        api_error(404, "STUDENT_NOT_FOUND", "That student was not found.")
    UserRow = db.get(User, StudentRow.user_id)
    LevelRow = db.get(Level, StudentRow.current_level_id) if StudentRow.current_level_id else None
    Centre = db.get(PaymentCentre, StudentRow.centre_id) if StudentRow.centre_id else None
    Today = TodayInIndia()

    Invoices = (
        db.query(PaymentInvoice)
        .filter(PaymentInvoice.student_id == StudentId)
        .order_by(PaymentInvoice.invoice_date.asc(), PaymentInvoice.invoice_number.asc())
        .all()
    )
    Payments = (
        db.query(PaymentReceipt)
        .filter(PaymentReceipt.student_id == StudentId)
        .order_by(PaymentReceipt.payment_date.asc(), PaymentReceipt.created_at.asc(), PaymentReceipt.receipt_number.asc())
        .all()
    )
    Names = _UserNames(db, {Row.created_by_user_id for Row in Invoices} | {Row.cancelled_by_user_id for Row in Invoices}
                       | {Row.created_by_user_id for Row in Payments} | {Row.edited_by_user_id for Row in Payments} | {Row.cancelled_by_user_id for Row in Payments})
    LiveInvoices = [Row for Row in Invoices if Row.status != "CANCELLED"]
    LivePayments = [Row for Row in Payments if Row.status == "RECORDED"]
    Invoiced = sum(Row.amount_paise for Row in LiveInvoices)
    Received = sum(Row.amount_paise for Row in LivePayments)
    Discount = sum(Row.discount_paise or 0 for Row in LiveInvoices)
    Due = sum(InvoiceBalance(Row) for Row in LiveInvoices)
    Advance = StudentAdvanceBalance(db, StudentId)
    Overdue = sum(InvoiceBalance(Row) for Row in LiveInvoices if Row.due_date and Row.due_date < Today and InvoiceBalance(Row) > 0)

    # Statement: invoices add to the balance, payments and discounts reduce it.
    Events: list[tuple[date, int, str, dict[str, Any]]] = []
    for Row in Invoices:
        Events.append((Row.invoice_date, 0, Row.invoice_number, {
            "type": "INVOICE", "id": Row.id, "number": Row.invoice_number, "date": Row.invoice_date.isoformat(),
            "description": f"{Row.fee_name}" + (f" · {calendar_label(Row)}" if Row.billing_month else ""),
            "chargePaise": Row.amount_paise if Row.status != "CANCELLED" else 0, "creditPaise": 0,
            "cancelled": Row.status == "CANCELLED", "amountDisplay": FormatIndianRupees(Row.amount_paise),
        }))
    DiscountByPayment: dict[str, int] = defaultdict(int)
    for Allocation in _LiveAllocationsQuery(db).filter(PaymentReceipt.student_id == StudentId).all():
        DiscountByPayment[Allocation.payment_id] += Allocation.discount_paise
    for Row in Payments:
        Lines = db.query(PaymentMethodLine).filter(PaymentMethodLine.payment_id == Row.id).order_by(PaymentMethodLine.line_order).all()
        Live = Row.status == "RECORDED"
        Events.append((Row.payment_date, 1, Row.receipt_number, {
            "type": "PAYMENT", "id": Row.id, "number": Row.receipt_number, "date": Row.payment_date.isoformat(),
            "description": _MethodSummary(Lines) + (f" · discount {FormatIndianRupees(DiscountByPayment[Row.id])}" if DiscountByPayment.get(Row.id) else ""),
            "chargePaise": 0, "creditPaise": (Row.amount_paise + DiscountByPayment.get(Row.id, 0)) if Live else 0,
            "cancelled": not Live, "amountDisplay": FormatIndianRupees(Row.amount_paise),
        }))
    Refunds = db.query(PaymentRefund).filter(PaymentRefund.student_id == StudentId).order_by(PaymentRefund.refund_date.asc(), PaymentRefund.created_at.asc()).all()
    ReceiptNumbers = {Row.id: Row.receipt_number for Row in Payments}
    for Row in Refunds:
        Events.append((Row.refund_date, 2, f"R{Row.created_at.isoformat() if Row.created_at else Row.id}", {
            "type": "REFUND", "id": Row.id, "number": ReceiptNumbers.get(Row.payment_id) or "Refund", "date": Row.refund_date.isoformat(),
            "description": f"Held money given back · {METHOD_LABELS.get(Row.method, Row.method.title())}" + (f" {Row.reference}" if Row.reference else "") + f" · {Row.reason}",
            "chargePaise": Row.amount_paise, "creditPaise": 0, "cancelled": False, "amountDisplay": FormatIndianRupees(Row.amount_paise),
        }))
    Events.sort(key=lambda Item: (Item[0], Item[1], Item[2]))
    Running = 0
    Statement = []
    for _, _, _, Entry in Events:
        Running += Entry["chargePaise"] - Entry["creditPaise"]
        Statement.append({
            **Entry,
            "chargeDisplay": FormatIndianRupees(Entry["chargePaise"]) if Entry["chargePaise"] else None,
            "creditDisplay": FormatIndianRupees(Entry["creditPaise"]) if Entry["creditPaise"] else None,
            "balancePaise": Running,
            "balanceDisplay": FormatIndianRupees(abs(Running)) + (" held" if Running < 0 else ""),
        })

    Unpaid = [Row for Row in LiveInvoices if InvoiceBalance(Row) > 0]
    Refunded = sum(Row.amount_paise for Row in Refunds)
    return {
        "student": {
            "studentId": StudentRow.id,
            "name": UserRow.full_name if UserRow else "",
            "studentCode": StudentRow.student_code,
            "customId": StudentRow.custom_id,
            "levelCode": LevelRow.level_code if LevelRow else None,
            "centreName": Centre.name if Centre else None,
            "parentName": StudentRow.father_name or StudentRow.mother_name,
            "mobile": StudentRow.father_mobile or StudentRow.mother_mobile or StudentRow.parent_contact,
            "isActive": bool(StudentRow.is_active and (UserRow.is_active if UserRow else True)),
        },
        "totals": {
            "invoicedPaise": Invoiced, "invoicedDisplay": FormatIndianRupees(Invoiced),
            "receivedPaise": Received, "receivedDisplay": FormatIndianRupees(Received),
            "discountPaise": Discount, "discountDisplay": FormatIndianRupees(Discount),
            "duePaise": Due, "dueDisplay": FormatIndianRupees(Due),
            "overduePaise": Overdue, "overdueDisplay": FormatIndianRupees(Overdue),
            "advancePaise": Advance, "advanceDisplay": FormatIndianRupees(Advance),
            "refundedPaise": Refunded, "refundedDisplay": FormatIndianRupees(Refunded),
        },
        **{"receiptNumbering": _ReceiptNumberingReady(db)},
        "onlineInProgress": OnlineInProgress(db, StudentId),
        "unpaidInvoices": [InvoicePayload(Row, Today=Today) for Row in Unpaid],
        "invoices": [InvoicePayload(Row, Today=Today, CreatedByName=Names.get(Row.created_by_user_id), CancelledByName=Names.get(Row.cancelled_by_user_id)) for Row in reversed(Invoices)],
        "payments": [PaymentPayload(db, Row, Names=Names) for Row in reversed(Payments)],
        "statement": list(reversed(Statement)),
    }


def calendar_label(Invoice: PaymentInvoice) -> str:
    from app.services.payments.invoices_service import PeriodLabel

    return PeriodLabel(Invoice.billing_month, Invoice.billing_year) or ""


# 2026-12-03: moved here from dayclose_service (Close Out Day removed); Record
# Payment starts on the method this person used last.
def LastUsedMethod(db: Session, Actor: User | None) -> str | None:
    """The method on the last counter payment this person recorded."""
    if not Actor:
        return None
    Payment = (
        db.query(PaymentReceipt)
        .filter(PaymentReceipt.created_by_user_id == Actor.id, PaymentReceipt.channel == "COUNTER")
        .order_by(PaymentReceipt.created_at.desc(), PaymentReceipt.receipt_number.desc())
        .first()
    )
    if not Payment:
        return None
    Line = (
        db.query(PaymentMethodLine)
        .filter(PaymentMethodLine.payment_id == Payment.id)
        .order_by(PaymentMethodLine.amount_paise.desc(), PaymentMethodLine.line_order.asc())
        .first()
    )
    return Line.method if Line else None
