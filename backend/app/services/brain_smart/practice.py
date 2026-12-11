"""The optional practice library (the client's G6; the updated pack's full A-Z
alphabet for each content level and the science sets, with hints).

Students practise the questions of their own level's content band, untimed,
with a hint on request. Practice is never scored and never touches a
student's Brain Smart activities; the page only ticks the questions a child
has got right. Like the activities, a question reaches students only once an
admin has approved it, and the newest approved version of each question is
the one shown.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import Level, Student, User
from app.models.brain_smart import BrainSmartPracticeAnswer, BrainSmartPracticeItem
from app.services.brain_smart import content, grading, levels, play

STATUSES = (content.APPROVED, content.PENDING, content.VOID)


def _Band(Db: Session, StudentItem: Student) -> str | None:
    LevelItem = Db.get(Level, StudentItem.current_level_id) if StudentItem.current_level_id else None
    return levels.BandFor(LevelItem.level_code, 1) if LevelItem else None


def _Newest(Rows: list[BrainSmartPracticeItem]) -> list[BrainSmartPracticeItem]:
    """One row per question: the newest version of each."""
    Best: dict[str, BrainSmartPracticeItem] = {}
    for Row in Rows:
        if Row.item_code not in Best or content.VersionOrder(Row.version) > content.VersionOrder(Best[Row.item_code].version):
            Best[Row.item_code] = Row
    return sorted(Best.values(), key=lambda Row: (Row.set_code, Row.position, Row.item_code))


def _Approved(Db: Session, Band: str) -> list[BrainSmartPracticeItem]:
    return _Newest(
        Db.query(BrainSmartPracticeItem)
        .filter(BrainSmartPracticeItem.band == Band, BrainSmartPracticeItem.review_status == content.APPROVED)
        .all()
    )


def Library(Db: Session, StudentItem: Student) -> dict[str, Any]:
    Band = _Band(Db, StudentItem)
    Items = _Approved(Db, Band) if Band else []
    Done = {
        Row.item_code: Row
        for Row in Db.query(BrainSmartPracticeAnswer).filter(BrainSmartPracticeAnswer.student_id == StudentItem.id).all()
    } if Items else {}
    Sets: dict[str, dict[str, Any]] = {}
    for Item in Items:
        Set = Sets.setdefault(Item.set_code, {"code": Item.set_code, "title": Item.set_title, "items": [], "right": 0})
        Answer = Done.get(Item.item_code)
        Right = bool(Answer and Answer.right_at)
        Set["right"] += Right
        Set["items"].append({
            "id": Item.item_code,
            "label": Item.label,
            "topic": Item.topic,
            "skill": Item.skill,
            "right": Right,
            "tried": bool(Answer),
        })
    return {"available": bool(Items), "band": Band, "sets": list(Sets.values())}


def _Item(Db: Session, StudentItem: Student, ItemCode: str) -> BrainSmartPracticeItem:
    Band = _Band(Db, StudentItem)
    Rows = [Row for Row in _Approved(Db, Band) if Row.item_code == ItemCode] if Band else []
    if not Rows:
        api_error(404, "BRAIN_SMART_PRACTICE_NOT_FOUND", "This practice question was not found.")
    return Rows[0]


def Question(Db: Session, StudentItem: Student, ItemCode: str) -> dict[str, Any]:
    """What the page shows: the question only. No answer, hint or
    explanation."""
    Item = _Item(Db, StudentItem, ItemCode)
    Public = content.PublicData(Item)
    Key = content.KeyData(Item)
    return {
        "id": Item.item_code,
        "set": Item.set_code,
        "setTitle": Item.set_title,
        "label": Item.label,
        "topic": Item.topic,
        "skill": Item.skill,
        "hasHint": bool(Key.get("hint")),
        "question": Public,
    }


def Hint(Db: Session, StudentItem: Student, ItemCode: str) -> dict[str, Any]:
    Item = _Item(Db, StudentItem, ItemCode)
    return {"hint": content.KeyData(Item).get("hint")}


def Check(Db: Session, StudentItem: Student, ItemCode: str, Responses: Any) -> dict[str, Any]:
    """Mark one practice answer and tick it if right. Never a score."""
    Item = _Item(Db, StudentItem, ItemCode)
    Public = content.PublicData(Item)
    Key = content.KeyData(Item)
    Clean = grading.CleanResponses(Public, Responses)
    Types = grading.FieldTypes(Public)
    Points = grading.Score(Key, Clean, Types)
    # Marking gives a point per field, so "right" means every field right.
    Max = len(Key.get("fields") or {}) or 1
    Right = Points >= Max
    At = play.Now()
    Row = (
        Db.query(BrainSmartPracticeAnswer)
        .filter(BrainSmartPracticeAnswer.student_id == StudentItem.id, BrainSmartPracticeAnswer.item_code == Item.item_code)
        .first()
    )
    if Row is None:
        Row = BrainSmartPracticeAnswer(student_id=StudentItem.id, item_code=Item.item_code, tries=0, last_at=At)
        Db.add(Row)
    Row.tries = int(Row.tries or 0) + 1
    Row.last_at = At
    if Right and Row.right_at is None:
        Row.right_at = At
    Db.commit()
    Fields = []
    for Field in Public.get("fields") or []:
        Name = str(Field.get("id"))
        Expected = (Key.get("fields") or {}).get(Name)
        Fields.append({
            "field": Field,
            "given": Clean.get(Name),
            # Short answers: the main accepted answer only.
            "correct": Expected[0] if Field.get("type") == "short_text" and isinstance(Expected, list) and Expected else Expected,
            "right": bool(grading.Score({"fields": {Name: Expected}}, {Name: Clean.get(Name)}, {Name: Types.get(Name, "")})),
        })
    return {"right": Right, "points": Points, "maxPoints": Max, "fields": Fields, "explanation": Key.get("explanation") or Key.get("feedback")}


# ---------------------------------------------------------------- admin review

def ReviewList(Db: Session, Version: str | None, Band: str) -> dict[str, Any]:
    if Band not in levels.BANDS:
        api_error(422, "BRAIN_SMART_BAND", "Choose a content level.")
    Versions = sorted({Row[0] for Row in Db.query(BrainSmartPracticeItem.version).distinct().all()}, key=content.VersionOrder)
    Version = Version or (Versions[-1] if Versions else None)
    Rows = (
        Db.query(BrainSmartPracticeItem)
        .filter(BrainSmartPracticeItem.version == Version, BrainSmartPracticeItem.band == Band)
        .order_by(BrainSmartPracticeItem.set_code, BrainSmartPracticeItem.position)
        .all()
    ) if Version else []
    Names = {Row.id: Row.full_name for Row in Db.query(User).filter(User.id.in_({Row.reviewed_by_user_id for Row in Rows if Row.reviewed_by_user_id})).all()} if Rows else {}
    Out = []
    for Row in Rows:
        Key = content.KeyData(Row)
        Public = content.PublicData(Row)
        Out.append({
            "itemId": Row.id,
            "code": Row.item_code,
            "set": Row.set_code,
            "setTitle": Row.set_title,
            "label": Row.label,
            "topic": Row.topic,
            "question": Public,
            "answers": Key.get("fields") or {},
            "hint": Key.get("hint"),
            "explanation": Key.get("explanation") or Key.get("feedback"),
            "reviewStatus": Row.review_status,
            "reviewedBy": Names.get(Row.reviewed_by_user_id or ""),
            "reviewedAt": play._Iso(Row.reviewed_at),
            "reviewNote": Row.review_note,
        })
    return {"versions": Versions, "version": Version, "band": Band, "items": Out}


def Review(Db: Session, Actor: User | None, Status: str, Note: str | None = None, ItemIds: list[str] | None = None, Version: str | None = None, Band: str | None = None) -> dict[str, Any]:
    Status = str(Status or "").upper()
    if Status not in STATUSES:
        api_error(422, "BRAIN_SMART_REVIEW_STATUS", "Choose Approve, Void or Pending.")
    Note = " ".join(str(Note or "").split()) or None
    if Status == content.VOID and (not Note or len(Note) < 5):
        api_error(422, "BRAIN_SMART_VOID_REASON", "Say why this question is void.")
    Query = Db.query(BrainSmartPracticeItem)
    if ItemIds:
        Query = Query.filter(BrainSmartPracticeItem.id.in_(ItemIds))
    elif Version and Band:
        Query = Query.filter(BrainSmartPracticeItem.version == Version, BrainSmartPracticeItem.band == Band)
        if Status == content.APPROVED:
            Query = Query.filter(BrainSmartPracticeItem.review_status != content.VOID)
    else:
        api_error(422, "BRAIN_SMART_REVIEW_WHAT", "Choose the questions to review.")
    At = play.Now()
    Changed = 0
    for Row in Query.all():
        if Row.review_status == Status and (Row.review_note or None) == Note:
            continue
        Row.review_status = Status
        Row.review_note = Note
        Row.reviewed_by_user_id = Actor.id if Actor else None
        Row.reviewed_at = At
        Changed += 1
    Db.commit()
    return {"changed": Changed}
