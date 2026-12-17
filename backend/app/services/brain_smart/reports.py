"""Brain Smart reports (the client's D5, D6, E6, E7).

Admin results (E6): every activity a student has, filtered by centre, level
or content band, teacher, student, lesson, the date of the first score and
status; per student and per round, with an Excel export that carries the
activity ID and content version. Demo accounts stay out, following the admin
Show Demo switch (E7). Totals use each activity's real maximum (D6).

Parent report (D5): a compact line for the report's level: activities done
out of those unlocked, points out of the maximum, and the skills practised.
No ability ratings.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import Level, Student, Teacher, User
from app.models.brain_smart import BrainSmartAssignment, BrainSmartAudit
from app.models.payments import PaymentCentre
from app.services.birthday_service import INDIA
from app.services.brain_smart import assignments, levels, play
from app.services.demo_students import RealStudentsClause

UI_LIMIT = 1000
EXCEL_LIMIT = 50000
STATUSES = ("ALL", "DONE", "NOT_PLAYED", "STOPPED_EARLY")


def _Day(Text: str | None, Name: str) -> date | None:
    if not Text:
        return None
    try:
        return date.fromisoformat(str(Text)[:10])
    except ValueError:
        api_error(422, "BRAIN_SMART_REPORT_DATE", f"{Name} date is not a date.")


def _India(Value: datetime | None) -> datetime | None:
    Value = play._Aware(Value)
    return Value.astimezone(INDIA) if Value else None


def _BandOptions(Db: Session) -> list[str]:
    """Content bands to filter by, with Bridge's BRG after PL-1 (B3)."""
    Out = []
    for Band in levels.BandsWithContent(Db):
        Out.append(Band)
        if Band == levels.BandFor(levels.BRIDGE_LEVEL, 1):
            Out.append(levels.BRIDGE_LABEL)
    return Out


def Options(Db: Session) -> dict[str, Any]:
    """What the report can be filtered by."""
    Centres = Db.query(PaymentCentre).filter(PaymentCentre.is_active.is_(True)).order_by(PaymentCentre.display_order, PaymentCentre.name).all()
    LevelRows = [Row for Row in Db.query(Level).filter(Level.is_active.is_(True)).order_by(Level.display_order, Level.level_code).all() if levels.IsMapped(Row.level_code)]
    Teachers = (
        Db.query(Teacher, User)
        .join(User, User.id == Teacher.user_id)
        .filter(Teacher.is_active.is_(True))
        .order_by(User.full_name)
        .all()
    )
    return {
        "centres": [{"id": Row.id, "name": Row.name} for Row in Centres],
        "levels": [{"id": Row.id, "code": Row.level_code} for Row in LevelRows],
        "bands": _BandOptions(Db),
        "teachers": [{"id": TeacherItem.id, "name": UserItem.full_name} for TeacherItem, UserItem in Teachers],
        "statuses": list(STATUSES),
    }


def _Students(Db: Session, CentreId: str | None, TeacherId: str | None, Search: str | None) -> list[tuple[Student, User]]:
    Query = (
        Db.query(Student, User)
        .join(User, User.id == Student.user_id)
        .filter(Student.is_active.is_(True), RealStudentsClause(Db))
    )
    if CentreId:
        Query = Query.filter(Student.centre_id == CentreId)
    if TeacherId:
        TeacherItem = Db.get(Teacher, TeacherId)
        if TeacherItem is None:
            api_error(404, "TEACHER_NOT_FOUND", "Teacher not found.")
        TeacherUser = Db.get(User, TeacherItem.user_id)
        Query = Query.filter(or_(Student.teacher_id == TeacherItem.id, Student.teacher == (TeacherUser.full_name if TeacherUser else "\0")))
    Term = " ".join(str(Search or "").split())[:80]
    if Term:
        Like = f"%{Term}%"
        Query = Query.filter(or_(Student.student_code.ilike(Like), User.full_name.ilike(Like)))
    return Query.order_by(Student.student_code).all()


def Report(
    Db: Session,
    CentreId: str | None = None,
    LevelId: str | None = None,
    Band: str | None = None,
    TeacherId: str | None = None,
    Search: str | None = None,
    Lesson: int | None = None,
    Start: str | None = None,
    End: str | None = None,
    Status: str | None = None,
    Limit: int = UI_LIMIT,
) -> dict[str, Any]:
    Status = (Status or "ALL").upper()
    if Status not in STATUSES:
        api_error(422, "BRAIN_SMART_REPORT_STATUS", "Choose a status.")
    if Band and Band not in levels.BANDS and Band != levels.BRIDGE_LABEL:
        api_error(422, "BRAIN_SMART_BAND", "Choose a content level.")
    StartDay, EndDay = _Day(Start, "Start"), _Day(End, "End")
    People = _Students(Db, CentreId, TeacherId, Search)
    Students_ = [StudentItem for StudentItem, _ in People]
    # Rounds unlocked before Brain Smart reached these students' screens
    # (back-filled DPS) are made now, so the report counts them too.
    assignments.EnsureForStudents(Db, Students_)
    Names = {StudentItem.id: UserItem.full_name for StudentItem, UserItem in People}
    ById = {StudentItem.id: StudentItem for StudentItem in Students_}
    Rows: list[BrainSmartAssignment] = []
    Ids = list(ById)
    for Index in range(0, len(Ids), 400):
        Query = Db.query(BrainSmartAssignment).filter(BrainSmartAssignment.student_id.in_(Ids[Index:Index + 400]), BrainSmartAssignment.withdrawn_at.is_(None))
        if LevelId:
            Query = Query.filter(BrainSmartAssignment.level_id == LevelId)
        if Band == levels.BRIDGE_LABEL:
            # Bridge's own name for its PL-1 content (B3)
            Query = Query.filter(BrainSmartAssignment.level_code == levels.BRIDGE_LEVEL)
        elif Band:
            Query = Query.filter(BrainSmartAssignment.band == Band)
            if Band == levels.BandFor(levels.BRIDGE_LEVEL, 1):
                Query = Query.filter(BrainSmartAssignment.level_code != levels.BRIDGE_LEVEL)
        if Lesson:
            Query = Query.filter(BrainSmartAssignment.lesson_number == int(Lesson))
        Rows.extend(Query.all())
    Attempts = play._Attempts(Db, [Row.id for Row in Rows])
    # Resets are few: read them all rather than list every activity in SQL.
    Wanted = {Row.id for Row in Rows}
    Resets = Counter(
        Row[0] for Row in Db.query(BrainSmartAudit.assignment_id).filter(BrainSmartAudit.action == "RESET").all() if Row[0] in Wanted
    ) if Rows else Counter()
    Centres = {Row.id: Row.name for Row in Db.query(PaymentCentre).all()}
    TeacherNames = {TeacherItem.id: UserItem.full_name for TeacherItem, UserItem in Db.query(Teacher, User).join(User, User.id == Teacher.user_id).all()}

    Out = []
    for Assignment in Rows:
        Tries = Attempts.get(Assignment.id, [])
        Counted = play.FirstMarked(Tries)
        Played = _India(Counted.finished_at) if Counted else None
        Early = bool(Counted is not None and Counted.finish_reason == "INTERRUPTED")
        if Status == "DONE" and Counted is None:
            continue
        if Status == "NOT_PLAYED" and Counted is not None:
            continue
        if Status == "STOPPED_EARLY" and not Early:
            continue
        if StartDay or EndDay:
            if Played is None:
                continue
            if StartDay and Played.date() < StartDay:
                continue
            if EndDay and Played.date() > EndDay:
                continue
        StudentItem = ById[Assignment.student_id]
        Open = any(Try.kind == play.SCORED and Try.status in (play.IN_PROGRESS, play.INTERRUPTED) for Try in Tries)
        Out.append({
            "assignmentId": Assignment.id,
            "studentId": StudentItem.id,
            "studentCode": StudentItem.student_code,
            "studentName": Names.get(StudentItem.id) or StudentItem.student_code,
            "centre": Centres.get(StudentItem.centre_id or "", ""),
            "teacher": TeacherNames.get(StudentItem.teacher_id or "", "") or (StudentItem.teacher or ""),
            "levelCode": Assignment.level_code,
            "band": levels.BandLabel(Assignment.level_code, Assignment.band),
            "lessonNumber": Assignment.lesson_number,
            "dpsNumber": Assignment.dps_number,
            "title": Assignment.title,
            "skill": Assignment.skill,
            "challengeId": Assignment.challenge_id,
            "version": Assignment.version,
            "unlockedAt": play._Iso(Assignment.unlocked_at),
            "status": "DONE" if Counted else ("STOPPED" if Open else "NOT_PLAYED"),
            "points": Counted.points if Counted else None,
            "maxPoints": Assignment.max_points,
            "finishReason": Counted.finish_reason if Counted else None,
            "playedAt": play._Iso(Counted.finished_at) if Counted else None,
            "practiceCount": sum(1 for Try in Tries if Try.kind == play.PRACTICE and Try.status == play.MARKED),
            "resets": Resets.get(Assignment.id, 0),
        })
    Out.sort(key=lambda Row: (Row["studentCode"], Row["levelCode"], Row["lessonNumber"], Row["dpsNumber"]))

    ByStudent: dict[str, dict[str, Any]] = {}
    for Row in Out:
        Entry = ByStudent.setdefault(Row["studentId"], {
            "studentId": Row["studentId"], "studentCode": Row["studentCode"], "studentName": Row["studentName"],
            "centre": Row["centre"], "teacher": Row["teacher"], "levelCode": Row["levelCode"],
            "rounds": 0, "done": 0, "points": 0.0, "maxPoints": 0, "stoppedEarly": 0, "resets": 0, "lastPlayedAt": None,
        })
        Entry["rounds"] += 1
        Entry["resets"] += Row["resets"]
        Entry["levelCode"] = Row["levelCode"]
        if Row["status"] == "DONE":
            Entry["done"] += 1
            Entry["points"] += float(Row["points"] or 0)
            Entry["maxPoints"] += int(Row["maxPoints"] or 0)
            if Row["finishReason"] == "INTERRUPTED":
                Entry["stoppedEarly"] += 1
            if Row["playedAt"] and (Entry["lastPlayedAt"] is None or Row["playedAt"] > Entry["lastPlayedAt"]):
                Entry["lastPlayedAt"] = Row["playedAt"]
    Done = [Row for Row in Out if Row["status"] == "DONE"]
    return {
        "totals": {
            "students": len(ByStudent),
            "rounds": len(Out),
            "done": len(Done),
            "points": sum(float(Row["points"] or 0) for Row in Done),
            "maxPoints": sum(int(Row["maxPoints"] or 0) for Row in Done),
            "stoppedEarly": sum(1 for Row in Done if Row["finishReason"] == "INTERRUPTED"),
            "resets": sum(Row["resets"] for Row in Out),
        },
        "students": list(ByStudent.values()),
        "rounds": Out[:Limit],
        "truncated": len(Out) > Limit,
    }


# ---------------------------------------------------------------- Excel

STATUS_TEXT = {"DONE": "Done", "NOT_PLAYED": "Not played", "STOPPED": "Stopped before the end"}
HOW_TEXT = {"SUBMITTED": "Submitted", "TIME_UP": "Time ran out", "INTERRUPTED": "Stopped early, marked as it stood"}

STUDENT_COLUMNS = [
    ("Student", 26), ("Student ID", 14), ("Centre", 14), ("Teacher", 22), ("Level", 10), ("Activities", 11),
    ("Done", 8), ("Points", 9), ("Out Of", 9), ("Stopped Early", 14), ("Resets", 8), ("Last Played", 18),
]
ROUND_COLUMNS = [
    ("Student", 26), ("Student ID", 14), ("Centre", 14), ("Teacher", 22), ("Level", 10), ("Content", 9), ("Lesson", 8), ("DPS", 6),
    ("Activity", 26), ("Skill", 22), ("Activity ID", 38), ("Version", 9), ("Unlocked", 18), ("Status", 20),
    ("First Score", 11), ("Out Of", 8), ("How It Ended", 28), ("Played", 18), ("Practice Rounds", 15), ("Resets", 8),
]


def _Excel(Value: str | None):
    Moment = _India(datetime.fromisoformat(Value)) if Value else None
    return Moment.replace(tzinfo=None) if Moment else None


def _Header(Sheet, Columns: list[tuple[str, int]]):
    Fill = PatternFill("solid", fgColor="E8EAF6")
    Cells = []
    for Index, (Name, Width) in enumerate(Columns, start=1):
        Cell = WriteOnlyCell(Sheet, value=Name)
        Cell.font = Font(bold=True)
        Cell.fill = Fill
        Cell.alignment = Alignment(vertical="center")
        Cells.append(Cell)
        Sheet.column_dimensions[get_column_letter(Index)].width = Width
    Sheet.freeze_panes = "A2"
    Sheet.append(Cells)


def _Row(Sheet, Values: list, DateColumns: tuple[int, ...]):
    Cells = []
    for Index, Value in enumerate(Values, start=1):
        if Index in DateColumns and Value is not None:
            Cell = WriteOnlyCell(Sheet, value=Value)
            Cell.number_format = "DD MMM YYYY, HH:MM"
            Cells.append(Cell)
        else:
            Cells.append(Value)
    Sheet.append(Cells)


def BuildWorkbook(Data: dict[str, Any]) -> bytes:
    """Write-only (streamed), so tens of thousands of rounds stay quick."""
    Book = Workbook(write_only=True)
    Students_ = Book.create_sheet("Students")
    _Header(Students_, STUDENT_COLUMNS)
    for Row in Data["students"]:
        _Row(Students_, [
            Row["studentName"], Row["studentCode"], Row["centre"], Row["teacher"], Row["levelCode"], Row["rounds"],
            Row["done"], Row["points"], Row["maxPoints"], Row["stoppedEarly"], Row["resets"], _Excel(Row["lastPlayedAt"]),
        ], (12,))
    Rounds = Book.create_sheet("Rounds")
    _Header(Rounds, ROUND_COLUMNS)
    for Row in Data["rounds"]:
        _Row(Rounds, [
            Row["studentName"], Row["studentCode"], Row["centre"], Row["teacher"], Row["levelCode"], Row["band"], Row["lessonNumber"], Row["dpsNumber"],
            Row["title"], Row["skill"] or "", Row["challengeId"], Row["version"], _Excel(Row["unlockedAt"]), STATUS_TEXT.get(Row["status"], Row["status"]),
            Row["points"], Row["maxPoints"], HOW_TEXT.get(Row["finishReason"] or "", ""), _Excel(Row["playedAt"]), Row["practiceCount"], Row["resets"],
        ], (13, 18))
    Out = BytesIO()
    Book.save(Out)
    return Out.getvalue()


# ---------------------------------------------------------------- review register

REGISTER_ACTIVITY_COLUMNS = [("Version", 9), ("Content Level", 12), ("Lesson", 8), ("DPS", 6), ("Activity ID", 36), ("Activity", 26),
                             ("Skill", 24), ("Question", 48), ("Answer", 24), ("Status", 11), ("Reviewed By", 22), ("Reviewed On", 20), ("Note", 30)]
REGISTER_PRACTICE_COLUMNS = [("Version", 9), ("Content Level", 12), ("Set", 12), ("Item ID", 18), ("Letter", 7), ("Question", 52), ("Answer", 24),
                             ("Hint", 36), ("Topic", 18), ("Status", 11), ("Reviewed By", 22), ("Reviewed On", 20), ("Note", 30)]
REVIEW_TEXT = {"APPROVED": "Approved", "PENDING": "Waiting", "VOID": "Void"}


def _Answer(Public: dict[str, Any], Key: dict[str, Any]) -> str:
    """Each field's answer as the student would see it (choice labels, the
    main typed answer, numbers, orders)."""
    Parts = []
    for Field in Public.get("fields") or []:
        Want = (Key.get("fields") or {}).get(Field.get("id"))
        if Field.get("type") == "single_choice":
            Want = next((Option.get("label") for Option in Field.get("options") or [] if Option.get("id") == Want), Want)
        elif Field.get("type") == "short_text" and isinstance(Want, list):
            Want = " / ".join(str(Item) for Item in Want)
        elif isinstance(Want, list):
            Labels = {Token.get("id"): Token.get("label") for Token in Field.get("tokens") or []}
            Want = ", ".join(str(Labels.get(Item, Item)) for Item in Want)
        Parts.append(str(Want))
    return "; ".join(Parts)


def BuildRegister(Db: Session, Version: str | None) -> bytes:
    """The review register for one content version (the newest if none is
    named): every activity and practice question with its answer and who
    approved or voided it, and when. Review evidence by version and item ID."""
    import json as _json
    from app.models.brain_smart import BrainSmartContentVersion, BrainSmartItem, BrainSmartPracticeItem
    from app.services.brain_smart import content
    Versions = sorted((Row.version for Row in Db.query(BrainSmartContentVersion.version).all()), key=content.VersionOrder)
    Version = Version or (Versions[-1] if Versions else None)
    if Version not in Versions:
        api_error(404, "BRAIN_SMART_VERSION", "That content version was not found.")
    Items = Db.query(BrainSmartItem).filter(BrainSmartItem.version == Version).order_by(BrainSmartItem.band, BrainSmartItem.lesson_number, BrainSmartItem.sheet).all()
    Practice = Db.query(BrainSmartPracticeItem).filter(BrainSmartPracticeItem.version == Version).order_by(BrainSmartPracticeItem.band, BrainSmartPracticeItem.set_code, BrainSmartPracticeItem.position).all()
    People = {Row.id: Row.full_name for Row in Db.query(User).filter(User.id.in_({Row.reviewed_by_user_id for Row in [*Items, *Practice] if Row.reviewed_by_user_id})).all()}
    Order = {Band: Index for Index, Band in enumerate(levels.BANDS)}
    Book = Workbook(write_only=True)
    Sheet = Book.create_sheet("Activities")
    _Header(Sheet, REGISTER_ACTIVITY_COLUMNS)
    for Row in sorted(Items, key=lambda Row: (Order.get(Row.band, 99), Row.lesson_number, Row.sheet)):
        Public, Key = _json.loads(Row.public_json), _json.loads(Row.key_json)
        _Row(Sheet, [Row.version, Row.band, Row.lesson_number, Row.sheet, Row.challenge_id, Row.title, Row.skill or "", Public.get("question") or "",
                     _Answer(Public, Key), REVIEW_TEXT.get(Row.review_status, Row.review_status), People.get(Row.reviewed_by_user_id or "", ""),
                     _Excel(play._Iso(Row.reviewed_at)), Row.review_note or ""], (12,))
    Sheet = Book.create_sheet("Practice")
    _Header(Sheet, REGISTER_PRACTICE_COLUMNS)
    for Row in sorted(Practice, key=lambda Row: (Order.get(Row.band, 99), Row.set_code, Row.position)):
        Public, Key = _json.loads(Row.public_json), _json.loads(Row.key_json)
        _Row(Sheet, [Row.version, Row.band, Row.set_title, Row.item_code, Row.label or "", Public.get("prompt") or "", _Answer(Public, Key),
                     Key.get("hint") or "", Row.topic or "", REVIEW_TEXT.get(Row.review_status, Row.review_status),
                     People.get(Row.reviewed_by_user_id or "", ""), _Excel(play._Iso(Row.reviewed_at)), Row.review_note or ""], (12,))
    Out = BytesIO()
    Book.save(Out)
    return Out.getvalue()


# ---------------------------------------------------------------- parent report

def ParentSummary(Db: Session, StudentId: str | None, LevelCode: str | None) -> dict[str, Any] | None:
    """For the parent report's level: done of unlocked, points of the
    maximum, skills practised (most played first). None when the student has
    no Brain Smart activity at that level, so the report stays as it was."""
    if not StudentId or not LevelCode:
        return None
    StudentItem = Db.get(Student, StudentId)
    if StudentItem is None:
        return None
    assignments.EnsureForStudents(Db, [StudentItem])
    Rows = (
        Db.query(BrainSmartAssignment)
        .filter(BrainSmartAssignment.student_id == StudentId, BrainSmartAssignment.level_code == str(LevelCode), BrainSmartAssignment.withdrawn_at.is_(None))
        .all()
    )
    if not Rows:
        return None
    Attempts = play._Attempts(Db, [Row.id for Row in Rows])
    Done = 0
    Points = 0.0
    MaxPoints = 0
    Skills: Counter = Counter()
    for Row in Rows:
        Counted = play.FirstMarked(Attempts.get(Row.id, []))
        if Counted is None:
            continue
        Done += 1
        Points += float(Counted.points or 0)
        MaxPoints += int(Counted.max_points or Row.max_points)
        if Row.skill:
            Skills[Row.skill] += 1
    return {
        "levelCode": str(LevelCode),
        "available": len(Rows),
        "done": Done,
        "points": Points,
        "maxPoints": MaxPoints,
        "skills": [Name for Name, _ in Skills.most_common()],
    }
