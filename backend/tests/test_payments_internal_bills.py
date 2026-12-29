"""Internal use that is paid for (2026-12-29, Shailesh: "even if its free or
billed we have all the bases covered")."""

import io
from datetime import date

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from app.models import InternalBill, InternalUse, PaymentBusinessProfile, PaymentInvoice, PaymentReceipt
from app.services.payments import home_service as home
from app.services.payments import insights_service as insights
from app.services.payments import internal_bills as bills
from app.services.payments import internal_use_service as internal
from app.services.payments import invoice_builder as builder
from app.services.payments import invoice_export as export
from app.services.payments import invoice_pdf
from app.services.payments import inventory_service as stock
from app.services.payments import ledger_reports as reports
from app.services.payments import receipts_service as rec
from app.services.payments import reports_service as money
from tests.test_payments_billing_release2 import KEY, _balance, _cash
from tests.test_payments_internal_use import ABACUS, BOOK, _give, _today, world  # noqa: F401
from tests.test_payments_phase2_invoices import _code

CASH = {"method": "CASH", "date": "2026-12-29"}


def _bill(world, wanted=((BOOK, 1), (ABACUS, 2)), **extra):
    return _give(world, list(wanted), **{"billed": True, "phone": "98300 11111", "payment": CASH, **extra})


def test_a_billed_entry_has_a_paid_tax_bill_and_no_student_invoice(world):  # noqa: F811
    db, admin, items, centres = world
    entry = _bill(world)
    bill = entry["bill"]
    assert (bill["billNumber"], bill["amountPaise"], bill["statusLabel"], bill["methodLabel"], bill["receivedByName"]) == ("MP-TB-0001", 100000, "Paid", "Cash", "Admin One")
    row = db.query(InternalBill).one()
    # ₹1,000 with 18% inside, exactly as a student's invoice splits it.
    assert (row.taxable_paise, row.cgst_paise + row.sgst_paise, row.taxable_paise + row.cgst_paise + row.sgst_paise) == (84746, 15254, 100000)
    assert db.query(PaymentInvoice).count() == db.query(PaymentReceipt).count() == 0
    assert money.DuesReport(db, Filters={})["total"]["paise"] == 0
    assert _balance(db, items[BOOK], centres["RAJARHAT"]) == 3
    assert _give(world, [(BOOK, 1)])["bill"] is None
    assert _bill(world, [(BOOK, 1)])["bill"]["billNumber"] == "MP-TB-0002"


def test_a_discount_needs_a_reason_and_a_free_bill_is_refused(world):  # noqa: F811
    db, admin, items, centres = world
    preview = internal.PreviewBill(db, Request={"date": "2026-12-28", "discountType": "PERCENT", "discountValue": "10", "lines": [{"feeItemId": items[BOOK], "quantity": 2}]})
    assert (preview["subtotalPaise"], preview["invoiceDiscountPaise"], preview["totalPaise"]) == (100000, 10000, 90000)
    for extra, code in (({"discountType": "FIXED", "discountValue": "100"}, "DISCOUNT_REASON_REQUIRED"),
                        ({"discountType": "PERCENT", "discountValue": "100", "discountReason": "gift"}, "NOTHING_TO_BILL"),
                        ({"payment": {"method": "UPI"}}, "REFERENCE_REQUIRED"),
                        ({"payment": {"method": "RAZORPAY"}}, "METHOD_INVALID"),
                        ({"payment": {**CASH, "date": "2026-12-27"}}, "PAID_BEFORE_BILL"),
                        ({"expectedTotalPaise": 99900}, "PRICE_CHANGED"),
                        ({"date": "2026-11-30"}, "BILL_DATE_TOO_OLD")):
        with pytest.raises(Exception) as caught:
            _bill(world, **extra)
        assert _code(caught) == code
        db.rollback()
    assert db.query(InternalUse).count() == 0 and _balance(db, items[BOOK], centres["RAJARHAT"]) == 4
    done = _bill(world, discountType="FIXED", discountValue="100", discountReason="staff price", expectedTotalPaise=90000)
    assert done["bill"]["amountPaise"] == 90000 and done["bill"]["discountReason"] == "staff price"


def test_pay_later_is_collected_once_in_full(world):  # noqa: F811
    db, admin, items, centres = world
    entry = _bill(world, payment=None)
    assert entry["bill"]["statusLabel"] == "To Collect"
    listed = internal.ListInternalUses(db, Filters={"status": "TO_COLLECT"})
    assert listed["totalCount"] == 1 and listed["toCollect"] == {"count": 1, "paise": 100000, "display": "₹1,000.00"}
    assert home.PaymentsHome(db)["attention"]["internalBills"]["display"] == "₹1,000.00"
    assert money.CollectionsReport(db, Filters={})["total"]["paise"] == 0
    paid = internal.RecordBillPayment(db, EntryId=entry["entryId"], Request={"method": "UPI", "reference": "UPI123", "date": "2026-12-29"}, Actor=admin)
    assert (paid["bill"]["status"], paid["bill"]["reference"]) == ("PAID", "UPI123")
    assert home.PaymentsHome(db)["attention"]["internalBills"] is None
    with pytest.raises(Exception) as caught:
        internal.RecordBillPayment(db, EntryId=entry["entryId"], Request=CASH, Actor=admin)
    assert _code(caught) == "BILL_ALREADY_PAID"
    db.rollback()
    free = _give(world, [(BOOK, 1)])
    with pytest.raises(Exception) as caught:
        internal.RecordBillPayment(db, EntryId=free["entryId"], Request=CASH, Actor=admin)
    assert _code(caught) == "NOT_BILLED"


def test_every_money_total_is_receipts_plus_internal_bills(world):  # noqa: F811
    """If a report counted only one of the two, the cash in hand would never
    match the screen."""
    db, admin, items, centres = world
    sale = builder.CreateInvoice(db, Request={"studentId": "yl", "lines": [{"feeItemId": items["Abacus Tool"], "quantity": 1}], "payment": {"methods": [_cash(25000)]}}, IdempotencyKey=next(KEY), Actor=admin)
    assert sale["invoice"]["status"] == "PAID"
    _bill(world)                                                      # ₹1,000 cash today
    _bill(world, [(BOOK, 1)], payment={"method": "UPI", "reference": "U1", "date": "2026-12-28"})   # ₹500 yesterday
    _bill(world, [(BOOK, 1)], payment=None)                           # not paid
    month = {"dateFrom": "2026-12-01", "dateTo": "2026-12-29"}
    report = money.CollectionsReport(db, Filters=month)
    assert (report["total"]["paise"], report["paymentCount"]) == (175000, 3)
    assert {row["method"]: row["paise"] for row in report["byMethod"]} == {"CASH": 125000, "UPI": 50000}
    assert sum(row["paise"] for row in report["byDay"]) == sum(row["paise"] for row in report["byStaff"]) == sum(row["inFilterPaise"] for row in report["payments"]) == 175000
    overview = money.Overview(db)
    assert overview["thisMonthCollected"]["paise"] == overview["series"][-1]["collected"]["paise"] == 175000 and overview["todayCollected"]["paise"] == 125000
    assert insights.Insights(db)["months"][-1]["moneyIn"]["paise"] == 175000
    assert overview["advanceHeld"]["paise"] == 0
    found, lines = money.CollectionLinesForExport(db, Filters=month)
    assert sum(line["amountPaise"] for line in lines) == found["total"]["paise"] == 175000
    assert [(line["receiptNumber"], line["studentName"], line["studentCode"]) for line in lines if line["receiptNumber"].startswith("MP-TB")] == [("MP-TB-0002", "Rina Das", "Internal Use"), ("MP-TB-0001", "Rina Das", "Internal Use")]
    for filters, total in (({"method": "UPI"}, 50000), ({"centreId": centres["LAKETOWN"]}, 0), ({"centreId": centres["RAJARHAT"], "method": "CASH"}, 125000), ({"receivedBy": "admin-2"}, 0)):
        assert money.CollectionsReport(db, Filters={**month, **filters})["total"]["paise"] == total, filters
    assert export.BuildCollectionsWorkbook(found, lines)[:2] == b"PK"
    text = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(invoice_pdf.RenderCollectionSummaryPdf({"brandName": "MathPath"}, report))).pages)
    assert "MP-TB-0001" in text and "Rina Das" in text
    # The part All Payments does not list is said wherever the total is.
    assert (report["internalBills"]["count"], report["internalBills"]["paise"], overview["todayInternalBills"]["paise"]) == (2, 150000, 100000)
    assert "from 2 internal use bills" in text
    assert [cell.value for cell in list(load_workbook(io.BytesIO(export.BuildCollectionsWorkbook(found, lines)))["Summary"].rows)[-1]] == ["Of this, internal use bills", 1500]
    assert money.CollectionsReport(db, Filters={**month, "centreId": centres["LAKETOWN"]})["internalBills"] is None


def test_the_register_has_the_bill_unless_a_student_or_another_type_is_asked_for(world):  # noqa: F811
    db, admin, items, centres = world
    _bill(world, discountType="FIXED", discountValue="100", discountReason="staff price")
    gone = _bill(world, [(BOOK, 1)], payment=None)
    internal.CancelInternalUse(db, EntryId=gone["entryId"], Reason="wrong", Actor=admin)
    rows = reports.InvoiceRegister(db, Filters={})
    assert [(row["invoiceNumber"], row["type"], row["item"], row["quantity"]) for row in rows] == [("MP-TB-0001", "Internal Use", BOOK, 1), ("MP-TB-0001", "Internal Use", ABACUS, 2)]
    assert sum(row["lineAmountPaise"] for row in rows) == rows[0]["invoiceTotalPaise"] == 90000
    assert len(reports.InvoiceRegister(db, Filters={"includeCancelled": True})) == 3
    assert len(reports.InvoiceRegister(db, Filters={"invoiceType": "INTERNAL"})) == 2
    for filters in ({"studentId": "yl"}, {"invoiceType": "SALE"}, {"centreId": centres["LAKETOWN"]}, {"dateTo": "2026-12-01"}):
        assert reports.InvoiceRegister(db, Filters=filters) == [], filters
    sheet = load_workbook(io.BytesIO(reports.BuildRegisterWorkbook(rows))).active
    assert "MP-TB-0001" in [cell.value for cell in sheet["A"]]


def test_a_billed_entry_is_cancelled_whole_and_says_how_the_money_went_back(world):  # noqa: F811
    db, admin, items, centres = world
    entry = _bill(world)
    with pytest.raises(Exception) as caught:
        internal.TakeBack(db, EntryId=entry["entryId"], Request={"lines": [{"feeItemId": items[BOOK], "quantity": 1}]}, Actor=admin)
    assert _code(caught) == "BILLED"
    db.rollback()
    for refund, code in ((None, "REFUND_REQUIRED"), ({"method": "UPI"}, "REFERENCE_REQUIRED"), ({"method": "CASH", "date": "2026-12-28"}, "REFUND_BEFORE_PAYMENT")):
        with pytest.raises(Exception) as caught:
            internal.CancelInternalUse(db, EntryId=entry["entryId"], Reason="left the course", Actor=admin, Refund=refund)
        assert _code(caught) == code
        db.rollback()
        assert db.query(InternalUse).one().status == "RECORDED" and _balance(db, items[BOOK], centres["RAJARHAT"]) == 3
    done = internal.CancelInternalUse(db, EntryId=entry["entryId"], Reason="left the course", Actor=admin, Refund={"method": "CASH", "date": "2026-12-29"})
    assert (done["status"], done["bill"]["status"], done["bill"]["refundLabel"]) == ("CANCELLED", "CANCELLED", "Given back by Cash")
    assert _balance(db, items[BOOK], centres["RAJARHAT"]) == 4 and stock.StockSummary(db)["ledgerMatches"]
    assert money.CollectionsReport(db, Filters={})["total"]["paise"] == 0
    typo = _bill(world, [(BOOK, 1)])
    done = internal.CancelInternalUse(db, EntryId=typo["entryId"], Reason="typed twice", Actor=admin, Refund={"method": "NOT_RECEIVED"})
    assert done["bill"]["refundLabel"] == "Money was never received"


def test_the_pdf_names_the_person_and_how_it_was_paid(world):  # noqa: F811
    db, admin, items, centres = world
    entry = _bill(world, payment={"method": "UPI", "reference": "UPI-778", "date": "2026-12-29"})
    content, name = bills.BillPdf(db, entry["entryId"])
    text = PdfReader(io.BytesIO(content)).pages[0].extract_text()
    assert name == "MP-TB-0001.pdf"
    for part in ("TAX INVOICE", "MP-TB-0001", "Rina Das", "98300 11111", "Teacher Training", "UPI-778", BOOK, "PAID", "1,000.00"):
        assert part in text, part
    assert "Due date" not in text and "Student ID" not in text

    def paper(entry_id):
        return PdfReader(io.BytesIO(bills.BillPdf(db, entry_id)[0])).pages[0].extract_text()

    # Cancelled: the paper never says the money is still held.
    internal.CancelInternalUse(db, EntryId=entry["entryId"], Reason="left the course", Actor=admin, Refund={"method": "CASH", "date": "2026-12-29"})
    text = paper(entry["entryId"])
    assert "CANCELLED" in text and "Given back" in text and "UPI-778" in text and "left the course" in text
    typo = _bill(world, [(BOOK, 1)])
    internal.CancelInternalUse(db, EntryId=typo["entryId"], Reason="typed twice", Actor=admin, Refund={"method": "NOT_RECEIVED"})
    text = paper(typo["entryId"])
    assert "Paid:" not in text and "Given back" not in text
    with pytest.raises(Exception) as caught:
        bills.BillPdf(db, _give(world, [(BOOK, 1)])["entryId"])
    assert _code(caught) == "BILL_NOT_FOUND"


def test_an_unpaid_bill_shows_how_to_pay_and_promises_no_receipt(world):  # noqa: F811
    db, admin, items, centres = world
    profile = db.get(PaymentBusinessProfile, "default")
    profile.pay_details_enabled, profile.upi_id = True, "mathpath@bank"
    db.commit()
    text = PdfReader(io.BytesIO(bills.BillPdf(db, _bill(world, payment=None)["entryId"])[0])).pages[0].extract_text()
    assert "PAY BY UPI" in text and "mathpath@bank" in text and "receipt" not in text


def test_list_filters_search_and_history(world):  # noqa: F811
    db, admin, items, centres = world
    _give(world, [(BOOK, 1)], givenTo="Free One")
    _bill(world, [(BOOK, 1)], givenTo="Paid One")
    _bill(world, [(BOOK, 1)], givenTo="Later One", payment=None)

    def names(**filters):
        return [row["givenTo"] for row in internal.ListInternalUses(db, Filters=filters)["entries"]]

    assert names(status="FREE") == ["Free One"] and sorted(names(status="BILLED")) == ["Later One", "Paid One"] and names(status="TO_COLLECT") == ["Later One"]
    assert names(search="mp-tb-0001") == ["Paid One"]
    texts = [row["text"] for row in insights.Activity(db, Type="INVOICES")["items"]]
    assert "Billed Paid One ₹500.00 for internal use, MP-TB-0001" in texts and "Received ₹500.00 from Paid One (Cash) for MP-TB-0001" in texts


def test_api_preview_bill_pay_pdf_and_cancel(world):  # noqa: F811
    from tests.test_payments_phase2_invoices import _api

    db, admin, items, centres = world
    client, app = _api(db, admin)
    base = "/api/admin/payments/inventory/internal-use"
    lines = [{"feeItemId": items[BOOK], "quantity": 1}]
    try:
        assert client.post(f"{base}/bill/preview", json={"lines": lines}).json()["totalPaise"] == 50000
        made = client.post(base, json={"givenTo": "Rina Das", "purpose": "TEACHER_TRAINING", "centreId": centres["RAJARHAT"], "lines": lines, "billed": True, "idempotencyKey": "api-tb-0001"}).json()
        assert made["bill"]["status"] == "PENDING"
        url = f"{base}/{made['entryId']}"
        assert client.post(f"{url}/payment", json={"method": "CASH"}).json()["bill"]["status"] == "PAID"
        pdf = client.get(f"{url}/bill.pdf")
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
        assert client.post(f"{url}/cancel", json={"reason": "x"}).status_code == 422
        assert client.post(f"{url}/cancel", json={"reason": "x", "refund": {"method": "CASH"}}).json()["bill"]["status"] == "CANCELLED"
        assert client.get("/api/admin/payments/reports/register/export").status_code == 200
    finally:
        app.dependency_overrides.clear()
    assert rec.METHOD_LABELS["CASH"] == "Cash"
