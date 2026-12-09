"""2026-12-09 (Shailesh): fees due on the 15th, reminders on the 16th and the
25th at 5 pm only to families who still owe, demo students sent nothing (and
MP-ST-001 removed completely), parents' replies shown, a waiting message can
be taken off, and a failed online payment is not reported once paid."""

import importlib.util
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.models import OnlinePaymentOrder, PaymentInvoice, PaymentReceipt, Student, User
from app.models.whatsapp import WhatsAppInbound, WhatsAppMessage, WhatsAppNumber
from app.services.payments import invoices_service as inv
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import events, learning_events, reminders, sender
from tests.test_payments_phase2_invoices import _code
from tests.test_payments_phase3_receipts import _pay
from tests.test_payments_phase5_online import _razorpay  # noqa: F401 -- autouse: Razorpay faked
from tests.test_whatsapp_release1 import _invoices, _messages, _wa, _world_on  # noqa: F401 -- autouse fixture


def _script(name):
    path = Path(__file__).resolve().parent.parent / "scripts" / name
    spec = importlib.util.spec_from_file_location(name[:-3], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- due on the 15th -------------------------------------------------------------------------

@pytest.mark.parametrize("invoice_date, period, due", [
    (date(2026, 12, 1), None, date(2026, 12, 15)),
    (date(2026, 12, 3), "2026-12", date(2026, 12, 15)),
    (date(2026, 12, 15), "2026-12", date(2026, 12, 15)),
    (date(2026, 12, 20), "2026-12", date(2026, 12, 30)),   # billed late: 10 days
    (date(2026, 12, 28), "2027-01", date(2027, 1, 15)),    # January billed early
])
def test_a_monthly_fee_is_due_on_the_15th(invoice_date, period, due):
    assert inv.MonthlyDueDate(invoice_date, period) == due


def test_generated_monthly_invoices_are_due_on_the_15th():
    db, admin = _world_on()
    assert {row.due_date for row in _invoices(db)} == {date(2026, 11, 15)}


# --- reminders -------------------------------------------------------------------------------

def test_the_office_sees_todays_reminders_and_can_take_a_family_off(_wa):
    db, admin = _world_on()
    assert reminders.QueueReminders(db, Today=date(2027, 1, 16)) == 2
    today = wa_admin.RemindersToday(db)
    assert today["families"] == 1 and today["amountDisplay"] == "₹1,450.00" and today["title"] == "Fee reminder (16th)"
    key = _messages(db, "fee_overdue_first")[0].event_key
    done = wa_admin.WithdrawWaiting(db, EventKey=key, Reason="Paid by UPI, recording later", Actor=admin)
    assert done["withdrawn"] == 2 and {row.status for row in _messages(db, "fee_overdue_first")} == {"SKIPPED"}
    with pytest.raises(HTTPException) as caught:
        wa_admin.WithdrawWaiting(db, EventKey=key, Reason=None, Actor=admin)
    assert _code(caught) == "NOTHING_WAITING"
    assert wa_admin.RemindersToday(db) is None
    # Taken off for this month: the job running again (a restart, a second worker) does not put it back.
    assert reminders.QueueReminders(db, Today=date(2027, 1, 16)) == 0


def test_a_reminder_names_only_what_is_still_owed_when_it_goes(_wa):
    db, admin = _world_on()
    monthly, bag = _invoices(db)
    reminders.QueueReminders(db, Today=date(2026, 11, 25))
    row = _messages(db, "fee_overdue_final")[0]
    _pay(db, admin, allocations=[(bag.id, bag.amount_paise, 0)], methods=[("CASH", bag.amount_paise, None)])
    assert sender.StillWanted(db, row)
    params = json.loads(row.params_json)
    assert params["amount_due"] == "1,100.00" and params["invoice_nos"] == monthly.invoice_number
    _pay(db, admin, allocations=[(monthly.id, monthly.amount_paise, 0)], methods=[("CASH", monthly.amount_paise, None)])
    assert not sender.StillWanted(db, row)
    # A student made inactive meanwhile is not reminded either.
    db2, admin2 = _world_on()
    reminders.QueueReminders(db2, Today=date(2026, 11, 16))
    row2 = _messages(db2, "fee_overdue_first")[0]
    db2.get(Student, "s1").is_active = False
    db2.commit()
    assert not sender.StillWanted(db2, row2)


def test_a_failed_online_payment_is_not_reported_once_the_parent_has_paid(_wa):
    db, admin = _world_on()
    monthly, bag = _invoices(db)
    order = OnlinePaymentOrder(student_id="s1", razorpay_order_id="order_f1", amount_paise=monthly.amount_paise, currency="INR", status="FAILED",
                               source="STUDENT", key_mode="TEST", invoices_json=json.dumps([{"invoiceId": monthly.id, "invoiceNumber": monthly.invoice_number}]))
    db.add(order)
    db.commit()
    events.OnlinePaymentFailed(db, order)
    rows = _messages(db, "online_payment_failed")
    assert rows and all(sender._Aware(row.next_attempt_at) > datetime.now(timezone.utc) + timedelta(minutes=4) for row in rows)
    assert sender.StillWanted(db, rows[0])
    _pay(db, admin, allocations=[(monthly.id, monthly.amount_paise, 0)], methods=[("UPI", monthly.amount_paise, "upi-x")])
    assert not sender.StillWanted(db, rows[0])


# --- parents' replies ------------------------------------------------------------------------

def test_parents_replies_are_listed_with_their_student():
    db, admin = _world_on(generate=False)
    number = db.query(WhatsAppNumber).filter(WhatsAppNumber.student_id == "s1").first()
    db.add(WhatsAppInbound(wamid="wamid.r1", from_e164=number.e164, student_id="s1", kind="text", text="Already paid by UPI yesterday"))
    db.add(WhatsAppInbound(wamid="wamid.r2", from_e164="+919000000099", student_id=None, kind="image", text=None))
    db.commit()
    data = wa_admin.Replies(db, Filters={"period": "all"})
    assert data["total"] == 2
    first = next(row for row in data["replies"] if row["studentId"] == "s1")
    assert first["studentCode"] and first["text"].startswith("Already paid")
    assert wa_admin.Replies(db, Filters={"period": "all", "q": "already paid"})["total"] == 1
    assert wa_admin.MessageLog(db, Filters={"period": "all"})["counts"]["REPLIES"] == 2


# --- demo and inactive students --------------------------------------------------------------

def test_learning_messages_skip_inactive_students():
    db, admin = _world_on(generate=False)
    student = db.get(Student, "s1")
    student.is_active = False
    db.commit()
    assert learning_events._Student(db, "s1") is None
    student.is_active = True
    db.commit()
    assert learning_events._Student(db, "s1") is not None


def test_a_demo_student_is_removed_completely_and_no_one_else_is_touched():
    db, admin = _world_on()
    monthly, bag = _invoices(db)
    _pay(db, admin, allocations=[(bag.id, bag.amount_paise, 0)], methods=[("CASH", bag.amount_paise, None)])
    student = db.get(Student, "s1")
    code, user_id = student.student_code, student.user_id
    others = {"students": db.query(Student).count() - 1, "messages": db.query(WhatsAppMessage).filter(WhatsAppMessage.student_id != "s1").count()}
    module = _script("remove_demo_student.py")
    assert module.Remove(db, code, Apply=True) == [f"{code} is not a demo student: refusing."]
    student.is_demo = True
    # The demo login also shows up as "who did it" on things that are not its own:
    # the invoice numbering, and an invoice of another student. Those stay.
    from app.models.payments import PaymentNumberSequence
    sequences = db.query(PaymentNumberSequence).all()
    assert sequences
    for row in sequences:
        row.updated_by_user_id = user_id
    theirs = db.query(PaymentInvoice).filter(PaymentInvoice.student_id != "s1").first()
    theirs.created_by_user_id = user_id
    db.commit()
    report = module.Remove(db, code, Apply=False)
    assert report[-1].startswith("Dry run") and any("payment_invoices" in line for line in report)
    assert any(line.strip().startswith("payment_invoices: ") and monthly.invoice_number in line for line in report)
    assert any("clear" in line and "payment_number_sequences.updated_by_user_id" in line for line in report)
    assert not any("delete" in line and "payment_number_sequences" in line for line in report)
    assert db.get(Student, "s1") is not None
    module.Remove(db, code, Apply=True)
    db.expire_all()
    assert db.get(Student, "s1") is None and db.get(User, user_id) is None
    assert db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s1").count() == 0
    assert db.query(PaymentReceipt).filter(PaymentReceipt.student_id == "s1").count() == 0
    assert db.query(WhatsAppMessage).filter(WhatsAppMessage.student_id == "s1").count() == 0
    assert db.query(WhatsAppNumber).filter(WhatsAppNumber.student_id == "s1").count() == 0
    assert db.query(Student).count() == others["students"]
    assert db.query(WhatsAppMessage).count() == others["messages"]
    assert db.query(PaymentNumberSequence).count() == len(sequences)
    assert all(row.updated_by_user_id is None for row in db.query(PaymentNumberSequence))
    kept = db.get(PaymentInvoice, theirs.id)
    assert kept is not None and kept.created_by_user_id is None


def test_removing_a_demo_student_refuses_if_another_students_rows_would_go():
    db, admin = _world_on()
    monthly, bag = _invoices(db)
    student = db.get(Student, "s1")
    student.is_demo = True
    db.commit()
    module = _script("remove_demo_student.py")
    from sqlalchemy import MetaData
    meta = MetaData()
    meta.reflect(bind=db.get_bind())
    theirs = db.query(PaymentInvoice).filter(PaymentInvoice.student_id != "s1").first()
    assert module.Strangers(db, meta, {"payment_invoices": {monthly.id, theirs.id}}, "s1") != []
    assert module.Strangers(db, meta, {"payment_invoices": {monthly.id}}, "s1") == []


def test_decembers_unpaid_monthly_invoices_move_to_the_15th():
    db, admin = _world_on(generate=False)
    from tests.test_payments_phase2_invoices import _req
    from app.models import FeeItem

    monthly = next(item for item in db.query(FeeItem).all() if item.billing_type == "MONTHLY")
    inv.GenerateInvoices(db, Request={**_req([monthly.id], students=("s1", "s2"), month=12), "invoiceDate": "2026-12-03", "dueDate": "2026-12-13"},
                         IdempotencyKey="gen-dec9-0001", Actor=admin)
    paid_row = db.query(PaymentInvoice).filter(PaymentInvoice.period_key == "2026-12", PaymentInvoice.student_id == "s1").one()
    open_row = db.query(PaymentInvoice).filter(PaymentInvoice.period_key == "2026-12", PaymentInvoice.student_id == "s2").one()
    rows = [open_row, paid_row]
    _pay(db, admin, allocations=[(paid_row.id, paid_row.amount_paise, 0)], methods=[("CASH", paid_row.amount_paise, None)])
    module = _script("dec9_monthly_due_15th.py")
    assert module.Move(db, Apply=False)[0] == "1 unpaid December monthly invoices due before 15 Dec."
    module.Move(db, Apply=True)
    db.expire_all()
    assert db.get(PaymentInvoice, rows[0].id).due_date == date(2026, 12, 15)
    assert db.get(PaymentInvoice, rows[1].id).due_date == date(2026, 12, 13)  # paid: unchanged
