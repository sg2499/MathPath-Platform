"""Bank transfer and UPI for fees, logged by themselves (2026-12-02).

Each student gets their own bank account and UPI ID (Razorpay Smart
Collect). Invoices, the Fees tab and the pay link show them with a UPI QR
for the amount due; Razorpay's virtual_account.credited is recorded as a
Bank Transfer receipt with no one matching it by hand. Razorpay itself is
the FakeRazorpay of the Phase 5 tests: nothing here reaches the internet."""

import io
import json

import pytest
from fastapi import HTTPException
from pypdf import PdfReader

from app.core import config
from app.models import (
    Notification,
    OnlinePaymentEvent,
    PaymentAllocation,
    PaymentAuditLog,
    PaymentCollectAccount,
    PaymentInvoice,
    PaymentMethodLine,
    PaymentReceipt,
    Student,
)
from app.services.payments import collect_service as collect
from app.services.payments import invoice_pdf
from app.services.payments import online_service as online
from app.services.payments import receipts_service as rec
from tests.test_payments_phase2_invoices import _code
from tests.test_payments_phase5_online import FakeRazorpay, _invoices, _razorpay, _setup, _webhook_signature  # noqa: F401 -- fixture

ACCOUNTS = {}


class FakeCollect(FakeRazorpay):
    """FakeRazorpay plus Smart Collect accounts."""

    def __init__(self):
        super().__init__()
        self.accounts = []
        self.fail_accounts = None

    def CreateVirtualAccount(self, *, Description, Notes):
        if self.fail_accounts:
            raise self.fail_accounts
        n = len(self.accounts) + 1
        account = {
            "id": f"va_TEST{n:010d}",
            "entity": "virtual_account",
            "name": "BGM Enterprise",
            "status": "active",
            "description": Description,
            "notes": Notes,
            "receivers": [
                {"id": f"ba_TEST{n:08d}", "entity": "bank_account", "ifsc": "RATN0VAAPIS", "bank_name": "RBL Bank", "name": "BGM Enterprise", "account_number": f"22233300{n:08d}"},
                {"id": f"vpa_TEST{n:08d}", "entity": "vpa", "username": f"rpy.payto{n:010d}", "handle": "icici", "address": f"rpy.payto{n:010d}@icici"},
            ],
        }
        self.accounts.append(account)
        return dict(account)


@pytest.fixture()
def fake(monkeypatch):
    from app.services.payments import razorpay_client as rzp

    client = FakeCollect()
    rzp.SetRazorpayClient(client)
    yield client
    rzp.SetRazorpayClient(None)


def _on(db, admin):
    return online.UpdateOnlineSettings(db, Fields={"bankTransferEnabled": True}, Actor=admin)


def _account(db, student="s1"):
    return db.query(PaymentCollectAccount).filter(PaymentCollectAccount.student_id == student).one()


def _credit(db, account, amount, *, payment="pay_BT00000001", event="evt_bt_1", kind="bank"):
    payload = {
        "payment": {"entity": {"id": payment, "entity": "payment", "amount": amount, "currency": "INR", "status": "captured",
                               "method": "bank_transfer" if kind == "bank" else "upi", "created_at": 1763613000,
                               "email": "parent@example.test", "contact": "+919800000000", "vpa": "parent@okhdfc"}},
        "virtual_account": {"entity": {"id": account.razorpay_va_id, "entity": "virtual_account"}},
    }
    if kind == "bank":
        payload["bank_transfer"] = {"entity": {"mode": "IMPS", "bank_reference": "156767598340", "amount": amount,
                                               "payer_bank_account": {"bank_name": "Kotak Mahindra Bank", "name": "Parent Aarav", "account_number": "765432123456789"}}}
    else:
        payload["upi_transfer"] = {"entity": {"amount": amount, "payer_vpa": "parent@okhdfc", "payer_bank": "HDFC Bank", "rrn": "006516367819"}}
    body = json.dumps({"entity": "event", "event": "virtual_account.credited", "payload": payload}).encode()
    return online.HandleWebhook(db, Body=body, Signature=_webhook_signature(body), EventId=event)


def _receipts(db, student="s1"):
    return db.query(PaymentReceipt).filter(PaymentReceipt.student_id == student).order_by(PaymentReceipt.receipt_number).all()


def _pdf_text(content):
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


# --- Switch and set-up ------------------------------------------------------------


def test_switch_needs_the_webhook_secret(fake, monkeypatch):
    db, admin = _setup()
    monkeypatch.setattr(config, "RAZORPAY_WEBHOOK_SECRET", "")
    with pytest.raises(HTTPException) as caught:
        _on(db, admin)
    assert _code(caught) == "BANK_TRANSFER_NOT_READY"
    monkeypatch.setattr(config, "RAZORPAY_WEBHOOK_SECRET", "whsec_test_456")
    settings = _on(db, admin)
    assert settings["bankTransfer"]["enabled"] and settings["bankTransfer"]["live"]
    assert "virtual_account.credited" in settings["webhookEvents"]
    audit = db.query(PaymentAuditLog).filter(PaymentAuditLog.entity_type == "ONLINE_SETTINGS").order_by(PaymentAuditLog.created_at.desc()).first()
    assert json.loads(audit.after_json)["bankTransferEnabled"] is True


def test_set_up_makes_one_account_per_active_student(fake):
    db, admin = _setup()
    _on(db, admin)
    result = collect.SetUpMissingAccounts(db, Actor=admin)
    assert result["created"] == 2 and result["remaining"] == 0 and not result["failed"]  # s3 is inactive
    assert result["status"]["accountsReady"] == 2 and result["status"]["accountsMissing"] == 0
    row = _account(db)
    assert row.account_number == "2223330000000001" and row.ifsc == "RATN0VAAPIS" and row.upi_id == "rpy.payto0000000001@icici"
    assert row.account_name == "BGM Enterprise" and row.key_mode == "TEST"
    assert fake.accounts[0]["notes"] == {"studentId": "s1", "studentCode": "MP-S1"}
    again = collect.SetUpMissingAccounts(db, Actor=admin)
    assert again["created"] == 0 and len(fake.accounts) == 2


def test_set_up_stops_and_says_why_when_razorpay_refuses(fake):
    from app.services.payments import razorpay_client as rzp

    db, admin = _setup()
    fake.fail_accounts = rzp.RazorpayError("Smart Collect is not enabled for this account", Status=400, Code="BAD_REQUEST_ERROR")
    result = collect.SetUpMissingAccounts(db, Actor=admin)
    assert result["created"] == 0 and result["remaining"] == 2
    assert "Smart Collect is not enabled" in result["failed"][0]["error"]
    assert db.query(PaymentCollectAccount).count() == 0


def test_test_mode_accounts_are_not_shown_with_live_keys(fake, monkeypatch):
    db, admin = _setup()
    _on(db, admin)
    collect.SetUpMissingAccounts(db, Actor=admin)
    assert collect.ActiveAccount(db, "s1") is not None
    monkeypatch.setattr(config, "RAZORPAY_KEY_ID", "rzp_live_ABCDEFGH1234")
    assert collect.ActiveAccount(db, "s1") is None


# --- What parents see ---------------------------------------------------------------


def test_fees_tab_and_pay_link_show_the_account_and_a_qr_for_the_due(fake):
    db, admin = _setup()
    student = db.get(Student, "s1")
    assert online.StudentFees(db, student)["bankTransfer"] is None  # switched off
    _on(db, admin)
    box = online.StudentFees(db, student)["bankTransfer"]  # made on the spot
    assert box["accountNumber"] == "2223330000000001" and box["upiId"].endswith("@icici")
    due = sum(rec.InvoiceBalance(row) for row in _invoices(db))
    assert box["duePaise"] == due and box["qr"].startswith("data:image/png;base64,")
    link = online.CreatePayLink(db, StudentId="s1", Actor=admin)
    page = online.PublicPayPage(db, online.ResolvePayLink(db, link["link"]["token"]), CountOpen=False)
    assert page["bankTransfer"]["upiId"] == box["upiId"]
    assert len(fake.accounts) == 1  # the same account, never a second one


def test_upi_link_carries_the_amount_and_invoice_number():
    uri = collect.UpiUri(UpiId="rpy.payto0000000001@icici", Payee="BGM Enterprise", AmountPaise=110000, Note="MP-INV-001037")
    assert uri == "upi://pay?pa=rpy.payto0000000001@icici&pn=BGM%20Enterprise&am=1100.00&cu=INR&tn=MP-INV-001037"


def test_unpaid_invoice_pdf_has_the_pay_box_and_a_paid_one_does_not(fake):
    db, admin = _setup()
    first, second = _invoices(db)
    plain = _pdf_text(invoice_pdf.RenderInvoicesPdf([first], PayDetails=collect.PayDetailsForInvoices(db, [first])))
    assert "PAY BY UPI OR BANK TRANSFER" not in plain  # switched off
    _on(db, admin)
    text = _pdf_text(invoice_pdf.RenderInvoicesPdf([first], PayDetails=collect.PayDetailsForInvoices(db, [first])))
    for expected in ["PAY BY UPI OR BANK TRANSFER", "rpy.payto0000000001@icici", "2223330000000001", "RATN0VAAPIS", "BGM Enterprise",
                     first.invoice_number, "Aarav Sen (MP-S1) only", "recorded automatically"]:
        assert expected in text, expected
    assert "TAX INVOICE" in text and "Authorised Signatory" in text
    assert len(PdfReader(io.BytesIO(invoice_pdf.RenderInvoicesPdf([first], PayDetails=collect.PayDetailsForInvoices(db, [first])))).pages) == 1
    _credit(db, _account(db), rec.InvoiceBalance(first))
    db.refresh(first)
    assert first.status == "PAID"
    paid = _pdf_text(invoice_pdf.RenderInvoicesPdf([first], PayDetails=collect.PayDetailsForInvoices(db, [first])))
    assert "PAY BY UPI OR BANK TRANSFER" not in paid


# --- Payments recorded by themselves ------------------------------------------------


def test_bank_transfer_is_recorded_against_the_invoice_with_that_exact_balance(fake):
    db, admin = _setup()
    _on(db, admin)
    collect.SetUpMissingAccounts(db, Actor=admin)
    first, second = _invoices(db)
    amount = rec.InvoiceBalance(second)
    assert amount != rec.InvoiceBalance(first)
    status, body = _credit(db, _account(db), amount)
    assert status == 200 and body["status"] == "ok"
    receipt = _receipts(db)[-1]
    assert receipt.amount_paise == amount and receipt.channel == "ONLINE" and receipt.source == "BANK_TRANSFER"
    assert receipt.received_by_name == "Bank transfer (automatic)" and "IMPS from Kotak Mahindra Bank" in receipt.note
    line = db.query(PaymentMethodLine).filter(PaymentMethodLine.payment_id == receipt.id).one()
    assert line.method == "BANK_TRANSFER" and line.reference == "IMPS 156767598340"
    db.refresh(first)
    db.refresh(second)
    assert second.status == "PAID" and first.status == "PENDING"  # the QR's invoice, not simply the oldest
    assert rec.PaidHow(receipt.channel, ["BANK_TRANSFER"]) == "by bank transfer"
    note = db.query(Notification).filter(Notification.type == "FEES_PAYMENT_RECEIVED").one()
    assert "by bank transfer" in note.message and receipt.receipt_number in note.message
    event = db.query(OnlinePaymentEvent).filter(OnlinePaymentEvent.event_type == "TRANSFER_RECORDED").one()
    assert event.razorpay_event_id == "evt_bt_1" and "parent@okhdfc" not in (event.payload_json or "")
    audit = db.query(PaymentAuditLog).filter(PaymentAuditLog.entity_type == "PAYMENT", PaymentAuditLog.entity_id == receipt.id).one()
    assert json.loads(audit.after_json)["method"] == "BANK_TRANSFER"


def test_upi_payment_goes_oldest_first_and_the_rest_is_advance(fake):
    db, admin = _setup()
    _on(db, admin)
    collect.SetUpMissingAccounts(db, Actor=admin)
    first, second = _invoices(db)
    total = rec.InvoiceBalance(first) + rec.InvoiceBalance(second)
    status, _ = _credit(db, _account(db), total + 50000, kind="upi", payment="pay_UPI0000001", event="evt_upi_1")
    assert status == 200
    receipt = _receipts(db)[-1]
    assert db.query(PaymentMethodLine).filter(PaymentMethodLine.payment_id == receipt.id).one().reference == "UPI 006516367819"
    db.refresh(first)
    db.refresh(second)
    assert first.status == second.status == "PAID"
    assert rec.StudentAdvanceBalance(db, "s1") == 50000


def test_part_payment_pays_the_oldest_invoice_in_part(fake):
    db, admin = _setup()
    _on(db, admin)
    collect.SetUpMissingAccounts(db, Actor=admin)
    first, _ = _invoices(db)
    _credit(db, _account(db), 30000)
    db.refresh(first)
    assert first.status == "PART_PAID" and first.paid_paise == 30000


def test_the_same_payment_is_recorded_once(fake):
    db, admin = _setup()
    _on(db, admin)
    collect.SetUpMissingAccounts(db, Actor=admin)
    account = _account(db)
    assert _credit(db, account, 30000)[1]["status"] == "ok"
    assert _credit(db, account, 30000)[1]["status"] == "duplicate"  # same event redelivered
    assert _credit(db, account, 30000, event="evt_bt_other")[1]["status"] == "duplicate"  # same payment, new event
    assert len(_receipts(db)) == 1


def test_payment_into_an_unknown_account_is_flagged_not_guessed(fake):
    db, admin = _setup()
    _on(db, admin)

    class Stranger:
        razorpay_va_id = "va_NOTOURS00001"

    status, body = _credit(db, Stranger(), 50000)
    assert status == 200 and body["status"] == "unmatched"
    assert db.query(PaymentReceipt).count() == 0
    flagged = collect.BankTransferStatus(db)["unmatched"]
    assert len(flagged) == 1 and "va_NOTOURS00001" in flagged[0]["detail"]


def test_bad_signature_is_refused(fake):
    db, admin = _setup()
    body = json.dumps({"event": "virtual_account.credited", "payload": {}}).encode()
    assert online.HandleWebhook(db, Body=body, Signature="bad", EventId="evt_x")[0] == 400


def test_a_bank_transfer_receipt_keeps_its_amount_when_edited(fake):
    db, admin = _setup()
    _on(db, admin)
    collect.SetUpMissingAccounts(db, Actor=admin)
    first, _ = _invoices(db)
    _credit(db, _account(db), 30000)
    receipt = _receipts(db)[-1]
    with pytest.raises(HTTPException) as caught:
        rec.EditPayment(db, PaymentId=receipt.id, Request={"allocations": [{"invoiceId": first.id, "amountPaise": 30000}], "keepAdvance": True,
                                                           "methods": [{"method": "BANK_TRANSFER", "amountPaise": 40000, "reference": "IMPS 1"}]},
                        Reason="typo", Actor=admin)
    assert _code(caught) == "ONLINE_AMOUNT_FIXED"


# --- Bank Transfer at the counter ---------------------------------------------------


def test_office_can_record_a_bank_transfer_by_hand_with_its_utr(fake):
    db, admin = _setup()
    first, _ = _invoices(db)
    with pytest.raises(HTTPException) as caught:
        rec.RecordPayment(db, StudentId="s1", Request={"allocations": [{"invoiceId": first.id, "amountPaise": 10000}], "methods": [{"method": "BANK_TRANSFER", "amountPaise": 10000}]},
                          IdempotencyKey="bt-hand-00001", Actor=admin)
    assert _code(caught) == "REFERENCE_REQUIRED"
    paid = rec.RecordPayment(db, StudentId="s1", Request={"allocations": [{"invoiceId": first.id, "amountPaise": 10000}],
                                          "methods": [{"method": "BANK_TRANSFER", "amountPaise": 10000, "reference": "NEFT N123"}]},
                             IdempotencyKey="bt-hand-00002", Actor=admin)
    assert paid["methods"][0]["methodLabel"] == "Bank Transfer" and paid["paidHow"] == "Paid by bank transfer"
    assert rec.METHOD_LABELS["BANK_TRANSFER"] == "Bank Transfer" and "BANK_TRANSFER" in rec.COUNTER_METHODS
