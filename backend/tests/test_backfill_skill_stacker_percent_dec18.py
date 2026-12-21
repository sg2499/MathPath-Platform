"""scripts/backfill_skill_stacker_percent_dec18.py and the reward ladder of
18 Dec 2026.

Backfill (Shailesh, 18 Dec): mocks and assessments made before the release
-- nobody opened it: fixed in place; anyone finished: a corrected copy ready
to assign (waiting students move to it), the original closed / paused with
every finished result kept (23:05, option 1). Annual Competition papers are
never touched.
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

from app.models import models  # noqa: F401
import app.models  # noqa: F401  (every table on Base)
from app.models import (
    AssessmentAssignment,
    AssessmentAttempt,
    AssessmentBlueprint,
    AssessmentQuestion,
    AssessmentQuestionOption,
    AssessmentVersion,
    AuditLog,
    CompetitionMockAssignment,
    CompetitionMockAttempt,
    CompetitionMockExam,
    CompetitionMockQuestion,
    CompetitionMockQuestionOption,
    Level,
    Module,
    Notification,
    RewardItem,
    Student,
    User,
)

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "backfill_skill_stacker_percent_dec18.py"
NOW = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

SUPERSEDED_DEC21 = pytest.mark.skip(reason="Superseded 21 Dec 2026: Skill Stacker/Concept Drill now follow the workbook shapes (Shailesh); this one-off backfill already ran on live and its IM/MM Skill Stacker rule no longer matches the generators. See tests/test_backfill_workbook_skill_drill_dec21.py.")


@pytest.fixture()
def bf():
    Spec = importlib.util.spec_from_file_location("backfill_skill_stacker_percent_dec18", _SCRIPT)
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
    MmL1 = Level(module_id=Mm.id, level_code="MM-L1", level_name="Master Level 1")
    db.add_all([ImL2, MmL1])
    db.commit()
    return ImL2, MmL1


def _student(db, code, demo=False):
    UserRow = User(full_name=f"Student {code}", email=f"{code.lower()}@test.local", password_hash="x", role="STUDENT")
    db.add(UserRow)
    db.flush()
    Row = Student(user_id=UserRow.id, student_code=code, is_demo=demo)
    db.add(Row)
    db.commit()
    return Row


def _meta(Family, **Extra):
    return json.dumps({"concept_family": Family, "competitionSectionKey": "SECTION_X", "competitionSectionNumber": 6,
                       "section_number": 6, "section_title": "Section 6", **Extra})


def _mock(db, level, title, rows, scope=None):
    Exam = CompetitionMockExam(title=title, mock_code=f"CODE-{title[-6:].replace(' ', '')}", module_id=level.module_id,
                               level_id=level.id, total_questions=len(rows), duration_seconds=600, status="DRAFT",
                               competition_scope=scope)
    db.add(Exam)
    db.flush()
    Ids = []
    for Number, (Family, Operands, Operators, Answer, Meta) in enumerate(rows, start=1):
        Row = CompetitionMockQuestion(mock_exam_id=Exam.id, section_number=6, section_title="Section 6", question_number=Number,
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


def _im_l2_rows():
    return [
        ("SKILL_STACKER", [154387, 5], ["Add", "Times"], 771935, _meta("SKILL_STACKER")),
        ("SKILL_STACKER", [387, 6], ["Add", "Times"], 2322, _meta("SKILL_STACKER")),
        ("ADD_LESS", [12, 34], ["+", "+"], 46, json.dumps({"concept_family": "ADD_LESS"})),
    ]


def _mm_rows():
    return [
        ("SKILL_STACKER", [50, 12], ["Add", "Times"], 50 * 2 ** 11, _meta("SKILL_STACKER")),
        ("SKILL_STACKER", [12, 9], ["Add", "Times"], 12 * 2 ** 8, _meta("SKILL_STACKER")),
        ("PERCENTAGE_ADD_LESS", [12500, 25], ["", "×%"], 3125, _meta("PERCENTAGE_ADD_LESS", lesson_band=6, percentage_operator="×%")),
        ("PERCENTAGE_ADD_LESS", [2400, 20], ["", "-%"], 1920, _meta("PERCENTAGE_ADD_LESS", lesson_band=2, percentage_operator="-%")),
        ("BODMAS", ["562", "956 × 151", "1930 × 75%"], ["", "+", "-"], 1, _meta("BODMAS", lesson_number=22)),
    ]


def _run(bf, SessionLocal, apply=True):
    Session_ = SessionLocal()
    try:
        return bf.Run(Session_, Apply=apply)
    finally:
        Session_.close()


def _all_follow(bf, level_code, rows):
    for Row in rows:
        Meta = json.loads(Row.metadata_json or "{}")
        Family = bf.Family(getattr(Row, "concept_family", None), getattr(Row, "concept_tag", None), Meta)
        assert bf.OldReason(level_code, Family, json.loads(Row.operands_json), Row.correct_answer) is None, (Row.operands_json, Row.correct_answer)


def test_rules(bf):
    assert bf.OldReason("IM-L2", "SKILL_STACKER", [154387, 5], 771935) == "skill stacker number over 3 digits"
    assert bf.OldReason("IM-L2", "SKILL_STACKER", [387, 6], 2322) is None
    assert bf.OldReason("IM-L4", "SKILL_STACKER", [80, 15], 80 * 2 ** 14) == "skill stacker answer over 5 digits"
    assert bf.OldReason("IM-L4", "SKILL_STACKER", [45.67, 8], Decimal("45.67") * 128) == "skill stacker number over 3 digits"
    assert bf.OldReason("IM-L3", "SKILL_STACKER", [14, 10], 7168) is None
    assert bf.OldReason("MM-L1", "SKILL_STACKER", [50, 12], 50 * 2 ** 11) == "skill stacker answer over 5 digits"
    assert bf.OldReason("MM-L1", "SKILL_STACKER", [12, 9], 12 * 256) is None
    assert bf.OldReason("MM-L1", "PERCENTAGE_ADD_LESS", [12500, 20], 2500) == "percentage base over 4 digits"
    assert bf.OldReason("MM-L1", "PERCENTAGE_ADD_LESS", [2400, 25], 600) == "percent not one digit"
    assert bf.OldReason("MM-L1", "PERCENTAGE_ADD_LESS", [2400, 20], 480) is None
    assert bf.OldReason("MM-L1", "BODMAS", ["1930 × 75%"], 1) == "BODMAS percent not one digit"
    assert bf.OldReason("MM-L1", "BODMAS", ["1930 × 70%"], 1) is None
    # The mock BODMAS challenge keeps its sum in question_text.
    assert bf.OldReason("MM-L1", "BODMAS", [], 1, "6300 - 12% + 412×37 - 7992÷216 = ?") == "BODMAS percent not one digit"
    assert bf.OldReason("MM-L1", "BODMAS", [], 1, "6300 - 20% + 412×37 = ?") is None
    # IM percentage (Annual Competition only) is not this rule's business.
    assert bf.OldReason("IM-L4", "PERCENTAGE_ADD_LESS", [12500, 25], 3125) is None


@SUPERSEDED_DEC21
def test_unopened_mocks_are_fixed_in_place(bf, db, SessionLocal):
    ImL2, MmL1 = _levels(db)
    ImExam, ImIds = _mock(db, ImL2, "IM-L2 Mock 1", _im_l2_rows())
    MmExam, MmIds = _mock(db, MmL1, "MM-L1 Mock 1", _mm_rows())
    Waiting = _assign_mock(db, MmExam, _student(db, "MP-ST-W1"))

    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["mocks fixed in place"] == 2, Lines
    assert Totals["mock questions replaced"] == 4, Lines

    db.expire_all()
    ImRows = db.query(CompetitionMockQuestion).filter_by(mock_exam_id=ImExam.id).order_by(CompetitionMockQuestion.question_number).all()
    assert [R.id for R in ImRows] == ImIds
    _all_follow(bf, "IM-L2", ImRows)
    New = json.loads(ImRows[0].operands_json)
    assert 1 <= bf.Digits(New[0]) <= 3 and New[1] == 5  # same "add it 5 times" sum, small number
    assert Decimal(ImRows[0].correct_answer) == Decimal(str(New[0])) * 5
    assert json.loads(ImRows[1].operands_json) == [387, 6]  # already fine: untouched
    Meta = json.loads(ImRows[0].metadata_json)
    assert Meta["competitionSectionKey"] == "SECTION_X" and "backfill20261218" in Meta
    Options = db.query(CompetitionMockQuestionOption).filter_by(mock_question_id=ImRows[0].id).all()
    assert len(Options) == 4 and [O.option_value for O in Options if O.is_correct] == [ImRows[0].correct_answer]

    MmRows = db.query(CompetitionMockQuestion).filter_by(mock_exam_id=MmExam.id).order_by(CompetitionMockQuestion.question_number).all()
    assert [R.id for R in MmRows] == MmIds
    _all_follow(bf, "MM-L1", MmRows)
    assert json.loads(MmRows[1].operands_json) == [12, 9]
    assert json.loads(MmRows[3].operands_json) == [2400, 20]
    assert json.loads(MmRows[2].operators_json)[1] == "×%"
    assert MmRows[0].marks == 5 and MmRows[0].section_number == 6
    assert db.get(CompetitionMockAssignment, Waiting.id).mock_exam_id == MmExam.id

    # A second run finds nothing left.
    Lines, Totals = _run(bf, SessionLocal)
    assert not Totals, Lines


@SUPERSEDED_DEC21
def test_dry_run_saves_nothing(bf, db, SessionLocal):
    ImL2, _ = _levels(db)
    Exam, _ = _mock(db, ImL2, "IM-L2 Mock 2", _im_l2_rows())
    Lines, Totals = _run(bf, SessionLocal, apply=False)
    assert Totals["mocks fixed in place"] == 1
    assert any("DRY RUN" in Line for Line in Lines)
    db.expire_all()
    assert json.loads(db.query(CompetitionMockQuestion).filter_by(mock_exam_id=Exam.id, question_number=1).one().operands_json) == [154387, 5]


def test_shared_mock_gives_waiting_students_a_corrected_copy(bf, db, SessionLocal):
    _, MmL1 = _levels(db)
    Exam, Ids = _mock(db, MmL1, "MM-L1 Mock 2", _mm_rows())
    Finished = _assign_mock(db, Exam, _student(db, "MP-ST-F1"), status="SUBMITTED")
    Waiting = _assign_mock(db, Exam, _student(db, "MP-ST-W2"))

    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["mock copies made"] == 1 and Totals["students moved to a mock copy"] == 1, Lines

    db.expire_all()
    Original = db.get(CompetitionMockExam, Exam.id)
    assert Original.status == "CLOSED"
    assert json.loads(db.get(CompetitionMockQuestion, Ids[0]).operands_json) == [50, 12]  # history kept
    assert db.get(CompetitionMockAssignment, Finished.id).mock_exam_id == Exam.id
    CopyId = db.get(CompetitionMockAssignment, Waiting.id).mock_exam_id
    assert CopyId != Exam.id
    _all_follow(bf, "MM-L1", db.query(CompetitionMockQuestion).filter_by(mock_exam_id=CopyId).all())
    # Run again: the original now has only its finished student, so nothing more changes.
    Lines, Totals = _run(bf, SessionLocal)
    assert not Totals["mock copies made"] and not Totals["mock questions replaced"], Lines


@SUPERSEDED_DEC21
def test_finished_mock_gets_a_corrected_copy_and_in_progress_mock_is_left(bf, db, SessionLocal):
    ImL2, MmL1 = _levels(db)
    Done, _ = _mock(db, ImL2, "IM-L2 Mock 3", _im_l2_rows())
    _assign_mock(db, Done, _student(db, "MP-ST-F2"), status="SUBMITTED")
    Running, RunningIds = _mock(db, MmL1, "MM-L1 Mock 3", _mm_rows())
    _assign_mock(db, Running, _student(db, "MP-ST-R1"), status="IN_PROGRESS")

    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["mock copies made"] == 1 and Totals["mocks closed"] == 1 and Totals["mocks with attempts in progress"] == 1, Lines
    assert not Totals["students moved to a mock copy"]
    db.expire_all()
    assert db.get(CompetitionMockExam, Done.id).status == "CLOSED"
    Copies = db.query(CompetitionMockExam).filter(CompetitionMockExam.title == "IM-L2 Mock 3", CompetitionMockExam.id != Done.id).all()
    assert len(Copies) == 1 and Copies[0].status == "DRAFT" and Copies[0].is_active
    assert "correctedCopyOf" in json.loads(Copies[0].generation_config_json or "{}")
    _all_follow(bf, "IM-L2", db.query(CompetitionMockQuestion).filter_by(mock_exam_id=Copies[0].id).all())
    # The finished student's attempt stays on the original.
    assert db.query(CompetitionMockAttempt).filter_by(mock_exam_id=Done.id).count() == 1
    assert db.get(CompetitionMockExam, Running.id).status == "DRAFT"
    assert json.loads(db.get(CompetitionMockQuestion, RunningIds[0]).operands_json) == [50, 12]


def test_annual_competition_papers_are_never_touched(bf, db, SessionLocal):
    _, MmL1 = _levels(db)
    for Scope in ("ANNUAL_COMPETITION", "ANNUAL_COMPETITION_PRACTICE"):
        Exam, Ids = _mock(db, MmL1, f"Annual {Scope[-8:]}", _mm_rows(), scope=Scope)
        _run(bf, SessionLocal)
        db.expire_all()
        assert json.loads(db.get(CompetitionMockQuestion, Ids[2]).operands_json) == [12500, 25]
        assert db.get(CompetitionMockExam, Exam.id).status == "DRAFT"


def _assessment(db, level, title, rows, student_states):
    Blueprint = AssessmentBlueprint(title=title, module_id=level.module_id, level_id=level.id, total_questions=len(rows),
                                    marks_per_question=1, duration_seconds=900, status="PUBLISHED")
    db.add(Blueprint)
    db.flush()
    Version = AssessmentVersion(blueprint_id=Blueprint.id, version_number=1, status="PUBLISHED", total_questions=len(rows),
                                total_marks=20, marks_per_question=1, duration_seconds=900, is_active=True,
                                generation_mode="SECTION_WIDE_RANDOMIZED", seed="SEED-1")
    db.add(Version)
    db.flush()
    for Number, (Family, Operands, Operators, Answer, Meta) in enumerate(rows, start=1):
        Row = AssessmentQuestion(assessment_version_id=Version.id, question_number=Number, lesson_question_number=Number,
                                 operands_json=json.dumps(Operands), operators_json=json.dumps(Operators),
                                 correct_answer=str(Answer), concept_tag=Family, marks=5, seed=f"S{Number}",
                                 metadata_json=json.dumps({**json.loads(Meta), "questionMarks": 5.0, "assessmentSectionKey": "SEC"}))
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


@SUPERSEDED_DEC21
def test_assessments_follow_the_same_rules(bf, db, SessionLocal):
    ImL2, MmL1 = _levels(db)
    _, Unopened, _ = _assessment(db, ImL2, "IM2 Final", _im_l2_rows(), [None])
    _, Shared, (Done, Wait) = _assessment(db, MmL1, "MM1 Final", _mm_rows(), ["SUBMITTED", None])

    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["assessment versions fixed in place"] == 1 and Totals["assessment copies made"] == 1, Lines

    db.expire_all()
    Rows = db.query(AssessmentQuestion).filter_by(assessment_version_id=Unopened.id).order_by(AssessmentQuestion.question_number).all()
    _all_follow(bf, "IM-L2", Rows)
    assert json.loads(Rows[0].metadata_json)["assessmentSectionKey"] == "SEC" and Rows[0].marks == 5
    assert Rows[0].question_text
    assert db.get(AssessmentVersion, Shared.id).is_active is False
    CopyId = db.get(AssessmentAssignment, Wait.id).assessment_version_id
    assert CopyId != Shared.id and db.get(AssessmentAssignment, Done.id).assessment_version_id == Shared.id
    Copy = db.get(AssessmentVersion, CopyId)
    assert Copy.version_number == 2 and Copy.status == "PUBLISHED" and Copy.is_active
    _all_follow(bf, "MM-L1", db.query(AssessmentQuestion).filter_by(assessment_version_id=CopyId).all())


# ---------------------------------------------------------------------------
# Reward ladder (18 Dec)
# ---------------------------------------------------------------------------


def _seeded_19_oct(db):
    from app.services.reward_seed import OPENING_ITEMS, PRICES_19_OCT

    for Index, (Key, Name, Description, _) in enumerate(OPENING_ITEMS):
        Price = PRICES_19_OCT[Key]
        Tier = 1 if Price <= 2800 else 2 if Price <= 3900 else 3 if Price <= 5300 else 4
        db.add(RewardItem(seed_key=Key, name=Name, description=Description, price_coins=Price, sort_order=Index, is_active=True, tier=Tier))
    db.commit()


def test_reward_ladder_applied_once_with_a_note(db):
    from app.services.coin_rules import TierForPrice
    from app.services.reward_seed import REPRICE_DEC18_NOTE_TITLE, SeedRewardItems

    _seeded_19_oct(db)
    Changed = db.query(RewardItem).filter_by(seed_key="parker-pen").one()
    Changed.price_coins = 5000  # an admin's own price
    db.commit()
    Real, Demo = _student(db, "MP-ST-0100"), _student(db, "MP-ST-001", demo=True)
    Gone = _student(db, "MP-ST-0101")
    Gone.is_active = False
    db.commit()

    SeedRewardItems(db)
    Prices = {Row.seed_key: (Row.price_coins, Row.tier) for Row in db.query(RewardItem).all()}
    assert Prices["writing-kit"] == (3000, 1) and Prices["tic-tac-toe-3d"] == (4000, 1)
    assert Prices["gel-pen-jar"] == (4800, 2) and Prices["dual-tip-markers"] == (6000, 2)
    assert Prices["brush-pens-24"] == (7000, 3) and Prices["football"] == (8800, 3)
    assert Prices["science-kit"] == (10000, 4) and Prices["backpack"] == (12500, 4)
    assert Prices["parker-pen"] == (5000, 3)  # the admin's price is kept
    Marker = db.get(AuditLog, "reward-ladder-2026-12-18")
    assert Marker is not None and json.loads(Marker.event_data_json)["kept"] == [{"item": Changed.name, "price": 5000}]
    Notes = db.query(Notification).filter_by(type="REWARD_PRICES_CHANGED").all()
    assert sorted(N.recipient_user_id for N in Notes) == sorted([Real.user_id, Demo.user_id])
    assert Notes[0].title == REPRICE_DEC18_NOTE_TITLE and Notes[0].target_route == "/student/rewards"

    # Never again: an admin who later sets an old price keeps it, and no second note.
    Item = db.query(RewardItem).filter_by(seed_key="writing-kit").one()
    Item.price_coins = 2000
    db.commit()
    SeedRewardItems(db)
    assert db.query(RewardItem).filter_by(seed_key="writing-kit").one().price_coins == 2000
    assert db.query(Notification).filter_by(type="REWARD_PRICES_CHANGED").count() == 2

    assert [TierForPrice(Price) for Price in (3000, 4000, 4001, 6000, 6001, 8800, 8801, 12500)] == [1, 1, 2, 2, 3, 3, 4, 4]


def test_fresh_catalogue_starts_on_the_new_ladder(db):
    from app.services.reward_seed import SeedRewardItems

    SeedRewardItems(db)
    Rows = db.query(RewardItem).order_by(RewardItem.sort_order).all()
    assert [Row.price_coins for Row in Rows] == [3000, 3250, 3500, 3750, 4000, 4800, 5200, 5600, 6000, 7000, 7600, 8200, 8800, 10000, 11250, 12500]
    assert [Row.tier for Row in Rows] == [1] * 5 + [2] * 4 + [3] * 4 + [4] * 3


def test_mock_bodmas_challenge_row_is_rebuilt_by_the_mock_builder(bf, db, SessionLocal):
    _, MmL1 = _levels(db)
    Meta = json.dumps({"conceptFamily": "BODMAS", "competitionConceptKey": "BODMAS Competition Challenge",
                       "competitionBodmasProfile": "ADVANCED_MIXED_PATTERN_MAX_4_DIGIT_OPERANDS", "competitionSectionKey": "MM_BODMAS_PERCENTAGE"})
    Exam, Ids = _mock(db, MmL1, "MM-L1 Mock 4", [("BODMAS", [], [], 1, Meta)])
    db.query(CompetitionMockQuestion).filter_by(id=Ids[0]).update({"question_text": "4600×15% + 412×37 - 7992÷216 = ?", "display_type": "EXPRESSION_WORKSHEET"})
    db.commit()
    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["mock questions replaced"] == 1, Lines
    db.expire_all()
    Row = db.get(CompetitionMockQuestion, Ids[0])
    assert Row.question_text != "4600×15% + 412×37 - 7992÷216 = ?"
    assert bf.OldReason("MM-L1", "BODMAS", [], Row.correct_answer, Row.question_text) is None
    assert json.loads(Row.metadata_json)["competitionSectionKey"] == "MM_BODMAS_PERCENTAGE"


def test_assessment_sat_on_paper_is_left_alone(bf, db, SessionLocal):
    ImL2, _ = _levels(db)
    _, Version, (Assignment,) = _assessment(db, ImL2, "IM2 Paper", _im_l2_rows(), [None])
    Assignment.sitting_mode = "PAPER"
    db.commit()
    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["versions left for paper sittings"] == 1 and not Totals["assessment versions fixed in place"], Lines
    db.expire_all()
    First = db.query(AssessmentQuestion).filter_by(assessment_version_id=Version.id, question_number=1).one()
    assert json.loads(First.operands_json) == [154387, 5]


@SUPERSEDED_DEC21
def test_finished_assessment_gets_a_corrected_version_ready_to_assign(bf, db, SessionLocal):
    ImL2, _ = _levels(db)
    _, Version, (Done,) = _assessment(db, ImL2, "IM2 Done", _im_l2_rows(), ["SUBMITTED"])
    Lines, Totals = _run(bf, SessionLocal)
    assert Totals["assessment copies made"] == 1 and Totals["assessment versions paused"] == 1, Lines
    db.expire_all()
    assert db.get(AssessmentVersion, Version.id).is_active is False
    assert db.get(AssessmentAssignment, Done.id).assessment_version_id == Version.id
    New = db.query(AssessmentVersion).filter(AssessmentVersion.blueprint_id == Version.blueprint_id, AssessmentVersion.id != Version.id).one()
    assert New.status == "PUBLISHED" and New.is_active and New.version_number == 2
    _all_follow(bf, "IM-L2", db.query(AssessmentQuestion).filter_by(assessment_version_id=New.id).all())
    Lines, Totals = _run(bf, SessionLocal)
    assert not Totals["assessment copies made"], Lines
