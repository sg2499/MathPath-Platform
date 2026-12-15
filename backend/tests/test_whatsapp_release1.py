"""WhatsApp Release 1 (2026-11-29): parent numbers, the outbox, the payment
hooks, the sender, fee reminders, Meta's webhook and the admin pages.
Meta is replaced by FakeWhatsApp: no test reaches the internet."""

import hashlib
import hmac
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core import config
from app.models import OnlinePaymentOrder, PaymentInvoice, Student
from app.models.whatsapp import WhatsAppInbound, WhatsAppMessage, WhatsAppNumber, WhatsAppTemplateState
from app.services.payments import invoices_service as inv
from app.services.payments import numbering
from app.services.payments import online_service as online
from app.services.payments import receipts_service as rec
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import client as wa_client
from app.services.whatsapp import events, outbox, reminders, sender
from app.services.whatsapp import numbers as wa_numbers
from app.services.whatsapp import templates as wa_templates
from app.services.whatsapp import webhook as wa_webhook
from tests.test_payments_phase2_invoices import _code, _req, _session, _world
from tests.test_payments_phase3_receipts import _pay
from tests.test_payments_phase5_online import _razorpay  # noqa: F401  (autouse: Razorpay faked)

APP_SECRET = "wa_app_secret_test"
NOON_IST = datetime(2026, 11, 20, 6, 30, tzinfo=timezone.utc)
NIGHT_IST = datetime(2026, 11, 20, 17, 30, tzinfo=timezone.utc)  # 23:00 India time
TEST_PHONE = "+919811111111"


class FakeWhatsApp:
    def __init__(self):
        self.sent, self.texts, self.uploads, self.samples, self.created = [], [], [], [], []
        self.edited, self.deleted = [], []
        self.remote = []
        self.fail = None

    def SendTemplate(self, To, Name, Language, Components):
        if self.fail is not None:
            raise self.fail
        self.sent.append({"to": To, "name": Name, "language": Language, "components": Components})
        return f"wamid.{len(self.sent)}"

    def SendText(self, To, Body):
        self.texts.append((To, Body))
        return f"wamid.text.{len(self.texts)}"

    def UploadMedia(self, Content, FileName, MimeType):
        assert Content.startswith(b"%PDF") and MimeType == "application/pdf"
        self.uploads.append(FileName)
        return f"media-{len(self.uploads)}"

    def UploadSampleForTemplate(self, Content, FileName, MimeType):
        assert Content.startswith(b"%PDF")
        self.samples.append(FileName)
        return "4::sample-handle"

    def CreateTemplate(self, Definition):
        self.created.append(Definition)
        return {"id": f"tpl-{len(self.created)}", "status": "PENDING", "category": "UTILITY"}

    def EditTemplate(self, MetaId, Components):
        if self.fail is not None:
            raise self.fail
        self.edited.append((MetaId, Components))
        return {"success": True}

    def DeleteTemplate(self, Name, MetaId):
        self.deleted.append((Name, MetaId))
        return {"success": True}

    def ListTemplates(self):
        return self.remote


@pytest.fixture(autouse=True)
def _wa(monkeypatch):
    monkeypatch.setattr(inv, "TodayInIndia", lambda: date(2026, 11, 20))
    for name, value in {
        "WHATSAPP_ACCESS_TOKEN": "EAAtoken-test", "WHATSAPP_APP_SECRET": APP_SECRET, "WHATSAPP_APP_ID": "1720732129759057",
        "WHATSAPP_PHONE_NUMBER_ID": "1443085285560882", "WHATSAPP_BUSINESS_ACCOUNT_ID": "1060267089805582",
        "WHATSAPP_WEBHOOK_VERIFY_TOKEN": "verify-phrase",
    }.items():
        monkeypatch.setattr(config, name, value)
    fake = FakeWhatsApp()
    wa_client.SetClient(fake)
    yield fake
    wa_client.SetClient(None)


def _approve(db, names=None):
    for name in names or wa_templates.BY_NAME:
        db.merge(WhatsAppTemplateState(name=name, status="APPROVED", category="UTILITY"))
    db.commit()


def _on(db, *, test_mode=False, templates=None, consent=("s1",)):
    row = outbox.GetSettings(db)
    row.enabled = True
    row.test_mode = test_mode
    row.test_numbers = TEST_PHONE
    row.template_switches_json = json.dumps({name: True for name in (templates or wa_templates.BY_NAME)})
    for sid in consent:
        for number in wa_numbers.SyncStudentNumbers(db, db.get(Student, sid)):
            wa_numbers.MarkConsent(db, number, True, "admin-1")
    db.commit()


def _world_on(*, online_on=True, test_mode=False, generate=True, consent=("s1",)):
    db = _session()
    admin, monthly, bag = _world(db)
    numbering.SetStartingNumber(db, Key="RECEIPT", NextNumber=631, Actor=admin)
    db.commit()
    online.UpdateOnlineSettings(db, Fields={"studentFeesEnabled": True, "onlinePaymentsEnabled": online_on}, Actor=admin)
    s1 = db.get(Student, "s1")
    s1.mother_whatsapp = "98111 22222"
    db.commit()
    _approve(db)
    _on(db, test_mode=test_mode, consent=consent)
    if generate:
        inv.GenerateInvoices(db, Request=_req([monthly, bag], students=("s1", "s2")), IdempotencyKey="gen-wa-000001", Actor=admin)
    return db, admin


def _messages(db, template=None):
    query = db.query(WhatsAppMessage)
    if template:
        query = query.filter(WhatsAppMessage.template == template)
    return query.order_by(WhatsAppMessage.created_at, WhatsAppMessage.to_e164).all()


def _invoices(db, student="s1"):
    return db.query(PaymentInvoice).filter(PaymentInvoice.student_id == student).order_by(PaymentInvoice.invoice_number).all()


def _send(db, now=NOON_IST):
    """Send as if it were `now`: rows queued in real time (just now) are
    dated back to a few minutes before it."""
    before = now - timedelta(minutes=5)
    for row in db.query(WhatsAppMessage).filter(WhatsAppMessage.status == "QUEUED", WhatsAppMessage.attempts == 0).all():
        if sender._Aware(row.next_attempt_at) > now:
            row.created_at = before
            row.next_attempt_at = before
    db.commit()
    return sender.SendDue(db, Now=now)


def _signed(body: bytes):
    return "sha256=" + hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()


# --- templates and numbers ----------------------------------------------------

def test_the_ten_payment_templates_are_valid_for_meta():
    assert wa_templates.CheckDefinitions() == []
    assert len(wa_templates.PAYMENTS) == 10
    definition = wa_templates.MetaDefinition(wa_templates.Get("invoice_issued"), DocumentHandle="h1")
    kinds = [c["type"] for c in definition["components"]]
    assert kinds == ["HEADER", "BODY", "FOOTER", "BUTTONS"]
    assert definition["category"] == "UTILITY" and definition["parameter_format"] == "NAMED"
    assert definition["components"][0] == {"type": "HEADER", "format": "DOCUMENT", "example": {"header_handle": ["h1"]}}
    assert definition["components"][3]["buttons"][0]["url"] == "https://mock.mathpath.in/pay/{{1}}"
    assert wa_templates.Get("payment_receipt").quiet_hours_exempt is True


@pytest.mark.parametrize("raw,expected", [
    ("98123 45678", "+919812345678"), ("098123-45678", "+919812345678"), ("+91 98123 45678", "+919812345678"),
    ("919812345678", "+919812345678"), ("0091 9812345678", "+919812345678"), ("+1 415 555 0100", "+14155550100"),
    ("12345", None), ("5812345678", None), ("", None), (None, None), ("+91 12345 67890", None),
])
def test_numbers_are_read_into_international_form_or_left_for_a_person(raw, expected):
    assert wa_numbers.Normalise(raw) == expected


def test_a_changed_number_loses_its_consent():
    db, admin = _world_on(generate=False)
    s1 = db.get(Student, "s1")
    rows = {row.slot: row for row in wa_numbers.SyncStudentNumbers(db, s1)}
    assert rows["FATHER"].consent and rows["MOTHER"].e164 == "+919811122222"
    s1.father_mobile = "9700000000"
    db.commit()
    rows = {row.slot: row for row in wa_numbers.SyncStudentNumbers(db, s1)}
    assert rows["FATHER"].e164 == "+919700000000" and rows["FATHER"].consent is False
    assert rows["MOTHER"].consent is True
    assert wa_numbers.SendableNumbers(db, s1) == ["+919811122222"]


# --- the outbox and the payment hooks ------------------------------------------

def test_invoices_queue_one_message_per_parent_number_with_consent_only():
    db, admin = _world_on()
    rows = _messages(db, "invoice_issued")
    # s1: two invoices x two numbers; s2 has no consent.
    assert len(rows) == 4 and {row.to_e164 for row in rows} == {"+919800000000", "+919811122222"}
    assert {row.student_id for row in rows} == {"s1"}
    first = next(row for row in rows if row.to_e164 == "+919800000000")
    params = json.loads(first.params_json)
    assert params == {"student_name": "Aarav Sen", "student_id": "MP-S1", "invoice_no": params["invoice_no"],
                      "invoice_items": "Monthly Fee, November 2026", "amount": "1,100.00", "due_date": "15 Nov 2026"}
    assert first.document_kind == "INVOICE" and first.button_student_id == "s1" and first.status == "QUEUED"


def test_nothing_is_queued_while_switched_off_or_for_a_template_switched_off():
    db, admin = _world_on(generate=False)
    row = outbox.GetSettings(db)
    row.enabled = False
    db.commit()
    assert outbox.Enqueue(db, "invoice_issued", db.get(Student, "s1"), wa_templates.Get("invoice_issued").examples, "k1") == []
    row.enabled = True
    row.template_switches_json = json.dumps({"invoice_issued": False})
    db.commit()
    assert outbox.Enqueue(db, "invoice_issued", db.get(Student, "s1"), wa_templates.Get("invoice_issued").examples, "k1") == []
    assert db.query(WhatsAppMessage).count() == 0


def test_test_mode_sends_only_to_the_test_phones_and_the_same_event_is_never_queued_twice():
    db, admin = _world_on(test_mode=True, generate=False)
    examples = wa_templates.Get("payment_receipt").examples
    first = outbox.Enqueue(db, "payment_receipt", db.get(Student, "s1"), examples, "receipt:x")
    again = outbox.Enqueue(db, "payment_receipt", db.get(Student, "s1"), examples, "receipt:x")
    db.commit()
    assert [row.to_e164 for row in first] == [TEST_PHONE] and first[0].test_mode is True and again == []


def test_empty_fields_are_never_queued_and_demo_students_get_nothing():
    db, admin = _world_on(generate=False)
    s1 = db.get(Student, "s1")
    examples = dict(wa_templates.Get("invoice_cancelled").examples)
    examples["invoice_no"] = " "
    assert outbox.Enqueue(db, "invoice_cancelled", s1, examples, "k2") == []
    # 2026-12-09 (Shailesh): demo students are sent nothing, not even to the test phones.
    s1.is_demo = True
    db.commit()
    assert outbox.Enqueue(db, "invoice_cancelled", s1, wa_templates.Get("invoice_cancelled").examples, "k3") == []


def test_receipt_edit_and_cancel_messages_carry_the_balance():
    db, admin = _world_on()
    monthly, bag = _invoices(db)
    paid = _pay(db, admin, allocations=[(monthly.id, 110000, 0)], methods=[("UPI", 110000, "upi-ref")])
    receipt = _messages(db, "payment_receipt")
    assert len(receipt) == 2
    params = json.loads(receipt[0].params_json)
    assert params["amount"] == "1,100.00" and params["payment_mode"] == "by UPI" and params["invoice_nos"] == monthly.invoice_number
    assert params["balance_due"] == "350.00" and params["payment_date"] == "8 Oct 2026"
    assert receipt[0].document_kind == "RECEIPT" and receipt[0].document_ref_id == paid["paymentId"]
    # The receipt has gone (it waits 5 minutes first): an edit or a
    # cancellation now tells the parent.
    for row in receipt:
        row.status, row.sent_at = "SENT", datetime.now(timezone.utc)
    db.commit()
    rec.EditPayment(db, PaymentId=paid["paymentId"], Request={
        "paymentDate": "2026-10-08", "payBy": "Parent", "allocations": [{"invoiceId": monthly.id, "amountPaise": 100000, "discountPaise": 10000}],
        "methods": [{"method": "CASH", "amountPaise": 100000, "reference": None}], "discountReason": "Sibling"}, Reason="Forgot the sibling discount", Actor=admin)
    corrected = json.loads(_messages(db, "receipt_corrected")[0].params_json)
    assert corrected["amount"] == "1,000.00" and corrected["payment_mode"] == "in cash" and corrected["balance_due"] == "350.00"
    rec.CancelPayment(db, PaymentId=paid["paymentId"], Reason="Cheque bounced", Actor=admin)
    cancelled = json.loads(_messages(db, "receipt_cancelled")[0].params_json)
    assert cancelled["balance_due"] == "1,450.00" and cancelled["centre_phone"] == "+91 79809 18759"


def test_an_invoice_paid_at_once_gets_no_please_pay_message_and_a_cancelled_one_says_so():
    db, admin = _world_on()
    monthly, bag = _invoices(db)
    # The invoice message has gone (it waits 10 minutes first): cancelling
    # it tells the parent.
    for row in _messages(db, "invoice_issued"):
        row.status, row.sent_at = "SENT", datetime.now(timezone.utc)
    db.commit()
    inv.CancelInvoice(db, InvoiceId=bag.id, Reason="Bag not needed", Actor=admin)
    params = json.loads(_messages(db, "invoice_cancelled")[0].params_json)
    assert params["invoice_no"] == bag.invoice_number and params["amount"] == "350.00" and params["balance_due"] == "1,100.00"
    assert params["invoice_date"] == "1 Nov 2026"


def test_a_whatsapp_problem_never_stops_a_payment(monkeypatch):
    db, admin = _world_on()
    monthly, bag = _invoices(db)

    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(outbox, "Enqueue", broken)
    paid = _pay(db, admin, allocations=[(monthly.id, 110000, 0)])
    assert paid["receiptNumber"] and db.get(PaymentInvoice, monthly.id).status == "PAID"
    assert _messages(db, "payment_receipt") == []


def test_a_failed_online_payment_is_messaged_once_per_order(_razorpay):
    db, admin = _world_on()
    made = online.CreateOrder(db, StudentId="s1", InvoiceIds=None, Source="STUDENT", PayLink=None)
    order = db.get(OnlinePaymentOrder, made["orderRef"])
    online.LogCheckoutEvent(db, Order=order, Type="FAILED", Detail="Declined", PaymentId="pay_TEST0000000009")
    online.LogCheckoutEvent(db, Order=order, Type="FAILED", Detail="Declined again", PaymentId=None)
    rows = _messages(db, "online_payment_failed")
    assert len(rows) == 2  # once per parent number
    params = json.loads(rows[0].params_json)
    assert params["amount"] == "1,450.00" and params["payment_ref"] == order.razorpay_order_id and rows[0].button_student_id == "s1"


# --- the sender ----------------------------------------------------------------

def test_the_sender_attaches_the_pdf_fills_the_fields_and_adds_the_pay_link(_wa):
    db, admin = _world_on()
    assert _send(db, NOON_IST) == 4
    assert len(_wa.sent) == 4 and len(_wa.uploads) == 4
    first = _wa.sent[0]
    header, body, button = first["components"]
    assert header["parameters"][0]["document"]["id"] == "media-1" and header["parameters"][0]["document"]["filename"].endswith(".pdf")
    assert {p["parameter_name"] for p in body["parameters"]} == set(wa_templates.Get("invoice_issued").Fields())
    token = button["parameters"][0]["text"]
    assert online.CurrentPayLink(db, "s1").token == token  # one link for the student, reused
    assert all(row.status == "SENT" and row.wamid for row in _messages(db))
    assert _send(db, NOON_IST) == 0  # nothing twice


def test_quiet_hours_hold_reminders_but_not_receipts(_wa):
    db, admin = _world_on()
    monthly, bag = _invoices(db)
    _pay(db, admin, allocations=[(monthly.id, 110000, 0)])
    assert _send(db, NIGHT_IST) == 2
    assert {item["name"] for item in _wa.sent} == {"payment_receipt"}
    waiting = _messages(db, "invoice_issued")
    assert all(row.status == "QUEUED" for row in waiting)
    # 07:30 India time the next morning.
    assert {sender._Aware(row.next_attempt_at) for row in waiting} == {datetime(2026, 11, 21, 2, 0, tzinfo=timezone.utc)}


def test_the_daily_limit_carries_the_rest_over(_wa):
    db, admin = _world_on()
    outbox.GetSettings(db).daily_recipient_limit = 1
    db.commit()
    assert _send(db, NOON_IST) == 2  # both invoices to the first number only
    assert {item["to"] for item in _wa.sent} == {"+919800000000"}
    later = [row for row in _messages(db) if row.status == "QUEUED"]
    assert len(later) == 2 and all(sender._Aware(row.next_attempt_at) == NOON_IST + timedelta(hours=1) for row in later)


def test_meta_down_is_retried_and_a_number_not_on_whatsapp_is_marked(_wa):
    db, admin = _world_on()
    _wa.fail = wa_client.WhatsAppError("Meta could not be reached: ConnectTimeout")
    assert _send(db, NOON_IST) == 0
    rows = _messages(db)
    assert all(row.status == "QUEUED" and row.attempts == 1 for row in rows)
    assert all(sender._Aware(row.next_attempt_at) == NOON_IST + timedelta(minutes=1) for row in rows)
    _wa.fail = wa_client.WhatsAppError("Message undeliverable", Code="131026")
    assert _send(db, NOON_IST + timedelta(minutes=2)) == 0
    assert all(row.status == "FAILED" and row.error_code == "131026" for row in _messages(db))
    assert {row.on_whatsapp for row in db.query(WhatsAppNumber).filter(WhatsAppNumber.student_id == "s1")} == {"NO"}
    # A number known to be off WhatsApp is not queued again.
    assert wa_numbers.SendableNumbers(db, db.get(Student, "s1")) == []


def test_a_message_is_given_up_after_a_day(_wa):
    db, admin = _world_on()
    _wa.fail = wa_client.WhatsAppError("Service unavailable", Code="131000")
    # Queued 25 hours before midday India time (fixed, so quiet hours never get in the way).
    for row in _messages(db):
        row.created_at = NOON_IST - timedelta(hours=25)
        row.next_attempt_at = NOON_IST - timedelta(minutes=1)
    db.commit()
    assert sender.SendDue(db, Now=NOON_IST) == 0
    assert all(row.status == "FAILED" for row in _messages(db))


def test_the_pay_button_fails_clearly_when_online_payments_are_off(_wa):
    db, admin = _world_on()
    online.UpdateOnlineSettings(db, Fields={"onlinePaymentsEnabled": False}, Actor=admin)
    _send(db, NOON_IST)
    rows = _messages(db, "invoice_issued")
    assert all(row.status == "FAILED" and row.error_code == "ONLINE_PAYMENTS_OFF" for row in rows) and _wa.sent == []


def test_nothing_is_sent_while_switched_off_or_without_keys(_wa, monkeypatch):
    db, admin = _world_on()
    outbox.GetSettings(db).enabled = False
    db.commit()
    assert _send(db, NOON_IST) == 0
    outbox.GetSettings(db).enabled = True
    db.commit()
    monkeypatch.setattr(config, "WHATSAPP_ACCESS_TOKEN", "")
    assert sender.SendDue(db, Now=NOON_IST, Client=None) == 0
    assert _wa.sent == [] and all(row.status == "QUEUED" for row in _messages(db))


def test_quiet_until():
    settings = outbox.GetSettings(_session())
    assert sender.QuietUntil(settings, NOON_IST) is None
    assert sender.QuietUntil(settings, NIGHT_IST) == datetime(2026, 11, 21, 2, 0, tzinfo=timezone.utc)
    early = datetime(2026, 11, 20, 0, 30, tzinfo=timezone.utc)  # 06:00 India time
    assert sender.QuietUntil(settings, early) == datetime(2026, 11, 20, 2, 0, tzinfo=timezone.utc)


# --- fee reminders -------------------------------------------------------------

# 2026-12-09: two reminders a month, on the 16th and the 25th, at 5 pm.
@pytest.mark.parametrize("today,template,late", [
    (date(2026, 11, 16), "fee_overdue_first", "1"),
    (date(2026, 11, 25), "fee_overdue_final", "10"),
])
def test_reminders_on_the_16th_and_the_25th_once_each(today, template, late):
    db, admin = _world_on()
    assert reminders.QueueReminders(db, Today=today) == 2  # one message per parent number, both invoices in it
    assert reminders.QueueReminders(db, Today=today) == 0
    rows = _messages(db, template)
    params = json.loads(rows[0].params_json)
    # Everything owed: the ₹1,100 monthly fee and the ₹350 bag, both due on the 15th.
    assert params["amount_due"] == "1,450.00" and params["due_date"] == "15 Nov 2026" and params["days_overdue"] == late
    assert params["invoice_nos"] == ", ".join(sorted(row.invoice_number for row in _invoices(db)))
    if template == "fee_overdue_final":
        assert params["pay_by_date"] == "25 Nov 2026"
    assert "late fee" not in wa_templates.Get(template).body.lower()


@pytest.mark.parametrize("day", [1, 8, 12, 15, 17, 24, 26, 30])
def test_no_reminder_on_any_other_day(day):
    db, admin = _world_on()
    assert reminders.QueueReminders(db, Today=date(2026, 11, day)) == 0


def test_reminders_wait_until_5_pm_and_the_old_ones_are_retired():
    db, admin = _world_on()
    assert reminders.QueueReminders(db, Today=date(2027, 1, 16)) == 2
    goes = sender._Aware(_messages(db, "fee_overdue_first")[0].next_attempt_at)
    assert goes == datetime(2027, 1, 16, 11, 30, tzinfo=timezone.utc)  # 5 pm India time
    for name in ("fee_due_reminder", "fee_overdue_second"):
        assert wa_templates.Get(name).retired
        assert outbox.Enqueue(db, name, db.get(Student, "s1"), dict(wa_templates.Get(name).examples), f"x:{name}") == []


def test_no_reminder_for_a_family_that_paid_or_an_inactive_or_demo_student():
    db, admin = _world_on()
    monthly, bag = _invoices(db)
    _pay(db, admin, allocations=[(monthly.id, 110000, 0), (bag.id, 35000, 0)], methods=[("CASH", 145000, None)])
    assert reminders.QueueReminders(db, Today=date(2026, 11, 16)) == 0
    db2, admin2 = _world_on()
    student = db2.get(Student, "s1")
    student.is_active = False
    db2.commit()
    assert reminders.QueueReminders(db2, Today=date(2026, 11, 16)) == 0
    student.is_active, student.is_demo = True, True
    db2.commit()
    assert reminders.QueueReminders(db2, Today=date(2026, 11, 16)) == 0


# --- the webhook ----------------------------------------------------------------

def _status_event(wamid, status, **extra):
    return {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
        "statuses": [{"id": wamid, "status": status, "timestamp": "1763620000", **extra}]}}]}]}


def _call(db, payload, signature=None):
    body = json.dumps(payload).encode()
    return wa_webhook.HandleEvent(db, body, signature or _signed(body))


def test_the_webhook_refuses_unsigned_calls_and_verifies_the_subscription():
    db = _session()
    body = json.dumps(_status_event("wamid.1", "delivered")).encode()
    assert wa_webhook.HandleEvent(db, body, None)[0] == 401
    assert wa_webhook.HandleEvent(db, body, "sha256=" + "0" * 64)[0] == 401
    assert wa_webhook.VerifySubscription("subscribe", "verify-phrase", "12345") == "12345"
    assert wa_webhook.VerifySubscription("subscribe", "wrong", "12345") is None


def test_ticks_fill_in_and_never_step_back(_wa):
    db, admin = _world_on()
    _send(db, NOON_IST)
    wamid = _messages(db)[0].wamid
    assert _call(db, _status_event(wamid, "read"))[0] == 200
    _call(db, _status_event(wamid, "delivered"))
    row = db.query(WhatsAppMessage).filter(WhatsAppMessage.wamid == wamid).one()
    assert row.status == "READ" and row.read_at and row.delivered_at
    number = db.query(WhatsAppNumber).filter(WhatsAppNumber.e164 == row.to_e164, WhatsAppNumber.student_id == "s1").one()
    assert number.on_whatsapp == "YES" and number.last_read_at
    other = _messages(db)[1].wamid
    _call(db, _status_event(other, "failed", errors=[{"code": 131026, "title": "Message undeliverable"}]))
    failed = db.query(WhatsAppMessage).filter(WhatsAppMessage.wamid == other).one()
    assert failed.status == "FAILED" and failed.error_code == "131026" and failed.error_text == "Message undeliverable"
    assert outbox.GetSettings(db).last_webhook_at is not None


def _inbound(wamid, sender_number, text):
    return {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
        "messages": [{"id": wamid, "from": sender_number, "timestamp": "1763620000", "type": "text", "text": {"body": text}}]}}]}]}


def test_stop_stops_every_slot_with_that_number_and_start_resumes(_wa):
    db, admin = _world_on(generate=False)
    wa_numbers.SyncStudentNumbers(db, db.get(Student, "s2"))
    db.commit()
    _call(db, _inbound("wamid.in1", "919800000000", "Stop"))
    assert {row.stopped for row in db.query(WhatsAppNumber).filter(WhatsAppNumber.e164 == "+919800000000")} == {True}
    assert _wa.texts[-1][0] == "+919800000000" and "no longer receive" in _wa.texts[-1][1]
    _call(db, _inbound("wamid.in1", "919800000000", "Stop"))  # Meta repeats a call: applied once
    assert db.query(WhatsAppInbound).count() == 1 and len(_wa.texts) == 1
    _call(db, _inbound("wamid.in2", "919800000000", "START"))
    assert {row.stopped for row in db.query(WhatsAppNumber).filter(WhatsAppNumber.e164 == "+919800000000")} == {False}


def test_other_messages_get_one_automatic_reply_a_day(_wa):
    db, admin = _world_on(generate=False)
    _call(db, _inbound("wamid.a", "919800000000", "What is the fee for December?"))
    _call(db, _inbound("wamid.b", "919800000000", "Hello?"))
    assert len(_wa.texts) == 1 and "+91 79809 18759" in _wa.texts[0][1]
    stored = db.query(WhatsAppInbound).order_by(WhatsAppInbound.wamid).all()
    assert [row.auto_replied for row in stored] == [True, False] and stored[0].student_id == "s1"


def test_no_automatic_reply_to_a_parent_in_test_mode(_wa):
    db, admin = _world_on(test_mode=True, generate=False)
    _call(db, _inbound("wamid.c", "919800000000", "Hi"))
    assert _wa.texts == []


def test_template_status_updates_are_recorded():
    db = _session()
    _call(db, {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "message_template_status_update", "value": {
        "event": "REJECTED", "message_template_id": 99, "message_template_name": "fee_overdue_final", "message_template_language": "en", "reason": "INCORRECT_CATEGORY"}}]}]})
    state = db.get(WhatsAppTemplateState, "fee_overdue_final")
    assert state.status == "REJECTED" and state.reason == "INCORRECT_CATEGORY" and state.meta_id == "99"


# --- admin ------------------------------------------------------------------------

def test_switches_need_approval_keys_test_phones_and_consent(monkeypatch):
    db = _session()
    admin, monthly, bag = _world(db)
    with pytest.raises(HTTPException) as excinfo:
        wa_admin.UpdateSettings(db, Fields={"templateSwitches": {"payment_receipt": True}}, Actor=admin)
    assert _code(excinfo) == "TEMPLATE_NOT_APPROVED"
    _approve(db)
    with pytest.raises(HTTPException) as excinfo:
        wa_admin.UpdateSettings(db, Fields={"templateSwitches": {"invoice_issued": True}}, Actor=admin)
    assert _code(excinfo) == "ONLINE_PAYMENTS_OFF"
    with pytest.raises(HTTPException) as excinfo:
        wa_admin.UpdateSettings(db, Fields={"enabled": True}, Actor=admin)
    assert _code(excinfo) == "TEST_NUMBERS_REQUIRED"
    with pytest.raises(HTTPException) as excinfo:
        wa_admin.UpdateSettings(db, Fields={"testNumbers": "12345"}, Actor=admin)
    assert _code(excinfo) == "TEST_NUMBER_INVALID"
    settings = wa_admin.UpdateSettings(db, Fields={"enabled": True, "testNumbers": "98111 11111", "templateSwitches": {"payment_receipt": True}}, Actor=admin)
    assert settings["enabled"] and settings["testMode"] and settings["testNumbers"] == [TEST_PHONE]
    assert settings["templateSwitches"]["payment_receipt"] is True and settings["templateSwitches"]["invoice_issued"] is False
    with pytest.raises(HTTPException) as excinfo:
        wa_admin.UpdateSettings(db, Fields={"testMode": False}, Actor=admin)
    assert _code(excinfo) == "NO_CONSENT_YET"
    monkeypatch.setattr(config, "WHATSAPP_ACCESS_TOKEN", "")
    with pytest.raises(HTTPException) as excinfo:
        wa_admin.UpdateSettings(db, Fields={"enabled": True}, Actor=admin)
    assert _code(excinfo) == "KEYS_MISSING"
    # No key ever leaves the server.
    text = json.dumps(wa_admin.SettingsPayload(db))
    assert APP_SECRET not in text and "EAAtoken" not in text and "verify-phrase" not in text


def test_templates_are_submitted_with_a_sample_pdf_and_synced(_wa):
    db = _session()
    admin, monthly, bag = _world(db)
    result = wa_admin.SubmitTemplates(db, Names=None, Actor=admin)
    # 10 payment + 9 learning templates (the 9 pm sheet one since 3 Dec); only the 3 with a PDF need a sample.
    assert len(_wa.created) == 18 and len(_wa.samples) == 4  # invoice, receipt, corrected receipt, promotion + invoice
    assert {row["status"] for row in result["results"]} == {"PENDING"}
    again = wa_admin.SubmitTemplates(db, Names=["invoice_issued"], Actor=admin)
    assert again["results"][0]["skipped"] is True and len(_wa.created) == 18
    outbox.GetSettings(db).template_switches_json = json.dumps({"payment_receipt": True})
    db.commit()
    _wa.remote = [
        {"id": "1", "name": "invoice_issued", "status": "APPROVED", "category": "UTILITY", "language": "en"},
        {"id": "2", "name": "payment_receipt", "status": "APPROVED", "category": "MARKETING", "language": "en"},
        {"id": "3", "name": "fee_overdue_final", "status": "REJECTED", "category": "UTILITY", "language": "en", "rejected_reason": "INVALID_FORMAT"},
        {"id": "4", "name": "someone_elses", "status": "APPROVED", "category": "UTILITY", "language": "en"},
    ]
    synced = wa_admin.SyncTemplates(db)
    by_name = {item["name"]: item for item in synced["templates"]}
    assert by_name["invoice_issued"]["status"] == "APPROVED"
    assert by_name["fee_overdue_final"]["reason"] == "INVALID_FORMAT"
    assert synced["turnedOff"] == ["payment_receipt"] and by_name["payment_receipt"]["switchedOn"] is False


def test_numbers_page_consent_and_problems():
    db, admin = _world_on(generate=False)
    s2 = db.get(Student, "s2")
    s2.mother_mobile = "12345"
    db.commit()
    page = wa_admin.NumbersPayload(db, Filters={})
    assert page["summary"]["ready"] == 2 and page["summary"]["noConsent"] == 1 and page["summary"]["unreadable"] == 1
    unreadable = wa_admin.NumbersPayload(db, Filters={"problem": "UNREADABLE"})["items"]
    assert [(row["studentCode"], row["slot"], row["raw"]) for row in unreadable] == [("MP-S2", "MOTHER", "12345")]
    no_consent = wa_admin.NumbersPayload(db, Filters={"problem": "NO_CONSENT"})["items"]
    assert wa_admin.SetConsent(db, NumberIds=[row["id"] for row in no_consent + unreadable], Consent=True, Actor=admin) == {"changed": 1}
    assert wa_admin.NumbersPayload(db, Filters={})["summary"]["ready"] == 3
    stopped = wa_admin.SetStopped(db, NumberId=no_consent[0]["id"], Stopped=True, Actor=admin)
    assert stopped["problem"] == "STOPPED"


def test_a_test_send_goes_only_to_a_test_phone(_wa):
    db, admin = _world_on(generate=False)
    with pytest.raises(HTTPException) as excinfo:
        wa_admin.SendTest(db, TemplateName="invoice_issued", To="98000 00000", Actor=admin)
    assert _code(excinfo) == "NOT_A_TEST_NUMBER"
    result = wa_admin.SendTest(db, TemplateName="invoice_issued", To=TEST_PHONE, Actor=admin)
    assert result["status"] == "SENT" and _wa.sent[0]["to"] == TEST_PHONE and _wa.uploads == ["MP-INV-0001227.pdf"]
    log = wa_admin.MessageLog(db, Filters={"category": "TESTS"})
    assert log["total"] == 1 and log["events"][0]["text"].startswith("Dear Parent") and log["events"][0]["category"] == "TESTS"
    assert log["counts"]["TESTS"] == 1 and log["counts"]["ALL"] == 0  # a test send is kept apart from real messages
    assert log["month"]["sent"] == 1


def test_retry_a_failed_message(_wa):
    db, admin = _world_on()
    _wa.fail = wa_client.WhatsAppError("Template paused", Code="132015")
    _send(db, NOON_IST)
    row = _messages(db)[0]
    assert row.status == "FAILED"
    _wa.fail = None
    wa_admin.RetryMessage(db, MessageId=row.id, Actor=admin)
    db.refresh(row)
    assert row.status == "QUEUED" and row.error_code is None and row.failed_at is None
    later = NOON_IST + timedelta(days=1)
    row.created_at = later - timedelta(minutes=5)
    row.next_attempt_at = later - timedelta(minutes=5)
    db.commit()
    assert sender.SendDue(db, Now=later) == 1


def test_the_routes(_wa):
    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    db, admin = _world_on(generate=False)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        client = TestClient(app)
        assert client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verify-phrase", "hub.challenge": "777"}).text == "777"
        assert client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "no", "hub.challenge": "777"}).status_code == 403
        body = json.dumps(_inbound("wamid.r", "919800000000", "hello")).encode()
        assert client.post("/api/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": _signed(body)}).status_code == 200
        assert client.post("/api/whatsapp/webhook", content=body).status_code == 401
        assert client.get("/api/admin/payments/whatsapp/settings").json()["enabled"] is True
        assert len(client.get("/api/admin/payments/whatsapp/templates").json()["templates"]) == 18  # the 2 retired fee reminders are not listed
        assert client.get("/api/admin/payments/whatsapp/messages", params={"category": "TESTS", "period": "all"}).json()["counts"]["ALL"] == 0
        assert client.get("/api/admin/payments/whatsapp/numbers").status_code == 200
        assert client.get("/api/admin/payments/whatsapp/students/s1").json()["numbers"][0]["slot"] == "FATHER"
        assert client.patch("/api/admin/payments/whatsapp/settings", json={"quietStart": "25:00"}).status_code == 422
    finally:
        app.dependency_overrides.clear()


# --- 30 Nov fixes: Meta's edge rule and its full error reason ------------------

@pytest.mark.parametrize("body,at_edge", [
    ("Updated balance due: ₹{{balance_due}}.", True),
    ("call us on {{centre_phone}}", True),
    ("{{student_name}} has paid. Thank you.", True),
    ("₹{{amount}} received for Aarav.", True),
    ("Balance due: ₹{{balance_due}}. Thank you.", False),
    ("Dear Parent, {{student_name}} is enrolled.", False),
    ("No fields at all.", False),
])
def test_a_field_at_either_end_is_caught_before_meta_refuses_it(body, at_edge):
    assert wa_templates.FieldAtEdge(body) is at_edge


def test_every_template_has_words_after_its_last_field():
    assert [item.name for item in wa_templates.ALL if wa_templates.FieldAtEdge(item.body)] == []


def test_meta_errors_show_metas_own_reason():
    assert wa_client.ErrorText({
        "message": "Invalid parameter", "code": 100, "error_subcode": 2388299,
        "error_user_title": "Leading or Trailing Params Not Allowed",
        "error_user_msg": "Variables can't be at the start or end of the template.",
    }) == "Leading or Trailing Params Not Allowed: Variables can't be at the start or end of the template. (subcode 2388299)"
    assert wa_client.ErrorText({"message": "(#131026) Message undeliverable", "error_data": {"details": "Message Undeliverable."}}) == "Message Undeliverable."
    assert wa_client.ErrorText({"message": "Invalid parameter"}) == "Invalid parameter"
