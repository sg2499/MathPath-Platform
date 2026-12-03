"""UPI and bank transfer on invoices, confirmed by the office (2026-12-02).

The business's own UPI ID and bank account (Payment Settings > Business
Details) are printed on unpaid invoices with a UPI QR for the balance, and
shown on the Fees page and pay link. The office confirms each payment in
Collections > UPI And Bank Payments, which makes an ordinary receipt."""

import io
import json

import pytest
from fastapi import HTTPException
from pypdf import PdfReader

from app.models import Notification, PaymentAuditLog, PaymentMethodLine, PaymentReceipt, Student
from app.services.payments import confirm_service as confirm
from app.services.payments import invoice_pdf
from app.services.payments import online_service as online
from app.services.payments import pay_details
from app.services.payments import receipts_service as rec
from app.services.payments import setup_service as setup
from tests.test_payments_phase2_invoices import _code
from tests.test_payments_phase5_online import _invoices, _razorpay, _setup  # noqa: F401 -- fixture

UPI = "mathpath@ybl"
BANK = {"bankAccountName": "BGM Enterprise", "bankAccountNumber": "40123456789", "bankIfsc": "sbin0009985",
        "bankBranch": "State Bank of India, Saltlake Electronics City Branch, Kolkata"}


def _details(db, admin, **extra):
    return setup.UpdateBusinessProfile(db, Fields={"upiId": UPI, **BANK, "payDetailsEnabled": True, **extra}, Actor=admin)


def _pdf_text(content):
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


def _row(invoice, amount, reference, *, key=None, method="UPI", date=None):
    return {"invoiceId": invoice.id, "amountPaise": amount, "method": method, "reference": reference,
            "paymentDate": date, "idempotencyKey": key or f"confirm-{reference.replace(' ', '')}"}


def _receipts(db, student="s1"):
    return db.query(PaymentReceipt).filter(PaymentReceipt.student_id == student).order_by(PaymentReceipt.receipt_number).all()


# --- Payment Settings -----------------------------------------------------------------


def test_details_are_checked_cleaned_and_audited():
    db, admin = _setup()
    for fields, code in [
        ({"upiId": "mathpath"}, "UPI_ID_INVALID"),
        ({"bankIfsc": "SBIN9985"}, "IFSC_INVALID"),
        ({"bankAccountNumber": "12AB"}, "ACCOUNT_NUMBER_INVALID"),
        ({"bankAccountNumber": "40123456789"}, "BANK_DETAILS_INCOMPLETE"),
        ({"payDetailsEnabled": True}, "PAY_DETAILS_INCOMPLETE"),
    ]:
        with pytest.raises(HTTPException) as caught:
            setup.UpdateBusinessProfile(db, Fields=fields, Actor=admin)
        assert _code(caught) == code, fields
        db.rollback()
    saved = setup.UpdateBusinessProfile(db, Fields={"upiId": " MathPath@YBL ", **BANK, "bankAccountNumber": "4012 3456 789"}, Actor=admin)
    assert saved["upiId"] == "mathpath@ybl" and saved["bankIfsc"] == "SBIN0009985" and saved["bankAccountNumber"] == "40123456789"
    assert saved["payDetailsEnabled"] is False and pay_details.PayDetails(db) is None  # saved, not shown yet
    assert setup.GetPaymentSettings(db)["payDetailsPreviewQr"].startswith("data:image/png;base64,")
    assert _details(db, admin)["payDetailsEnabled"] is True
    audit = db.query(PaymentAuditLog).filter(PaymentAuditLog.entity_type == "BUSINESS_PROFILE").order_by(PaymentAuditLog.created_at.desc()).first()
    assert json.loads(audit.after_json)["payDetailsEnabled"] is True


def test_upi_only_is_enough_to_switch_on():
    db, admin = _setup()
    setup.UpdateBusinessProfile(db, Fields={"upiId": UPI, "payDetailsEnabled": True}, Actor=admin)
    details = pay_details.PayDetails(db)
    assert details["upiId"] == UPI and details["accountNumber"] is None
    with pytest.raises(HTTPException) as caught:
        setup.UpdateBusinessProfile(db, Fields={"upiId": ""}, Actor=admin)  # nothing left to show
    assert _code(caught) == "PAY_DETAILS_INCOMPLETE"


def test_upi_link_carries_the_amount_and_note():
    uri = pay_details.UpiUri(UpiId=UPI, Payee="BGM Enterprise", AmountPaise=110000, Note="MP-INV-001037")
    assert uri == "upi://pay?pa=mathpath@ybl&pn=BGM%20Enterprise&am=1100.00&cu=INR&tn=MP-INV-001037"


# --- What parents see -----------------------------------------------------------------


def test_fees_page_and_pay_link_show_the_details_with_a_qr_for_the_due():
    db, admin = _setup()
    student = db.get(Student, "s1")
    assert online.StudentFees(db, student)["payDetails"] is None  # switched off
    _details(db, admin)
    box = online.StudentFees(db, student)["payDetails"]
    due = sum(rec.InvoiceBalance(row) for row in _invoices(db))
    assert box["upiId"] == UPI and box["accountNumber"] == "40123456789" and box["ifsc"] == "SBIN0009985"
    assert box["duePaise"] == due and box["note"] == "MP-S1" and box["qr"].startswith("data:image/png;base64,")
    link = online.CreatePayLink(db, StudentId="s1", Actor=admin)
    page = online.PublicPayPage(db, online.ResolvePayLink(db, link["link"]["token"]), CountOpen=False)
    assert page["payDetails"]["upiId"] == UPI and page["payDetails"]["duePaise"] == due


def test_unpaid_invoice_pdf_has_the_pay_box_and_a_paid_one_does_not():
    db, admin = _setup()
    first, _ = _invoices(db)
    assert "PAY BY UPI OR BANK TRANSFER" not in _pdf_text(invoice_pdf.RenderInvoicesPdf([first], PayDetails=pay_details.PayDetails(db)))
    _details(db, admin)
    content = invoice_pdf.RenderInvoicesPdf([first], PayDetails=pay_details.PayDetails(db))
    text = _pdf_text(content)
    for expected in ["PAY BY UPI OR BANK TRANSFER", UPI, "40123456789", "SBIN0009985", "BGM Enterprise", "Saltlake Electronics City",
                     first.invoice_number, "receipt follows once the office confirms"]:
        assert expected in text, expected
    assert "TAX INVOICE" in text and "Authorised Signatory" in text
    assert len(PdfReader(io.BytesIO(content)).pages) == 1
    confirm.ConfirmPayments(db, Rows=[_row(first, rec.InvoiceBalance(first), "UPI 600000000001")], Actor=admin)
    db.refresh(first)
    assert first.status == "PAID"
    assert "PAY BY UPI OR BANK TRANSFER" not in _pdf_text(invoice_pdf.RenderInvoicesPdf([first], PayDetails=pay_details.PayDetails(db)))


def test_bank_only_box_has_no_qr_and_asks_for_the_invoice_number_in_remarks():
    db, admin = _setup()
    setup.UpdateBusinessProfile(db, Fields={**BANK, "payDetailsEnabled": True}, Actor=admin)
    first, _ = _invoices(db)
    text = _pdf_text(invoice_pdf.RenderInvoicesPdf([first], PayDetails=pay_details.PayDetails(db)))
    assert "40123456789" in text and "Scan the QR" not in text and f"write {first.invoice_number} in the remarks" in text
    assert online.StudentFees(db, db.get(Student, "s1"))["payDetails"]["qr"] is None


# --- Confirming payments ------------------------------------------------------------


def test_confirming_makes_a_normal_receipt_for_the_ticked_invoice():
    db, admin = _setup()
    first, second = _invoices(db)
    amount = rec.InvoiceBalance(second)
    result = confirm.ConfirmPayments(db, Rows=[_row(second, amount, "4321 0987 6543")], Actor=admin)
    assert result["recorded"] == 1 and result["failed"] == 0
    item = result["results"][0]
    assert item["ok"] and item["receiptNumber"] == "MP-MRCPT-631" and item["advanceDisplay"] is None
    receipt = _receipts(db)[-1]
    assert receipt.channel == "COUNTER" and receipt.source == "ADMIN" and receipt.received_by_user_id == admin.id
    line = db.query(PaymentMethodLine).filter(PaymentMethodLine.payment_id == receipt.id).one()
    assert line.method == "UPI" and line.reference == "4321 0987 6543" and line.amount_paise == amount
    db.refresh(first)
    db.refresh(second)
    assert second.status == "PAID" and first.status == "PENDING"  # the ticked invoice, not simply the oldest
    payload = rec.GetPayment(db, receipt.id)
    assert payload["paidHow"] == "Paid by UPI"
    note = db.query(Notification).filter(Notification.type == "FEES_PAYMENT_RECEIVED").one()
    assert receipt.receipt_number in note.message
    audit = db.query(PaymentAuditLog).filter(PaymentAuditLog.entity_type == "PAYMENT", PaymentAuditLog.entity_id == receipt.id).one()
    assert audit.action == "CREATE"


def test_only_the_full_balance_is_accepted():
    """2026-12-03: no part payments, nothing spilt onto other invoices or kept
    as advance. The full amount by bank transfer is fine."""
    db, admin = _setup()
    first, second = _invoices(db)
    for amount, reference in ((30000, "UTR30000"), (rec.InvoiceBalance(second) + 50000, "N123456789")):
        result = confirm.ConfirmPayments(db, Rows=[_row(second, amount, reference, method="BANK_TRANSFER")], Actor=admin)["results"][0]
        assert not result["ok"] and result["code"] == "AMOUNT_NOT_FULL" and "Record Payment" in result["message"]
    assert not _receipts(db)
    paid = confirm.ConfirmPayments(db, Rows=[_row(second, rec.InvoiceBalance(second), "N123456789", method="BANK_TRANSFER")], Actor=admin)["results"][0]
    assert paid["ok"] and paid["advanceDisplay"] is None
    db.refresh(first)
    db.refresh(second)
    assert (first.status, second.status) == ("PENDING", "PAID")
    assert rec.GetPayment(db, _receipts(db)[-1].id)["paidHow"] == "Paid by bank transfer"


def test_several_students_at_once_and_one_bad_row_does_not_stop_the_rest():
    db, admin = _setup()
    a1, _ = _invoices(db, "s1")
    b1, _ = _invoices(db, "s2")
    result = confirm.ConfirmPayments(db, Rows=[
        _row(a1, rec.InvoiceBalance(a1), "UTRA1"),
        _row(b1, rec.InvoiceBalance(b1), "", key="confirm-missing-ref"),
        _row(b1, rec.InvoiceBalance(b1), "UTRB1"),
    ], Actor=admin)
    assert result["recorded"] == 2 and result["failed"] == 1
    assert result["results"][1] == {"invoiceId": b1.id, "ok": False, "code": "REFERENCE_REQUIRED",
                                    "message": "Enter the UPI or bank reference number (UTR)."}
    assert [r["receiptNumber"] for r in result["results"] if r["ok"]] == ["MP-MRCPT-631", "MP-MRCPT-632"]


def test_a_double_click_records_once_and_a_reused_reference_is_refused():
    db, admin = _setup()
    first, second = _invoices(db)
    row = _row(first, rec.InvoiceBalance(first), "UTR 7777")
    assert confirm.ConfirmPayments(db, Rows=[row], Actor=admin)["results"][0]["replayed"] is False
    assert confirm.ConfirmPayments(db, Rows=[row], Actor=admin)["results"][0]["replayed"] is True
    again = confirm.ConfirmPayments(db, Rows=[_row(second, rec.InvoiceBalance(second), "utr7777", key="confirm-other-key")], Actor=admin)["results"][0]
    assert not again["ok"] and again["code"] == "REFERENCE_ALREADY_USED" and "MP-MRCPT-631" in again["message"]
    assert len(_receipts(db)) == 1


def test_a_cancelled_receipt_frees_its_reference():
    db, admin = _setup()
    first, _ = _invoices(db)
    full = rec.InvoiceBalance(first)
    paid = confirm.ConfirmPayments(db, Rows=[_row(first, full, "UTR555")], Actor=admin)["results"][0]
    rec.CancelPayment(db, PaymentId=paid["paymentId"], Reason="Wrong student", Actor=admin)
    db.refresh(first)
    assert confirm.ConfirmPayments(db, Rows=[_row(first, full, "UTR555", key="confirm-again-555")], Actor=admin)["results"][0]["ok"]


def test_rows_are_checked():
    db, admin = _setup()
    first, _ = _invoices(db)
    with pytest.raises(HTTPException) as caught:
        confirm.ConfirmPayments(db, Rows=[], Actor=admin)
    assert _code(caught) == "NOTHING_TO_RECORD"
    with pytest.raises(HTTPException) as caught:
        confirm.ConfirmPayments(db, Rows=[_row(first, 100, f"R{n}", key=f"confirm-key-{n:04d}") for n in range(51)], Actor=admin)
    assert _code(caught) == "TOO_MANY_ROWS"
    results = confirm.ConfirmPayments(db, Rows=[
        _row(first, 100, "R1", method="CASH"),
        _row(first, 0, "R2"),
        _row(first, rec.InvoiceBalance(first), "R3", date="2099-01-01"),
    ], Actor=admin)["results"]
    assert [r["code"] for r in results] == ["METHOD_INVALID", "AMOUNT_ZERO", "DATE_IN_FUTURE"]
    assert not any(r["ok"] for r in results) and not _receipts(db)
    paid = confirm.ConfirmPayments(db, Rows=[_row(first, rec.InvoiceBalance(first), "R4")], Actor=admin)["results"][0]
    assert paid["ok"]
    late = confirm.ConfirmPayments(db, Rows=[_row(first, rec.InvoiceBalance(first) or 100, "R5")], Actor=admin)["results"][0]
    assert late["code"] == "INVOICE_NOT_UNPAID"


# --- Bank Transfer by hand, and Smart Collect gone ----------------------------------


def test_office_can_record_a_bank_transfer_by_hand_with_its_utr():
    db, admin = _setup()
    first, _ = _invoices(db)
    with pytest.raises(HTTPException) as caught:
        rec.RecordPayment(db, StudentId="s1", Request={"allocations": [{"invoiceId": first.id, "amountPaise": rec.InvoiceBalance(first)}], "methods": [{"method": "BANK_TRANSFER", "amountPaise": rec.InvoiceBalance(first)}]},
                          IdempotencyKey="bt-hand-00001", Actor=admin)
    assert _code(caught) == "REFERENCE_REQUIRED"
    full = rec.InvoiceBalance(first)
    paid = rec.RecordPayment(db, StudentId="s1", Request={"allocations": [{"invoiceId": first.id, "amountPaise": full}],
                                          "methods": [{"method": "BANK_TRANSFER", "amountPaise": full, "reference": "NEFT N123"}]},
                             IdempotencyKey="bt-hand-00002", Actor=admin)
    assert paid["methods"][0]["methodLabel"] == "Bank Transfer" and paid["paidHow"] == "Paid by bank transfer"


def test_smart_collect_is_gone():
    db, _ = _setup()
    assert "virtual_account.credited" not in online.OnlineSettingsPayload(db)["webhookEvents"]
    assert "bankTransfer" not in online.OnlineSettingsPayload(db)
    import importlib.util

    assert importlib.util.find_spec("app.services.payments.collect_service") is None
