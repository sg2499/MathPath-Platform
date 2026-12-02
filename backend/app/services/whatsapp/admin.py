"""Admin > Payments > WhatsApp (2026-11-29, WhatsApp Release 1): settings,
templates (submit to Meta, sync their status), the message log with this
month's cost, parent numbers (consent, stop, numbers to fix), a test send,
and the WhatsApp section of a student's page.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any

from sqlalchemy import false, func, or_
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import User
from app.models.models import Student
from app.models.whatsapp import WhatsAppMessage, WhatsAppNumber, WhatsAppSettings, WhatsAppTemplateState
from app.services.payments.audit import WritePaymentAudit
from app.services.whatsapp import client as wa_client
from app.services.whatsapp import numbers as wa_numbers
from app.services.whatsapp import outbox
from app.services.whatsapp import templates as wa_templates
from app.services.whatsapp.sender import INDIA, QueueCounts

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
    Items = [_TemplateRow(Item, States.get(Item.name), Switches, Counts, Now) for Item in wa_templates.EffectiveAll(Db)]
    return {
        "templates": [Item for Item in Items if not Item["custom"]],
        "custom": [Item for Item in Items if Item["custom"]],
        "autoFields": [{"name": Name, "label": FIELD_LABELS.get(Name, Name), "example": Example} for Name, Example in wa_templates.AUTO_FIELDS.items()],
        "ratePerMessage": f"{Row.rate_milli_paise / 100000:.3f}",
        "marketingRatePerMessage": f"{Row.marketing_rate_milli_paise / 100000:.4f}",
    }


def SamplePdf(Label: str) -> bytes:
    """A plain sample document for Meta's template review: no real data."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    Buffer = BytesIO()
    Page = canvas.Canvas(Buffer, pagesize=A4)
    Page.setTitle(f"MathPath sample {Label}")
    Page.setFont("Helvetica-Bold", 18)
    Page.drawString(60, 770, "MathPath")
    Page.setFont("Helvetica", 12)
    Page.drawString(60, 745, f"Sample {Label.lower()} (for template review)")
    Page.drawString(60, 715, "Student: Aarav Sharma (MP-ST-0104)")
    Page.drawString(60, 697, "Monthly fee, December 2026: Rs 1,100.00")
    Page.showPage()
    Page.save()
    return Buffer.getvalue()


def SubmitTemplates(Db: Session, *, Names: list[str] | None, Actor: User | None, Client: wa_client.Client | None = None) -> dict[str, Any]:
    if not wa_client.KeysReady() or (Client is None and not wa_client.config.WHATSAPP_APP_ID):
        api_error(409, "KEYS_MISSING", "The WhatsApp keys are not on the server yet.")
    Client = Client or wa_client.GetClient()
    States = _States(Db)
    Wanted = Names or [Item.name for Item in wa_templates.EffectiveAll(Db)]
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
                Handle = Client.UploadSampleForTemplate(SamplePdf(Item.document_label or "document"), f"{Name}-sample.pdf", "application/pdf")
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
    return {"turnedOff": TurnedOff, **TemplatesPayload(Db)}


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
        "text": wa_templates.Render(Template, Params) if Template else "",
        "document": Template.document_label if Template and Template.document else None,
        "createdAt": _Iso(Row.created_at),
        "nextAttemptAt": _Iso(Row.next_attempt_at) if Row.status == "QUEUED" else None,
        "sentAt": _Iso(Row.sent_at),
        "deliveredAt": _Iso(Row.delivered_at),
        "readAt": _Iso(Row.read_at),
        "failedAt": _Iso(Row.failed_at),
    }


def MonthCost(Db: Session) -> dict[str, Any]:
    Row = outbox.GetSettings(Db)
    Since = _MonthStart()
    Marketing = [Name for (Name,) in Db.query(WhatsAppTemplateState.name).filter(WhatsAppTemplateState.category == "MARKETING").all()]
    Delivered = Db.query(func.count(WhatsAppMessage.id)).filter(WhatsAppMessage.delivered_at >= Since).scalar() or 0
    DeliveredMarketing = (
        Db.query(func.count(WhatsAppMessage.id)).filter(WhatsAppMessage.delivered_at >= Since, WhatsAppMessage.template.in_(Marketing)).scalar() or 0
    ) if Marketing else 0
    Sent = Db.query(func.count(WhatsAppMessage.id)).filter(WhatsAppMessage.sent_at >= Since).scalar() or 0
    Failed = Db.query(func.count(WhatsAppMessage.id)).filter(WhatsAppMessage.failed_at >= Since).scalar() or 0
    # Meta charges for each delivered template message (Marketing ones at the
    # Marketing price); 18% GST on top.
    Paise = ((Delivered - DeliveredMarketing) * Row.rate_milli_paise + DeliveredMarketing * Row.marketing_rate_milli_paise) / 1000
    WithGst = Paise * (10000 + GST_BPS) / 10000
    return {
        "monthLabel": datetime.now(INDIA).strftime("%B %Y"),
        "sent": int(Sent), "delivered": int(Delivered), "failed": int(Failed),
        "estimatedCost": f"{WithGst / 100:,.2f}",
        "ratePerMessage": f"{Row.rate_milli_paise / 100000:.3f}",
    }


def MessageLog(Db: Session, *, Filters: dict[str, Any], Page: int = 1, PageSize: int = 50) -> dict[str, Any]:
    Query = Db.query(WhatsAppMessage)
    if Filters.get("status"):
        Query = Query.filter(WhatsAppMessage.status == str(Filters["status"]).upper())
    if Filters.get("template"):
        Query = Query.filter(WhatsAppMessage.template == str(Filters["template"]))
    if Filters.get("studentId"):
        Query = Query.filter(WhatsAppMessage.student_id == str(Filters["studentId"]))
    Search = str(Filters.get("q") or "").strip()
    if Search:
        Like = f"%{Search}%"
        Ids = [Id for (Id,) in Db.query(Student.id).join(User, Student.user_id == User.id).filter(or_(Student.student_code.ilike(Like), User.full_name.ilike(Like))).limit(200).all()]
        Digits = re.sub(r"\D", "", Search)
        Query = Query.filter(or_(WhatsAppMessage.student_id.in_(Ids or ["-"]), WhatsAppMessage.to_e164.like(f"%{Digits}%") if len(Digits) >= 4 else false()))
    Total = Query.count()
    Page = max(1, int(Page or 1))
    PageSize = min(200, max(1, int(PageSize or 50)))
    Rows = Query.order_by(WhatsAppMessage.created_at.desc()).offset((Page - 1) * PageSize).limit(PageSize).all()
    Names = _StudentNames(Db, {Row.student_id for Row in Rows})
    Templates = {Item.name: Item for Item in wa_templates.EffectiveAll(Db)}
    return {"items": [_MessageRow(Row, Names, Templates) for Row in Rows], "total": Total, "page": Page, "pageSize": PageSize, "month": MonthCost(Db)}


def RetryMessage(Db: Session, *, MessageId: str, Actor: User | None) -> dict[str, Any]:
    Row = Db.get(WhatsAppMessage, MessageId)
    if Row is None:
        api_error(404, "MESSAGE_NOT_FOUND", "That message was not found.")
    if Row.status != "FAILED":
        api_error(409, "MESSAGE_NOT_FAILED", "Only a failed message can be sent again.")
    Row.status = "QUEUED"
    Row.next_attempt_at = datetime.now(timezone.utc)
    Row.created_at = datetime.now(timezone.utc)  # the 24-hour give-up clock starts again
    Row.error_code = None
    Row.error_text = None
    Row.failed_at = None
    WritePaymentAudit(Db, EntityType="WHATSAPP_MESSAGE", EntityId=Row.id, Action="RETRY", Actor=Actor)
    Db.commit()
    return _MessageRow(Row, _StudentNames(Db, {Row.student_id}))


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
            or Search in (Item["parentName"] or "").lower() or (len(Digits) >= 4 and Digits in re.sub(r"\D", "", Item["raw"] or ""))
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
    Row = WhatsAppMessage(dedupe_key=f"test-send:{uuid.uuid4().hex}", template=TemplateName, to_e164=E164,
                          params_json=json.dumps(Item.examples, ensure_ascii=False), status="SENDING", test_mode=True, attempts=1, next_attempt_at=None)
    try:
        if Item.document:
            MediaId = Client.UploadMedia(SamplePdf(Item.document_label or "document"), f"{TemplateName}-sample.pdf", "application/pdf")
            Components.append({"type": "header", "parameters": [{"type": "document", "document": {"id": MediaId, "filename": f"{TemplateName}-sample.pdf"}}]})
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
