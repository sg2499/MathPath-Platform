"""WhatsApp settings and the outbox (2026-11-29, WhatsApp Release 1).

`Enqueue` is called from the payment code at the moment an event happens
(an invoice issued, a payment recorded ...). It writes one
`whatsapp_messages` row per parent number in the same database session as
the event, so the message commits, or rolls back, with the event itself.
Nothing talks to Meta here: the sender loop (`sender.py`) delivers the
rows afterwards.

Nothing is queued while WhatsApp is switched off, or while that template's
switch is off, so switching on later never floods parents with old
events. In test mode every message goes only to the test numbers in
Settings, never to a parent.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.models import Student
from app.models.whatsapp import WhatsAppMessage, WhatsAppSettings
from app.services.demo_students import IsDemoStudent
from app.services.whatsapp import numbers as wa_numbers
from app.services.whatsapp import templates as wa_templates

logger = logging.getLogger(__name__)

DEFAULT_CENTRE_PHONE = "+91 79809 18759"


def GetSettings(Db: Session) -> WhatsAppSettings:
    Row = Db.query(WhatsAppSettings).filter(WhatsAppSettings.id == "default").first()
    if Row is None:
        Row = WhatsAppSettings(id="default", enabled=False, test_mode=True, template_switches_json="{}",
                               quiet_start="21:30", quiet_end="07:30", centre_phone=DEFAULT_CENTRE_PHONE,
                               mock_benchmark_percent=70, rate_milli_paise=11500)
        Db.add(Row)
        Db.flush()
    return Row


def TemplateSwitches(Settings_: WhatsAppSettings) -> dict[str, bool]:
    try:
        Value = json.loads(Settings_.template_switches_json or "{}")
        return {str(Key): bool(On) for Key, On in Value.items()} if isinstance(Value, dict) else {}
    except ValueError:
        return {}


def Usable(Db: Session, TemplateName: str) -> bool:
    """Whether `TemplateName` would be queued now: WhatsApp on and its switch
    on (a switch goes on only once Meta has approved the template)."""
    Settings_ = GetSettings(Db)
    return bool(Settings_.enabled) and TemplateSwitches(Settings_).get(TemplateName, False)


def TestNumbers(Settings_: WhatsAppSettings) -> list[str]:
    Result: list[str] = []
    for Part in (Settings_.test_numbers or "").replace("\n", ",").split(","):
        E164 = wa_numbers.Normalise(Part)
        if E164 and E164 not in Result:
            Result.append(E164)
    return Result


def CentrePhone(Settings_: WhatsAppSettings) -> str:
    return (Settings_.centre_phone or "").strip() or DEFAULT_CENTRE_PHONE


def Enqueue(
    Db: Session,
    TemplateName: str,
    StudentRow: Student | None,
    Params: dict[str, str],
    Key: str,
    *,
    DocumentKind: str | None = None,
    DocumentRefId: str | None = None,
    ButtonStudentId: str | None = None,
    Manual: bool = False,
    Recipients: list[str] | None = None,
    GoesAt: datetime | None = None,
    DemoToTestPhones: bool = False,
) -> list[WhatsAppMessage]:
    """Queue `TemplateName` for every parent number of `StudentRow`.
    `Key` names the event (e.g. "receipt:<payment id>"); together with the
    number it makes the message unique, so a repeat of the same event
    never queues it twice. Returns the rows queued now."""
    # The wording as it now stands (edited on the platform, or made there).
    Template = wa_templates.Effective(Db, TemplateName)
    if Template is None or Template.retired:
        return []
    # 2026-12-09 (Shailesh): demo and test students are never sent anything,
    # not even to the test phones ("no communication should be sent").
    # 2026-12-15 (Shailesh): the one exception is the promotion flow, which a
    # demo student may test with its messages going to the test phones only.
    Demo = StudentRow is not None and IsDemoStudent(StudentRow)
    if Demo and not DemoToTestPhones:
        return []
    Settings_ = GetSettings(Db)
    # A template sent by hand (Manual) needs no switch: the admin chose to send it.
    if not Settings_.enabled or (not Manual and not TemplateSwitches(Settings_).get(TemplateName, False)):
        return []
    TestOnly = bool(Settings_.test_mode) or Demo
    Missing = [Name for Name in Template.Fields() if not str(Params.get(Name, "")).strip()]
    if Missing:
        # A template with an empty field is refused by Meta; better to log it here.
        logger.warning("WhatsApp %s for %s not queued: empty fields %s", TemplateName, Key, Missing)
        return []
    if Demo:
        Recipients = TestNumbers(Settings_)
    elif Recipients is not None:
        pass  # chosen by the caller (a hand-sent template in test mode)
    elif TestOnly:
        Recipients = TestNumbers(Settings_)
    else:
        Recipients = wa_numbers.SendableNumbers(Db, StudentRow) if StudentRow is not None else []
    Now = datetime.now(timezone.utc)
    Base = wa_templates.BY_NAME.get(TemplateName)
    if GoesAt is None:
        GoesAt = Now + timedelta(minutes=Base.hold_minutes) if Base is not None and Base.hold_minutes else Now
    Queued: list[WhatsAppMessage] = []
    for Number in Recipients:
        EventKey = f"{'test:' if TestOnly else ''}{Key}"[:200]
        DedupeKey = f"{EventKey}:{Number}"[:200]
        if Db.query(WhatsAppMessage.id).filter(WhatsAppMessage.dedupe_key == DedupeKey).first():
            continue
        Row = WhatsAppMessage(
            dedupe_key=DedupeKey,
            event_key=EventKey,
            student_id=StudentRow.id if StudentRow is not None else None,
            template=TemplateName,
            to_e164=Number,
            # Every detail the platform has for this message, not only the
            # fields of today's wording, so a later edit can use any of them.
            params_json=json.dumps({Name: str(Value) for Name, Value in Params.items() if Value is not None}, ensure_ascii=False),
            document_kind=DocumentKind if Template.document else None,
            document_ref_id=DocumentRefId if Template.document else None,
            button_student_id=ButtonStudentId if Template.button else None,
            status="QUEUED",
            test_mode=TestOnly,
            next_attempt_at=GoesAt,
            attempts=0,
        )
        try:
            with Db.begin_nested():
                Db.add(Row)
                Db.flush()
        except IntegrityError:
            # The same message was queued at the same moment by another worker.
            continue
        Queued.append(Row)
    return Queued
