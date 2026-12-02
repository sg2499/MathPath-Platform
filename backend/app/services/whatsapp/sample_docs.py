"""The PDF attached to a test message and to Meta's review (2026-12-02).

Shailesh: "test should also show the correct template and exactly what the
real parent would see". Send A Test and a template's review sample used to
attach a plain placeholder page. They now attach a tax invoice or money
receipt made by the very layouts a parent gets (invoice_pdf), with today's
letterhead, centre and UPI box, filled with the template's own example
values (Aarav Sharma, MP-ST-0104, MP-INV-0001227 ...) so the text and the
document agree and no real family's details are used.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.models import PaymentCentre, PaymentInvoice
from app.services.payments.money import SplitInclusiveGst

DEFAULT_GST_BPS = 1800


def _Paise(Value: str | None, Fallback: int = 110000) -> int:
    try:
        return int(round(float(str(Value).replace(",", "")) * 100))
    except (TypeError, ValueError):
        return Fallback


def _Snapshot(Db: Session, Examples: dict[str, str]) -> dict[str, Any]:
    from app.services.payments.invoices_service import _BusinessSnapshot

    Centre = (
        Db.query(PaymentCentre).filter(PaymentCentre.is_active.is_(True)).order_by(PaymentCentre.display_order, PaymentCentre.name).first()
    )
    Name = Examples.get("student_name") or "Aarav Sharma"
    return {
        "business": _BusinessSnapshot(Db),
        "centre": {"name": Centre.name, "address": Centre.address, "phone": Centre.phone, "all": None} if Centre else {"name": None, "address": None, "phone": None, "all": []},
        "student": {
            "name": Name,
            "studentCode": Examples.get("student_id") or "MP-ST-0104",
            "customId": None,
            "parentName": f"Parent of {Name.split()[0]}",
            "mobile": "+91 98300 00000",
            "email": None,
            "address": None,
            "levelCode": "PM-L3",
            "levelName": "Preparatory Level 3",
        },
    }


def SampleInvoice(Db: Session, Examples: dict[str, str], *, Status: str = "PENDING") -> PaymentInvoice:
    """A tax invoice that is never saved, shaped like a real monthly fee."""
    Amount = _Paise(Examples.get("amount") or Examples.get("amount_due"))
    Split = SplitInclusiveGst(Amount, DEFAULT_GST_BPS)
    Today = date.today()
    Items = Examples.get("invoice_items") or "Monthly fee, December 2026"
    Snapshot = _Snapshot(Db, Examples)
    return PaymentInvoice(
        invoice_number=Examples.get("invoice_no") or "MP-INV-0001227",
        student_id="sample",
        invoice_date=Today,
        due_date=Today + timedelta(days=10),
        status=Status,
        fee_name="Monthly Fee",
        description=f"Math Path Abacus · {Snapshot['student']['levelCode']} · {Items}",
        billing_month=12,
        billing_year=Today.year,
        gst_rate_bps=DEFAULT_GST_BPS,
        gst_included=True,
        amount_paise=Amount,
        taxable_paise=Split["taxablePaise"],
        cgst_paise=Split["cgstPaise"],
        sgst_paise=Split["sgstPaise"],
        paid_paise=0,
        discount_paise=0,
        snapshot_json=json.dumps(Snapshot, ensure_ascii=False),
    )


def SampleInvoicePdf(Db: Session, Examples: dict[str, str]) -> tuple[bytes, str]:
    from app.services.payments.invoice_pdf import RenderInvoicesPdf
    from app.services.payments.pay_details import PayDetails

    Invoice = SampleInvoice(Db, Examples)
    return RenderInvoicesPdf([Invoice], Title=f"Tax Invoice {Invoice.invoice_number}", PayDetails=PayDetails(Db)), f"{Invoice.invoice_number}.pdf"


def SampleReceiptPdf(Db: Session, Examples: dict[str, str]) -> tuple[bytes, str]:
    from app.services.payments.invoice_pdf import RenderReceiptsPdf

    Amount = _Paise(Examples.get("amount"))
    Number = Examples.get("receipt_no") or "MP-MRCPT-1050"
    Mode = (Examples.get("payment_mode") or "by UPI").removeprefix("by ").strip()
    Method = {"upi": "UPI", "cash": "Cash", "cheque": "Cheque", "bank transfer": "Bank Transfer", "net banking": "Net Banking"}.get(Mode.lower(), Mode.title() or "UPI")
    Payload = {
        "receiptNumber": Number,
        "paymentDate": date.today().isoformat(),
        "status": "RECORDED",
        "payBy": None,
        "receivedByName": "MathPath Office",
        "allocations": [{
            "released": False, "releaseReason": None, "kind": "DIRECT",
            "invoiceNumber": (Examples.get("invoice_nos") or "MP-INV-0001227").split(",")[0].strip(),
            "feeName": "Monthly Fee", "periodLabel": "December 2026",
            "amountPaise": Amount, "discountPaise": 0, "invoiceBalanceDisplay": "₹" + (Examples.get("balance_due") or "0.00"),
        }],
        "methods": [{"methodLabel": Method, "reference": "633618969873" if Method == "UPI" else None, "amountPaise": Amount}],
        "amountPaise": Amount,
        "discountPaise": 0,
        "advancePaise": 0,
        "note": None,
    }
    return RenderReceiptsPdf([(_Snapshot(Db, Examples), Payload)], Title=f"Money Receipt {Number}"), f"{Number}.pdf"


def SamplePdfFor(Db: Session, Document: str | None, Examples: dict[str, str]) -> tuple[bytes, str]:
    """The sample for a template's document kind (INVOICE or RECEIPT)."""
    if Document == "RECEIPT":
        return SampleReceiptPdf(Db, Examples)
    return SampleInvoicePdf(Db, Examples)
