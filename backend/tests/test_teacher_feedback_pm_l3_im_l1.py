"""Teachers' feedback, 1 Dec 2026 (via Shailesh), applied to Learning Path
Studio, assessments and mock exams alike:

1. "PM Level 3 - Remove division sums from lesson 10". Lesson 10 DPS 3's
   "3D ÷ 1D (Abacus)" block becomes 10 abacus multiplication questions (the
   sheet keeps 20), and the PM-L3 mock Section 4 is BODMAS only, as the
   assessment one already was. The Concept Drill FROM/LESS question stays.
2. "IM1 - skill stacker visual sums should have max 3 digits, add 5 to 10
   times max". Superseded 21 Dec 2026 (Shailesh: follow the workbooks; see
   tests/test_workbook_skill_drill_dec21.py).
"""
from __future__ import annotations

import json
import types
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import models
from app.models.models import DPS, DPSSection, Lesson, Level
from app.seed.preparatory_module_l3_config import DIVIDE, PM_L3_LESSONS, MULTIPLY, CONCEPT_DRILL_DIVIDE
from app.seed.seed_preparatory_module_l3 import seed as seed_pm_l3
from app.services.assessment_engine_service import SectionWiseLevelConfig
from app.services.generation_service import generate_pm_l3_preview
from app.services.pm_competition_mock_generation_service import (
    PM_COMPETITION_LEVEL_REGISTRY,
    CollectPmL3CompetitionSectionLockedQuestions,
)


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    models.Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()
    try:
        yield session
    finally:
        session.close()


def _dps(db, level_code: str, lesson_number: int, dps_number: int) -> DPS:
    level = db.query(Level).filter(Level.level_code == level_code).one()
    lesson = db.query(Lesson).filter(Lesson.level_id == level.id, Lesson.lesson_number == lesson_number).one()
    return db.query(DPS).filter(DPS.lesson_id == lesson.id, DPS.dps_number == dps_number).one()


# --- 1. PM-L3: no division sums ------------------------------------------------

def test_no_pm_l3_sheet_has_a_division_block():
    for lesson_number, sheets in PM_L3_LESSONS.items():
        for dps_number, rule in sheets.items():
            assert DIVIDE not in {block.kind for block in rule.blocks}, (lesson_number, dps_number)
            assert "÷" not in rule.dps_title, (lesson_number, dps_number)


def test_lesson_10_dps_3_is_twenty_multiplication_questions():
    rule = PM_L3_LESSONS[10][3]
    assert rule.dps_title == "2D X 1D (Abacus/Visual)"
    assert [(b.kind, b.title, b.practice_mode, b.question_count) for b in rule.blocks] == [
        (MULTIPLY, "2D X 1D (Abacus)", "ABACUS", 10),
        (MULTIPLY, "2D X 1D (Visual)", "VISUAL", 10),
    ]
    # Same ranges as the Visual half the sheet already had.
    abacus, visual = rule.blocks
    assert (abacus.number_min, abacus.number_max, abacus.multiplier_min, abacus.multiplier_max) == (visual.number_min, visual.number_max, visual.multiplier_min, visual.multiplier_max)


def test_lesson_10_concept_drill_from_less_stays():
    kinds = [block.kind for block in PM_L3_LESSONS[10][1].blocks]
    assert CONCEPT_DRILL_DIVIDE in kinds


def test_reseeding_turns_the_live_division_section_into_multiplication(db):
    """Live already has DPS 3 seeded with section 1 = 3D ÷ 1D. The startup
    seed must update that row in place (no third section, no ÷ left)."""
    seed_pm_l3(db)
    db.commit()
    dps = _dps(db, "PM-L3", 10, 3)
    first = db.query(DPSSection).filter(DPSSection.dps_id == dps.id, DPSSection.section_number == 1).one()
    first.section_title = "3D ÷ 1D (Abacus)"
    first.operation_focus = DIVIDE
    first.concept_family = "PM_L3_DIVISION"
    dps.dps_title = "3D ÷ 1D (Abacus), 2D X 1D (Visual)"
    db.commit()

    seed_pm_l3(db)
    db.commit()
    dps = _dps(db, "PM-L3", 10, 3)
    sections = db.query(DPSSection).filter(DPSSection.dps_id == dps.id).order_by(DPSSection.section_number).all()
    assert dps.dps_title == "2D X 1D (Abacus/Visual)"
    assert dps.default_question_count == 20
    assert [(s.section_title, s.operation_focus, s.question_count) for s in sections] == [
        ("2D X 1D (Abacus)", MULTIPLY, 10),
        ("2D X 1D (Visual)", MULTIPLY, 10),
    ]

    for seed in range(5):
        questions = generate_pm_l3_preview(db, dps, f"TEACHER-FEEDBACK-{seed}")
        assert len(questions) == 20
        assert not [q for q in questions if "÷" in json.dumps(q, ensure_ascii=False) or "DIVIDE" in json.dumps(q)]
        for q in questions:
            number, multiplier = q["operands"][:2]
            assert 11 <= number <= 90 and 1 <= multiplier <= 9
            assert Decimal(str(q["correct_answer"])) == Decimal(number * multiplier)


def test_pm_l3_mocks_and_assessments_have_no_division(db):
    seed_pm_l3(db)
    db.commit()
    level = db.query(Level).filter(Level.level_code == "PM-L3").one()
    mock = PM_COMPETITION_LEVEL_REGISTRY["PM-L3"]
    assessment = SectionWiseLevelConfig("PM", level)
    for config in (mock, assessment):
        titles = {d["key"]: d["title"] for d in config["sectionDefinitions"]}
        assert titles["PM_L3_DIVISION_BODMAS"] == "Section 4 - BODMAS"
        assert [c["conceptFamily"] for c in config["sectionConceptPools"]["PM_L3_DIVISION_BODMAS"]] == ["BODMAS"]
    questions, _coverage = CollectPmL3CompetitionSectionLockedQuestions(level, 150)
    assert len(questions) == 150
    assert not [q for q in questions if "÷" in json.dumps(q, ensure_ascii=False)]


# --- 2. IM-L1 Add x Times: superseded on 21 Dec 2026 ------------------------
# Shailesh, 21 Dec: follow the workbooks. IM-L1 Add x Times is the workbook's
# "Concept Drill (Abacus)" (5-digit numbers x 5/6), tested in
# tests/test_workbook_skill_drill_dec21.py.

# --- past reviews keep the section name the student saw -----------------------

def test_review_uses_the_section_title_saved_with_the_question():
    from app.services.attempt_service import _StoredSectionTitle
    asked = types.SimpleNamespace(metadata_json=json.dumps({"section_title": "3D ÷ 1D (Abacus)"}))
    assert _StoredSectionTitle(asked) == "3D ÷ 1D (Abacus)"
    assert _StoredSectionTitle(types.SimpleNamespace(metadata_json=json.dumps({}))) is None
    assert _StoredSectionTitle(types.SimpleNamespace(metadata_json="not json")) is None
    assert _StoredSectionTitle(types.SimpleNamespace(metadata_json=None)) is None
