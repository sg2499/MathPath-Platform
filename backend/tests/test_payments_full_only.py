"""2026-12-03 (Shailesh): "either the parent pays it completely or does not".

No part payments anywhere (counter, edit, a payment taken with a new invoice
or an admission, UPI and bank confirmations), no money kept as advance, and an
old advance pays only whole invoices. The "invoice issued" WhatsApp message
waits 10 minutes, so a slip corrected at once never reaches the parent. The
integrity check finds what is left of the old ways, and writes off the old
advance."""

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.models import PaymentInvoice, PaymentReceipt
from app.models.whatsapp import WhatsAppMessage
from app.services.payments import invoice_builder as builder
from app.services.payments import invoices_service as inv
from app.services.payments import receipts_service as rec
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import sender
from tests.test_payments_billing_release2 import _admit, _world  # noqa: F401
from tests.test_payments_phase2_invoices import _code, _req
from tests.test_payments_phase3_receipts import _invoice, _pay, _setup
from tests.test_payments_phase5_online import _razorpay  # noqa: F401 -- autouse: Razorpay faked
from tests.test_whatsapp_release1 import _messages, _wa, _world_on  # noqa: F401 -- autouse fixture


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    monkeypatch.setattr(inv, "TodayInIndia", lambda: date(2026, 11, 20))


def test_editing_a_payment_down_to_part_of_an_invoice_is_refused():
    db, admin, monthly, bag = _setup()
    fee = _invoice(db, "s1", "Monthly Fee")
    paid = _pay(db, admin, allocations=[(fee.id, 110000, 0)], methods=[("CASH", 110000, None)])
    with pytest.raises(HTTPException) as caught:
        rec.EditPayment(db, PaymentId=paid["paymentId"], Request={
            "paymentDate": "2026-10-08", "allocations": [{"invoiceId": fee.id, "amountPaise": 100000, "discountPaise": 0}],
            "methods": [{"method": "CASH", "amountPaise": 100000}]}, Reason="Typed wrong", Actor=admin)
    assert _code(caught) == "PART_PAYMENT_NOT_ALLOWED"
    db.rollback()
    db.refresh(fee)
    assert fee.status == "PAID"


def test_an_admission_or_new_invoice_is_paid_in_full_or_not_at_all():
    db, admin, second, items, centres = _world()
    with pytest.raises(HTTPException) as caught:
        _admit(db, admin, "pl", pay=200000)
    assert _code(caught) == "PART_PAYMENT_NOT_ALLOWED"
    db.rollback()
    assert db.query(PaymentInvoice).count() == 0 and db.query(PaymentReceipt).count() == 0
    full = _admit(db, admin, "pl")
    assert full["invoice"]["status"] == "PAID" and full["payment"]["advancePaise"] == 0


def test_an_old_advance_never_part_pays_a_new_invoice(monkeypatch):
    """Sarthak Das (₹100) and Birbhadra Bouri (₹200), 3 Dec: every December
    invoice came out part-paid from their old advance."""
    db, admin, monthly, bag = _setup()
    fee = _invoice(db, "s1", "Monthly Fee")
    monkeypatch.setattr(rec, "ALLOW_OLD_STYLE_PAYMENTS", True)  # the old portal's way
    _pay(db, admin, allocations=[(fee.id, 110000, 0)], methods=[("CASH", 130000, None)], keepAdvance=True)
    monkeypatch.setattr(rec, "ALLOW_OLD_STYLE_PAYMENTS", False)
    assert rec.StudentAdvanceBalance(db, "s1") == 20000
    preview = inv.PreviewInvoices(db, Request=_req([monthly], students=("s1",), month=12))
    assert preview["advanceAppliedPaise"] == 0
    inv.GenerateInvoices(db, Request=_req([monthly], students=("s1",), month=12), IdempotencyKey="gen-full-0001", Actor=admin)
    december = db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s1", PaymentInvoice.period_key == "2026-12").one()
    assert (december.status, december.paid_paise) == ("PENDING", 0)
    assert rec.StudentAdvanceBalance(db, "s1") == 20000
    assert rec.AdvanceWithDues(db) == []  # ₹200 cannot pay a ₹1,100 invoice, so nothing to flag


def test_the_payments_check_finds_old_ways_and_held_money_can_be_given_back(monkeypatch):
    from app.services.payments import integrity

    db, admin, monthly, bag = _setup()
    fee = _invoice(db, "s1", "Monthly Fee")
    monkeypatch.setattr(rec, "ALLOW_OLD_STYLE_PAYMENTS", True)
    _pay(db, admin, allocations=[(fee.id, 50000, 0)], methods=[("CASH", 70000, None)], keepAdvance=True)
    monkeypatch.setattr(rec, "ALLOW_OLD_STYLE_PAYMENTS", False)

    problems = integrity.Check(db)
    assert problems[integrity.PART_PAID] and problems[integrity.HELD]
    assert integrity.STORED not in problems
    integrity.ForgetCheck()
    assert [item["key"] for item in integrity.HomeAttention(db)] == [integrity.PART_PAID]
    done = rec.RefundHeldMoney(db, StudentId="s1", Request={"amountPaise": 20000, "method": "CASH", "reason": "Paid twice"}, Actor=admin)
    assert done["refundedDisplay"] == "₹200.00" and done["heldLeftPaise"] == 0
    receipt = db.query(PaymentReceipt).one()
    assert receipt.amount_paise == 70000  # the receipt keeps what was received
    problems = integrity.Check(db)
    assert integrity.HELD not in problems and integrity.LINES not in problems


# --- The invoice message waits 10 minutes -----------------------------------------------------

def test_an_invoice_cancelled_before_its_message_goes_tells_the_parent_nothing(_wa):
    db, admin = _world_on()
    issued = _messages(db, "invoice_issued")
    assert issued and all(sender._Aware(row.next_attempt_at) > datetime.now(timezone.utc) + timedelta(minutes=9) for row in issued)
    bag = db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s1", PaymentInvoice.fee_name.ilike("%bag%")).one()
    inv.CancelInvoice(db, InvoiceId=bag.id, Reason="Made by mistake", Actor=admin)
    assert not [row for row in _messages(db, "invoice_issued") if row.document_ref_id == bag.id]
    assert _messages(db, "invoice_cancelled") == []


def _AwakeLater(Minutes: int = 11) -> datetime:
    """Now + Minutes, moved to 08:00 India time if that falls in the default
    WhatsApp quiet hours (21:30-07:30), when messages are rightly held. The
    test then passes whatever time of day CI runs it."""
    India = timezone(timedelta(hours=5, minutes=30))
    Local = (datetime.now(timezone.utc) + timedelta(minutes=Minutes)).astimezone(India)
    Clock = Local.hour * 60 + Local.minute
    if Clock >= 21 * 60 + 30:
        Local = (Local + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
    elif Clock < 7 * 60 + 30:
        Local = Local.replace(hour=8, minute=0, second=0, microsecond=0)
    return Local.astimezone(timezone.utc)


def test_an_invoice_paid_before_its_message_goes_gets_only_the_receipt(_wa):
    db, admin = _world_on()
    monthly = db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s1", PaymentInvoice.fee_name.ilike("%monthly%")).one()
    _pay(db, admin, allocations=[(monthly.id, monthly.amount_paise, 0)], methods=[("CASH", monthly.amount_paise, None)])
    later = _AwakeLater()
    sender.SendDue(db, Now=later)
    sent_invoices = [entry["name"] for entry in _wa.sent if entry["name"] == "invoice_issued"]
    left = [row for row in _messages(db, "invoice_issued") if row.document_ref_id == monthly.id]
    assert left == []  # never sent: it was paid while the message waited
    assert sent_invoices  # the other (unpaid) invoice's message did go


def test_a_student_code_search_never_matches_another_familys_number():
    db, admin = _world_on()
    row = db.query(WhatsAppMessage).first()
    code = f"MP-ST-{row.to_e164[-4:]}"
    assert wa_admin.MessageLog(db, Filters={"period": "all", "q": code})["total"] == 0
    assert wa_admin.MessageLog(db, Filters={"period": "all", "q": row.to_e164[-6:]})["total"] >= 1
