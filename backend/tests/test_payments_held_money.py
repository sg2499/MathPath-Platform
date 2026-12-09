"""2026-12-03 (Shailesh): held money and the WhatsApp holds.

Held money is a receipt's money that is on no invoice: an invoice paid and
then cancelled, or a parent paying the same invoice twice. It pays a whole
invoice by itself, or together with money received at Record Payment, or it
is given back (Refund Held Money). An invoice is never left part-paid.

Receipts wait 5 minutes before they go to the parent (invoices wait 10): a
receipt cancelled meanwhile sends nothing, one edited meanwhile goes once
with the corrected figures. Fee reminders are checked again as they go."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.models import OnlinePaymentOrder, PaymentInvoice, PaymentReceipt
from app.models.whatsapp import WhatsAppMessage
from app.services.payments import followups_service as followups
from app.services.payments import home_service
from app.services.payments import invoices_service as inv
from app.services.payments import receipts_service as rec
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import reminders, sender
from tests.test_payments_phase2_invoices import _code
from tests.test_payments_phase3_receipts import _invoice, _pay, _setup
from tests.test_payments_phase5_online import _razorpay  # noqa: F401 -- autouse: Razorpay faked
from tests.test_whatsapp_release1 import _messages, _wa, _world_on  # noqa: F401 -- autouse fixture


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    monkeypatch.setattr(inv, "TodayInIndia", lambda: date(2026, 11, 20))


def _held_after_cancel(db, admin):
    """s1 pays the ₹350 bag, then the bag invoice is cancelled: ₹350 held."""
    bag = _invoice(db, "s1", "MathPath Bag")
    _pay(db, admin, allocations=[(bag.id, 35000, 0)], methods=[("CASH", 35000, None)])
    inv.CancelInvoice(db, InvoiceId=bag.id, Reason="Bag not needed", Actor=admin)
    assert rec.StudentAdvanceBalance(db, "s1") == 35000
    return bag


def test_held_money_and_money_received_pay_an_invoice_in_full_together():
    db, admin, monthly, bag = _setup()
    _held_after_cancel(db, admin)
    fee = _invoice(db, "s1", "Monthly Fee")
    paid = _pay(db, admin, allocations=[(fee.id, 110000, 0)], methods=[("UPI", 75000, "upi-77")], heldPaise=35000)
    db.refresh(fee)
    assert (fee.status, fee.paid_paise) == ("PAID", 110000)
    assert paid["amountPaise"] == 75000 and rec.StudentAdvanceBalance(db, "s1") == 0
    kinds = sorted((row["kind"], row["amountPaise"]) for row in rec.GetPayment(db, paid["paymentId"])["allocations"])
    assert kinds == [("DIRECT", 75000)]  # the ₹350 is on the invoice from the bag receipt
    assert rec.HeldMoneyOverview(db) is None


@pytest.mark.parametrize("held, cash, code", [
    (50000, 60000, "HELD_NOT_AVAILABLE"),   # only ₹350 is held
    (35000, 70000, "METHODS_SHORT"),        # ₹350 + ₹700 is short of ₹1,100
    (35000, 80000, "EXTRA_NOT_ALLOWED"),    # ₹50 too much
])
def test_held_money_must_add_up_exactly(held, cash, code):
    db, admin, monthly, bag = _setup()
    _held_after_cancel(db, admin)
    fee = _invoice(db, "s1", "Monthly Fee")
    with pytest.raises(HTTPException) as caught:
        _pay(db, admin, allocations=[(fee.id, 110000, 0)], methods=[("UPI", cash, "upi-1")], heldPaise=held)
    assert _code(caught) == code
    db.rollback()
    db.refresh(fee)
    assert fee.status == "PENDING" and rec.StudentAdvanceBalance(db, "s1") == 35000


def test_cancelling_the_payment_returns_the_held_money_and_leaves_the_invoice_unpaid():
    db, admin, monthly, bag = _setup()
    _held_after_cancel(db, admin)
    fee = _invoice(db, "s1", "Monthly Fee")
    paid = _pay(db, admin, allocations=[(fee.id, 110000, 0)], methods=[("CASH", 75000, None)], heldPaise=35000)
    rec.CancelPayment(db, PaymentId=paid["paymentId"], Reason="Cash counted wrong", Actor=admin)
    db.refresh(fee)
    assert (fee.status, fee.paid_paise) == ("PENDING", 0)  # never part-paid
    assert rec.StudentAdvanceBalance(db, "s1") == 35000


def test_editing_an_invoice_off_a_payment_returns_its_held_money():
    db, admin, monthly, bag = _setup()
    _held_after_cancel(db, admin)
    fee = _invoice(db, "s1", "Monthly Fee")
    paid = _pay(db, admin, allocations=[(fee.id, 110000, 0)], methods=[("CASH", 75000, None)], heldPaise=35000)
    # The fee invoice still has ₹750 of this payment and ₹350 held money on
    # it: editing it to the full ₹750 keeps it paid.
    rec.EditPayment(db, PaymentId=paid["paymentId"], Request={
        "paymentDate": "2026-10-08", "allocations": [{"invoiceId": fee.id, "amountPaise": 75000, "discountPaise": 0}],
        "methods": [{"method": "UPI", "amountPaise": 75000, "reference": "upi-2"}]}, Reason="It was UPI", Actor=admin)
    db.refresh(fee)
    assert fee.status == "PAID"
    with pytest.raises(HTTPException) as caught:
        rec.EditPayment(db, PaymentId=paid["paymentId"], Request={
            "paymentDate": "2026-10-08", "allocations": [{"invoiceId": fee.id, "amountPaise": 50000, "discountPaise": 0}],
            "methods": [{"method": "UPI", "amountPaise": 50000, "reference": "upi-2"}]}, Reason="Less", Actor=admin)
    assert _code(caught) == "PART_PAYMENT_NOT_ALLOWED"


def test_held_money_alone_pays_whole_invoices_or_says_what_is_short():
    db, admin, monthly, bag = _setup()
    _held_after_cancel(db, admin)
    fee = _invoice(db, "s1", "Monthly Fee")
    with pytest.raises(HTTPException) as caught:
        rec.UseHeldMoney(db, StudentId="s1", InvoiceIds=[fee.id], Actor=admin)
    assert _code(caught) == "HELD_NOT_ENOUGH"
    db.rollback()
    with pytest.raises(HTTPException) as caught:
        _pay(db, admin, allocations=[(fee.id, 35000, 0)], methods=[], heldPaise=35000)
    assert _code(caught) == "HELD_COVERS_ALL"
    db.rollback()
    # A ₹200 late fee invoice for s1: the held ₹350 pays it in full.
    late = PaymentInvoice(**{c.name: getattr(fee, c.name) for c in PaymentInvoice.__table__.columns if c.name not in ("id", "invoice_number", "amount_paise", "paid_paise", "status", "period_key", "billing_type", "billing_month", "billing_year", "batch_id")},
                          invoice_number="MP-INV-LATE1", amount_paise=20000, paid_paise=0, status="PENDING", billing_type="ONE_TIME")
    db.add(late)
    db.commit()
    done = rec.UseHeldMoney(db, StudentId="s1", InvoiceIds=[late.id], Actor=admin)
    db.refresh(late)
    assert late.status == "PAID" and done["heldLeftDisplay"] == "₹150.00"


def test_refunding_held_money_needs_a_reason_and_a_reference_and_shows_in_the_account():
    db, admin, monthly, bag = _setup()
    _held_after_cancel(db, admin)
    for request, code in [
        ({"amountPaise": 50000, "method": "CASH", "reason": "x"}, "REFUND_MORE_THAN_HELD"),
        ({"amountPaise": 35000, "method": "UPI", "reason": "Not needed"}, "REFERENCE_REQUIRED"),
        ({"amountPaise": 35000, "method": "CASH"}, "REASON_REQUIRED"),
    ]:
        with pytest.raises(HTTPException) as caught:
            rec.RefundHeldMoney(db, StudentId="s1", Request=request, Actor=admin)
        assert _code(caught) == code
        db.rollback()
    rec.RefundHeldMoney(db, StudentId="s1", Request={"amountPaise": 35000, "method": "UPI", "reference": "upi-back-1", "reason": "Bag not needed"}, Actor=admin)
    account = rec.StudentAccount(db, "s1")
    assert account["totals"]["advancePaise"] == 0 and account["totals"]["refundedDisplay"] == "₹350.00"
    refund = next(row for row in account["statement"] if row["type"] == "REFUND")
    assert refund["chargePaise"] == 35000 and "upi-back-1" in refund["description"]
    assert account["statement"][0]["balancePaise"] == 110000  # just the monthly fee is owed
    with pytest.raises(HTTPException) as caught:
        rec.RefundHeldMoney(db, StudentId="s1", Request={"amountPaise": 100, "method": "CASH", "reason": "x"}, Actor=admin)
    assert _code(caught) == "NOTHING_HELD"


def test_home_lists_held_money_and_record_payment_warns_of_an_online_payment_under_way():
    db, admin, monthly, bag = _setup()
    _held_after_cancel(db, admin)
    item = home_service._AdvanceAttention(db)
    assert item["students"] == 1 and item["held"]["display"] == "₹350.00" and item["rows"][0]["studentCode"]
    fee = _invoice(db, "s1", "Monthly Fee")
    db.add(OnlinePaymentOrder(student_id="s1", razorpay_order_id="order_x1", amount_paise=110000, currency="INR", status="CREATED", source="STUDENT",
                              key_mode="TEST", invoices_json=json.dumps([{"invoiceId": fee.id, "invoiceNumber": fee.invoice_number, "amountPaise": 110000}])))
    db.commit()
    warning = rec.StudentAccount(db, "s1")["onlineInProgress"]
    assert warning and warning[0]["invoiceNumbers"] == [fee.invoice_number] and warning[0]["amountDisplay"] == "₹1,100.00"


# --- WhatsApp ---------------------------------------------------------------------------------

def test_a_receipt_waits_five_minutes_and_a_cancelled_one_tells_the_parent_nothing(_wa):
    db, admin = _world_on()
    fee = db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s1", PaymentInvoice.fee_name.ilike("%monthly%")).one()
    paid = _pay(db, admin, allocations=[(fee.id, fee.amount_paise, 0)], methods=[("CASH", fee.amount_paise, None)])
    rows = _messages(db, "payment_receipt")
    assert rows and all(sender._Aware(row.next_attempt_at) > datetime.now(timezone.utc) + timedelta(minutes=4) for row in rows)
    rec.CancelPayment(db, PaymentId=paid["paymentId"], Reason="Wrong student", Actor=admin)
    assert _messages(db, "payment_receipt") == [] and _messages(db, "receipt_cancelled") == []


def test_a_receipt_edited_before_it_goes_is_sent_once_with_the_new_figures(_wa):
    db, admin = _world_on()
    fee = db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s1", PaymentInvoice.fee_name.ilike("%monthly%")).one()
    paid = _pay(db, admin, allocations=[(fee.id, fee.amount_paise, 0)], methods=[("CASH", fee.amount_paise, None)])
    rec.EditPayment(db, PaymentId=paid["paymentId"], Request={
        "paymentDate": "2026-10-08", "allocations": [{"invoiceId": fee.id, "amountPaise": fee.amount_paise - 10000, "discountPaise": 10000}],
        "methods": [{"method": "UPI", "amountPaise": fee.amount_paise - 10000, "reference": "upi-9"}], "discountReason": "Sibling"}, Reason="Sibling discount", Actor=admin)
    assert _messages(db, "receipt_corrected") == []
    sender.SendDue(db, Now=datetime.now(timezone.utc) + timedelta(minutes=6))
    receipts = [entry for entry in _wa.sent if entry["name"] == "payment_receipt"]
    assert receipts
    body = {p["parameter_name"]: p["text"] for c in receipts[0]["components"] if c["type"] == "body" for p in c["parameters"]}
    assert body["amount"] == "1,000.00" and body["payment_mode"] == "by UPI"


def test_a_fee_reminder_is_checked_again_as_it_goes(_wa):
    db, admin = _world_on()
    invoices = db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s1").order_by(PaymentInvoice.invoice_number).all()
    due = invoices[0].due_date
    assert reminders.QueueReminders(db, Today=date(due.year, due.month, 16))
    rows = [row for row in _messages(db) if row.template in sender.REMINDER_TEMPLATES]
    assert rows and json.loads(rows[0].params_json)["_invoice_ids"]
    # One of the two invoices is paid meanwhile: the reminder names only the other.
    first = invoices[0]
    _pay(db, admin, allocations=[(first.id, first.amount_paise, 0)], methods=[("CASH", first.amount_paise, None)])
    assert sender.StillWanted(db, rows[0])
    params = json.loads(rows[0].params_json)
    assert first.invoice_number not in params["invoice_nos"] and params["amount_due"] == "350.00"
    # Both paid: it is not sent at all.
    second = invoices[1]
    _pay(db, admin, allocations=[(second.id, second.amount_paise, 0)], methods=[("CASH", second.amount_paise, None)])
    assert not sender.StillWanted(db, rows[0])


def test_follow_ups_show_the_last_whatsapp_reminder(_wa):
    db, admin = _world_on()
    invoices = db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s1").all()
    reminders.QueueReminders(db, Today=date(invoices[0].due_date.year, invoices[0].due_date.month, 16))
    for row in _messages(db):
        if row.template in sender.REMINDER_TEMPLATES:
            row.status, row.sent_at = "READ", datetime.now(timezone.utc)
    db.commit()
    state = followups._States(db, ["s1", "s2"])
    assert state["s1"]["lastWhatsApp"]["statusLabel"] == "Read" and state["s1"]["lastWhatsApp"]["title"] == "Fee reminder (16th)"
    assert state["s2"]["lastWhatsApp"] is None


def test_templates_are_checked_with_meta_only_while_one_is_under_review(_wa):
    db, admin = _world_on()
    assert wa_admin.SyncPendingTemplates(db) is False
