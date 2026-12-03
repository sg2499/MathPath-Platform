"""2026-12-03: the Message Log by event and kind with Send Again for many,
"Couldn't deliver" numbers, the 9 pm practice-not-submitted message, and
held-back monthly drafts (rules A, B and C). Meta is the FakeWhatsApp of
Release 1: no test reaches the internet."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.models import PaymentInvoice, PaymentInvoiceDraft, Student
from app.models.models import DPS, Assignment, Attempt, Lesson
from app.models.whatsapp import WhatsAppMessage, WhatsAppNumber
from app.services.payments import billing_service as bill
from app.services.payments import invoices_service as inv
from app.services.schema_migration import MessageEventKey
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import client as wa_client
from app.services.whatsapp import learning_events as learn
from app.services.whatsapp import outbox, sender
from app.services.whatsapp import templates as wa_templates
from tests.test_payments_phase2_invoices import _code, _req
from tests.test_payments_phase5_online import _razorpay  # noqa: F401 -- autouse: Razorpay faked
from tests.test_payments_r3_monthly_billing import _setup
from tests.test_whatsapp_release1 import _messages, _wa, _world_on  # noqa: F401 -- autouse fixture

INDIA_OFFSET = timedelta(hours=5, minutes=30)


def _ist(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=timezone.utc) - INDIA_OFFSET


# --- Message Log --------------------------------------------------------------------------

def test_the_log_is_one_row_per_event_in_sub_tabs():
    db, admin = _world_on(generate=False)
    s1 = db.get(Student, "s1")
    s1.father_whatsapp = "98222 33333"
    db.commit()
    from app.services.whatsapp import numbers as wa_numbers

    for row in wa_numbers.SyncStudentNumbers(db, s1):
        row.consent = True
    db.commit()
    params = wa_templates.Get("payment_receipt").examples
    rows = outbox.Enqueue(db, "payment_receipt", s1, params, "receipt:abc")
    outbox.Enqueue(db, "fee_overdue_final", s1, wa_templates.Get("fee_overdue_final").examples, "overdue:xyz")
    db.commit()
    assert len(rows) == 2 and {row.event_key for row in rows} == {"receipt:abc"}

    log = wa_admin.MessageLog(db, Filters={"period": "all"})
    assert log["total"] == 2 and log["counts"]["ALL"] == 2 and log["counts"]["DOCUMENTS"] == 1 and log["counts"]["REMINDERS"] == 1
    receipt = next(event for event in log["events"] if event["template"] == "payment_receipt")
    assert len(receipt["messages"]) == 2 and receipt["category"] == "DOCUMENTS" and receipt["status"] == "QUEUED"

    only = wa_admin.MessageLog(db, Filters={"period": "all", "category": "REMINDERS"})
    assert [event["template"] for event in only["events"]] == ["fee_overdue_final"]

    # One number fails: the event shows it, and the Failed chip counts the event once.
    rows[0].status = "FAILED"
    rows[0].error_code = wa_client.NOT_ON_WHATSAPP
    rows[0].failed_at = datetime.now(timezone.utc)
    db.commit()
    failed = wa_admin.MessageLog(db, Filters={"period": "all", "status": "FAILED"})
    assert failed["total"] == 1 and failed["events"][0]["status"] == "FAILED" and len(failed["events"][0]["messages"]) == 2
    assert failed["statusCounts"]["FAILED"] == 1
    assert next(m for m in failed["events"][0]["messages"] if m["status"] == "FAILED")["errorHelp"].startswith("WhatsApp could not deliver")


def test_period_filter_and_event_key_backfill():
    assert MessageEventKey("invoice:i1:+919800000000", "+919800000000") == "invoice:i1"
    assert MessageEventKey("test:receipt:r1:+919800000000", "+919800000000") == "test:receipt:r1"
    assert MessageEventKey("test-send:abc", "+919800000000") == "test-send:abc"
    start, end, label = wa_admin._Period("2026-11")
    assert label == "November 2026" and start == datetime(2026, 10, 31, 18, 30, tzinfo=timezone.utc) and end == datetime(2026, 11, 30, 18, 30, tzinfo=timezone.utc)
    assert wa_admin._Period("today")[2] == "Today" and wa_admin._Period("all")[:2] == (None, None)


def test_send_again_for_every_failed_message_in_one_go():
    db, admin = _world_on(generate=False)
    s1 = db.get(Student, "s1")
    now = datetime.now(timezone.utc)
    made = []
    for index in range(4):
        made += outbox.Enqueue(db, "payment_receipt", s1, wa_templates.Get("payment_receipt").examples, f"receipt:r{index}")
    db.commit()
    for row in made:
        row.status = "FAILED"
        row.failed_at = now
        row.error_code = "131049"
    made[1].error_code = wa_client.NOT_ON_WHATSAPP
    made[3].failed_at = now - timedelta(days=9)  # too old to send again
    db.commit()
    total = len(made)
    preview = wa_admin.RetryMessages(db, MessageIds=None, Filters={"period": "all"}, Preview=True, Actor=admin)
    assert preview == {"ready": total - 1, "skippedStopped": 0, "skippedOld": 1, "undeliverable": 1, "retried": 0}
    done = wa_admin.RetryMessages(db, MessageIds=None, Filters={"period": "all"}, Preview=False, Actor=admin)
    assert done["retried"] == total - 1
    statuses = sorted(row.status for row in _messages(db, "payment_receipt"))
    assert statuses == ["FAILED"] + ["QUEUED"] * (total - 1)
    # The queued time shown in the log is kept; the give-up clock restarts.
    again = db.get(WhatsAppMessage, made[0].id)
    assert json.loads(again.params_json)["_retried_at"] and again.error_code is None
    assert sender._ClockStart(again, now + timedelta(hours=1)) >= now - timedelta(seconds=5)
    with pytest.raises(HTTPException) as nothing:
        wa_admin.RetryMessages(db, MessageIds=[made[3].id], Filters=None, Preview=False, Actor=admin)
    assert _code(nothing) == "NOTHING_TO_RETRY"


def test_a_number_that_could_not_be_delivered_can_be_tried_again():
    db, admin = _world_on(generate=False)
    number = db.query(WhatsAppNumber).filter(WhatsAppNumber.student_id == "s1", WhatsAppNumber.e164.isnot(None)).first()
    number.on_whatsapp = "NO"
    number.last_error = "Message Undeliverable."
    db.commit()
    assert wa_admin.NumbersPayload(db, Filters={})["summary"]["notOnWhatsApp"] == 1
    row = wa_admin.RecheckNumber(db, NumberId=number.id, Actor=admin)
    assert row["problem"] is None and row["lastError"] is None


# --- 9 pm: practice not submitted today ------------------------------------------------------

TODAY_IST = date(2026, 12, 3)


def _scheduled(db, *, dps_number, day=TODAY_IST, source="ORIGINAL", student="s1", lesson=None):
    lesson = lesson or Lesson(level_id="lvl-im3", lesson_number=4, lesson_title="Lesson 4")
    if lesson.id is None:
        db.add(lesson)
        db.flush()
    dps = DPS(lesson_id=lesson.id, dps_number=dps_number, dps_title=f"Sheet {dps_number}")
    db.add(dps)
    db.flush()
    row = Assignment(assignment_type="PRACTICE", dps_id=dps.id, assigned_to_type="STUDENT", assigned_to_id=student, title="t",
                     start_time=_ist(day, 0), assignment_source=source, is_active=True)
    db.add(row)
    db.commit()
    return row, lesson


def _submit(db, assignment):
    db.add(Attempt(dps_id=assignment.dps_id, student_id=assignment.assigned_to_id, assignment_id=assignment.id, mode="PRACTICE", status="SUBMITTED",
                   started_at=_ist(TODAY_IST, 18), expires_at=_ist(TODAY_IST, 19), submitted_at=_ist(TODAY_IST, 18, 20), duration_seconds=600))
    db.commit()


def test_nine_pm_message_lists_the_sheets_not_submitted_today():
    db, admin = _world_on(generate=False)
    first, lesson = _scheduled(db, dps_number=2)
    _scheduled(db, dps_number=3, lesson=lesson)
    done, _ = _scheduled(db, dps_number=4, lesson=lesson)
    _submit(db, done)
    _scheduled(db, dps_number=5, lesson=lesson, day=TODAY_IST + timedelta(days=1))  # tomorrow's
    _scheduled(db, dps_number=1, lesson=lesson, source="MANUAL_RETRY")  # a re-attempt

    assert learn.MissedSheetsTimeReached(_ist(TODAY_IST, 20, 59)) is False
    assert learn.MissedSheetsTimeReached(_ist(TODAY_IST, 21, 0)) is True
    assert learn.MissedSheetsTimeReached(_ist(TODAY_IST, 23, 30)) is False

    queued = learn.QueueMissedSheets(db, Now=_ist(TODAY_IST, 21, 1))
    rows = _messages(db, "practice_sheet_not_submitted")
    assert queued == len(rows) >= 1
    params = json.loads(rows[0].params_json)
    assert params["sheets"] == "Lesson 4, DPS 2 and DPS 3" and params["level"] == "Intermediate Level 3"
    assert params["_send_by"] == _ist(TODAY_IST, 23, 30).isoformat()
    text = wa_templates.Render(wa_templates.Get("practice_sheet_not_submitted"), params)
    assert "today's Intermediate Level 3 practice: Lesson 4, DPS 2 and DPS 3." in text and "before 12 midnight tonight" in text
    # Once a night: a second run, a restart or a second worker sends nothing more.
    assert learn.QueueMissedSheets(db, Now=_ist(TODAY_IST, 21, 30)) == 0
    # After 23:30 nothing is queued.
    _scheduled(db, dps_number=6, lesson=lesson)
    assert learn.QueueMissedSheets(db, Now=_ist(TODAY_IST, 23, 31)) == 0


def test_nine_pm_message_goes_in_quiet_hours_and_never_after_the_cut_off(_wa):
    db, admin = _world_on(generate=False)
    settings = outbox.GetSettings(db)
    settings.quiet_start, settings.quiet_end = "21:00", "07:30"
    db.commit()
    _first, lesson = _scheduled(db, dps_number=2)
    learn.QueueMissedSheets(db, Now=_ist(TODAY_IST, 21, 1))
    rows = _messages(db, "practice_sheet_not_submitted")
    for row in rows:
        row.next_attempt_at = _ist(TODAY_IST, 21, 1)
    db.commit()
    assert sender.SendDue(db, Now=_ist(TODAY_IST, 21, 2)) == len(rows)  # quiet hours do not hold it

    # One that could not go before 23:30 is dropped, with the reason.
    _scheduled(db, dps_number=3, day=TODAY_IST + timedelta(days=1), lesson=lesson)
    learn.QueueMissedSheets(db, Now=_ist(TODAY_IST + timedelta(days=1), 21, 1))
    late = [row for row in _messages(db, "practice_sheet_not_submitted") if row.status == "QUEUED"]
    for row in late:
        row.next_attempt_at = _ist(TODAY_IST + timedelta(days=1), 21, 1)
    db.commit()
    assert sender.SendDue(db, Now=_ist(TODAY_IST + timedelta(days=1), 23, 45)) == 0
    assert {(row.status, row.error_code) for row in late} == {("FAILED", "TOO_LATE")}


# --- Held-back monthly drafts ----------------------------------------------------------------

def _month(db, admin, monthly, month, students=("s1", "s2"), year=2026):
    inv.GenerateInvoices(db, Request=_req([monthly], students=students, month=month, year=year, invoiceDate=f"{year}-{month:02d}-01"),
                         IdempotencyKey=f"gen-hold-{year}{month:02d}-{'-'.join(students)}", Actor=admin)
    return {row.student_id: row for row in db.query(PaymentInvoice).filter(PaymentInvoice.period_key == f"{year}-{month:02d}").all()}


def _paid(db, invoice):
    invoice.status = "PAID"
    invoice.paid_paise = invoice.amount_paise
    db.commit()


def _cancelled(db, invoice):
    invoice.status = "CANCELLED"
    db.commit()


def test_rule_a_two_unpaid_months_hold_the_third():
    db, admin, monthly, intl, bag = _setup()
    _month(db, admin, monthly, 9)
    october = _month(db, admin, monthly, 10)
    november = _month(db, admin, monthly, 11)
    _paid(db, october["s2"])
    _paid(db, november["s2"])
    reasons = bill.HoldReasons(db, ["s1", "s2"], "2026-12")
    assert reasons == {"s1": "October and November fees unpaid (₹2,200.00 due)"}


def test_rule_b_not_billed_last_month_and_rule_c_unpaid_after_a_gap():
    db, admin, monthly, intl, bag = _setup()
    _month(db, admin, monthly, 9)
    october = _month(db, admin, monthly, 10)
    _paid(db, october["s1"])
    _cancelled(db, october["s2"])
    november = _month(db, admin, monthly, 11, students=("s2",))  # s1 not billed for November
    assert set(november) == {"s2"}
    reasons = bill.HoldReasons(db, ["s1", "s2"], "2026-12")
    assert reasons["s1"] == "Not billed for November: check whether they still attend"
    assert reasons["s2"] == "November fee unpaid (₹1,100.00 due) and October not paid either (not billed or cancelled)"


def test_one_unpaid_month_and_new_students_are_not_held():
    db, admin, monthly, intl, bag = _setup()
    october = _month(db, admin, monthly, 10)
    _paid(db, october["s1"])
    _month(db, admin, monthly, 11)  # s1: only November unpaid; s2: Oct and Nov unpaid but no history before October
    reasons = bill.HoldReasons(db, ["s1", "s2"], "2026-12")
    assert "s1" not in reasons
    assert reasons["s2"].startswith("October and November fees unpaid")  # rule A needs no earlier history
    # A brand-new student (nothing billed before) is never held.
    assert bill.HoldReasons(db, ["s3"], "2026-12") == {}


def test_held_drafts_wait_apart_and_can_be_billed_anyway_or_dropped(monkeypatch):
    db, admin, monthly, intl, bag = _setup()
    _month(db, admin, monthly, 9)
    _month(db, admin, monthly, 10)
    november = _month(db, admin, monthly, 11)
    _paid(db, november["s2"])
    monkeypatch.setattr(inv, "TodayInIndia", lambda: date(2026, 12, 1))
    made = bill.EnsureMonthlyDrafts(db)
    assert made == 2
    drafts = {row.student_id: row for row in db.query(PaymentInvoiceDraft).filter(PaymentInvoiceDraft.period_key == "2026-12").all()}
    assert drafts["s1"].status == "HELD" and drafts["s1"].hold_reason.startswith("October and November fees unpaid")
    assert drafts["s2"].status == "DRAFT"
    month = bill.MonthBilling(db, "2026-12")
    assert month["counts"]["held"] == 1 and month["counts"]["waiting"] == 1 and month["counts"]["ready"] == 1
    assert next(row for row in month["drafts"] if row["studentId"] == "s1")["holdReason"].startswith("October")
    assert bill.HomeBilling(db)["held"] == 1
    assert bill.StudentBilling(db, "s1")["state"] == "HELD"

    # Release takes only the waiting draft.
    with pytest.raises(HTTPException) as not_waiting:
        bill.ReleaseDrafts(db, PeriodValue="2026-12", DraftIds=[drafts["s1"].id], IdempotencyKey="rel-hold-01", Actor=admin)
    assert _code(not_waiting) == "NOTHING_TO_RELEASE"

    after = bill.BillAnyway(db, DraftId=drafts["s1"].id, Actor=admin)
    assert next(row for row in after["drafts"] if row["studentId"] == "s1")["status"] == "DRAFT"
    with pytest.raises(HTTPException) as twice:
        bill.BillAnyway(db, DraftId=drafts["s1"].id, Actor=admin)
    assert _code(twice) == "DRAFT_NOT_HELD"


def test_a_held_draft_can_be_dropped_with_its_reason(monkeypatch):
    db, admin, monthly, intl, bag = _setup()
    _month(db, admin, monthly, 9)
    _month(db, admin, monthly, 10)
    _month(db, admin, monthly, 11)
    monkeypatch.setattr(inv, "TodayInIndia", lambda: date(2026, 12, 1))
    bill.EnsureMonthlyDrafts(db)
    held = db.query(PaymentInvoiceDraft).filter(PaymentInvoiceDraft.status == "HELD").first()
    month = bill.DropDraft(db, DraftId=held.id, Reason=f"Held: {held.hold_reason}", Actor=admin)
    assert next(row for row in month["drafts"] if row["draftId"] == held.id)["status"] == "DROPPED"


# --- The one-time 3 Dec step: tests deleted, December drafts cleared, December resent ----------

def test_the_december_cleanup_and_resend(monkeypatch, capsys):
    import importlib.util
    from pathlib import Path

    from tests.test_payments_phase3_receipts import _pay

    db, admin = _world_on(generate=False, test_mode=True, consent=("s1", "s2"))
    monthly = db.query(inv.FeeItem).filter(inv.FeeItem.billing_type == "MONTHLY").first()
    inv.GenerateInvoices(db, Request=_req([monthly.id], students=("s1", "s2"), month=12, year=2026, invoiceDate="2026-12-02"), IdempotencyKey="gen-dec-0001", Actor=admin)
    december = {row.student_id: row for row in db.query(PaymentInvoice).filter(PaymentInvoice.period_key == "2026-12").all()}
    # s2 paid while test mode was on: its receipt reached only the test phones.
    _pay(db, admin, student="s2", allocations=[(december["s2"].id, december["s2"].amount_paise, 0)], methods=[("UPI", december["s2"].amount_paise, "upi-dec-1")])
    db.add(PaymentInvoiceDraft(student_id="s1", billing_month=12, billing_year=2026, period_key="2026-12", status="DRAFT", source="AUTO"))
    db.commit()
    assert db.query(WhatsAppMessage).filter(WhatsAppMessage.test_mode.is_(True)).count() > 0
    settings = outbox.GetSettings(db)
    settings.test_mode = False
    db.commit()

    path = Path(__file__).resolve().parent.parent / "scripts" / "dec3_cleanup_and_resend.py"
    spec = importlib.util.spec_from_file_location("dec3", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    class _Keep:  # the script closes its session; the test keeps using it
        def __getattr__(self, name):
            return getattr(db, name)

        def close(self):
            pass

    monkeypatch.setattr(module, "SessionLocal", lambda: _Keep())
    monkeypatch.setattr("sys.argv", ["dec3", "--dry-run"])
    module.main()
    assert db.query(PaymentInvoiceDraft).count() == 1 and "Dry run" in capsys.readouterr().out
    monkeypatch.setattr("sys.argv", ["dec3"])
    module.main()
    assert db.query(WhatsAppMessage).filter(WhatsAppMessage.test_mode.is_(True)).count() == 0
    assert db.query(PaymentInvoiceDraft).count() == 0
    assert bill.EnsureBillingSettings(db).auto_from_period == "2027-01"
    real = _messages(db)
    assert {(row.template, row.student_id) for row in real} == {("invoice_issued", "s1"), ("payment_receipt", "s2")}
    assert all(not row.test_mode for row in real)
    # A second run sends nothing more.
    module.main()
    assert len(_messages(db)) == len(real)
