"""Confirm UPI and bank payments (2026-12-02).

Shailesh: "lets have a system in place where the admin goes and logs or clicks
a button for all the students paying through the qr code in the tax invoice
instead of razorpay, so that on clicking for one or multiple students the
payments get logged exactly as it happens for razorpay and is consistent with
the records."

Parents pay with the UPI QR or the bank details on the invoice
(pay_details). The office sees the money in the PhonePe Business app or the
bank statement, ticks the invoices in Collections > UPI And Bank Payments and
presses Record. Each row becomes an ordinary receipt through the same path as
Record Payment: its own receipt number and PDF, the WhatsApp receipt, the
student's notification and the audit entry.

  * The amount is the ticked invoice's whole balance (2026-12-03: no part
    payments, nothing kept as advance). A parent who sent a different amount
    is asked for the rest, and both references go on one receipt through
    Record Payment.
  * The UPI or bank reference is required, and one reference can be on only
    one receipt, so the same payment can never be recorded twice.
  * Each row has its own idempotency key: a double click or a retry after a
    lost reply makes one receipt.
  * Rows are saved one by one. A row that fails says why and the others are
    still recorded.
"""
from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import PaymentInvoice, PaymentMethodLine, PaymentReceipt, User
from app.services.payments.money import FormatIndianRupees

MAX_ROWS = 50
METHODS = ("UPI", "BANK_TRANSFER")
# References that name one bank transaction (a UTR or UPI reference). The
# same one can never be on two live receipts.
UNIQUE_REFERENCE_METHODS = ("UPI", "BANK_TRANSFER", "NET_BANKING")


def _ReferenceKey(Value: str) -> str:
    return re.sub(r"\s+", "", Value).upper()


def _ReceiptWithReference(db: Session, Reference: str) -> PaymentReceipt | None:
    return (
        db.query(PaymentReceipt)
        .join(PaymentMethodLine, PaymentMethodLine.payment_id == PaymentReceipt.id)
        .filter(
            PaymentReceipt.status == "RECORDED",
            PaymentMethodLine.method.in_(UNIQUE_REFERENCE_METHODS),
            func.upper(func.replace(PaymentMethodLine.reference, " ", "")) == _ReferenceKey(Reference),
        )
        .first()
    )


def _Result(db: Session, Payment: PaymentReceipt, InvoiceId: str, *, Replayed: bool) -> dict[str, Any]:
    from app.services.payments.receipts_service import AdvanceRemaining

    Advance = AdvanceRemaining(db, Payment)
    return {
        "invoiceId": InvoiceId,
        "ok": True,
        "replayed": Replayed,
        "paymentId": Payment.id,
        "receiptNumber": Payment.receipt_number,
        "amountDisplay": FormatIndianRupees(Payment.amount_paise),
        "advanceDisplay": FormatIndianRupees(Advance) if Advance else None,
    }


def _ConfirmOne(db: Session, Row: dict[str, Any], Actor: User | None) -> dict[str, Any]:
    from app.services.payments.online_service import NotifyPaymentReceived
    from app.services.payments.receipts_service import _LockStudent, _Paise, RecordPaymentInTransaction

    InvoiceId = str(Row.get("invoiceId") or "").strip()
    Key = str(Row.get("idempotencyKey") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", Key):
        api_error(422, "IDEMPOTENCY_KEY_INVALID", "Refresh the page and try again.")
    Previous = db.query(PaymentReceipt).filter(PaymentReceipt.idempotency_key == Key).first()
    if Previous:
        return _Result(db, Previous, InvoiceId, Replayed=True)

    Method = str(Row.get("method") or "").strip().upper()
    if Method not in METHODS:
        api_error(422, "METHOD_INVALID", "Choose UPI or Bank Transfer.")
    Amount = _Paise(Row.get("amountPaise"), "Amount", AllowZero=False)
    Reference = re.sub(r"\s+", " ", str(Row.get("reference") or "")).strip()[:120]
    if not Reference:
        api_error(422, "REFERENCE_REQUIRED", "Enter the UPI or bank reference number (UTR).")
    Invoice = db.get(PaymentInvoice, InvoiceId) if InvoiceId else None
    if not Invoice:
        api_error(404, "INVOICE_NOT_FOUND", "That invoice was not found. Refresh and try again.")

    StudentRow = _LockStudent(db, Invoice.student_id)
    Previous = db.query(PaymentReceipt).filter(PaymentReceipt.idempotency_key == Key).first()
    if Previous:
        db.rollback()
        return _Result(db, Previous, InvoiceId, Replayed=True)
    db.refresh(Invoice)
    if Invoice.status not in ("PENDING", "PART_PAID"):
        api_error(409, "INVOICE_NOT_UNPAID", f"{Invoice.invoice_number} is no longer unpaid. Refresh the list.")
    Used = _ReceiptWithReference(db, Reference)
    if Used:
        api_error(409, "REFERENCE_ALREADY_USED", f"Reference {Reference} is already on receipt {Used.receipt_number}.")

    from app.services.payments.receipts_service import InvoiceBalance, RecomputeInvoice

    RecomputeInvoice(db, Invoice)
    Due = InvoiceBalance(Invoice)
    from app.services.payments import receipts_service

    if Amount != Due and not receipts_service.ALLOW_OLD_STYLE_PAYMENTS:
        api_error(
            422, "AMOUNT_NOT_FULL",
            f"{Invoice.invoice_number} has {FormatIndianRupees(Due)} due and only the full amount is accepted. "
            "If the parent sent a different amount, ask for the rest and record both references together in Record Payment.",
        )
    Request = {
        "paymentDate": Row.get("paymentDate"),
        "methods": [{"method": Method, "amountPaise": Amount, "reference": Reference}],
        "allocations": [{"invoiceId": Invoice.id, "amountPaise": Amount}],
    }
    Payment = RecordPaymentInTransaction(db, StudentRow=StudentRow, Request=Request, IdempotencyKey=Key, Actor=Actor)
    if Payment is None:
        Previous = db.query(PaymentReceipt).filter(PaymentReceipt.idempotency_key == Key).first()
        if Previous:
            return _Result(db, Previous, InvoiceId, Replayed=True)
        api_error(409, "PAYMENT_NOT_SAVED", "The payment was not saved. Refresh the page and try again.")
    NotifyPaymentReceived(db, Payment)
    db.commit()
    return _Result(db, Payment, InvoiceId, Replayed=False)


def ConfirmPayments(db: Session, *, Rows: list[dict[str, Any]], Actor: User | None) -> dict[str, Any]:
    """Collections > UPI And Bank Payments > Record: one receipt per row."""
    if not Rows:
        api_error(422, "NOTHING_TO_RECORD", "Tick at least one invoice.")
    if len(Rows) > MAX_ROWS:
        api_error(422, "TOO_MANY_ROWS", f"Record at most {MAX_ROWS} payments at a time.")
    Results = []
    for Row in Rows:
        InvoiceId = str((Row or {}).get("invoiceId") or "")
        try:
            Results.append(_ConfirmOne(db, Row or {}, Actor))
        except HTTPException as Error:
            db.rollback()
            Detail = Error.detail if isinstance(Error.detail, dict) else {"code": "ERROR", "message": str(Error.detail)}
            Results.append({"invoiceId": InvoiceId, "ok": False, "code": Detail.get("code"), "message": Detail.get("message")})
    Recorded = sum(1 for Item in Results if Item["ok"])
    return {"recorded": Recorded, "failed": len(Results) - Recorded, "results": Results}
