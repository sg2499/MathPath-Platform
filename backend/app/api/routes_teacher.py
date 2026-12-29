from pydantic import BaseModel
from datetime import datetime, timezone, timedelta
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends

from app.core.rounding import round_half_up
from app.core.config import TEMPORARY_ASSESSMENT_READINESS_BYPASS, ASSESSMENT_READINESS_GATE_MODE, ASSESSMENT_READINESS_GATE_LABEL, ASSESSMENT_TESTING_OVERRIDE_ENABLED, ASSESSMENT_TESTING_OVERRIDE_LABEL
from app.core.errors import api_error
from app.database import get_db
from app.dependencies import get_current_teacher
from app.models import Assignment, Attempt, DPS, Lesson, Level, Module, Student, Teacher, User, AssignmentReattemptPermission, AssessmentBlueprint, AssessmentVersion, AssessmentAssignment, AssessmentAttempt, AssessmentReattemptApproval, StudentLevelPromotion, AssessmentReadinessTestingOverride, CompetitionMockAssignment, CompetitionMockExam, CompetitionMockAttempt, CompetitionMockResultSummary
from app.services.assignment_service import create_assignment
from app.services import leaderboard_service
from app.services.attempt_chain_service import ATTEMPT_SOURCE_MANUAL_RETRY
from app.services.manual_intervention_service import BuildManualInterventionQueue, BuildManualRetryAssignment, MANUAL_INTERVENTION_STATUS
from app.services.dps_chain_state_service import BuildDpsChainIndex, HealExpiredPracticeAttempts, COMPLETED_STATUSES as DPS_COMPLETED_STATUSES
from app.services.reattempts_service import TeacherReattempts
from app.services.demo_students import DemoStudentIds, IsDemoStudent, IsDemoStudentId, IsHiddenDemoStudent, RealStudents, WithoutDemo
from app.services.request_cache import RequestCache, AttemptsForAssignment, AttemptsForAssignmentStudentInOrder, EnableRequestCache, LatestAttemptForAssignmentStudent, LevelDpsCount, OpenReattemptPermission, PinRows, PrimeAssignmentAttempts, PrimeOpenReattemptPermissions
from app.services.attempt_service import ensure_active_or_auto_submit, result_payload
from app.services.reattempt_operational_service import CountNeedsReattemptConcepts, NeedsReattemptAttempts
from app.services.assessment_eligibility_service import EligibilityPrefetch, assessment_eligibility_payload, eligibility_for_students
from app.services.assessment_blueprint_service import blueprint_payload, teacher_visible_blueprints
from app.services.assessment_engine_service import AvailablePublishedVersions, AssessmentVersionOptionPayload, ExistingAssessmentAssignmentForLevel, AssessmentAssignmentPayload, AssessmentResultPayload, AssessmentProgressionPayload, StudentLevelPromotionPayload, EnsureAssessmentAttemptActiveOrAutoSubmit, IsAssessmentOpenAccessStudent, ParseAssessmentScheduledStartAt, EnsureAssessmentScheduleInFuture
from app.services.mock_paper_scope import MockPaperCondition
from app.services.assessment_notification_service import NotifyAssessmentAssignmentsCreated, NotifyAssessmentRescheduled
from app.services.assessment_paper_marks import EnsureScheduleFits, NormalSittingMode, PaperMarksState, RecordPaperMarks
from app.services.practice_notification_service import NotifyPracticeAssignmentsCreated
from app.services.lesson_progress_service import (
    active_reattempt_permission_for_teacher,
    student_has_completed_dps,
    ComputeLessonProgressByLevelGroups,
    ComputeLessonProgressForStudents,
)
from app.services.competition_mock_attempt_service import GetCompetitionMockResultForTeacher, EnsureCompetitionAttemptActiveOrSubmit
from app.services.annual_competition_monitoring_service import (
    GetAnnualCompetitionLiveMonitoring,
    ListAnnualCompetitionResultsForRoster,
    ListAnnualCompetitionPracticeResultsForRoster,
    ListNonDraftAnnualCompetitionEvents,
)
from app.services.annual_competition_attempt_service import GetCompetitionEventAttemptReviewForTeacher
from app.services.annual_competition_practice_report_service import (
    GetAnnualCompetitionPracticeReportForStudent,
    GetAnnualCompetitionPracticeReportForLevel,
    GetAnnualCompetitionPracticeDailyLeaderboardForLevel,
)
from app.services.route_harmonization_service import EmptyTeacherAssignmentOptionsResponse, EmptyTeacherDpsOptionsResponse
from app.services.assessment_feedback_service import upsert_assessment_remark, assessment_feedback_payload, active_assessment_remark
from app.services.auth_service import public_profile_photo_url
import json

router = APIRouter(prefix="/api/teacher", tags=["teacher"])


class TeacherAssignRequest(BaseModel):
    dpsId: str
    studentIds: list[str]
    title: str | None = None
    instructions: str | None = None
    allowReattempt: bool = False


class TeacherBulkAssignRequest(BaseModel):
    lessonId: str
    studentIds: list[str]
    instructions: str | None = None


class ScheduleItem(BaseModel):
    dpsId: str
    date: str  # "YYYY-MM-DD", interpreted as IST (the school's local day)


class TeacherScheduleAssignRequest(BaseModel):
    lessonId: str
    studentIds: list[str]
    scheduleItems: list[ScheduleItem]
    instructions: str | None = None


class TeacherAssignAssessmentRequest(BaseModel):
    assessmentVersionId: str
    studentIds: list[str]
    instructions: str | None = None
    # 2026-11-02: the date and time for the selected students (ISO; without a
    # time zone it is India time). Required for every student except the
    # test account, which opens straight away when none is given.
    scheduledStartAt: str | None = None
    # 2026-12-09: ONLINE (on the portal) or PAPER (the printed paper in class;
    # the teacher enters the marks afterwards). A paper exam already held may
    # be given a past date.
    sittingMode: str | None = None


class TeacherRescheduleAssessmentRequest(BaseModel):
    scheduledStartAt: str


class TeacherSittingModeRequest(BaseModel):
    sittingMode: str


class PaperMarksEntry(BaseModel):
    sectionNumber: int
    marks: float


class PaperMarksRequest(BaseModel):
    sections: list[PaperMarksEntry]


class AssessmentRemarkRequest(BaseModel):
    remarkText: str

BENCHMARK_PERCENTAGE = 70.0

COMPETITION_COMPLETED_STATUSES = {"SUBMITTED", "AUTO_SUBMITTED", "COMPLETED", "EXPIRED", "LOCKED"}


def _competition_json(value, fallback):
    if not value:
        return fallback
    try:
        return json.loads(value)
    except Exception:
        return fallback


def _competition_iso(value):
    return value.isoformat() if value else None


def _competition_duration_text(seconds):
    if seconds is None:
        return "-"
    try:
        total = max(0, int(seconds))
    except Exception:
        return "-"
    minutes = total // 60
    secs = total % 60
    if minutes and secs:
        return f"{minutes} Min{'s' if minutes != 1 else ''} {secs} Sec{'s' if secs != 1 else ''}"
    if minutes:
        return f"{minutes} Min{'s' if minutes != 1 else ''}"
    return f"{secs} Sec{'s' if secs != 1 else ''}"


def _teacher_competition_row_payload(db: Session, assignment: CompetitionMockAssignment):
    exam = db.get(CompetitionMockExam, assignment.mock_exam_id)
    student = db.get(Student, assignment.student_id)
    if not exam or not student:
        return None
    user = db.get(User, student.user_id) if student.user_id else None
    module = db.get(Module, exam.module_id) if exam.module_id else None
    level = db.get(Level, exam.level_id) if exam.level_id else None
    latest_attempt = (
        db.query(CompetitionMockAttempt)
        .filter(CompetitionMockAttempt.mock_assignment_id == assignment.id)
        .order_by(CompetitionMockAttempt.attempt_number.desc(), CompetitionMockAttempt.started_at.desc())
        .first()
    )
    if latest_attempt:
        # 2026-09-17 (Shailesh: "never ever anywhere"): this single helper
        # backs BOTH the teacher mock tracker and the admin mock tracker
        # (admin_competition_mock_tracker reuses it directly), so fixing it
        # once here self-heals a stuck IN_PROGRESS attempt for both logins.
        latest_attempt = EnsureCompetitionAttemptActiveOrSubmit(db, latest_attempt)
    result_summary = None
    if latest_attempt:
        result_summary = (
            db.query(CompetitionMockResultSummary)
            .filter(CompetitionMockResultSummary.mock_attempt_id == latest_attempt.id)
            .first()
        )

    display_status = assignment.status or "ASSIGNED"
    if latest_attempt and latest_attempt.status == "IN_PROGRESS":
        display_status = "IN_PROGRESS"
    elif latest_attempt and latest_attempt.status in COMPETITION_COMPLETED_STATUSES:
        display_status = "COMPLETED"

    section_performance = _competition_json(result_summary.concept_performance_json if result_summary else None, [])
    strengths = _competition_json(result_summary.concept_strengths_json if result_summary else None, [])
    weak_areas = _competition_json(result_summary.concept_weaknesses_json if result_summary else None, [])

    return {
        "assignmentId": assignment.id,
        "mockExamId": exam.id,
        "attemptId": latest_attempt.id if latest_attempt else None,
        "status": display_status,
        "assignmentStatus": assignment.status,
        "attemptStatus": latest_attempt.status if latest_attempt else None,
        "assignedAt": _competition_iso(assignment.assigned_at),
        "dueAt": _competition_iso(assignment.due_at),
        "submittedAt": _competition_iso(latest_attempt.submitted_at) if latest_attempt else None,
        "student": {
            "studentId": student.id,
            "studentCode": student.student_code,
            "studentName": user.full_name if user else student.student_code,
            "className": student.class_name,
            "section": student.section,
        },
        "mockExam": {
            "title": exam.title,
            "mockCode": exam.mock_code,
            "moduleCode": module.module_code if module else None,
            "levelCode": level.level_code if level else None,
            "totalQuestions": exam.total_questions,
            "totalMarks": exam.total_marks,
            "marksPerQuestion": exam.marks_per_question,
            "durationSeconds": exam.duration_seconds,
        },
        "score": result_summary.score if result_summary else (latest_attempt.total_score if latest_attempt else None),
        "maxScore": result_summary.max_score if result_summary else (latest_attempt.max_score if latest_attempt else None),
        "percentage": result_summary.percentage if result_summary else (latest_attempt.percentage if latest_attempt else None),
        "accuracyPercentage": result_summary.accuracy_percentage if result_summary else None,
        "correctCount": latest_attempt.correct_count if latest_attempt else None,
        "wrongCount": latest_attempt.wrong_count if latest_attempt else None,
        "unansweredCount": latest_attempt.unanswered_count if latest_attempt else None,
        "timeTakenSeconds": result_summary.time_taken_seconds if result_summary else (latest_attempt.time_taken_seconds if latest_attempt else None),
        "timeTakenText": _competition_duration_text(result_summary.time_taken_seconds if result_summary else (latest_attempt.time_taken_seconds if latest_attempt else None)),
        "timeUtilizationPercentage": result_summary.time_utilization_percentage if result_summary else (latest_attempt.time_utilization_percentage if latest_attempt else None),
        "performanceBand": result_summary.performance_band if result_summary else (latest_attempt.performance_band if latest_attempt else None),
        "sectionPerformance": section_performance,
        "strengths": strengths,
        "weakAreas": weak_areas,
    }


def _teacher_competition_tracker_payload(db: Session, teacher: Teacher):
    students = own_students_query(db, teacher).filter(Student.is_active == True).all()
    student_ids = [student.id for student in students]
    if not student_ids:
        return {
            "summary": {
                "assignedCount": 0,
                "completedCount": 0,
                "pendingCount": 0,
                "inProgressCount": 0,
                "averageScore": 0,
                "averageAccuracy": 0,
                "averageTimeTakenSeconds": None,
            },
            "rows": [],
        }

    assignments = (
        db.query(CompetitionMockAssignment)
        .join(CompetitionMockExam, CompetitionMockAssignment.mock_exam_id == CompetitionMockExam.id)
        .filter(
            CompetitionMockAssignment.student_id.in_(student_ids),
            CompetitionMockAssignment.is_active == True,
            CompetitionMockExam.is_active == True,
            CompetitionMockExam.status != "ARCHIVED",
        )
        .order_by(CompetitionMockAssignment.assigned_at.desc())
        .limit(500)
        .all()
    )
    rows = [row for row in (_teacher_competition_row_payload(db, assignment) for assignment in assignments) if row]
    completed = [row for row in rows if row.get("status") == "COMPLETED"]
    pending = [row for row in rows if row.get("status") in {"ASSIGNED", "PENDING"}]
    in_progress = [row for row in rows if row.get("status") == "IN_PROGRESS"]
    avg_score = round_half_up(sum(float(row.get("percentage") or 0) for row in completed) / len(completed)) if completed else 0
    avg_accuracy = round_half_up(sum(float(row.get("accuracyPercentage") or 0) for row in completed) / len(completed)) if completed else 0
    time_values = [int(row.get("timeTakenSeconds") or 0) for row in completed if row.get("timeTakenSeconds") is not None]
    avg_time = round(sum(time_values) / len(time_values)) if time_values else None
    return {
        "summary": {
            "assignedCount": len(rows),
            "completedCount": len(completed),
            "pendingCount": len(pending),
            "inProgressCount": len(in_progress),
            "averageScore": avg_score,
            "averageAccuracy": avg_accuracy,
            "averageTimeTakenSeconds": avg_time,
            "averageTimeTakenText": _competition_duration_text(avg_time),
        },
        "rows": rows,
    }


def benchmark_payload_for_attempt(attempt) -> dict:
    # 2026-10-13: an attempt still in progress has accuracy 0 stored; it is
    # not "below benchmark" until it is submitted.
    if not attempt or attempt.accuracy_percentage is None or str(attempt.status or "").upper() not in DPS_COMPLETED_STATUSES:
        return {
            "benchmarkPercentage": BENCHMARK_PERCENTAGE,
            "benchmarkStatus": "PENDING",
            "requiresAttention": False,
            "benchmarkMessage": "Benchmark will be calculated after submission.",
        }
    below = float(attempt.accuracy_percentage or 0) < BENCHMARK_PERCENTAGE
    return {
        "benchmarkPercentage": BENCHMARK_PERCENTAGE,
        "benchmarkStatus": "BELOW_BENCHMARK" if below else "PASS",
        "requiresAttention": below,
        "benchmarkMessage": (
            "Caution: This student scored below the minimum benchmark of 70%. Please review mistakes and provide corrective guidance."
            if below
            else "Meets the minimum benchmark of 70%."
        ),
    }


def teacher_user(db: Session, teacher: Teacher) -> User:
    user = db.get(User, teacher.user_id)
    if not user:
        api_error(404, "NOT_FOUND", "Teacher user not found.")
    return user


def own_students_query(db: Session, teacher: Teacher, include_demo: bool = False):
    """The teacher's students. Demo accounts are left out (see
    app/services/demo_students.py) unless include_demo -- used where the
    teacher opens or assigns one specific student, so links to a demo
    account's work still open."""
    user = db.get(User, teacher.user_id)
    teacher_name = user.full_name if user else ""
    if hasattr(Student, "teacher_id"):
        query = db.query(Student).filter(
            (Student.teacher_id == teacher.id) | (Student.teacher == teacher_name)
        )
    else:
        query = db.query(Student).filter(Student.teacher == teacher_name)
    return query if include_demo else RealStudents(query)



@router.get("/competition/mock-tracker")
def teacher_competition_mock_tracker(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    # Read the rows' students / users / exams / levels once (request_cache.py).
    EnableRequestCache(db)
    PinRows(db, Student, User, Teacher, Level, Module, CompetitionMockExam)
    return _teacher_competition_tracker_payload(db, teacher)


@router.get("/competition/mock-attempts/{attempt_id}/result")
def teacher_get_competition_mock_result(attempt_id: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    return GetCompetitionMockResultForTeacher(db, teacher, attempt_id)


# --- Annual Competition (Package 7): teacher monitoring ---------------------
# See backend/app/services/annual_competition_monitoring_service.py. Read-
# only by design (pkg-07 checklist item 3: "Teacher role has no write path
# here") -- every endpoint below is a GET, matching this file's own
# Competition Mock precedent just above (mock-tracker / mock-attempts
# result are also GET-only). Scoped to own_students_query the same way
# _teacher_competition_tracker_payload already is; a teacher with no
# students gets an empty rows list, never a 403/404 or another teacher's
# data.

@router.get("/competition/annual/events")
def teacher_list_annual_competition_events(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    return ListNonDraftAnnualCompetitionEvents(db)


@router.get("/competition/annual/events/{event_id}/live")
def teacher_get_annual_competition_live_monitoring(
    event_id: str,
    levelCode: str | None = None,
    slotId: str | None = None,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    student_ids = [student.id for student in own_students_query(db, teacher).filter(Student.is_active == True).all()]
    return GetAnnualCompetitionLiveMonitoring(
        db, EventId=event_id, StudentIdsFilter=student_ids, CompetitionLevelCode=levelCode or None, SlotId=slotId or None
    )


@router.get("/competition/annual/events/{event_id}/results")
def teacher_list_annual_competition_results(
    event_id: str, competitionLevelCode: str | None = None, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)
):
    student_ids = [student.id for student in own_students_query(db, teacher).filter(Student.is_active == True).all()]
    return ListAnnualCompetitionResultsForRoster(db, EventId=event_id, StudentIdsFilter=student_ids, CompetitionLevelCode=competitionLevelCode)


# Phase E: practice's own roster results -- practice has no
# CompetitionEventAssignment to scope a roster through (see
# ListAnnualCompetitionPracticeResultsForRoster's own docstring), so this is
# a separate endpoint from /results above rather than a query param on it.
# 2026-09-12 (Shailesh, decoupling): dropped the {event_id} path segment --
# practice has no event anymore.
@router.get("/competition/annual/practice-results")
def teacher_list_annual_competition_practice_results(
    competitionLevelCode: str | None = None, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)
):
    student_ids = [student.id for student in own_students_query(db, teacher).filter(Student.is_active == True).all()]
    return ListAnnualCompetitionPracticeResultsForRoster(
        db, StudentIdsFilter=student_ids, CompetitionLevelCode=competitionLevelCode
    )


# Practice Reports feature, package 2 (Shailesh, 2026-09-16): teacher's own
# per-student view, scoped to this teacher's roster the same way
# ensure_teacher_attempt_access already does elsewhere in this file -- a
# student not on this teacher's roster gets 403, never a report for a
# student they don't teach. competitionLevelCode is optional, same as the
# admin route (see annual_competition_practice_report_service.py's module
# docstring).
@router.get("/competition/annual/practice-reports/student/{student_id}")
def teacher_get_annual_competition_practice_report_for_student(
    student_id: str,
    competitionLevelCode: str | None = None,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    own_student = own_students_query(db, teacher, include_demo=True).filter(Student.id == student_id).first()
    if not own_student:
        api_error(403, "FORBIDDEN", "You can view Practice Reports only for your own students.")
    return GetAnnualCompetitionPracticeReportForStudent(db, StudentId=student_id, CompetitionLevelCode=competitionLevelCode)


# Practice Reports feature, package 2: teacher's own per-level (cohort)
# view -- competitionLevelCode is required, mirroring the admin route.
# Scoped to this teacher's own roster via StudentIdsFilter, exactly like
# teacher_list_annual_competition_practice_results above -- a teacher never
# sees another teacher's students' data in this cohort average.
@router.get("/competition/annual/practice-reports/level/{competition_level_code}")
def teacher_get_annual_competition_practice_report_for_level(
    competition_level_code: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)
):
    student_ids = [student.id for student in own_students_query(db, teacher).filter(Student.is_active == True).all()]
    return GetAnnualCompetitionPracticeReportForLevel(
        db, CompetitionLevelCode=competition_level_code, StudentIdsFilter=student_ids
    )


# Daily Practice Leaderboard feature (Shailesh, 2026-09-28): teacher's own
# roster-scoped sibling of the admin daily route above, mirroring how the
# cumulative level route is scoped just above this one.
@router.get("/competition/annual/practice-reports/level/{competition_level_code}/daily")
def teacher_get_annual_competition_practice_daily_leaderboard_for_level(
    competition_level_code: str, date: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)
):
    student_ids = [student.id for student in own_students_query(db, teacher).filter(Student.is_active == True).all()]
    return GetAnnualCompetitionPracticeDailyLeaderboardForLevel(
        db, CompetitionLevelCode=competition_level_code, Date=date, StudentIdsFilter=student_ids
    )


# 2026-09-14 batch (Shailesh): the teacher-facing "View" action on both the
# Practice and Official results tables above -- same Answer Sheet + Scorecard
# review screen admin/student already see, gated the same way for both flows
# (see GetCompetitionEventAttemptReviewForTeacher's own docstring): a
# PRACTICE attempt is visible the instant the student submits it, an
# OFFICIAL attempt only once an admin releases results. One endpoint, no
# attempt_type query param -- the frontend just needs an attemptId, which
# both roster tables already carry.
@router.get("/competition/annual/attempts/{attempt_id}/review")
def teacher_get_annual_competition_attempt_review(
    attempt_id: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)
):
    student_ids = [student.id for student in own_students_query(db, teacher, include_demo=True).filter(Student.is_active == True).all()]
    return GetCompetitionEventAttemptReviewForTeacher(db, attempt_id, StudentIdsFilter=student_ids)


@router.get("/demo-students")
def teacher_demo_students(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """2026-10-14: the demo / test accounts, so the screens can mark them
    "Demo" while "Show Demo Accounts" is on (app/services/demo_students.py)."""
    Rows = db.query(Student.id, Student.student_code).filter(Student.is_demo == True).all()  # noqa: E712
    return {"students": [{"studentId": Row[0], "studentCode": Row[1]} for Row in Rows]}


@router.get("/dashboard")
def teacher_dashboard(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    students = own_students_query(db, teacher).all()
    student_ids = [student.id for student in students]

    if not student_ids:
        return {
            "studentCount": 0,
            "activeStudentCount": 0,
            "assignmentCount": 0,
            "completedAttemptCount": 0,
            "averageAccuracy": 0,
        }

    active_student_count = sum(1 for student in students if getattr(student, "is_active", True))

    assignments = db.query(Assignment).filter(Assignment.is_active == True).all()
    relevant_assignment_ids = []

    for assignment in assignments:
        if assignment.assigned_to_type == "STUDENT" and assignment.assigned_to_id in student_ids:
            relevant_assignment_ids.append(assignment.id)
        elif assignment.assigned_to_type == "LEVEL":
            if any(student.current_level_id == assignment.assigned_to_id for student in students):
                relevant_assignment_ids.append(assignment.id)

    completed_attempts_query = db.query(Attempt).filter(
        Attempt.student_id.in_(student_ids),
        Attempt.status.in_(["SUBMITTED", "AUTO_SUBMITTED", "COMPLETED"]),
    )

    completed_attempt_count = completed_attempts_query.count()
    avg_accuracy = completed_attempts_query.with_entities(func.avg(Attempt.accuracy_percentage)).scalar()

    return {
        "studentCount": len(students),
        "activeStudentCount": active_student_count,
        "assignmentCount": len(set(relevant_assignment_ids)),
        "completedAttemptCount": completed_attempt_count,
        "averageAccuracy": round_half_up(float(avg_accuracy or 0)),
    }



def attempt_score(attempt: Attempt) -> float:
    return float(getattr(attempt, "score", getattr(attempt, "total_score", 0)) or 0)


def attempt_total_marks(attempt: Attempt) -> float:
    return float(getattr(attempt, "total_marks", getattr(attempt, "max_score", 0)) or 0)


def attempt_accuracy(attempt: Attempt) -> float:
    explicit = getattr(attempt, "accuracy", None)
    if explicit is not None:
        return float(explicit or 0)

    stored = getattr(attempt, "accuracy_percentage", None)
    if stored is not None:
        return float(stored or 0)

    total = attempt_total_marks(attempt)
    if total <= 0:
        return 0

    return round((attempt_score(attempt) / total) * 100)


def student_payload(db: Session, student: Student, lesson_progress: dict | None = None) -> dict:
    lesson_progress = lesson_progress or {}
    user = db.get(User, student.user_id)
    module = db.get(Module, student.current_module_id) if student.current_module_id else None
    level = db.get(Level, student.current_level_id) if student.current_level_id else None

    # Assignment visibility for this student includes:
    # 1) assignments directly assigned to the student
    # 2) level assignments matching the student's current level
    direct_assignments = (
        db.query(Assignment)
        .filter(
            Assignment.assigned_to_type == "STUDENT",
            Assignment.assigned_to_id == student.id,
            Assignment.is_active == True,
        )
        .all()
    )
    level_assignments = (
        db.query(Assignment)
        .filter(
            Assignment.assigned_to_type == "LEVEL",
            Assignment.assigned_to_id == student.current_level_id,
            Assignment.is_active == True,
        )
        .all()
        if student.current_level_id
        else []
    )

    assignments_by_id = {}
    for assignment in direct_assignments + level_assignments:
        assignments_by_id[assignment.id] = assignment
    visible_assignments = list(assignments_by_id.values())

    attempts = db.query(Attempt).filter(Attempt.student_id == student.id).all()
    # 2026-09-17 (Shailesh: "never ever anywhere"): self-heal before this
    # roster card's completed/in-progress counts and latest score are read.
    attempts = [ensure_active_or_auto_submit(db, attempt) for attempt in attempts]
    completed_statuses = ["SUBMITTED", "AUTO_SUBMITTED", "COMPLETED"]
    completed_attempts = [a for a in attempts if a.status in completed_statuses]
    latest = sorted(
        completed_attempts,
        key=lambda a: a.submitted_at or a.started_at,
        reverse=True,
    )[0] if completed_attempts else None

    latest_attempt_by_assignment: dict[str, Attempt] = {}
    for attempt in sorted(attempts, key=lambda a: a.started_at or a.created_at, reverse=True):
        if attempt.assignment_id and attempt.assignment_id not in latest_attempt_by_assignment:
            latest_attempt_by_assignment[attempt.assignment_id] = attempt

    completed_assignment_count = 0
    pending_assignment_count = 0
    in_progress_assignment_count = 0

    for assignment in visible_assignments:
        latest_for_assignment = latest_attempt_by_assignment.get(assignment.id)
        if not latest_for_assignment:
            pending_assignment_count += 1
        elif latest_for_assignment.status in completed_statuses:
            completed_assignment_count += 1
        else:
            in_progress_assignment_count += 1

    accuracy_values = [attempt_accuracy(a) for a in completed_attempts]
    average_accuracy = round_half_up(sum(accuracy_values) / len(accuracy_values)) if accuracy_values else None
    below_benchmark_attempts = NeedsReattemptAttempts(completed_attempts, BENCHMARK_PERCENTAGE)

    latest_activity_at = None
    if latest:
        latest_activity_at = latest.submitted_at or latest.started_at

    if not visible_assignments:
        attention = "NO_ASSIGNMENT"
    elif pending_assignment_count > 0 or in_progress_assignment_count > 0:
        attention = "NEEDS_FOLLOW_UP"
    elif average_accuracy is None:
        attention = "NO_ATTEMPT_YET"
    elif below_benchmark_attempts:
        attention = "BELOW_BENCHMARK"
    elif average_accuracy < 80:
        attention = "NEEDS_PRACTICE"
    else:
        attention = "ON_TRACK"

    return {
        "studentId": student.id,
        "userId": student.user_id,
        "studentName": user.full_name if user else "",
        "studentCode": student.student_code,
        "customId": student.custom_id,
        "className": student.class_name,
        "section": student.section,
        "schoolName": student.school_name,
        "photoUrl": public_profile_photo_url(user, student.photo_url or (user.photo_url if user else None)) if user else student.photo_url,
        "profilePhotoUrl": public_profile_photo_url(user, student.photo_url or (user.photo_url if user else None)) if user else student.photo_url,
        "currentModuleId": student.current_module_id,
        "currentLevelId": student.current_level_id,
        "currentModuleCode": module.module_code if module else None,
        "currentLevelCode": level.level_code if level else None,
        "isActive": student.is_active,
        "status": "ACTIVE" if student.is_active else "INACTIVE",
        "assignedAssignments": len(visible_assignments),
        "completedAssignments": completed_assignment_count,
        "pendingAssignments": pending_assignment_count,
        "inProgressAssignments": in_progress_assignment_count,
        "completedAttempts": len(completed_attempts),
        "belowBenchmarkAttempts": CountNeedsReattemptConcepts(completed_attempts, BENCHMARK_PERCENTAGE),
        "requiresAttention": bool(below_benchmark_attempts),
        "benchmarkPercentage": BENCHMARK_PERCENTAGE,
        "latestScore": attempt_score(latest) if latest else None,
        "latestAccuracy": attempt_accuracy(latest) if latest else None,
        "averageAccuracy": average_accuracy,
        "latestActivityAt": latest_activity_at.isoformat() if latest_activity_at else None,
        # Last Seen (Shailesh, 2026-09-02): real login/session recency, distinct from
        # "latestActivityAt" above (which only moves on a completed DPS/assessment
        # attempt) -- kept fresh by get_current_user's activity-tracking side effect
        # in dependencies.py, debounced to about a minute.
        "lastActiveAt": user.last_active_at.isoformat() if user and user.last_active_at else None,
        "attention": attention,
        "currentLessonId": lesson_progress.get("currentLessonId"),
        "currentLessonNumber": lesson_progress.get("currentLessonNumber"),
        "currentLessonTitle": lesson_progress.get("currentLessonTitle"),
        "clearedInCurrentLesson": lesson_progress.get("clearedInCurrentLesson", 0),
        "totalInCurrentLesson": lesson_progress.get("totalInCurrentLesson", 0),
        "assignableInCurrentLesson": lesson_progress.get("assignableInCurrentLesson", False),
        "isNewToLevel": lesson_progress.get("isNewToLevel", True),
        "assignableDpsIds": lesson_progress.get("assignableDpsIds", []),
        "levelComplete": lesson_progress.get("levelComplete", False),
        "previousLessonNumber": lesson_progress.get("previousLessonNumber"),
        "previousLessonTitle": lesson_progress.get("previousLessonTitle"),
        # 2026-10-15: whether each lesson has been given to this student
        # (Assign Practice and My Students show "Not Assigned" / "Assigned").
        "currentLessonStatus": lesson_progress.get("currentLessonStatus"),
        "lessonStatus": lesson_progress.get("lessonStatus", {}),
    }


def dps_payload(db: Session, dps: DPS) -> dict:
    lesson = db.get(Lesson, dps.lesson_id)
    level = db.get(Level, lesson.level_id) if lesson else None
    module = db.get(Module, level.module_id) if level else None
    required_dps_count = teacher_level_total_dps_count(db, level.id if level else None)
    return {
        "dpsId": dps.id,
        "dpsNumber": dps.dps_number,
        "dpsTitle": dps.dps_title,
        "questionCount": dps.default_question_count,
        "durationSeconds": dps.default_duration_seconds,
        "lessonId": lesson.id if lesson else None,
        "lessonNumber": lesson.lesson_number if lesson else None,
        "lessonTitle": lesson.lesson_title if lesson else None,
        "levelId": level.id if level else None,
        "levelCode": level.level_code if level else None,
        "levelName": level.level_name if level else None,
        "requiredDpsCount": required_dps_count,
        "requiredDPSCount": required_dps_count,
        "totalDpsCount": required_dps_count,
        "totalDPSCount": required_dps_count,
        "levelDpsCount": required_dps_count,
        "levelDPSCount": required_dps_count,
        "moduleId": module.id if module else None,
        "moduleCode": module.module_code if module else None,
        "moduleName": module.module_name if module else None,
        "publicationStatus": getattr(dps, "publication_status", "DRAFT") or "DRAFT",
    }



def ensure_teacher_attempt_access(db: Session, teacher: Teacher, attempt_id: str) -> Attempt:
    attempt = db.get(Attempt, attempt_id)
    if not attempt:
        api_error(404, "NOT_FOUND", "Attempt not found.")

    own_student = own_students_query(db, teacher, include_demo=True).filter(Student.id == attempt.student_id).first()
    if not own_student:
        api_error(403, "FORBIDDEN", "You can review attempts only for your own students.")

    # 2026-09-17 (Shailesh: "never ever anywhere"): single choke point for
    # every teacher-facing DPS attempt read (teacher_attempt_result and any
    # other route built on this helper) -- self-heal here once instead of at
    # each call site, mirroring admin_attempt_detail's own fix.
    return ensure_active_or_auto_submit(db, attempt)


def attempt_payload(db: Session, attempt: Attempt) -> dict:
    assignment = db.get(Assignment, attempt.assignment_id)
    student = db.get(Student, attempt.student_id)
    student_user = db.get(User, student.user_id) if student else None
    dps = db.get(DPS, assignment.dps_id) if assignment else None
    dps_data = dps_payload(db, dps) if dps else {}
    return {
        "attemptId": attempt.id,
        "assignmentId": assignment.id if assignment else None,
        "studentId": student.id if student else None,
        "studentName": student_user.full_name if student_user else "-",
        "studentCode": student.student_code if student else "-",
        "title": assignment.title if assignment else "-",
        "status": attempt.status,
        "score": attempt_score(attempt),
        "totalMarks": attempt_total_marks(attempt),
        "accuracy": attempt_accuracy(attempt),
        "correctCount": attempt.correct_count,
        "wrongCount": attempt.wrong_count,
        "unansweredCount": attempt.unanswered_count,
        "timeTakenSeconds": attempt.time_taken_seconds,
        **benchmark_payload_for_attempt(attempt),
        "startedAt": attempt.started_at.isoformat() if attempt.started_at else None,
        "submittedAt": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        "attemptDate": attempt.started_at.isoformat() if attempt.started_at else None,
        "completedDate": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        **dps_data,
    }



@router.get("/notifications")
def teacher_notifications(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    students = own_students_query(db, teacher).all()
    student_ids = [student.id for student in students]
    if not student_ids:
        return {"notifications": []}

    student_by_id = {student.id: student for student in students}
    notifications = []

    attempts = (
        db.query(Attempt)
        .filter(Attempt.student_id.in_(student_ids), Attempt.status.in_(["SUBMITTED", "AUTO_SUBMITTED", "COMPLETED"]))
        .order_by(Attempt.submitted_at.desc().nullslast())
        .limit(25)
        .all()
    )

    for attempt in attempts:
        student = student_by_id.get(attempt.student_id) or db.get(Student, attempt.student_id)
        student_user = db.get(User, student.user_id) if student else None
        assignment = db.get(Assignment, attempt.assignment_id) if attempt.assignment_id else None
        accuracy = float(attempt.accuracy_percentage or 0)

        if accuracy < 70:
            tone = "danger"
            title = "Student needs support"
            message = f"{student_user.full_name if student_user else 'A student'} scored {accuracy:g}% below the 70% benchmark. Review mistakes and guide the student."
        elif accuracy >= 90:
            tone = "success"
            title = "Excellent student performance"
            message = f"{student_user.full_name if student_user else 'A student'} scored {accuracy:g}%. Encourage continued excellence."
        else:
            tone = "warning"
            title = "Good progress"
            message = f"{student_user.full_name if student_user else 'A student'} scored {accuracy:g}%. Motivate the student to reach 90%+."

        notifications.append({
            "id": f"teacher-attempt-{attempt.id}",
            "title": title,
            "message": message,
            "tone": tone,
            "targetUrl": f"/teacher/results/{attempt.id}",
            "createdAt": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
            "assignmentType": assignment.assignment_type if assignment else None,
        })

    assignments = db.query(Assignment).filter(Assignment.is_active == True).order_by(Assignment.created_at.desc()).limit(30).all()

    for assignment in assignments:
        if assignment.assigned_to_type == "STUDENT":
            target_students = [student_by_id[assignment.assigned_to_id]] if assignment.assigned_to_id in student_by_id else []
        elif assignment.assigned_to_type == "LEVEL":
            target_students = [student for student in students if student.current_level_id == assignment.assigned_to_id]
        else:
            target_students = []

        if not target_students:
            continue

        pending_count = 0
        for student in target_students:
            latest = latest_attempt_for_assignment(db, assignment.id, student.id)
            if not latest or latest.status not in ["SUBMITTED", "AUTO_SUBMITTED", "COMPLETED"]:
                pending_count += 1

        if pending_count:
            notifications.append({
                "id": f"teacher-assignment-{assignment.id}-pending-{pending_count}",
                "title": f"{pending_count} student(s) pending",
                "message": f"{assignment.title} is still pending for {pending_count} of your student(s).",
                "tone": "info",
                "targetUrl": "/teacher/assessments" if assignment.assignment_type == "ASSESSMENT" else "/teacher/assignment-tracker",
                "createdAt": assignment.created_at.isoformat() if assignment.created_at else None,
                "assignmentType": assignment.assignment_type,
            })

    notifications = sorted(notifications, key=lambda item: item.get("createdAt") or "", reverse=True)
    return {"notifications": notifications[:30]}


@router.get("/students")
def teacher_students(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    students = own_students_query(db, teacher).order_by(Student.student_code.asc()).all()
    lesson_progress_by_student = ComputeLessonProgressByLevelGroups(db, students)
    return {
        "students": [
            student_payload(db, student, lesson_progress_by_student.get(student.id))
            for student in students
        ]
    }


def _NotPublishedLabel(numbers: list[int]) -> str:
    """'DPS 3', 'DPS 3 and 4', 'DPS 3, 4 and 5'."""
    numbers = sorted(numbers)
    if not numbers:
        return ""
    if len(numbers) == 1:
        return f"DPS {numbers[0]}"
    return "DPS " + ", ".join(str(n) for n in numbers[:-1]) + f" and {numbers[-1]}"


def LessonSheetCounts(db: Session, lesson_ids: list[str]) -> dict[str, dict]:
    """Per lesson: every active sheet, how many Admin has published, and the
    numbers of the ones still waiting (2026-11-03, Shailesh: a teacher must
    know "only n number of sheets are getting scheduled and not the entire
    5 sheets" before scheduling a lesson that is only partly published)."""
    result: dict[str, dict] = {}
    if not lesson_ids:
        return result
    for dps in db.query(DPS).filter(DPS.lesson_id.in_(lesson_ids), DPS.is_active == True).all():
        entry = result.setdefault(dps.lesson_id, {"totalSheets": 0, "publishedSheets": 0, "notPublishedDpsNumbers": []})
        entry["totalSheets"] += 1
        if (getattr(dps, "publication_status", "DRAFT") or "DRAFT") == "PUBLISHED":
            entry["publishedSheets"] += 1
        else:
            entry["notPublishedDpsNumbers"].append(dps.dps_number)
    for entry in result.values():
        entry["notPublishedDpsNumbers"].sort()
    return result


@router.get("/available-dps")
def available_dps(
    moduleId: str | None = None,
    levelId: str | None = None,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    students = own_students_query(db, teacher).filter(Student.is_active == True).all()
    ScopedStudents = [
        StudentItem for StudentItem in students
        if (not moduleId or StudentItem.current_module_id == moduleId)
        and (not levelId or StudentItem.current_level_id == levelId)
    ]
    level_ids = sorted({StudentItem.current_level_id for StudentItem in ScopedStudents if StudentItem.current_level_id})
    if not level_ids:
        return EmptyTeacherDpsOptionsResponse(moduleId, levelId)

    # Each DPS row used to look up its module and count its level's DPS on
    # its own (see request_cache.py).
    EnableRequestCache(db)
    PinRows(db, Module, Level, Lesson, User)

    levels = db.query(Level).filter(Level.id.in_(level_ids)).all()
    lessons = db.query(Lesson).filter(Lesson.level_id.in_(level_ids)).order_by(Lesson.lesson_number.asc()).all()
    lesson_ids = [lesson.id for lesson in lessons]
    dps_rows = (
        db.query(DPS)
        .join(Lesson, DPS.lesson_id == Lesson.id)
        .filter(
            DPS.lesson_id.in_(lesson_ids),
            DPS.publication_status == "PUBLISHED",
        )
        .order_by(Lesson.lesson_number.asc(), DPS.dps_number.asc())
        .all()
        if lesson_ids
        else []
    )

    LevelPayloads = [
        {
            "levelId": level.id,
            "levelCode": level.level_code,
            "levelName": level.level_name,
            "studentCount": len([StudentItem for StudentItem in ScopedStudents if StudentItem.current_level_id == level.id]),
        }
        for level in levels
    ]
    DpsPayloads = [dps_payload(db, dps) for dps in dps_rows]
    SheetCounts = LessonSheetCounts(db, lesson_ids)
    LessonPayloads = [
        {
            "lessonId": lesson.id,
            "levelId": lesson.level_id,
            "lessonNumber": lesson.lesson_number,
            "lessonTitle": lesson.lesson_title,
            **SheetCounts.get(lesson.id, {"totalSheets": 0, "publishedSheets": 0, "notPublishedDpsNumbers": []}),
        }
        for lesson in lessons
        if lesson.id in SheetCounts
    ]
    LessonProgressByStudent = ComputeLessonProgressByLevelGroups(db, ScopedStudents)
    StudentPayloads = [
        student_payload(db, StudentItem, LessonProgressByStudent.get(StudentItem.id))
        for StudentItem in ScopedStudents
    ]

    return {
        "summary": {
            "levels": len(LevelPayloads),
            "dps": len(DpsPayloads),
            "students": len(StudentPayloads),
            "assignableStudents": len(StudentPayloads),
        },
        "levels": LevelPayloads,
        "lessons": LessonPayloads,
        "dps": DpsPayloads,
        "students": StudentPayloads,
        "routeStatus": "OK",
        "filters": {"moduleId": moduleId, "levelId": levelId},
    }


@router.get("/assign-dps/options")
def teacher_assign_dps_options(
    moduleId: str | None = None,
    levelId: str | None = None,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    return available_dps(moduleId=moduleId, levelId=levelId, db=db, teacher=teacher)


@router.get("/assignments/options")
def teacher_assignment_options(
    moduleId: str | None = None,
    levelId: str | None = None,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    return available_dps(moduleId=moduleId, levelId=levelId, db=db, teacher=teacher)


# active_reattempt_permission_for_teacher() and student_has_completed_dps()
# now live in app.services.lesson_progress_service (imported above) so the
# same duplicate-block predicate can be shared with the lesson-progress
# "assignable" computation without risking the two drifting apart.


def assign_single_dps_to_students(
    db: Session,
    *,
    dps: DPS,
    teacher: Teacher,
    students: list[Student],
    title: str,
    instructions: str | None,
    start_time: datetime | None = None,
) -> tuple[list[Assignment], list[str]]:
    """Core per-student assignment loop for one DPS, shared by the
    single-sheet /assignments route and the bulk /assignments/lesson route
    below -- duplicate-assignment blocking and reattempt handling must stay
    byte-for-byte identical between the two, not two copies that can drift.
    """
    created: list[Assignment] = []
    blocked_students: list[str] = []

    for student in students:
        existing_assignment = (
            db.query(Assignment)
            .filter(
                Assignment.dps_id == dps.id,
                Assignment.assigned_to_type == "STUDENT",
                Assignment.assigned_to_id == student.id,
                Assignment.is_active == True,
            )
            .order_by(Assignment.created_at.desc())
            .first()
        )

        reattempt_permission = active_reattempt_permission_for_teacher(db, student.id, dps.id)
        if existing_assignment or student_has_completed_dps(db, student.id, dps.id):
            if not reattempt_permission:
                user = db.get(User, student.user_id)
                blocked_students.append(user.full_name if user else student.student_code)
                continue

            source_attempt = db.get(Attempt, reattempt_permission.attempt_id) if hasattr(reattempt_permission, "attempt_id") else None
            if not source_attempt:
                source_attempt = (
                    db.query(Attempt)
                    .filter(Attempt.student_id == student.id, Attempt.dps_id == dps.id, Attempt.status.in_(["SUBMITTED", "AUTO_SUBMITTED", "COMPLETED"]))
                    .order_by(Attempt.attempt_number.desc(), Attempt.started_at.desc())
                    .first()
                )
            if not source_attempt:
                user = db.get(User, student.user_id)
                blocked_students.append(user.full_name if user else student.student_code)
                continue

            assignment = BuildManualRetryAssignment(
                db,
                StudentItem=student,
                SourceAttempt=source_attempt,
                AssignedByUserId=teacher.user_id,
                Title=title,
                Instructions=instructions,
            )
            reattempt_permission.status = "USED"
            reattempt_permission.used_at = datetime.now(timezone.utc)
            reattempt_permission.used_assignment_id = assignment.id
            created.append(assignment)
            continue

        assignment = create_assignment(
            db,
            assignment_type="PRACTICE",
            dps_id=dps.id,
            assigned_by_user_id=teacher.user_id,
            assigned_to_type="STUDENT",
            assigned_to_id=student.id,
            title=title,
            instructions=instructions or "Complete this practice within the given time.",
            allow_reattempt=False,
            start_time=start_time,
        )
        created.append(assignment)

    return created, blocked_students


@router.post("/assignments")
def assign_dps_to_students(
    payload: TeacherAssignRequest,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    if not payload.studentIds:
        api_error(400, "VALIDATION_ERROR", "Select at least one student.")

    dps = db.get(DPS, payload.dpsId)
    if not dps:
        api_error(404, "NOT_FOUND", "DPS not found.")
    if (getattr(dps, "publication_status", "DRAFT") or "DRAFT") != "PUBLISHED":
        api_error(403, "DPS_NOT_PUBLISHED", "This DPS has not been published by Admin yet.")
    lesson = db.get(Lesson, dps.lesson_id)
    level = db.get(Level, lesson.level_id) if lesson else None
    if not level:
        api_error(404, "NOT_FOUND", "DPS level not found.")

    own_students = own_students_query(db, teacher, include_demo=True).filter(Student.id.in_(payload.studentIds)).all()
    if len(own_students) != len(set(payload.studentIds)):
        api_error(403, "FORBIDDEN", "You can assign DPS only to your own students.")

    invalid_students = [student for student in own_students if student.current_level_id != level.id]
    if invalid_students:
        names = []
        for student in invalid_students:
            user = db.get(User, student.user_id)
            names.append(user.full_name if user else student.student_code)
        api_error(400, "LEVEL_MISMATCH", f"DPS can only be assigned to students in {level.level_code}. Mismatch: {', '.join(names)}")

    title = payload.title or f"{level.level_code} Lesson {lesson.lesson_number} - DPS {dps.dps_number} Practice"
    created, blocked_students = assign_single_dps_to_students(
        db,
        dps=dps,
        teacher=teacher,
        students=own_students,
        title=title,
        instructions=payload.instructions,
    )

    if blocked_students and not created:
        api_error(
            409,
            "DUPLICATE_ASSIGNMENT_BLOCKED",
            "This DPS has already been assigned to: "
            + ", ".join(blocked_students)
            + ". Admin can unlock the existing assignment for a reattempt if needed.",
        )

    NotifyPracticeAssignmentsCreated(db, assignment_ids=[assignment.id for assignment in created], actor_user_id=teacher.user_id)
    db.commit()
    message = f"Assigned DPS to {len(created)} student(s)."
    if blocked_students:
        message += " Skipped already-assigned student(s): " + ", ".join(blocked_students) + "."

    return {
        "created": True,
        "message": message,
        "assignmentIds": [assignment.id for assignment in created],
    }


@router.post("/assignments/lesson")
def assign_lesson_dps_to_students(
    payload: TeacherBulkAssignRequest,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """Assign every PUBLISHED DPS sheet under one lesson to the same set of
    students in one call -- the "Assign All Sheets" bulk action. Reuses
    assign_single_dps_to_students() per sheet so duplicate/reattempt
    handling matches the single-sheet route exactly; the only new behavior
    is looping over the lesson's sheets and aggregating the results.
    """
    if not payload.studentIds:
        api_error(400, "VALIDATION_ERROR", "Select at least one student.")

    lesson = db.get(Lesson, payload.lessonId)
    if not lesson:
        api_error(404, "NOT_FOUND", "Lesson not found.")
    level = db.get(Level, lesson.level_id)
    if not level:
        api_error(404, "NOT_FOUND", "Lesson level not found.")

    all_lesson_dps = (
        db.query(DPS)
        .filter(DPS.lesson_id == lesson.id, DPS.is_active == True)
        .order_by(DPS.dps_number.asc())
        .all()
    )
    publishable_dps = [dps for dps in all_lesson_dps if (getattr(dps, "publication_status", "DRAFT") or "DRAFT") == "PUBLISHED"]
    if not publishable_dps:
        api_error(403, "DPS_NOT_PUBLISHED", "No published DPS sheets are available for this lesson yet.")

    own_students = own_students_query(db, teacher, include_demo=True).filter(Student.id.in_(payload.studentIds)).all()
    if len(own_students) != len(set(payload.studentIds)):
        api_error(403, "FORBIDDEN", "You can assign DPS only to your own students.")

    invalid_students = [student for student in own_students if student.current_level_id != level.id]
    if invalid_students:
        names = []
        for student in invalid_students:
            user = db.get(User, student.user_id)
            names.append(user.full_name if user else student.student_code)
        api_error(400, "LEVEL_MISMATCH", f"DPS can only be assigned to students in {level.level_code}. Mismatch: {', '.join(names)}")

    all_created: list[Assignment] = []
    blocked_pairs: list[str] = []

    for dps in publishable_dps:
        title = f"{level.level_code} Lesson {lesson.lesson_number} - DPS {dps.dps_number} Practice"
        created, blocked_students = assign_single_dps_to_students(
            db,
            dps=dps,
            teacher=teacher,
            students=own_students,
            title=title,
            instructions=payload.instructions,
        )
        all_created.extend(created)
        blocked_pairs.extend(f"DPS {dps.dps_number} – {name}" for name in blocked_students)

    if not all_created and blocked_pairs:
        api_error(
            409,
            "DUPLICATE_ASSIGNMENT_BLOCKED",
            "Every sheet in this lesson is already assigned to the selected student(s). "
            "Admin can unlock existing assignments for a reattempt if needed.",
        )

    NotifyPracticeAssignmentsCreated(db, assignment_ids=[assignment.id for assignment in all_created], actor_user_id=teacher.user_id)
    db.commit()

    sheet_count = len(publishable_dps)
    total_dps_count = len(all_lesson_dps)
    message = f"Assigned {sheet_count} sheet(s) to {len(own_students)} student(s)."
    not_published_numbers = [dps.dps_number for dps in all_lesson_dps if dps not in publishable_dps]
    if not_published_numbers:
        message += (
            f" Only {sheet_count} of {total_dps_count} sheets in this lesson are published: "
            f"{_NotPublishedLabel(not_published_numbers)} {'is' if len(not_published_numbers) == 1 else 'are'} not published yet. "
            "Assign them once Admin publishes them."
        )
    if blocked_pairs:
        message += f" Skipped {len(blocked_pairs)} already-assigned combination(s)."

    return {
        "created": True,
        "message": message,
        "assignmentIds": [assignment.id for assignment in all_created],
        "sheetsAssigned": sheet_count,
        "totalSheetsInLesson": total_dps_count,
        "notPublishedDpsNumbers": not_published_numbers,
        "studentsAssigned": len(own_students),
    }


IST = timezone(timedelta(hours=5, minutes=30))


def _ScheduleDateToStartTimeUtc(date_str: str) -> datetime:
    """Interpret a teacher-picked 'YYYY-MM-DD' date as IST midnight (the
    start of that school day in India Standard Time), then convert to UTC
    for storage -- Assignment.start_time is always stored/compared in UTC
    (see validate_assignment_access() in assignment_service.py). Raises
    ValueError on a malformed date string; callers turn that into a 400.
    """
    naive = datetime.strptime(date_str, "%Y-%m-%d")
    ist_midnight = naive.replace(tzinfo=IST)
    return ist_midnight.astimezone(timezone.utc)


@router.post("/assignments/schedule")
def schedule_lesson_dps_to_students(
    payload: TeacherScheduleAssignRequest,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """Assign several specific DPS sheets from one lesson to the same
    student(s) in a single call, each sheet unlocking on its own
    teacher-chosen date -- the weekly Mon-Fri practice scheduler, so a
    teacher can line up a whole week (or a whole batch's week) at once
    instead of logging in daily to assign one sheet at a time.

    The teacher picks ONE shared date grid for the lesson (sheet N -> date
    N), but each selected student is individually re-mapped onto it: this
    student's own still-eligible sheets (in lesson order) are zipped
    against that same date sequence, so date-slot 0 always lands on
    whichever sheet is genuinely next for THIS student, not on a fixed
    dpsId that student may have already cleared. Fans out to
    assign_single_dps_to_students() once per (sheet, date) group produced
    by that per-student remap -- the exact same shared per-student loop the
    single-sheet and "Assign All Sheets" routes above use -- so
    duplicate-assignment blocking and reattempt handling stay identical,
    not a second copy that can drift.
    """
    if not payload.studentIds:
        api_error(400, "VALIDATION_ERROR", "Select at least one student.")
    if not payload.scheduleItems:
        api_error(400, "VALIDATION_ERROR", "Schedule at least one sheet.")

    lesson = db.get(Lesson, payload.lessonId)
    if not lesson:
        api_error(404, "NOT_FOUND", "Lesson not found.")
    level = db.get(Level, lesson.level_id)
    if not level:
        api_error(404, "NOT_FOUND", "Lesson level not found.")

    own_students = own_students_query(db, teacher, include_demo=True).filter(Student.id.in_(payload.studentIds)).all()
    if len(own_students) != len(set(payload.studentIds)):
        api_error(403, "FORBIDDEN", "You can assign DPS only to your own students.")

    invalid_students = [student for student in own_students if student.current_level_id != level.id]
    if invalid_students:
        names = []
        for student in invalid_students:
            user = db.get(User, student.user_id)
            names.append(user.full_name if user else student.student_code)
        api_error(400, "LEVEL_MISMATCH", f"DPS can only be assigned to students in {level.level_code}. Mismatch: {', '.join(names)}")

    # Canonical "slot sequence" for this schedule: the sheets the teacher
    # put a date next to, in lesson order (dps_number ascending). This
    # ordering -- not the literal dpsId a slot happens to carry -- is what
    # gets applied per student below: slot 0 is "the earliest date in this
    # schedule", slot 1 the next, and so on.
    ordered_entries: list[tuple[DPS, datetime, str]] = []
    warnings: list[str] = []
    for item in payload.scheduleItems:
        dps = db.get(DPS, item.dpsId)
        if not dps or dps.lesson_id != lesson.id:
            api_error(400, "VALIDATION_ERROR", "One of the scheduled sheets does not belong to this lesson.")
        if (getattr(dps, "publication_status", "DRAFT") or "DRAFT") != "PUBLISHED":
            api_error(403, "DPS_NOT_PUBLISHED", f"DPS {dps.dps_number} has not been published by Admin yet.")
        try:
            start_time = _ScheduleDateToStartTimeUtc(item.date)
        except ValueError:
            api_error(400, "VALIDATION_ERROR", f"'{item.date}' is not a valid date (expected YYYY-MM-DD).")
        ordered_entries.append((dps, start_time, item.date))
    ordered_entries.sort(key=lambda entry: entry[0].dps_number)
    slot_dates = [entry[1] for entry in ordered_entries]
    dps_by_id = {entry[0].id: entry[0] for entry in ordered_entries}

    # Personalize per student. A teacher building the weekly schedule sees
    # ONE shared date grid for the whole lesson ("DPS 1 -> Mon, DPS 2 ->
    # Tue, ..."), but each selected student can be at a different point in
    # it -- a sheet they already cleared individually earlier, an open
    # reattempt, etc. Applying a slot's dpsId literally to every student
    # (the previous behavior) is exactly the bug reported 2026-09-03
    # (Shailesh: "when a week is scheduled atleast 1 sheet that belongs to
    # today's date should appear... right now it always shows 0 assigned"):
    # a partway-through student's slot-0 sheet was frequently one they'd
    # already cleared, which the duplicate guard inside
    # assign_single_dps_to_students() then silently skipped, while their
    # genuinely-next sheet got pushed onto a later slot instead of landing
    # on slot 0 (today).
    #
    # Fix: recompute each student's OWN live eligibility -- never trust a
    # frontend eligibility snapshot that may already be stale -- via the
    # same ComputeLessonProgressForStudents()/assignableDpsIds machinery the
    # picker UI itself uses (byte-for-byte the same is_assignable_now()
    # predicate assign_single_dps_to_students() applies), walk THIS
    # student's own remaining eligible sheets in lesson order, and zip them
    # against the teacher's slot sequence positionally. Slot 0 then always
    # lands on this student's own next eligible sheet, never a fixed dpsId
    # that might already be done for them.
    progress_by_student = ComputeLessonProgressForStudents(db, own_students, level.id)

    plan: dict[tuple[str, datetime], list[Student]] = {}
    students_with_nothing_left: list[str] = []
    for student in own_students:
        assignable_ids = set(progress_by_student.get(student.id, {}).get("assignableDpsIds", []))
        students_eligible_dps = [entry[0] for entry in ordered_entries if entry[0].id in assignable_ids]
        if not students_eligible_dps:
            user = db.get(User, student.user_id)
            students_with_nothing_left.append(user.full_name if user else student.student_code)
            continue
        for slot_index, dps in enumerate(students_eligible_dps):
            if slot_index >= len(slot_dates):
                break
            plan.setdefault((dps.id, slot_dates[slot_index]), []).append(student)

    all_created: list[Assignment] = []
    blocked_pairs: list[str] = []

    for (dps_id, start_time), plan_students in plan.items():
        dps = dps_by_id[dps_id]
        day_label = start_time.astimezone(IST).strftime("%a, %d %b")
        title = f"{level.level_code} Lesson {lesson.lesson_number} - DPS {dps.dps_number} Practice ({day_label})"
        created, blocked_students = assign_single_dps_to_students(
            db,
            dps=dps,
            teacher=teacher,
            students=plan_students,
            title=title,
            instructions=payload.instructions,
            start_time=start_time,
        )
        all_created.extend(created)
        blocked_pairs.extend(f"DPS {dps.dps_number} - {name}" for name in blocked_students)

    if not all_created:
        if students_with_nothing_left and len(students_with_nothing_left) == len(own_students):
            api_error(
                409,
                "DUPLICATE_ASSIGNMENT_BLOCKED",
                "Every selected student has already been assigned or completed every sheet in this lesson. "
                "Admin can unlock existing assignments for a reattempt if needed.",
            )
        if blocked_pairs:
            api_error(
                409,
                "DUPLICATE_ASSIGNMENT_BLOCKED",
                "Every scheduled sheet is already assigned to the selected student(s). "
                "Admin can unlock existing assignments for a reattempt if needed.",
            )

    # Only notify for sheets that unlock immediately (today or earlier) --
    # notifying a student about a sheet that is still locked for days would
    # be confusing (a "go do it now" ping for something they can't open
    # yet). There is no scheduled-job infrastructure in this codebase to
    # fire a notification exactly when a future start_time arrives, and
    # building one is out of scope for this feature -- the sheet simply
    # appears in the student's practice list on its own day instead.
    now_utc = datetime.now(timezone.utc)
    immediate_assignment_ids = [
        assignment.id for assignment in all_created
        if not assignment.start_time or assignment.start_time <= now_utc
    ]
    if immediate_assignment_ids:
        NotifyPracticeAssignmentsCreated(db, assignment_ids=immediate_assignment_ids, actor_user_id=teacher.user_id)
    db.commit()

    students_actually_scheduled = len(own_students) - len(students_with_nothing_left)
    # 2026-11-03: count what was really scheduled (each student only gets
    # the sheets they still need), and say plainly when part of the lesson
    # is not published yet.
    scheduled_sheet_ids = {dps_id for (dps_id, _start), _students in plan.items()}
    message = f"Scheduled {len(scheduled_sheet_ids)} sheet(s) to {students_actually_scheduled} student(s)."
    sheet_counts = LessonSheetCounts(db, [lesson.id]).get(lesson.id, {})
    not_published_numbers = sheet_counts.get("notPublishedDpsNumbers", [])
    if not_published_numbers:
        message += (
            f" Only {sheet_counts.get('publishedSheets', 0)} of {sheet_counts.get('totalSheets', 0)} sheets in this lesson are published: "
            f"{_NotPublishedLabel(not_published_numbers)} {'is' if len(not_published_numbers) == 1 else 'are'} not published yet. "
            "Schedule them once Admin publishes them."
        )
    if students_with_nothing_left:
        message += (
            f" {len(students_with_nothing_left)} student(s) have no remaining sheets in this lesson "
            "and were skipped."
        )
    if blocked_pairs:
        message += f" Skipped {len(blocked_pairs)} already-assigned combination(s)."

    return {
        "created": True,
        "message": message,
        "assignmentIds": [assignment.id for assignment in all_created],
        "warnings": warnings,
        "studentsAssigned": students_actually_scheduled,
        "sheetsScheduled": len(scheduled_sheet_ids),
        "notPublishedDpsNumbers": not_published_numbers,
    }



def teacher_level_total_dps_count(db: Session, level_id: str | None) -> int:
    if not level_id:
        return 0
    CachedCount = LevelDpsCount(db, level_id)
    if CachedCount is not None:
        return CachedCount
    return (
        db.query(DPS)
        .join(Lesson, DPS.lesson_id == Lesson.id)
        .filter(Lesson.level_id == level_id)
        .count()
    )


def assignment_dps_context(db: Session, assignment: Assignment) -> dict:
    dps = db.get(DPS, assignment.dps_id)
    lesson = db.get(Lesson, dps.lesson_id) if dps else None
    level = db.get(Level, lesson.level_id) if lesson else None
    module = db.get(Module, level.module_id) if level else None
    required_dps_count = teacher_level_total_dps_count(db, level.id if level else None)

    return {
        "dpsId": dps.id if dps else None,
        "dpsNumber": dps.dps_number if dps else None,
        "dpsTitle": dps.dps_title if dps else None,
        "lessonId": lesson.id if lesson else None,
        "lessonNumber": lesson.lesson_number if lesson else None,
        "lessonTitle": lesson.lesson_title if lesson else None,
        "levelId": level.id if level else None,
        "levelCode": level.level_code if level else None,
        "levelName": level.level_name if level else None,
        "requiredDpsCount": required_dps_count,
        "requiredDPSCount": required_dps_count,
        "totalDpsCount": required_dps_count,
        "totalDPSCount": required_dps_count,
        "levelDpsCount": required_dps_count,
        "levelDPSCount": required_dps_count,
        "moduleId": module.id if module else None,
        "moduleCode": module.module_code if module else None,
        "moduleName": module.module_name if module else None,
    }


def active_reattempt_permission_for_assignment(db: Session, assignment_id: str, student_id: str):
    FoundInCache, CachedPermission = OpenReattemptPermission(db, assignment_id, student_id)
    if FoundInCache:
        return CachedPermission
    return (
        db.query(AssignmentReattemptPermission)
        .filter(
            AssignmentReattemptPermission.assignment_id == assignment_id,
            AssignmentReattemptPermission.student_id == student_id,
            AssignmentReattemptPermission.status == "APPROVED",
            AssignmentReattemptPermission.used_at.is_(None),
        )
        .order_by(AssignmentReattemptPermission.allowed_at.asc())
        .first()
    )


def latest_attempt_for_assignment(db: Session, assignment_id: str, student_id: str) -> Attempt | None:
    FoundInCache, attempt = LatestAttemptForAssignmentStudent(db, assignment_id, student_id)
    if not FoundInCache:
        attempt = (
            db.query(Attempt)
            .filter(Attempt.assignment_id == assignment_id, Attempt.student_id == student_id)
            .order_by(Attempt.started_at.desc())
            .first()
        )
    if attempt is None:
        return None
    # 2026-09-17 (Shailesh: "never ever anywhere"): single choke point for
    # every teacher view that shows a "latest attempt" (notifications,
    # assignment tracker, legacy assessment tracker) -- self-heal here once.
    return ensure_active_or_auto_submit(db, attempt)




def all_attempts_for_assignment_student(db: Session, assignment_id: str, student_id: str) -> list[Attempt]:
    attempts = AttemptsForAssignmentStudentInOrder(db, assignment_id, student_id)
    if attempts is None:
        attempts = (
            db.query(Attempt)
            .filter(Attempt.assignment_id == assignment_id, Attempt.student_id == student_id)
            .order_by(Attempt.attempt_number.asc().nullslast(), Attempt.started_at.asc().nullslast(), Attempt.submitted_at.asc().nullslast(), Attempt.id.asc())
            .all()
        )
    # 2026-09-17 (Shailesh: "never ever anywhere"): backs the teacher
    # attempt-history display -- self-heal before status/score are read.
    return [ensure_active_or_auto_submit(db, attempt) for attempt in attempts]


def attempt_history_for_assignment_student(db: Session, assignment: Assignment, student: Student, dps_context: dict | None = None) -> list[dict]:
    Context = dps_context or assignment_dps_context(db, assignment)
    Attempts = all_attempts_for_assignment_student(db, assignment.id, student.id)
    History = []
    for Index, AttemptRow in enumerate(Attempts, start=1):
        SequenceNumber = tracker_attempt_sequence_number(AttemptRow, Index)
        History.append({
            "assignmentId": assignment.id,
            "assignmentTitle": assignment.title,
            "assignmentType": assignment.assignment_type,
            "studentId": student.id,
            "studentCode": student.student_code,
            "className": student.class_name,
            "section": student.section,
            "attemptId": AttemptRow.id,
            "attemptStatus": AttemptRow.status,
            "status": tracker_attempt_status(AttemptRow, None),
            "attemptNumber": SequenceNumber,
            "attemptSequence": SequenceNumber,
            "attemptLabel": f"Re-Attempt {SequenceNumber - 1}" if SequenceNumber > 1 else "Original",
            "isReattempt": SequenceNumber > 1,
            "score": attempt_score(AttemptRow),
            "totalMarks": attempt_total_marks(AttemptRow),
            "accuracy": attempt_accuracy(AttemptRow),
            "correctCount": AttemptRow.correct_count,
            "wrongCount": AttemptRow.wrong_count,
            "unansweredCount": AttemptRow.unanswered_count,
            "timeTakenSeconds": AttemptRow.time_taken_seconds,
            **benchmark_payload_for_attempt(AttemptRow),
            **tracker_date_payload(AttemptRow),
            **Context,
        })
    return History

def tracker_attempt_status(attempt: Attempt | None, reattempt_permission: AssignmentReattemptPermission | None = None) -> str:
    if not attempt:
        return "PENDING"
    if bool(getattr(attempt, "requires_manual_intervention", False)) or str(getattr(attempt, "benchmark_status", "") or "").upper() == "MANUAL_INTERVENTION_REQUIRED":
        return MANUAL_INTERVENTION_STATUS
    if attempt.status in ["SUBMITTED", "AUTO_SUBMITTED", "COMPLETED"]:
        if reattempt_permission:
            return "REATTEMPT_AVAILABLE"
        return "COMPLETED"
    return "IN_PROGRESS"


def tracker_date_payload(attempt: Attempt | None) -> dict:
    if not attempt:
        return {
            "startedAt": None,
            "submittedAt": None,
            "attemptDate": None,
            "completedDate": None,
        }

    return {
        "startedAt": attempt.started_at.isoformat() if attempt.started_at else None,
        "submittedAt": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        "attemptDate": attempt.started_at.isoformat() if attempt.started_at else None,
        "completedDate": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
    }


def tracker_attempt_sequence_number(attempt: Attempt | None, fallback_index: int = 1) -> int:
    """Return display sequence: 1=Original, 2=Re-Attempt 1, 3=Re-Attempt 2."""
    if not attempt:
        return fallback_index
    StoredAttemptNumber = getattr(attempt, "attempt_number", None)
    if StoredAttemptNumber is not None:
        try:
            return int(StoredAttemptNumber or 0) + 1
        except (TypeError, ValueError):
            return fallback_index
    return fallback_index


@router.get("/re-attempts")
def teacher_re_attempts(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Every pending re-attempt of this teacher's active students, for the
    Re-Attempts page and the dashboard's alert and tiles (2026-12-28)."""
    students = own_students_query(db, teacher).filter(Student.is_active == True).all()  # noqa: E712
    return TeacherReattempts(db, students)


@router.get("/assignment-tracker")
def teacher_assignment_tracker(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    own_students = own_students_query(db, teacher).order_by(Student.student_code.asc()).all()
    if not own_students:
        return {
            "summary": {
                "assignedRows": 0,
                "completedRows": 0,
                "pendingRows": 0,
                "inProgressRows": 0,
                "reattemptAvailableRows": 0,
                "uniqueAssignments": 0,
            },
            "rows": [],
        }

    student_ids = [student.id for student in own_students]
    # Settle sheets whose timer ran out first, so the rows and the states
    # below are read after any auto-submit (and the re-attempt it opens).
    HealExpiredPracticeAttempts(db, student_ids)
    level_ids = sorted({student.current_level_id for student in own_students if student.current_level_id})
    students_by_id = {student.id: student for student in own_students}
    students_by_level: dict[str, list[Student]] = {}
    for student in own_students:
        if student.current_level_id:
            students_by_level.setdefault(student.current_level_id, []).append(student)

    student_specific_assignments = (
        db.query(Assignment)
        .filter(
            Assignment.assigned_to_type == "STUDENT",
            Assignment.assigned_to_id.in_(student_ids),
            Assignment.is_active == True,
        )
        .all()
        if student_ids
        else []
    )

    level_assignments = (
        db.query(Assignment)
        .filter(
            Assignment.assigned_to_type == "LEVEL",
            Assignment.assigned_to_id.in_(level_ids),
            Assignment.is_active == True,
        )
        .all()
        if level_ids
        else []
    )

    assignments = student_specific_assignments + level_assignments
    seen_assignment_ids = set()
    rows = []
    # One shared state per student per DPS (dps_chain_state_service): every
    # card, filter and chip on the tracker reads it.
    chain_index = BuildDpsChainIndex(
        db,
        StudentIds=student_ids,
        StudentsByLevel={level_id: [item.id for item in items] for level_id, items in students_by_level.items()},
        Benchmark=BENCHMARK_PERCENTAGE,
    )

    # Read everything the rows need up front (see request_cache.py): this
    # screen used to run ~8 queries per row.
    EnableRequestCache(db)
    PinRows(db, DPS, Lesson, Level, Module, User)
    PrimeAssignmentAttempts(db, [assignment.id for assignment in assignments])
    PrimeOpenReattemptPermissions(db, [assignment.id for assignment in assignments])

    for assignment in assignments:
        seen_assignment_ids.add(assignment.id)
        creator = db.get(User, assignment.assigned_by_user_id) if assignment.assigned_by_user_id else None
        dps_context = assignment_dps_context(db, assignment)

        if assignment.assigned_to_type == "STUDENT":
            target_students = [students_by_id[assignment.assigned_to_id]] if assignment.assigned_to_id in students_by_id else []
        elif assignment.assigned_to_type == "LEVEL":
            target_students = students_by_level.get(assignment.assigned_to_id, [])
        else:
            target_students = []

        for student in target_students:
            student_user = db.get(User, student.user_id)
            attempt = latest_attempt_for_assignment(db, assignment.id, student.id)
            # 2026-09-17 (Shailesh: "never ever anywhere"): self-heal before
            # this row's status/score is computed below -- same bug class as
            # admin's Student Attempt Summary table.
            if attempt:
                attempt = ensure_active_or_auto_submit(db, attempt)
            reattempt_permission = active_reattempt_permission_for_assignment(db, assignment.id, student.id)
            status = tracker_attempt_status(attempt, reattempt_permission)

            rows.append({
                "assignmentId": assignment.id,
                "assignmentTitle": assignment.title,
                "assignmentType": assignment.assignment_type,
                "assignedByName": creator.full_name if creator else "System",
                "assignedByRole": "TEACHER" if creator and creator.role == "TEACHER" else "ADMIN",
                "assignedToType": assignment.assigned_to_type,
                "studentId": student.id,
                "studentName": student_user.full_name if student_user else "-",
                "studentCode": student.student_code,
                "className": student.class_name,
                "section": student.section,
                "status": status,
                "attemptGroupId": assignment.attempt_group_id,
                "assignmentSource": assignment.assignment_source,
                "retryAttemptNumber": assignment.retry_attempt_number,
                "attemptNumber": int(assignment.retry_attempt_number or 0),
                "attemptLabel": f"Re-Attempt {assignment.retry_attempt_number}" if int(assignment.retry_attempt_number or 0) > 0 else "Original",
                "isReattempt": int(assignment.retry_attempt_number or 0) > 0,
                "attemptId": attempt.id if attempt else None,
                "attemptStatus": attempt.status if attempt else None,
                "score": attempt_score(attempt) if attempt else None,
                "totalMarks": attempt_total_marks(attempt) if attempt else None,
                "accuracy": attempt_accuracy(attempt) if attempt else None,
                "correctCount": attempt.correct_count if attempt else None,
                "wrongCount": attempt.wrong_count if attempt else None,
                "unansweredCount": attempt.unanswered_count if attempt else None,
                "timeTakenSeconds": attempt.time_taken_seconds if attempt else None,
                **benchmark_payload_for_attempt(attempt),
                "reattemptPermissionId": reattempt_permission.id if reattempt_permission else None,
                "reattemptStatus": "APPROVED" if reattempt_permission else "NONE",
                "reattemptAllowedAt": reattempt_permission.allowed_at.isoformat() if reattempt_permission and reattempt_permission.allowed_at else None,
                "createdAt": assignment.created_at.isoformat() if assignment.created_at else None,
                "attemptHistory": [
                    {**entry, **chain_index.attempt_fields(entry.get("attemptId"), assignment.id, student.id)}
                    for entry in attempt_history_for_assignment_student(db, assignment, student, dps_context)
                ],
                **tracker_date_payload(attempt),
                **dps_context,
                **chain_index.row_fields(assignment.id, student.id),
            })

    rows = sorted(
        rows,
        key=lambda row: (
            row.get("status") != "PENDING",
            row.get("levelCode") or "",
            row.get("lessonNumber") or 0,
            row.get("dpsNumber") or 0,
            row.get("studentName") or "",
        ),
    )

    return {
        "summary": {
            "assignedRows": len(rows),
            "completedRows": len([row for row in rows if row["status"] == "COMPLETED"]),
            "pendingRows": len([row for row in rows if row["status"] == "PENDING"]),
            "inProgressRows": len([row for row in rows if row["status"] == "IN_PROGRESS"]),
            "reattemptAvailableRows": len([row for row in rows if row["status"] == "REATTEMPT_AVAILABLE"]),
            "manualInterventionRows": len([row for row in rows if row["status"] == MANUAL_INTERVENTION_STATUS]),
            "uniqueAssignments": len(seen_assignment_ids),
        },
        "rows": rows,
    }





@router.get("/assessment-attempts/{attempt_id}/result")
def teacher_assessment_attempt_result_route(
    attempt_id: str,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if not attempt:
        api_error(404, "ASSESSMENT_ATTEMPT_NOT_FOUND", "Assessment attempt not found.")
    own_student_ids = [student.id for student in own_students_query(db, teacher, include_demo=True).all()]
    if attempt.student_id not in own_student_ids:
        api_error(404, "ASSESSMENT_ATTEMPT_NOT_FOUND", "Assessment attempt not found for this teacher.")
    # 2026-09-17 (Shailesh: "never ever anywhere"): self-heal a stuck
    # IN_PROGRESS attempt before serving its result.
    attempt = EnsureAssessmentAttemptActiveOrAutoSubmit(db, attempt)
    return AssessmentResultPayload(db, attempt, IncludeReview=True)


@router.post("/assessment-attempts/{attempt_id}/remarks")
def teacher_save_assessment_attempt_remark(
    attempt_id: str,
    payload: AssessmentRemarkRequest,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if not attempt:
        api_error(404, "ASSESSMENT_ATTEMPT_NOT_FOUND", "Assessment attempt not found.")
    own_student_ids = [student.id for student in own_students_query(db, teacher, include_demo=True).all()]
    if attempt.student_id not in own_student_ids:
        api_error(404, "ASSESSMENT_ATTEMPT_NOT_FOUND", "Assessment attempt not found for this teacher.")
    user = teacher_user(db, teacher)
    remark = upsert_assessment_remark(db, attempt=attempt, actor=user, actor_role="TEACHER", remark_text=payload.remarkText)
    db.commit()
    db.refresh(remark)
    return {"teacherFeedback": assessment_feedback_payload(db, remark)}


@router.get("/assessment-attempts/{attempt_id}/remarks")
def teacher_get_assessment_attempt_remark(
    attempt_id: str,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if not attempt:
        api_error(404, "ASSESSMENT_ATTEMPT_NOT_FOUND", "Assessment attempt not found.")
    own_student_ids = [student.id for student in own_students_query(db, teacher, include_demo=True).all()]
    if attempt.student_id not in own_student_ids:
        api_error(404, "ASSESSMENT_ATTEMPT_NOT_FOUND", "Assessment attempt not found for this teacher.")
    return {"teacherFeedback": assessment_feedback_payload(db, active_assessment_remark(db, attempt.id))}


@router.get("/student-level-promotions")
def teacher_student_level_promotions_route(
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    own_students = own_students_query(db, teacher).all()
    student_ids = [student.id for student in own_students]
    if not student_ids:
        return {"items": [], "total": 0}

    promotions = (
        db.query(StudentLevelPromotion)
        .filter(StudentLevelPromotion.student_id.in_(student_ids))
        .order_by(
            StudentLevelPromotion.promoted_at.desc().nullslast(),
            StudentLevelPromotion.created_at.desc(),
        )
        .all()
    )
    items = [StudentLevelPromotionPayload(db, promotion) for promotion in promotions]
    return {"items": items, "total": len(items)}


@router.get("/assessments")
def teacher_assessments(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    own_students = own_students_query(db, teacher).order_by(Student.student_code.asc()).all()
    if not own_students:
        return {
            "summary": {
                "assignedRows": 0,
                "completedRows": 0,
                "pendingRows": 0,
                "inProgressRows": 0,
                "reattemptAvailableRows": 0,
                "uniqueAssessments": 0,
            },
            "rows": [],
        }

    student_ids = [student.id for student in own_students]
    level_ids = sorted({student.current_level_id for student in own_students if student.current_level_id})
    students_by_id = {student.id: student for student in own_students}
    students_by_level: dict[str, list[Student]] = {}

    for student in own_students:
        if student.current_level_id:
            students_by_level.setdefault(student.current_level_id, []).append(student)

    student_assessments = (
        db.query(Assignment)
        .filter(
            Assignment.assignment_type == "ASSESSMENT",
            Assignment.assigned_to_type == "STUDENT",
            Assignment.assigned_to_id.in_(student_ids),
            Assignment.is_active == True,
        )
        .all()
        if student_ids
        else []
    )

    level_assessments = (
        db.query(Assignment)
        .filter(
            Assignment.assignment_type == "ASSESSMENT",
            Assignment.assigned_to_type == "LEVEL",
            Assignment.assigned_to_id.in_(level_ids),
            Assignment.is_active == True,
        )
        .all()
        if level_ids
        else []
    )

    assessments = student_assessments + level_assessments
    seen_assessment_ids = set()
    rows = []

    engine_assignments = (
        db.query(AssessmentAssignment)
        .filter(
            AssessmentAssignment.student_id.in_(student_ids),
            AssessmentAssignment.is_active == True,
        )
        .order_by(AssessmentAssignment.assigned_at.desc())
        .all()
        if student_ids
        else []
    )
    for EngineAssignment in engine_assignments:
        Payload = AssessmentAssignmentPayload(db, EngineAssignment)
        if Payload.get("studentId") in students_by_id:
            rows.append(Payload)
            seen_assessment_ids.add(EngineAssignment.id)

    for assessment in assessments:
        seen_assessment_ids.add(assessment.id)
        creator = db.get(User, assessment.assigned_by_user_id) if assessment.assigned_by_user_id else None
        dps_context = assignment_dps_context(db, assessment)

        if assessment.assigned_to_type == "STUDENT":
            target_students = [students_by_id[assessment.assigned_to_id]] if assessment.assigned_to_id in students_by_id else []
        elif assessment.assigned_to_type == "LEVEL":
            target_students = students_by_level.get(assessment.assigned_to_id, [])
        else:
            target_students = []

        for student in target_students:
            student_user = db.get(User, student.user_id)
            attempt = latest_attempt_for_assignment(db, assessment.id, student.id)
            reattempt_permission = active_reattempt_permission_for_assignment(db, assessment.id, student.id)
            status = tracker_attempt_status(attempt, reattempt_permission)

            rows.append({
                "assignmentId": assessment.id,
                "assessmentId": assessment.id,
                "assessmentTitle": assessment.title,
                "assignmentTitle": assessment.title,
                "assignmentType": assessment.assignment_type,
                "assignedByName": creator.full_name if creator else "Admin",
                "assignedByRole": "ADMIN",
                "assignedToType": assessment.assigned_to_type,
                "studentId": student.id,
                "studentName": student_user.full_name if student_user else "-",
                "studentCode": student.student_code,
                "className": student.class_name,
                "section": student.section,
                "status": status,
                "attemptId": attempt.id if attempt else None,
                "attemptStatus": attempt.status if attempt else None,
                "score": attempt_score(attempt) if attempt else None,
                "totalMarks": attempt_total_marks(attempt) if attempt else None,
                "accuracy": attempt_accuracy(attempt) if attempt else None,
                "correctCount": attempt.correct_count if attempt else None,
                "wrongCount": attempt.wrong_count if attempt else None,
                "unansweredCount": attempt.unanswered_count if attempt else None,
                "timeTakenSeconds": attempt.time_taken_seconds if attempt else None,
                **benchmark_payload_for_attempt(attempt),
                **AssessmentProgressionPayload(status, status == "COMPLETED"),
                "reattemptPermissionId": reattempt_permission.id if reattempt_permission else None,
                "reattemptStatus": "APPROVED" if reattempt_permission else "NONE",
                "reattemptAllowedAt": reattempt_permission.allowed_at.isoformat() if reattempt_permission and reattempt_permission.allowed_at else None,
                "createdAt": assessment.created_at.isoformat() if assessment.created_at else None,
                **tracker_date_payload(attempt),
                **dps_context,
            })

    rows = sorted(
        rows,
        key=lambda row: (
            row.get("status") != "PENDING",
            row.get("levelCode") or "",
            row.get("lessonNumber") or 0,
            row.get("dpsNumber") or 0,
            row.get("studentName") or "",
        ),
    )

    return {
        "summary": {
            "assignedRows": len(rows),
            "completedRows": len([row for row in rows if row["status"] == "COMPLETED"]),
            "pendingRows": len([row for row in rows if row["status"] == "PENDING"]),
            "inProgressRows": len([row for row in rows if row["status"] == "IN_PROGRESS"]),
            "reattemptAvailableRows": len([row for row in rows if row["status"] == "REATTEMPT_AVAILABLE"]),
            "uniqueAssessments": len(seen_assessment_ids),
        },
        "rows": rows,
    }




@router.get("/results")
def teacher_results(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    students = own_students_query(db, teacher).all()
    student_ids = [student.id for student in students]
    if not student_ids:
        return {"attempts": []}

    attempts = (
        db.query(Attempt)
        .filter(Attempt.student_id.in_(student_ids))
        .order_by(Attempt.started_at.desc())
        .limit(200)
        .all()
    )
    # 2026-09-17 (Shailesh: "never ever anywhere"): self-heal before
    # attempt_payload() below reads score/status for this list.
    attempts = [ensure_active_or_auto_submit(db, attempt) for attempt in attempts]
    # Read the rows' assignments / DPS / users once (see request_cache.py).
    EnableRequestCache(db)
    PinRows(db, DPS, Lesson, Level, Module, User)
    AssignmentIds = sorted({attempt.assignment_id for attempt in attempts if attempt.assignment_id})
    if AssignmentIds:
        RequestCache(db)["pinned"].extend(db.query(Assignment).filter(Assignment.id.in_(AssignmentIds)).all())
    return {"attempts": [attempt_payload(db, attempt) for attempt in attempts]}



@router.get("/attempts/{attempt_id}/result")
def teacher_attempt_result(
    attempt_id: str,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    attempt = ensure_teacher_attempt_access(db, teacher, attempt_id)
    student = db.get(Student, attempt.student_id)
    student_user = db.get(User, student.user_id) if student else None
    assignment = db.get(Assignment, attempt.assignment_id) if attempt.assignment_id else None
    dps = db.get(DPS, attempt.dps_id)
    dps_data = dps_payload(db, dps) if dps else {}

    payload = result_payload(db, attempt, include_review=True)
    payload.update(benchmark_payload_for_attempt(attempt))
    payload["startedAt"] = attempt.started_at.isoformat() if attempt.started_at else None
    payload["submittedAt"] = attempt.submitted_at.isoformat() if attempt.submitted_at else None
    payload["attemptDate"] = attempt.started_at.isoformat() if attempt.started_at else None
    payload["completedDate"] = attempt.submitted_at.isoformat() if attempt.submitted_at else None
    payload["student"] = {
        "studentId": student.id if student else None,
        "studentName": student_user.full_name if student_user else "-",
        "studentCode": student.student_code if student else "-",
        "className": student.class_name if student else None,
        "section": student.section if student else None,
    }
    payload["assignment"] = {
        "assignmentId": assignment.id if assignment else None,
        "title": assignment.title if assignment else None,
    }
    payload["dps"] = dps_data
    return payload



def TeacherAssessmentEligibilityResponse(levelId: str | None, db: Session, teacher: Teacher):
    students = own_students_query(db, teacher).filter(Student.is_active == True).all()
    rows = eligibility_for_students(db, students, levelId)
    if levelId and not rows:
        return EmptyAssessmentEligibilityResponse(levelId)
    ready = [row for row in rows if row.get("eligible")]
    return {
        "benchmarkPercentage": 70,
        "levelId": levelId,
        "totalStudents": len(rows),
        "readyCount": len(ready),
        "notReadyCount": len(rows) - len(ready),
        "rows": rows,
        "routeStatus": "OK",
    }


@router.get("/assessment-eligibility")
def teacher_assessment_eligibility(levelId: str | None = None, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    return TeacherAssessmentEligibilityResponse(levelId, db, teacher)


@router.get("/assessment-readiness")
def teacher_assessment_readiness(levelId: str | None = None, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    return TeacherAssessmentEligibilityResponse(levelId, db, teacher)


@router.get("/students/{student_id}/assessment-eligibility")
def teacher_student_assessment_eligibility(student_id: str, levelId: str | None = None, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    student = own_students_query(db, teacher, include_demo=True).filter(Student.id == student_id).first()
    if not student:
        api_error(404, "NOT_FOUND", "Student not found under this teacher.")
    return assessment_eligibility_payload(db, student, levelId or student.current_level_id)



def ApprovedAssessmentReattemptAccessForLevel(db: Session, student_id: str, level_id: str) -> AssessmentReattemptApproval | None:
    if not level_id:
        return None
    return (
        db.query(AssessmentReattemptApproval)
        .join(AssessmentAssignment, AssessmentReattemptApproval.assessment_assignment_id == AssessmentAssignment.id)
        .join(AssessmentBlueprint, AssessmentAssignment.blueprint_id == AssessmentBlueprint.id)
        .filter(
            AssessmentReattemptApproval.student_id == student_id,
            AssessmentReattemptApproval.status == "APPROVED",
            AssessmentReattemptApproval.used_at.is_(None),
            AssessmentAssignment.is_active == True,
            AssessmentAssignment.status != "CANCELLED",
            AssessmentBlueprint.level_id == level_id,
        )
        .order_by(AssessmentReattemptApproval.approved_at.desc().nullslast(), AssessmentReattemptApproval.requested_at.desc())
        .first()
    )


def AssessmentRequiresReattempt(AssignmentRow: AssessmentAssignment | None) -> bool:
    return bool(AssignmentRow and AssignmentRow.status == "NEEDS_RE_ATTEMPT")


def ActiveAssessmentReadinessTestingOverrideForLevel(
    db: Session,
    student_id: str | None,
    level_id: str | None,
    module_id: str | None = None,
) -> AssessmentReadinessTestingOverride | None:
    if not ASSESSMENT_TESTING_OVERRIDE_ENABLED or not student_id or not level_id:
        return None
    QueryValue = db.query(AssessmentReadinessTestingOverride).filter(
        AssessmentReadinessTestingOverride.student_id == student_id,
        AssessmentReadinessTestingOverride.level_id == level_id,
        AssessmentReadinessTestingOverride.status == "ACTIVE",
    )
    if module_id:
        QueryValue = QueryValue.filter(
            (AssessmentReadinessTestingOverride.module_id == module_id)
            | (AssessmentReadinessTestingOverride.module_id.is_(None))
        )
    return QueryValue.order_by(AssessmentReadinessTestingOverride.enabled_at.desc()).first()


def AssessmentReadinessGateOpen(Eligibility: dict | None, Override: AssessmentReadinessTestingOverride | None = None) -> bool:
    return bool((Eligibility and Eligibility.get("eligible")) or Override or TEMPORARY_ASSESSMENT_READINESS_BYPASS)


def AssessmentAssignmentReadinessMode(Eligibility: dict | None, Override: AssessmentReadinessTestingOverride | None = None) -> str:
    if Eligibility and Eligibility.get("eligible"):
        return "READY"
    if Override:
        return "ADMIN_TESTING_OVERRIDE"
    if TEMPORARY_ASSESSMENT_READINESS_BYPASS:
        return "TEMPORARY_BYPASS"
    return "BLOCKED"


def AssessmentAssignmentReadinessMessage(Eligibility: dict | None, Override: AssessmentReadinessTestingOverride | None = None) -> str:
    if Eligibility and Eligibility.get("eligible"):
        return "Ready for original assessment assignment."
    if Override:
        return "Eligible By Admin Testing Override. Use only for testing or demo assignment."
    if TEMPORARY_ASSESSMENT_READINESS_BYPASS:
        return "Can be assigned. Readiness is a guide; the teacher decides."
    BaseMessage = Eligibility.get("message") if Eligibility else None
    return BaseMessage or "Assessment readiness is required before assignment. Ask Admin to enable Testing Override only for controlled testing."


def AssessmentGateModePayload(rows: list[dict]) -> dict:
    StrictMode = not TEMPORARY_ASSESSMENT_READINESS_BYPASS
    return {
        "strictReadinessMode": StrictMode,
        "assignmentGateMode": "STRICT_READINESS" if StrictMode else "GLOBAL_TESTING_BYPASS",
        "assignmentGateLabel": "Strict Readiness Gate" if StrictMode else "Readiness: Guide Only",
        "blockedStudents": len([row for row in rows if not row.get("canAssign") and not row.get("alreadyAssigned") and not row.get("requiresReattempt")]),
        "strictBlockedStudents": len([row for row in rows if StrictMode and not row.get("canAssign") and not row.get("alreadyAssigned") and not row.get("requiresReattempt")]),
        "readyStudents": len([row for row in rows if row.get("readinessGateMode") == "READY"]),
        "overrideAssignableStudents": len([row for row in rows if row.get("readinessGateMode") == "ADMIN_TESTING_OVERRIDE" and row.get("canAssign")]),
        "temporaryBypassAssignableStudents": len([row for row in rows if row.get("readinessGateMode") == "TEMPORARY_BYPASS" and row.get("canAssign")]),
    }


@router.get("/available-assessments")
def teacher_available_assessments(
    moduleId: str | None = None,
    levelId: str | None = None,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    own_students = own_students_query(db, teacher, include_demo=True).filter(Student.is_active == True).all()
    # Demo accounts don't widen the list, except the assessment test account.
    own_students = [student for student in own_students if not IsHiddenDemoStudent(db, student) or IsAssessmentOpenAccessStudent(student)]
    teacher_module_ids = {student.current_module_id for student in own_students if student.current_module_id}
    teacher_level_ids = {student.current_level_id for student in own_students if student.current_level_id}
    # A teacher with the test account (MP-ST-001) in class can give it any
    # level's assessment, so every published level is visible to them.
    if any(IsAssessmentOpenAccessStudent(student) for student in own_students):
        teacher_module_ids |= {LevelRow.module_id for LevelRow in db.query(Level).all()}
        teacher_level_ids |= {LevelRow.id for LevelRow in db.query(Level).all()}
    if moduleId and moduleId not in teacher_module_ids:
        api_error(403, "MODULE_NOT_ASSIGNED_TO_TEACHER", "This module is not assigned to your students.")
    if levelId and levelId not in teacher_level_ids:
        api_error(403, "LEVEL_NOT_ASSIGNED_TO_TEACHER", "This level is not assigned to your students.")

    versions = AvailablePublishedVersions(db, levelId)
    visible = []
    for Version in versions:
        Blueprint = db.get(AssessmentBlueprint, Version.blueprint_id)
        if Blueprint and Blueprint.level_id in teacher_level_ids and (not moduleId or Blueprint.module_id == moduleId):
            visible.append(AssessmentVersionOptionPayload(db, Version))

    return {"total": len(visible), "items": visible}


@router.get("/assign-assessment/options")
def teacher_assign_assessment_options(
    moduleId: str | None = None,
    levelId: str | None = None,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    own_students = own_students_query(db, teacher, include_demo=True).filter(Student.is_active == True).order_by(Student.student_code.asc()).all()
    # Hidden demo accounts stay off this screen, except the assessment test account.
    own_students = [StudentItem for StudentItem in own_students if not IsHiddenDemoStudent(db, StudentItem) or IsAssessmentOpenAccessStudent(StudentItem)]
    rows = []
    HasTestAccount = False
    # One batched readiness load for every student on this screen instead
    # of ~50 queries per student (2026-10-14 speed work).
    EligibilityCache = EligibilityPrefetch(db, own_students, [StudentItem.current_level_id for StudentItem in own_students])
    for StudentItem in own_students:
        IsTestAccount = IsAssessmentOpenAccessStudent(StudentItem)
        HasTestAccount = HasTestAccount or IsTestAccount
        if moduleId and StudentItem.current_module_id != moduleId and not IsTestAccount:
            continue
        if levelId and StudentItem.current_level_id != levelId and not IsTestAccount:
            continue
        Eligibility = assessment_eligibility_payload(db, StudentItem, StudentItem.current_level_id, EligibilityCache, compact=True) if StudentItem.current_level_id else None
        if Eligibility:
            # This screen only shows the counts; the per-sheet breakdown
            # lives on the readiness page.
            Eligibility.pop("lessons", None)
        ExistingAssignment = ExistingAssessmentAssignmentForLevel(db, StudentItem.id, StudentItem.current_level_id) if StudentItem.current_level_id else None
        ApprovedReattemptAccess = ApprovedAssessmentReattemptAccessForLevel(db, StudentItem.id, StudentItem.current_level_id) if StudentItem.current_level_id else None
        ReattemptNeeded = AssessmentRequiresReattempt(ExistingAssignment)
        ActiveTestingOverride = ActiveAssessmentReadinessTestingOverrideForLevel(
            db,
            StudentItem.id,
            StudentItem.current_level_id,
            StudentItem.current_module_id,
        ) if StudentItem.current_level_id else None
        ReadinessOpen = AssessmentReadinessGateOpen(Eligibility, ActiveTestingOverride)
        IsOriginalAssignable = bool(ReadinessOpen and not ExistingAssignment)
        IsReattemptAssignable = bool(ReattemptNeeded and ApprovedReattemptAccess)
        CanAssign = bool(IsOriginalAssignable or IsReattemptAssignable or IsTestAccount)
        ReadinessMode = AssessmentAssignmentReadinessMode(Eligibility, ActiveTestingOverride)
        rows.append({
            **(Eligibility or {
                "studentId": StudentItem.id,
                "studentName": (db.get(User, StudentItem.user_id).full_name if db.get(User, StudentItem.user_id) else ""),
                "studentCode": StudentItem.student_code,
                "className": StudentItem.class_name,
                "section": StudentItem.section,
                "levelId": StudentItem.current_level_id,
                "levelCode": None,
                "levelName": None,
                "moduleId": StudentItem.current_module_id,
                "moduleCode": None,
                "moduleName": None,
                "eligible": False,
                "status": "NO_LEVEL",
                "statusLabel": "No level assigned",
                "message": "No level is currently assigned to this student.",
                "requiredDpsCount": 0,
                "passedDpsCount": 0,
                "missingDpsCount": 0,
                "belowBenchmarkDpsCount": 0,
                "progressPercentage": 0,
            }),
            "alreadyAssigned": bool(ExistingAssignment),
            "existingAssessmentAssignmentId": ExistingAssignment.id if ExistingAssignment else None,
            "sourceAssessmentVersionId": ExistingAssignment.assessment_version_id if ExistingAssignment else None,
            "sourceAssessmentTitle": (db.get(AssessmentBlueprint, ExistingAssignment.blueprint_id).title if ExistingAssignment and db.get(AssessmentBlueprint, ExistingAssignment.blueprint_id) else None),
            "requiresReattempt": ReattemptNeeded,
            "approvedReattemptAccess": bool(ApprovedReattemptAccess),
            "approvedReattemptApprovalId": ApprovedReattemptAccess.id if ApprovedReattemptAccess else None,
            "reattemptApprovalStatus": ApprovedReattemptAccess.status if ApprovedReattemptAccess else ("PENDING_APPROVAL" if ReattemptNeeded else "NONE"),
            "reattemptNextAttemptNumber": ApprovedReattemptAccess.next_attempt_number if ApprovedReattemptAccess else None,
            "readinessBypassApplied": bool(TEMPORARY_ASSESSMENT_READINESS_BYPASS and Eligibility and not Eligibility.get("eligible") and not ActiveTestingOverride),
            "testingOverrideApplied": bool(ActiveTestingOverride and Eligibility and not Eligibility.get("eligible")),
            "testingOverrideId": ActiveTestingOverride.id if ActiveTestingOverride else None,
            "testingOverrideLabel": ASSESSMENT_TESTING_OVERRIDE_LABEL if ActiveTestingOverride else None,
            "readinessGateMode": ReadinessMode,
            "canAssign": CanAssign,
            # The test account takes any level's assessment, any number of
            # times; the screen offers it for whichever assessment is chosen.
            "testAccount": IsTestAccount,
            "assignmentBlockReason": None if IsTestAccount else (
                "Admin-approved re-attempt access is available." if ExistingAssignment and ReattemptNeeded and ApprovedReattemptAccess else
                "Re-attempt requires Admin approval." if ReattemptNeeded else
                "Already assigned for this level." if ExistingAssignment else
                AssessmentAssignmentReadinessMessage(Eligibility, ActiveTestingOverride)
            ),
        })

    teacher_level_ids = {row.get("levelId") for row in rows if row.get("levelId")}
    if HasTestAccount:
        teacher_level_ids |= {LevelRow.id for LevelRow in db.query(Level).all()}
    versions = []
    for Version in AvailablePublishedVersions(db, levelId):
        Blueprint = db.get(AssessmentBlueprint, Version.blueprint_id)
        if Blueprint and Blueprint.level_id in teacher_level_ids and (not moduleId or Blueprint.module_id == moduleId):
            versions.append(AssessmentVersionOptionPayload(db, Version))

    if (moduleId or levelId) and not rows and not versions:
        EmptyPayload = EmptyTeacherAssignmentOptionsResponse(moduleId, levelId)
        EmptyPayload["summary"]["readinessBypassEnabled"] = TEMPORARY_ASSESSMENT_READINESS_BYPASS
        EmptyPayload["summary"]["testingOverrideEnabled"] = ASSESSMENT_TESTING_OVERRIDE_ENABLED
        EmptyPayload["summary"]["testingOverrideLabel"] = ASSESSMENT_TESTING_OVERRIDE_LABEL
        return EmptyPayload

    return {
        "summary": {
            "students": len(rows),
            "eligibleStudents": len([row for row in rows if row.get("eligible")]),
            "assignableStudents": len([row for row in rows if row.get("canAssign")]),
            "alreadyAssigned": len([row for row in rows if row.get("alreadyAssigned")]),
            "reattemptNeeded": len([row for row in rows if row.get("requiresReattempt")]),
            "availableAssessments": len(versions),
            "readinessBypassEnabled": TEMPORARY_ASSESSMENT_READINESS_BYPASS,
            "readinessGateMode": ASSESSMENT_READINESS_GATE_MODE,
            "readinessGateLabel": ASSESSMENT_READINESS_GATE_LABEL,
            "testingOverrideEnabled": ASSESSMENT_TESTING_OVERRIDE_ENABLED,
            "testingOverrideLabel": ASSESSMENT_TESTING_OVERRIDE_LABEL,
            "readinessBypassStudents": len([row for row in rows if row.get("readinessBypassApplied")]),
            "testingOverrideStudents": len([row for row in rows if row.get("testingOverrideApplied")]),
            **AssessmentGateModePayload(rows),
        },
        "students": rows,
        "availableAssessments": versions,
        "routeStatus": "OK",
        "filters": {"moduleId": moduleId, "levelId": levelId},
    }


@router.post("/assessment-assignments")
def teacher_assign_assessment(
    payload: TeacherAssignAssessmentRequest,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    if not payload.studentIds:
        api_error(400, "NO_STUDENTS_SELECTED", "Select at least one eligible student.")

    Version = db.get(AssessmentVersion, payload.assessmentVersionId)
    if not Version or Version.status != "PUBLISHED" or not Version.is_active:
        api_error(400, "ASSESSMENT_NOT_AVAILABLE", "Only available published assessments can be assigned.")

    Blueprint = db.get(AssessmentBlueprint, Version.blueprint_id)
    if not Blueprint or Blueprint.status != "PUBLISHED" or not Blueprint.is_active:
        api_error(400, "ASSESSMENT_NOT_AVAILABLE", "Only available published assessments can be assigned.")

    TeacherUser = teacher_user(db, teacher)
    CreatedAssignments = []
    Rejected = []
    SittingMode = NormalSittingMode(payload.sittingMode)
    ScheduledStartAt = ParseAssessmentScheduledStartAt(payload.scheduledStartAt)
    if ScheduledStartAt:
        EnsureScheduleFits(SittingMode, ScheduledStartAt)

    for StudentId in payload.studentIds:
        StudentItem = own_students_query(db, teacher, include_demo=True).filter(Student.id == StudentId, Student.is_active == True).first()
        if not StudentItem:
            Rejected.append({"studentId": StudentId, "reason": "Student is not assigned to this teacher."})
            continue
        if IsAssessmentOpenAccessStudent(StudentItem):
            # The test account: any level, no readiness or one-per-level
            # rule. It may already hold this version (it is given every
            # published assessment automatically); then this teacher takes it
            # over, so it shows on their tracker, instead of a duplicate.
            TestRow = (
                db.query(AssessmentAssignment)
                .filter(AssessmentAssignment.assessment_version_id == Version.id, AssessmentAssignment.student_id == StudentItem.id)
                .order_by(AssessmentAssignment.assigned_at.desc())
                .first()
            )
            if TestRow and (not TestRow.is_active or str(TestRow.status or "").upper() in {"CANCELLED", "REVOKED", "INACTIVE"}):
                # A cancelled copy comes back as a fresh assignment.
                TestRow.status = "ASSIGNED"
            if not TestRow:
                TestRow = AssessmentAssignment(
                    assessment_version_id=Version.id,
                    blueprint_id=Blueprint.id,
                    student_id=StudentItem.id,
                    status="ASSIGNED",
                    assessment_assignment_type="ORIGINAL",
                    current_attempt_number=0,
                    max_attempts=1,
                )
                db.add(TestRow)
            TestRow.teacher_id = teacher.id
            TestRow.assigned_by_user_id = TeacherUser.id if TeacherUser else None
            TestRow.assigned_at = datetime.now(timezone.utc)
            TestRow.instructions = payload.instructions
            # The test account: no time unless the teacher gives one.
            TestRow.scheduled_start_at = ScheduledStartAt
            TestRow.sitting_mode = SittingMode
            TestRow.is_active = True
            db.flush()
            CreatedAssignments.append(TestRow.id)
            continue
        if StudentItem.current_level_id != Blueprint.level_id:
            Rejected.append({"studentId": StudentId, "reason": "Assessment level does not match the student's current level."})
            continue
        Eligibility = assessment_eligibility_payload(db, StudentItem, Blueprint.level_id)
        ExistingAssignment = ExistingAssessmentAssignmentForLevel(db, StudentItem.id, Blueprint.level_id)
        ApprovedReattemptAccess = ApprovedAssessmentReattemptAccessForLevel(db, StudentItem.id, Blueprint.level_id)
        ReattemptNeeded = AssessmentRequiresReattempt(ExistingAssignment)
        ActiveTestingOverride = ActiveAssessmentReadinessTestingOverrideForLevel(
            db,
            StudentItem.id,
            Blueprint.level_id,
            Blueprint.module_id,
        )
        IsReattemptAssignment = bool(ExistingAssignment and ReattemptNeeded and ApprovedReattemptAccess)

        if ExistingAssignment and not ReattemptNeeded:
            Rejected.append({"studentId": StudentId, "reason": "One assessment version is already assigned for this level."})
            continue
        if ExistingAssignment and not ApprovedReattemptAccess:
            Rejected.append({"studentId": StudentId, "reason": "One assessment version is already assigned for this level. Re-attempt assignment requires Admin approval."})
            continue
        if not IsReattemptAssignment and not AssessmentReadinessGateOpen(Eligibility, ActiveTestingOverride):
            Rejected.append({"studentId": StudentId, "reason": AssessmentAssignmentReadinessMessage(Eligibility, ActiveTestingOverride)})
            continue

        if IsReattemptAssignment and ExistingAssignment and ExistingAssignment.assessment_version_id == Version.id:
            Rejected.append({"studentId": StudentId, "reason": "Different Assessment Version Required."})
            continue
        if not ScheduledStartAt:
            Rejected.append({"studentId": StudentId, "reason": "Set the assessment date and time first."})
            continue

        AssignmentRow = AssessmentAssignment(
            assessment_version_id=Version.id,
            blueprint_id=Blueprint.id,
            student_id=StudentItem.id,
            teacher_id=teacher.id,
            assigned_by_user_id=TeacherUser.id,
            status="ASSIGNED",
            assessment_assignment_type="RE_ATTEMPT" if IsReattemptAssignment else "ORIGINAL",
            source_assignment_id=ExistingAssignment.id if IsReattemptAssignment else None,
            reattempt_approval_id=ApprovedReattemptAccess.id if IsReattemptAssignment else None,
            current_attempt_number=0,
            max_attempts=1,
            instructions=payload.instructions,
            scheduled_start_at=ScheduledStartAt,
            sitting_mode=SittingMode,
            is_active=True,
        )
        db.add(AssignmentRow)
        db.flush()
        if ExistingAssignment and ApprovedReattemptAccess:
            ApprovedReattemptAccess.used_at = datetime.now(timezone.utc)
        if (not IsReattemptAssignment) and ActiveTestingOverride and Eligibility and not Eligibility.get("eligible"):
            if not ActiveTestingOverride.used_for_assessment_assignment_id:
                ActiveTestingOverride.used_for_assessment_assignment_id = AssignmentRow.id
                ActiveTestingOverride.used_at = datetime.now(timezone.utc)
        CreatedAssignments.append(AssignmentRow.id)

    if not CreatedAssignments:
        db.rollback()
        api_error(400, "ASSESSMENT_ASSIGNMENT_BLOCKED", "No assessment assignments were created.", {"rejected": Rejected})

    NotifyAssessmentAssignmentsCreated(db, assignment_ids=CreatedAssignments, actor_user_id=TeacherUser.id if TeacherUser else None)
    db.commit()
    return {
        "created": True,
        "message": f"Assessment assigned to {len(CreatedAssignments)} student(s).",
        "assignmentIds": CreatedAssignments,
        "rejected": Rejected,
    }


@router.patch("/assessment-assignments/{assignment_id}/schedule")
def teacher_reschedule_assessment(
    assignment_id: str,
    payload: TeacherRescheduleAssessmentRequest,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """2026-11-02 (Shailesh): the teacher may change a student's date and
    time until the student starts the assessment."""
    AssignmentRow = db.get(AssessmentAssignment, assignment_id)
    if not AssignmentRow or not AssignmentRow.is_active:
        api_error(404, "ASSESSMENT_ASSIGNMENT_NOT_FOUND", "Assessment assignment not found.")
    StudentItem = own_students_query(db, teacher, include_demo=True).filter(Student.id == AssignmentRow.student_id).first()
    if not StudentItem:
        api_error(403, "ASSESSMENT_ASSIGNMENT_NOT_YOURS", "This student is not assigned to you.")
    Started = (
        db.query(AssessmentAttempt.id)
        .filter(AssessmentAttempt.assessment_assignment_id == AssignmentRow.id)
        .first()
    )
    if Started:
        api_error(409, "ASSESSMENT_ALREADY_STARTED", "The student has already started this assessment, so its time can no longer change.")
    ScheduledStartAt = ParseAssessmentScheduledStartAt(payload.scheduledStartAt)
    if not ScheduledStartAt:
        api_error(422, "ASSESSMENT_SCHEDULE_REQUIRED", "Choose a date and time.")
    EnsureScheduleFits(str(AssignmentRow.sitting_mode or "ONLINE").upper(), ScheduledStartAt)
    AssignmentRow.scheduled_start_at = ScheduledStartAt
    TeacherUser = teacher_user(db, teacher)
    NotifyAssessmentRescheduled(db, assignment_id=AssignmentRow.id, actor_user_id=TeacherUser.id if TeacherUser else None)
    db.commit()
    db.refresh(AssignmentRow)
    return {
        "updated": True,
        "message": "Assessment date and time updated.",
        "assignment": AssessmentAssignmentPayload(db, AssignmentRow),
    }


def _OwnAssessmentAssignment(db: Session, teacher: Teacher, assignment_id: str) -> AssessmentAssignment:
    AssignmentRow = db.get(AssessmentAssignment, assignment_id)
    if not AssignmentRow or not AssignmentRow.is_active:
        api_error(404, "ASSESSMENT_ASSIGNMENT_NOT_FOUND", "Assessment assignment not found.")
    StudentItem = own_students_query(db, teacher, include_demo=True).filter(Student.id == AssignmentRow.student_id).first()
    if not StudentItem:
        api_error(403, "ASSESSMENT_ASSIGNMENT_NOT_YOURS", "This student is not assigned to you.")
    return AssignmentRow


@router.patch("/assessment-assignments/{assignment_id}/sitting-mode")
def teacher_change_assessment_sitting_mode(
    assignment_id: str,
    payload: TeacherSittingModeRequest,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """2026-12-09: switch between Online and On Paper until the assessment is
    started (online) or its marks are entered (paper)."""
    AssignmentRow = _OwnAssessmentAssignment(db, teacher, assignment_id)
    Mode = NormalSittingMode(payload.sittingMode)
    if db.query(AssessmentAttempt.id).filter(AssessmentAttempt.assessment_assignment_id == AssignmentRow.id).first():
        api_error(409, "ASSESSMENT_ALREADY_STARTED", "This assessment has already been sat, so how it is sat can no longer change.")
    if Mode == "ONLINE" and AssignmentRow.scheduled_start_at is not None:
        # Online needs a time still to come; a paper date in the past does not fit.
        EnsureScheduleFits(Mode, AssignmentRow.scheduled_start_at if AssignmentRow.scheduled_start_at.tzinfo else AssignmentRow.scheduled_start_at.replace(tzinfo=timezone.utc))
    Changed = str(AssignmentRow.sitting_mode or "ONLINE").upper() != Mode
    AssignmentRow.sitting_mode = Mode
    if Changed:
        # The student hears how it is now written ("written on paper in class
        # on ..." or the online time); nothing goes for a paper exam already held.
        TeacherUser = teacher_user(db, teacher)
        NotifyAssessmentRescheduled(db, assignment_id=AssignmentRow.id, actor_user_id=TeacherUser.id if TeacherUser else None)
    db.commit()
    db.refresh(AssignmentRow)
    return {
        "updated": True,
        "message": "The assessment will be written on paper in class." if Mode == "PAPER" else "The assessment will be sat online.",
        "assignment": AssessmentAssignmentPayload(db, AssignmentRow),
    }


@router.get("/assessment-assignments/{assignment_id}/paper-marks")
def teacher_paper_marks_state(
    assignment_id: str,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    return PaperMarksState(db, _OwnAssessmentAssignment(db, teacher, assignment_id))


@router.post("/assessment-assignments/{assignment_id}/paper-marks")
def teacher_record_paper_marks(
    assignment_id: str,
    payload: PaperMarksRequest,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """2026-12-09: the marks from a paper sat in class. They count as soon as
    they are saved, exactly like an online result; an admin corrects them."""
    _OwnAssessmentAssignment(db, teacher, assignment_id)
    Attempt = RecordPaperMarks(db, assignment_id, [Row.model_dump() for Row in payload.sections], teacher_user(db, teacher))
    return {
        "recorded": True,
        "message": "Marks saved.",
        "result": AssessmentResultPayload(db, Attempt),
    }


@router.get("/assessment-blueprints")
def teacher_list_published_assessment_blueprints(
    levelId: str | None = None,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    blueprints = teacher_visible_blueprints(db, teacher, levelId)
    return {
        "total": len(blueprints),
        "items": [blueprint_payload(db, blueprint) for blueprint in blueprints],
    }


@router.get("/assessment-blueprints/{blueprint_id}")
def teacher_get_published_assessment_blueprint(
    blueprint_id: str,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    visible = teacher_visible_blueprints(db, teacher, None)
    blueprint = next((item for item in visible if item.id == blueprint_id), None)
    if not blueprint:
        api_error(404, "ASSESSMENT_BLUEPRINT_NOT_FOUND", "Published assessment not found for your assigned students.")
    return blueprint_payload(db, blueprint)


@router.get("/assignment-tracker/manual-intervention-queue")
def teacher_manual_intervention_queue(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    own_students = own_students_query(db, teacher).order_by(Student.student_code.asc()).all()
    student_ids = [student.id for student in own_students]
    students_by_level: dict[str, list[str]] = {}
    for student in own_students:
        if student.current_level_id:
            students_by_level.setdefault(student.current_level_id, []).append(student.id)
    rows = BuildManualInterventionQueue(db, StudentIds=student_ids, BenchmarkPercentage=BENCHMARK_PERCENTAGE, StudentsByLevel=students_by_level)
    return {
        "summary": {
            "manualInterventionRows": len(rows),
            "uniqueStudents": len({row.get("studentId") for row in rows if row.get("studentId")}),
            "uniqueDps": len({row.get("dpsId") for row in rows if row.get("dpsId")}),
        },
        "rows": rows,
    }


# ============================================================================
# Teacher-facing Leaderboard nav (2026-09-01) -- new "Leaderboard" nav
# dropdown (DPS Leaderboard, Mock Leaderboard) so teachers can track how
# their students are doing across both, per Shailesh's explicit request.
# Shows the SAME full leaderboard every student sees (not scoped down to
# only the teacher's own students -- Shailesh's explicit choice), with the
# requesting teacher's own students flagged via isOwnStudent so the
# frontend can highlight them. Every ranking query is the exact same shared
# leaderboard_service.py the 4 student leaderboard endpoints use (see that
# file), so a teacher's view of a leaderboard and a student's view of the
# same leaderboard can never silently disagree.
# ============================================================================

@router.get("/competition/dps/hierarchy")
def teacher_dps_leaderboard_hierarchy(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Hierarchy for the teacher DPS leaderboard pages -- every active
    Module/Level, platform-wide (mirrors the student get_dps_hierarchy() in
    routes_student.py; a teacher has no personal "current level" the way a
    student does, so currentModuleId/currentLevelId are always null and the
    frontend falls back to the first module/level, same as it already does
    for a student with no current level set)."""
    modules = db.query(Module).filter(Module.is_active == True).order_by(Module.display_order).all()  # noqa: E712
    levels = db.query(Level).filter(Level.is_active == True).order_by(Level.display_order).all()  # noqa: E712
    return {
        "modules": [{"id": m.id, "name": m.module_name, "code": m.module_code} for m in modules],
        "levels": [{"id": l.id, "moduleId": l.module_id, "name": l.level_name, "code": l.level_code} for l in levels],
        "currentModuleId": None,
        "currentLevelId": None,
    }


@router.get("/competition/dps/overall-leaderboard")
def teacher_dps_overall_leaderboard(module_id: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """DPS 'Overall Journey' tab, teacher view -- same ranking as the
    student endpoint (leaderboard_service.rank_dps_overall_journey), with
    the teacher's own students flagged instead of a single "current
    student"."""
    leaderboard = leaderboard_service.rank_dps_overall_journey(db, module_id)
    own_student_ids = {s.id for s in own_students_query(db, teacher).all()}
    return leaderboard_service.wrap_for_teacher(leaderboard, own_student_ids)


@router.get("/competition/dps/specific-leaderboard")
def teacher_dps_specific_leaderboard(level_id: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """DPS 'Specific Level' tab, teacher view."""
    leaderboard = leaderboard_service.rank_dps_specific_level(db, level_id)
    own_student_ids = {s.id for s in own_students_query(db, teacher).all()}
    return leaderboard_service.wrap_for_teacher(leaderboard, own_student_ids)


@router.get("/competition/mock/hierarchy")
def teacher_mock_leaderboard_hierarchy(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Hierarchy for the teacher Mock leaderboard pages -- every active,
    non-archived exam platform-wide, not scoped to any one student's
    assignments the way the student get_competition_hierarchy() is (a
    teacher needs to be able to pick any exam to see how the whole class
    did on it, not just exams assigned to one particular student)."""
    modules = db.query(Module).filter(Module.is_active == True).order_by(Module.display_order).all()  # noqa: E712
    levels = db.query(Level).filter(Level.is_active == True).order_by(Level.display_order).all()  # noqa: E712
    exams = (
        db.query(CompetitionMockExam)
        # Mock papers only: never Annual Competition papers (2026-11-02).
        .filter(CompetitionMockExam.is_active == True, CompetitionMockExam.status != "ARCHIVED", MockPaperCondition())  # noqa: E712
        # Only mocks some student has been given, now or in the past: ten
        # sets are made at a time (2026-12-29) and an unused one has no
        # leaderboard to show.
        .filter(or_(
            db.query(CompetitionMockAssignment.id).filter(CompetitionMockAssignment.mock_exam_id == CompetitionMockExam.id).exists(),
            db.query(CompetitionMockAttempt.id).filter(CompetitionMockAttempt.mock_exam_id == CompetitionMockExam.id).exists(),
        ))
        .order_by(CompetitionMockExam.title.asc())
        .all()
    )
    return {
        "modules": [{"id": m.id, "name": m.module_name, "code": m.module_code} for m in modules],
        "levels": [{"id": l.id, "moduleId": l.module_id, "name": l.level_name, "code": l.level_code} for l in levels],
        "exams": [{"id": e.id, "levelId": e.level_id, "moduleId": e.module_id, "title": e.title} for e in exams],
        "currentModuleId": None,
        "currentLevelId": None,
    }


@router.get("/competition/mock/cumulative-leaderboard")
def teacher_mock_cumulative_leaderboard(level_id: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Mock 'Overall Journey' (cumulative) tab, teacher view."""
    leaderboard = leaderboard_service.rank_mock_overall_journey(db, level_id)
    own_student_ids = {s.id for s in own_students_query(db, teacher).all()}
    return leaderboard_service.wrap_for_teacher(leaderboard, own_student_ids)


@router.get("/competition/mock/specific-leaderboard")
def teacher_mock_specific_leaderboard(exam_id: str, level_id: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Mock 'Specific Exam' tab, teacher view. `level_id` is required
    explicitly (unlike the student endpoint, which always implicitly used
    the requesting student's own current_level_id) since a teacher has no
    single current level of their own -- the frontend passes the exam's own
    level_id from the hierarchy response."""
    leaderboard = leaderboard_service.rank_mock_specific_exam(db, exam_id, level_id)
    own_student_ids = {s.id for s in own_students_query(db, teacher).all()}
    return leaderboard_service.wrap_for_teacher(leaderboard, own_student_ids)
