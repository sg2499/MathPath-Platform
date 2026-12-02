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

from datetime import datetime, timezone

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
    StudentRow = Db.get(Student, StudentId) if StudentId else None
    if StudentRow is None or _OpenAccess(StudentRow):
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


def LevelPromoted(Db: Session, Promotion: StudentLevelPromotion) -> None:
    """Called when a promotion is recorded
    (assessment_engine_service.PromoteAssessmentStudentToNextLevel)."""

    def Work() -> None:
        StudentRow = _Student(Db, Promotion.student_id)
        if StudentRow is None:
            return
        Old = Db.get(Level, Promotion.from_level_id) if Promotion.from_level_id else None
        New = Db.get(Level, Promotion.to_level_id) if Promotion.to_level_id else None
        outbox.Enqueue(
            Db, "level_promoted", StudentRow,
            {**_Base(StudentRow), "old_level": _LevelName(Old) or (Promotion.from_level_code or ""),
             "new_level": _LevelName(New) or (Promotion.to_level_code or ""), "date": DayText(Promotion.promoted_at or datetime.now(timezone.utc))},
            f"level_promoted:{Promotion.id}",
        )

    _Safely(Db, "promotion message", Work)
