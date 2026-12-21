"""Corrected mock copies show "Ready", not "Draft" (Shailesh, 22 Dec 2026):
"whatever papers were changed but were active before and are draft now we
need to make them live so teachers do not face any kind of issues anywhere".

A corrected copy made by the 18 / 21 Dec backfills that no student holds yet
is listed as READY; once a student holds it, it shows ASSIGNED like any mock.
Ordinary drafts still show DRAFT, and the stored status is never changed, so
the copy is assignable exactly as before.
"""
from __future__ import annotations

import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import models
from app.models.models import CompetitionMockAssignment, CompetitionMockExam, Level, Module, Student, User
from app.services.competition_mock_assignment_service import _ValidatedMockExams
from app.services.competition_mock_generation_service import CompetitionMockExamPayload, ListCompetitionMockDrafts


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    models.Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()
    try:
        yield session
    finally:
        session.close()


def _paper(db, level, title, note=None, status="DRAFT"):
    exam = CompetitionMockExam(
        title=title, module_id=level.module_id, level_id=level.id, competition_scope="GENERAL", difficulty_band="COMPETITION",
        total_questions=10, total_marks=10, duration_seconds=600, status=status, is_active=True,
        generation_config_json=json.dumps({"correctedCopyNote": note} if note else {}),
    )
    db.add(exam)
    db.flush()
    return exam


def _list_statuses(db):
    payload = ListCompetitionMockDrafts(db)
    items = payload.get("items") if isinstance(payload, dict) else payload
    if isinstance(payload, dict) and items is None:
        items = next(value for value in payload.values() if isinstance(value, list))
    return {item["title"]: item["status"] for item in items}


def test_corrected_copies_show_ready_until_a_student_holds_them(db):
    module = Module(module_code="MM", module_name="Master Module", display_order=1, is_active=True)
    db.add(module)
    db.flush()
    level = Level(module_id=module.id, level_code="MM-L1", level_name="MM-L1", internal_level_number=1, display_order=1, is_active=True)
    db.add(level)
    db.flush()
    copy_free = _paper(db, level, "Copy Nobody Holds", note="Corrected copy (2026-12-21): ...")
    copy_held = _paper(db, level, "Copy With Student", note="Corrected copy (2026-12-18): ...")
    plain = _paper(db, level, "Plain Draft")
    closed = _paper(db, level, "Closed Original", status="CLOSED")
    user = User(full_name="S", email="s@test.local", password_hash="x", role="STUDENT")
    db.add(user)
    db.flush()
    student = Student(user_id=user.id, student_code="MP-ST-001")
    db.add(student)
    db.flush()
    db.add(CompetitionMockAssignment(mock_exam_id=copy_held.id, student_id=student.id, status="ASSIGNED", is_active=True))
    db.commit()

    statuses = _list_statuses(db)
    assert statuses["Copy Nobody Holds"] == "READY"
    assert statuses["Copy With Student"] == "ASSIGNED"
    assert statuses["Plain Draft"] == "DRAFT"
    assert statuses["Closed Original"] == "CLOSED"
    assert CompetitionMockExamPayload(db, copy_free)["status"] == "READY"

    # Only the label changes: stored status stays DRAFT and it can be assigned.
    db.refresh(copy_free)
    assert copy_free.status == "DRAFT"
    assert [exam.id for exam in _ValidatedMockExams(db, [copy_free.id])] == [copy_free.id]
    assert closed.status == "CLOSED"
