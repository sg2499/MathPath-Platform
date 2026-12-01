"""YLM-L1 and PM-L1 mock exams: 5 technique sections (2026-12-01).

The centre admin asked (via Shailesh) for these mock sections at YLM and
PM-1: Direct Addition & Subtraction; Addition using complements of 5;
Subtraction using complements of 5; Addition using complements of 10;
Subtraction using complements of 10. Decisions:
  - mock exams only: section-wise assessments keep their 3 sections;
  - the Mock Studio stays fully flexible (questions per section, marks per
    question, sections left out, Total Marks 10-100);
  - YLM's mixed revision Lessons 7, 12 and 13 are left out of the pools,
    without any section running short.
"""
from __future__ import annotations

import types

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import models
from app.models.models import CompetitionMockQuestion, Level, Module, User
from app.question_engine.pm import validators as pm_validators
from app.question_engine.ylm import validators as ylm_validators
from app.seed.seed_preparatory_module import seed as seed_pm
from app.seed.seed_ylm_phase1 import seed as seed_ylm
from app.services import assessment_blueprint_service as bp_service
from app.services.competition_mock_generation_service import CompetitionMockSectionPlan, GenerateCompetitionMockDraft
from app.services.pm_competition_mock_generation_service import (
    PM_ASSESSMENT_LEVEL_REGISTRY,
    PM_COMPETITION_LEVEL_REGISTRY,
    CollectPmCompetitionSectionLockedQuestions,
)
from app.services.ylm_competition_mock_generation_service import (
    YLM_ASSESSMENT_LEVEL_REGISTRY,
    YLM_COMPETITION_LEVEL_REGISTRY,
    CollectYlmCompetitionSectionLockedQuestions,
)

TITLES = [
    "Section 1 - Direct Addition & Subtraction",
    "Section 2 - Addition Using Complements of 5",
    "Section 3 - Subtraction Using Complements of 5",
    "Section 4 - Addition Using Complements of 10",
    "Section 5 - Subtraction Using Complements of 10",
]
# The one complement technique each section is about (None = direct only).
TECHNIQUE_BY_NUMBER = {1: None, 2: "COMP5_ADD", 3: "COMP5_SUB", 4: "COMP10_ADD", 5: "COMP10_SUB"}
COMPLEMENTS = {"COMP5_ADD", "COMP5_SUB", "COMP10_ADD", "COMP10_SUB"}

LEVELS = {
    "YLM-L1": (YLM_COMPETITION_LEVEL_REGISTRY, YLM_ASSESSMENT_LEVEL_REGISTRY, CollectYlmCompetitionSectionLockedQuestions, ylm_validators.classify_step),
    "PM-L1": (PM_COMPETITION_LEVEL_REGISTRY, PM_ASSESSMENT_LEVEL_REGISTRY, CollectPmCompetitionSectionLockedQuestions, pm_validators.classify_step),
}


def _techniques(classify, operands: list[int]) -> set[str]:
    current, tags = operands[0], set()
    for operand in operands[1:]:
        valid, moves = classify(current, operand)
        assert valid, f"invalid bead move in {operands}"
        tags |= moves
        current += operand
    return tags - {"ZERO"}


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    models.Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()
    try:
        yield session
    finally:
        session.close()


def _admin(db):
    admin = db.query(User).filter(User.role.in_(["ADMIN", "SUPER_ADMIN"])).first()
    if admin is None:
        admin = User(full_name="Admin", role="SUPER_ADMIN", email="admin@test.local", password_hash="x")
        db.add(admin)
        db.flush()
    return admin


@pytest.fixture(params=["YLM-L1", "PM-L1"])
def level(request, db):
    code = request.param
    (seed_ylm if code == "YLM-L1" else seed_pm)(db)
    db.commit()
    return db.query(Level).filter(Level.level_code == code).first(), _admin(db)


# --- the sections ----------------------------------------------------------

@pytest.mark.parametrize("code", LEVELS)
def test_mock_sections_are_the_five_the_admin_asked_for(code):
    mock_registry = LEVELS[code][0][code]
    assert [row["title"] for row in mock_registry["sectionDefinitions"]] == TITLES
    assert [row["number"] for row in mock_registry["sectionDefinitions"]] == [1, 2, 3, 4, 5]
    assert all(mock_registry["sectionConceptPools"][row["key"]] for row in mock_registry["sectionDefinitions"])


@pytest.mark.parametrize("code", LEVELS)
def test_assessments_keep_their_three_sections(code):
    assessment_registry = LEVELS[code][1][code]
    assert [row["title"] for row in assessment_registry["sectionDefinitions"]] == [
        "Section 1 - Addition", "Section 2 - Subtraction", "Section 3 - Add/Less",
    ]
    prefix = "YLM" if code == "YLM-L1" else "PM"
    assert list(assessment_registry["sectionConceptPools"]) == [f"{prefix}_ADDITION", f"{prefix}_SUBTRACTION", f"{prefix}_ADD_LESS"]


@pytest.mark.parametrize("code", LEVELS)
def test_assessment_services_read_the_assessment_registry(code):
    module_code = "YLM" if code == "YLM-L1" else "PM"
    level = types.SimpleNamespace(level_code=code)
    config = bp_service.level_section_registry_config(module_code, level)
    assert [row["title"] for row in config["sectionDefinitions"]] == ["Section 1 - Addition", "Section 2 - Subtraction", "Section 3 - Add/Less"]


def test_other_pm_levels_are_unchanged_for_assessments():
    for code in ("PM-L2", "PM-L3", "PM-L4"):
        assert PM_ASSESSMENT_LEVEL_REGISTRY[code] is PM_COMPETITION_LEVEL_REGISTRY[code]


def test_ylm_sections_draw_from_the_right_lessons_and_skip_mixed_revisions():
    pools = YLM_COMPETITION_LEVEL_REGISTRY["YLM-L1"]["sectionConceptPools"]
    lessons = {
        key: sorted(int(spec["title"].split(":")[0].split()[1]) for spec in pool if not spec["title"].startswith("Lesson 32 Revision Pool"))
        for key, pool in pools.items()
    }
    assert lessons == {
        "YLM_DIRECT": [1, 2],
        "YLM_COMP5_ADDITION": [3, 4, 5, 6],
        "YLM_COMP5_SUBTRACTION": [8, 9, 10, 11],
        "YLM_COMP10_ADDITION": list(range(14, 23)),
        "YLM_COMP10_SUBTRACTION": list(range(23, 32)),
    }
    for key, pool in pools.items():
        revision = [spec for spec in pool if spec["title"].startswith("Lesson 32 Revision Pool")]
        assert len(revision) == 1, key
        if key != "YLM_DIRECT":
            assert revision[0]["requiredMovementTypes"] == [revision[0]["generationTemplate"]]


# --- every question is the section's technique --------------------------------

@pytest.mark.parametrize("code", LEVELS)
def test_every_question_uses_exactly_its_sections_technique(code):
    _mock, _assessment, collect, classify = LEVELS[code]
    for _ in range(3):
        questions, coverage = collect(types.SimpleNamespace(level_code=code), 100)
        assert {row["sectionTitle"]: row["selectedQuestionCount"] for row in coverage["sections"]} == {title: 20 for title in TITLES}
        for question in questions:
            number = question["metadata"]["competitionSectionNumber"]
            assert sum(question["operands"]) == question["correct_answer"]
            used = _techniques(classify, question["operands"])
            technique = TECHNIQUE_BY_NUMBER[number]
            if technique is None:
                assert used == {"DIRECT"}, (number, question["operands"], used)
            else:
                assert technique in used, (number, question["operands"], used)
                assert not (used & COMPLEMENTS) - {technique}, (number, question["operands"], used)


@pytest.mark.parametrize("code", LEVELS)
@pytest.mark.parametrize("section_number", [1, 2, 3, 4, 5])
def test_any_one_section_can_fill_a_whole_100_question_mock(code, section_number):
    """The admin may put every question in one section: none may run short."""
    mock_registry, _assessment, collect, _classify = LEVELS[code]
    key = mock_registry[code]["sectionDefinitions"][section_number - 1]["key"]
    questions, _coverage = collect(types.SimpleNamespace(level_code=code), 100, {key: 100})
    assert len(questions) == 100
    assert len({tuple(q["operands"]) for q in questions}) == 100


# --- the Mock Studio stays flexible -------------------------------------------

def test_studio_starts_with_five_even_one_mark_sections(db, level):
    record, _admin_user = level
    plan = CompetitionMockSectionPlan(db, LevelId=record.id, TotalQuestions=100, TotalMarks=100)
    assert [(s["sectionTitle"], s["questionCount"], s["defaultMarksPerQuestion"], s["included"]) for s in plan["sections"]] == [
        (title, 20, 1, True) for title in TITLES
    ]
    plan_60 = CompetitionMockSectionPlan(db, LevelId=record.id, TotalQuestions=60, TotalMarks=60)
    assert [s["questionCount"] for s in plan_60["sections"]] == [12] * 5


def test_admin_sets_questions_and_marks_per_section(db, level):
    record, admin = level
    plan = CompetitionMockSectionPlan(db, LevelId=record.id, TotalQuestions=100, TotalMarks=100)
    keys = [s["sectionKey"] for s in plan["sections"]]
    # Direct 10 x 1, comp-5 addition 10 x 2, comp-5 subtraction left out,
    # comp-10 addition 10 x 3, comp-10 subtraction 10 x 4 = 100 marks.
    table = [
        {"sectionKey": keys[0], "questionCount": 10, "marksPerQuestion": 1},
        {"sectionKey": keys[1], "questionCount": 10, "marksPerQuestion": 2},
        {"sectionKey": keys[2], "questionCount": 0, "marksPerQuestion": 1},
        {"sectionKey": keys[3], "questionCount": 10, "marksPerQuestion": 3},
        {"sectionKey": keys[4], "questionCount": 10, "marksPerQuestion": 4},
    ]
    exam = GenerateCompetitionMockDraft(db, LevelId=record.id, CreatedBy=admin, TotalMarks=100, SectionPlan=table, Title="Flexible")
    assert exam["totalQuestions"] == 40 and exam["totalMarks"] == 100
    rows = db.query(CompetitionMockQuestion).filter(CompetitionMockQuestion.mock_exam_id == exam["mockExamId"]).order_by(CompetitionMockQuestion.question_number).all()
    by_section: dict[int, tuple[str, set, int]] = {}
    for row in rows:
        title, marks, count = by_section.get(row.section_number, (row.section_title, set(), 0))
        marks.add(row.marks)
        by_section[row.section_number] = (title, marks, count + 1)
    # The left-out section disappears and the rest are numbered 1-4 with no gap.
    assert by_section == {
        1: ("Section 1 - Direct Addition & Subtraction", {1}, 10),
        2: ("Section 2 - Addition Using Complements of 5", {2}, 10),
        3: ("Section 3 - Addition Using Complements of 10", {3}, 10),
        4: ("Section 4 - Subtraction Using Complements of 10", {4}, 10),
    }
    assert sum(row.marks for row in rows) == 100
