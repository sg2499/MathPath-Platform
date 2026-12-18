"""Teachers' and students' complaints, 18 Dec 2026 (via Shailesh):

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

import pytest

from app.question_engine.im.config import IMConfig
from app.question_engine.im.curriculum_map import IM_CURRICULUM_MAP
from app.question_engine.im.generator import GenerateImQuestionSet
from app.question_engine.im.operands import GenerateSkillStacker as ImSkillStacker
from app.question_engine.im.operands import SkillStackerDigits as ImDigits
from app.question_engine.im.validators import ValidateImQuestion
from app.question_engine.mm.config import MMConfig
from app.question_engine.mm.curriculum_map import MM_CURRICULUM_MAP
from app.question_engine.mm.generator import GenerateMmQuestionSet
from app.question_engine.mm.operands import (
    PERCENT_ONE_DIGIT_CHOICES,
    GeneratePercentageAddLess,
    GenerateSkillStacker as MmSkillStacker,
    SkillStackerDigits as MmDigits,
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


@pytest.mark.parametrize("LevelCode", ["IM-L1", "IM-L2", "IM-L3", "IM-L4"])
def test_im_number_given_has_1_to_3_digits(LevelCode):
    Questions = list(_ImSkillQuestions(LevelCode))
    assert Questions
    for Question in Questions:
        Given = Question["operands"][0]
        assert 1 <= ImDigits(Given) <= 3, (LevelCode, Question["operands"])


def test_im_l2_is_no_longer_a_six_digit_number_and_keeps_5_or_6_times():
    Questions = list(_ImSkillQuestions("IM-L2"))
    Widths = {ImDigits(Question["operands"][0]) for Question in Questions}
    assert Widths == {1, 2, 3}
    assert {Question["operands"][1] for Question in Questions} <= {5, 6}
    for Question in Questions:
        Given, Times = Question["operands"]
        assert Decimal(str(Question["correct_answer"])) == Decimal(str(Given)) * Times


def test_im_l4_doubling_answer_never_more_than_5_digits_and_decimals_have_3_digits():
    Questions = list(_ImSkillQuestions("IM-L4", Seeds=60))
    Decimals = [Question for Question in Questions if Decimal(str(Question["operands"][0])) != Decimal(str(Question["operands"][0])).to_integral_value()]
    assert Decimals, "IM-L4 still gives some decimal numbers"
    for Question in Questions:
        Given, Times = Question["operands"]
        assert 8 <= Times <= 15
        Answer = Decimal(str(Question["correct_answer"]))
        assert Answer == Decimal(str(Given)) * (Decimal(2) ** (Times - 1))
        assert ImDigits(Answer) <= 5, Question["operands"]


def test_im_l1_and_l3_unchanged():
    for Question in _ImSkillQuestions("IM-L1"):
        assert 2 <= ImDigits(Question["operands"][0]) <= 3 and 5 <= Question["operands"][1] <= 10
    for Question in _ImSkillQuestions("IM-L3"):
        assert Question["operands"][1] == 10 and 1 <= Question["operands"][0] <= 14


def test_im_an_old_saved_six_digit_setup_still_gives_1_to_3_digits():
    Config = IMConfig(ModuleCode="IM", LevelCode="IM-L2", LessonNumber=1, DpsNumber=1, DpsTitle="Skill Stacker", LessonTitle="", QuestionCount=2, Seed="old", ConceptFamily="SKILL_STACKER",
                      GeneratorConfig={"fixedTimes": 5, "addRange": (100000, 999999), "skillStackerLinear": True})
    for Seed in range(200):
        Operands, Operators, Answer, _ = ImSkillStacker(Config, random.Random(Seed), 1)
        assert 1 <= ImDigits(Operands[0]) <= 3
        assert ValidateImQuestion(Config, Operands, Operators, Answer)


def test_im_validator_refuses_a_big_number_or_a_six_digit_doubling_answer():
    Linear = IMConfig(ModuleCode="IM", LevelCode="IM-L2", LessonNumber=1, DpsNumber=1, DpsTitle="Skill Stacker", LessonTitle="", ConceptFamily="SKILL_STACKER", GeneratorConfig={"skillStackerLinear": True})
    assert not ValidateImQuestion(Linear, [154387, 5], ["Add", "Times"], Decimal(771935))
    assert ValidateImQuestion(Linear, [387, 5], ["Add", "Times"], Decimal(1935))
    Doubling = IMConfig(ModuleCode="IM", LevelCode="IM-L4", LessonNumber=1, DpsNumber=1, DpsTitle="Skill Stacker", LessonTitle="", ConceptFamily="SKILL_STACKER")
    assert not ValidateImQuestion(Doubling, [80, 15], ["Add", "Times"], Decimal(80) * 2 ** 14)
    assert ValidateImQuestion(Doubling, [80, 11], ["Add", "Times"], Decimal(80) * 2 ** 10)


def test_im_l2_mock_pool_follows_the_rule():
    from app.services.competition_mock_generation_service import IM_COMPETITION_LEVEL_REGISTRY

    Pool = IM_COMPETITION_LEVEL_REGISTRY["IM-L2"]["sectionConceptPools"]["IM_L2_SKILL_DRILL"]
    Skill = [Entry for Entry in Pool if Entry["conceptFamily"] == "SKILL_STACKER"]
    assert len(Skill) == 2
    assert all(Entry.get("addDigits") == (1, 3) and "addRange" not in Entry for Entry in Skill)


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


def test_mm_skill_stacker_numbers_2_to_4_digits_answers_within_5_digits():
    Questions = list(_MmQuestions("SKILL_STACKER", Seeds=1))
    assert Questions
    Widths = set()
    for Question in Questions:
        Given, Times = Question["operands"]
        Widths.add(MmDigits(Given))
        assert 2 <= MmDigits(Given) <= 4
        assert 3 <= Times <= 12
        Answer = Decimal(str(Question["correct_answer"]))
        assert Answer == Decimal(str(Given)) * (Decimal(2) ** (Times - 1))
        assert MmDigits(Answer) <= 5, Question["operands"]
    assert Widths == {2, 3, 4}


def test_mm_skill_stacker_rows_in_a_section_are_unique():
    for Lesson in range(1, 31):
        for Dps in range(1, 6):
            Config = MMConfig(ModuleCode="MM", LevelCode="MM-L1", LessonNumber=Lesson, DpsNumber=Dps, DpsTitle="Skill Stacker", LessonTitle="", ConceptFamily="SKILL_STACKER")
            Pairs = [tuple(MmSkillStacker(Config, random.Random(0), Number)[0]) for Number in range(1, 6)]
            assert len(set(Pairs)) == 5


def test_mm_skill_stacker_validator():
    Config = MMConfig(ModuleCode="MM", LevelCode="MM-L1", LessonNumber=1, DpsNumber=1, DpsTitle="Skill Stacker", LessonTitle="", ConceptFamily="SKILL_STACKER")
    assert not ValidateMmQuestion(Config, [50, 12], ["Add", "Times"], Decimal(50 * 2 ** 11))  # 102,400: 6 digits
    assert not ValidateMmQuestion(Config, [12345, 3], ["Add", "Times"], Decimal(12345 * 4))  # 5 digits given
    assert not ValidateMmQuestion(Config, [7, 10], ["Add", "Times"], Decimal(7 * 2 ** 9))  # 1 digit given
    assert ValidateMmQuestion(Config, [2450, 4], ["Add", "Times"], Decimal(2450 * 8))
    assert ValidateMmQuestion(Config, ["24.75", 8], ["Add", "Times"], Decimal("24.75") * 128)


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
