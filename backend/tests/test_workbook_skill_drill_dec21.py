"""Skill Stacker and Concept Drill follow the client workbooks (Shailesh,
21 Dec 2026): "we need to follow the data that you have from the workbooks
... the workbooks have exactly the way how difficulty increases for each
level each lesson and each sheet across IM and MM".

Decisions (21 Dec): big Add x Times of IM-L1/L2 and MM L9/L23 are Concept
Drill (Abacus) at workbook size; visual sums keep the 5-digit answer cap;
same shape with slightly varied numbers; section sizes unchanged (IM 2, MM 5).
"""
from __future__ import annotations

import random
from decimal import Decimal

import pytest

from app.question_engine import workbook_skill_drill as Workbook
from app.question_engine.im.config import IMConfig
from app.question_engine.im.curriculum_map import IM_CURRICULUM_MAP
from app.question_engine.im.generator import GenerateImQuestionSet
from app.question_engine.im.validators import ValidateImQuestion
from app.question_engine.mm.config import MMConfig
from app.question_engine.mm.curriculum_map import MM_CURRICULUM_MAP
from app.question_engine.mm.generator import GenerateMmQuestionSet
from app.question_engine.mm.validators import ValidateMmQuestion

ALL_ADD = (Workbook._IM_L1_ADD + Workbook._IM_L2_ADD + Workbook._IM_L3_ADD + Workbook._IM_L4_ADD
           + Workbook._MM_ADD_VISUAL + Workbook._MM_ADD_ABACUS)
ALL_FROM = (Workbook._IM_L1_FROM_WHOLE + Workbook._IM_L2_FROM_WHOLE + Workbook._IM_L2_FROM_DECIMAL
            + Workbook._IM_L3_FROM_WHOLE + Workbook._IM_L3_FROM_DECIMAL + Workbook._IM_L4_FROM_WHOLE
            + Workbook._IM_L4_FROM_DECIMAL + Workbook._MM_FROM)


def _places(value) -> int:
    text = str(value)
    return len(text.split(".")[1]) if "." in text else 0


def _whole_digits(value) -> int:
    return len(str(int(abs(Decimal(str(value))))))


@pytest.mark.parametrize("shape", ALL_ADD, ids=lambda s: f"L{s.Lesson}D{s.Dps}-{s.Add}x{s.Times}")
def test_every_workbook_add_times_keeps_its_shape(shape):
    for seed in range(200):
        add, times, answer, places = Workbook.MakeAddTimes(shape, random.Random(seed))
        assert places == _places(shape.Add)
        assert _whole_digits(add) == _whole_digits(shape.Add)
        assert abs(add - Decimal(shape.Add)) <= max(Decimal(shape.Add) / 10, Decimal(1).scaleb(-places))
        if shape.Method == Workbook.ABACUS:
            assert times == shape.Times and answer == add * times
        else:
            assert times <= shape.Times and answer == add * 2 ** (times - 1)
            assert Workbook.AnswerDigits(answer) <= 5  # decimal digits counted (18 Dec rule, 21 Dec)
            if times < shape.Times:  # cut back only when the workbook Times is over the cap
                assert Workbook.AnswerDigits(add * 2 ** (times)) > 5
        assert Workbook.AddTimesFitsShape(add, times, answer, shape)


@pytest.mark.parametrize("shape", ALL_FROM, ids=lambda s: f"L{s.Lesson}D{s.Dps}-{s.From}/{s.Less}")
def test_every_workbook_from_less_keeps_its_shape(shape):
    take_aways = Workbook.TakeAways(shape)
    seen = set()
    for seed in range(200):
        from_, less, left, from_places, less_places = Workbook.MakeFromLess(shape, random.Random(seed))
        assert (from_places, less_places) == (_places(shape.From), _places(shape.Less))
        assert _whole_digits(from_) == _whole_digits(shape.From)
        assert _whole_digits(less) == _whole_digits(shape.Less)
        assert int(from_ // less) == take_aways, "Less is taken away exactly as many times as in the workbook"
        assert 0 < left < less and left == from_ - less * take_aways
        assert Workbook.FromLessFitsShape(from_, less, left, shape)
        seen.add((from_, less))
    assert len(seen) > 20, "numbers vary so a retry is not a copy"


def _im_sheets(level):
    for lesson, sheets in IM_CURRICULUM_MAP[level].items():
        for dps, sections in sheets.items():
            if any(s["conceptFamily"] in {"SKILL_STACKER", "CONCEPT_DRILL"} for s in sections):
                yield lesson, dps


def _im_questions(level, lesson, dps, seed):
    config = IMConfig(ModuleCode="IM", LevelCode=level, LessonNumber=lesson, DpsNumber=dps, DpsTitle="Sheet",
                      LessonTitle="", QuestionCount=10, Seed=seed)
    return [q for q in GenerateImQuestionSet(config) if q["display_type"] in {"SKILL_STACKER_TABLE", "CONCEPT_DRILL_TABLE"}]


@pytest.mark.parametrize("level", ["IM-L1", "IM-L2", "IM-L3", "IM-L4"])
def test_im_practice_sheets_follow_their_own_workbook_sums(level):
    for lesson, dps in _im_sheets(level):
        for seed in range(6):
            questions = _im_questions(level, lesson, dps, f"wb-{seed}")
            assert questions
            adds = [q for q in questions if q["display_type"] == "SKILL_STACKER_TABLE"]
            drills = [q for q in questions if q["display_type"] == "CONCEPT_DRILL_TABLE"]
            for q in adds + drills:
                shape = q["metadata"].get("workbook_shape")
                assert shape, q
            # The sheet carries its own lesson's workbook sum(s); the rest are
            # the level's next ones (or, on the last lessons, the ones just
            # before), always in workbook order.
            for group in (adds, drills):
                if group:
                    assert any(q["metadata"]["workbook_shape"].startswith(f"L{lesson} ") for q in group)
                    order = [int(q["metadata"]["workbook_shape"].split()[0][1:]) for q in group]
                    assert order == sorted(order) or len(set(order)) == 1 or level != "IM-L1"


def test_parity_every_child_gets_the_same_shape_at_the_same_position():
    for level in ["IM-L1", "IM-L2", "IM-L3", "IM-L4"]:
        for lesson, dps in _im_sheets(level):
            shapes = {tuple(q["metadata"]["workbook_shape"] for q in _im_questions(level, lesson, dps, f"child-{n}")) for n in range(8)}
            assert len(shapes) == 1, (level, lesson, shapes)


def test_im_l1_and_l2_add_times_is_concept_drill_abacus_at_workbook_size():
    for level, digits in (("IM-L1", 5), ("IM-L2", 6)):
        sections = [s for sheets in IM_CURRICULUM_MAP[level].values() for secs in sheets.values() for s in secs if s["conceptFamily"] == "SKILL_STACKER"]
        assert sections and all(s["sectionTitle"] == "Concept Drill (Abacus)" for s in sections)
        for lesson, dps in _im_sheets(level):
            for q in _im_questions(level, lesson, dps, "abacus"):
                if q["display_type"] != "SKILL_STACKER_TABLE":
                    continue
                add, times = q["operands"]
                assert _whole_digits(add) == digits and times in (5, 6)
                assert Decimal(str(q["correct_answer"])) == Decimal(str(add)) * times
                assert q["metadata"]["section_title"] == "Concept Drill (Abacus)"


def test_im_l3_concept_drill_no_longer_takes_away_68_times():
    for lesson, dps in _im_sheets("IM-L3"):
        for seed in range(10):
            for q in _im_questions("IM-L3", lesson, dps, f"cd-{seed}"):
                if q["display_type"] == "CONCEPT_DRILL_TABLE":
                    from_, less = (Decimal(str(v)) for v in q["operands"])
                    assert int(from_ // less) <= 25


def test_validator_refuses_the_old_random_numbers():
    config = IMConfig(ModuleCode="IM", LevelCode="IM-L3", LessonNumber=1, DpsNumber=1, DpsTitle="Concept Drill (Abacus)",
                      LessonTitle="", ConceptFamily="CONCEPT_DRILL")
    assert not ValidateImQuestion(config, [6949, 101], ["From", "Less"], Decimal(6949 % 101))
    assert ValidateImQuestion(config, [2385, 127], ["From", "Less"], Decimal(2385 % 127))
    l2 = IMConfig(ModuleCode="IM", LevelCode="IM-L2", LessonNumber=1, DpsNumber=1, DpsTitle="Concept Drill (Abacus)",
                  LessonTitle="", ConceptFamily="SKILL_STACKER")
    assert not ValidateImQuestion(l2, [387, 5], ["Add", "Times"], Decimal(1935))
    assert ValidateImQuestion(l2, [154387, 5], ["Add", "Times"], Decimal(771935))
    l4 = IMConfig(ModuleCode="IM", LevelCode="IM-L4", LessonNumber=12, DpsNumber=1, DpsTitle="Skill Stacker (Visual)",
                  LessonTitle="", ConceptFamily="SKILL_STACKER")
    assert not ValidateImQuestion(l4, [76, 12], ["Add", "Times"], Decimal(76 * 2 ** 11))  # 155,648: over the cap
    assert ValidateImQuestion(l4, [76, 11], ["Add", "Times"], Decimal(76 * 2 ** 10))


def _mm_questions(lesson, dps, seed):
    config = MMConfig(ModuleCode="MM", LevelCode="MM-L1", LessonNumber=lesson, DpsNumber=dps, DpsTitle="Sheet",
                      LessonTitle="", QuestionCount=25, Seed=seed)
    return [q for q in GenerateMmQuestionSet(config) if q["display_type"] in {"SKILL_STACKER_TABLE", "CONCEPT_DRILL_TABLE"}]


def test_mm_sheets_follow_the_workbook_and_keep_five_sums():
    found = 0
    for lesson, sheets in MM_CURRICULUM_MAP.items():
        for dps, sections in sheets.items():
            families = [s["conceptFamily"] for s in sections if s["conceptFamily"] in {"SKILL_STACKER", "CONCEPT_DRILL"}]
            if not families:
                continue
            for seed in range(4):
                questions = _mm_questions(lesson, dps, f"mm-{seed}")
                assert len(questions) == 5 * len(families)
                for q in questions:
                    assert q["metadata"].get("workbook_shape") or q.get("metadata", {}).get("workbook_shape"), q
                    if q["display_type"] == "SKILL_STACKER_TABLE":
                        add, times = q["operands"]
                        answer = Decimal(str(q["correct_answer"]))
                        if (lesson, dps) in Workbook.MM_ABACUS_ADD_SHEETS:
                            assert answer == Decimal(str(add)) * times
                        else:
                            assert answer == Decimal(str(add)) * 2 ** (times - 1)
                            assert Workbook.AnswerDigits(answer) <= 5
                found += 1
    assert found


def test_mm_lesson_9_and_23_add_times_is_concept_drill_abacus():
    for lesson, dps in Workbook.MM_ABACUS_ADD_SHEETS:
        titles = [s["sectionTitle"] for s in MM_CURRICULUM_MAP[lesson][dps] if s["conceptFamily"] == "SKILL_STACKER"]
        assert titles == ["Concept Drill (Abacus)"]


def test_mm_validator_accepts_workbook_decimals_and_refuses_old_ranges():
    config = MMConfig(ModuleCode="MM", LevelCode="MM-L1", LessonNumber=3, DpsNumber=1, DpsTitle="Concept Drill",
                      LessonTitle="", ConceptFamily="CONCEPT_DRILL")
    assert ValidateMmQuestion(config, ["315.75", "35.45"], ["From", "Less"], Decimal("315.75") - Decimal("35.45") * 8)
    assert not ValidateMmQuestion(config, [25130, 1779], ["From", "Less"], Decimal(25130 % 1779))


def test_mocks_and_level_assessments_draw_from_the_whole_level():
    for level in ["IM-L1", "IM-L2", "IM-L3", "IM-L4"]:
        config = IMConfig(ModuleCode="IM", LevelCode=level, LessonNumber=1, DpsNumber=8, DpsTitle="Concept Drill",
                          LessonTitle="", QuestionCount=2, Seed="mock-1", ConceptFamily="CONCEPT_DRILL",
                          GeneratorConfig={"forceSingleSection": True, "competitionSectionKey": "X", "source": "IM_COMPETITION_SECTION_LOCKED_GENERATOR"})
        questions = GenerateImQuestionSet(config)
        assert len(questions) == 2
        for q in questions:
            assert q["metadata"]["workbook_shape"]


def test_annual_competition_keeps_its_own_rules():
    config = IMConfig(ModuleCode="IM", LevelCode="IM-L3", LessonNumber=1, DpsNumber=1, DpsTitle="Concept Drill",
                      LessonTitle="", QuestionCount=2, Seed="annual", ConceptFamily="CONCEPT_DRILL",
                      DigitPattern="ANNUAL_COMPETITION", GeneratorConfig={"forceSingleSection": True})
    for q in GenerateImQuestionSet(config):
        assert "workbook_shape" not in q["metadata"]


def test_decimal_digits_count_in_the_visual_cap():
    shape = Workbook.AddTimesShape(2, 1, "1.76", 12, Workbook.VISUAL)
    assert Workbook.CappedTimes(Decimal("1.76"), shape) == 10  # 901.12, not 3604.48
    l4 = IMConfig(ModuleCode="IM", LevelCode="IM-L4", LessonNumber=2, DpsNumber=1, DpsTitle="Skill Stacker (Visual)",
                  LessonTitle="", ConceptFamily="SKILL_STACKER")
    assert not ValidateImQuestion(l4, ["1.76", 12], ["Add", "Times"], Decimal("1.76") * 2 ** 11)
    assert ValidateImQuestion(l4, ["1.76", 10], ["Add", "Times"], Decimal("1.76") * 2 ** 9)


def test_mm_mocks_spread_across_the_level():
    shapes = set()
    for n in range(50):
        config = MMConfig(ModuleCode="MM", LevelCode="MM-L1", LessonNumber=1, DpsNumber=9, DpsTitle="Skill Stacker",
                          LessonTitle="", QuestionCount=5, Seed=f"COMPETITION-MM-CHALLENGE-{n}", ConceptFamily="SKILL_STACKER",
                          GeneratorConfig={"forceSingleSection": True, "competitionSectionKey": "MM_SKILL_DRILL", "source": "MM_COMPETITION_SECTION_LOCKED_GENERATOR"})
        shapes.update(q["metadata"]["workbook_shape"] for q in GenerateMmQuestionSet(config))
    assert len(shapes) > 15
