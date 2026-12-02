"""Editing the WhatsApp templates and making new ones on the platform
(2026-11-30, Shailesh: "the templates that we are gonna feed in can be
changed later or new templates that we wanna add can be added later ...
this functionality also has to be there on the platform").

  * Edit Wording: any template's text, footer and button label. A built-in
    template may only use the details the platform fills in for it. An
    approved template goes back to Meta for review; Meta allows that once a
    day and 10 times in 30 days. Its messages wait while Meta reviews.
  * New Template: written here, Utility or Marketing, sent to Meta for
    review; once approved it is sent by hand to the students chosen (all,
    a centre, a batch or picked students), only to parents with consent.
  * Delete: a template made here can be deleted (Meta keeps the name
    reserved for 30 days).
"""
from __future__ import annotations

import dataclasses
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import User
from app.models.models import Batch, Student, StudentBatch
from app.models.payments import PaymentCentre
from app.models.whatsapp import WhatsAppBroadcast, WhatsAppMessage, WhatsAppTemplateState
from app.services.payments.audit import WritePaymentAudit
from app.services.whatsapp import client as wa_client
from app.services.whatsapp import numbers as wa_numbers
from app.services.whatsapp import outbox
from app.services.whatsapp import templates as wa_templates
from app.services.whatsapp.admin import GST_BPS, TemplatesPayload, _EditAllowance, _StudentNames
from app.services.whatsapp.sample_docs import SamplePdfFor
from app.services.whatsapp.sender import QuietUntil

CATEGORIES = {"UTILITY", "MARKETING"}
MAX_VALUE = 200
MAX_STUDENTS_PICKED = 1000


def _Now() -> datetime:
    return datetime.now(timezone.utc)


def _Problems(Problems: list[str]) -> None:
    if Problems:
        api_error(422, "WORDING_PROBLEM", " ".join(Problems))


def _MetaError(Exc: wa_client.WhatsAppError) -> None:
    api_error(422 if Exc.status and Exc.status < 500 else 502, "META_REFUSED", f"Meta refused it: {Exc}")


def _Client(Client: wa_client.Client | None) -> wa_client.Client:
    if Client is None and not wa_client.KeysReady():
        api_error(409, "KEYS_MISSING", "The WhatsApp keys are not on the server yet.")
    return Client or wa_client.GetClient()


def _Components(Db: Session, Item: wa_templates.Template, Client: wa_client.Client) -> list[dict]:
    Handle = None
    if Item.document:
        Handle = Client.UploadSampleForTemplate(SamplePdfFor(Db, Item.document, Item.examples)[0], f"{Item.name}-sample.pdf", "application/pdf")
    return wa_templates.MetaDefinition(Item, DocumentHandle=Handle)["components"]


def _CleanText(Value: Any, Limit: int) -> str:
    Text = str(Value if Value is not None else "").replace("\r\n", "\n").replace("\r", "\n")
    return Text.strip()[: Limit + 1]


# ---------------------------------------------------------------------------
# Edit wording
# ---------------------------------------------------------------------------

def EditTemplate(
    Db: Session, *, Name: str, Body: str, Footer: str | None, ButtonText: str | None, Examples: dict[str, str] | None,
    Actor: User | None, Client: wa_client.Client | None = None,
) -> dict[str, Any]:
    Item = wa_templates.Effective(Db, Name)
    if Item is None:
        api_error(404, "TEMPLATE_NOT_FOUND", "That template was not found.")
    State = Db.get(WhatsAppTemplateState, Name)
    Status = State.status if State else "NOT_SUBMITTED"
    if Status in ("PENDING", "IN_APPEAL"):
        api_error(409, "IN_REVIEW", "Meta is reviewing this template. It can be edited once the review is over.")
    if Status == "DISABLED":
        api_error(409, "DISABLED", "Meta has disabled this template, so it can't be edited.")
    Base = wa_templates.BY_NAME.get(Name)
    Body = _CleanText(Body, wa_templates.MAX_BODY)
    Footer = _CleanText(Footer, wa_templates.MAX_FOOTER) if Footer is not None else Item.footer
    Button = _CleanText(ButtonText, wa_templates.MAX_BUTTON) if (Item.button and ButtonText is not None) else Item.button
    if Base is not None:
        Allowed: set[str] | None = set(Base.Fields()) | set(Base.examples)
        AllExamples = dict(Base.examples)
        NewExamples = Base.examples
    else:
        Allowed = None
        Given = {str(Key): _CleanText(Value, MAX_VALUE) for Key, Value in (Examples or {}).items()}
        AllExamples = {**Item.examples, **Given, **wa_templates.AUTO_FIELDS}
        NewExamples = {Field: AllExamples.get(Field, "") for Field in wa_templates.BodyFields(Body)}
    _Problems(wa_templates.CheckWording(Body, Footer=Footer, ButtonText=Button if Item.button else None, Allowed=Allowed, Examples=AllExamples))
    if Body == Item.body and Footer == Item.footer and Button == Item.button and (Base is not None or NewExamples == Item.examples):
        api_error(422, "NOTHING_CHANGED", "Nothing has changed.")
    Now = _Now()
    Allowance = _EditAllowance(State, Now)
    if Allowance["limited"] and not Allowance["editable"]:
        api_error(409, "EDIT_LIMIT", "Meta allows an approved template to be edited once a day and 10 times in 30 days. "
                                     f"This one can be edited again from {Allowance['nextEditAt']}.")
    New = dataclasses.replace(Item, body=Body, footer=Footer, button=Button, examples=NewExamples)
    if State is None:
        State = WhatsAppTemplateState(name=Name, status="NOT_SUBMITTED", custom=False)
        Db.add(State)
    Before = {"body": Item.body, "footer": Item.footer, "button": Item.button, "status": Status}
    if State.meta_id and Status in ("APPROVED", "REJECTED", "PAUSED"):
        Client_ = _Client(Client)
        try:
            Client_.EditTemplate(State.meta_id, _Components(Db, New, Client_))
        except wa_client.WhatsAppError as Exc:
            Db.rollback()
            _MetaError(Exc)
        if Status in ("APPROVED", "PAUSED"):
            Earlier = []
            for Value in json.loads(State.edits_json or "[]"):
                try:
                    Earlier.append(datetime.fromisoformat(Value))
                except (TypeError, ValueError):
                    continue
            State.edits_json = json.dumps([When.isoformat() for When in (*Earlier, Now) if Now - When < timedelta(days=30)])
        State.status = "PENDING"
        State.reason = None
        State.submitted_at = Now
        State.synced_at = Now
    # Kept on the platform: the wording the messages are now filled into.
    if Base is not None:
        State.body = None if Body == Base.body else Body
        State.footer = None if Footer == Base.footer else Footer
        State.button_text = None if (not Base.button or Button == Base.button) else Button
    else:
        State.body = Body
        State.footer = Footer
        State.examples_json = json.dumps({Key: Value for Key, Value in NewExamples.items() if Key not in wa_templates.AUTO_FIELDS}, ensure_ascii=False)
    State.updated_by_user_id = Actor.id if Actor else None
    WritePaymentAudit(Db, EntityType="WHATSAPP_TEMPLATE", EntityId=Name, Action="EDIT", Actor=Actor, Before=Before,
                      After={"body": Body, "footer": Footer, "button": Button, "status": State.status})
    Db.commit()
    return TemplatesPayload(Db)


def ResetTemplate(Db: Session, *, Name: str, Actor: User | None, Client: wa_client.Client | None = None) -> dict[str, Any]:
    """Back to the wording the client approved (templates.py)."""
    Base = wa_templates.BY_NAME.get(Name)
    if Base is None:
        api_error(422, "NOT_BUILT_IN", "Only a built-in template has an original wording to go back to.")
    return EditTemplate(Db, Name=Name, Body=Base.body, Footer=Base.footer, ButtonText=Base.button, Examples=None, Actor=Actor, Client=Client)


# ---------------------------------------------------------------------------
# New templates made on the platform
# ---------------------------------------------------------------------------

def _NewName(Db: Session, Title: str) -> str:
    Slug = re.sub(r"[^a-z0-9]+", "_", Title.lower()).strip("_")[:40] or "message"
    if not Slug[0].isalpha():
        Slug = f"mp_{Slug}"
    Taken = {Name for (Name,) in Db.query(WhatsAppTemplateState.name).all()} | set(wa_templates.BY_NAME)
    Name, Number = Slug, 2
    while Name in Taken:
        Name = f"{Slug}_{Number}"
        Number += 1
    return Name


def CreateTemplate(
    Db: Session, *, Title: str, Category: str, Body: str, Footer: str | None, Examples: dict[str, str] | None,
    Actor: User | None, Client: wa_client.Client | None = None,
) -> dict[str, Any]:
    Title = re.sub(r"\s+", " ", str(Title or "")).strip()
    if not Title:
        api_error(422, "TITLE_REQUIRED", "Give the template a name, such as “Holiday notice”.")
    if len(Title) > 80:
        api_error(422, "TITLE_TOO_LONG", "Keep the name to 80 characters.")
    Category = str(Category or "").upper()
    if Category not in CATEGORIES:
        api_error(422, "CATEGORY_INVALID", "Choose Utility or Marketing.")
    Body = _CleanText(Body, wa_templates.MAX_BODY)
    Footer = _CleanText(Footer if Footer is not None else wa_templates.FOOTER, wa_templates.MAX_FOOTER)
    Given = {str(Key): _CleanText(Value, MAX_VALUE) for Key, Value in (Examples or {}).items()}
    AllExamples = {**Given, **wa_templates.AUTO_FIELDS}
    _Problems(wa_templates.CheckWording(Body, Footer=Footer, ButtonText=None, Allowed=None, Examples=AllExamples))
    Client_ = _Client(Client)
    Name = _NewName(Db, Title)
    Fields = wa_templates.BodyFields(Body)
    Item = wa_templates.Template(name=Name, title=Title, group="CUSTOM", when="Sent by hand to the students you choose.", body=Body,
                                 examples={Field: AllExamples[Field] for Field in Fields}, footer=Footer, category=Category, custom=True)
    try:
        Answer = Client_.CreateTemplate(wa_templates.MetaDefinition(Item))
    except wa_client.WhatsAppError as Exc:
        _MetaError(Exc)
    Now = _Now()
    State = WhatsAppTemplateState(
        name=Name, custom=True, title=Title, body=Body, footer=Footer,
        examples_json=json.dumps({Key: Value for Key, Value in Item.examples.items() if Key not in wa_templates.AUTO_FIELDS}, ensure_ascii=False),
        meta_id=str(Answer.get("id") or "")[:60] or None, status=str(Answer.get("status") or "PENDING").upper()[:20],
        category=str(Answer.get("category") or Category).upper()[:20], submitted_at=Now, synced_at=Now,
        updated_by_user_id=Actor.id if Actor else None, edits_json="[]",
    )
    Db.add(State)
    WritePaymentAudit(Db, EntityType="WHATSAPP_TEMPLATE", EntityId=Name, Action="CREATE", Actor=Actor,
                      After={"title": Title, "category": Category, "body": Body, "footer": Footer})
    Db.commit()
    return {"name": Name, **TemplatesPayload(Db)}


def DeleteTemplate(Db: Session, *, Name: str, Actor: User | None, Client: wa_client.Client | None = None) -> dict[str, Any]:
    State = Db.get(WhatsAppTemplateState, Name)
    if State is None or not State.custom:
        api_error(422, "NOT_CUSTOM", "Only a template made on the platform can be deleted.")
    if State.meta_id:
        Client_ = _Client(Client)
        try:
            Client_.DeleteTemplate(Name, State.meta_id)
        except wa_client.WhatsAppError as Exc:
            if "does not exist" not in str(Exc).lower():
                _MetaError(Exc)
    Now = _Now()
    for Row in Db.query(WhatsAppMessage).filter(WhatsAppMessage.template == Name, WhatsAppMessage.status == "QUEUED").all():
        Row.status = "FAILED"
        Row.failed_at = Now
        Row.error_code = "DELETED"
        Row.error_text = "The template was deleted before this message went."
        Row.next_attempt_at = None
    WritePaymentAudit(Db, EntityType="WHATSAPP_TEMPLATE", EntityId=Name, Action="DELETE", Actor=Actor,
                      Before={"title": State.title, "body": State.body, "status": State.status})
    Db.delete(State)
    Db.commit()
    return TemplatesPayload(Db)


# ---------------------------------------------------------------------------
# Sending a template made on the platform, by hand
# ---------------------------------------------------------------------------

def AudienceOptions(Db: Session) -> dict[str, Any]:
    from app.services.demo_students import IsDemoStudent

    Active = [Row for Row in Db.query(Student).filter(Student.is_active.is_(True)).all() if not IsDemoStudent(Row)]
    CentreCounts: dict[str, int] = {}
    for Row in Active:
        if Row.centre_id:
            CentreCounts[Row.centre_id] = CentreCounts.get(Row.centre_id, 0) + 1
    Ids = {Row.id for Row in Active}
    BatchCounts: dict[str, int] = {}
    for BatchId, StudentId in Db.query(StudentBatch.batch_id, StudentBatch.student_id).filter(StudentBatch.is_active.is_(True)).all():
        if StudentId in Ids:
            BatchCounts[BatchId] = BatchCounts.get(BatchId, 0) + 1
    return {
        "allStudents": len(Active),
        "centres": [{"id": Row.id, "name": Row.name, "students": CentreCounts.get(Row.id, 0)}
                    for Row in Db.query(PaymentCentre).filter(PaymentCentre.is_active.is_(True)).order_by(PaymentCentre.display_order, PaymentCentre.name).all()],
        "batches": [{"id": Row.id, "name": Row.batch_name, "code": Row.batch_code, "students": BatchCounts.get(Row.id, 0)}
                    for Row in Db.query(Batch).filter(Batch.is_active.is_(True)).order_by(Batch.batch_name).all() if BatchCounts.get(Row.id)],
    }


def _Audience(Db: Session, Audience: dict[str, Any]) -> tuple[str, list[Student]]:
    from app.services.demo_students import IsDemoStudent

    Kind = str((Audience or {}).get("kind") or "").upper()
    Query = Db.query(Student).filter(Student.is_active.is_(True))
    if Kind == "ALL":
        pass
    elif Kind == "CENTRE":
        CentreId = str(Audience.get("centreId") or "")
        if not CentreId or Db.get(PaymentCentre, CentreId) is None:
            api_error(422, "CENTRE_REQUIRED", "Choose a centre.")
        Query = Query.filter(Student.centre_id == CentreId)
    elif Kind == "BATCH":
        BatchId = str(Audience.get("batchId") or "")
        if not BatchId or Db.get(Batch, BatchId) is None:
            api_error(422, "BATCH_REQUIRED", "Choose a batch.")
        Query = Query.join(StudentBatch, StudentBatch.student_id == Student.id).filter(StudentBatch.batch_id == BatchId, StudentBatch.is_active.is_(True))
    elif Kind == "STUDENTS":
        Ids = [str(Id) for Id in dict.fromkeys(Audience.get("studentIds") or []) if Id]
        if not Ids:
            api_error(422, "STUDENTS_REQUIRED", "Choose at least one student.")
        if len(Ids) > MAX_STUDENTS_PICKED:
            api_error(422, "TOO_MANY", f"Choose at most {MAX_STUDENTS_PICKED:,} students, or send to everyone.")
        Query = Query.filter(Student.id.in_(Ids))
    else:
        api_error(422, "AUDIENCE_REQUIRED", "Choose who it goes to.")
    Students = [Row for Row in Query.order_by(Student.student_code).all() if not IsDemoStudent(Row)]
    return Kind, Students


def _SendableTemplate(Db: Session, Name: str) -> wa_templates.Template:
    Item = wa_templates.Effective(Db, Name)
    State = Db.get(WhatsAppTemplateState, Name)
    if Item is None or State is None or not State.custom:
        api_error(404, "TEMPLATE_NOT_FOUND", "Only a template made on the platform is sent by hand.")
    if State.status != "APPROVED":
        api_error(409, "TEMPLATE_NOT_APPROVED", "Meta has not approved this template yet.")
    return Item


def _Values(Item: wa_templates.Template, Values: dict[str, Any] | None) -> dict[str, str]:
    Clean: dict[str, str] = {}
    Problems: list[str] = []
    for Field in Item.Fields():
        if Field in wa_templates.AUTO_FIELDS:
            continue
        Value = re.sub(r" {4,}", "   ", str((Values or {}).get(Field) or "").strip())
        if not Value:
            Problems.append(f"Fill in {{{{{Field}}}}}.")
        elif len(Value) > MAX_VALUE:
            Problems.append(f"{{{{{Field}}}}} is over {MAX_VALUE} characters.")
        elif "\n" in Value or "\t" in Value:
            Problems.append(f"{{{{{Field}}}}} must be on one line (WhatsApp refuses line breaks inside a field).")
        Clean[Field] = Value
    _Problems(Problems)
    return Clean


def _Params(Item: wa_templates.Template, StudentRow: Student, Name: str, Values: dict[str, str], CentrePhone: str) -> dict[str, str]:
    return {"student_name": Name or StudentRow.student_code or "", "student_id": StudentRow.student_code or "", "centre_phone": CentrePhone, **Values}


def SendPreview(Db: Session, *, Name: str, Audience: dict[str, Any], Values: dict[str, Any] | None) -> dict[str, Any]:
    Item = _SendableTemplate(Db, Name)
    Kind, Students = _Audience(Db, Audience)
    # The preview fills a field not typed yet with its name, so the admin
    # sees where it goes; Send refuses an empty field.
    Typed = {Key: str(Value) for Key, Value in (Values or {}).items() if str(Value or "").strip()}
    Clean = {Field: Typed.get(Field) or f"[{Field}]" for Field in Item.Fields() if Field not in wa_templates.AUTO_FIELDS}
    Settings_ = outbox.GetSettings(Db)
    State = Db.get(WhatsAppTemplateState, Name)
    Category = (State.category if State and State.category else Item.category).upper()
    Names = _StudentNames(Db, {Row.id for Row in Students})
    Numbers = 0
    WithoutNumber = 0
    for Row in Students:
        Count = len(wa_numbers.SendableNumbers(Db, Row))
        Numbers += Count
        WithoutNumber += 0 if Count else 1
    Db.commit()
    TestNumbers = outbox.TestNumbers(Settings_)
    Messages = len(TestNumbers) if Settings_.test_mode else Numbers
    Rate = Settings_.marketing_rate_milli_paise if Category == "MARKETING" else Settings_.rate_milli_paise
    Paise = Messages * Rate / 1000 * (10000 + GST_BPS) / 10000
    Sample = Students[0] if Students else None
    Quiet = QuietUntil(Settings_, _Now())
    return {
        "students": len(Students),
        "studentsWithoutNumber": WithoutNumber,
        "messages": Messages,
        "testMode": bool(Settings_.test_mode),
        "testNumbers": TestNumbers,
        "enabled": bool(Settings_.enabled),
        "estimatedCost": f"{Paise / 100:,.2f}",
        "category": Category,
        "sample": wa_templates.Render(Item, _Params(Item, Sample, Names.get(Sample.id, ("", ""))[1], Clean, outbox.CentrePhone(Settings_))) if Sample else wa_templates.Render(Item, Item.examples),
        "sampleStudent": (Names.get(Sample.id, ("", ""))[1] or Sample.student_code) if Sample else None,
        "quietUntil": Quiet.isoformat() if Quiet else None,
    }


def SendCustom(
    Db: Session, *, Name: str, Audience: dict[str, Any], Values: dict[str, Any] | None, RequestId: str | None, Actor: User | None,
) -> dict[str, Any]:
    Item = _SendableTemplate(Db, Name)
    Settings_ = outbox.GetSettings(Db)
    if not Settings_.enabled:
        api_error(409, "WHATSAPP_OFF", "WhatsApp messages are switched off in Settings.")
    if not wa_client.KeysReady():
        api_error(409, "KEYS_MISSING", "The WhatsApp keys are not on the server yet.")
    try:
        BroadcastId = str(uuid.UUID(str(RequestId))) if RequestId else str(uuid.uuid4())
    except ValueError:
        BroadcastId = str(uuid.uuid4())
    Existing = Db.get(WhatsAppBroadcast, BroadcastId)
    if Existing is not None:
        # The same Send pressed twice: nothing goes a second time.
        return {"broadcastId": Existing.id, "students": Existing.students, "messages": Existing.messages, "testMode": Existing.test_mode, "repeated": True}
    Kind, Students = _Audience(Db, Audience)
    if not Students:
        api_error(422, "NO_STUDENTS", "No active student matches that choice.")
    Clean = _Values(Item, Values)
    Names = _StudentNames(Db, {Row.id for Row in Students})
    CentrePhone = outbox.CentrePhone(Settings_)
    Queued = 0
    if Settings_.test_mode:
        # Test mode: one sample (the first student's) to each test phone,
        # not one per student.
        Sample = Students[0]
        Queued += len(outbox.Enqueue(Db, Name, Sample, _Params(Item, Sample, Names.get(Sample.id, ("", ""))[1], Clean, CentrePhone),
                                     f"broadcast:{BroadcastId}:{Sample.id}", Manual=True))
    else:
        for Row in Students:
            Queued += len(outbox.Enqueue(Db, Name, Row, _Params(Item, Row, Names.get(Row.id, ("", ""))[1], Clean, CentrePhone),
                                         f"broadcast:{BroadcastId}:{Row.id}", Manual=True))
    Db.add(WhatsAppBroadcast(
        id=BroadcastId, template=Name, audience=Kind, audience_json=json.dumps(Audience or {}, ensure_ascii=False),
        values_json=json.dumps(Clean, ensure_ascii=False), students=len(Students), messages=Queued, test_mode=bool(Settings_.test_mode),
        created_by_user_id=Actor.id if Actor else None,
    ))
    WritePaymentAudit(Db, EntityType="WHATSAPP_BROADCAST", EntityId=BroadcastId, Action="SEND", Actor=Actor,
                      After={"template": Name, "audience": Kind, "students": len(Students), "messages": Queued, "testMode": bool(Settings_.test_mode)})
    Db.commit()
    return {"broadcastId": BroadcastId, "students": len(Students), "messages": Queued, "testMode": bool(Settings_.test_mode), "repeated": False}


def _AudienceLabel(Db: Session, Kind: str, AudienceJson: str | None) -> str:
    """'Everyone', 'Centre: Laketown', 'Batch: Sat 10 AM' or 'Chosen students'
    for the Send To Parents history (2026-12-01)."""
    try:
        Audience = json.loads(AudienceJson or "{}") or {}
    except (TypeError, ValueError):
        Audience = {}
    Kind = (Kind or "").upper()
    if Kind == "ALL":
        return "Everyone"
    if Kind == "CENTRE":
        Centre = Db.get(PaymentCentre, str(Audience.get("centreId") or "")) if Audience.get("centreId") else None
        return f"Centre: {Centre.name}" if Centre else "A centre"
    if Kind == "BATCH":
        Row = Db.get(Batch, str(Audience.get("batchId") or "")) if Audience.get("batchId") else None
        return f"Batch: {Row.batch_name}" if Row else "A batch"
    if Kind == "STUDENTS":
        Count = len(Audience.get("studentIds") or [])
        return f"{Count} chosen {'student' if Count == 1 else 'students'}" if Count else "Chosen students"
    return Kind.title() or "—"


def ListBroadcasts(Db: Session, *, Limit: int = 20) -> dict[str, Any]:
    Rows = Db.query(WhatsAppBroadcast).order_by(WhatsAppBroadcast.created_at.desc()).limit(max(1, min(100, Limit))).all()
    Titles = {Item.name: Item.title for Item in wa_templates.EffectiveAll(Db)}
    Users = {Row.id: Row.full_name for Row in Db.query(User).filter(User.id.in_({Row.created_by_user_id for Row in Rows if Row.created_by_user_id} or {"-"})).all()}
    return {"items": [{
        "id": Row.id, "template": Row.template, "templateTitle": Titles.get(Row.template, Row.template), "audience": Row.audience,
        "audienceLabel": _AudienceLabel(Db, Row.audience, getattr(Row, "audience_json", None)),
        "students": Row.students, "messages": Row.messages, "testMode": bool(Row.test_mode),
        "createdAt": (Row.created_at if Row.created_at is None or Row.created_at.tzinfo else Row.created_at.replace(tzinfo=timezone.utc)).isoformat() if Row.created_at else None,
        "createdBy": Users.get(Row.created_by_user_id),
    } for Row in Rows]}
