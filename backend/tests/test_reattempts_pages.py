"""The Re-Attempts pages and dashboard alerts (2026-12-28): which sheets
count, which group each is in, and that the figures equal the tracker's."""

from datetime import datetime, timedelta, timezone

import pytest

from app.api.routes_student import re_attempts
from app.api.routes_teacher import teacher_assignment_tracker, teacher_re_attempts
from app.models import AssessmentAssignment, AssessmentBlueprint, AssessmentReattemptApproval, AssessmentVersion, Level, Module, Student, Teacher, User
from app.services.demo_students import SetIncludeDemo
from app.services.reattempts_service import StudentReattempts, TeacherReattempts
from tests.test_dps_chain_state import _assign, _attempt, _chain, db, world  # noqa: F401  (fixtures)

NOW = datetime(2026, 10, 20, 6, 0, tzinfo=timezone.utc)


@pytest.fixture()
def school(db, world):  # noqa: F811
    db.add(User(id="u-t", full_name="Meera Sen", email="t@x.test", password_hash="x", role="TEACHER", is_active=True))
    db.flush()
    teacher = Teacher(id="t", user_id="u-t", teacher_code="T-1")
    db.add(teacher)
    db.flush()
    for sid in ("s1", "s2"):
        db.get(Student, sid).teacher_id = "t"
    db.commit()
    return teacher


def _student(db, sid, **fields):
    db.add(User(id=f"u-{sid}", full_name=f"Student {sid}", email=f"{sid}@x.test", password_hash="x", role="STUDENT", is_active=True))
    db.flush()
    item = Student(id=sid, user_id=f"u-{sid}", student_code=f"MP-{sid}", **{"is_active": True, "current_level_id": "l", "current_module_id": "m", "teacher_id": "t", **fields})
    db.add(item)
    db.commit()
    return item


def _groups(result):
    return {(row["studentId"], row["dpsId"]): row["group"] for row in result["rows"]}


def _all_six(db):
    _chain(db, "s1", "d1", [40, None])  # Re-Attempt 1 open
    rows = _chain(db, "s1", "d2", [40])  # Re-Attempt 1 in progress
    _attempt(db, _assign(db, "s1", "d2", 1, "AUTO_RETRY", rows[0].id, minutes=30), status="IN_PROGRESS", number=1, minutes=31)
    _chain(db, "s1", "d3", [40, 50, 60], manual_last=True)  # awaiting approval
    rows = _chain(db, "s1", "d4", [40, 50, 60], manual_last=True)  # approved, open
    _assign(db, "s1", "d4", 3, "MANUAL_RETRY", rows[0].id, minutes=200)
    rows = _chain(db, "s1", "d5", [40, 50, 60], manual_last=True)  # approved, in progress
    _attempt(db, _assign(db, "s1", "d5", 3, "MANUAL_RETRY", rows[0].id, minutes=200), status="IN_PROGRESS", number=3, minutes=201)
    _chain(db, "s2", "d1", [40])  # below the benchmark, nothing re-assigned
    _chain(db, "s2", "d2", [90])  # cleared
    _chain(db, "s2", "d3", [])  # not started
    db.commit()


def test_every_state_lands_in_one_group_and_the_groups_add_up(db, school):
    _all_six(db)
    result = teacher_re_attempts(db, school)
    assert _groups(result) == {
        ("s1", "d1"): "DO_NOW", ("s1", "d2"): "DO_NOW", ("s1", "d3"): "WAITING_ADMIN",
        ("s1", "d4"): "DO_NOW", ("s1", "d5"): "DO_NOW", ("s2", "d1"): "NEEDS_TEACHER",
    }
    summary = result["summary"]
    assert (summary["doNow"], summary["waitingAdmin"], summary["needsTeacher"], summary["opensLater"], summary["needsReattempt"]) == (4, 1, 1, 0, 6)
    assert summary["students"] == 1 and summary["pendingSheets"] == 1
    resume = {row["dpsId"]: row["attemptId"] for row in result["rows"] if row["inProgress"]}
    assert set(resume) == {"d2", "d5"} and all(resume.values())
    assert all(row["attemptId"] is None for row in result["rows"] if not row["inProgress"])


def test_the_dashboard_figures_equal_the_trackers(db, school):
    _all_six(db)
    summary = teacher_re_attempts(db, school)["summary"]
    concepts = {row["dpsChain"]["key"]: row["dpsChain"] for row in teacher_assignment_tracker(db, school)["rows"]}
    assert summary["pendingSheets"] == sum(1 for item in concepts.values() if item["bucket"] == "PENDING")
    assert summary["needsReattempt"] == sum(1 for item in concepts.values() if item["bucket"] == "NEEDS_REATTEMPT")
    assert summary["waitingAdmin"] == sum(1 for item in concepts.values() if item["awaitingApproval"])


def test_the_student_sees_the_same_sheets_as_the_teacher_and_only_their_own(db, school):
    _all_six(db)
    teacher = teacher_re_attempts(db, school)
    mine = re_attempts(db, db.get(Student, "s1"))
    assert {row["key"] for row in mine["rows"]} == {row["key"] for row in teacher["rows"] if row["studentId"] == "s1"}
    assert mine["summary"]["doNow"] == 4 and mine["summary"]["waitingAdmin"] == 1
    assert {row["studentId"] for row in re_attempts(db, db.get(Student, "s2"))["rows"]} == {"s2"}


def test_a_sheet_that_cannot_be_opened_is_not_counted_as_do_now(db, school):
    first = _chain(db, "s1", "d1", [40])[0]
    again = _assign(db, "s1", "d1", 0, minutes=60)  # re-assigned by hand for a later day
    again.start_time = NOW + timedelta(days=2)
    closed = _chain(db, "s1", "d2", [40, None])[1]
    closed.end_time = NOW - timedelta(days=1)
    db.commit()
    result = TeacherReattempts(db, [db.get(Student, "s1")], NOW)
    assert _groups(result) == {("s1", "d1"): "OPENS_LATER", ("s1", "d2"): "NEEDS_TEACHER"}
    later = next(row for row in result["rows"] if row["dpsId"] == "d1")
    assert later["opensAt"].startswith("2026-10-22") and later["assignmentId"] == again.id != first.id
    assert result["summary"]["doNow"] == 0 and result["summary"]["students"] == 0
    # The day comes: it is work to do now.
    assert _groups(TeacherReattempts(db, [db.get(Student, "s1")], NOW + timedelta(days=3)))[("s1", "d1")] == "DO_NOW"


def test_days_waiting_and_last_score(db, school):
    sheet = _chain(db, "s1", "d1", [40, 55, None])[2]
    sheet.created_at = datetime(2026, 10, 12, 19, 0, tzinfo=timezone.utc)  # 13 Oct, 00:30 in India
    fresh = _chain(db, "s2", "d1", [30, None])[1]
    fresh.created_at = NOW
    db.commit()
    result = TeacherReattempts(db, [db.get(Student, "s1"), db.get(Student, "s2")], NOW)
    rows = {row["studentId"]: row for row in result["rows"]}
    assert (rows["s1"]["daysWaiting"], rows["s1"]["lastAccuracy"]) == (7, 55)
    assert (rows["s2"]["daysWaiting"], rows["s2"]["lastAccuracy"]) == (0, 30)
    assert result["summary"]["overAWeek"] == 0 and result["summary"]["oldestDays"] == 7
    assert TeacherReattempts(db, [db.get(Student, "s1")], NOW + timedelta(days=1))["summary"]["overAWeek"] == 1


def test_only_waiting_sheets_means_nothing_to_do_now(db, school):
    _chain(db, "s1", "d1", [40, 50, 60], manual_last=True)
    summary = re_attempts(db, db.get(Student, "s1"))["summary"]
    assert (summary["doNow"], summary["waitingAdmin"], summary["needsReattempt"]) == (0, 1, 1)


def test_inactive_demo_and_other_teachers_students_are_left_out(db, school):
    _student(db, "off", is_active=False)
    _student(db, "demo", is_demo=True)
    _student(db, "else", teacher_id=None)
    for sid in ("s1", "off", "demo", "else"):
        _chain(db, sid, "d1", [40, None])
    assert set(_groups(teacher_re_attempts(db, school))) == {("s1", "d1")}
    SetIncludeDemo(db, True)
    assert set(_groups(teacher_re_attempts(db, school))) == {("s1", "d1"), ("demo", "d1")}


def test_a_teacher_with_no_students_gets_an_empty_page(db, school):
    for sid in ("s1", "s2"):
        db.get(Student, sid).teacher_id = None
    db.commit()
    result = teacher_re_attempts(db, school)
    assert result["rows"] == [] and result["assessments"] == [] and result["summary"]["doNow"] == 0


def test_an_earlier_levels_sheet_still_counts_and_is_marked(db, school):
    db.add(Level(id="l2", module_id="m", level_code="IM-L2", level_name="IM L2", display_order=2))
    db.flush()
    db.get(Student, "s1").current_level_id = "l2"
    _chain(db, "s1", "d1", [40, None])
    _chain(db, "s2", "d1", [40, None])
    rows = {row["studentId"]: row for row in teacher_re_attempts(db, school)["rows"]}
    assert rows["s1"]["earlierLevel"] is True and rows["s1"]["group"] == "DO_NOW"
    assert rows["s2"]["earlierLevel"] is False


def test_a_fresh_copy_of_an_exhausted_sheet_follows_the_shared_state(db, school):
    """The same DPS in two chains: the page says what the tracker says."""
    _chain(db, "s1", "d1", [40, 50, 60], manual_last=True)
    _assign(db, "s1", "d1", 0, minutes=500)
    db.commit()
    result = teacher_re_attempts(db, school)
    concepts = {row["dpsChain"]["key"]: row["dpsChain"]["state"] for row in teacher_assignment_tracker(db, school)["rows"]}
    assert len(result["rows"]) == 1 and result["rows"][0]["dpsChain"]["state"] == concepts["s1::d1"]


def test_order_is_module_level_student_then_longest_waiting(db, school):
    db.add(Module(id="m0", module_code="PM", module_name="Primary", display_order=-1))
    db.flush()
    a = _chain(db, "s2", "d1", [40, None])[1]
    b = _chain(db, "s1", "d1", [40, None])[1]
    c = _chain(db, "s1", "d2", [40, None])[1]
    for sheet, days in ((a, 9), (b, 1), (c, 5)):
        sheet.created_at = NOW - timedelta(days=days)
    db.commit()
    rows = TeacherReattempts(db, [db.get(Student, "s1"), db.get(Student, "s2")], NOW)["rows"]
    assert [(row["studentId"], row["dpsId"]) for row in rows] == [("s1", "d2"), ("s1", "d1"), ("s2", "d1")]


# --- assessments -------------------------------------------------------------

def _assessment(db, sid, status="NEEDS_RE_ATTEMPT", number=1, days=0, source=None):
    if not db.get(AssessmentBlueprint, "bp"):
        db.add(AssessmentBlueprint(id="bp", title="IM-L1 Assessment", module_id="m", level_id="l", total_questions=10, marks_per_question=10, duration_seconds=600))
        db.flush()
    if not db.get(AssessmentVersion, f"v{number}"):
        db.add(AssessmentVersion(id=f"v{number}", blueprint_id="bp", version_number=number, total_questions=10, marks_per_question=10, duration_seconds=600))
        db.flush()
    item = AssessmentAssignment(id=f"as-{sid}-{number}", assessment_version_id=f"v{number}", blueprint_id="bp", student_id=sid, status=status,
                                assigned_at=NOW + timedelta(days=days), source_assignment_id=source.id if source else None,
                                assessment_assignment_type="RE_ATTEMPT" if source else "ORIGINAL")
    db.add(item)
    db.commit()
    return item


def _approval(db, item, status, used=False):
    db.add(AssessmentReattemptApproval(assessment_assignment_id=item.id, student_id=item.student_id, status=status,
                                       approved_at=NOW if status == "APPROVED" else None, used_at=NOW if used else None))
    db.commit()


def _assessment_groups(db, school):
    return {row["studentId"]: row["group"] for row in teacher_re_attempts(db, school)["assessments"]}


def test_assessments_are_counted_by_their_approval(db, school):
    for sid in ("s3", "s4"):
        _student(db, sid)
    _approval(db, _assessment(db, "s1"), "APPROVED")
    _approval(db, _assessment(db, "s2"), "PENDING")
    _approval(db, _assessment(db, "s3"), "REJECTED")
    _assessment(db, "s4")  # no approval row yet: the admin's queue makes one
    assert _assessment_groups(db, school) == {"s1": "ASSIGN_IT", "s2": "WAITING_ADMIN", "s3": "NEEDS_ADMIN", "s4": "WAITING_ADMIN"}
    assert teacher_re_attempts(db, school)["rows"] == []
    assert StudentReattempts(db, db.get(Student, "s1"))["assessmentsWaiting"] == 1
    assert StudentReattempts(db, db.get(Student, "s3"))["assessmentsWaiting"] == 0  # turned down: nothing is coming


def test_a_failed_assessment_stops_showing_once_its_re_attempt_is_given(db, school):
    first = _assessment(db, "s1")
    _approval(db, first, "APPROVED", used=True)
    again = _assessment(db, "s1", status="ASSIGNED", number=2, days=3, source=first)
    assert _assessment_groups(db, school) == {}
    again.status = "CLEARED"
    db.commit()
    assert _assessment_groups(db, school) == {}
    # The re-attempt is failed too: that one is owed now, once.
    again.status = "NEEDS_RE_ATTEMPT"
    db.commit()
    assert [row["assessmentAssignmentId"] for row in teacher_re_attempts(db, school)["assessments"]] == [again.id]


def test_the_open_access_test_account_is_left_out_of_assessments(db, school):
    db.get(Student, "s1").student_code = "MP-ST-001"
    db.commit()
    _approval(db, _assessment(db, "s1"), "APPROVED")
    assert _assessment_groups(db, school) == {}
