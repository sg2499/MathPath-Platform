"""Teachers' and students' complaints, 18 Dec 2026 (via Shailesh):

(21 Dec 2026: the Skill Stacker parts below were replaced by the workbook
shapes, tested in tests/test_workbook_skill_drill_dec21.py; the percentage
rules here are unchanged.)

- Skill Stacker: "For intermediate level 1 digit to a maximum of 3 digits only
  to be given in skill stacker activity. For MM 2 to 4 digits max and if it is
  decimal number too ensure including decimal it should not go beyond 4
  digits". Where the total doubles (IM-L3, IM-L4, MM), bigger numbers are
  doubled fewer times so the answer never has more than 5 digits.
- MM percentage: "the % sums in MM should limit to 4d x 1d maximum" -- base at
  most 4 digits (decimal digits counted), percent 1-9% or a round ten; the % part
  of BODMAS too. The Annual Competition keeps the client's own rules.
"""
from __future__ import annotations

import random
import re
from decimal import Decimal


from app.question_engine.im.config import IMConfig
from app.question_engine.im.curriculum_map import IM_CURRICULUM_MAP
from app.question_engine.im.generator import GenerateImQuestionSet
from app.question_engine.mm.config import MMConfig
from app.question_engine.mm.curriculum_map import MM_CURRICULUM_MAP
from app.question_engine.mm.generator import GenerateMmQuestionSet
from app.question_engine.mm.operands import (
    PERCENT_ONE_DIGIT_CHOICES,
    GeneratePercentageAddLess,
    GenerateSkillStacker as MmSkillStacker,
    _TrimmedNumericDigitCount,
)
from app.question_engine.mm.validators import ValidateMmQuestion


def _ImSkillQuestions(LevelCode: str, Seeds: int = 25):
    for Lesson, Sheets in IM_CURRICULUM_MAP[LevelCode].items():
        for Dps, Sections in Sheets.items():
            if not any(Section.get("conceptFamily") == "SKILL_STACKER" for Section in Sections):
                continue
            for Seed in range(Seeds):
                Config = IMConfig(ModuleCode="IM", LevelCode=LevelCode, LessonNumber=Lesson, DpsNumber=Dps, DpsTitle="Sheet", LessonTitle="", QuestionCount=10, Seed=f"dec18-{Seed}")
                for Question in GenerateImQuestionSet(Config):
                    if Question.get("question_text") == "Skill Stacker":
                        yield Question


def _MmQuestions(Family: str, Seeds: int = 4, DigitPattern: str = "MASTER_MODULE"):
    for Lesson, Sheets in MM_CURRICULUM_MAP.items():
        for Dps, Sections in Sheets.items():
            if not any(Section.get("conceptFamily") == Family for Section in Sections):
                continue
            for Seed in range(Seeds):
                Config = MMConfig(ModuleCode="MM", LevelCode="MM-L1", LessonNumber=Lesson, DpsNumber=Dps, DpsTitle="Sheet", LessonTitle="", QuestionCount=25, Seed=f"dec18-{Seed}", DigitPattern=DigitPattern)
                for Question in GenerateMmQuestionSet(Config):
                    if (Question.get("metadata") or {}).get("concept_family") == Family:
                        yield Question


def test_mm_skill_stacker_rows_in_a_section_are_unique():
    for Lesson in range(1, 31):
        for Dps in range(1, 6):
            Config = MMConfig(ModuleCode="MM", LevelCode="MM-L1", LessonNumber=Lesson, DpsNumber=Dps, DpsTitle="Skill Stacker", LessonTitle="", ConceptFamily="SKILL_STACKER")
            Pairs = [tuple(MmSkillStacker(Config, random.Random(0), Number)[0]) for Number in range(1, 6)]
            assert len(set(Pairs)) == 5


def test_mm_percentage_base_4_digits_and_one_digit_percent():
    Questions = list(_MmQuestions("PERCENTAGE_ADD_LESS"))
    assert Questions
    Seen = set()
    for Question in Questions:
        Base, Percent = (Decimal(str(Value)) for Value in Question["operands"])
        Seen.add(int(Percent))
        assert _TrimmedNumericDigitCount(Base) <= 4, Question["operands"]
        assert Percent == Percent.to_integral_value() and int(Percent) in PERCENT_ONE_DIGIT_CHOICES
        Part = Base * Percent / Decimal(100)
        assert Part == Part.quantize(Decimal("0.01")), "never a rounded answer"
        Expected = Part if Question["operators"][1] == "×%" else Base - Part
        assert Decimal(str(Question["correct_answer"])) == Expected
        assert _TrimmedNumericDigitCount(Expected) <= 5
        if Question["operators"][1] == "-%":
            assert Base == Base.to_integral_value() and Percent <= 50
    assert Seen & {1, 2, 3, 4, 5, 6, 7, 8, 9} and Seen & {10, 20, 30, 40, 50}


def test_mm_bodmas_percent_part_is_one_digit():
    Found = 0
    for Question in _MmQuestions("BODMAS", Seeds=8):
        for Base, Percent in re.findall(r"(\d+(?:\.\d+)?) × (\d+(?:\.\d+)?)%", " ".join(map(str, Question["operands"]))):
            Found += 1
            assert len(Base.replace(".", "")) <= 4
            assert Decimal(Percent) in {Decimal(Value) for Value in PERCENT_ONE_DIGIT_CHOICES}
    assert Found


def test_mm_percentage_validator_refuses_old_shapes_outside_the_annual_competition():
    Config = MMConfig(ModuleCode="MM", LevelCode="MM-L1", LessonNumber=20, DpsNumber=1, DpsTitle="Add Percentage (Visual)", LessonTitle="", ConceptFamily="PERCENTAGE_ADD_LESS")
    assert not ValidateMmQuestion(Config, [12500, 20], ["", "×%"], Decimal(2500))
    assert not ValidateMmQuestion(Config, [2400, 25], ["", "×%"], Decimal(600))
    assert not ValidateMmQuestion(Config, ["97.03", 29], ["", "×%"], Decimal("28.14"))
    assert ValidateMmQuestion(Config, [2400, 20], ["", "×%"], Decimal(480))
    assert ValidateMmQuestion(Config, [2400, 7], ["", "-%"], Decimal(2232))


def test_annual_competition_keeps_its_own_percentage_rules():
    Config = MMConfig(ModuleCode="MM", LevelCode="IM-L4", LessonNumber=5, DpsNumber=1, DpsTitle="Add Percentage Challenge", LessonTitle="Annual Competition", QuestionCount=1, ConceptFamily="PERCENTAGE_ADD_LESS", DigitPattern="ANNUAL_COMPETITION")
    assert ValidateMmQuestion(Config, [2400, 25], ["", "×%"], Decimal(600))
    Percents = set()
    for Seed in range(300):
        Operands, Operators, Answer, Metadata = GeneratePercentageAddLess(Config, random.Random(Seed), 6)
        Percents.add(Decimal(str(Operands[1])))
        assert "percentage_rule" not in Metadata
    assert Percents - {Decimal(Value) for Value in PERCENT_ONE_DIGIT_CHOICES}, "annual papers still use the September percents"


def test_mm_mock_bodmas_challenge_percent_part_is_one_digit():
    from app.services.competition_mock_generation_service import _BuildMmCompetitionBodmasChallengeQuestion

    Found = 0
    for Seed in range(400):
        Question = _BuildMmCompetitionBodmasChallengeQuestion(Seed=f"mock-{Seed}", VariantIndex=Seed % 6)
        for Base, Percent in re.findall(r"(\d+(?:\.\d+)?)\s*[×\-]\s*(\d+(?:\.\d+)?)%", Question["question_text"]):
            Found += 1
            assert len(Base.replace(".", "")) <= 4
            assert int(Percent) in PERCENT_ONE_DIGIT_CHOICES, Question["question_text"]
    assert Found > 100
