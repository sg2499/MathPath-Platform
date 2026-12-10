"""Assessments sat on paper in class: the teacher enters the marks (2026-12-09, Shailesh).

"we need to have the flexibility in the system where the teacher feeds the
marks obtained in the offline exam in the portal so that everything gets
recorded and is consistent throughout and each student has their consistent
history whether passing the exam on the portal or in offline mode".

How it works:
- An assignment's sitting_mode is ONLINE (the portal, as before) or PAPER (the
  printed paper in class). A PAPER assignment cannot be started online.
- After the exam time, the student's teacher (or an admin) enters the marks
  section by section, from the paper's Marks & Progress Report page. Each
  section's mark must be a whole number of its marks each, from 0 to the
  section's maximum, so a typo is caught at once.
- Saving creates the same AssessmentAttempt and AssessmentResult an online
  submission does (sitting_mode PAPER), and goes through the very same
  finishing step (_FinaliseGradedAssessmentAttempt): the 70% benchmark, the
  re-attempt request, the next level's books, notifications and WhatsApp,
  XP and coins. History, reports, leaderboards, promotion: all identical.
- The marks count as soon as they are saved. A mistake is corrected by an
  admin only, with a reason; every correction is kept with its before and
  after (paper_history_json).
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import (
    AssessmentAssignment,
    AssessmentAttempt,
    AssessmentBlueprint,
    AssessmentQuestion,
    AssessmentReattemptApproval,
    AssessmentResult,
    AssessmentVersion,
    Level,
    Student,
    StudentLevelPromotion,
    User,
)

ONLINE = "ONLINE"
PAPER = "PAPER"
SITTING_MODES = {ONLINE, PAPER}
# A paper exam that has already been held can still be put on the portal,
# up to this many days back.
PAPER_BACKDATE_DAYS = 60


def _Now() -> datetime:
    return datetime.now(timezone.utc)


def _Aware(Value: datetime | None) -> datetime | None:
    if Value is None:
        return None
    return Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)


def NormalSittingMode(Value: Any) -> str:
    Mode = str(Value or ONLINE).strip().upper()
    if Mode not in SITTING_MODES:
        api_error(422, "INVALID_SITTING_MODE", "Choose Online or On Paper.")
    return Mode


def EnsureScheduleFits(Mode: str, StartAt: datetime) -> None:
    """Online: the time must not have passed. On paper: the exam may already
    have been held (within PAPER_BACKDATE_DAYS), so its marks can be entered."""
    if Mode != PAPER:
        _Engine().EnsureAssessmentScheduleInFuture(StartAt)
        return
    if _Aware(StartAt) < _Now() - timedelta(days=PAPER_BACKDATE_DAYS):
        api_error(422, "ASSESSMENT_SCHEDULE_TOO_OLD", f"A paper exam can be put on the portal up to {PAPER_BACKDATE_DAYS} days after it was held.")


def IsPaper(Row: Any) -> bool:
    return str(getattr(Row, "sitting_mode", None) or ONLINE).upper() == PAPER


def _Engine():
    from app.services import assessment_engine_service as Engine

    return Engine


def _Version(Db: Session, Assignment: AssessmentAssignment) -> AssessmentVersion:
    Version = Db.get(AssessmentVersion, Assignment.assessment_version_id)
    if not Version or Version.status != "PUBLISHED":
        api_error(409, "ASSESSMENT_VERSION_NOT_PUBLISHED", "This assessment's paper is not published.")
    return Version


def PaperSections(Db: Session, Version: AssessmentVersion) -> list[dict[str, Any]]:
    """The paper's sections with what the marks form needs: questions, marks
    each and the section's maximum, and its method."""
    Rows = []
    for Section in _Engine().AssessmentVersionSections(Db, Version):
        Count = int(Section["questionCount"])
        Each = float(Section["marksPerQuestion"] or 0)
        Rows.append({
            "sectionNumber": int(Section["sectionNumber"]),
            "key": Section["key"],
            "title": Section.get("title"),
            "method": Section.get("method"),
            "methods": Section.get("methods") or [],
            "questionCount": Count,
            "marksEach": int(Each) if Each.is_integer() else Each,
            "maxMarks": Section["marks"],
        })
    return Rows


def _Number(Value: Any) -> float | None:
    try:
        Number = float(Value)
    except (TypeError, ValueError):
        return None
    return Number if math.isfinite(Number) else None


def CheckPaperMarks(Sections: list[dict[str, Any]], Entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every section exactly once; each mark a whole number of its marks
    each, from 0 to the section's maximum. Returns the section rows with the
    marks and the number of correct answers they mean."""
    ByNumber: dict[int, float] = {}
    for Entry in Entries or []:
        Number = _Number((Entry or {}).get("sectionNumber"))
        if Number is None or not float(Number).is_integer():
            api_error(422, "INVALID_SECTION", "Each mark must belong to a section of this paper.")
        Number = int(Number)
        if Number in ByNumber:
            api_error(422, "SECTION_GIVEN_TWICE", f"Section {Number} has been given twice.")
        Marks = _Number((Entry or {}).get("marks"))
        if Marks is None:
            api_error(422, "SECTION_MARKS_REQUIRED", f"Enter the marks for section {Number}.")
        ByNumber[Number] = Marks
    Known = {Section["sectionNumber"] for Section in Sections}
    Unknown = sorted(set(ByNumber) - Known)
    if Unknown:
        api_error(422, "INVALID_SECTION", f"Section {Unknown[0]} is not on this paper.")
    Rows = []
    for Section in Sections:
        Number = Section["sectionNumber"]
        if Number not in ByNumber:
            api_error(422, "SECTION_MARKS_REQUIRED", f"Enter the marks for section {Number}.")
        Marks = ByNumber[Number]
        Each = float(Section["marksEach"] or 0)
        Max = float(Section["maxMarks"] or 0)
        if Marks < 0 or Marks > Max + 1e-9:
            api_error(422, "SECTION_MARKS_OUT_OF_RANGE", f"Section {Number}'s marks must be from 0 to {_Show(Max)}.")
        Correct = Marks / Each if Each else 0
        if Each and abs(Correct - round(Correct)) > 1e-9:
            api_error(422, "SECTION_MARKS_NOT_A_MULTIPLE", f"Section {Number} gives {_Show(Each)} marks a question, so its marks must be a multiple of {_Show(Each)}.")
        Rows.append({**Section, "marks": int(Marks) if float(Marks).is_integer() else Marks, "correct": int(round(Correct))})
    return Rows


def _Show(Value: float) -> str:
    return str(int(Value)) if float(Value).is_integer() else f"{Value:g}"


def _Totals(Rows: list[dict[str, Any]]) -> tuple[float, int, int]:
    RawScore = float(sum(float(Row["marks"]) for Row in Rows))
    Correct = sum(int(Row["correct"]) for Row in Rows)
    Questions = sum(int(Row["questionCount"]) for Row in Rows)
    return RawScore, Correct, Questions


def _ExamStart(Assignment: AssessmentAssignment) -> datetime:
    return _Aware(Assignment.scheduled_start_at) or _Aware(Assignment.assigned_at) or _Now()


def _UserName(Db: Session, UserId: str | None) -> str | None:
    Row = Db.get(User, UserId) if UserId else None
    return Row.full_name if Row else None


# ---------------------------------------------------------------- reading

def PaperMarksState(Db: Session, Assignment: AssessmentAssignment) -> dict[str, Any]:
    """What the marks form shows: the student, the paper's sections, whether
    marks can be entered yet, and the marks already recorded (with any
    corrections)."""
    Engine = _Engine()
    Version = _Version(Db, Assignment)
    StudentItem = Db.get(Student, Assignment.student_id)
    StudentUser = Db.get(User, StudentItem.user_id) if StudentItem else None
    Blueprint = Db.get(AssessmentBlueprint, Assignment.blueprint_id)
    LevelItem = Db.get(Level, Blueprint.level_id) if Blueprint else None
    Attempt = (
        Db.query(AssessmentAttempt)
        .filter(AssessmentAttempt.assessment_assignment_id == Assignment.id)
        .order_by(AssessmentAttempt.attempt_number.desc())
        .first()
    )
    ExamAt = _ExamStart(Assignment)
    Recorded = None
    if Attempt is not None and IsPaper(Attempt):
        Recorded = PaperAttemptSummary(Db, Attempt)
    if not IsPaper(Assignment):
        Reason = "This assessment is set to be sat online."
    elif Attempt is not None:
        Reason = "The marks have been recorded."
    elif _Now() < ExamAt:
        Reason = "Marks can be entered once the exam time has passed."
    else:
        Reason = None
    return {
        "assignmentId": Assignment.id,
        "sittingMode": str(Assignment.sitting_mode or ONLINE),
        "studentId": Assignment.student_id,
        "studentName": StudentUser.full_name if StudentUser else None,
        "studentCode": StudentItem.student_code if StudentItem else None,
        "title": Blueprint.title if Blueprint else "Level Assessment",
        "levelCode": LevelItem.level_code if LevelItem else None,
        "levelName": LevelItem.level_name if LevelItem else None,
        "examAt": ExamAt.isoformat(),
        "versionNumber": Version.version_number,
        "totalMarks": float(Version.total_marks or 100),
        "benchmarkPercentage": Engine.PASSING_PERCENTAGE,
        "sections": PaperSections(Db, Version),
        "canEnter": Reason is None,
        "blockedReason": Reason,
        "recorded": Recorded,
    }


def PaperAttemptSummary(Db: Session, Attempt: AssessmentAttempt) -> dict[str, Any]:
    History = json.loads(Attempt.paper_history_json or "[]")
    return {
        "attemptId": Attempt.id,
        "sections": json.loads(Attempt.paper_marks_json or "[]"),
        "score": float(Attempt.total_score or 0),
        "maxScore": float(Attempt.max_score or 100),
        "percentage": float(Attempt.percentage or 0),
        "status": Attempt.status,
        "examAt": _Aware(Attempt.started_at).isoformat() if Attempt.started_at else None,
        "recordedAt": _Aware(Attempt.submitted_at).isoformat() if Attempt.submitted_at else None,
        "recordedByName": _UserName(Db, Attempt.recorded_by_user_id),
        "corrections": History,
    }


# ---------------------------------------------------------------- recording

def RecordPaperMarks(Db: Session, AssignmentId: str, Entries: list[dict[str, Any]], Actor: User | None) -> AssessmentAttempt:
    """Enter a paper exam's marks. Creates the attempt and result exactly as
    an online submission does; once, and only after the exam time."""
    Engine = _Engine()
    Assignment = (
        Db.query(AssessmentAssignment)
        .filter(AssessmentAssignment.id == AssignmentId)
        .with_for_update()
        .first()
    )
    if not Assignment or not Assignment.is_active or str(Assignment.status or "").upper() == "CANCELLED":
        api_error(404, "ASSESSMENT_ASSIGNMENT_NOT_FOUND", "Assessment assignment not found.")
    if not IsPaper(Assignment):
        api_error(409, "ASSESSMENT_IS_ONLINE", "This assessment is set to be sat online. Change it to On Paper first.")
    Version = _Version(Db, Assignment)
    if Db.query(AssessmentAttempt.id).filter(AssessmentAttempt.assessment_assignment_id == Assignment.id).first():
        api_error(409, "PAPER_MARKS_ALREADY_RECORDED", "The marks for this paper have already been recorded. An admin can correct them.")
    ExamAt = _ExamStart(Assignment)
    Now = _Now()
    if Now < ExamAt:
        api_error(409, "PAPER_EXAM_NOT_HELD_YET", "Marks can be entered once the exam time has passed.")
    Rows = CheckPaperMarks(PaperSections(Db, Version), Entries)
    RawScore, Correct, _ = _Totals(Rows)
    QuestionCount = Db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_version_id == Version.id).count()

    # The attempt number, exactly as an online start works it out.
    AssignmentType = getattr(Assignment, "assessment_assignment_type", None) or "ORIGINAL"
    AttemptNumber = 1
    if AssignmentType == "RE_ATTEMPT":
        Blueprint = Db.get(AssessmentBlueprint, Assignment.blueprint_id)
        AttemptNumber = Engine.NextAssessmentAttemptNumberForStudentLevel(Db, Assignment.student_id, Blueprint.level_id if Blueprint else None)
        Approval = Db.get(AssessmentReattemptApproval, Assignment.reattempt_approval_id) if getattr(Assignment, "reattempt_approval_id", None) else None
        if Approval and Approval.next_attempt_number:
            AttemptNumber = int(Approval.next_attempt_number)

    Duration = int(Version.duration_seconds or 0)
    Attempt = AssessmentAttempt(
        assessment_assignment_id=Assignment.id,
        assessment_version_id=Version.id,
        student_id=Assignment.student_id,
        attempt_number=AttemptNumber,
        attempt_type="RE_ATTEMPT" if AssignmentType == "RE_ATTEMPT" else "ORIGINAL",
        status="IN_PROGRESS",
        started_at=ExamAt,
        expires_at=ExamAt + timedelta(seconds=Duration),
        duration_seconds=Duration,
        total_questions=QuestionCount,
        max_score=float(Version.total_marks or 100),
        sitting_mode=PAPER,
        paper_marks_json=json.dumps(Rows),
        recorded_by_user_id=Actor.id if Actor else None,
    )
    Db.add(Attempt)
    Assignment.status = "IN_PROGRESS"
    Assignment.current_attempt_number = AttemptNumber
    try:
        Db.flush()
    except IntegrityError:
        Db.rollback()
        api_error(409, "PAPER_MARKS_ALREADY_RECORDED", "The marks for this paper have already been recorded.")

    # On paper every question was in front of the student, so a question not
    # earning its marks counts as wrong; no time is recorded.
    return Engine._FinaliseGradedAssessmentAttempt(
        Db, Attempt, Assignment,
        RawScore=RawScore, MaxScore=float(Version.total_marks or 100),
        AttemptedCount=QuestionCount, CorrectCount=Correct, WrongCount=max(0, QuestionCount - Correct), UnansweredCount=0,
        SubmittedAt=min(ExamAt + timedelta(seconds=Duration), Now), TimeTakenSeconds=None,
    )


# ---------------------------------------------------------------- correcting

def CorrectPaperMarks(Db: Session, AttemptId: str, Entries: list[dict[str, Any]], Reason: str, Actor: User) -> AssessmentAttempt:
    """An admin corrects a paper's marks, with a reason. The score, result and
    outcome are worked out again. A correction that would change the outcome
    is refused once it has been acted on (the student promoted, or a
    re-attempt already given)."""
    Engine = _Engine()
    Reason = str(Reason or "").strip()
    if len(Reason) < 5:
        api_error(422, "CORRECTION_REASON_REQUIRED", "Give the reason for the correction.")
    Attempt = Db.query(AssessmentAttempt).filter(AssessmentAttempt.id == AttemptId).with_for_update().first()
    if not Attempt:
        api_error(404, "ASSESSMENT_ATTEMPT_NOT_FOUND", "Assessment attempt not found.")
    if not IsPaper(Attempt):
        api_error(409, "NOT_A_PAPER_ATTEMPT", "Only marks entered from a paper can be corrected.")
    Assignment = Db.get(AssessmentAssignment, Attempt.assessment_assignment_id)
    Version = Db.get(AssessmentVersion, Attempt.assessment_version_id)
    Rows = CheckPaperMarks(PaperSections(Db, Version), Entries)
    RawScore, Correct, _ = _Totals(Rows)
    MaxScore = float(Version.total_marks or 100) if Version else 100.0
    Score = Engine.NormalizeAssessmentScore(RawScore, MaxScore)
    Percentage = Engine.NormalizeAssessmentPercentage(Score, MaxScore)
    Status = Engine.ResultStatus(Percentage)
    Before = {
        "sections": json.loads(Attempt.paper_marks_json or "[]"),
        "score": float(Attempt.total_score or 0),
        "status": Attempt.status,
    }
    if Before["sections"] == Rows:
        api_error(422, "NOTHING_CHANGED", "These are the marks already recorded.")
    Result = Db.query(AssessmentResult).filter(AssessmentResult.assessment_attempt_id == Attempt.id).first()
    WasCleared = Attempt.status == "CLEARED"
    NowCleared = Status == "CLEARED"
    if WasCleared and not NowCleared:
        Promoted = Db.query(StudentLevelPromotion.id).filter(StudentLevelPromotion.assessment_attempt_id == Attempt.id).first()
        if Promoted:
            api_error(409, "STUDENT_ALREADY_PROMOTED", "The student has already been promoted on this result, so it can no longer drop below 70%. Undo the promotion first.")
    Approvals = (
        Db.query(AssessmentReattemptApproval)
        .filter(AssessmentReattemptApproval.assessment_assignment_id == Assignment.id)
        .all()
        if Assignment
        else []
    )
    if NowCleared and not WasCleared:
        if any(Row.used_at is not None or str(Row.status or "").upper() == "APPROVED" for Row in Approvals):
            api_error(409, "REATTEMPT_ALREADY_GIVEN", "A re-attempt has already been approved on this result, so it can no longer be changed to a pass.")

    OpenAccess = Engine.IsAssessmentOpenAccessStudent(Db.get(Student, Attempt.student_id))
    Attempt.paper_marks_json = json.dumps(Rows)
    Attempt.correct_count = Correct
    Attempt.wrong_count = max(0, int(Attempt.total_questions or 0) - Correct)
    Attempt.total_score = Score
    Attempt.percentage = Percentage
    Attempt.performance_band = Engine.PerformanceBand(Percentage)
    Attempt.status = Status
    Attempt.result_status = Status
    if Result:
        Result.score = Score
        Result.percentage = Percentage
        Result.performance_band = Engine.PerformanceBand(Percentage)
        Result.result_status = Status
        Result.cleared = NowCleared
        Result.level_cleared = NowCleared
    if Assignment:
        Assignment.status = "CLEARED" if NowCleared else "NEEDS_RE_ATTEMPT"
    if NowCleared and not WasCleared:
        # The request for a re-attempt was only there because of the wrong
        # marks; it goes (the correction history keeps the record).
        for Row in Approvals:
            if str(Row.status or "").upper() in {"PENDING", "REJECTED"} and Row.used_at is None:
                Db.delete(Row)
    if WasCleared and not NowCleared and Assignment and not OpenAccess:
        Engine.EnsurePendingAssessmentReattemptApproval(
            Db, Assignment, Attempt=Attempt,
            Reason="Assessment result is below the 70% benchmark and requires Admin approval for re-attempt access.",
        )
    History = json.loads(Attempt.paper_history_json or "[]")
    History.append({
        "at": _Now().isoformat(),
        "byUserId": Actor.id if Actor else None,
        "byName": Actor.full_name if Actor else None,
        "reason": Reason,
        "before": Before,
        "after": {"sections": Rows, "score": Score, "status": Status},
    })
    Attempt.paper_history_json = json.dumps(History)
    Db.commit()
    Db.refresh(Attempt)
    if NowCleared and not WasCleared and not OpenAccess:
        # A pass now: the next level's books, exactly as a pass first time.
        from app.services.payments.book_invoices import OnLevelAssessmentCleared

        OnLevelAssessmentCleared(Db, Attempt, Assignment)
        Db.refresh(Attempt)
    return Attempt
