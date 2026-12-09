"""Assessments written on paper in class; the teacher enters the marks
(2026-12-09, Shailesh): "each student has their consistent history whether
passing the exam on the portal or in offline mode".
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.api import routes_admin, routes_teacher
from app.models.models import (
    AssessmentAssignment,
    AssessmentAttempt,
    AssessmentQuestion,
    AssessmentReattemptApproval,
    AssessmentResult,
    AssessmentVersion,
    Notification,
    StudentLevelPromotion,
    Teacher,
)
from app.services import assessment_engine_service as engine
from app.services import assessment_paper_marks as paper

from tests.test_review_tabs_and_teacher_test_account import _setup_teacher, _user, db  # noqa: F401  (fixture)

def _now():
    # Read at each use: the full suite reaches these tests minutes after import.
    return datetime.now(timezone.utc)


def _paper_version(db, versions):
    """PM-L1, version 2: two sections of 10 questions, 5 marks each (100)."""
    base = versions["PM-L1"]
    version = AssessmentVersion(blueprint_id=base.blueprint_id, version_number=2, status="PUBLISHED", total_questions=20,
                                marks_per_question=5, total_marks=100, duration_seconds=1800, is_active=True)
    db.add(version)
    db.flush()
    for number in range(1, 21):
        section = 1 if number <= 10 else 2
        db.add(AssessmentQuestion(
            assessment_version_id=version.id, question_number=number, lesson_question_number=number,
            display_type="EXPRESSION_WORKSHEET", question_text=f"{number} + 1", correct_answer=str(number + 1), seed=f"P-{number}", marks=5,
            metadata_json=json.dumps({
                "assessmentSectionKey": "ADD" if section == 1 else "LESS",
                "assessmentSectionNumber": section,
                "assessmentSectionTitle": "Addition" if section == 1 else "Subtraction",
            }),
        ))
    db.commit()
    return version


def _assign(db, teacher, version, student, when, mode="PAPER"):
    request = routes_teacher.TeacherAssignAssessmentRequest(
        assessmentVersionId=version.id, studentIds=[student.id], scheduledStartAt=when.isoformat(), sittingMode=mode,
    )
    return db.get(AssessmentAssignment, routes_teacher.teacher_assign_assessment(request, db, teacher)["assignmentIds"][0])


def _marks(first, second):
    return routes_teacher.PaperMarksRequest(sections=[
        routes_teacher.PaperMarksEntry(sectionNumber=1, marks=first),
        routes_teacher.PaperMarksEntry(sectionNumber=2, marks=second),
    ])


def _code(call):
    with pytest.raises(HTTPException) as error:
        call()
    return error.value.detail["code"]


@pytest.fixture()
def world(db, monkeypatch):
    teacher, tester, regular, levels, versions = _setup_teacher(db)
    version = _paper_version(db, versions)
    admin = _user(db, "Office Admin", "ADMIN")
    db.commit()
    return {"db": db, "teacher": teacher, "tester": tester, "regular": regular, "version": version, "admin": admin, "levels": levels}


# ------------------------------------------------------------- assigning

def test_paper_exam_may_be_given_a_past_date(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() - timedelta(days=2))
    assert assignment.sitting_mode == "PAPER"
    payload = engine.AssessmentAssignmentPayload(db, assignment)
    assert payload["sittingMode"] == "PAPER" and payload["canEnterPaperMarks"] is True and payload["canChangeSittingMode"] is True


def test_online_past_date_still_refused_and_paper_limit(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assert _code(lambda: _assign(db, teacher, version, regular, _now() - timedelta(hours=1), "ONLINE")) == "ASSESSMENT_SCHEDULE_IN_PAST"
    assert _code(lambda: _assign(db, teacher, version, regular, _now() - timedelta(days=paper.PAPER_BACKDATE_DAYS + 1))) == "ASSESSMENT_SCHEDULE_TOO_OLD"
    assert _code(lambda: _assign(db, teacher, version, regular, _now() + timedelta(days=1), "ON_A_BOAT")) == "INVALID_SITTING_MODE"


def test_default_mode_is_online(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    request = routes_teacher.TeacherAssignAssessmentRequest(
        assessmentVersionId=version.id, studentIds=[regular.id], scheduledStartAt=(_now() + timedelta(days=1)).isoformat(),
    )
    assignment = db.get(AssessmentAssignment, routes_teacher.teacher_assign_assessment(request, db, teacher)["assignmentIds"][0])
    assert assignment.sitting_mode == "ONLINE"
    assert engine.AssessmentAssignmentPayload(db, assignment)["canEnterPaperMarks"] is False


def test_notifications_say_on_paper_and_skip_a_past_exam(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    future = _assign(db, teacher, version, regular, _now() + timedelta(days=3))
    note = db.query(Notification).filter(Notification.assessment_id == future.id, Notification.recipient_role == "STUDENT").one()
    assert "written on paper in class" in note.message and "Instructions open" not in note.message
    past = _assign(db, teacher, version, world["tester"], _now() - timedelta(days=1))
    assert db.query(Notification).filter(Notification.assessment_id == past.id, Notification.recipient_role == "STUDENT").count() == 0


# ------------------------------------------------------------- the student

def test_student_cannot_start_a_paper_assessment(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() + timedelta(days=1))
    assert _code(lambda: engine.StartAssessmentAttempt(db, regular, assignment.id)) == "ASSESSMENT_ON_PAPER"
    brief = engine.StudentAssessmentStartPayload(db, regular, assignment.id)  # no 10-minute gate on paper
    assert brief["action"] == "Written On Paper" and brief["sittingMode"] == "PAPER" and brief["canRetake"] is False


# ------------------------------------------------------------- entering marks

def test_marks_wait_for_the_exam_time(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() + timedelta(hours=2))
    state = routes_teacher.teacher_paper_marks_state(assignment.id, db, teacher)
    assert state["canEnter"] is False and "exam time" in state["blockedReason"]
    assert [(s["sectionNumber"], s["questionCount"], s["marksEach"], s["maxMarks"]) for s in state["sections"]] == [(1, 10, 5, 50.0), (2, 10, 5, 50.0)]
    assert _code(lambda: routes_teacher.teacher_record_paper_marks(assignment.id, _marks(40, 40), db, teacher)) == "PAPER_EXAM_NOT_HELD_YET"


@pytest.mark.parametrize("entries,code", [
    ([(1, 40)], "SECTION_MARKS_REQUIRED"),
    ([(1, 40), (2, 55)], "SECTION_MARKS_OUT_OF_RANGE"),
    ([(1, -5), (2, 40)], "SECTION_MARKS_OUT_OF_RANGE"),
    ([(1, 42), (2, 40)], "SECTION_MARKS_NOT_A_MULTIPLE"),
    ([(1, 40), (2, 40), (3, 5)], "INVALID_SECTION"),
    ([(1, 40), (1, 40), (2, 5)], "SECTION_GIVEN_TWICE"),
])
def test_marks_are_checked(world, entries, code):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() - timedelta(hours=2))
    body = routes_teacher.PaperMarksRequest(sections=[routes_teacher.PaperMarksEntry(sectionNumber=n, marks=m) for n, m in entries])
    assert _code(lambda: routes_teacher.teacher_record_paper_marks(assignment.id, body, db, teacher)) == code
    assert db.query(AssessmentAttempt).count() == 0


def test_a_pass_is_recorded_like_an_online_result(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    held = _now() - timedelta(days=1)
    assignment = _assign(db, teacher, version, regular, held)
    response = routes_teacher.teacher_record_paper_marks(assignment.id, _marks(45, 30), db, teacher)
    attempt = db.query(AssessmentAttempt).one()
    assert attempt.sitting_mode == "PAPER" and attempt.status == "CLEARED" and attempt.attempt_number == 1
    assert float(attempt.total_score) == 75 and float(attempt.percentage) == 75
    assert (attempt.correct_count, attempt.wrong_count, attempt.unanswered_count, attempt.attempted_count) == (15, 5, 0, 20)
    assert attempt.time_taken_seconds is None
    assert attempt.recorded_by_user_id == teacher.user_id
    # Dated by the exam: started at its time, finished when its time ran out.
    assert abs((attempt.started_at.replace(tzinfo=timezone.utc) - held).total_seconds()) < 1
    assert abs((attempt.submitted_at.replace(tzinfo=timezone.utc) - (held + timedelta(seconds=1800))).total_seconds()) < 1
    result = db.query(AssessmentResult).one()
    assert result.cleared is True and float(result.score) == 75
    assert db.get(AssessmentAssignment, assignment.id).status == "CLEARED"
    payload = response["result"]
    assert payload["sittingMode"] == "PAPER" and payload["questionReview"] == []
    assert [(s["sectionNumber"], s["marks"], s["correct"]) for s in payload["paperSections"]] == [(1, 45, 9), (2, 30, 6)]
    assert payload["recordedByName"] == "Ashalatha Gupta"
    row = engine.AssessmentAssignmentPayload(db, assignment)
    assert row["status"] == "COMPLETED" and row["canEnterPaperMarks"] is False and row["canChangeSittingMode"] is False
    # Once only.
    assert _code(lambda: routes_teacher.teacher_record_paper_marks(assignment.id, _marks(50, 50), db, teacher)) == "PAPER_MARKS_ALREADY_RECORDED"
    # The student's brief now offers the result.
    assert engine.StudentAssessmentStartPayload(db, regular, assignment.id)["action"] == "View Result"


def test_below_70_asks_for_a_reattempt(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() - timedelta(hours=3))
    routes_teacher.teacher_record_paper_marks(assignment.id, _marks(30, 30), db, teacher)
    attempt = db.query(AssessmentAttempt).one()
    assert attempt.status == "NEEDS_RE_ATTEMPT" and float(attempt.percentage) == 60
    approval = db.query(AssessmentReattemptApproval).one()
    assert approval.status == "PENDING" and approval.assessment_attempt_id == attempt.id


def test_online_assignment_takes_no_paper_marks(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() + timedelta(minutes=5), "ONLINE")
    assert _code(lambda: routes_teacher.teacher_record_paper_marks(assignment.id, _marks(40, 40), db, teacher)) == "ASSESSMENT_IS_ONLINE"


def test_another_teacher_cannot_enter_marks(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() - timedelta(hours=1))
    other = Teacher(user_id=_user(db, "Other Teacher", "TEACHER").id, teacher_code="MP-TR-099")
    db.add(other)
    db.commit()
    assert _code(lambda: routes_teacher.teacher_record_paper_marks(assignment.id, _marks(40, 40), db, other)) == "ASSESSMENT_ASSIGNMENT_NOT_YOURS"
    assert _code(lambda: routes_teacher.teacher_paper_marks_state(assignment.id, db, other)) == "ASSESSMENT_ASSIGNMENT_NOT_YOURS"


def test_admin_can_enter_marks(world):
    db, teacher, regular, version, admin = world["db"], world["teacher"], world["regular"], world["version"], world["admin"]
    assignment = _assign(db, teacher, version, regular, _now() - timedelta(hours=1))
    body = routes_admin.AdminPaperMarksRequest(sections=[routes_admin.AdminPaperMarksEntry(sectionNumber=1, marks=50), routes_admin.AdminPaperMarksEntry(sectionNumber=2, marks=50)])
    response = routes_admin.admin_record_paper_marks(assignment.id, body, db, admin)
    assert response["result"]["percentage"] == 100 and response["result"]["recordedByName"] == "Office Admin"


# ------------------------------------------------------------- switching mode

def test_mode_can_switch_until_sat(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() + timedelta(days=1), "ONLINE")
    routes_teacher.teacher_change_assessment_sitting_mode(assignment.id, routes_teacher.TeacherSittingModeRequest(sittingMode="PAPER"), db, teacher)
    assert db.get(AssessmentAssignment, assignment.id).sitting_mode == "PAPER"
    # A paper date already past cannot go back online.
    past = _assign(db, teacher, version, world["tester"], _now() - timedelta(days=1))
    assert _code(lambda: routes_teacher.teacher_change_assessment_sitting_mode(past.id, routes_teacher.TeacherSittingModeRequest(sittingMode="ONLINE"), db, teacher)) == "ASSESSMENT_SCHEDULE_IN_PAST"
    routes_teacher.teacher_record_paper_marks(past.id, _marks(40, 40), db, teacher)
    assert _code(lambda: routes_teacher.teacher_change_assessment_sitting_mode(past.id, routes_teacher.TeacherSittingModeRequest(sittingMode="ONLINE"), db, teacher)) == "ASSESSMENT_ALREADY_STARTED"


# ------------------------------------------------------------- corrections

def _correct(world, attempt_id, first, second, reason="Wrong page added up"):
    body = routes_admin.AdminPaperMarksCorrectionRequest(
        sections=[routes_admin.AdminPaperMarksEntry(sectionNumber=1, marks=first), routes_admin.AdminPaperMarksEntry(sectionNumber=2, marks=second)],
        reason=reason,
    )
    return routes_admin.admin_correct_paper_marks(attempt_id, body, world["db"], world["admin"])


def _recorded(world, first, second):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() - timedelta(hours=1))
    routes_teacher.teacher_record_paper_marks(assignment.id, _marks(first, second), db, teacher)
    return assignment, db.query(AssessmentAttempt).one()


def test_correction_to_a_pass_clears_the_reattempt_request(world):
    db = world["db"]
    assignment, attempt = _recorded(world, 30, 30)
    assert db.query(AssessmentReattemptApproval).count() == 1
    response = _correct(world, attempt.id, 40, 35)
    db.refresh(attempt)
    assert attempt.status == "CLEARED" and float(attempt.total_score) == 75 and attempt.correct_count == 15
    assert db.query(AssessmentResult).one().cleared is True
    assert db.get(AssessmentAssignment, assignment.id).status == "CLEARED"
    assert db.query(AssessmentReattemptApproval).count() == 0
    history = response["result"]["paperCorrections"]
    assert len(history) == 1 and history[0]["reason"] == "Wrong page added up" and history[0]["byName"] == "Office Admin"
    assert history[0]["before"]["score"] == 60 and history[0]["after"]["score"] == 75


def test_correction_to_below_70_asks_for_a_reattempt(world):
    db = world["db"]
    _, attempt = _recorded(world, 40, 40)
    _correct(world, attempt.id, 30, 30)
    db.refresh(attempt)
    assert attempt.status == "NEEDS_RE_ATTEMPT"
    assert db.query(AssessmentReattemptApproval).one().status == "PENDING"


def test_correction_rules(world):
    db = world["db"]
    _, attempt = _recorded(world, 40, 40)
    assert _code(lambda: _correct(world, attempt.id, 45, 40, reason=" ")) == "CORRECTION_REASON_REQUIRED"
    assert _code(lambda: _correct(world, attempt.id, 40, 40)) == "NOTHING_CHANGED"
    # Once the student is promoted on this pass, it cannot drop below 70%.
    db.add(StudentLevelPromotion(student_id=attempt.student_id, assessment_attempt_id=attempt.id, assessment_assignment_id=attempt.assessment_assignment_id,
                                 from_level_id=world["levels"]["PM-L1"].id, to_level_id=world["levels"]["PM-L3"].id))
    db.commit()
    assert _code(lambda: _correct(world, attempt.id, 20, 20)) == "STUDENT_ALREADY_PROMOTED"
    # A change that keeps the pass is fine.
    _correct(world, attempt.id, 45, 40)
    db.refresh(attempt)
    assert float(attempt.total_score) == 85 and len(json.loads(attempt.paper_history_json)) == 1


def test_no_change_to_a_pass_once_a_reattempt_is_approved(world):
    db = world["db"]
    _, attempt = _recorded(world, 30, 30)
    approval = db.query(AssessmentReattemptApproval).one()
    approval.status = "APPROVED"
    db.commit()
    assert _code(lambda: _correct(world, attempt.id, 40, 40)) == "REATTEMPT_ALREADY_GIVEN"


def test_online_attempts_cannot_be_corrected(world):
    db, teacher, regular, version = world["db"], world["teacher"], world["regular"], world["version"]
    assignment = _assign(db, teacher, version, regular, _now() + timedelta(minutes=5), "ONLINE")
    assignment.scheduled_start_at = _now() - timedelta(minutes=1)
    db.commit()
    attempt = engine.StartAssessmentAttempt(db, regular, assignment.id)
    assert _code(lambda: _correct(world, attempt.id, 40, 40)) == "NOT_A_PAPER_ATTEMPT"


def test_paper_attempt_is_never_auto_submitted(world):
    attempt = AssessmentAttempt(sitting_mode="PAPER", status="IN_PROGRESS")
    assert engine.EnsureAssessmentAttemptActiveOrAutoSubmit(world["db"], attempt) is attempt
