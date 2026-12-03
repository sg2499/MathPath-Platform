"""Payments integrity check (2026-12-03, Shailesh: "make sure no other
discrepancies as such is encountered"). Read-only unless --write-off-advance.

Reports:
  1. invoices part-paid (paid something, still owe something);
  2. money held as advance (a receipt's money not on any invoice);
  3. invoices whose stored paid / discount / status do not match their live
     allocations;
  4. receipts whose method lines do not add up to the receipt;
  5. live allocations to a cancelled invoice or from a cancelled receipt;
  6. more than one live monthly invoice for the same student and month.

--write-off-advance (with --reason): lowers each receipt that still holds
advance by that amount (its largest method line first), with an audit entry,
so no advance is left. For the two old-portal advances (MP-ST-0144 ₹100,
MP-ST-0023 ₹200), settled outside the platform.
"""
from __future__ import annotations

import argparse
from collections import defaultdict

from sqlalchemy import func

from app.database import SessionLocal
from app.models import PaymentAllocation, PaymentInvoice, PaymentMethodLine, PaymentReceipt, Student
from app.services.payments.audit import WritePaymentAudit
from app.services.payments.money import FormatIndianRupees
from app.services.payments.receipts_service import AdvanceRemaining


def _Code(Db, StudentId: str) -> str:
    Row = Db.get(Student, StudentId)
    return Row.student_code if Row else StudentId


def Check(Db) -> dict[str, list[str]]:
    Problems: dict[str, list[str]] = defaultdict(list)
    Live = {}
    for InvoiceId, Kind, Amount, Discount in (
        Db.query(PaymentAllocation.invoice_id, PaymentReceipt.status, func.sum(PaymentAllocation.amount_paise), func.sum(PaymentAllocation.discount_paise))
        .join(PaymentReceipt, PaymentAllocation.payment_id == PaymentReceipt.id)
        .filter(PaymentAllocation.released_at.is_(None))
        .group_by(PaymentAllocation.invoice_id, PaymentReceipt.status)
        .all()
    ):
        if Kind == "RECORDED":
            Live[InvoiceId] = (int(Amount or 0), int(Discount or 0))
    for Invoice in Db.query(PaymentInvoice).all():
        Paid, Discount = Live.get(Invoice.id, (0, 0))
        Code = _Code(Db, Invoice.student_id)
        if Invoice.status == "CANCELLED":
            if Paid or Discount:
                Problems["5. Live payments on a cancelled invoice"].append(f"{Invoice.invoice_number} ({Code}) {FormatIndianRupees(Paid + Discount)}")
            continue
        Settled = Paid + Discount
        Expected = "PAID" if Settled >= Invoice.amount_paise else ("PART_PAID" if Settled > 0 else "PENDING")
        if Settled and Settled < Invoice.amount_paise:
            Problems["1. Part-paid invoices"].append(f"{Invoice.invoice_number} ({Code}): {FormatIndianRupees(Settled)} of {FormatIndianRupees(Invoice.amount_paise)}")
        if (Invoice.paid_paise or 0) != Paid or (Invoice.discount_paise or 0) != Discount or Invoice.status != Expected:
            Problems["3. Stored figures differ from the payments"].append(
                f"{Invoice.invoice_number} ({Code}): stored {Invoice.status} paid {FormatIndianRupees(Invoice.paid_paise or 0)}, "
                f"payments say {Expected} paid {FormatIndianRupees(Paid)}"
            )
    for Payment in Db.query(PaymentReceipt).filter(PaymentReceipt.status == "RECORDED").all():
        Advance = AdvanceRemaining(Db, Payment)
        if Advance > 0:
            Problems["2. Money held as advance"].append(f"{Payment.receipt_number} ({_Code(Db, Payment.student_id)}): {FormatIndianRupees(Advance)}")
        Lines = Db.query(func.sum(PaymentMethodLine.amount_paise)).filter(PaymentMethodLine.payment_id == Payment.id).scalar() or 0
        if int(Lines) != Payment.amount_paise:
            Problems["4. Method lines do not add up"].append(f"{Payment.receipt_number}: lines {FormatIndianRupees(int(Lines))}, receipt {FormatIndianRupees(Payment.amount_paise)}")
    for Number, Code in (
        Db.query(PaymentReceipt.receipt_number, Student.student_code)
        .join(PaymentAllocation, PaymentAllocation.payment_id == PaymentReceipt.id)
        .join(Student, Student.id == PaymentReceipt.student_id)
        .filter(PaymentReceipt.status == "CANCELLED", PaymentAllocation.released_at.is_(None))
        .distinct()
        .all()
    ):
        Problems["5. Live allocations from a cancelled receipt"].append(f"{Number} ({Code})")
    for StudentId, Period, Count in (
        Db.query(PaymentInvoice.student_id, PaymentInvoice.period_key, func.count(PaymentInvoice.id))
        .filter(PaymentInvoice.billing_type == "MONTHLY", PaymentInvoice.status != "CANCELLED", PaymentInvoice.period_key.isnot(None))
        .group_by(PaymentInvoice.student_id, PaymentInvoice.period_key)
        .having(func.count(PaymentInvoice.id) > 1)
        .all()
    ):
        Problems["6. More than one monthly invoice for a month"].append(f"{_Code(Db, StudentId)} {Period}: {Count}")
    return Problems


def WriteOffAdvance(Db, Reason: str) -> list[str]:
    Done = []
    for Payment in Db.query(PaymentReceipt).filter(PaymentReceipt.status == "RECORDED").order_by(PaymentReceipt.receipt_number).all():
        Advance = AdvanceRemaining(Db, Payment)
        if Advance <= 0:
            continue
        Before = {"amountPaise": Payment.amount_paise}
        Left = Advance
        for Line in Db.query(PaymentMethodLine).filter(PaymentMethodLine.payment_id == Payment.id).order_by(PaymentMethodLine.amount_paise.desc()).all():
            Take = min(Line.amount_paise, Left)
            Line.amount_paise -= Take
            Left -= Take
            if not Left:
                break
        Payment.amount_paise -= Advance
        WritePaymentAudit(Db, EntityType="PAYMENT", EntityId=Payment.id, Action="ADVANCE_WRITTEN_OFF", Actor=None, ActorName="MathPath",
                          Before=Before, After={"amountPaise": Payment.amount_paise, "writtenOffPaise": Advance}, Reason=Reason)
        Done.append(f"{Payment.receipt_number} ({_Code(Db, Payment.student_id)}): {FormatIndianRupees(Advance)} written off")
    Db.commit()
    return Done


def main() -> None:
    Parser = argparse.ArgumentParser()
    Parser.add_argument("--write-off-advance", action="store_true")
    Parser.add_argument("--reason", default="Old-portal advance, settled outside the platform (3 Dec 2026)")
    Args = Parser.parse_args()
    Db = SessionLocal()
    try:
        if Args.write_off_advance:
            for Line in WriteOffAdvance(Db, Args.reason) or ["No advance to write off."]:
                print(Line)
        Problems = Check(Db)
        if not Problems:
            print("No discrepancies found.")
        for Title in sorted(Problems):
            print(f"{Title}: {len(Problems[Title])}")
            for Line in Problems[Title][:40]:
                print("   ", Line)
    finally:
        Db.close()


if __name__ == "__main__":
    main()
