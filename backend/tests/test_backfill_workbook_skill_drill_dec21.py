"""scripts/backfill_workbook_skill_drill_dec21.py (Shailesh, 21 Dec 2026).

Skill Stacker / Concept Drill questions already stored in mocks and
assessments are brought onto the workbook shapes "Same as 18 Dec": nobody
opened it -> fixed in place; somebody finished -> corrected copy, waiting
students moved, original closed / paused; Annual Competition never touched.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401  (every table on Base)
from app.models import models
from app.models import (
    AssessmentAssignment,
    AssessmentAttempt,
    AssessmentBlueprint,
    AssessmentQuestion,
    AssessmentQuestionOption,
    AssessmentVersion,
    CompetitionMockAssignment,
    CompetitionMockAttempt,
    CompetitionMockExam,
    CompetitionMockQuestion,
    CompetitionMockQuestionOption,
    Level,
    Module,
    Student,
    User,
)

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "backfill_workbook_skill_drill_dec21.py"
NOW = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)


@pytest.fixture()
def bf():
    Spec = importlib.util.spec_from_file_location("backfill_workbook_skill_drill_dec21", _SCRIPT)
    Module_ = importlib.util.module_from_spec(Spec)
    sys.modules[Spec.name] = Module_
    Spec.loader.exec_module(Module_)
    return Module_


@pytest.fixture()
def SessionLocal():
    Fd, Path_ = tempfile.mkstemp(suffix=".sqlite3")
    os.close(Fd)
    Engine = create_engine(f"sqlite:///{Path_}", poolclass=NullPool)
    models.Base.metadata.create_all(Engine)
    try:
        yield sessionmaker(bind=Engine, autoflush=False, autocommit=False, future=True)
    finally:
        Engine.dispose()
        os.remove(Path_)


@pytest.fixture()
def db(SessionLocal):
    Session_ = SessionLocal()
    try:
        yield Session_
    finally:
        Session_.close()


def _levels(db):
    Im = Module(module_code="IM", module_name="Intermediate Module")
    Mm = Module(module_code="MM", module_name="Master Module")
    db.add_all([Im, Mm])
    db.flush()
    ImL2 = Level(module_id=Im.id, level_code="IM-L2", level_name="Intermediate Level 2")
    ImL3 = Level(module_id=Im.id, level_code="IM-L3", level_name="Intermediate Level 3")
    MmL1 = Level(module_id=Mm.id, level_code="MM-L1", level_name="Master Level 1")
    db.add_all([ImL2, ImL3, MmL1])
    db.commit()
    return ImL2, ImL3, MmL1


def _student(db, code):
    UserRow = User(full_name=f"Student {code}", email=f"{code.lower()}@test.local", password_hash="x", role="STUDENT")
    db.add(UserRow)
    db.flush()
    Row = Student(user_id=UserRow.id, student_code=code)
    db.add(Row)
    db.commit()
    return Row


def _meta(Family, **Extra):
    return json.dumps({"concept_family": Family, "competitionSectionKey": "SECTION_X", "competitionSectionNumber": 6,
                       "competitionSectionTitle": "Section 6 - Skill Stacker and Concept Drill",
                       "conceptName": "Skill Stacker" if Family == "SKILL_STACKER" else "Concept Drill",
                       "section_number": 6, "section_title": "Section 6", "section_question_number": 1, **Extra})


def _im_l2_rows():
    return [
        ("SKILL_STACKER", [387, 5], ["Add", "Times"], 1935, _meta("SKILL_STACKER")),          # 18 Dec small number: old
        ("SKILL_STACKER", [154387, 5], ["Add", "Times"], 771935, _meta("SKILL_STACKER")),     # the workbook sum itself
        ("CONCEPT_DRILL", [539051, 10237], ["From", "Less"], 539051 % 10237, _meta("CONCEPT_DRILL")),  # 52 take-aways: old
        ("ADD_LESS", [12, 34], ["+", "+"], 46, json.dumps({"concept_family": "ADD_LESS"})),
    ]


def _mm_rows():
    return [
        ("SKILL_STACKER", [50, 12], ["Add", "Times"], 50 * 2 ** 11, _meta("SKILL_STACKER")),
        ("CONCEPT_DRILL", [25130, 1779], ["From", "Less"], 25130 % 1779, _meta("CONCEPT_DRILL")),
        ("CONCEPT_DRILL", ["315.75", "35.45"], ["From", "Less"], "32.15", _meta("CONCEPT_DRILL")),
    ]


def _mock(db, level, title, rows, scope=None):
    Exam = CompetitionMockExam(title=title, mock_code=f"CODE-{title[-6:].replace(' ', '')}", module_id=level.module_id,
                               level_id=level.id, total_questions=len(rows), duration_seconds=600, status="DRAFT",
                               competition_scope=scope)
    db.add(Exam)
    db.flush()
    Ids = []
    for Number, (Family, Operands, Operators, Answer, Meta) in enumerate(rows, start=1):
        Row = CompetitionMockQuestion(mock_exam_id=Exam.id, section_number=6, section_title="Section 6 - Skill Stacker and Concept Drill", question_number=Number,
                                      operands_json=json.dumps(Operands), operators_json=json.dumps(Operators),
                                      correct_answer=str(Answer), concept_family=Family, concept_tag=Family, marks=5, metadata_json=Meta)
        db.add(Row)
        db.flush()
        db.add(CompetitionMockQuestionOption(mock_question_id=Row.id, option_label="A", option_value=str(Answer), is_correct=True, display_order=1))
        Ids.append(Row.id)
    db.commit()
    return Exam, Ids


def _assign_mock(db, exam, student, status=None):
    Assignment = CompetitionMockAssignment(mock_exam_id=exam.id, student_id=student.id, status="ASSIGNED", is_active=True)
    db.add(Assignment)
    db.flush()
    if status:
        db.add(CompetitionMockAttempt(mock_assignment_id=Assignment.id, mock_exam_id=exam.id, student_id=student.id,
                                      attempt_number=1, status=status, started_at=NOW, expires_at=NOW + timedelta(minutes=10),
                                      submitted_at=NOW + timedelta(minutes=9), duration_seconds=600))
    db.commit()
    return Assignment


def _run(bf, SessionLocal, apply=True):
    Session_ = SessionLocal()
    try:
        return bf.Run(Session_, Apply=apply)
    finally:
        Session_.close()


def _all_follow(bf, level_code, rows):
    for Row in rows:
        Meta = json.loads(Row.metadata_json or "{}")
        Family = bf.Family(getattr(Row, "concept_family", None), getattr(Row, "concept_tag", None), Meta, json.loads(Row.operators_json or "[]"))
        assert bf.OldReason(level_code, Family, json.loads(Row.operands_json), Row.correct_answer) is None, (Row.operands_json, Row.correct_answer)


def test_rules(bf):
    assert bf.OldReason("IM-L2", "SKILL_STACKER", [387, 5], 1935) == "add x times not a workbook sum"
    assert bf.OldReason("IM-L2", "SKILL_STACKER", [154387, 5], 771935) is None
    assert bf.OldReason("IM-L3", "CONCEPT_DRILL", [6949, 101], 6949 % 101) == "concept drill not a workbook sum"
    assert bf.OldReason("IM-L3", "CONCEPT_DRILL", [2385, 127], 2385 % 127) is None
    assert bf.OldReason("MM-L1", "SKILL_STACKER", [50, 12], 50 * 2 ** 11) == "add x times not a workbook sum"
    assert bf.OldReason("MM-L1", "SKILL_STACKER", [86, 11], 86 * 2 ** 10) is None  # 84 x 12, cut to 11 by the cap
    assert bf.OldReason("MM-L1", "CONCEPT_DRILL", ["315.75", "35.45"], "32.15") is None
    assert bf.OldReason("MM-L1", "CONCEPT_DRILL", [25130, 1779], 25130 % 1779) == "concept drill not a workbook sum"
    assert bf.OldReason("PM-L2", "CONCEPT_DRILL", [25130, 1779], 1) is None  # other modules are not this rule's business


def test_unopened_mocks_are_fixed_in_place_and_a_second_run_finds_nothing(bf, db, SessionLocal):
    ImL2, _, MmL1 = _levels(db)
    ImExam, ImIds = _mock(db, ImL2, "IM-L2 Mock 1", _im_l2_rows())
    MmExam, MmIds = _mock(db, MmL1, "MM-L1 Mock 1", _mm_rows())
    Waiting = _assign_mock(db, MmExam, _student(db, "MP-ST-W1"))

    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["mocks fixed in place"] == 2, Lines
    assert Totals["mock questions replaced"] == 4, Lines

    db.expire_all()
    ImRows = db.query(CompetitionMockQuestion).filter_by(mock_exam_id=ImExam.id).order_by(CompetitionMockQuestion.question_number).all()
    assert [R.id for R in ImRows] == ImIds
    _all_follow(bf, "IM-L2", ImRows[:3])
    New = json.loads(ImRows[0].operands_json)
    assert len(str(New[0])) == 6 and New[1] in (5, 6) and Decimal(ImRows[0].correct_answer) == Decimal(New[0]) * New[1]
    assert json.loads(ImRows[1].operands_json) == [154387, 5]  # already a workbook sum: untouched
    Meta = json.loads(ImRows[0].metadata_json)
    assert Meta["competitionSectionKey"] == "SECTION_X" and "backfill20261221" in Meta
    # IM-L2's Add x Times is the workbook's Concept Drill (Abacus): labels follow.
    assert all(R.section_title == "Section 6 - Concept Drill" for R in ImRows[:3])
    assert Meta["competitionSectionTitle"] == "Section 6 - Concept Drill" and Meta["conceptName"] == "Concept Drill (Abacus)"
    Options = db.query(CompetitionMockQuestionOption).filter_by(mock_question_id=ImRows[0].id).all()
    assert len(Options) == 4 and [O.option_value for O in Options if O.is_correct] == [ImRows[0].correct_answer]

    MmRows = db.query(CompetitionMockQuestion).filter_by(mock_exam_id=MmExam.id).order_by(CompetitionMockQuestion.question_number).all()
    assert [R.id for R in MmRows] == MmIds
    _all_follow(bf, "MM-L1", MmRows)
    assert json.loads(MmRows[2].operands_json) == ["315.75", "35.45"]
    assert MmRows[0].marks == 5 and MmRows[0].section_number == 6
    assert db.get(CompetitionMockAssignment, Waiting.id).mock_exam_id == MmExam.id

    Lines, Totals = _run(bf, SessionLocal)
    assert not Totals, Lines


def test_dry_run_saves_nothing(bf, db, SessionLocal):
    ImL2, _, _ = _levels(db)
    Exam, _ = _mock(db, ImL2, "IM-L2 Mock 2", _im_l2_rows())
    Lines, Totals = _run(bf, SessionLocal, apply=False)
    assert Totals["mocks fixed in place"] == 1
    assert any("DRY RUN" in Line for Line in Lines) and "Backfill 21 Dec 2026" in Lines[0]
    db.expire_all()
    assert json.loads(db.query(CompetitionMockQuestion).filter_by(mock_exam_id=Exam.id, question_number=1).one().operands_json) == [387, 5]


def test_finished_mock_gets_a_corrected_copy_waiting_students_move(bf, db, SessionLocal):
    _, _, MmL1 = _levels(db)
    Exam, Ids = _mock(db, MmL1, "MM-L1 Mock 2", _mm_rows())
    Finished = _assign_mock(db, Exam, _student(db, "MP-ST-F1"), status="SUBMITTED")
    Waiting = _assign_mock(db, Exam, _student(db, "MP-ST-W2"))
    Running, RunningIds = _mock(db, MmL1, "MM-L1 Mock 3", _mm_rows())
    _assign_mock(db, Running, _student(db, "MP-ST-R1"), status="IN_PROGRESS")

    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["mock copies made"] == 1 and Totals["students moved to a mock copy"] == 1, Lines
    assert Totals["mocks with attempts in progress"] == 1, Lines

    db.expire_all()
    assert db.get(CompetitionMockExam, Exam.id).status == "CLOSED"
    assert json.loads(db.get(CompetitionMockQuestion, Ids[0]).operands_json) == [50, 12]  # history kept
    assert db.get(CompetitionMockAssignment, Finished.id).mock_exam_id == Exam.id
    CopyId = db.get(CompetitionMockAssignment, Waiting.id).mock_exam_id
    Copy = db.get(CompetitionMockExam, CopyId)
    assert CopyId != Exam.id and Copy.status == "DRAFT" and Copy.title == Exam.title
    assert "2026-12-21" in json.loads(Copy.generation_config_json or "{}").get("correctedCopyNote", "")
    _all_follow(bf, "MM-L1", db.query(CompetitionMockQuestion).filter_by(mock_exam_id=CopyId).all())
    assert db.get(CompetitionMockExam, Running.id).status == "DRAFT"
    assert json.loads(db.get(CompetitionMockQuestion, RunningIds[0]).operands_json) == [50, 12]


def test_annual_competition_papers_are_never_touched(bf, db, SessionLocal):
    _, _, MmL1 = _levels(db)
    for Scope in ("ANNUAL_COMPETITION", "ANNUAL_COMPETITION_PRACTICE"):
        Exam, Ids = _mock(db, MmL1, f"Annual {Scope[-8:]}", _mm_rows(), scope=Scope)
        _run(bf, SessionLocal)
        db.expire_all()
        assert json.loads(db.get(CompetitionMockQuestion, Ids[0]).operands_json) == [50, 12]


def _assessment(db, level, title, rows, student_states, extra_meta):
    Blueprint = AssessmentBlueprint(title=title, module_id=level.module_id, level_id=level.id, total_questions=len(rows),
                                    marks_per_question=1, duration_seconds=900, status="PUBLISHED")
    db.add(Blueprint)
    db.flush()
    Version = AssessmentVersion(blueprint_id=Blueprint.id, version_number=1, status="PUBLISHED", total_questions=len(rows),
                                total_marks=20, marks_per_question=1, duration_seconds=900, is_active=True,
                                generation_mode="SECTION_WIDE_RANDOMIZED", seed="SEED-1")
    db.add(Version)
    db.flush()
    for Number, (Family, Operands, Operators, Answer) in enumerate(rows, start=1):
        Row = AssessmentQuestion(assessment_version_id=Version.id, question_number=Number, lesson_question_number=Number,
                                 operands_json=json.dumps(Operands), operators_json=json.dumps(Operators),
                                 correct_answer=str(Answer), concept_tag=Family, marks=5, seed=f"S{Number}",
                                 metadata_json=json.dumps({"concept_family": Family, "questionMarks": 5.0, **extra_meta}))
        db.add(Row)
        db.flush()
        db.add(AssessmentQuestionOption(assessment_question_id=Row.id, option_label="A", option_value=str(Answer), is_correct=True, display_order=1))
    Assignments = []
    for Index, State in enumerate(student_states):
        StudentRow = _student(db, f"MP-ST-{title[:3].upper()}{Index}")
        Assignment = AssessmentAssignment(assessment_version_id=Version.id, blueprint_id=Blueprint.id, student_id=StudentRow.id, status="ASSIGNED", is_active=True)
        db.add(Assignment)
        db.flush()
        if State:
            db.add(AssessmentAttempt(assessment_assignment_id=Assignment.id, assessment_version_id=Version.id, student_id=StudentRow.id,
                                     attempt_number=1, status=State, started_at=NOW, expires_at=NOW + timedelta(minutes=15), duration_seconds=900))
        Assignments.append(Assignment)
    db.commit()
    return Blueprint, Version, Assignments


def test_assessments_same_as_18_dec_and_sheet_questions_keep_their_lesson(bf, db, SessionLocal):
    _, ImL3, MmL1 = _levels(db)
    SheetRows = [("CONCEPT_DRILL", [6949, 101], ["From", "Less"], 6949 % 101), ("CONCEPT_DRILL", ["290.14", "6.02"], ["From", "Less"], "1.18")]
    _, Unopened, _ = _assessment(db, ImL3, "IM3 Lesson 4", SheetRows, [None],
                                 {"lesson_number": 4, "dps_number": 1, "section_question_number": 1})
    MmRows = [("SKILL_STACKER", [50, 12], ["Add", "Times"], 50 * 2 ** 11)]
    _, Shared, (Done, Wait) = _assessment(db, MmL1, "MM1 Final", MmRows, ["SUBMITTED", None], {"assessmentSectionKey": "SEC"})

    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["assessment versions fixed in place"] == 1 and Totals["assessment copies made"] == 1, Lines

    db.expire_all()
    Rows = db.query(AssessmentQuestion).filter_by(assessment_version_id=Unopened.id).order_by(AssessmentQuestion.question_number).all()
    _all_follow(bf, "IM-L3", Rows)
    for Row in Rows:
        Meta = json.loads(Row.metadata_json)
        assert Meta["workbook_shape"].startswith("L4 "), Meta["workbook_shape"]  # lesson 4's own workbook drill
        assert Meta["lesson_number"] == 4 and Row.marks == 5 and Row.question_text
    assert "." not in str(json.loads(Rows[0].operands_json)[0]) and "." in str(json.loads(Rows[1].operands_json)[0])
    assert db.get(AssessmentVersion, Shared.id).is_active is False
    CopyId = db.get(AssessmentAssignment, Wait.id).assessment_version_id
    assert CopyId != Shared.id and db.get(AssessmentAssignment, Done.id).assessment_version_id == Shared.id
    Copy = db.get(AssessmentVersion, CopyId)
    assert Copy.version_number == 2 and Copy.status == "PUBLISHED" and "CORRECTED-20261221" in Copy.seed
    _all_follow(bf, "MM-L1", db.query(AssessmentQuestion).filter_by(assessment_version_id=CopyId).all())
