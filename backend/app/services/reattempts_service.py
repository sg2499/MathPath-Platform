"""Pending re-attempts, for the teacher's and the student's Re-Attempts pages
and the alert on both dashboards.

2026-12-28 (Shailesh: "the students and teachers have to dig deep and go and
see the re-attempts pending so the students are not doing it properly").

Read only. Every sheet comes from the shared state every tracker reads
(dps_chain_state_service), so the alert, the page behind it and the Practice
Tracker always agree. Each sheet that needs a re-attempt is in exactly one
group, and the groups add up to the tracker's "Needs Re-Attempt":

  DO_NOW          the student can start or resume it now (what the alert counts)
  OPENS_LATER     re-assigned with an opening day that has not come yet
  WAITING_ADMIN   all tries used; the admin has to open the next sheet
  NEEDS_TEACHER   no sheet the student can open (closed, or never re-assigned)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy.orm import Session

from app.models import DPS, AssessmentAssignment, AssessmentBlueprint, AssessmentReattemptApproval, Assignment, Lesson, Level, Module, Student, User
from app.services.assessment_engine_service import IsAssessmentOpenAccessStudent
from app.services.dps_chain_state_service import (
    APPROVED_REATTEMPT_IN_PROGRESS,
    APPROVED_REATTEMPT_OPEN,
    AWAITING_APPROVAL,
    BUCKET_NEEDS_REATTEMPT,
    BUCKET_PENDING,
    REATTEMPT_IN_PROGRESS,
    REATTEMPT_OPEN,
    BuildDpsChainIndex,
    ConceptState,
    DpsChainIndex,
)

DO_NOW = "DO_NOW"
OPENS_LATER = "OPENS_LATER"
WAITING_ADMIN = "WAITING_ADMIN"
NEEDS_TEACHER = "NEEDS_TEACHER"

ASSIGN_IT = "ASSIGN_IT"
NEEDS_ADMIN = "NEEDS_ADMIN"

OLD_AFTER_DAYS = 7
_IST = timezone(timedelta(hours=5, minutes=30))
_IN_PROGRESS_STATES = {REATTEMPT_IN_PROGRESS, APPROVED_REATTEMPT_IN_PROGRESS}
_OPEN_STATES = {REATTEMPT_OPEN, APPROVED_REATTEMPT_OPEN}


def _Aware(Value: datetime | None) -> datetime | None:
    if Value is None:
        return None
    return Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)


def _Iso(Value: datetime | None) -> str | None:
    Item = _Aware(Value)
    return Item.isoformat() if Item else None


def _DaysWaiting(Since: datetime | None, Now: datetime) -> int:
    """Whole calendar days in India time, so 'since yesterday' is 1."""
    Start = _Aware(Since)
    if Start is None:
        return 0
    return max(0, (Now.astimezone(_IST).date() - Start.astimezone(_IST).date()).days)


def _ByIds(Db: Session, Model, Ids: Iterable[str | None]) -> dict:
    Wanted = sorted({Item for Item in Ids if Item})
    Found: dict = {}
    for Start in range(0, len(Wanted), 900):
        for Row in Db.query(Model).filter(Model.id.in_(Wanted[Start:Start + 900])).all():
            Found[Row.id] = Row
    return Found


def GroupFor(Concept: ConceptState, Current: Assignment | None, Now: datetime) -> str:
    if Concept.state in _IN_PROGRESS_STATES:
        return DO_NOW
    if Concept.state in _OPEN_STATES:
        if Current is None:
            return NEEDS_TEACHER
        Start, End = _Aware(Current.start_time), _Aware(Current.end_time)
        # The same two checks Start makes (validate_assignment_access).
        if End and Now > End:
            return NEEDS_TEACHER
        if Start and Now < Start:
            return OPENS_LATER
        return DO_NOW
    return WAITING_ADMIN if Concept.state == AWAITING_APPROVAL else NEEDS_TEACHER


def _LevelPlace(LevelItem: Level | None, ModuleItem: Module | None) -> tuple:
    return (
        int(ModuleItem.display_order or 0) if ModuleItem else 0,
        (ModuleItem.module_code or "") if ModuleItem else "",
        int(LevelItem.display_order or 0) if LevelItem else 0,
        (LevelItem.level_code or "") if LevelItem else "",
    )


def _SheetRows(Db: Session, Index: DpsChainIndex, Students: dict[str, Student], Names: dict[str, str], Now: datetime) -> list[dict]:
    Concepts = [Item for Item in Index.concepts.values() if Item.bucket == BUCKET_NEEDS_REATTEMPT and Item.student_id in Students]
    if not Concepts:
        return []
    DpsById = _ByIds(Db, DPS, [Item.dps_id for Item in Concepts])
    Lessons = _ByIds(Db, Lesson, [Item.lesson_id for Item in DpsById.values()])
    Levels = _ByIds(Db, Level, [Item.level_id for Item in Lessons.values()])
    Modules = _ByIds(Db, Module, [Item.module_id for Item in Levels.values()])
    Assignments = _ByIds(Db, Assignment, [Item.current_assignment_id for Item in Concepts])

    Rows = []
    for Concept in Concepts:
        DpsItem = DpsById.get(Concept.dps_id)
        LessonItem = Lessons.get(DpsItem.lesson_id) if DpsItem else None
        LevelItem = Levels.get(LessonItem.level_id) if LessonItem else None
        ModuleItem = Modules.get(LevelItem.module_id) if LevelItem else None
        StudentItem = Students[Concept.student_id]
        Current = Assignments.get(Concept.current_assignment_id)
        Last = Index.latest_completed(Concept)
        Group = GroupFor(Concept, Current, Now)
        # Waiting since: the day the re-attempt sheet was given, or for one
        # that has no sheet yet, the day the last try was submitted.
        LastDone = (Last.submitted_at or Last.started_at) if Last else None
        Since = (Current.created_at if Current else None) if Concept.state in _OPEN_STATES | _IN_PROGRESS_STATES else None
        Since = Since or LastDone or (Current.created_at if Current else None)
        Rows.append({
            "key": Concept.key,
            "group": Group,
            "inProgress": Concept.state in _IN_PROGRESS_STATES,
            "studentId": StudentItem.id,
            "studentName": Names.get(StudentItem.id) or "-",
            "studentCode": StudentItem.student_code,
            "moduleCode": ModuleItem.module_code if ModuleItem else None,
            "moduleName": ModuleItem.module_name if ModuleItem else None,
            "levelCode": LevelItem.level_code if LevelItem else None,
            "levelName": LevelItem.level_name if LevelItem else None,
            "lessonNumber": LessonItem.lesson_number if LessonItem else None,
            "lessonTitle": LessonItem.lesson_title if LessonItem else None,
            "dpsId": Concept.dps_id,
            "dpsNumber": DpsItem.dps_number if DpsItem else None,
            "dpsTitle": DpsItem.dps_title if DpsItem else None,
            "questionCount": DpsItem.default_question_count if DpsItem else None,
            "durationSeconds": DpsItem.default_duration_seconds if DpsItem else None,
            "assignmentId": Concept.current_assignment_id,
            # Only an open attempt can be resumed.
            "attemptId": Concept.current_attempt_id if Concept.state in _IN_PROGRESS_STATES else None,
            "earlierLevel": bool(LevelItem and StudentItem.current_level_id and LevelItem.id != StudentItem.current_level_id),
            "lastAccuracy": round(float(Last.accuracy_percentage or 0)) if Last else None,
            "lastAttemptId": Last.id if Last else None,
            "waitingSince": _Iso(Since),
            "daysWaiting": _DaysWaiting(Since, Now),
            "opensAt": _Iso(Current.start_time) if Group == OPENS_LATER and Current else None,
            "dpsChain": Concept.payload(),
            "_place": _LevelPlace(LevelItem, ModuleItem),
        })
    # Module, level, student, then the longest waiting first.
    Rows.sort(key=lambda Row: (Row["_place"], Row["studentName"].lower(), Row["studentCode"] or "", -Row["daysWaiting"], Row["lessonNumber"] or 0, Row["dpsNumber"] or 0))
    for Row in Rows:
        Row.pop("_place")
    return Rows


def _Totals(Rows: list[dict]) -> dict:
    Ready = [Row for Row in Rows if Row["group"] == DO_NOW]
    return {
        "doNow": len(Ready),
        "students": len({Row["studentId"] for Row in Ready}),
        "overAWeek": sum(1 for Row in Ready if Row["daysWaiting"] > OLD_AFTER_DAYS),
        "oldestDays": max((Row["daysWaiting"] for Row in Ready), default=0),
        "opensLater": sum(1 for Row in Rows if Row["group"] == OPENS_LATER),
        "waitingAdmin": sum(1 for Row in Rows if Row["group"] == WAITING_ADMIN),
        "needsTeacher": sum(1 for Row in Rows if Row["group"] == NEEDS_TEACHER),
        "needsReattempt": len(Rows),
    }


def _LatestApprovals(Db: Session, AssignmentIds: list[str]) -> dict[str, AssessmentReattemptApproval]:
    """The approval each failed assessment is on: the used one if there is
    one, else the newest (as ExistingAssessmentReattemptApprovalForAssignment)."""
    Found: dict[str, AssessmentReattemptApproval] = {}
    if not AssignmentIds:
        return Found
    Floor = datetime.min.replace(tzinfo=timezone.utc)

    def Order(Item: AssessmentReattemptApproval):
        return (Item.used_at is not None, _Aware(Item.used_at) or Floor, Item.approved_at is not None, _Aware(Item.approved_at) or Floor, _Aware(Item.requested_at) or Floor)

    for Item in Db.query(AssessmentReattemptApproval).filter(AssessmentReattemptApproval.assessment_assignment_id.in_(AssignmentIds)).all():
        Known = Found.get(Item.assessment_assignment_id)
        if Known is None or Order(Item) > Order(Known):
            Found[Item.assessment_assignment_id] = Item
    return Found


def AssessmentRows(Db: Session, Students: dict[str, Student], Names: dict[str, str]) -> list[dict]:
    """Assessments below the benchmark whose re-attempt has not been given yet.
    A failed assessment keeps its NEEDS_RE_ATTEMPT status for good, so it is
    its approval, not that status, that says whether anything is still owed."""
    Ids = [StudentId for StudentId, Item in Students.items() if not IsAssessmentOpenAccessStudent(Item)]
    if not Ids:
        return []
    Mine: list[AssessmentAssignment] = []
    for Start in range(0, len(Ids), 900):
        Mine.extend(
            Db.query(AssessmentAssignment)
            .filter(
                AssessmentAssignment.student_id.in_(Ids[Start:Start + 900]),
                AssessmentAssignment.is_active == True,  # noqa: E712
                AssessmentAssignment.status != "CANCELLED",
            )
            .all()
        )
    Failed = [Item for Item in Mine if Item.status == "NEEDS_RE_ATTEMPT"]
    if not Failed:
        return []
    Blueprints = _ByIds(Db, AssessmentBlueprint, [Item.blueprint_id for Item in Mine])
    Levels = _ByIds(Db, Level, [Item.level_id for Item in Blueprints.values()])
    Modules = _ByIds(Db, Module, [Item.module_id for Item in Levels.values()])
    Approvals = _LatestApprovals(Db, [Item.id for Item in Failed])

    def When(Item: AssessmentAssignment) -> datetime:
        return _Aware(Item.assigned_at) or datetime.min.replace(tzinfo=timezone.utc)

    # A newer assessment of the same level replaces the failed one.
    Newest: dict[tuple, AssessmentAssignment] = {}
    for Item in Mine:
        Blueprint = Blueprints.get(Item.blueprint_id)
        Key = (Item.student_id, Blueprint.level_id if Blueprint else Item.blueprint_id)
        Known = Newest.get(Key)
        if Known is None or (When(Item), Item.source_assignment_id == Known.id) > (When(Known), Known.source_assignment_id == Item.id):
            Newest[Key] = Item

    Rows = []
    for Item in Failed:
        Blueprint = Blueprints.get(Item.blueprint_id)
        LevelItem = Levels.get(Blueprint.level_id) if Blueprint else None
        if Newest[(Item.student_id, Blueprint.level_id if Blueprint else Item.blueprint_id)].id != Item.id:
            continue
        Approval = Approvals.get(Item.id)
        if Approval is not None and Approval.used_at is not None:
            continue
        Status = str(Approval.status or "").upper() if Approval is not None else ""
        Group = ASSIGN_IT if Status == "APPROVED" else NEEDS_ADMIN if Status == "REJECTED" else WAITING_ADMIN
        StudentItem = Students[Item.student_id]
        ModuleItem = Modules.get(LevelItem.module_id) if LevelItem else None
        Rows.append({
            "assessmentAssignmentId": Item.id,
            "group": Group,
            "studentId": StudentItem.id,
            "studentName": Names.get(StudentItem.id) or "-",
            "studentCode": StudentItem.student_code,
            "title": Blueprint.title if Blueprint else "Assessment",
            "moduleCode": ModuleItem.module_code if ModuleItem else None,
            "levelId": LevelItem.id if LevelItem else None,
            "levelCode": LevelItem.level_code if LevelItem else None,
            "approvedAt": _Iso(Approval.approved_at) if Approval is not None and Status == "APPROVED" else None,
            "_place": _LevelPlace(LevelItem, ModuleItem),
        })
    Order = {ASSIGN_IT: 0, WAITING_ADMIN: 1, NEEDS_ADMIN: 2}
    Rows.sort(key=lambda Row: (Order[Row["group"]], Row["_place"], Row["studentName"].lower()))
    for Row in Rows:
        Row.pop("_place")
    return Rows


def TeacherReattempts(Db: Session, Students: list[Student], Now: datetime | None = None) -> dict:
    """Every pending re-attempt of these students (the caller passes the
    teacher's own active students), and the two other practice figures the
    teacher dashboard shows, all from the one read."""
    Moment = Now or datetime.now(timezone.utc)
    ById = {Item.id: Item for Item in Students}
    ByLevel: dict[str, list[str]] = {}
    for Item in Students:
        if Item.current_level_id:
            ByLevel.setdefault(Item.current_level_id, []).append(Item.id)
    Index = BuildDpsChainIndex(Db, StudentIds=list(ById), StudentsByLevel=ByLevel)
    Users = _ByIds(Db, User, [Item.user_id for Item in Students])
    Names = {Item.id: Users[Item.user_id].full_name for Item in Students if Item.user_id in Users}
    Rows = _SheetRows(Db, Index, ById, Names, Moment)
    return {
        "summary": {
            **_Totals(Rows),
            "pendingSheets": sum(1 for Item in Index.concepts.values() if Item.bucket == BUCKET_PENDING),
        },
        "rows": Rows,
        "assessments": AssessmentRows(Db, ById, Names),
    }


def StudentReattempts(Db: Session, StudentItem: Student, Now: datetime | None = None) -> dict:
    """The signed-in student's own pending re-attempts."""
    Moment = Now or datetime.now(timezone.utc)
    ById = {StudentItem.id: StudentItem}
    Index = BuildDpsChainIndex(
        Db,
        StudentIds=[StudentItem.id],
        StudentsByLevel={StudentItem.current_level_id: [StudentItem.id]} if StudentItem.current_level_id else {},
    )
    UserItem = Db.get(User, StudentItem.user_id) if StudentItem.user_id else None
    Rows = _SheetRows(Db, Index, ById, {StudentItem.id: UserItem.full_name if UserItem else "-"}, Moment)
    return {
        "summary": _Totals(Rows),
        "rows": Rows,
        # Nothing for the student to do here until the assessment is set; an
        # assigned one already shows on the dashboard and Assessments page. One
        # the admin has turned down is not coming, so it is not mentioned.
        "assessmentsWaiting": sum(1 for Row in AssessmentRows(Db, ById, {}) if Row["group"] != NEEDS_ADMIN),
    }
