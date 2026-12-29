"""Bills for internal use that is paid for (2026-12-29, Shailesh: "even if
its free or billed we have all the bases covered"): a trainee teacher buys
the training books.

  * One bill (MP-TB-0001) per internal use entry, to a named person. Never a
    student invoice: nothing here reaches dues, advances, reminders or
    WhatsApp.
  * Prices are the item's price on the day, GST and the discount are worked
    out by the invoices' own pricing (invoice_builder.PriceLines).
  * Paid in full with one method, at once or later. Cancelled whole.
  * The money counts in Collections, the totals on Home and Overview
    (reports_service) on the day it was paid, and the bill is in the Invoice
    Register on the day it was raised.
"""
from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import FeeItem, InternalBill, InternalUse, PaymentCentre, User
from app.services.payments.articles_service import PriceOn
from app.services.payments.audit import WritePaymentAudit
from app.services.payments.inventory_service import _Clean, _ParseDay, _Today
from app.services.payments.invoice_builder import DiscountText, PriceLines, _PricedPayload
from app.services.payments.money import FormatIndianRupees, PaiseToRupeesString
from app.services.payments.numbering import TakeNextNumber

STATUS_LABELS = {"PENDING": "To Collect", "PAID": "Paid", "CANCELLED": "Cancelled"}
# A "paid" bill entered by mistake has no money to give back.
NEVER_RECEIVED = "NOT_RECEIVED"


def BillOf(db: Session, EntryId: str) -> InternalBill | None:
    """Call with the entry's row locked before changing the bill."""
    Bill = db.query(InternalBill).filter(InternalBill.internal_use_id == EntryId).first()
    if Bill:
        db.refresh(Bill)
    return Bill


def _CheckedPayment(Request: dict[str, Any], NotBefore: date) -> dict[str, Any]:
    from app.services.payments.receipts_service import COUNTER_METHODS, METHOD_LABELS, REFERENCE_REQUIRED

    Method = str(Request.get("method") or "").strip().upper()
    if Method not in COUNTER_METHODS:
        api_error(422, "METHOD_INVALID", "Choose how the money was paid.")
    Reference = _Clean(Request.get("reference"), 120)
    if Method in REFERENCE_REQUIRED and not Reference:
        api_error(422, "REFERENCE_REQUIRED", f"Enter the {METHOD_LABELS[Method]} reference number.")
    Day = _ParseDay(Request.get("date"))
    if Day < NotBefore:
        api_error(422, "PAID_BEFORE_BILL", "The payment cannot be dated before the bill.")
    return {"method": Method, "reference": Reference, "date": Day}


def CheckedBill(db: Session, Request: dict[str, Any], Needs: list[tuple[FeeItem, int]], Day: date, *, Preview: bool = False) -> dict[str, Any]:
    Today = _Today()
    if (Day.year, Day.month) != (Today.year, Today.month):
        # An earlier month's GST may already be filed.
        api_error(422, "BILL_DATE_TOO_OLD", "A bill can only be dated in the current month. Choose a date in this month.")
    Specs = [{"item": Item, "quantity": Quantity, "unitPaise": PriceOn(db, Item, Day), "description": Item.name} for Item, Quantity in Needs]
    Type = str(Request.get("discountType") or "").strip().upper()
    Value = str(Request.get("discountValue") if Request.get("discountValue") is not None else "").strip()
    Priced = PriceLines(Specs, {"type": Type, "value": Value} if Type and Value else None)
    Reason = _Clean(Request.get("discountReason"), 300)
    if not Preview:
        if Priced["hasDiscount"] and not Reason:
            api_error(422, "DISCOUNT_REASON_REQUIRED", "Please give a reason for the discount.")
        if Priced["totalPaise"] <= 0:
            api_error(422, "NOTHING_TO_BILL", "The bill comes to zero. Choose Free instead.")
        if Request.get("expectedTotalPaise") is not None and int(Request["expectedTotalPaise"]) != Priced["totalPaise"]:
            api_error(409, "PRICE_CHANGED", f"A price has just changed: this bill is now {FormatIndianRupees(Priced['totalPaise'])}. Please check it and save again.")
    return {
        "priced": Priced,
        "date": Day,
        "phone": _Clean(Request.get("phone"), 30),
        "reason": Reason if Priced["hasDiscount"] else None,
        "payment": _CheckedPayment(Request["payment"], Day) if Request.get("payment") else None,
    }


def PreviewPayload(Checked: dict[str, Any]) -> dict[str, Any]:
    return _PricedPayload(Checked["priced"])


def _AuditShape(Bill: InternalBill) -> dict[str, Any]:
    from app.services.payments.receipts_service import METHOD_LABELS

    return {
        "bill": Bill.bill_number, "billedTo": Bill.billed_to, "amount": PaiseToRupeesString(Bill.amount_paise), "date": Bill.bill_date.isoformat(),
        "status": STATUS_LABELS[Bill.status], "method": METHOD_LABELS.get(Bill.method) if Bill.method else None, "reference": Bill.reference,
    }


def _MarkPaid(db: Session, Bill: InternalBill, Payment: dict[str, Any], Actor: User | None) -> None:
    Bill.status = "PAID"
    Bill.payment_date = Payment["date"]
    Bill.method = Payment["method"]
    Bill.reference = Payment["reference"]
    Bill.received_by_user_id = Actor.id if Actor else None
    Bill.received_by_name = Actor.full_name if Actor else None
    db.flush()
    WritePaymentAudit(db, EntityType="INTERNAL_BILL", EntityId=Bill.id, Action="PAID", Actor=Actor, After=_AuditShape(Bill))


def RaiseBill(db: Session, Entry: InternalUse, Checked: dict[str, Any], PurposeLabel: str, Actor: User | None) -> InternalBill:
    """Inside the entry's transaction: the entry and its bill are saved together."""
    from app.services.payments.invoices_service import _BusinessSnapshot, _CentreSnapshot

    Priced = Checked["priced"]
    Centres = db.query(PaymentCentre).order_by(PaymentCentre.display_order.asc(), PaymentCentre.name.asc()).all()
    Snapshot = {
        "internal": True,
        "purpose": PurposeLabel,
        "entryNumber": Entry.entry_number,
        "business": _BusinessSnapshot(db),
        "centre": _CentreSnapshot(db, Entry.centre_id, Centres),
        "student": {"name": Entry.given_to, "mobile": Checked["phone"]},
        "lines": [
            {
                "lineNo": Line["lineNo"], "name": Line["item"].name, "description": Line["description"], "quantity": Line["quantity"], "unitPaise": Line["unitPaise"],
                "grossPaise": Line["grossPaise"], "discountPaise": Line["discountPaise"], "netPaise": Line["netPaise"], "sharePaise": Line["sharePaise"],
                "finalPaise": Line["finalPaise"], "isKit": False, "gstIncluded": bool(Line["item"].gst_included),
            }
            for Line in Priced["lines"]
        ],
        "subtotalPaise": Priced["subtotalPaise"],
        "invoiceDiscountPaise": Priced["invoiceDiscountPaise"],
        "invoiceDiscountText": DiscountText(Priced["invoiceDiscountType"], Priced["invoiceDiscountValue"]),
    }
    Bill = InternalBill(
        internal_use_id=Entry.id, bill_number=TakeNextNumber(db, "INTERNAL_BILL"), bill_date=Checked["date"], billed_to=Entry.given_to, phone=Checked["phone"],
        centre_id=Entry.centre_id, amount_paise=Priced["totalPaise"], taxable_paise=Priced["taxablePaise"], cgst_paise=Priced["cgstPaise"], sgst_paise=Priced["sgstPaise"],
        gst_rate_bps=Priced["gstRateBps"], gst_included=Priced["gstIncluded"], discount_reason=Checked["reason"], snapshot_json=json.dumps(Snapshot, sort_keys=True), status="PENDING",
    )
    db.add(Bill)
    db.flush()
    WritePaymentAudit(db, EntityType="INTERNAL_BILL", EntityId=Bill.id, Action="CREATE", Actor=Actor, After=_AuditShape(Bill), Reason=Checked["reason"])
    if Checked["payment"]:
        _MarkPaid(db, Bill, Checked["payment"], Actor)
    return Bill


def PayBill(db: Session, Bill: InternalBill, Request: dict[str, Any], Actor: User | None) -> None:
    if Bill.status != "PENDING":
        api_error(409, "BILL_ALREADY_PAID", f"{Bill.bill_number} is already paid. Refresh to see it.")
    _MarkPaid(db, Bill, _CheckedPayment(Request, Bill.bill_date), Actor)


def CancelBill(db: Session, Bill: InternalBill, Reason: str, Refund: dict[str, Any], Actor: User | None) -> None:
    """The bill keeps its number. Its money leaves Collections, as a cancelled
    receipt's does, and how it went back is kept."""
    from app.services.payments.receipts_service import METHOD_LABELS, REFUND_METHODS

    Before = _AuditShape(Bill)
    By = None
    if Bill.status == "PAID":
        Method = str(Refund.get("method") or "").strip().upper()
        if Method != NEVER_RECEIVED and Method not in REFUND_METHODS:
            api_error(422, "REFUND_REQUIRED", f"{FormatIndianRupees(Bill.amount_paise)} was received on {Bill.bill_number}. Choose how it was given back.")
        Reference = _Clean(Refund.get("reference"), 120)
        if Method in ("UPI", "BANK_TRANSFER", "RAZORPAY", "CHEQUE") and not Reference:
            api_error(422, "REFERENCE_REQUIRED", f"Enter the {METHOD_LABELS[Method]} reference of the refund.")
        if Method != NEVER_RECEIVED:
            Day = _ParseDay(Refund.get("date"))
            if Day < Bill.payment_date:
                api_error(422, "REFUND_BEFORE_PAYMENT", "The money cannot go back before it was received.")
            Bill.refund_date = Day
            By = METHOD_LABELS[Method]
        Bill.refund_method = Method
        Bill.refund_reference = Reference
    Bill.status = "CANCELLED"
    Bill.cancel_reason = Reason
    db.flush()
    WritePaymentAudit(db, EntityType="INTERNAL_BILL", EntityId=Bill.id, Action="CANCEL", Actor=Actor, Before=Before,
                      After={**_AuditShape(Bill), "refundedBy": By, "refundReference": Bill.refund_reference}, Reason=Reason)


def BillPayload(Bill: InternalBill) -> dict[str, Any]:
    from app.services.payments.receipts_service import METHOD_LABELS

    return {
        "billNumber": Bill.bill_number,
        "amountPaise": Bill.amount_paise,
        "amountDisplay": FormatIndianRupees(Bill.amount_paise),
        "phone": Bill.phone,
        "discountReason": Bill.discount_reason,
        "status": Bill.status,
        "statusLabel": STATUS_LABELS[Bill.status],
        "paymentDate": Bill.payment_date.isoformat() if Bill.payment_date else None,
        "methodLabel": METHOD_LABELS.get(Bill.method, Bill.method) if Bill.method else None,
        "reference": Bill.reference,
        "receivedByName": Bill.received_by_name,
        "refundLabel": "Money was never received" if Bill.refund_method == NEVER_RECEIVED else f"Given back by {METHOD_LABELS.get(Bill.refund_method, Bill.refund_method)}" if Bill.refund_method else None,
    }


def ToCollect(db: Session, EntryIds=None) -> dict[str, Any]:
    Query = db.query(func.count(InternalBill.id), func.coalesce(func.sum(InternalBill.amount_paise), 0)).filter(InternalBill.status == "PENDING")
    if EntryIds is not None:
        Query = Query.filter(InternalBill.internal_use_id.in_(EntryIds))
    Count, Total = Query.one()
    return {"count": int(Count), "paise": int(Total), "display": FormatIndianRupees(int(Total))}


# --------------------------------------------------------------------------
# What the money reports read
# --------------------------------------------------------------------------

def PaidBills(db: Session, From: date, To: date) -> list[InternalBill]:
    """Paid from From to To, both included."""
    return (
        db.query(InternalBill)
        .filter(InternalBill.status == "PAID", InternalBill.payment_date >= From, InternalBill.payment_date <= To)
        .order_by(InternalBill.payment_date.asc(), InternalBill.bill_number.asc())
        .all()
    )


def PaidBetween(db: Session, Start: date, End: date) -> int:
    """From Start up to, not including, End."""
    return int(
        db.query(func.coalesce(func.sum(InternalBill.amount_paise), 0))
        .filter(InternalBill.status == "PAID", InternalBill.payment_date >= Start, InternalBill.payment_date < End)
        .scalar() or 0
    )


def PaymentRow(Bill: InternalBill) -> dict[str, Any]:
    """One row in the Collections list, beside the students' receipts."""
    from app.services.payments.receipts_service import METHOD_LABELS

    return {
        "paymentId": Bill.id, "receiptNumber": Bill.bill_number, "studentId": None, "studentName": Bill.billed_to, "studentCode": "Internal Use",
        "centreName": (json.loads(Bill.snapshot_json).get("centre") or {}).get("name"),
        "paymentDate": Bill.payment_date.isoformat(), "receivedByName": Bill.received_by_name,
        "amountPaise": Bill.amount_paise, "amountDisplay": FormatIndianRupees(Bill.amount_paise),
        "methodSummary": f"{METHOD_LABELS.get(Bill.method, Bill.method)} {FormatIndianRupees(Bill.amount_paise)}", "status": "RECORDED",
    }


def RegisterRows(db: Session, *, From: date | None, To: date | None, CentreId: str | None, IncludeCancelled: bool) -> list[dict[str, Any]]:
    Query = db.query(InternalBill)
    if From:
        Query = Query.filter(InternalBill.bill_date >= From)
    if To:
        Query = Query.filter(InternalBill.bill_date <= To)
    if CentreId:
        Query = Query.filter(InternalBill.centre_id == (None if CentreId == "NONE" else CentreId))
    if not IncludeCancelled:
        Query = Query.filter(InternalBill.status != "CANCELLED")
    Out = []
    for Bill in Query.order_by(InternalBill.bill_date.asc(), InternalBill.bill_number.asc()).all():
        Snap = json.loads(Bill.snapshot_json)
        for Line in Snap["lines"]:
            Out.append({
                "invoiceNumber": Bill.bill_number, "invoiceDate": Bill.bill_date.isoformat(), "studentName": Bill.billed_to, "studentCode": "",
                "centreName": (Snap.get("centre") or {}).get("name") or "", "type": "Internal Use", "status": Bill.status,
                "invoiceTotalPaise": Bill.amount_paise, "taxablePaise": Bill.taxable_paise, "cgstPaise": Bill.cgst_paise, "sgstPaise": Bill.sgst_paise,
                "paidPaise": Bill.amount_paise if Bill.status == "PAID" else 0, "paymentDiscountPaise": 0,
                "balancePaise": Bill.amount_paise if Bill.status == "PENDING" else 0,
                "discountReason": Bill.discount_reason or "", "approvedBy": "",
                "lineNo": Line["lineNo"], "item": Line["name"], "quantity": Line["quantity"], "ratePaise": Line["unitPaise"],
                "lineDiscountPaise": Line["discountPaise"], "invoiceDiscountSharePaise": Line["sharePaise"], "lineAmountPaise": Line["finalPaise"], "kit": "", "handedOver": "",
            })
    return Out


def BillPdf(db: Session, EntryId: str) -> tuple[bytes, str]:
    """In the invoices' own layout."""
    from app.services.payments.invoice_pdf import RenderInvoicesPdf, _FormatDate
    from app.services.payments.pay_details import PayDetails
    from app.services.payments.receipts_service import METHOD_LABELS

    Bill = db.query(InternalBill).filter(InternalBill.internal_use_id == EntryId).first()
    if not Bill:
        api_error(404, "BILL_NOT_FOUND", "This entry has no bill.")
    Snap = json.loads(Bill.snapshot_json)
    Snap["extraDetails"] = [["Bill for", Snap["purpose"]], ["Entry", Snap["entryNumber"]]]

    def _Told(*Parts) -> str:
        return " · ".join(Part for Part in Parts if Part)

    if Bill.payment_date and Bill.refund_method != NEVER_RECEIVED:
        Snap["extraDetails"].append(["Paid", _Told(_FormatDate(Bill.payment_date), METHOD_LABELS.get(Bill.method, Bill.method), Bill.reference)])
    if Bill.refund_date:
        Snap["extraDetails"].append(["Given back", _Told(_FormatDate(Bill.refund_date), METHOD_LABELS.get(Bill.refund_method, Bill.refund_method), Bill.refund_reference)])
    Paper = SimpleNamespace(
        invoice_number=Bill.bill_number, invoice_date=Bill.bill_date, due_date=None, status=Bill.status, snapshot_json=json.dumps(Snap), fee_name="", description="",
        invoice_type=None, billing_month=None, billing_year=None, gst_rate_bps=Bill.gst_rate_bps, gst_included=Bill.gst_included, amount_paise=Bill.amount_paise,
        taxable_paise=Bill.taxable_paise, cgst_paise=Bill.cgst_paise, sgst_paise=Bill.sgst_paise, paid_paise=Bill.amount_paise if Bill.status == "PAID" else 0,
        discount_paise=0, cancel_reason=Bill.cancel_reason,
    )
    return RenderInvoicesPdf([Paper], Title=f"Tax Invoice {Bill.bill_number}", PayDetails=PayDetails(db)), f"{Bill.bill_number}.pdf"
