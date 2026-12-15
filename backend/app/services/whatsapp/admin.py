"""Admin > Payments > WhatsApp (2026-11-29, WhatsApp Release 1): settings,
templates (submit to Meta, sync their status), the message log with this
month's cost, parent numbers (consent, stop, numbers to fix), a test send,
and the WhatsApp section of a student's page.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, false, func, or_
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import User
from app.models.models import Student
from app.models.whatsapp import WhatsAppInbound, WhatsAppMessage, WhatsAppNumber, WhatsAppSettings, WhatsAppTemplateState
from app.services.payments.audit import WritePaymentAudit
from app.services.payments.money import FormatIndianRupees
from app.services.whatsapp import client as wa_client
from app.services.whatsapp import numbers as wa_numbers
from app.services.whatsapp import outbox
from app.services.whatsapp import templates as wa_templates
from app.services.whatsapp.sample_docs import SamplePdfFor
from app.services.whatsapp.sender import INDIA, QueueCounts, SendBy

logger = logging.getLogger(__name__)

WEBHOOK_URL = "https://mock.mathpath.in/api/whatsapp/webhook"
GST_BPS = 1800
CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _Iso(Value: datetime | None) -> str | None:
    if Value is None:
        return None
    return (Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)).isoformat()


def _MonthStart(Now: datetime | None = None) -> datetime:
    Local = (Now or datetime.now(timezone.utc)).astimezone(INDIA)
    return datetime(Local.year, Local.month, 1, tzinfo=INDIA).astimezone(timezone.utc)


def _States(Db: Session) -> dict[str, WhatsAppTemplateState]:
    return {Row.name: Row for Row in Db.query(WhatsAppTemplateState).all()}


def _OnlineLive(Db: Session) -> bool:
    from app.services.payments.online_service import OnlinePaymentsLive

    return OnlinePaymentsLive(Db)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def SettingsPayload(Db: Session) -> dict[str, Any]:
    Row = outbox.GetSettings(Db)
    Db.commit()
    Keys = wa_client.KeyStatus()
    return {
        "enabled": bool(Row.enabled),
        "testMode": bool(Row.test_mode),
        "testNumbers": outbox.TestNumbers(Row),
        "templateSwitches": {Item.name: outbox.TemplateSwitches(Row).get(Item.name, False) for Item in wa_templates.ALL},
        "quietStart": Row.quiet_start,
        "quietEnd": Row.quiet_end,
        "centrePhone": outbox.CentrePhone(Row),
        "mockBenchmarkPercent": Row.mock_benchmark_percent,
        "ratePerMessage": f"{Row.rate_milli_paise / 100000:.3f}",
        "marketingRatePerMessage": f"{Row.marketing_rate_milli_paise / 100000:.4f}",
        "dailyRecipientLimit": Row.daily_recipient_limit,
        "lastWebhookAt": _Iso(Row.last_webhook_at),
        "keys": Keys,
        "keysReady": wa_client.KeysReady(),
        "webhookReady": bool(Keys["appSecret"] and Keys["webhookVerifyToken"]),
        "webhookUrl": WEBHOOK_URL,
        "onlinePaymentsLive": _OnlineLive(Db),
        "queue": QueueCounts(Db),
        "updatedAt": _Iso(Row.updated_at),
    }


def _Shape(Row: WhatsAppSettings) -> dict[str, Any]:
    return {
        "enabled": bool(Row.enabled), "testMode": bool(Row.test_mode), "testNumbers": Row.test_numbers or "",
        "templateSwitches": outbox.TemplateSwitches(Row), "quietStart": Row.quiet_start, "quietEnd": Row.quiet_end,
        "centrePhone": Row.centre_phone, "dailyRecipientLimit": Row.daily_recipient_limit, "rateMilliPaise": Row.rate_milli_paise,
        "marketingRateMilliPaise": Row.marketing_rate_milli_paise, "mockBenchmarkPercent": Row.mock_benchmark_percent,
    }


def UpdateSettings(Db: Session, *, Fields: dict[str, Any], Actor: User | None) -> dict[str, Any]:
    Row = outbox.GetSettings(Db)
    Before = _Shape(Row)
    States = _States(Db)
    if "testNumbers" in Fields:
        Raw = Fields["testNumbers"]
        Parts = Raw if isinstance(Raw, list) else str(Raw or "").replace("\n", ",").split(",")
        Clean: list[str] = []
        for Part in Parts:
            if not str(Part or "").strip():
                continue
            E164 = wa_numbers.Normalise(str(Part))
            if not E164:
                api_error(422, "TEST_NUMBER_INVALID", f"{str(Part).strip()} is not a phone number we can read. Write it like 98123 45678 or +91 98123 45678.")
            if E164 not in Clean:
                Clean.append(E164)
        if len(Clean) > 5:
            api_error(422, "TOO_MANY_TEST_NUMBERS", "Keep to at most 5 test phones.")
        Row.test_numbers = ",".join(Clean)
    for Key, Column in (("quietStart", "quiet_start"), ("quietEnd", "quiet_end")):
        if Key in Fields:
            Value = str(Fields[Key] or "").strip()
            if not CLOCK.match(Value):
                api_error(422, "QUIET_HOURS_INVALID", "Quiet hours are 24-hour times like 21:30.")
            setattr(Row, Column, Value)
    if "centrePhone" in Fields:
        Value = re.sub(r"\s+", " ", str(Fields["centrePhone"] or "")).strip()
        if not wa_numbers.Normalise(Value):
            api_error(422, "CENTRE_PHONE_INVALID", "The centre phone must be a phone number parents can call.")
        Row.centre_phone = Value[:30]
    if "mockBenchmarkPercent" in Fields:
        # 2026-12-02 (Release 2): a mock scored below this sends mock_below_benchmark.
        try:
            Benchmark = int(Fields["mockBenchmarkPercent"])
        except (TypeError, ValueError):
            api_error(422, "BENCHMARK_INVALID", "The mock benchmark must be a whole number from 1 to 100.")
        if Benchmark < 1 or Benchmark > 100:
            api_error(422, "BENCHMARK_INVALID", "The mock benchmark must be a whole number from 1 to 100.")
        Row.mock_benchmark_percent = Benchmark
    if "dailyRecipientLimit" in Fields:
        try:
            Limit = int(Fields["dailyRecipientLimit"])
        except (TypeError, ValueError):
            api_error(422, "LIMIT_INVALID", "The daily limit must be a whole number.")
        if Limit < 1 or Limit > 100000:
            api_error(422, "LIMIT_INVALID", "The daily limit must be between 1 and 1,00,000.")
        Row.daily_recipient_limit = Limit
    if "ratePerMessage" in Fields:
        try:
            Rate = float(str(Fields["ratePerMessage"]).replace("₹", "").strip())
        except ValueError:
            api_error(422, "RATE_INVALID", "The price per message must be a number like 0.115.")
        if Rate < 0 or Rate > 10:
            api_error(422, "RATE_INVALID", "The price per message must be between ₹0 and ₹10.")
        Row.rate_milli_paise = int(round(Rate * 100000))
    if "marketingRatePerMessage" in Fields:
        try:
            Rate = float(str(Fields["marketingRatePerMessage"]).replace("₹", "").strip())
        except ValueError:
            api_error(422, "RATE_INVALID", "The Marketing price per message must be a number like 0.7846.")
        if Rate < 0 or Rate > 20:
            api_error(422, "RATE_INVALID", "The Marketing price per message must be between ₹0 and ₹20.")
        Row.marketing_rate_milli_paise = int(round(Rate * 100000))
    if "templateSwitches" in Fields:
        Switches = outbox.TemplateSwitches(Row)
        for Name, On in (Fields["templateSwitches"] or {}).items():
            if Name not in wa_templates.BY_NAME:
                api_error(422, "TEMPLATE_UNKNOWN", f"There is no template called {Name}.")
            if On and wa_templates.BY_NAME[Name].retired:
                api_error(409, "TEMPLATE_RETIRED", f"“{wa_templates.Get(Name).title}” is no longer used.")
            if On and not Switches.get(Name):
                State = States.get(Name)
                if not State or State.status != "APPROVED":
                    api_error(409, "TEMPLATE_NOT_APPROVED", f"“{wa_templates.Get(Name).title}” can be switched on once Meta has approved it.")
                if wa_templates.Get(Name).button and not _OnlineLive(Db):
                    api_error(409, "ONLINE_PAYMENTS_OFF", f"“{wa_templates.Get(Name).title}” has a Pay Online button: switch on online payments first.")
            Switches[Name] = bool(On)
        Row.template_switches_json = json.dumps(Switches, sort_keys=True)
    if "testMode" in Fields:
        TestMode = bool(Fields["testMode"])
        if not TestMode and Row.test_mode:
            Ready = Db.query(func.count(WhatsAppNumber.id)).filter(WhatsAppNumber.consent.is_(True), WhatsAppNumber.e164.isnot(None)).scalar() or 0
            if not Ready:
                api_error(409, "NO_CONSENT_YET", "No parent number has consent yet: tick consent on Numbers before sending to parents.")
        Row.test_mode = TestMode
    if "enabled" in Fields:
        Enabled = bool(Fields["enabled"])
        if Enabled and not wa_client.KeysReady():
            api_error(409, "KEYS_MISSING", "The WhatsApp keys are not on the server yet.")
        Row.enabled = Enabled
    if Row.test_mode and Row.enabled and not outbox.TestNumbers(Row):
        api_error(422, "TEST_NUMBERS_REQUIRED", "In test mode, add at least one test phone first.")
    Row.updated_by_user_id = Actor.id if Actor else None
    After = _Shape(Row)
    if After != Before:
        WritePaymentAudit(Db, EntityType="WHATSAPP_SETTINGS", EntityId="default", Action="UPDATE", Actor=Actor, Before=Before, After=After)
    Db.commit()
    return SettingsPayload(Db)


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

FIELD_LABELS = {
    "student_name": "Student's name",
    "student_id": "Student ID",
    "invoice_no": "Invoice number",
    "invoice_nos": "Invoice numbers",
    "invoice_items": "What the invoice is for",
    "invoice_date": "Invoice date",
    "amount": "Amount",
    "amount_due": "Amount due",
    "balance_due": "Balance due",
    "due_date": "Due date",
    "days_overdue": "Days overdue",
    "pay_by_date": "Pay-by date (a week from the reminder)",
    "payment_date": "Payment date",
    "payment_mode": "How it was paid",
    "receipt_no": "Receipt number",
    "receipt_date": "Receipt date",
    "attempt_time": "When the payment was tried",
    "payment_ref": "Payment reference",
    "centre_phone": "Centre phone",
    "sheets": "Today's sheets not submitted",
    "level": "Level",
}
EDITS_PER_30_DAYS = 10
EDIT_GAP = timedelta(hours=24)
EDITABLE_STATUSES = {"APPROVED", "REJECTED", "PAUSED", "NOT_SUBMITTED"}


def _Edits(State: WhatsAppTemplateState | None) -> list[datetime]:
    if State is None or not State.edits_json:
        return []
    try:
        return [datetime.fromisoformat(Value) for Value in json.loads(State.edits_json)]
    except (ValueError, TypeError):
        return []


def _EditAllowance(State: WhatsAppTemplateState | None, Now: datetime) -> dict[str, Any]:
    """Meta's limit on editing an approved template: once a day, 10 times
    in 30 days. A rejected or never-sent template can be changed freely."""
    Recent = [When for When in _Edits(State) if Now - When < timedelta(days=30)]
    Last = max(Recent) if Recent else None
    Limited = State is not None and State.status in ("APPROVED", "PAUSED") and bool(State.meta_id)
    NextAt = (Last + EDIT_GAP) if (Limited and Last and Now - Last < EDIT_GAP) else None
    if Limited and len(Recent) >= EDITS_PER_30_DAYS:
        NextAt = max(NextAt or Now, min(Recent) + timedelta(days=30))
    Status = State.status if State else "NOT_SUBMITTED"
    return {
        "editable": Status in EDITABLE_STATUSES and NextAt is None,
        "limited": Limited,
        "editsUsed": len(Recent),
        "editsAllowed": EDITS_PER_30_DAYS,
        "nextEditAt": _Iso(NextAt),
    }


def _TemplateRow(Item: wa_templates.Template, State: WhatsAppTemplateState | None, Switches: dict[str, bool], Counts: dict[str, int], Now: datetime) -> dict[str, Any]:
    Base = wa_templates.BY_NAME.get(Item.name)
    Allowed = list(Base.Fields()) if Base is not None else None
    if Base is not None:
        # Every detail the platform fills in for this message, even ones the
        # current wording leaves out.
        for Name in Base.examples:
            if Name not in Allowed:
                Allowed.append(Name)
    Examples = dict(Item.examples)
    if Base is not None:
        Examples.update({Name: Value for Name, Value in Base.examples.items() if Name not in Examples})
    return {
        "name": Item.name,
        "title": Item.title,
        "group": Item.group,
        "when": Item.when,
        "custom": Item.custom,
        "body": Item.body,
        "originalBody": Base.body if Base is not None else None,
        "edited": bool(Base is not None and (Item.body != Base.body or Item.footer != Base.footer or Item.button != Base.button)),
        "preview": wa_templates.Render(Item, Examples),
        "footer": Item.footer,
        "document": Item.document_label if Item.document else None,
        "button": Item.button,
        "quietHoursExempt": Item.quiet_hours_exempt,
        "holdMinutes": Item.hold_minutes,
        "fields": [{"name": Name, "label": FIELD_LABELS.get(Name, Name.replace("_", " ").capitalize()), "example": Examples.get(Name, ""),
                    "auto": Base is not None or Name in wa_templates.AUTO_FIELDS} for Name in (Allowed if Allowed is not None else Item.Fields())],
        "allowedFields": Allowed,
        "status": State.status if State else "NOT_SUBMITTED",
        "category": (State.category if State and State.category else Item.category),
        "reason": State.reason if State else None,
        "submittedAt": _Iso(State.submitted_at) if State else None,
        "syncedAt": _Iso(State.synced_at) if State else None,
        "switchedOn": bool(Switches.get(Item.name, False)) if not Item.custom else False,
        "sentThisMonth": int(Counts.get(Item.name, 0)),
        **_EditAllowance(State, Now),
    }


def TemplatesPayload(Db: Session) -> dict[str, Any]:
    Row = outbox.GetSettings(Db)
    Db.commit()
    States = _States(Db)
    Switches = outbox.TemplateSwitches(Row)
    Since = _MonthStart()
    Counts = dict(
        Db.query(WhatsAppMessage.template, func.count(WhatsAppMessage.id))
        .filter(WhatsAppMessage.sent_at >= Since)
        .group_by(WhatsAppMessage.template)
        .all()
    )
    Now = datetime.now(timezone.utc)
    # 2026-12-09: retired templates (the old fee reminders) are not listed.
    Items = [_TemplateRow(Item, States.get(Item.name), Switches, Counts, Now) for Item in wa_templates.EffectiveAll(Db) if not Item.retired]
    return {
        "templates": [Item for Item in Items if not Item["custom"]],
        "custom": [Item for Item in Items if Item["custom"]],
        "autoFields": [{"name": Name, "label": FIELD_LABELS.get(Name, Name), "example": Example} for Name, Example in wa_templates.AUTO_FIELDS.items()],
        "ratePerMessage": f"{Row.rate_milli_paise / 100000:.3f}",
        "marketingRatePerMessage": f"{Row.marketing_rate_milli_paise / 100000:.4f}",
    }


def SubmitTemplates(Db: Session, *, Names: list[str] | None, Actor: User | None, Client: wa_client.Client | None = None) -> dict[str, Any]:
    if not wa_client.KeysReady() or (Client is None and not wa_client.config.WHATSAPP_APP_ID):
        api_error(409, "KEYS_MISSING", "The WhatsApp keys are not on the server yet.")
    Client = Client or wa_client.GetClient()
    States = _States(Db)
    Wanted = Names or [Item.name for Item in wa_templates.EffectiveAll(Db) if not Item.retired]
    Results = []
    Now = datetime.now(timezone.utc)
    for Name in Wanted:
        Item = wa_templates.Effective(Db, Name)
        if Item is None:
            api_error(422, "TEMPLATE_UNKNOWN", f"There is no template called {Name}.")
        State = States.get(Name) or WhatsAppTemplateState(name=Name, status="NOT_SUBMITTED")
        if State.status == "REJECTED" and State.meta_id:
            # A rejected template already on Meta is changed with Edit Wording, not sent again.
            Results.append({"name": Name, "status": State.status, "skipped": True})
            continue
        if State.status in ("APPROVED", "PENDING", "IN_APPEAL", "PAUSED", "DISABLED"):
            Results.append({"name": Name, "status": State.status, "skipped": True})
            continue
        try:
            Handle = None
            if Item.document:
                Handle = Client.UploadSampleForTemplate(SamplePdfFor(Db, Item.document, Item.examples)[0], f"{Name}-sample.pdf", "application/pdf")
            Answer = Client.CreateTemplate(wa_templates.MetaDefinition(Item, DocumentHandle=Handle))
            State.meta_id = str(Answer.get("id") or "")[:60] or None
            State.status = str(Answer.get("status") or "PENDING").upper()[:20]
            State.category = str(Answer.get("category") or Item.category).upper()[:20]
            State.reason = None
            State.submitted_at = Now
            State.synced_at = Now
            Results.append({"name": Name, "status": State.status})
        except wa_client.WhatsAppError as Exc:
            State.status = "NOT_SUBMITTED" if State.status == "NOT_SUBMITTED" else State.status
            State.reason = f"Meta refused it: {Exc}"[:1000]
            Results.append({"name": Name, "status": State.status, "error": str(Exc)})
        Db.add(State)
        Db.flush()
    WritePaymentAudit(Db, EntityType="WHATSAPP_TEMPLATES", EntityId="submit", Action="SUBMIT", Actor=Actor, After={"results": Results})
    Db.commit()
    return {"results": Results, **TemplatesPayload(Db)}


def _TakeRemoteWording(State: WhatsAppTemplateState, Remote: dict) -> None:
    """If the wording on Meta differs from the platform's (someone edited it
    in WhatsApp Manager), the platform takes Meta's, so the fields it sends
    always match. A built-in template only takes it when every field in it
    is one the platform can fill in."""
    Components = Remote.get("components") or []
    Body = next((str(Part.get("text") or "") for Part in Components if str(Part.get("type") or "").upper() == "BODY"), None)
    if not Body:
        return
    Footer = next((str(Part.get("text") or "") for Part in Components if str(Part.get("type") or "").upper() == "FOOTER"), "")
    Buttons = next((Part.get("buttons") or [] for Part in Components if str(Part.get("type") or "").upper() == "BUTTONS"), [])
    Button = str((Buttons[0] or {}).get("text") or "") if Buttons else ""
    Base = wa_templates.BY_NAME.get(State.name)
    if Base is not None:
        if not set(wa_templates.BodyFields(Body)) <= (set(Base.Fields()) | set(Base.examples)):
            return
        State.body = None if Body == Base.body else Body
        State.footer = None if Footer == Base.footer else Footer
        State.button_text = None if (not Base.button or not Button or Button == Base.button) else Button[:25]
    elif State.custom:
        State.body = Body
        State.footer = Footer


def SyncTemplates(Db: Session, *, Client: wa_client.Client | None = None) -> dict[str, Any]:
    if not wa_client.KeysReady():
        api_error(409, "KEYS_MISSING", "The WhatsApp keys are not on the server yet.")
    Client = Client or wa_client.GetClient()
    try:
        Remote = Client.ListTemplates()
    except wa_client.WhatsAppError as Exc:
        api_error(502, "META_UNREACHABLE", f"Meta did not answer: {Exc}")
    States = _States(Db)
    Now = datetime.now(timezone.utc)
    Switches = outbox.TemplateSwitches(outbox.GetSettings(Db))
    TurnedOff: list[str] = []
    for Item in Remote:
        Name = str(Item.get("name") or "")
        Known = Name in wa_templates.BY_NAME or (Name in States and States[Name].custom)
        if not Known or str(Item.get("language") or "") != wa_templates.LANGUAGE:
            continue
        State = States.get(Name) or WhatsAppTemplateState(name=Name)
        State.meta_id = str(Item.get("id") or State.meta_id or "")[:60] or None
        State.status = str(Item.get("status") or "PENDING").upper()[:20]
        State.category = str(Item.get("category") or "").upper()[:20] or None
        Reason = str(Item.get("rejected_reason") or "")
        State.reason = None if Reason.upper() in ("", "NONE") else Reason[:1000]
        State.synced_at = Now
        _TakeRemoteWording(State, Item)
        Db.add(State)
        if State.category == "MARKETING" and Switches.get(Name):
            TurnedOff.append(Name)
    # Meta can move a template to Marketing (dearer, and parents can opt out):
    # such a template is switched off until someone looks at it.
    if TurnedOff:
        Row = outbox.GetSettings(Db)
        for Name in TurnedOff:
            Switches[Name] = False
        Row.template_switches_json = json.dumps(Switches, sort_keys=True)
    Db.commit()
    TurnedOn = AutoSwitchOn(Db)
    Db.commit()
    return {"turnedOff": TurnedOff, "turnedOn": TurnedOn, **TemplatesPayload(Db)}


def AutoSwitchOn(Db: Session) -> list[str]:
    """2026-12-15: a template in AUTO_SWITCH_ON goes on by itself once Meta
    approves it (Utility, and online payments live for one with a Pay Online
    button), unless an admin has already set its switch either way. Run on
    every sync and on Meta's status webhook. Does not commit."""
    Row = outbox.GetSettings(Db)
    Switches = outbox.TemplateSwitches(Row)
    States = _States(Db)
    TurnedOn = [
        Name for Name in wa_templates.AUTO_SWITCH_ON
        if Name not in Switches and Name in States and States[Name].status == "APPROVED" and (States[Name].category or "UTILITY") != "MARKETING"
        and not (wa_templates.Get(Name).button and not _OnlineLive(Db))
    ]
    if TurnedOn:
        for Name in TurnedOn:
            Switches[Name] = True
        Row.template_switches_json = json.dumps(Switches, sort_keys=True)
        logger.info("WhatsApp: switched on %s after Meta approved it", ", ".join(TurnedOn))
    return TurnedOn


def SyncPendingTemplates(Db: Session) -> bool:
    """2026-12-03: asks Meta about templates still under review (run every 30
    minutes by the sender loop), so an approval shows without anyone
    pressing Check With Meta, even if Meta's status webhook never comes.
    Returns True when it asked."""
    if not wa_client.KeysReady():
        return False
    Waiting = Db.query(WhatsAppTemplateState.name).filter(WhatsAppTemplateState.status.in_(("PENDING", "IN_APPEAL"))).first()
    Db.commit()
    if Waiting is None:
        return False
    SyncTemplates(Db)
    return True


# ---------------------------------------------------------------------------
# The log and this month's cost
# ---------------------------------------------------------------------------

def _StudentNames(Db: Session, Ids: set[str]) -> dict[str, tuple[str, str]]:
    Ids = {Id for Id in Ids if Id}
    if not Ids:
        return {}
    Rows = Db.query(Student.id, Student.student_code, User.full_name).join(User, Student.user_id == User.id).filter(Student.id.in_(Ids)).all()
    return {Id: (Code or "", Name or "") for Id, Code, Name in Rows}


def _MessageRow(Row: WhatsAppMessage, Names: dict[str, tuple[str, str]], Templates: dict[str, wa_templates.Template] | None = None) -> dict[str, Any]:
    Template = (Templates or {}).get(Row.template) or wa_templates.BY_NAME.get(Row.template)
    Params = json.loads(Row.params_json or "{}")
    Code, Name = Names.get(Row.student_id or "", ("", ""))
    return {
        "id": Row.id,
        "template": Row.template,
        "templateTitle": Template.title if Template else Row.template,
        "studentId": Row.student_id,
        "studentCode": Code,
        "studentName": Name,
        "to": Row.to_e164,
        "status": Row.status,
        "testMode": bool(Row.test_mode),
        "attempts": Row.attempts,
        "errorCode": Row.error_code,
        "errorText": Row.error_text,
        "errorHelp": UNDELIVERABLE_HELP if Row.error_code == wa_client.NOT_ON_WHATSAPP else None,
        "text": wa_templates.Render(Template, Params) if Template else "",
        "document": Template.document_label if Template and Template.document else None,
        "createdAt": _Iso(Row.created_at),
        "nextAttemptAt": _Iso(Row.next_attempt_at) if Row.status == "QUEUED" else None,
        "sentAt": _Iso(Row.sent_at),
        "deliveredAt": _Iso(Row.delivered_at),
        "readAt": _Iso(Row.read_at),
        "failedAt": _Iso(Row.failed_at),
    }


# 2026-12-03 (Shailesh: "we need to have sub tabs ... so that we can select
# different categories and then see the logs for those message groups only").
# The log is grouped by event (one invoice, one receipt ...): one row with
# every parent number's ticks under it, in sub-tabs by kind. Test sends, demo
# students and test-mode messages are kept apart under Tests.
DOCUMENT_TEMPLATES = ("invoice_issued", "payment_receipt", "receipt_corrected", "invoice_cancelled", "receipt_cancelled")
REMINDER_TEMPLATES = ("fee_due_reminder", "fee_overdue_first", "fee_overdue_second", "fee_overdue_final", "online_payment_failed")
CATEGORIES = ("ALL", "DOCUMENTS", "REMINDERS", "LEARNING", "BY_HAND", "TESTS")
STATUSES = ("QUEUED", "SENDING", "SENT", "DELIVERED", "READ", "FAILED", "SKIPPED")
RETRY_WITHIN = timedelta(days=7)
# Meta's 131026: plain words for the office.
UNDELIVERABLE_HELP = "WhatsApp could not deliver to this number: it may not be on WhatsApp, or the parent needs to update WhatsApp and accept its latest terms. Ask them by call or SMS, then send again."


def _LearningTemplates() -> tuple[str, ...]:
    return tuple(Item.name for Item in wa_templates.ALL if Item.group == "LEARNING")


def CategoryOf(Template: str, TestMode: bool) -> str:
    if TestMode:
        return "TESTS"
    if Template in DOCUMENT_TEMPLATES:
        return "DOCUMENTS"
    if Template in REMINDER_TEMPLATES:
        return "REMINDERS"
    if Template in _LearningTemplates():
        return "LEARNING"
    return "BY_HAND" if Template not in wa_templates.BY_NAME else "DOCUMENTS"


def _CategoryFilter(Category: str):
    Builtins = tuple(wa_templates.BY_NAME)
    if Category == "TESTS":
        return WhatsAppMessage.test_mode.is_(True)
    Real = WhatsAppMessage.test_mode.is_(False)
    if Category == "DOCUMENTS":
        return and_(Real, WhatsAppMessage.template.in_(DOCUMENT_TEMPLATES))
    if Category == "REMINDERS":
        return and_(Real, WhatsAppMessage.template.in_(REMINDER_TEMPLATES))
    if Category == "LEARNING":
        return and_(Real, WhatsAppMessage.template.in_(_LearningTemplates()))
    if Category == "BY_HAND":
        return and_(Real, WhatsAppMessage.template.notin_(Builtins))
    return Real


def _Period(Value: Any, Now: datetime | None = None) -> tuple[datetime | None, datetime | None, str]:
    """(from, to, label) in UTC for today | 7d | month | YYYY-MM | all."""
    Now = Now or datetime.now(timezone.utc)
    Local = Now.astimezone(INDIA)
    Text = str(Value or "month").strip().lower()
    if Text == "all":
        return None, None, "All time"
    if Text == "today":
        Start = datetime(Local.year, Local.month, Local.day, tzinfo=INDIA)
        return Start.astimezone(timezone.utc), None, "Today"
    if Text == "7d":
        Start = datetime(Local.year, Local.month, Local.day, tzinfo=INDIA) - timedelta(days=6)
        return Start.astimezone(timezone.utc), None, "Last 7 days"
    Match = re.fullmatch(r"(\d{4})-(\d{2})", Text)
    if Match and 1 <= int(Match.group(2)) <= 12:
        Year, Month = int(Match.group(1)), int(Match.group(2))
    else:
        Year, Month = Local.year, Local.month
    Start = datetime(Year, Month, 1, tzinfo=INDIA)
    End = datetime(Year + (Month == 12), Month % 12 + 1, 1, tzinfo=INDIA)
    return Start.astimezone(timezone.utc), End.astimezone(timezone.utc), Start.strftime("%B %Y")


def _EventKeyColumn():
    return func.coalesce(WhatsAppMessage.event_key, WhatsAppMessage.dedupe_key)


def _BaseQuery(Db: Session, Filters: dict[str, Any], *, Category: str | None = None):
    """Messages for the period, kind, student, template and search (not status)."""
    Query = Db.query(WhatsAppMessage)
    Start, End, _Label = _Period(Filters.get("period"))
    if Start is not None:
        Query = Query.filter(WhatsAppMessage.created_at >= Start)
    if End is not None:
        Query = Query.filter(WhatsAppMessage.created_at < End)
    if Category:
        Query = Query.filter(_CategoryFilter(Category))
    if Filters.get("template"):
        Query = Query.filter(WhatsAppMessage.template == str(Filters["template"]))
    if Filters.get("studentId"):
        Query = Query.filter(WhatsAppMessage.student_id == str(Filters["studentId"]))
    Search = str(Filters.get("q") or "").strip()
    if Search:
        Like = f"%{Search}%"
        Ids = [Id for (Id,) in Db.query(Student.id).join(User, Student.user_id == User.id).filter(or_(Student.student_code.ilike(Like), User.full_name.ilike(Like))).limit(200).all()]
        # Phone digits only when the search looks like a phone number, so a
        # student code (MP-ST-0144) never matches another family's number.
        Digits = re.sub(r"\D", "", Search)
        LooksLikePhone = len(Digits) >= 4 and not re.search(r"[A-Za-z]", Search)
        Query = Query.filter(or_(WhatsAppMessage.student_id.in_(Ids or ["-"]), WhatsAppMessage.to_e164.like(f"%{Digits}%") if LooksLikePhone else false()))
    return Query


def _Category(Filters: dict[str, Any]) -> str:
    Value = str(Filters.get("category") or "ALL").upper()
    return Value if Value in CATEGORIES else "ALL"


def _Status(Filters: dict[str, Any]) -> str | None:
    Value = str(Filters.get("status") or "").upper()
    return Value if Value in STATUSES else None


def MonthCost(Db: Session) -> dict[str, Any]:
    Row = outbox.GetSettings(Db)
    Since = _MonthStart()
    Marketing = {Name for (Name,) in Db.query(WhatsAppTemplateState.name).filter(WhatsAppTemplateState.category == "MARKETING").all()}
    Rows = (
        Db.query(WhatsAppMessage.template, WhatsAppMessage.test_mode, func.count(WhatsAppMessage.id))
        .filter(WhatsAppMessage.delivered_at >= Since)
        .group_by(WhatsAppMessage.template, WhatsAppMessage.test_mode)
        .all()
    )
    Delivered = sum(int(Count) for _, _, Count in Rows)
    ByCategory: dict[str, float] = {}
    Paise = 0.0
    for Template, TestMode, Count in Rows:
        Each = (Row.marketing_rate_milli_paise if Template in Marketing else Row.rate_milli_paise) / 1000
        Paise += Each * int(Count)
        Key = CategoryOf(Template, bool(TestMode))
        ByCategory[Key] = ByCategory.get(Key, 0.0) + Each * int(Count)
    Sent = Db.query(func.count(WhatsAppMessage.id)).filter(WhatsAppMessage.sent_at >= Since).scalar() or 0
    Read = Db.query(func.count(WhatsAppMessage.id)).filter(WhatsAppMessage.read_at >= Since).scalar() or 0
    Failed = Db.query(func.count(WhatsAppMessage.id)).filter(WhatsAppMessage.failed_at >= Since).scalar() or 0
    # Meta charges for each delivered template message (Marketing ones at the
    # Marketing price); 18% GST on top.
    Gst = (10000 + GST_BPS) / 10000
    return {
        "monthLabel": datetime.now(INDIA).strftime("%B %Y"),
        "sent": int(Sent), "delivered": int(Delivered), "read": int(Read), "failed": int(Failed),
        "estimatedCost": f"{Paise * Gst / 100:,.2f}",
        "costByCategory": {Key: f"{Value * Gst / 100:,.2f}" for Key, Value in ByCategory.items()},
        "ratePerMessage": f"{Row.rate_milli_paise / 100000:.3f}",
    }


def _EventRow(Rows: list[WhatsAppMessage], Names: dict[str, tuple[str, str]], Templates: dict[str, wa_templates.Template]) -> dict[str, Any]:
    Rows = sorted(Rows, key=lambda Item: (_Aware(Item.created_at) or datetime.min.replace(tzinfo=timezone.utc), Item.to_e164))
    First = Rows[0]
    Messages = [_MessageRow(Row, Names, Templates) for Row in Rows]
    Statuses = {Row.status for Row in Rows}
    # The event's headline status: anything failed first, then waiting, then
    # the best tick of the rest (2026-12-03: one parent having read it is
    # what matters; each number's own ticks show underneath).
    Order = ["FAILED", "QUEUED", "SENDING", "READ", "DELIVERED", "SENT", "SKIPPED"]
    Headline = next(Status for Status in Order if Status in Statuses) if Statuses <= set(Order) else First.status
    # When it went (or, waiting, when it will go): invoices and receipts
    # wait a few minutes after they are made.
    Sent = sorted(At for At in (_Aware(Row.sent_at) for Row in Rows) if At is not None)
    Waiting = sorted(At for At in (_Aware(Row.next_attempt_at) for Row in Rows if Row.status == "QUEUED") if At is not None)
    return {
        "eventKey": First.event_key or First.dedupe_key,
        "template": First.template,
        "templateTitle": Messages[0]["templateTitle"],
        "category": CategoryOf(First.template, bool(First.test_mode)),
        "studentId": First.student_id,
        "studentCode": Messages[0]["studentCode"],
        "studentName": Messages[0]["studentName"],
        "testMode": bool(First.test_mode),
        "status": Headline,
        "createdAt": _Iso(First.created_at),
        "sentAt": _Iso(Sent[0]) if Sent else None,
        "goesAt": _Iso(Waiting[0]) if Waiting and not Sent else None,
        "text": Messages[0]["text"],
        "document": Messages[0]["document"],
        "messages": Messages,
    }


def _Aware(Value: datetime | None) -> datetime | None:
    if Value is None:
        return None
    return Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)


def MessageLog(Db: Session, *, Filters: dict[str, Any], Page: int = 1, PageSize: int = 25) -> dict[str, Any]:
    Category = _Category(Filters)
    Status = _Status(Filters)
    _Start, _End, PeriodLabel = _Period(Filters.get("period"))
    EventKey = _EventKeyColumn()

    # Counts for the sub-tabs (events in the period), before kind and status.
    Counts = {Key: 0 for Key in CATEGORIES}
    for Template, TestMode, Count in (
        _BaseQuery(Db, Filters).with_entities(WhatsAppMessage.template, WhatsAppMessage.test_mode, func.count(func.distinct(EventKey)))
        .group_by(WhatsAppMessage.template, WhatsAppMessage.test_mode).all()
    ):
        Key = CategoryOf(Template, bool(TestMode))
        Counts[Key] += int(Count)
        if Key != "TESTS":
            Counts["ALL"] += int(Count)
    # Counts for the status chips (events with at least one message so).
    StatusCounts = {Key: 0 for Key in STATUSES}
    for Value, Count in _BaseQuery(Db, Filters, Category=Category).with_entities(WhatsAppMessage.status, func.count(func.distinct(EventKey))).group_by(WhatsAppMessage.status).all():
        if Value in StatusCounts:
            StatusCounts[Value] = int(Count)

    Matching = _BaseQuery(Db, Filters, Category=Category)
    if Status:
        Matching = Matching.filter(WhatsAppMessage.status.in_(("SENDING", "QUEUED") if Status == "QUEUED" else (Status,)))
    Grouped = Matching.with_entities(EventKey.label("event"), func.min(WhatsAppMessage.created_at).label("at")).group_by(EventKey)
    Total = Grouped.order_by(None).count()
    Page = max(1, int(Page or 1))
    PageSize = min(100, max(1, int(PageSize or 25)))
    Keys = [Key for Key, _At in Grouped.order_by(func.min(WhatsAppMessage.created_at).desc(), EventKey.desc()).offset((Page - 1) * PageSize).limit(PageSize).all()]
    Rows = _BaseQuery(Db, Filters, Category=Category).filter(EventKey.in_(Keys)).all() if Keys else []
    ByKey: dict[str, list[WhatsAppMessage]] = {}
    for Row in Rows:
        ByKey.setdefault(Row.event_key or Row.dedupe_key, []).append(Row)
    Names = _StudentNames(Db, {Row.student_id for Row in Rows})
    Templates = {Item.name: Item for Item in wa_templates.EffectiveAll(Db)}
    Events = [_EventRow(ByKey[Key], Names, Templates) for Key in Keys if Key in ByKey]
    return {
        "events": Events,
        "total": Total,
        "page": Page,
        "pageSize": PageSize,
        "category": Category,
        "status": Status,
        "periodLabel": PeriodLabel,
        "counts": {**Counts, "REPLIES": _RepliesQuery(Db, Filters).count()},
        "statusCounts": StatusCounts,
        "month": MonthCost(Db),
    }


# ---------------------------------------------------------------------------
# 2026-12-09: parents' replies, and taking a waiting message off
# ---------------------------------------------------------------------------

def _RepliesQuery(Db: Session, Filters: dict[str, Any]):
    Start, End, _Label = _Period(Filters.get("period"))
    Query = Db.query(WhatsAppInbound)
    if Start is not None:
        Query = Query.filter(WhatsAppInbound.received_at >= Start)
    if End is not None:
        Query = Query.filter(WhatsAppInbound.received_at < End)
    if Filters.get("studentId"):
        Query = Query.filter(WhatsAppInbound.student_id == Filters["studentId"])
    Search = str(Filters.get("q") or "").strip()
    if Search:
        Digits = re.sub(r"\D", "", Search)
        Students = Db.query(Student.id).join(User, Student.user_id == User.id).filter(or_(User.full_name.ilike(f"%{Search}%"), Student.student_code.ilike(f"%{Search}%")))
        Conditions = [WhatsAppInbound.student_id.in_(Students), WhatsAppInbound.text.ilike(f"%{Search}%")]
        if len(Digits) >= 4 and not re.search(r"[A-Za-z]", Search):
            Conditions.append(WhatsAppInbound.from_e164.like(f"%{Digits}%"))
        Query = Query.filter(or_(*Conditions))
    return Query


def Replies(Db: Session, *, Filters: dict[str, Any], Page: int = 1, PageSize: int = 25) -> dict[str, Any]:
    """What parents wrote to the MathPath number (an "already paid", a
    question), newest first, with the student their number belongs to."""
    _Start, _End, PeriodLabel = _Period(Filters.get("period"))
    Query = _RepliesQuery(Db, Filters)
    Total = Query.count()
    Page = max(1, int(Page or 1))
    PageSize = min(100, max(1, int(PageSize or 25)))
    Rows = Query.order_by(WhatsAppInbound.received_at.desc()).offset((Page - 1) * PageSize).limit(PageSize).all()
    Names = _StudentNames(Db, {Row.student_id for Row in Rows})
    return {
        "replies": [{
            "id": Row.id, "from": Row.from_e164, "studentId": Row.student_id,
            "studentCode": Names.get(Row.student_id, ("", ""))[0] or None, "studentName": Names.get(Row.student_id, ("", ""))[1] or None,
            "kind": Row.kind, "text": Row.text or ("(a picture, voice note or file)" if Row.kind != "text" else ""),
            "autoReplied": bool(Row.auto_replied), "receivedAt": _Iso(Row.received_at),
        } for Row in Rows],
        "total": Total, "page": Page, "pageSize": PageSize, "periodLabel": PeriodLabel,
    }


def WithdrawWaiting(Db: Session, *, EventKey: str, Reason: str | None, Actor: User | None) -> dict[str, Any]:
    """Don't Send: takes a message that has not gone yet off the queue, for
    every number of that event (a family known to have paid)."""
    Key = str(EventKey or "").strip()
    Rows = Db.query(WhatsAppMessage).filter(WhatsAppMessage.event_key == Key).all() if Key else []
    Waiting = [Row for Row in Rows if Row.status == "QUEUED" and Row.sent_at is None]
    if not Waiting:
        api_error(409, "NOTHING_WAITING", "This message has already gone, or was taken off. Refresh the list.")
    Names = _StudentNames(Db, {Waiting[0].student_id})
    Template = wa_templates.BY_NAME.get(Waiting[0].template)
    Why = " ".join(str(Reason or "").split())[:300] or "Not to be sent"
    for Row in Waiting:
        # Kept (as "Not sent") so the reminder job never puts it back.
        Row.status = "SKIPPED"
        Row.next_attempt_at = None
        Row.error_text = f"Not sent: {Why}"[:1000]
    WritePaymentAudit(Db, EntityType="WHATSAPP_MESSAGE", EntityId=Key[:100], Action="WITHDRAW", Actor=Actor, Reason=Why,
                      After={"template": Template.title if Template else Waiting[0].template, "student": Names.get(Waiting[0].student_id, ("", ""))[0], "numbers": len(Waiting)})
    Db.commit()
    return {"withdrawn": len(Waiting), "studentName": Names.get(Waiting[0].student_id, ("", ""))[1] or None}


def RemindersToday(Db: Session) -> dict[str, Any] | None:
    """Payments Home: today's fee reminders still waiting to go at 5 pm."""
    from app.services.whatsapp.reminders import REMINDER_TEMPLATES as TODAYS, SendTime

    Today = datetime.now(INDIA).date()
    Rows = (
        Db.query(WhatsAppMessage)
        .filter(WhatsAppMessage.template.in_(TODAYS), WhatsAppMessage.status == "QUEUED", WhatsAppMessage.sent_at.is_(None),
                WhatsAppMessage.test_mode.is_(False))
        .all()
    )
    Events: dict[str, WhatsAppMessage] = {}
    for Row in Rows:
        Events.setdefault(Row.event_key or Row.dedupe_key, Row)
    if not Events:
        return None
    Template = wa_templates.BY_NAME.get(next(iter(Events.values())).template)
    Total = 0
    for Row in Events.values():
        try:
            Total += int(round(float(str(json.loads(Row.params_json or "{}").get("amount_due") or "0").replace(",", "")) * 100))
        except ValueError:
            pass
    GoesAt = min(_Aware(Row.next_attempt_at) or datetime.now(timezone.utc) for Row in Events.values())
    return {
        "families": len(Events), "title": Template.title if Template else "Fee reminder",
        "goesAt": _Iso(GoesAt), "isToday": GoesAt.astimezone(INDIA).date() == Today,
        "sendAt": _Iso(SendTime(Today)), "amountDisplay": FormatIndianRupees(Total),
    }


def _Retry(Db: Session, Row: WhatsAppMessage, Now: datetime) -> None:
    Row.status = "QUEUED"
    Row.next_attempt_at = Now
    # The 24-hour give-up clock starts again from now (the queued time shown
    # in the log stays as it was).
    Params = json.loads(Row.params_json or "{}")
    Params["_retried_at"] = Now.isoformat()
    Row.params_json = json.dumps(Params, ensure_ascii=False)
    Row.error_code = None
    Row.error_text = None
    Row.failed_at = None


def RetryMessage(Db: Session, *, MessageId: str, Actor: User | None) -> dict[str, Any]:
    Row = Db.get(WhatsAppMessage, MessageId)
    if Row is None:
        api_error(404, "MESSAGE_NOT_FOUND", "That message was not found.")
    if Row.status != "FAILED":
        api_error(409, "MESSAGE_NOT_FAILED", "Only a failed message can be sent again.")
    _Retry(Db, Row, datetime.now(timezone.utc))
    WritePaymentAudit(Db, EntityType="WHATSAPP_MESSAGE", EntityId=Row.id, Action="RETRY", Actor=Actor)
    Db.commit()
    return _MessageRow(Row, _StudentNames(Db, {Row.student_id}))


def _RetryTargets(Db: Session, *, MessageIds: list[str] | None, Filters: dict[str, Any] | None) -> list[WhatsAppMessage]:
    if MessageIds:
        Ids = [str(Id) for Id in dict.fromkeys(MessageIds) if Id]
        return Db.query(WhatsAppMessage).filter(WhatsAppMessage.id.in_(Ids), WhatsAppMessage.status == "FAILED").all()
    Filters = dict(Filters or {})
    return _BaseQuery(Db, Filters, Category=_Category(Filters)).filter(WhatsAppMessage.status == "FAILED").all()


def RetryPreview(Db: Session, *, MessageIds: list[str] | None = None, Filters: dict[str, Any] | None = None) -> dict[str, Any]:
    """What Send Again would do for these failed messages."""
    Now = datetime.now(timezone.utc)
    Rows = _RetryTargets(Db, MessageIds=MessageIds, Filters=Filters)
    Stopped = {Number for (Number,) in Db.query(WhatsAppNumber.e164).filter(WhatsAppNumber.stopped.is_(True)).all()}
    Ready, Old, Stop = [], [], []
    for Row in Rows:
        if Row.to_e164 in Stopped and not Row.test_mode:
            Stop.append(Row)
        elif Now - (_Aware(Row.failed_at) or Now) > RETRY_WITHIN or (SendBy(Row) is not None and Now > SendBy(Row)):
            Old.append(Row)
        else:
            Ready.append(Row)
    return {
        "ready": Ready,
        "skipped": {"stopped": Stop, "old": Old},
        "undeliverable": sum(1 for Row in Ready if Row.error_code == wa_client.NOT_ON_WHATSAPP),
    }


def RetryMessages(Db: Session, *, MessageIds: list[str] | None, Filters: dict[str, Any] | None, Preview: bool, Actor: User | None) -> dict[str, Any]:
    """Send Again for many failed messages at once (2026-12-03, Shailesh: "an
    option of selecting all of them and sending them again in one click").
    Leaves out numbers whose parent asked to stop, and messages that failed
    more than 7 days ago (their wording, such as a balance, may be out of date)."""
    if not MessageIds and Filters is None:
        api_error(422, "NOTHING_CHOSEN", "Choose the failed messages to send again.")
    if MessageIds and len(MessageIds) > 1000:
        api_error(422, "TOO_MANY", "Send again at most 1,000 messages at a time.")
    Plan = RetryPreview(Db, MessageIds=MessageIds, Filters=Filters)
    Summary = {
        "ready": len(Plan["ready"]),
        "skippedStopped": len(Plan["skipped"]["stopped"]),
        "skippedOld": len(Plan["skipped"]["old"]),
        "undeliverable": Plan["undeliverable"],
    }
    if Preview:
        return {**Summary, "retried": 0}
    if not Plan["ready"]:
        api_error(409, "NOTHING_TO_RETRY", "None of these messages can be sent again: see the reasons shown.")
    Now = datetime.now(timezone.utc)
    for Row in Plan["ready"]:
        _Retry(Db, Row, Now)
    WritePaymentAudit(Db, EntityType="WHATSAPP_MESSAGE", EntityId="bulk", Action="RETRY", Actor=Actor,
                      After={"messages": len(Plan["ready"]), "skippedStopped": Summary["skippedStopped"], "skippedOld": Summary["skippedOld"]})
    Db.commit()
    return {**Summary, "retried": len(Plan["ready"])}


# ---------------------------------------------------------------------------
# Parent numbers
# ---------------------------------------------------------------------------

def _Problem(Row: WhatsAppNumber) -> str | None:
    if not Row.e164:
        return "UNREADABLE"
    if Row.stopped:
        return "STOPPED"
    if Row.on_whatsapp == "NO":
        return "NOT_ON_WHATSAPP"
    if not Row.consent:
        return "NO_CONSENT"
    return None


def _NumberRow(Row: WhatsAppNumber, StudentRow: Student, Name: str) -> dict[str, Any]:
    Parent = StudentRow.father_name if Row.slot == "FATHER" else StudentRow.mother_name
    return {
        "id": Row.id,
        "studentId": StudentRow.id,
        "studentCode": StudentRow.student_code,
        "studentName": Name,
        "slot": Row.slot,
        "parentName": (Parent or "").strip() or None,
        "raw": Row.raw,
        "number": Row.e164,
        "consent": bool(Row.consent),
        "consentAt": _Iso(Row.consent_at),
        "onWhatsApp": Row.on_whatsapp,
        "stopped": bool(Row.stopped),
        "stoppedReason": Row.stopped_reason,
        "lastError": Row.last_error,
        "lastDeliveredAt": _Iso(Row.last_delivered_at),
        "problem": _Problem(Row),
    }


def SyncAllNumbers(Db: Session) -> None:
    from app.services.demo_students import IsDemoStudent

    for StudentRow in Db.query(Student).filter(Student.is_active.is_(True)).all():
        if not IsDemoStudent(StudentRow):
            wa_numbers.SyncStudentNumbers(Db, StudentRow)
    Db.commit()


def NumbersPayload(Db: Session, *, Filters: dict[str, Any]) -> dict[str, Any]:
    SyncAllNumbers(Db)
    from app.services.demo_students import IsDemoStudent

    Rows = (
        Db.query(WhatsAppNumber, Student, User.full_name)
        .join(Student, WhatsAppNumber.student_id == Student.id)
        .join(User, Student.user_id == User.id)
        .filter(Student.is_active.is_(True))
        .order_by(Student.student_code, WhatsAppNumber.slot)
        .all()
    )
    Items = [_NumberRow(Row, StudentRow, Name or "") for Row, StudentRow, Name in Rows if not IsDemoStudent(StudentRow)]
    # Students with no parent number at all.
    WithNumbers = {Item["studentId"] for Item in Items}
    Missing = [
        {"studentId": StudentRow.id, "studentCode": StudentRow.student_code, "studentName": Name or ""}
        for StudentRow, Name in Db.query(Student, User.full_name).join(User, Student.user_id == User.id).filter(Student.is_active.is_(True)).order_by(Student.student_code).all()
        if StudentRow.id not in WithNumbers and not IsDemoStudent(StudentRow)
    ]
    Summary = {
        "numbers": len(Items),
        "ready": sum(1 for Item in Items if Item["problem"] is None),
        "noConsent": sum(1 for Item in Items if Item["problem"] == "NO_CONSENT"),
        "unreadable": sum(1 for Item in Items if Item["problem"] == "UNREADABLE"),
        "notOnWhatsApp": sum(1 for Item in Items if Item["problem"] == "NOT_ON_WHATSAPP"),
        "stopped": sum(1 for Item in Items if Item["problem"] == "STOPPED"),
        "studentsWithoutNumber": len(Missing),
        "distinctReady": len({Item["number"] for Item in Items if Item["problem"] is None}),
    }
    Problem = str(Filters.get("problem") or "").upper()
    if Problem == "ANY":
        Items = [Item for Item in Items if Item["problem"]]
    elif Problem:
        Items = [Item for Item in Items if Item["problem"] == Problem]
    Search = str(Filters.get("q") or "").strip().lower()
    if Search:
        Digits = re.sub(r"\D", "", Search)
        Items = [
            Item for Item in Items
            if Search in (Item["studentCode"] or "").lower() or Search in (Item["studentName"] or "").lower()
            or Search in (Item["parentName"] or "").lower()
            or (len(Digits) >= 4 and not re.search(r"[a-z]", Search) and Digits in re.sub(r"\D", "", Item["raw"] or ""))
        ]
    return {"items": Items, "summary": Summary, "studentsWithoutNumber": Missing}


def SetConsent(Db: Session, *, NumberIds: list[str], Consent: bool, Actor: User | None) -> dict[str, Any]:
    Ids = [str(Id) for Id in dict.fromkeys(NumberIds or []) if Id]
    if not Ids:
        api_error(422, "NOTHING_CHOSEN", "Choose at least one number.")
    if len(Ids) > 1000:
        api_error(422, "TOO_MANY", "Choose at most 1,000 numbers at a time.")
    Rows = Db.query(WhatsAppNumber).filter(WhatsAppNumber.id.in_(Ids)).all()
    Changed = 0
    for Row in Rows:
        if Consent and not Row.e164:
            continue  # a number we can't read can't have consent until it is fixed
        if bool(Row.consent) != bool(Consent):
            wa_numbers.MarkConsent(Db, Row, Consent, Actor.id if Actor else None)
            Changed += 1
    WritePaymentAudit(Db, EntityType="WHATSAPP_NUMBERS", EntityId="consent", Action="CONSENT_ON" if Consent else "CONSENT_OFF", Actor=Actor,
                      After={"numbers": [Row.id for Row in Rows], "changed": Changed})
    Db.commit()
    return {"changed": Changed}


def SetStopped(Db: Session, *, NumberId: str, Stopped: bool, Actor: User | None) -> dict[str, Any]:
    Row = Db.get(WhatsAppNumber, NumberId)
    if Row is None:
        api_error(404, "NUMBER_NOT_FOUND", "That number was not found.")
    if Stopped:
        Row.stopped = True
        Row.stopped_at = datetime.now(timezone.utc)
        Row.stopped_reason = f"Stopped by {Actor.full_name if Actor else 'staff'}"[:120]
    else:
        Row.stopped = False
        Row.stopped_at = None
        Row.stopped_reason = None
    WritePaymentAudit(Db, EntityType="WHATSAPP_NUMBERS", EntityId=Row.id, Action="STOP" if Stopped else "RESUME", Actor=Actor)
    Db.commit()
    StudentRow = Db.get(Student, Row.student_id)
    return _NumberRow(Row, StudentRow, _StudentNames(Db, {StudentRow.id}).get(StudentRow.id, ("", ""))[1])


def RecheckNumber(Db: Session, *, NumberId: str, Actor: User | None) -> dict[str, Any]:
    """Try Again for a number WhatsApp could not deliver to (Meta's 131026,
    2026-12-03): once the parent has updated WhatsApp, messages may go again."""
    Row = Db.get(WhatsAppNumber, NumberId)
    if Row is None:
        api_error(404, "NUMBER_NOT_FOUND", "That number was not found.")
    for Item in Db.query(WhatsAppNumber).filter(WhatsAppNumber.e164 == Row.e164).all() if Row.e164 else [Row]:
        Item.on_whatsapp = "UNKNOWN"
        Item.last_error = None
    WritePaymentAudit(Db, EntityType="WHATSAPP_NUMBERS", EntityId=Row.id, Action="RECHECK", Actor=Actor)
    Db.commit()
    StudentRow = Db.get(Student, Row.student_id)
    return _NumberRow(Row, StudentRow, _StudentNames(Db, {StudentRow.id}).get(StudentRow.id, ("", ""))[1])


def StudentWhatsApp(Db: Session, *, StudentId: str) -> dict[str, Any]:
    StudentRow = Db.get(Student, StudentId)
    if StudentRow is None:
        api_error(404, "STUDENT_NOT_FOUND", "That student was not found.")
    Rows = wa_numbers.SyncStudentNumbers(Db, StudentRow)
    Db.commit()
    Name = _StudentNames(Db, {StudentRow.id}).get(StudentRow.id, ("", ""))[1]
    Messages = Db.query(WhatsAppMessage).filter(WhatsAppMessage.student_id == StudentRow.id).order_by(WhatsAppMessage.created_at.desc()).limit(20).all()
    Names = {StudentRow.id: (StudentRow.student_code, Name)}
    Settings_ = outbox.GetSettings(Db)
    return {
        "numbers": [_NumberRow(Row, StudentRow, Name) for Row in Rows],
        "messages": [_MessageRow(Row, Names) for Row in Messages],
        "enabled": bool(Settings_.enabled),
        "testMode": bool(Settings_.test_mode),
    }


# ---------------------------------------------------------------------------
# Test send
# ---------------------------------------------------------------------------

def SendTest(Db: Session, *, TemplateName: str, To: str, Actor: User | None, Client: wa_client.Client | None = None) -> dict[str, Any]:
    """Send one template with its example values to a test phone, now."""
    Item = wa_templates.Effective(Db, TemplateName)
    if Item is None:
        api_error(422, "TEMPLATE_UNKNOWN", f"There is no template called {TemplateName}.")
    if not wa_client.KeysReady():
        api_error(409, "KEYS_MISSING", "The WhatsApp keys are not on the server yet.")
    Settings_ = outbox.GetSettings(Db)
    E164 = wa_numbers.Normalise(To)
    if not E164 or E164 not in outbox.TestNumbers(Settings_):
        api_error(422, "NOT_A_TEST_NUMBER", "A test message goes only to one of the test phones in Settings.")
    State = _States(Db).get(TemplateName)
    if not State or State.status != "APPROVED":
        api_error(409, "TEMPLATE_NOT_APPROVED", "Meta has not approved this template yet.")
    Client = Client or wa_client.GetClient()
    Components: list[dict] = []
    Now = datetime.now(timezone.utc)
    Key = f"test-send:{uuid.uuid4().hex}"
    Row = WhatsAppMessage(dedupe_key=Key, event_key=Key, template=TemplateName, to_e164=E164,
                          params_json=json.dumps(Item.examples, ensure_ascii=False), status="SENDING", test_mode=True, attempts=1, next_attempt_at=None)
    try:
        if Item.document:
            # The real invoice or receipt layout, filled with the example values.
            Content, FileName = SamplePdfFor(Db, Item.document, Item.examples)
            MediaId = Client.UploadMedia(Content, FileName, "application/pdf")
            Components.append({"type": "header", "parameters": [{"type": "document", "document": {"id": MediaId, "filename": FileName}}]})
        Components.append({"type": "body", "parameters": [{"type": "text", "parameter_name": Name, "text": Item.examples[Name]} for Name in Item.Fields()]})
        if Item.button:
            Components.append({"type": "button", "sub_type": "url", "index": "0", "parameters": [{"type": "text", "text": "test"}]})
        Row.wamid = Client.SendTemplate(E164, TemplateName, wa_templates.LANGUAGE, Components) or None
        Row.status = "SENT"
        Row.sent_at = Now
    except wa_client.WhatsAppError as Exc:
        Row.status = "FAILED"
        Row.failed_at = Now
        Row.error_code = (Exc.code or "")[:20] or None
        Row.error_text = str(Exc)[:1000]
    Db.add(Row)
    WritePaymentAudit(Db, EntityType="WHATSAPP_MESSAGE", EntityId=Row.dedupe_key, Action="TEST_SEND", Actor=Actor, After={"template": TemplateName, "to": E164[-4:], "status": Row.status})
    Db.commit()
    return _MessageRow(Row, {}, {Item.name: Item})
