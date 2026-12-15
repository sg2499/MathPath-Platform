"""Learning events -> WhatsApp messages (2026-12-01, WhatsApp Release 2).

The 8 learning templates approved on 29 Nov. Parents hear only what needs
their attention:

  practice_sheet_not_cleared     a sheet submitted below 70% whose automatic
                                 re-attempt has just opened
  practice_sheet_tries_used      still below 70% after the last automatic
                                 re-attempt (the teacher decides next)
  assessment_assigned            a level assessment assigned, or its date or
                                 time changed
  assessment_reattempt_assigned  the same, for an approved re-attempt
  assessment_cleared             a submitted assessment at 70% or more
  assessment_not_cleared         a submitted assessment below 70%
  mock_below_benchmark           a submitted mock below the Settings benchmark
  level_promoted                 a promotion recorded

Not sent: cleared sheets, mocks at or above the benchmark, the Annual
Competition, rewards, badges and logins.

Each function is called once per event from the code that records it (inside
that code's own one-time claim, so a repeat never re-sends), queues rows in the
outbox in the same transaction, and runs inside its own savepoint that catches
every error: WhatsApp can never stop a submission, an assignment or a
promotion from being saved. The test account (open access) and demo students
are never messaged.
"""
from __future__ import annotations

import logging

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.models import (
    DPS,
    AssessmentAssignment,
    AssessmentAttempt,
    AssessmentBlueprint,
    Attempt,
    CompetitionMockAttempt,
    CompetitionMockExam,
    Lesson,
    Level,
    Student,
    StudentLevelPromotion,
)
from app.services.whatsapp import outbox
from app.services.whatsapp.events import DayText, TimeText, _Base, _Safely

logger = logging.getLogger(__name__)

PRACTICE_CLEARING_PERCENT = 70


def _Number(Value) -> str:
    """86.0 -> '86', 87.5 -> '87.5'."""
    try:
        Number = float(Value or 0)
    except (TypeError, ValueError):
        return "0"
    Rounded = round(Number, 1)
    return str(int(Rounded)) if Rounded == int(Rounded) else f"{Rounded:.1f}"


def _Percent(Value) -> str:
    try:
        return str(int(round(float(Value or 0))))
    except (TypeError, ValueError):
        return "0"


def _LevelName(LevelRow: Level | None) -> str:
    if LevelRow is None:
        return ""
    return (LevelRow.level_name or LevelRow.level_code or "").strip()


def _OpenAccess(StudentRow: Student) -> bool:
    try:
        from app.services.assessment_engine_service import IsAssessmentOpenAccessStudent

        return bool(IsAssessmentOpenAccessStudent(StudentRow))
    except Exception:
        return False


def _Student(Db: Session, StudentId: str | None) -> Student | None:
    """The student to tell the parent about: never an open-access, inactive
    (2026-12-09) or demo student (the outbox leaves demo students out)."""
    StudentRow = Db.get(Student, StudentId) if StudentId else None
    if StudentRow is None or not StudentRow.is_active or _OpenAccess(StudentRow):
        return None
    return StudentRow


# ---------------------------------------------------------------------------
# Practice sheets
# ---------------------------------------------------------------------------

def _SheetName(Db: Session, DpsRow: DPS | None) -> tuple[str, Level | None]:
    if DpsRow is None:
        return "", None
    LessonRow = Db.get(Lesson, DpsRow.lesson_id) if DpsRow.lesson_id else None
    LevelRow = Db.get(Level, LessonRow.level_id) if LessonRow is not None and LessonRow.level_id else None
    Parts = []
    if LessonRow is not None and LessonRow.lesson_number is not None:
        Parts.append(f"Lesson {LessonRow.lesson_number}")
    if DpsRow.dps_number is not None:
        Parts.append(f"DPS {DpsRow.dps_number}")
    Name = ", ".join(Parts) or "Practice sheet"
    if (DpsRow.dps_title or "").strip():
        Name = f"{Name}: {DpsRow.dps_title.strip()}"
    return Name[:160], LevelRow


def PracticeSubmitted(Db: Session, AttemptRow: Attempt, RetryAssignment) -> None:
    """Called once per graded practice attempt
    (attempt_service._process_attempt_notification_side_effects)."""

    def Work() -> None:
        from app.services.attempt_chain_service import (
            BENCHMARK_STATUS_MANUAL_INTERVENTION_REQUIRED,
            BENCHMARK_STATUS_NEEDS_REATTEMPT,
            BuildAttemptLabel,
        )

        Status = getattr(AttemptRow, "benchmark_status", None)
        if Status not in {BENCHMARK_STATUS_NEEDS_REATTEMPT, BENCHMARK_STATUS_MANUAL_INTERVENTION_REQUIRED}:
            return  # cleared (or not graded): nothing for parents
        StudentRow = _Student(Db, AttemptRow.student_id)
        if StudentRow is None:
            return
        SheetName, LevelRow = _SheetName(Db, Db.get(DPS, AttemptRow.dps_id) if AttemptRow.dps_id else None)
        Base = {**_Base(StudentRow), "sheet_name": SheetName, "level": _LevelName(LevelRow)}
        if Status == BENCHMARK_STATUS_NEEDS_REATTEMPT:
            # "A re-attempt is now open": only when one really was opened.
            if RetryAssignment is None:
                return
            Total = int(AttemptRow.correct_count or 0) + int(AttemptRow.wrong_count or 0) + int(AttemptRow.unanswered_count or 0)
            outbox.Enqueue(
                Db, "practice_sheet_not_cleared", StudentRow,
                {**Base, "attempt_label": BuildAttemptLabel(AttemptRow.attempt_number), "date": DayText(AttemptRow.submitted_at),
                 "correct": str(int(AttemptRow.correct_count or 0)), "total": str(Total), "accuracy": _Percent(AttemptRow.accuracy_percentage)},
                f"practice_not_cleared:{AttemptRow.id}",
            )
            return
        # Every automatic re-attempt used and still below the clearing mark.
        GroupId = getattr(AttemptRow, "attempt_group_id", None)
        Query = Db.query(Attempt).filter(Attempt.student_id == AttemptRow.student_id, Attempt.status.in_(["SUBMITTED", "AUTO_SUBMITTED"]))
        Query = Query.filter(Attempt.attempt_group_id == GroupId) if GroupId else Query.filter(Attempt.id == AttemptRow.id)
        Attempts = Query.all() or [AttemptRow]
        Best = max(float(Row.accuracy_percentage or 0) for Row in Attempts)
        outbox.Enqueue(
            Db, "practice_sheet_tries_used", StudentRow,
            {**Base, "attempt_count": str(max(len(Attempts), int(AttemptRow.attempt_number or 0) + 1)), "best_accuracy": _Percent(Best)},
            f"practice_tries_used:{GroupId or AttemptRow.id}",
        )

    _Safely(Db, "practice sheet message", Work)


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------

def _AssessmentLevel(Db: Session, Assignment: AssessmentAssignment | None) -> Level | None:
    if Assignment is None:
        return None
    Blueprint = Db.get(AssessmentBlueprint, Assignment.blueprint_id) if Assignment.blueprint_id else None
    return Db.get(Level, Blueprint.level_id) if Blueprint is not None and Blueprint.level_id else None


def _AttemptNumber(Db: Session, Assignment: AssessmentAssignment) -> int:
    """1 for the first assessment of the level, 2 for the first re-attempt ..."""
    Count = 1
    Seen = {Assignment.id}
    Current = Assignment
    while Current is not None and Current.source_assignment_id and Current.source_assignment_id not in Seen:
        Seen.add(Current.source_assignment_id)
        Current = Db.get(AssessmentAssignment, Current.source_assignment_id)
        Count += 1
    return Count


def AssessmentScheduled(Db: Session, AssignmentIds: list[str]) -> None:
    """An assessment (or an approved re-attempt) assigned, or its date or
    time changed. One message per assignment and schedule: the same time
    never goes twice, a new time always does."""

    def Work() -> None:
        for AssignmentId in AssignmentIds:
            Assignment = Db.get(AssessmentAssignment, AssignmentId)
            if Assignment is None or not Assignment.is_active or Assignment.scheduled_start_at is None:
                continue
            StudentRow = _Student(Db, Assignment.student_id)
            if StudentRow is None:
                continue
            When = Assignment.scheduled_start_at if Assignment.scheduled_start_at.tzinfo else Assignment.scheduled_start_at.replace(tzinfo=timezone.utc)
            Schedule = TimeText(When)
            Params = {**_Base(StudentRow), "level": _LevelName(_AssessmentLevel(Db, Assignment)), "schedule": Schedule}
            Stamp = When.strftime("%Y%m%d%H%M")
            if (Assignment.assessment_assignment_type or "ORIGINAL").upper() == "RE_ATTEMPT":
                outbox.Enqueue(Db, "assessment_reattempt_assigned", StudentRow, {**Params, "attempt_no": str(_AttemptNumber(Db, Assignment))},
                               f"assessment_reattempt:{Assignment.id}:{Stamp}")
            else:
                outbox.Enqueue(Db, "assessment_assigned", StudentRow, Params, f"assessment_assigned:{Assignment.id}:{Stamp}")

    _Safely(Db, "assessment schedule message", Work)


def AssessmentResult(Db: Session, AttemptRow: AssessmentAttempt) -> None:
    """Called once per graded assessment attempt
    (assessment_engine_service._ProcessAssessmentCompletionNotification)."""

    def Work() -> None:
        Status = (AttemptRow.result_status or AttemptRow.status or "").upper()
        if Status not in {"CLEARED", "NEEDS_RE_ATTEMPT"}:
            return
        StudentRow = _Student(Db, AttemptRow.student_id)
        if StudentRow is None:
            return
        Assignment = Db.get(AssessmentAssignment, AttemptRow.assessment_assignment_id) if AttemptRow.assessment_assignment_id else None
        Params = {**_Base(StudentRow), "level": _LevelName(_AssessmentLevel(Db, Assignment)), "date": DayText(AttemptRow.submitted_at),
                  "score": _Number(AttemptRow.total_score), "max_score": _Number(AttemptRow.max_score), "percent": _Percent(AttemptRow.percentage)}
        if Status == "CLEARED":
            outbox.Enqueue(Db, "assessment_cleared", StudentRow, {**Params, "result_band": AttemptRow.performance_band or "Cleared"},
                           f"assessment_result:{AttemptRow.id}")
        else:
            outbox.Enqueue(Db, "assessment_not_cleared", StudentRow, Params, f"assessment_result:{AttemptRow.id}")

    _Safely(Db, "assessment result message", Work)


# ---------------------------------------------------------------------------
# Mocks and promotions
# ---------------------------------------------------------------------------

def MockSubmitted(Db: Session, AttemptRow: CompetitionMockAttempt) -> None:
    """Called once per graded mock attempt
    (competition_mock_attempt_service._ProcessMockCompletionSideEffects)."""

    def Work() -> None:
        Benchmark = int(outbox.GetSettings(Db).mock_benchmark_percent or 70)
        Percent = float(AttemptRow.percentage or 0)
        if Percent >= Benchmark:
            return
        StudentRow = _Student(Db, AttemptRow.student_id)
        if StudentRow is None:
            return
        Exam = Db.get(CompetitionMockExam, AttemptRow.mock_exam_id) if AttemptRow.mock_exam_id else None
        Total = int(AttemptRow.total_questions or 0)
        Accuracy = (100.0 * int(AttemptRow.correct_count or 0) / Total) if Total else 0.0
        outbox.Enqueue(
            Db, "mock_below_benchmark", StudentRow,
            {**_Base(StudentRow), "benchmark": str(Benchmark), "mock_name": ((Exam.title or Exam.mock_code) if Exam else "") or "Mock test",
             "date": DayText(AttemptRow.submitted_at), "score": _Number(AttemptRow.total_score), "max_score": _Number(AttemptRow.max_score),
             "percent": _Percent(Percent), "accuracy": _Percent(Accuracy)},
            f"mock_below:{AttemptRow.id}",
        )

    _Safely(Db, "mock message", Work)


def LevelPromoted(Db: Session, Promotion: StudentLevelPromotion, Invoice: Any = None) -> None:
    """Called when a promotion is recorded
    (assessment_engine_service.PromoteAssessmentStudentToNextLevel), after
    the new level's book is invoiced (`Invoice`, or None).

    2026-12-15 (Shailesh): one message with the promotion and the book
    invoice (PDF, Pay Online), "level_promoted_invoice". Until Meta has
    approved it and it is on, or when there is no invoice to pay, the
    promotion message goes alone and the invoice message straight after.
    A demo student may test this: its messages go to the test phones only."""
    from app.services.payments.receipts_service import InvoiceBalance
    from app.services.whatsapp.events import InvoiceItems, InvoicesIssued, Rupees

    StudentRow = _Student(Db, Promotion.student_id)
    if StudentRow is None:
        return
    ToPay = Invoice is not None and Invoice.status != "CANCELLED" and InvoiceBalance(Invoice) > 0
    Combined = ToPay and outbox.Usable(Db, "level_promoted_invoice")

    def Work() -> None:
        Old = Db.get(Level, Promotion.from_level_id) if Promotion.from_level_id else None
        New = Db.get(Level, Promotion.to_level_id) if Promotion.to_level_id else None
        Params = {**_Base(StudentRow), "old_level": _LevelName(Old) or (Promotion.from_level_code or ""),
                  "new_level": _LevelName(New) or (Promotion.to_level_code or ""), "date": DayText(Promotion.promoted_at or datetime.now(timezone.utc))}
        if Combined:
            outbox.Enqueue(
                Db, "level_promoted_invoice", StudentRow,
                {**Params, "invoice_no": Invoice.invoice_number, "invoice_items": InvoiceItems(Db, Invoice),
                 "amount": Rupees(Invoice.amount_paise), "due_date": DayText(Invoice.due_date or Invoice.invoice_date)},
                f"level_promoted:{Promotion.id}",
                DocumentKind="INVOICE", DocumentRefId=Invoice.id, ButtonStudentId=StudentRow.id, DemoToTestPhones=True,
            )
        else:
            outbox.Enqueue(Db, "level_promoted", StudentRow, Params, f"level_promoted:{Promotion.id}", DemoToTestPhones=True)

    _Safely(Db, "promotion message", Work)
    if ToPay and not Combined:
        InvoicesIssued(Db, {StudentRow.id: [Invoice.id]}, DemoToTestPhones=True)


# ---------------------------------------------------------------------------
# 9 pm: today's practice not submitted (2026-12-03)
# ---------------------------------------------------------------------------
# Shailesh: "a sheet that is scheduled for today has not been submitted by
# 9 PM then that message should be sent to the parent after 9 PM saying that
# the child has not submitted the sheet and would lose out on punctuality
# points if not submitted today before 12 AM". A sheet is on time when it is
# submitted on its scheduled day in India time (attempt_service.
# _ComputeDpsPunctualityStatus); from the next day it counts as late.
#
# Once a day from 21:00 India time, every active sheet a teacher scheduled
# for today (a PRACTICE assignment to one student, with a start time on
# today's date, the original try, not a re-attempt) that has no submitted
# attempt is gathered per student into one message. The outbox key is the
# student and the date, so a second run, a restart or a second server
# worker never sends twice. A message that has not gone by 23:30 is dropped
# by the sender (the "_send_by" field).

MISSED_SHEETS_FROM = (21, 0)
MISSED_SHEETS_SEND_BY = (23, 30)


def MissedSheetsTimeReached(Now: datetime | None = None) -> bool:
    from app.services.whatsapp.sender import INDIA

    Local = (Now or datetime.now(timezone.utc)).astimezone(INDIA)
    return (Local.hour, Local.minute) >= MISSED_SHEETS_FROM and (Local.hour, Local.minute) < MISSED_SHEETS_SEND_BY


def _SheetsText(Db: Session, DpsRows: list[DPS]) -> tuple[str, Level | None]:
    """'Lesson 4, DPS 2' / 'Lesson 4, DPS 2 and DPS 3' / 'Lesson 4, DPS 5 and Lesson 5, DPS 1'."""
    ByLesson: dict[str, list[DPS]] = {}
    Lessons: dict[str, Lesson | None] = {}
    for Row in sorted(DpsRows, key=lambda Item: (Item.lesson_id or "", Item.dps_number or 0)):
        Key = Row.lesson_id or ""
        ByLesson.setdefault(Key, []).append(Row)
        if Key not in Lessons:
            Lessons[Key] = Db.get(Lesson, Row.lesson_id) if Row.lesson_id else None
    Ordered = sorted(ByLesson.items(), key=lambda Pair: (getattr(Lessons.get(Pair[0]), "lesson_number", 0) or 0))
    Parts = []
    for LessonId, Rows in Ordered:
        LessonRow = Lessons.get(LessonId)
        Sheets = [f"DPS {Row.dps_number}" for Row in Rows if Row.dps_number is not None] or ["a practice sheet"]
        Joined = Sheets[0] if len(Sheets) == 1 else ", ".join(Sheets[:-1]) + " and " + Sheets[-1]
        Parts.append(f"Lesson {LessonRow.lesson_number}, {Joined}" if LessonRow is not None and LessonRow.lesson_number is not None else Joined)
    Text = Parts[0] if len(Parts) == 1 else ", ".join(Parts[:-1]) + " and " + Parts[-1]
    First = Lessons.get(Ordered[0][0]) if Ordered else None
    LevelRow = Db.get(Level, First.level_id) if First is not None and First.level_id else None
    return Text[:200], LevelRow


def QueueMissedSheets(Db: Session, *, Now: datetime | None = None) -> int:
    """Queue tonight's "not submitted today" messages; returns how many."""
    from datetime import timedelta

    from app.models.models import Assignment
    from app.services.whatsapp.sender import INDIA

    Now = Now or datetime.now(timezone.utc)
    Local = Now.astimezone(INDIA)
    Settings_ = outbox.GetSettings(Db)
    if not Settings_.enabled:
        Db.commit()
        return 0
    DayStart = datetime(Local.year, Local.month, Local.day, tzinfo=INDIA)
    SendBy = DayStart.replace(hour=MISSED_SHEETS_SEND_BY[0], minute=MISSED_SHEETS_SEND_BY[1])
    if Now >= SendBy:
        return 0
    Submitted = (
        Db.query(Attempt.id)
        .filter(Attempt.assignment_id == Assignment.id, Attempt.status.in_(["SUBMITTED", "AUTO_SUBMITTED", "COMPLETED"]))
        .exists()
    )
    Rows = (
        Db.query(Assignment)
        .filter(
            Assignment.assignment_type == "PRACTICE",
            Assignment.assigned_to_type == "STUDENT",
            Assignment.is_active.is_(True),
            Assignment.assignment_source == "ORIGINAL",
            Assignment.start_time >= DayStart.astimezone(timezone.utc),
            Assignment.start_time < (DayStart + timedelta(days=1)).astimezone(timezone.utc),
            ~Submitted,
        )
        .all()
    )
    ByStudent: dict[str, list[DPS]] = {}
    for Row in Rows:
        DpsRow = Db.get(DPS, Row.dps_id) if Row.dps_id else None
        if DpsRow is not None:
            ByStudent.setdefault(Row.assigned_to_id, []).append(DpsRow)
    Queued = 0
    for StudentId in sorted(ByStudent):
        # 2026-12-03: one student at a time, so one bad record never stops the rest.
        try:
            with Db.begin_nested():
                StudentRow = _Student(Db, StudentId)
                if StudentRow is None or not StudentRow.is_active:
                    continue
                Sheets, LevelRow = _SheetsText(Db, ByStudent[StudentId])
                Queued += len(outbox.Enqueue(
                    Db, "practice_sheet_not_submitted", StudentRow,
                    {**_Base(StudentRow), "sheets": Sheets, "level": _LevelName(LevelRow) or "MathPath", "_send_by": SendBy.astimezone(timezone.utc).isoformat()},
                    f"practice_missed:{StudentId}:{Local.date().isoformat()}",
                ))
        except Exception:
            logger.exception("WhatsApp practice sheet message for %s could not be queued", StudentId)
    Db.commit()
    return Queued
