"""Brain Smart for admin: what students may see, and where.

- Levels: on/off for each portal level, everywhere or at one centre (a
  centre's own setting wins), and extra seconds for the watch and answer
  phases (the client's B9, C7, E4, G5). Switching off keeps every result.
- Content review: every imported activity starts PENDING; admin approves it
  (by item, lesson or whole content level) or voids it, with the reviewer
  and date recorded (B8, F4). Only APPROVED activities reach students; an
  activity already given to a student keeps its frozen copy.
- Preview: any portal level, lesson and DPS, played exactly as a student
  would, with that level's extra time; nothing is saved or counted (E5).
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import Lesson, Level, User
from app.models.brain_smart import BrainSmartAudit, BrainSmartContentVersion, BrainSmartItem, BrainSmartPracticeItem, BrainSmartSetting
from app.models.payments import PaymentCentre
from app.services.brain_smart import assignments, content, grading, levels, play, settings

MAX_EXTRA_SECONDS = 30
REVIEW_STATUSES = (content.APPROVED, content.PENDING, content.VOID)


def _Now() -> datetime:
    return datetime.now(timezone.utc)


def _Iso(Value: datetime | None) -> str | None:
    if Value is None:
        return None
    return (Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)).isoformat()


def BandsForLevel(LevelCode: str, Switches: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The content bands a portal level uses, with their lesson ranges, the
    name shown (BRG for Bridge's PL-1) and, for Master's two bands, whether
    each is on (the guide's B3, E4)."""
    Switches = Switches or {}
    if str(LevelCode).upper() == "MM-L1":
        Out = [
            {"band": "MM-1", "lessons": f"1–{levels.MM_TWO_FROM_LESSON - 1}"},
            {"band": "MM-2", "lessons": f"{levels.MM_TWO_FROM_LESSON} onward"},
        ]
    else:
        Band = levels.BandFor(LevelCode, 1)
        Out = [{"band": Band, "lessons": "all"}] if Band else []
    for Row in Out:
        Row["label"] = levels.BandLabel(LevelCode, Row["band"])
        Row["switchable"] = Row["band"] in levels.SwitchableBands(LevelCode)
        Entry = Switches.get(Row["band"])
        Row["enabled"] = bool(Entry.get("on")) if isinstance(Entry, dict) else True
    return Out


def _ApprovedSlots(Db: Session) -> dict[str, int]:
    """Per band: how many (lesson, sheet) slots have an approved activity."""
    Rows = (
        Db.query(BrainSmartItem.band, BrainSmartItem.lesson_number, BrainSmartItem.sheet)
        .filter(BrainSmartItem.review_status == content.APPROVED)
        .distinct()
        .all()
    )
    return dict(Counter(Band for Band, _, _ in Rows))


def Overview(Db: Session) -> dict[str, Any]:
    Centres = Db.query(PaymentCentre).filter(PaymentCentre.is_active.is_(True)).order_by(PaymentCentre.display_order, PaymentCentre.name).all()
    LevelRows = [Row for Row in Db.query(Level).filter(Level.is_active.is_(True)).order_by(Level.display_order, Level.level_code).all() if levels.IsMapped(Row.level_code)]
    LessonCounts = dict(
        Db.query(Lesson.level_id, func.count(Lesson.id)).filter(Lesson.is_active.is_(True)).group_by(Lesson.level_id).all()
    )
    Settings = defaultdict(list)
    for Row in Db.query(BrainSmartSetting).all():
        Settings[Row.level_id].append(Row)
    Approved = _ApprovedSlots(Db)
    LevelsOut = []
    for Row in LevelRows:
        Own = Settings.get(Row.id, [])
        Everywhere = next((Setting for Setting in Own if Setting.centre_id is None), None)
        Bands = BandsForLevel(Row.level_code, settings.BandSwitches(Everywhere))
        for Band in Bands:
            Band["approvedSlots"] = Approved.get(Band["band"], 0)
        LevelsOut.append({
            "levelId": Row.id,
            "levelCode": Row.level_code,
            "levelName": Row.level_name,
            "lessonCount": int(LessonCounts.get(Row.id, 0)),
            "bands": Bands,
            "enabled": bool(Everywhere.enabled) if Everywhere else False,
            "centres": {Setting.centre_id: bool(Setting.enabled) for Setting in Own if Setting.centre_id},
            "extraWatchSeconds": round((Everywhere.extra_watch_ms if Everywhere else 0) / 1000),
            "extraAnswerSeconds": round((Everywhere.extra_answer_ms if Everywhere else 0) / 1000),
            "checkFirst": levels.CHECK_BEFORE_ENABLING.get(Row.level_code),
        })
    return {
        "levels": LevelsOut,
        "centres": [{"centreId": Row.id, "code": Row.code, "name": Row.name} for Row in Centres],
        "versions": Versions(Db),
        "bands": levels.BandsWithContent(Db),
        "maxExtraSeconds": MAX_EXTRA_SECONDS,
    }


def Versions(Db: Session) -> list[dict[str, Any]]:
    Counts: dict[tuple[str, str], int] = {
        (Version, Status): int(Count)
        for Version, Status, Count in Db.query(BrainSmartItem.version, BrainSmartItem.review_status, func.count(BrainSmartItem.id))
        .group_by(BrainSmartItem.version, BrainSmartItem.review_status)
        .all()
    }
    Out = []
    for Row in sorted(Db.query(BrainSmartContentVersion).all(), key=lambda Row: content.VersionOrder(Row.version), reverse=True):
        Out.append({
            "version": Row.version,
            "schemaVersion": Row.schema_version,
            "importedAt": _Iso(Row.imported_at),
            "items": Row.item_count,
            "approved": Counts.get((Row.version, content.APPROVED), 0),
            "pending": Counts.get((Row.version, content.PENDING), 0),
            "void": Counts.get((Row.version, content.VOID), 0),
        })
    return Out


def SaveSetting(Db: Session, LevelId: str, CentreId: str | None, Enabled: bool | None, ExtraWatchSeconds: int | None, ExtraAnswerSeconds: int | None, Actor: User, Band: str | None = None, BandEnabled: bool | None = None) -> dict[str, Any]:
    LevelRow = Db.get(Level, LevelId)
    if LevelRow is None or not levels.IsMapped(LevelRow.level_code):
        api_error(404, "BRAIN_SMART_LEVEL_NOT_FOUND", "Brain Smart is not available for this level.")
    if Band is not None:
        return _SaveBand(Db, LevelRow, CentreId, Band, BandEnabled, Actor)
    if CentreId and Db.get(PaymentCentre, CentreId) is None:
        api_error(404, "CENTRE_NOT_FOUND", "Centre not found.")
    if CentreId and (ExtraWatchSeconds is not None or ExtraAnswerSeconds is not None):
        api_error(422, "BRAIN_SMART_EXTRA_TIME_PER_LEVEL", "Extra time is set for the whole level, not per centre.")
    for Value in (ExtraWatchSeconds, ExtraAnswerSeconds):
        if Value is not None and not (0 <= int(Value) <= MAX_EXTRA_SECONDS):
            api_error(422, "BRAIN_SMART_EXTRA_TIME_RANGE", f"Extra time must be from 0 to {MAX_EXTRA_SECONDS} seconds.")
    Query = Db.query(BrainSmartSetting).filter(BrainSmartSetting.level_id == LevelId)
    Query = Query.filter(BrainSmartSetting.centre_id == CentreId) if CentreId else Query.filter(BrainSmartSetting.centre_id.is_(None))
    Row = Query.first()
    if CentreId and Enabled is None:
        # The centre follows the level again.
        if Row is not None:
            Db.delete(Row)
            Db.commit()
        return Overview(Db)
    if Row is None:
        Row = BrainSmartSetting(level_id=LevelId, centre_id=CentreId, enabled=False, extra_watch_ms=0, extra_answer_ms=0)
        Db.add(Row)
    if Enabled is not None:
        if bool(Enabled) and not Row.enabled:
            Row.enabled_at = datetime.now(timezone.utc)  # only sheets from now on
        elif not bool(Enabled):
            Row.enabled_at = None
        Row.enabled = bool(Enabled)
    if ExtraWatchSeconds is not None:
        Row.extra_watch_ms = int(ExtraWatchSeconds) * 1000
    if ExtraAnswerSeconds is not None:
        Row.extra_answer_ms = int(ExtraAnswerSeconds) * 1000
    Row.updated_by_user_id = Actor.id if Actor else None
    Db.commit()
    return Overview(Db)


def _SaveBand(Db: Session, LevelRow: Level, CentreId: str | None, Band: str, Enabled: bool | None, Actor: User) -> dict[str, Any]:
    """Master's MM-1 / MM-2 on or off on their own, everywhere (E4). Off
    stops new activities in that band's lessons and pauses its rounds;
    back on, only sheets from then on get activities. Results stay."""
    if Band not in levels.SwitchableBands(LevelRow.level_code):
        api_error(422, "BRAIN_SMART_BAND_SWITCH", "Only Master's MM-1 and MM-2 can be switched on their own.")
    if CentreId:
        api_error(422, "BRAIN_SMART_BAND_SWITCH", "A band is switched for the whole level, not per centre.")
    if Enabled is None:
        api_error(422, "BRAIN_SMART_BAND_SWITCH", "Say whether the band is on or off.")
    Row = Db.query(BrainSmartSetting).filter(BrainSmartSetting.level_id == LevelRow.id, BrainSmartSetting.centre_id.is_(None)).first()
    if Row is None:
        Row = BrainSmartSetting(level_id=LevelRow.id, centre_id=None, enabled=False, extra_watch_ms=0, extra_answer_ms=0)
        Db.add(Row)
    Switches = settings.BandSwitches(Row)
    Was = Switches.get(Band)
    WasOn = bool(Was.get("on")) if isinstance(Was, dict) else True
    if bool(Enabled) != WasOn or not isinstance(Was, dict):
        Switches[Band] = {"on": bool(Enabled), "at": datetime.now(timezone.utc).isoformat() if Enabled else None}
        if Enabled and not isinstance(Was, dict):
            Switches[Band]["at"] = None  # never switched off: nothing changes
        Row.band_switches_json = json.dumps(Switches, separators=(",", ":"))
    Row.updated_by_user_id = Actor.id if Actor else None
    Db.commit()
    return Overview(Db)


# ---------------------------------------------------------------- review

def _Latest(Db: Session) -> str | None:
    Versions_ = [Row[0] for Row in Db.query(BrainSmartContentVersion.version).all()]
    return max(Versions_, key=content.VersionOrder) if Versions_ else None


def ReviewGrid(Db: Session, Version: str | None, Band: str) -> dict[str, Any]:
    """For one content band of a version: every lesson with its counts."""
    Version = Version or _Latest(Db)
    if Band not in levels.BANDS:
        api_error(422, "BRAIN_SMART_BAND", "Choose a content level.")
    Grid: dict[int, Counter] = defaultdict(Counter)
    for Lesson_, Status, Count in (
        Db.query(BrainSmartItem.lesson_number, BrainSmartItem.review_status, func.count(BrainSmartItem.id))
        .filter(BrainSmartItem.version == Version, BrainSmartItem.band == Band)
        .group_by(BrainSmartItem.lesson_number, BrainSmartItem.review_status)
        .all()
    ):
        Grid[int(Lesson_)][Status] = int(Count)
    return {
        "version": Version,
        "band": Band,
        "lessons": [
            {"lessonNumber": Number, "approved": Counts[content.APPROVED], "pending": Counts[content.PENDING], "void": Counts[content.VOID], "total": sum(Counts.values())}
            for Number, Counts in sorted(Grid.items())
        ],
    }


def _ItemPayload(Db: Session, Item: BrainSmartItem, Reviewers: dict[str, str]) -> dict[str, Any]:
    Public = json.loads(Item.public_json)
    Key = json.loads(Item.key_json)
    return {
        "itemId": Item.id,
        "version": Item.version,
        "band": Item.band,
        "lessonNumber": Item.lesson_number,
        "sheet": Item.sheet,
        "challengeId": Item.challenge_id,
        "format": Item.format,
        "title": Item.title,
        "skill": Item.skill,
        "intro": Public.get("intro"),
        "durationSeconds": round(Item.duration_ms / 1000, 1),
        "answerSeconds": round((Item.window_end_ms - Item.window_start_ms) / 1000, 1),
        "maxPoints": Item.max_points,
        "fields": Public.get("fields") or [],
        "answers": Key.get("fields") or {},
        "feedback": Key.get("feedback"),
        "reviewStatus": Item.review_status,
        "reviewedBy": Reviewers.get(Item.reviewed_by_user_id or ""),
        "reviewedAt": _Iso(Item.reviewed_at),
        "reviewNote": Item.review_note,
    }


def ReviewLesson(Db: Session, Version: str | None, Band: str, LessonNumber: int) -> dict[str, Any]:
    Version = Version or _Latest(Db)
    Items = (
        Db.query(BrainSmartItem)
        .filter(BrainSmartItem.version == Version, BrainSmartItem.band == Band, BrainSmartItem.lesson_number == LessonNumber)
        .order_by(BrainSmartItem.sheet)
        .all()
    )
    ReviewerIds = {Item.reviewed_by_user_id for Item in Items if Item.reviewed_by_user_id}
    Reviewers = {Row.id: Row.full_name for Row in Db.query(User).filter(User.id.in_(ReviewerIds)).all()} if ReviewerIds else {}
    return {"version": Version, "band": Band, "lessonNumber": LessonNumber, "items": [_ItemPayload(Db, Item, Reviewers) for Item in Items]}


def Review(Db: Session, Actor: User, Status: str, Note: str | None = None, ItemIds: list[str] | None = None, Version: str | None = None, Band: str | None = None, Lessons: list[int] | None = None) -> dict[str, Any]:
    """Set the review status of items: listed by id, or a whole content band
    of a version (optionally only some lessons)."""
    Status = str(Status or "").upper()
    if Status not in REVIEW_STATUSES:
        api_error(422, "BRAIN_SMART_REVIEW_STATUS", "Choose Approve, Void or Pending.")
    Note = (Note or "").strip() or None
    if Status == content.VOID and (not Note or len(Note) < 5):
        api_error(422, "BRAIN_SMART_VOID_REASON", "Say why this activity is void.")
    Query = Db.query(BrainSmartItem)
    if ItemIds:
        Query = Query.filter(BrainSmartItem.id.in_(ItemIds))
    elif Version and Band:
        Query = Query.filter(BrainSmartItem.version == Version, BrainSmartItem.band == Band)
        if Lessons:
            Query = Query.filter(BrainSmartItem.lesson_number.in_([int(Number) for Number in Lessons]))
        if Status == content.APPROVED:
            # Approving a whole lesson or level never brings back a voided one.
            Query = Query.filter(BrainSmartItem.review_status != content.VOID)
    else:
        api_error(422, "BRAIN_SMART_REVIEW_WHAT", "Choose the activities to review.")
    Items = Query.all()
    At = _Now()
    Changed = 0
    for Item in Items:
        if Item.review_status == Status and (Item.review_note or None) == Note:
            continue
        Before = {"status": Item.review_status, "note": Item.review_note}
        Item.review_status = Status
        Item.review_note = Note
        Item.reviewed_by_user_id = Actor.id if Actor else None
        Item.reviewed_at = At
        Changed += 1
        Db.add(BrainSmartAudit(
            action={content.APPROVED: "ITEM_APPROVED", content.VOID: "ITEM_VOIDED"}.get(Status, "ITEM_PENDING"),
            item_id=Item.id,
            actor_user_id=Actor.id if Actor else None,
            reason=Note,
            before_json=json.dumps(Before),
            after_json=json.dumps({"status": Status, "note": Note}),
        ))
    Db.commit()
    return {"changed": Changed, "matched": len(Items)}


def _WaitingQueries(Db: Session, Version: str):
    Activities = Db.query(BrainSmartItem).filter(BrainSmartItem.version == Version, BrainSmartItem.review_status == content.PENDING)
    Practice = Db.query(BrainSmartPracticeItem).filter(BrainSmartPracticeItem.version == Version, BrainSmartPracticeItem.review_status == content.PENDING)
    return Activities, Practice


def _Version(Db: Session, Version: str | None) -> str:
    Versions = sorted({Row[0] for Row in Db.query(BrainSmartContentVersion.version).all()}, key=content.VersionOrder)
    if not Versions:
        api_error(404, "BRAIN_SMART_NO_CONTENT", "No content version has been imported yet.")
    Version = Version or Versions[-1]
    if Version not in Versions:
        api_error(404, "BRAIN_SMART_VERSION", "That content version doesn't exist.")
    return Version


def WaitingEverywhere(Db: Session, Version: str | None) -> dict[str, Any]:
    """What Approve Everything would approve in a version: every waiting
    activity in every content level and lesson, and every waiting practice
    question. Voided and already approved ones are left as they are."""
    Version = _Version(Db, Version)
    Activities, Practice = _WaitingQueries(Db, Version)
    ByBand = dict(Activities.with_entities(BrainSmartItem.band, func.count(BrainSmartItem.id)).group_by(BrainSmartItem.band).all())
    PracticeByBand = dict(Practice.with_entities(BrainSmartPracticeItem.band, func.count(BrainSmartPracticeItem.id)).group_by(BrainSmartPracticeItem.band).all())
    return {
        "version": Version,
        "activities": int(sum(ByBand.values())),
        "practice": int(sum(PracticeByBand.values())),
        "bands": [{"band": Band, "activities": int(ByBand.get(Band, 0)), "practice": int(PracticeByBand.get(Band, 0))} for Band in levels.BANDS if ByBand.get(Band) or PracticeByBand.get(Band)],
    }


def ApproveEverything(Db: Session, Actor: User, Version: str | None, Practice: bool = True) -> dict[str, Any]:
    """Approve every waiting activity of a version, in every content level and
    lesson, and (unless Practice is False) every waiting practice question.
    Only waiting ones change: a voided activity stays void and an approved one
    keeps its review. Each activity gets its audit row, as one at a time."""
    Version = _Version(Db, Version)
    Activities, PracticeQuery = _WaitingQueries(Db, Version)
    At = _Now()
    ActorId = Actor.id if Actor else None
    Done = 0
    for Item in Activities.all():
        Before = {"status": Item.review_status, "note": Item.review_note}
        Item.review_status = content.APPROVED
        Item.review_note = None
        Item.reviewed_by_user_id = ActorId
        Item.reviewed_at = At
        Done += 1
        Db.add(BrainSmartAudit(
            action="ITEM_APPROVED",
            item_id=Item.id,
            actor_user_id=ActorId,
            reason="Approve Everything",
            before_json=json.dumps(Before),
            after_json=json.dumps({"status": content.APPROVED, "note": None}),
        ))
    PracticeDone = 0
    if Practice:
        for Row in PracticeQuery.all():
            Row.review_status = content.APPROVED
            Row.review_note = None
            Row.reviewed_by_user_id = ActorId
            Row.reviewed_at = At
            PracticeDone += 1
    Db.commit()
    return {"version": Version, "activities": Done, "practice": PracticeDone}


# ---------------------------------------------------------------- preview

def Preview(Db: Session, LevelId: str | None = None, LessonNumber: int | None = None, Sheet: int | None = None, ItemId: str | None = None) -> dict[str, Any]:
    """An activity as a student at that level would get it (extra time
    applied), whatever its review status. Nothing is saved."""
    LevelRow = Db.get(Level, LevelId) if LevelId else None
    if ItemId:
        Item = Db.get(BrainSmartItem, ItemId)
        if Item is None:
            api_error(404, "BRAIN_SMART_NOT_FOUND", "Activity not found.")
    else:
        if LevelRow is None or not LessonNumber or not Sheet:
            api_error(422, "BRAIN_SMART_PREVIEW_WHAT", "Choose a level, lesson and DPS.")
        Band = levels.BandFor(LevelRow.level_code, int(LessonNumber))
        if not Band or not levels.SheetFor(int(Sheet)):
            api_error(404, "BRAIN_SMART_NOT_FOUND", "There is no Brain Smart activity for that DPS.")
        Item = content.ApprovedItem(Db, Band, int(LessonNumber), int(Sheet))
        if Item is None:
            Candidates = (
                Db.query(BrainSmartItem)
                .filter(BrainSmartItem.band == Band, BrainSmartItem.lesson_number == int(LessonNumber), BrainSmartItem.sheet == int(Sheet), BrainSmartItem.review_status != content.VOID)
                .all()
            )
            if not Candidates:
                api_error(404, "BRAIN_SMART_NOT_FOUND", "There is no Brain Smart activity for that DPS.")
            Item = max(Candidates, key=lambda Row: content.VersionOrder(Row.version))
    ExtraWatch, ExtraAnswer = (0, 0)
    if LevelRow is not None:
        from app.services.brain_smart import settings

        ExtraWatch, ExtraAnswer = settings.ExtraTime(Db, LevelRow.id)
    Public = assignments.ApplyExtraTime(content.PublicData(Item), ExtraWatch, ExtraAnswer)
    if LevelRow is not None:
        Public["level"] = LevelRow.level_code
    return {
        "itemId": Item.id,
        "version": Item.version,
        "band": Item.band,
        "reviewStatus": Item.review_status,
        "title": Item.title,
        "skill": Item.skill,
        "intro": Public.get("intro"),
        "levelCode": LevelRow.level_code if LevelRow else Item.band,
        "lessonNumber": Item.lesson_number,
        "dpsNumber": Item.sheet,
        "durationSeconds": round(int(Public.get("duration_ms") or Item.duration_ms) / 1000),
        "extraWatchSeconds": round(ExtraWatch / 1000),
        "extraAnswerSeconds": round(ExtraAnswer / 1000),
        "challenge": Public,
        "spokenIntro": play.SpokenIntro(Item.band, Public),
    }


def PreviewCheck(Db: Session, ItemId: str, Responses: Any) -> dict[str, Any]:
    """Mark a preview's answers. Nothing is saved."""
    Item = Db.get(BrainSmartItem, ItemId)
    if Item is None:
        api_error(404, "BRAIN_SMART_NOT_FOUND", "Activity not found.")
    Public = content.PublicData(Item)
    Key = content.KeyData(Item)
    Clean = grading.CleanResponses(Public, Responses)
    Types = grading.FieldTypes(Public)
    Fields = []
    for Field in Public.get("fields") or []:
        Name = str(Field.get("id"))
        Expected = (Key.get("fields") or {}).get(Name)
        Fields.append({
            "field": Field,
            "given": Clean.get(Name),
            "correct": Expected,
            "right": bool(grading.Score({"fields": {Name: Expected}}, {Name: Clean.get(Name)}, {Name: Types.get(Name, "")})),
        })
    return {
        "attemptId": "preview",
        "assignmentId": "preview",
        "kind": "PREVIEW",
        "title": Item.title,
        "skill": Item.skill,
        "points": grading.Score(Key, Clean, Types),
        "maxPoints": Item.max_points,
        "finishReason": "SUBMITTED",
        "finishedAt": _Iso(_Now()),
        "feedback": Key.get("feedback"),
        "fields": Fields,
        "challenge": Public,
    }
