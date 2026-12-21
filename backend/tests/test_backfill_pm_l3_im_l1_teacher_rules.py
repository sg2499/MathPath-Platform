"""scripts/backfill_pm_l3_im_l1_teacher_rules.py (2026-12-02) and the CLOSED
mock status it uses.

Shailesh's decisions for mocks and assessments made before #659:
  1. nobody has opened the paper -> its old questions are fixed in place;
  2. some students finished, others are waiting -> the waiting students move
     to a corrected copy, the finished ones keep the original;
  3. everyone finished -> the mock is CLOSED / the assessment version paused,
     so it can't be assigned again, with nothing a student did changed.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from fastapi import HTTPException
from app.models import models
from app.models.models import (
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
from app.services.competition_mock_assignment_service import _ValidatedMockExams
from app.services.competition_mock_generation_service import ListCompetitionMockDrafts

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "backfill_pm_l3_im_l1_teacher_rules.py"
NOW = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)

SUPERSEDED_DEC21 = pytest.mark.skip(reason="Superseded 21 Dec 2026: Skill Stacker/Concept Drill now follow the workbook shapes (Shailesh); this one-off backfill already ran on live and its IM/MM Skill Stacker rule no longer matches the generators. See tests/test_backfill_workbook_skill_drill_dec21.py.")


@pytest.fixture()
def bf():
    Spec = importlib.util.spec_from_file_location("backfill_pm_l3_im_l1_teacher_rules", _SCRIPT)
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


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------


def _levels(db):
    Im = Module(module_code="IM", module_name="Intermediate Module")
    Pm = Module(module_code="PM", module_name="Preparatory Module")
    db.add_all([Im, Pm])
    db.flush()
    ImL1 = Level(module_id=Im.id, level_code="IM-L1", level_name="Intermediate Level 1")
    PmL3 = Level(module_id=Pm.id, level_code="PM-L3", level_name="Preparatory Level 3")
    db.add_all([ImL1, PmL3])
    db.commit()
    return ImL1, PmL3


def _student(db, code):
    UserRow = User(full_name=f"Student {code}", email=f"{code.lower()}@test.local", password_hash="x", role="STUDENT")
    db.add(UserRow)
    db.flush()
    Row = Student(user_id=UserRow.id, student_code=code)
    db.add(Row)
    db.commit()
    return Row


def _ss_meta(**extra):
    return json.dumps({"concept_family": "SKILL_STACKER", "competitionSectionKey": "IM_L1_SKILL_DRILL",
                       "competitionSectionNumber": 6, "competitionSectionTitle": "Section 6 - Skill Stacker and Concept Drill",
                       "section_number": 6, "section_title": "Section 6 - Skill Stacker and Concept Drill", **extra})


def _mock(db, level, title, rows):
    Exam = CompetitionMockExam(title=title, mock_code=f"CODE-{title[-6:].replace(' ', '')}", module_id=level.module_id,
                               level_id=level.id, total_questions=len(rows), duration_seconds=600, status="DRAFT")
    db.add(Exam)
    db.flush()
    Ids = []
    for Number, (Section, SectionTitle, Family, Operands, Answer, Meta) in enumerate(rows, start=1):
        Row = CompetitionMockQuestion(mock_exam_id=Exam.id, section_number=Section, section_title=SectionTitle,
                                      question_number=Number, operands_json=json.dumps(Operands), operators_json=json.dumps(["Add", "Times"]),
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


def _im_mock_rows():
    return [
        (6, "Section 6 - Skill Stacker and Concept Drill", "SKILL_STACKER", [9000, 6], 54000, _ss_meta()),
        (6, "Section 6 - Skill Stacker and Concept Drill", "SKILL_STACKER", [125, 7], 875, _ss_meta()),
        (1, "Section 1 - Add/Less (Abacus)", "ADD_LESS", [12, 34], 46, json.dumps({"concept_family": "ADD_LESS"})),
    ]


def _assessment(db, level, title, student_states):
    """One published version with an old Skill Stacker question, a rule-
    following one and an Add/Less one; one assignment per entry of
    student_states (None = not started, else the attempt's status)."""
    Blueprint = AssessmentBlueprint(title=title, module_id=level.module_id, level_id=level.id, total_questions=3,
                                    marks_per_question=1, duration_seconds=900, status="PUBLISHED")
    db.add(Blueprint)
    db.flush()
    Version = AssessmentVersion(blueprint_id=Blueprint.id, version_number=1, status="PUBLISHED", total_questions=3,
                                total_marks=11, marks_per_question=1, duration_seconds=900, is_active=True,
                                generation_mode="SECTION_WIDE_RANDOMIZED", seed="SEED-1")
    db.add(Version)
    db.flush()
    Meta = {"concept_family": "SKILL_STACKER", "questionMarks": 5.0, "marksMode": "CONCEPT_WEIGHTED",
            "assessmentSectionKey": "IM_L1_SKILL_DRILL", "assessmentSectionNumber": 6,
            "assessmentSectionTitle": "Section 6 - Skill Stacker and Concept Drill"}
    for Number, (Tag, Operands, Answer) in enumerate([("SKILL_STACKER", [41000, 5], 205000), ("SKILL_STACKER", [99, 10], 990), ("ADD_LESS", [5, 6], 11)], start=1):
        Row = AssessmentQuestion(assessment_version_id=Version.id, question_number=Number, lesson_question_number=Number,
                                 operands_json=json.dumps(Operands), operators_json=json.dumps(["Add", "Times"]),
                                 correct_answer=str(Answer), concept_tag=Tag, marks=5 if Tag == "SKILL_STACKER" else 1,
                                 seed=f"S{Number}", metadata_json=json.dumps(Meta if Tag == "SKILL_STACKER" else {"concept_family": Tag}))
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


def _apply(bf, SessionLocal, apply=True):
    Session_ = SessionLocal()
    try:
        return bf.Run(Session_, Apply=apply)
    finally:
        Session_.close()


def _ss_rows_follow_rule(bf, rows):
    Checked = [R for R in rows if "SKILL_STACKER" in f"{R.metadata_json} {getattr(R, 'concept_tag', '')}"]
    assert Checked
    return all(bf.SkillStackerFollowsRule(json.loads(R.operands_json), R.correct_answer) for R in Checked)


# ---------------------------------------------------------------------------
# The rule
# ---------------------------------------------------------------------------


def test_skill_stacker_rule(bf):
    assert bf.SkillStackerFollowsRule([10, 5], 50)
    assert bf.SkillStackerFollowsRule([999, 10], 9990)
    assert not bf.SkillStackerFollowsRule([9, 5])
    assert not bf.SkillStackerFollowsRule([1000, 5])
    assert not bf.SkillStackerFollowsRule([125, 4])
    assert not bf.SkillStackerFollowsRule([125, 11])
    assert not bf.SkillStackerFollowsRule([12.5, 6])
    assert not bf.SkillStackerFollowsRule([125, 6], 751)
    assert bf.OldQuestionKind("PM-L3", '{"concept_family": "PM_L3_DIVISION"}', "[]") == "DIVISION"
    # BODMAS rows carry the section key PM_L3_DIVISION_BODMAS -- not division.
    assert bf.OldQuestionKind("PM-L3", '{"competitionSectionKey": "PM_L3_DIVISION_BODMAS", "concept_family": "BODMAS"}', "[]") is None
    assert bf.OldQuestionKind("IM-L1", "SKILL_STACKER", "[42000, 6]") == "SKILL_STACKER"
    assert bf.OldQuestionKind("IM-L1", "SKILL_STACKER", "[420, 6]") is None


# ---------------------------------------------------------------------------
# Mocks
# ---------------------------------------------------------------------------


@SUPERSEDED_DEC21
def test_unopened_mock_is_fixed_in_place(bf, db, SessionLocal):
    ImL1, _ = _levels(db)
    Exam, Ids = _mock(db, ImL1, "IM-L1 Unopened", _im_mock_rows())
    Waiting = _assign_mock(db, Exam, _student(db, "MP-ST-W1"))

    Lines, Totals = _apply(bf, SessionLocal)
    assert Totals["mocks fixed in place"] == 1, Lines

    db.expire_all()
    Rows = db.query(CompetitionMockQuestion).filter_by(mock_exam_id=Exam.id).order_by(CompetitionMockQuestion.question_number).all()
    assert [R.id for R in Rows] == Ids  # same rows, same order
    assert _ss_rows_follow_rule(bf, Rows)
    Replaced = Rows[0]
    assert json.loads(Replaced.operands_json) != [9000, 6]
    assert Replaced.section_number == 6 and Replaced.marks == 5
    assert json.loads(Replaced.metadata_json)["competitionSectionKey"] == "IM_L1_SKILL_DRILL"
    Options = db.query(CompetitionMockQuestionOption).filter_by(mock_question_id=Replaced.id).all()
    assert [O.option_value for O in Options if O.is_correct] == [Replaced.correct_answer]
    assert json.loads(Rows[1].operands_json) == [125, 7]  # already fine: untouched
    assert json.loads(Rows[2].operands_json) == [12, 34]
    assert db.get(CompetitionMockAssignment, Waiting.id).mock_exam_id == Exam.id
    assert db.get(CompetitionMockExam, Exam.id).status == "DRAFT"


@SUPERSEDED_DEC21
def test_shared_mock_gives_waiting_student_a_corrected_copy(bf, db, SessionLocal):
    ImL1, _ = _levels(db)
    Exam, Ids = _mock(db, ImL1, "Intermediate Level 1 Mock 3", _im_mock_rows())
    Finished = _assign_mock(db, Exam, _student(db, "MP-ST-F1"), status="AUTO_SUBMITTED")
    Waiting = _assign_mock(db, Exam, _student(db, "MP-ST-W2"))

    Lines, Totals = _apply(bf, SessionLocal)
    assert Totals["mock copies made"] == 1 and Totals["students moved to a mock copy"] == 1, Lines

    db.expire_all()
    Original = db.get(CompetitionMockExam, Exam.id)
    assert Original.status == "CLOSED"
    assert db.get(CompetitionMockAssignment, Finished.id).mock_exam_id == Exam.id
    OriginalRows = db.query(CompetitionMockQuestion).filter_by(mock_exam_id=Exam.id).order_by(CompetitionMockQuestion.question_number).all()
    assert json.loads(OriginalRows[0].operands_json) == [9000, 6]  # the finished student's paper is untouched

    CopyId = db.get(CompetitionMockAssignment, Waiting.id).mock_exam_id
    assert CopyId != Exam.id
    Copy = db.get(CompetitionMockExam, CopyId)
    assert Copy.title == Exam.title and Copy.mock_code != Exam.mock_code and Copy.status == "DRAFT" and Copy.is_active
    CopyRows = db.query(CompetitionMockQuestion).filter_by(mock_exam_id=Copy.id).order_by(CompetitionMockQuestion.question_number).all()
    assert len(CopyRows) == len(OriginalRows)
    assert _ss_rows_follow_rule(bf, CopyRows)
    assert [R.section_title for R in CopyRows] == [R.section_title for R in OriginalRows]
    assert json.loads(CopyRows[2].operands_json) == [12, 34]
    assert all(db.query(CompetitionMockQuestionOption).filter_by(mock_question_id=R.id).count() >= 1 for R in CopyRows)


def test_finished_mock_is_closed_untouched(bf, db, SessionLocal):
    _, PmL3 = _levels(db)
    Division = json.dumps({"concept_family": "PM_L3_DIVISION", "competitionSectionKey": "PM_L3_DIVISION_BODMAS"})
    Exam, Ids = _mock(db, PmL3, "PM-L3-MOCK", [(4, "Section 4 - Division & BODMAS", "PM_L3_DIVISION", [846, 2], 423, Division)])
    _assign_mock(db, Exam, _student(db, "MP-ST-F3"), status="SUBMITTED")

    Lines, Totals = _apply(bf, SessionLocal)
    assert Totals["mocks closed"] == 1, Lines
    db.expire_all()
    assert db.get(CompetitionMockExam, Exam.id).status == "CLOSED"
    Row = db.get(CompetitionMockQuestion, Ids[0])
    assert Row.section_title == "Section 4 - Division & BODMAS" and Row.concept_family == "PM_L3_DIVISION"


def test_unopened_pm_l3_mock_loses_division(bf, db, SessionLocal):
    _, PmL3 = _levels(db)
    Division = json.dumps({"concept_family": "PM_L3_DIVISION", "competitionSectionKey": "PM_L3_DIVISION_BODMAS",
                           "competitionSectionNumber": 4, "competitionSectionTitle": "Section 4 - Division & BODMAS"})
    Bodmas = json.dumps({"concept_family": "BODMAS", "competitionSectionKey": "PM_L3_DIVISION_BODMAS",
                         "competitionSectionNumber": 4, "competitionSectionTitle": "Section 4 - Division & BODMAS"})
    Exam, Ids = _mock(db, PmL3, "Annual Competition -- PM-L3 Official Paper", [
        (4, "Section 4 - Division & BODMAS", "PM_L3_DIVISION", [846, 2], 423, Division),
        (4, "Section 4 - Division & BODMAS", "BODMAS", [], 7, Bodmas),
    ])
    Exam.syllabus_coverage_json = json.dumps({"sections": [{"sectionTitle": "Section 4 - Division & BODMAS", "concepts": [
        {"conceptName": "3D ÷ 1D Division", "selectedQuestionCount": 1, "availableQuestionCount": 1},
        {"conceptName": "BODMAS", "selectedQuestionCount": 1, "availableQuestionCount": 1}]}]})
    db.commit()

    Lines, Totals = _apply(bf, SessionLocal)
    assert Totals["mocks fixed in place"] == 1, Lines
    db.expire_all()
    Rows = [db.get(CompetitionMockQuestion, Id) for Id in Ids]
    assert all(R.section_title == "Section 4 - BODMAS" for R in Rows)
    assert Rows[0].concept_family == "BODMAS"
    assert "PM_L3_DIVISION\"" not in Rows[0].metadata_json and "÷" not in (Rows[0].question_text or "")
    assert json.loads(Rows[0].metadata_json)["competitionSectionTitle"] == "Section 4 - BODMAS"
    Coverage = json.loads(db.get(CompetitionMockExam, Exam.id).syllabus_coverage_json)["sections"][0]
    assert Coverage["sectionTitle"] == "Section 4 - BODMAS"
    assert Coverage["concepts"] == [{"conceptName": "BODMAS", "selectedQuestionCount": 2, "availableQuestionCount": 2}]


def test_mock_with_attempt_in_progress_is_left_alone(bf, db, SessionLocal):
    ImL1, _ = _levels(db)
    Exam, Ids = _mock(db, ImL1, "IM-L1 Busy", _im_mock_rows())
    _assign_mock(db, Exam, _student(db, "MP-ST-B1"), status="IN_PROGRESS")
    Lines, Totals = _apply(bf, SessionLocal)
    assert Totals["mocks with attempts in progress"] == 1, Lines
    db.expire_all()
    assert db.get(CompetitionMockExam, Exam.id).status == "DRAFT"
    assert json.loads(db.get(CompetitionMockQuestion, Ids[0]).operands_json) == [9000, 6]


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------


@SUPERSEDED_DEC21
def test_unopened_assessment_is_fixed_in_place(bf, db, SessionLocal):
    ImL1, _ = _levels(db)
    _, Version, (Waiting,) = _assessment(db, ImL1, "IM-L1 Final Assessment set 1", [None])
    Lines, Totals = _apply(bf, SessionLocal)
    assert Totals["assessment versions fixed in place"] == 1, Lines
    db.expire_all()
    Rows = db.query(AssessmentQuestion).filter_by(assessment_version_id=Version.id).order_by(AssessmentQuestion.question_number).all()
    assert _ss_rows_follow_rule(bf, Rows)
    Meta = json.loads(Rows[0].metadata_json)
    assert Meta["assessmentSectionKey"] == "IM_L1_SKILL_DRILL" and Meta["questionMarks"] == 5.0
    assert Rows[0].marks == 5 and Rows[0].concept_tag == "SKILL_STACKER"
    assert json.loads(Rows[1].operands_json) == [99, 10]
    assert db.get(AssessmentVersion, Version.id).is_active
    assert db.get(AssessmentAssignment, Waiting.id).assessment_version_id == Version.id


@SUPERSEDED_DEC21
def test_shared_assessment_gives_waiting_student_a_corrected_version(bf, db, SessionLocal):
    ImL1, _ = _levels(db)
    Blueprint, Version, (Done, Retry, Waiting) = _assessment(db, ImL1, "IM 1 set 2", ["CLEARED", "NEEDS_RE_ATTEMPT", None])
    Lines, Totals = _apply(bf, SessionLocal)
    assert Totals["assessment copies made"] == 1 and Totals["students moved to an assessment copy"] == 1, Lines
    db.expire_all()
    assert db.get(AssessmentVersion, Version.id).is_active is False  # paused, still PUBLISHED
    assert db.get(AssessmentVersion, Version.id).status == "PUBLISHED"
    assert db.get(AssessmentAssignment, Done.id).assessment_version_id == Version.id
    assert db.get(AssessmentAssignment, Retry.id).assessment_version_id == Version.id
    CopyId = db.get(AssessmentAssignment, Waiting.id).assessment_version_id
    Copy = db.get(AssessmentVersion, CopyId)
    assert Copy.version_number == 2 and Copy.status == "PUBLISHED" and Copy.is_active and Copy.blueprint_id == Blueprint.id
    Rows = db.query(AssessmentQuestion).filter_by(assessment_version_id=Copy.id).order_by(AssessmentQuestion.question_number).all()
    assert len(Rows) == 3 and _ss_rows_follow_rule(bf, Rows)
    OriginalFirst = db.query(AssessmentQuestion).filter_by(assessment_version_id=Version.id, question_number=1).one()
    assert json.loads(OriginalFirst.operands_json) == [41000, 5]


def test_finished_assessment_is_paused(bf, db, SessionLocal):
    ImL1, _ = _levels(db)
    _, Version, _ = _assessment(db, ImL1, "IM- 1 Final Assessment", ["NEEDS_RE_ATTEMPT"])
    Lines, Totals = _apply(bf, SessionLocal)
    assert Totals["assessment versions paused"] == 1, Lines
    db.expire_all()
    assert db.get(AssessmentVersion, Version.id).is_active is False
    First = db.query(AssessmentQuestion).filter_by(assessment_version_id=Version.id, question_number=1).one()
    assert json.loads(First.operands_json) == [41000, 5]


# ---------------------------------------------------------------------------
# Dry run, re-run, and the CLOSED status itself
# ---------------------------------------------------------------------------


@SUPERSEDED_DEC21
def test_dry_run_writes_nothing_and_second_run_has_nothing_to_do(bf, db, SessionLocal):
    ImL1, PmL3 = _levels(db)
    Exam, Ids = _mock(db, ImL1, "Intermediate Level 1 Mock 3", _im_mock_rows())
    _assign_mock(db, Exam, _student(db, "MP-ST-F9"), status="SUBMITTED")
    Waiting = _assign_mock(db, Exam, _student(db, "MP-ST-W9"))
    _, Version, _ = _assessment(db, ImL1, "IM 1 set 2", ["CLEARED", None])
    MockCount = db.query(CompetitionMockExam).count()

    Lines, Totals = _apply(bf, SessionLocal, apply=False)
    assert Totals["mock copies made"] == 1 and Totals["assessment copies made"] == 1, Lines
    db.expire_all()
    assert db.query(CompetitionMockExam).count() == MockCount
    assert db.query(AssessmentVersion).count() == 1
    assert db.get(CompetitionMockExam, Exam.id).status == "DRAFT"
    assert db.get(CompetitionMockAssignment, Waiting.id).mock_exam_id == Exam.id
    assert json.loads(db.get(CompetitionMockQuestion, Ids[0]).operands_json) == [9000, 6]

    _apply(bf, SessionLocal)
    Lines, Totals = _apply(bf, SessionLocal)
    assert not ({"mock copies made", "mocks fixed in place", "mocks closed", "assessment copies made",
                 "assessment versions fixed in place", "assessment versions paused", "failures"} & set(Totals)), Lines


def test_closed_mock_cannot_be_assigned_but_still_lists(db):
    ImL1, _ = _levels(db)
    Exam, _ = _mock(db, ImL1, "Closed Mock", _im_mock_rows())
    _assign_mock(db, Exam, _student(db, "MP-ST-C1"), status="SUBMITTED")
    Exam.status = "CLOSED"
    db.commit()
    with pytest.raises(HTTPException) as Raised:
        _ValidatedMockExams(db, [Exam.id])
    assert Raised.value.detail["code"] == "COMPETITION_MOCK_CLOSED"
    Listed = {Row["mockExamId"]: Row for Row in ListCompetitionMockDrafts(db, LevelId=ImL1.id)}
    assert Listed[Exam.id]["status"] == "CLOSED"  # not shown as ASSIGNED, not hidden
