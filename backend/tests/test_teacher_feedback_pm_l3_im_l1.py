"""Teachers' feedback, 1 Dec 2026 (via Shailesh), applied to Learning Path
Studio, assessments and mock exams alike:

1. "PM Level 3 - Remove division sums from lesson 10". Lesson 10 DPS 3's
   "3D ÷ 1D (Abacus)" block becomes 10 abacus multiplication questions (the
   sheet keeps 20), and the PM-L3 mock Section 4 is BODMAS only, as the
   assessment one already was. The Concept Drill FROM/LESS question stays.
2. "IM1 - skill stacker visual sums should have max 3 digits, add 5 to 10
   times max" (Shailesh: preferably 2 to 3 digits, never more; 5-10
   everywhere). Every IM-L1 Skill Stacker -- practice sheets, mocks,
   section-wise assessments -- adds a 2- or 3-digit number 5 to 10 times.
"""
from __future__ import annotations

import json
import random
import types
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import models
from app.models.models import DPS, DPSSection, Lesson, Level, Module
from app.question_engine.im.config import IMConfig
from app.question_engine.im.curriculum_map import IM_CURRICULUM_MAP
from app.question_engine.im.operands import GenerateSkillStacker
from app.question_engine.im.validators import _ValidateSkillStacker
from app.seed.preparatory_module_l3_config import DIVIDE, PM_L3_LESSONS, MULTIPLY, CONCEPT_DRILL_DIVIDE
from app.seed.seed_intermediate_module import seed as seed_im
from app.seed.seed_preparatory_module_l3 import seed as seed_pm_l3
from app.services.assessment_engine_service import SectionWiseLevelConfig
from app.services.competition_mock_generation_service import IM_COMPETITION_LEVEL_REGISTRY, _CollectImCompetitionSectionLockedQuestions
from app.services.generation_service import build_im_config_from_dps, generate_pm_l3_preview
from app.question_engine.im.generator import GenerateImQuestionSet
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


# --- 2. IM-L1 Skill Stacker: a 2- or 3-digit number added 5 to 10 times ---------

IM_L1_RULE = {"skillStackerLinear": True, "addDigits": (2, 3), "timesRange": (5, 10)}


def _skill_config(flags: dict) -> IMConfig:
    return IMConfig(
        ModuleCode="IM", LevelCode="IM-L1", LessonNumber=1, DpsNumber=1, DpsTitle="Skill Stacker (Visual)",
        LessonTitle="Lesson 1", QuestionCount=2, Seed="SS", ConceptFamily="SKILL_STACKER",
        OperationFocus="SKILL_STACKER", DigitPattern="INTERMEDIATE_MODULE", Difficulty="INTERMEDIATE",
        GeneratorConfig=dict(flags),
    )


def _check_question(add_value, times, answer):
    add_value = Decimal(str(add_value))
    assert add_value == add_value.to_integral_value()
    assert 10 <= add_value <= 999, add_value
    assert 5 <= int(times) <= 10, times
    assert Decimal(str(answer)) == add_value * int(times)


def test_every_im_l1_skill_stacker_sheet_uses_the_rule():
    found = 0
    for lesson_number, sheets in IM_CURRICULUM_MAP["IM-L1"].items():
        for dps_number, sections in sheets.items():
            for section in sections:
                if section["conceptFamily"] != "SKILL_STACKER":
                    continue
                found += 1
                assert {k: section.get(k) for k in IM_L1_RULE} == IM_L1_RULE, (lesson_number, dps_number)
                assert "fixedTimes" not in section and "addRange" not in section
    assert found == 9


def test_generator_keeps_every_number_within_2_to_3_digits_and_5_to_10_times():
    config = _skill_config(IM_L1_RULE)
    rng = random.Random(7)
    widths, times_seen = set(), set()
    for number in range(2000):
        operands, operators, answer, _meta = GenerateSkillStacker(config, rng, number)
        assert operators == ["Add", "Times"]
        _check_question(operands[0], operands[1], answer)
        assert _ValidateSkillStacker(config, operands, operators, answer)
        widths.add(len(str(int(Decimal(str(operands[0]))))))
        times_seen.add(int(operands[1]))
    assert widths == {2, 3}
    assert times_seen == set(range(5, 11))


@pytest.mark.parametrize("add_value,times", [(1000, 5), (9, 5), (12.5, 5), (250, 4), (250, 11)])
def test_validator_rejects_anything_outside_the_rule(add_value, times):
    config = _skill_config(IM_L1_RULE)
    answer = Decimal(str(add_value)) * times
    assert not _ValidateSkillStacker(config, [add_value, times], ["Add", "Times"], answer)


def test_im_l1_practice_sheets_follow_the_rule(db):
    seed_im(db)
    db.commit()
    level = db.query(Level).filter(Level.level_code == "IM-L1").one()
    checked = 0
    for lesson in db.query(Lesson).filter(Lesson.level_id == level.id).all():
        for dps in db.query(DPS).filter(DPS.lesson_id == lesson.id).all():
            sections = db.query(DPSSection).filter(DPSSection.dps_id == dps.id).all()
            if not any(s.concept_family == "SKILL_STACKER" for s in sections):
                continue
            for seed in range(4):
                questions = GenerateImQuestionSet(build_im_config_from_dps(db, dps, f"IM-L1-SS-{dps.id}-{seed}"))
                for q in questions:
                    if (q.get("metadata") or {}).get("concept_family") == "SKILL_STACKER" or q.get("display_type") == "SKILL_STACKER_TABLE":
                        _check_question(q["operands"][0], q["operands"][1], q["correct_answer"])
                        checked += 1
    assert checked >= 9 * 4 * 2


def test_im_l1_mocks_and_assessments_follow_the_rule(db):
    seed_im(db)
    db.commit()
    level = db.query(Level).filter(Level.level_code == "IM-L1").one()
    pool = IM_COMPETITION_LEVEL_REGISTRY["IM-L1"]["sectionConceptPools"]["IM_L1_SKILL_DRILL"]
    skill = [entry for entry in pool if entry["conceptFamily"] == "SKILL_STACKER"]
    assert len(skill) == 3 and all({k: e.get(k) for k in IM_L1_RULE} == IM_L1_RULE for e in skill)
    assert SectionWiseLevelConfig("IM", level)["sectionConceptPools"]["IM_L1_SKILL_DRILL"] == pool
    module = db.get(Module, level.module_id)
    lessons = db.query(Lesson).filter(Lesson.level_id == level.id).all()
    questions, _coverage = _CollectImCompetitionSectionLockedQuestions(module, level, lessons, 60, {"IM_L1_SKILL_DRILL": 60})
    stacked = [q for q in questions if q.get("display_type") == "SKILL_STACKER_TABLE" or (q.get("metadata") or {}).get("concept_family") == "SKILL_STACKER"]
    assert len(stacked) == 30
    for q in stacked:
        _check_question(q["operands"][0], q["operands"][1], q["correct_answer"])


def test_other_im_levels_keep_their_skill_stacker():
    l2 = [s for sheets in IM_CURRICULUM_MAP["IM-L2"].values() for sections in sheets.values() for s in sections if s["conceptFamily"] == "SKILL_STACKER"]
    # 2026-12-18: IM-L2 now gives a 1-3 digit number (was 100,000-999,999).
    assert l2 and all(s.get("fixedTimes") in (5, 6) and s.get("addDigits") == (1, 3) and not s.get("addRange") for s in l2)
    l3 = [s for sheets in IM_CURRICULUM_MAP["IM-L3"].values() for sections in sheets.values() for s in sections if s["conceptFamily"] == "SKILL_STACKER"]
    assert l3 and all(s.get("fixedTimes") == 10 for s in l3)


# --- past reviews keep the section name the student saw -----------------------

def test_review_uses_the_section_title_saved_with_the_question():
    from app.services.attempt_service import _StoredSectionTitle
    asked = types.SimpleNamespace(metadata_json=json.dumps({"section_title": "3D ÷ 1D (Abacus)"}))
    assert _StoredSectionTitle(asked) == "3D ÷ 1D (Abacus)"
    assert _StoredSectionTitle(types.SimpleNamespace(metadata_json=json.dumps({}))) is None
    assert _StoredSectionTitle(types.SimpleNamespace(metadata_json="not json")) is None
    assert _StoredSectionTitle(types.SimpleNamespace(metadata_json=None)) is None
