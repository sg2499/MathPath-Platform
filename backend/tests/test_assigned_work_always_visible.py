"""2026-12-14 (Shailesh): whatever is assigned to a student always shows on
that student's portal.

- A DPS sheet scheduled for a later day is listed as LOCKED with its opening
  time (greyed out on Practice), and still cannot be started early.
- A mock assigned at an earlier level stays listed after the student moves
  level, and can still be taken as extra practice.
- An assessment set for a later time is returned with its schedule.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from fastapi import HTTPException
from app.models import models
from app.models.models import (
    Assignment,
    CompetitionMockAssignment,
    CompetitionMockExam,
    CompetitionMockQuestion,
    DPS,
    Lesson,
    Level,
    Module,
    Student,
    User,
)
from app.api.routes_student import assignments as student_assignments_route
from app.services.assignment_service import validate_assignment_access
from app.services.competition_mock_attempt_service import (
    ListStudentCompetitionMockAssignmentsForAttempt,
    StartCompetitionMockAttempt,
)


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    models.Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def world(db):
    user = User(full_name="Visible Student", email="assigned-visible@test.local", password_hash="x", role="STUDENT")
    module = Module(module_code="PM", module_name="Preparatory Module")
    db.add_all([user, module])
    db.commit()
    level_one = Level(module_id=module.id, level_code="PM-L1", level_name="PM Level 1")
    level_two = Level(module_id=module.id, level_code="PM-L2", level_name="PM Level 2")
    db.add_all([level_one, level_two])
    db.commit()
    lesson = Lesson(level_id=level_one.id, lesson_number=1, lesson_title="Lesson 1")
    db.add(lesson)
    db.commit()
    student = Student(user_id=user.id, student_code="MP-ST-VISIBLE", current_level_id=level_one.id)
    db.add(student)
    db.commit()
    return {"student": student, "lesson": lesson, "module": module, "level_one": level_one, "level_two": level_two}


def _sheet(db, lesson, number, start_time):
    dps = DPS(lesson_id=lesson.id, dps_number=number, dps_title=f"DPS {number}", default_duration_seconds=300, publication_status="PUBLISHED")
    db.add(dps)
    db.commit()
    row = Assignment(
        assignment_type="PRACTICE", dps_id=dps.id, assigned_to_type="STUDENT", assigned_to_id=None,
        title=f"Practice {number}", start_time=start_time,
    )
    return dps, row


def test_a_sheet_for_a_later_day_is_listed_locked_and_cannot_start_early(db, world):
    student = world["student"]
    now = datetime.now(timezone.utc)
    open_dps, open_row = _sheet(db, world["lesson"], 1, None)
    later_dps, later_row = _sheet(db, world["lesson"], 2, now + timedelta(days=3))
    for row in (open_row, later_row):
        row.assigned_to_id = student.id
        db.add(row)
    db.commit()

    rows = {row["dpsId"]: row for row in student_assignments_route(db=db, student=student)["assignments"]}

    assert set(rows) == {open_dps.id, later_dps.id}, "every assigned sheet is listed, the later one too"
    assert rows[open_dps.id]["status"] == "NOT_STARTED"
    assert rows[open_dps.id]["locked"] is False
    assert rows[later_dps.id]["status"] == "LOCKED"
    assert rows[later_dps.id]["locked"] is True
    assert rows[later_dps.id]["attemptId"] is None
    assert rows[later_dps.id]["availableFrom"].startswith(later_row.start_time.date().isoformat())

    with pytest.raises(HTTPException) as refused:
        validate_assignment_access(db, student, later_row.id)
    assert refused.value.status_code == 403


def test_a_sheet_opens_once_its_day_arrives(db, world):
    student = world["student"]
    dps, row = _sheet(db, world["lesson"], 1, datetime.now(timezone.utc) - timedelta(minutes=1))
    row.assigned_to_id = student.id
    db.add(row)
    db.commit()

    (listed,) = student_assignments_route(db=db, student=student)["assignments"]
    assert listed["status"] == "NOT_STARTED"
    assert listed["locked"] is False
    assert validate_assignment_access(db, student, row.id).id == row.id


def test_a_mock_from_an_earlier_level_stays_listed_and_playable(db, world):
    student = world["student"]
    exam = CompetitionMockExam(
        title="PM-L1 Mock 1", module_id=world["module"].id, level_id=world["level_one"].id,
        total_questions=1, total_marks=1, marks_per_question=1, duration_seconds=600, status="PUBLISHED", is_active=True,
    )
    db.add(exam)
    db.commit()
    db.add(CompetitionMockQuestion(mock_exam_id=exam.id, question_number=1, correct_answer="5", marks=1))
    assignment = CompetitionMockAssignment(mock_exam_id=exam.id, student_id=student.id, status="ASSIGNED", is_active=True)
    db.add(assignment)
    db.commit()

    # The student moves up a level before taking it.
    student.current_level_id = world["level_two"].id
    db.commit()

    listed = ListStudentCompetitionMockAssignmentsForAttempt(db, student)
    assert [row["id"] if "id" in row else row.get("assignmentId") for row in listed] == [assignment.id]

    attempt = StartCompetitionMockAttempt(db, student, assignment.id)
    assert attempt, "an earlier level's mock can still be taken as extra practice"
