import json
import random
import re
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.services.mock_paper_scope import MockPaperCondition
from app.models import (
    CompetitionMockExam,
    CompetitionMockQuestion,
    CompetitionMockQuestionOption,
    CompetitionMockAssignment,
    CompetitionMockAttempt,
    CompetitionMockAttemptAnswer,
    CompetitionMockResultSummary,
    CompetitionEvent,
    CompetitionEventLevelPaper,
    CompetitionEventAttempt,
    DPS,
    DPSSection,
    Lesson,
    Level,
    Module,
    User,
)
from app.services.generation_service import generate_preview
from app.question_engine.mm import MMConfig, GenerateMmQuestionSet, OperationFocusForConcept
from app.question_engine.mm.operands import PERCENT_ONE_DIGIT_CHOICES as _MM_MOCK_ONE_DIGIT_PERCENTS
from app.question_engine.im import IMConfig, GenerateImQuestionSet, OperationFocusForConcept as ImOperationFocusForConcept
from app.question_engine.number_format import PlainNumberString
# PM's own dedicated mock section registry/collector -- see that module's
# docstring for why this lives in a separate file instead of being authored
# inline here alongside MM/IM's curriculum-specific logic.
from app.services.pm_competition_mock_generation_service import (
    PM_COMPETITION_LEVEL_REGISTRY,
    PM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT,
    PM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS,
    PmCompetitionLevelConfig,
    CollectPmCompetitionSectionLockedQuestions,
    CollectPmL2CompetitionSectionLockedQuestions,
    CollectPmL3CompetitionSectionLockedQuestions,
    CollectPmL4CompetitionSectionLockedQuestions,
)
from app.services.bm_competition_mock_generation_service import (
    BM_COMPETITION_LEVEL_REGISTRY,
    BM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT,
    BM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS,
    BmCompetitionLevelConfig,
    CollectBmCompetitionSectionLockedQuestions,
)
# YLM's own dedicated mock section registry/collector -- see that module's
# docstring for why this lives in a separate file instead of being authored
# inline here alongside MM/IM's curriculum-specific logic.
from app.services.ylm_competition_mock_generation_service import (
    YLM_COMPETITION_LEVEL_REGISTRY,
    YLM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT,
    YLM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS,
    YlmCompetitionLevelConfig,
    CollectYlmCompetitionSectionLockedQuestions,
)


DEFAULT_COMPETITION_MOCK_QUESTION_COUNT = 60
DEFAULT_COMPETITION_MOCK_DURATION_SECONDS = 1800
DEFAULT_COMPETITION_MARKS_PER_QUESTION = 1
# Concept Drill / Skill Stacker are worth 5 marks per question here too, the
# same platform-wide convention DPS and assessments already enforce for
# every module that has these formats (Shailesh, 2026-08-31: "for the
# master module as well lets have all the concept drill and skill stacker
# sums as 5 marks each across all the workflows" -- and the original ask
# this closes out, that mock exams never differentiated marks by concept at
# all). This module serves both MM and IM competition mocks (BM/PM/YLM each
# have their own dedicated generation service), so fixing it here covers
# both in one place.
_COMPETITION_CONCEPT_WEIGHTED_FAMILIES = {"SKILL_STACKER", "CONCEPT_DRILL"}
_COMPETITION_CONCEPT_WEIGHTED_MARKS = 5.0


def _CompetitionMockWeightedSectionKeys(SectionConceptPools: dict[str, list[dict[str, Any]]]) -> set[str]:
    """Section keys whose ENTIRE concept pool is Skill Stacker / Concept
    Drill (worth _COMPETITION_CONCEPT_WEIGHTED_MARKS each) rather than the
    flat DEFAULT_COMPETITION_MARKS_PER_QUESTION. Mirrors
    assessment_blueprint_service.py's _weighted_section_keys() exactly (same
    "every concept in the pool is weighted" rule), reimplemented locally
    rather than imported so this module's marking/planning logic never
    depends on (and can never be silently changed by)
    assessment_blueprint_service.py -- same reasoning
    _COMPETITION_CONCEPT_WEIGHTED_FAMILIES's own comment already gives for
    keeping this module's marking logic self-contained.
    """
    Weighted: set[str] = set()
    for Key, Concepts in (SectionConceptPools or {}).items():
        if Concepts and all(Concept.get("conceptFamily") in _COMPETITION_CONCEPT_WEIGHTED_FAMILIES for Concept in Concepts):
            Weighted.add(Key)
    return Weighted
MM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT = 100
MM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS = 3600
MM_COMPETITION_RECENT_MOCK_FRESHNESS_WINDOW = 15
IM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT = 100
IM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS = 1800
IM_COMPETITION_BATCH_SIZE = 5
IM_COMPETITION_SLOT_MAX_RETRIES = 10


IM_COMPETITION_SECTION_DEFINITIONS: list[dict[str, Any]] = [
    {"key": "IM_ADD_LESS_ABACUS", "number": 1, "title": "Section 1 - Add/Less (Abacus)"},
    {"key": "IM_ADD_LESS_VISUAL", "number": 2, "title": "Section 2 - Add/Less (Visual)"},
    {"key": "IM_MULTIPLICATION", "number": 3, "title": "Section 3 - Multiplication"},
    {"key": "IM_DIVISION", "number": 4, "title": "Section 4 - Division"},
    {"key": "IM_SQUARES", "number": 5, "title": "Section 5 - Squares"},
    {"key": "IM_BODMAS_SOLVE_EQUATION", "number": 6, "title": "Section 6 - BODMAS and Solve Equation"},
    {"key": "IM_POSITIONAL_PLACEMENT", "number": 7, "title": "Section 7 - Positional and Placement"},
    {"key": "IM_SKILL_DRILL", "number": 8, "title": "Section 8 - Skill Stacker and Concept Drill"},
]

IM_COMPETITION_SECTION_BY_KEY = {Row["key"]: Row for Row in IM_COMPETITION_SECTION_DEFINITIONS}

# Every distinct concept/title variant pulled directly from IM_CURRICULUM_MAP
# (12 lessons x 5 DPS, IM Level 4), grouped into the 8 competition sections
# confirmed with Shailesh. Generator flags (multiplicationDigits, isDecimal,
# borrowingMode, etc.) match the exact keys app.question_engine.im.operands
# reads off Config.GeneratorConfig, so competition questions use the same
# math as the real curriculum, not a reinvented approximation of it.
IM_COMPETITION_SECTION_CONCEPT_POOLS: dict[str, list[dict[str, Any]]] = {
    "IM_ADD_LESS_ABACUS": [
        {"conceptFamily": "ADD_LESS", "title": "Add/Less (Abacus)"},
        {"conceptFamily": "ADD_LESS", "title": "6 Digit Add/Less Sums (Abacus)", "explicitDigitCount": 6},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Abacus)", "isDecimal": True, "decimalPlaces": 2},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Negative Answers (Abacus)", "borrowingMode": "NEGATIVE"},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Negative/Positive Answers (Abacus)", "borrowingMode": "POSITIVE_NEGATIVE"},
    ],
    "IM_ADD_LESS_VISUAL": [
        {"conceptFamily": "ADD_LESS", "title": "Add/Less (Visual)"},
        {"conceptFamily": "ADD_LESS", "title": "Add/Less Sums (Visual)"},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Visual)", "isDecimal": True, "decimalPlaces": 2},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less Sums (Visual)", "isDecimal": True, "decimalPlaces": 2},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Negative Answers (Visual)", "borrowingMode": "NEGATIVE"},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Negative/Positive Answers (Visual)", "borrowingMode": "POSITIVE_NEGATIVE"},
    ],
    "IM_MULTIPLICATION": [
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "2D x 2D Multiplication", "multiplicationDigits": (2, 2)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "3D x 1D Multiplication", "multiplicationDigits": (3, 1)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "4D x 1D Multiplication", "multiplicationDigits": (4, 1)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "3D x 2D Multiplication", "multiplicationDigits": (3, 2)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "4D x 2D Multiplication", "multiplicationDigits": (4, 2)},
    ],
    "IM_DIVISION": [
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "3D / 1D Long Division & Estimation", "divisionDigits": (3, 1), "isLongDivisionEstimation": True},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "3D / 2D Division", "divisionDigits": (3, 2)},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "4D / 1D Long Division & Estimation", "divisionDigits": (4, 1), "isLongDivisionEstimation": True},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "4D / 2D Division", "divisionDigits": (4, 2)},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "4D / 3D Division", "divisionDigits": (4, 3)},
    ],
    "IM_SQUARES": [
        {"conceptFamily": "SQUARES", "title": "Squares"},
    ],
    "IM_BODMAS_SOLVE_EQUATION": [
        {"conceptFamily": "BODMAS", "title": "BODMAS"},
        {"conceptFamily": "BODMAS", "title": "BODMAS with Square Term", "hasSquareTerm": True},
        {"conceptFamily": "SOLVE_EQUATION", "title": "Solve the Equation"},
    ],
    "IM_POSITIONAL_PLACEMENT": [
        {"conceptFamily": "ANSWER_POSITION", "title": "Write the Number from the Given Position", "answerPositionDirection": "WRITE_FROM_POSITION", "positionRange": (-5, 5)},
        {"conceptFamily": "ANSWER_POSITION", "title": "Find the Position of the First Natural Number", "answerPositionDirection": "FIND_POSITION", "positionRange": (-4, 4)},
    ],
    "IM_SKILL_DRILL": [
        {"conceptFamily": "SKILL_STACKER", "title": "Skill Stacker"},
        {"conceptFamily": "CONCEPT_DRILL", "title": "Concept Drill"},
    ],
}


# IM-L3 competition mock structure -- its own sections/concepts, built
# directly from the IM-L3 curriculum audit in
# app/question_engine/im/curriculum_map.py's _IM_L3_MAP (see that block's
# module-level comment for the full audit trail), not adapted or scaled
# down from IM-L4's own numbers. Two confirmed, deliberate differences from
# IM-L4:
#   - Section 6 is "BODMAS" only, not "BODMAS and Solve Equation" -- Solve
#     the Equation does not exist anywhere in the IM-L3 curriculum
#     (confirmed absent across all 12 lessons), and every real IM-L3 BODMAS
#     expression uses the exact-division template
#     (bodmasTemplate="L3_EXACT_DIVISION", zero remainder), never a squared
#     term.
#   - Multiplication/division digit patterns are narrower than L4's (only
#     2Dx2D/3Dx1D/4Dx1D multiplication and 3D-4D/1D-2D division ever appear
#     in the L3 workbook -- no 3Dx2D/4Dx2D multiplication or 4D/3D division
#     at all), Skill Stacker's Times is fixed at 10 (never random, unlike
#     L4), and Concept Drill's FROM/LESS bands are the same narrow range
#     the audit found repeated identically across every L3 lesson that has
#     one.
IM_L3_COMPETITION_SECTION_DEFINITIONS: list[dict[str, Any]] = [
    {"key": "IM_L3_ADD_LESS_ABACUS", "number": 1, "title": "Section 1 - Add/Less (Abacus)"},
    {"key": "IM_L3_ADD_LESS_VISUAL", "number": 2, "title": "Section 2 - Add/Less (Visual)"},
    {"key": "IM_L3_MULTIPLICATION", "number": 3, "title": "Section 3 - Multiplication"},
    {"key": "IM_L3_DIVISION", "number": 4, "title": "Section 4 - Division"},
    {"key": "IM_L3_SQUARES", "number": 5, "title": "Section 5 - Squares"},
    {"key": "IM_L3_BODMAS", "number": 6, "title": "Section 6 - BODMAS"},
    {"key": "IM_L3_POSITIONAL_PLACEMENT", "number": 7, "title": "Section 7 - Positional and Placement"},
    {"key": "IM_L3_SKILL_DRILL", "number": 8, "title": "Section 8 - Skill Stacker and Concept Drill"},
]

IM_L3_COMPETITION_SECTION_CONCEPT_POOLS: dict[str, list[dict[str, Any]]] = {
    "IM_L3_ADD_LESS_ABACUS": [
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Abacus)", "isDecimal": True, "decimalPlaces": 2},
        {"conceptFamily": "ADD_LESS", "title": "Add/Less (Abacus)", "rowCount": 4, "magnitudeMin": 1000, "magnitudeMax": 9999},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Negative Answers (Abacus)", "borrowingMode": "NEGATIVE", "rowCount": 3, "magnitudeMin": 10000, "magnitudeMax": 99999},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Negative/Positive Answers (Abacus)", "borrowingMode": "POSITIVE_NEGATIVE", "rowCount": 3, "magnitudeMin": 10000, "magnitudeMax": 99999},
    ],
    "IM_L3_ADD_LESS_VISUAL": [
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Visual)", "isDecimal": True, "decimalPlaces": 2},
        {"conceptFamily": "ADD_LESS", "title": "Add/Less (Visual)", "rowCount": 3, "magnitudeMin": 1000, "magnitudeMax": 9999},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Add/Less Sums (Visual)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 3, "magnitudeMin": 1, "magnitudeMax": 99},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Negative Answers (Visual)", "borrowingMode": "NEGATIVE", "rowCount": 3, "magnitudeMin": 100, "magnitudeMax": 999},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Negative/Positive Answers (Visual)", "borrowingMode": "POSITIVE_NEGATIVE", "rowCount": 3, "magnitudeMin": 1000, "magnitudeMax": 9999},
    ],
    "IM_L3_MULTIPLICATION": [
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "2D x 2D Multiplication", "multiplicationDigits": (2, 2)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "3D x 1D Multiplication", "multiplicationDigits": (3, 1)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "4D x 1D Multiplication", "multiplicationDigits": (4, 1)},
    ],
    "IM_L3_DIVISION": [
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "3D / 1D Long Division & Estimation", "divisionDigits": (3, 1), "isLongDivisionEstimation": True},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "3D / 2D Division", "divisionDigits": (3, 2)},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "4D / 1D Division", "divisionDigits": (4, 1)},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "4D / 2D Division", "divisionDigits": (4, 2)},
    ],
    "IM_L3_SQUARES": [
        {"conceptFamily": "SQUARES", "title": "Squares"},
    ],
    "IM_L3_BODMAS": [
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "L3_EXACT_DIVISION", "bodmasDivisionDigits": (4, 1)},
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "L3_EXACT_DIVISION", "bodmasDivisionDigits": (3, 2)},
    ],
    "IM_L3_POSITIONAL_PLACEMENT": [
        {"conceptFamily": "ANSWER_POSITION", "title": "Write the Number from the Given Position", "answerPositionDirection": "WRITE_FROM_POSITION", "positionRange": (-4, 3)},
        {"conceptFamily": "ANSWER_POSITION", "title": "Find the Position of the First Natural Number", "answerPositionDirection": "FIND_POSITION", "positionRange": (-5, 6)},
    ],
    "IM_L3_SKILL_DRILL": [
        # 21 Dec 2026: sums follow the IM-L3 workbook (workbook_skill_drill).
        {"conceptFamily": "SKILL_STACKER", "title": "Skill Stacker"},
        {"conceptFamily": "CONCEPT_DRILL", "title": "Concept Drill"},
    ],
}


# IM-L2 competition mock structure -- its own sections/concepts, built
# directly from the IM-L2 curriculum audit in
# app/question_engine/im/curriculum_map.py's _IM_L2_MAP (IM2 Lvl 6.xlsx,
# audited 2026-07-18; see that block's module-level comment for the full
# audit trail). Confirmed with Shailesh: L2 uses only 6 sections, not L3/L4's
# 8 -- Squares and Positional/Placement are both dropped because neither
# concept has real substance in this level (Squares appears in exactly one
# section header across all 60 DPS with zero real question data behind it;
# Positional/Placement never appears anywhere in the workbook at all), so
# including either as a standalone competition section would test a concept
# the level doesn't actually teach. The remaining 6 sections cover every
# concept that genuinely exists in IM-L2:
#   - Add/Less (Abacus) and Add/Less (Visual) are split exactly like L3/L4.
#     L2's own distinguishing trait: Borrowing is ONLY ever the "positive
#     answers" variant here (borrowingMode="POSITIVE") -- L3/L4's NEGATIVE
#     and POSITIVE_NEGATIVE borrowing modes never occur in this workbook.
#   - Multiplication/Division digit patterns are narrower than even L3's:
#     multiplication never exceeds 4D x 1D (no 2Dx2D/3Dx2D pairs) and
#     division never exceeds 3D/2D (no 4D/2D, 4D/3D, and no Long Division &
#     Estimation variant anywhere) -- confirms L2 sits a full step below L3
#     on both axes.
#   - BODMAS uses the same exact-division shape as L3 (A+BxC-D/E+F, D/E
#     always exact) but with L2's own division digit pattern, (3,1), used in
#     every single BODMAS instance in the workbook (L3 varies between (4,1)
#     and (3,2)), and its own narrower A/B magnitude bands.
#   - Skill Stacker's answer formula is a plain product, ADD x TIMES -- not
#     L3/L4's ADD x 2^(TIMES-1) doubling formula (verified against multiple
#     exact answer-key matches during the audit) -- carried through here via
#     skillStackerLinear=True on every Skill Stacker pool entry. TIMES is a
#     fixed constant that steps once mid-level (5 for the first ~8 lessons,
#     6 for the last ~4), both variants included below.
IM_L2_COMPETITION_SECTION_DEFINITIONS: list[dict[str, Any]] = [
    {"key": "IM_L2_ADD_LESS_ABACUS", "number": 1, "title": "Section 1 - Add/Less (Abacus)"},
    {"key": "IM_L2_ADD_LESS_VISUAL", "number": 2, "title": "Section 2 - Add/Less (Visual)"},
    {"key": "IM_L2_MULTIPLICATION", "number": 3, "title": "Section 3 - Multiplication"},
    {"key": "IM_L2_DIVISION", "number": 4, "title": "Section 4 - Division"},
    {"key": "IM_L2_BODMAS", "number": 5, "title": "Section 5 - BODMAS"},
    {"key": "IM_L2_SKILL_DRILL", "number": 6, "title": "Section 6 - Concept Drill"},
]

IM_L2_COMPETITION_SECTION_CONCEPT_POOLS: dict[str, list[dict[str, Any]]] = {
    "IM_L2_ADD_LESS_ABACUS": [
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Abacus)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 4, "magnitudeMin": 10, "magnitudeMax": 246},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Abacus)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 6, "magnitudeMin": 10, "magnitudeMax": 89},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Abacus)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 4, "magnitudeMin": 31, "magnitudeMax": 3769},
        {"conceptFamily": "ADD_LESS", "title": "Add/Less (Abacus)", "rowCount": 4, "magnitudeMin": 1000, "magnitudeMax": 9999},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Positive Answers (Abacus)", "borrowingMode": "POSITIVE", "rowCount": 3, "magnitudeMin": 1000, "magnitudeMax": 9999},
    ],
    "IM_L2_ADD_LESS_VISUAL": [
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Visual)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 4, "magnitudeMin": 1, "magnitudeMax": 9},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Visual)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 6, "magnitudeMin": 10, "magnitudeMax": 90},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Visual)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 6, "magnitudeMin": 0, "magnitudeMax": 4},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Positive Answers (Visual)", "borrowingMode": "POSITIVE", "rowCount": 3, "magnitudeMin": 100, "magnitudeMax": 999},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Positive Answers (Visual)", "borrowingMode": "POSITIVE", "rowCount": 3, "magnitudeMin": 400, "magnitudeMax": 1999},
    ],
    "IM_L2_MULTIPLICATION": [
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "2D x 1D Multiplication", "multiplicationDigits": (2, 1)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "3D x 1D Multiplication", "multiplicationDigits": (3, 1)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "4D x 1D Multiplication", "multiplicationDigits": (4, 1)},
    ],
    "IM_L2_DIVISION": [
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "3D / 1D Division", "divisionDigits": (3, 1)},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "3D / 2D Division", "divisionDigits": (3, 2)},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "4D / 1D Division", "divisionDigits": (4, 1)},
    ],
    "IM_L2_BODMAS": [
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "EXACT_DIVISION_TEMPLATE", "bodmasDivisionDigits": (3, 1)},
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "EXACT_DIVISION_TEMPLATE", "bodmasDivisionDigits": (3, 1), "bodmasMultiplierLeftRange": (20, 99)},
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "EXACT_DIVISION_TEMPLATE", "bodmasDivisionDigits": (3, 1), "bodmasAdditiveRange": (60, 99)},
    ],
    "IM_L2_SKILL_DRILL": [
        # 21 Dec 2026 (Shailesh): every sum follows the IM-L2 workbook
        # (workbook_skill_drill); Add x Times is "Concept Drill (Abacus)".
        {"conceptFamily": "SKILL_STACKER", "title": "Concept Drill (Abacus)", "skillStackerLinear": True, "skillStackerMethod": "ABACUS"},
        {"conceptFamily": "SKILL_STACKER", "title": "Concept Drill (Abacus)", "skillStackerLinear": True, "skillStackerMethod": "ABACUS"},
        {"conceptFamily": "CONCEPT_DRILL", "title": "Concept Drill"},
        {"conceptFamily": "CONCEPT_DRILL", "title": "Concept Drill"},
    ],
}


# IM-L1 (IM1 Lvl 5.xlsx, "Level - 5" images)
#
# Built from the same cell-by-cell + programmatic re-verification audit as
# curriculum_map.py's _IM_L1_MAP (2026-07-21) -- see that map's module-level
# comment for the full level-wide findings (multiplication/division ceiling,
# no Borrowing, no Squares/Solve Equation/Answer Position, two real BODMAS
# shapes, Skill Stacker/Concept Drill placement). Section structure confirmed
# directly with Shailesh: 6 sections, every pool below drawing on the actual
# range of patterns measured across the level's 60 DPS (not a single narrow
# config standing in for the whole section), the same pooling discipline
# IM_L2_COMPETITION_SECTION_CONCEPT_POOLS already uses. Multiplication/division
# entries automatically get the shared _IsTrivial() guard (operands.py) that
# blocks 0/1/10/100/... on every generated question, including inside BODMAS's
# embedded division term -- confirmed via the same trivial-operand stress pass
# run for every other IM level's mock registry.
IM_L1_COMPETITION_SECTION_DEFINITIONS: list[dict[str, Any]] = [
    {"key": "IM_L1_ADD_LESS_ABACUS", "number": 1, "title": "Section 1 - Add/Less (Abacus)"},
    {"key": "IM_L1_ADD_LESS_VISUAL", "number": 2, "title": "Section 2 - Add/Less (Visual)"},
    {"key": "IM_L1_MULTIPLICATION", "number": 3, "title": "Section 3 - Multiplication"},
    {"key": "IM_L1_DIVISION", "number": 4, "title": "Section 4 - Division"},
    {"key": "IM_L1_BODMAS", "number": 5, "title": "Section 5 - BODMAS"},
    {"key": "IM_L1_SKILL_DRILL", "number": 6, "title": "Section 6 - Concept Drill"},
]

IM_L1_COMPETITION_SECTION_CONCEPT_POOLS: dict[str, list[dict[str, Any]]] = {
    "IM_L1_ADD_LESS_ABACUS": [
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Abacus)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 4, "magnitudeMin": 0, "magnitudeMax": 9},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal (Abacus)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 3, "magnitudeMin": 1, "magnitudeMax": 5},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Add/Less (Abacus)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 4, "magnitudeMin": 2, "magnitudeMax": 42},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Abacus)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 4, "magnitudeMin": 3, "magnitudeMax": 83},
        {"conceptFamily": "ADD_LESS", "title": "Add/Less (Abacus)", "rowCount": 4, "magnitudeMin": 1000, "magnitudeMax": 9999},
        {"conceptFamily": "ADD_LESS", "title": "Add/Less (Abacus)", "rowCount": 3, "magnitudeMin": 1985, "magnitudeMax": 16529},
        {"conceptFamily": "ADD_LESS", "title": "Add/Less (Abacus)", "rowCount": 3, "magnitudeMin": 1064, "magnitudeMax": 32098},
    ],
    "IM_L1_ADD_LESS_VISUAL": [
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Number Add/Less (Visual)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 6, "magnitudeMin": 0, "magnitudeMax": 1},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Add/Less (Visual)", "isDecimal": True, "decimalPlaces": 2, "rowCount": 6, "magnitudeMin": 10, "magnitudeMax": 90},
        {"conceptFamily": "ADD_LESS", "title": "Add/Less (Visual)", "rowCount": 3, "magnitudeMin": 100, "magnitudeMax": 750},
        {"conceptFamily": "ADD_LESS", "title": "Add /Less (Visual)", "rowCount": 3, "magnitudeMin": 10, "magnitudeMax": 450},
        {"conceptFamily": "ADD_LESS", "title": "Add / Less (Visual)", "rowCount": 3, "magnitudeMin": 10, "magnitudeMax": 900},
    ],
    "IM_L1_MULTIPLICATION": [
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "2D x 1D Multiplication", "multiplicationDigits": (2, 1)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "3D x 1D Multiplication", "multiplicationDigits": (3, 1)},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "4D x 1D Multiplication", "multiplicationDigits": (4, 1)},
    ],
    "IM_L1_DIVISION": [
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "3D / 1D Division", "divisionDigits": (3, 1)},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "4D / 1D Division", "divisionDigits": (4, 1)},
    ],
    "IM_L1_BODMAS": [
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "IM_L1_NO_DIVISION_TEMPLATE",
         "bodmasAdditiveRange": (60, 105), "bodmasMultiplierLeftRange": (10, 90), "bodmasMultiplierRightRange": (2, 8),
         "bodmasTailAddRange": (15, 360), "bodmasTailSubRange": (15, 360)},
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "IM_L1_NO_DIVISION_TEMPLATE",
         "bodmasAdditiveRange": (30, 90), "bodmasMultiplierLeftRange": (10, 90), "bodmasMultiplierRightRange": (2, 8),
         "bodmasTailAddRange": (15, 100), "bodmasTailSubRange": (15, 100)},
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "IM_L1_DIVISION_TEMPLATE",
         "bodmasAdditiveRange": (55, 100), "bodmasMultiplierLeftRange": (20, 55), "bodmasMultiplierRightRange": (4, 9),
         "bodmasTailAddRange": (20, 90), "bodmasTailSubRange": (20, 90), "bodmasDivisionDigits": (2, 1)},
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "IM_L1_DIVISION_TEMPLATE",
         "bodmasAdditiveRange": (200, 400), "bodmasMultiplierLeftRange": (25, 95), "bodmasMultiplierRightRange": (4, 9),
         "bodmasTailAddRange": (50, 450), "bodmasTailSubRange": (50, 350), "bodmasDivisionDigits": (3, 1)},
        {"conceptFamily": "BODMAS", "title": "BODMAS", "bodmasTemplate": "IM_L1_DIVISION_TEMPLATE",
         "bodmasAdditiveRange": (70, 520), "bodmasMultiplierLeftRange": (55, 95), "bodmasMultiplierRightRange": (5, 8),
         "bodmasTailAddRange": (75, 260), "bodmasTailSubRange": (30, 350), "bodmasDivisionDigits": (2, 1)},
    ],
    "IM_L1_SKILL_DRILL": [
        # 21 Dec 2026 (Shailesh): every sum follows the IM-L1 workbook
        # (app.question_engine.workbook_skill_drill), spread across the
        # level's lessons. The workbook's Add x Times is "Concept Drill
        # (Abacus)": 5-digit numbers x 5/6 on the abacus.
        {"conceptFamily": "SKILL_STACKER", "title": "Concept Drill (Abacus)", "skillStackerLinear": True, "skillStackerMethod": "ABACUS"},
        {"conceptFamily": "SKILL_STACKER", "title": "Concept Drill (Abacus)", "skillStackerLinear": True, "skillStackerMethod": "ABACUS"},
        {"conceptFamily": "SKILL_STACKER", "title": "Concept Drill (Abacus)", "skillStackerLinear": True, "skillStackerMethod": "ABACUS"},
        {"conceptFamily": "CONCEPT_DRILL", "title": "Concept Drill"},
        {"conceptFamily": "CONCEPT_DRILL", "title": "Concept Drill"},
        {"conceptFamily": "CONCEPT_DRILL", "title": "Concept Drill"},
    ],
}


# IM competition mocks are designed level by level, not module-wide -- each
# IM level (L1-L4) gets its own distinct set of sections and concepts, so
# there is no single "IM section structure" that generically applies to
# every level. IM_COMPETITION_LEVEL_REGISTRY is the single source of truth
# for which levels currently have a defined mock structure; generation code
# must resolve a level's structure through _ImCompetitionLevelConfig() below
# rather than referencing IM_COMPETITION_SECTION_DEFINITIONS/
# IM_COMPETITION_SECTION_CONCEPT_POOLS directly, so that requesting a mock
# for a level that hasn't been configured yet fails loudly with a clear error
# instead of silently generating another level's content under a different
# level's name. To add a new level, add its own entry here with that level's
# own sections/concepts -- do not extend an existing level's.
IM_COMPETITION_LEVEL_REGISTRY: dict[str, dict[str, Any]] = {
    "IM-L4": {
        "sectionDefinitions": IM_COMPETITION_SECTION_DEFINITIONS,
        "sectionConceptPools": IM_COMPETITION_SECTION_CONCEPT_POOLS,
    },
    "IM-L3": {
        "sectionDefinitions": IM_L3_COMPETITION_SECTION_DEFINITIONS,
        "sectionConceptPools": IM_L3_COMPETITION_SECTION_CONCEPT_POOLS,
    },
    "IM-L2": {
        "sectionDefinitions": IM_L2_COMPETITION_SECTION_DEFINITIONS,
        "sectionConceptPools": IM_L2_COMPETITION_SECTION_CONCEPT_POOLS,
    },
    "IM-L1": {
        "sectionDefinitions": IM_L1_COMPETITION_SECTION_DEFINITIONS,
        "sectionConceptPools": IM_L1_COMPETITION_SECTION_CONCEPT_POOLS,
    },
}


def _ImCompetitionLevelConfig(LevelRecord: Level) -> dict[str, Any]:
    LevelCode = str(getattr(LevelRecord, "level_code", "") or "")
    Config = IM_COMPETITION_LEVEL_REGISTRY.get(LevelCode)
    if Config is None:
        api_error(
            400,
            "IM_COMPETITION_LEVEL_NOT_CONFIGURED",
            f"No mock section structure has been defined yet for IM level '{LevelCode}'. "
            "IM mocks are designed level by level — add this level's own sections and "
            "concept pools to IM_COMPETITION_LEVEL_REGISTRY before generating mocks for it.",
            {"levelCode": LevelCode, "configuredLevels": sorted(IM_COMPETITION_LEVEL_REGISTRY.keys())},
        )
    return Config


MM_COMPETITION_SECTION_DEFINITIONS: list[dict[str, Any]] = [
    {
        "key": "MM_ABACUS_ADD_LESS",
        "number": 1,
        "title": "Section 1 - Add/Less (Abacus)",
    },
    {
        "key": "MM_VISUAL_ADD_LESS",
        "number": 2,
        "title": "Section 2 - Add/Less (Visual)",
    },
    {
        "key": "MM_MULTIPLICATION",
        "number": 3,
        "title": "Section 3 - Multiplication",
    },
    {
        "key": "MM_DIVISION",
        "number": 4,
        "title": "Section 4 - Division",
    },
    {
        "key": "MM_POSITIONAL_PLACEMENT",
        "number": 5,
        "title": "Section 5 - Positional & Placement",
    },
    {
        "key": "MM_SQUARES_ROOTS",
        "number": 6,
        "title": "Section 6 - Squares and Square Roots",
    },
    {
        "key": "MM_CUBES_ROOTS",
        "number": 7,
        "title": "Section 7 - Cubes and Cube Roots",
    },
    {
        "key": "MM_BODMAS_PERCENTAGE",
        "number": 8,
        "title": "Section 8 - BODMAS, Solve Equation, Add/Less Percentage",
    },
    {
        "key": "MM_FINANCIAL",
        "number": 9,
        "title": "Section 9 - Profit/Loss, Simple Interest, Selling Price",
    },
    {
        "key": "MM_SKILL_DRILL",
        "number": 10,
        "title": "Section 10 - Skill Stacker, Concept Drill",
    },
]

MM_COMPETITION_SECTION_BY_KEY = {Row["key"]: Row for Row in MM_COMPETITION_SECTION_DEFINITIONS}


def _CompetitionSectionDisplayTitle(SectionDefinition: dict[str, Any], DisplayNumber: int | None = None) -> str:
    Number = DisplayNumber if DisplayNumber is not None else SectionDefinition["number"]
    return f"Section {Number} - {SectionDefinition['title'].split(' - ', 1)[-1]}"


def _DecorateCompetitionSectionQuestion(Question: dict[str, Any], SectionKey: str, SectionDefinition: dict[str, Any], DisplayNumber: int | None = None) -> dict[str, Any]:
    Number = DisplayNumber if DisplayNumber is not None else SectionDefinition["number"]
    DecoratedQuestion = dict(Question)
    Metadata = DecoratedQuestion.get("metadata") if isinstance(DecoratedQuestion.get("metadata"), dict) else {}
    Metadata = dict(Metadata)
    Metadata.update({
        "competitionSectionKey": SectionKey,
        "competitionSectionNumber": Number,
        # Both title fields are rebuilt with the (possibly renumbered) Number
        # baked in, not SectionDefinition["title"] verbatim -- that raw
        # string has the section's ORIGINAL static number embedded in its
        # own text (e.g. "Section 7 - Positional and Placement"), so once a
        # section gets renumbered to close a gap, using the raw title would
        # silently show the stale number in the text even though
        # competitionSectionNumber itself is correct. competitionSectionTitle
        # specifically is what ends up persisted as
        # CompetitionMockQuestion.section_title -- the field every
        # downstream screen (results, instructions, exam-taking) actually
        # reads -- so it has to carry the corrected number too, not just the
        # separate "display title" field.
        "competitionSectionTitle": _CompetitionSectionDisplayTitle(SectionDefinition, Number),
        "competitionSectionDisplayTitle": _CompetitionSectionDisplayTitle(SectionDefinition, Number),
        "competitionSectionLocked": True,
    })
    DecoratedQuestion["metadata"] = Metadata
    return DecoratedQuestion


MM_DEFAULT_SECTION_COUNT_FLOOR = 0

MM_COMPETITION_SECTION_CONCEPT_POOLS: dict[str, list[dict[str, Any]]] = {
    "MM_ABACUS_ADD_LESS": [
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Sums with Positive and Negative Answers"},
        {"conceptFamily": "ADD_LESS", "title": "Mixed Digit Add-Less"},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Add-Less"},
        {"conceptFamily": "INTEGERS", "title": "Integers Add-Less"},
        {"conceptFamily": "ADD_LESS", "title": "4 Digit Number Add-Less"},
        {"conceptFamily": "ADD_LESS", "title": "2 Digit Number Add-Less (Fast Visualisation)"},
    ],
    "MM_VISUAL_ADD_LESS": [
        {"conceptFamily": "ADD_LESS", "title": "2 Digit Number Add-Less (Fast Visualisation)"},
        {"conceptFamily": "DECIMAL_ADD_LESS", "title": "Decimal Add-Less (Visual)"},
        {"conceptFamily": "INTEGERS", "title": "Integers Add-Less (Visual)"},
        {"conceptFamily": "ADD_LESS", "title": "Borrowing Add-Less (Visual)"},
        {"conceptFamily": "ADD_LESS", "title": "Mixed Digit Add-Less (Visual)"},
    ],
    "MM_MULTIPLICATION": [
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "2D × 2D Multiplication"},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "3D × 2D Multiplication"},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "3D × 3D Multiplication"},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "4D × 2D Multiplication"},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "4D × 3D Multiplication"},
        {"conceptFamily": "WHOLE_NUMBER_MULTIPLICATION", "title": "5D × 2D Multiplication"},
        {"conceptFamily": "DECIMAL_MULTIPLICATION", "title": "2D × 2D Decimal Multiplication"},
        {"conceptFamily": "DECIMAL_MULTIPLICATION", "title": "3D × 2D Decimal Multiplication"},
        {"conceptFamily": "DECIMAL_MULTIPLICATION", "title": "3D × 3D Decimal Multiplication"},
        {"conceptFamily": "DECIMAL_MULTIPLICATION", "title": "4D × 2D Decimal Multiplication"},
    ],
    "MM_DIVISION": [
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "3D ÷ 2D Division"},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "4D ÷ 2D Division"},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "5D ÷ 2D Division"},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "5D ÷ 3D Division"},
        {"conceptFamily": "WHOLE_NUMBER_DIVISION", "title": "6D ÷ 3D Division"},
        {"conceptFamily": "DECIMAL_DIVISION", "title": "3D ÷ 2D Decimal Division"},
        {"conceptFamily": "DECIMAL_DIVISION", "title": "4D ÷ 2D Decimal Division"},
        {"conceptFamily": "DECIMAL_DIVISION", "title": "5D ÷ 2D Decimal Division"},
        {"conceptFamily": "DECIMAL_DIVISION", "title": "5D ÷ 3D Decimal Division"},
        {"conceptFamily": "DECIMAL_DIVISION", "title": "6D ÷ 3D Decimal Division"},
    ],
    "MM_POSITIONAL_PLACEMENT": [
        {"conceptFamily": "ANSWER_POSITION", "title": "Find Position of the First Natural Number"},
        {"conceptFamily": "ANSWER_POSITION", "title": "Write Number From Given Position"},
        {"conceptFamily": "ANSWER_POSITION", "title": "Decimal Multiplication Answer Position"},
    ],
    "MM_SQUARES_ROOTS": [
        {"conceptFamily": "SQUARES", "title": "Squares"},
        {"conceptFamily": "SQUARE_ROOT", "title": "Square Root 5 Digit Number"},
        {"conceptFamily": "SQUARE_ROOT", "title": "Square Root 4 Digit Number"},
        {"conceptFamily": "SQUARE_ROOT", "title": "Square Root 3 & 4 Digit Number"},
    ],
    "MM_CUBES_ROOTS": [
        {"conceptFamily": "CUBES", "title": "Cubes"},
        {"conceptFamily": "CUBE_ROOT", "title": "Cube Root 6 Digit Number"},
        {"conceptFamily": "CUBE_ROOT", "title": "Cube Root 5 Digit Number"},
        {"conceptFamily": "CUBE_ROOT", "title": "Cube Root 4 Digit Number"},
    ],
    "MM_BODMAS_PERCENTAGE": [
        {"conceptFamily": "BODMAS", "title": "BODMAS Competition Challenge"},
        {"conceptFamily": "BODMAS", "title": "BODMAS Square Root Decimal Percentage Challenge"},
        {"conceptFamily": "SOLVE_EQUATION", "title": "Solve Equation Competition Challenge"},
        {"conceptFamily": "PERCENTAGE_ADD_LESS", "title": "Add-Less Percentage Challenge"},
        {"conceptFamily": "PERCENTAGE_ADD_LESS", "title": "Less Percentage Challenge"},
        {"conceptFamily": "PERCENTAGE_ADD_LESS", "title": "Add Percentage Challenge"},
    ],
    "MM_FINANCIAL": [
        {"conceptFamily": "PROFIT_LOSS", "title": "Find Profit"},
        {"conceptFamily": "PROFIT_LOSS", "title": "Find Loss"},
        {"conceptFamily": "PROFIT_LOSS", "title": "Find Profit %"},
        {"conceptFamily": "PROFIT_LOSS", "title": "Find Loss %"},
        {"conceptFamily": "SIMPLE_INTEREST", "title": "Simple Interest"},
        {"conceptFamily": "FIND_SELLING_PRICE", "title": "Selling Price"},
        {"conceptFamily": "FIND_COST_PRICE", "title": "Cost Price"},
    ],
    "MM_SKILL_DRILL": [
        {"conceptFamily": "SKILL_STACKER", "title": "Skill Stacker"},
        {"conceptFamily": "CONCEPT_DRILL", "title": "Concept Drill"},
    ],
}


MM_COMPETITION_CHALLENGE_LESSON_FLOORS: dict[str, int] = {
    "MM_ABACUS_ADD_LESS": 20,
    "MM_VISUAL_ADD_LESS": 20,
    "MM_MULTIPLICATION": 18,
    "MM_DIVISION": 18,
    "MM_POSITIONAL_PLACEMENT": 20,
    "MM_SQUARES_ROOTS": 24,
    "MM_CUBES_ROOTS": 24,
    "MM_BODMAS_PERCENTAGE": 27,
    "MM_FINANCIAL": 20,
    "MM_SKILL_DRILL": 20,
}


MM_COMPETITION_BATCH_SIZE = 5


MM_COMPETITION_ORDERED_CONCEPT_GROUPS: dict[str, list[list[str]]] = {
    "MM_ABACUS_ADD_LESS": [
        ["Borrowing Sums with Positive and Negative Answers"],
        ["Mixed Digit Add-Less"],
        ["Decimal Add-Less"],
        ["Integers Add-Less"],
        ["4 Digit Number Add-Less"],
        ["2 Digit Number Add-Less (Fast Visualisation)"],
    ],
    "MM_VISUAL_ADD_LESS": [
        ["2 Digit Number Add-Less (Fast Visualisation)"],
        ["Decimal Add-Less (Visual)"],
        ["Integers Add-Less (Visual)"],
        ["Borrowing Add-Less (Visual)"],
        ["Mixed Digit Add-Less (Visual)"],
    ],
    "MM_MULTIPLICATION": [
        ["2D × 2D Multiplication"],
        ["3D × 2D Multiplication"],
        ["3D × 3D Multiplication"],
        ["4D × 2D Multiplication"],
        ["4D × 3D Multiplication"],
        ["5D × 2D Multiplication"],
        ["2D × 2D Decimal Multiplication"],
        ["3D × 2D Decimal Multiplication"],
        ["3D × 3D Decimal Multiplication"],
        ["4D × 2D Decimal Multiplication"],
    ],
    "MM_DIVISION": [
        ["3D ÷ 2D Division"],
        ["4D ÷ 2D Division"],
        ["5D ÷ 2D Division"],
        ["5D ÷ 3D Division"],
        ["6D ÷ 3D Division"],
        ["3D ÷ 2D Decimal Division"],
        ["4D ÷ 2D Decimal Division"],
        ["5D ÷ 2D Decimal Division"],
        ["5D ÷ 3D Decimal Division"],
        ["6D ÷ 3D Decimal Division"],
    ],
    "MM_POSITIONAL_PLACEMENT": [
        ["Find Position of the First Natural Number"],
        ["Write Number From Given Position"],
        ["Decimal Multiplication Answer Position"],
    ],
    "MM_SQUARES_ROOTS": [
        ["Squares"],
        ["Square Root 5 Digit Number"],
        ["Square Root 4 Digit Number"],
        ["Square Root 3 & 4 Digit Number"],
    ],
    "MM_CUBES_ROOTS": [
        ["Cubes"],
        ["Cube Root 6 Digit Number"],
        ["Cube Root 5 Digit Number"],
        ["Cube Root 4 Digit Number"],
    ],
    "MM_BODMAS_PERCENTAGE": [
        ["BODMAS Competition Challenge"],
        ["BODMAS Square Root Decimal Percentage Challenge"],
        ["Solve Equation Competition Challenge"],
        ["Add Percentage Challenge"],
        ["Less Percentage Challenge"],
        ["Add-Less Percentage Challenge"],
    ],
    "MM_FINANCIAL": [
        ["Find Profit"],
        ["Find Loss"],
        ["Find Profit %"],
        ["Find Loss %"],
        ["Simple Interest"],
        ["Selling Price"],
        ["Cost Price"],
    ],
    "MM_SKILL_DRILL": [
        ["Skill Stacker"],
        ["Concept Drill"],
    ],
}


# Same reasoning as IM_COMPETITION_LEVEL_REGISTRY above: MM only has one live
# level today (MM-L1), but the section/concept/challenge-lesson structure
# below is that level's own curated content, not a generic formula. Keying it
# by level_code and resolving it only through _MmCompetitionLevelConfig()
# means that if a second MM level is ever added without its own registry
# entry, generation fails loudly instead of quietly reusing MM-L1's sections.
MM_COMPETITION_LEVEL_REGISTRY: dict[str, dict[str, Any]] = {
    "MM-L1": {
        "sectionDefinitions": MM_COMPETITION_SECTION_DEFINITIONS,
        "sectionConceptPools": MM_COMPETITION_SECTION_CONCEPT_POOLS,
        "challengeLessonFloors": MM_COMPETITION_CHALLENGE_LESSON_FLOORS,
        "orderedConceptGroups": MM_COMPETITION_ORDERED_CONCEPT_GROUPS,
        "sectionByKey": MM_COMPETITION_SECTION_BY_KEY,
    },
}


def _MmCompetitionLevelConfig(LevelRecord: Level) -> dict[str, Any]:
    LevelCode = str(getattr(LevelRecord, "level_code", "") or "")
    Config = MM_COMPETITION_LEVEL_REGISTRY.get(LevelCode)
    if Config is None:
        api_error(
            400,
            "MM_COMPETITION_LEVEL_NOT_CONFIGURED",
            f"No mock section structure has been defined yet for MM level '{LevelCode}'. "
            "Add this level's own sections, concept pools, and challenge-lesson floors to "
            "MM_COMPETITION_LEVEL_REGISTRY before generating mocks for it.",
            {"levelCode": LevelCode, "configuredLevels": sorted(MM_COMPETITION_LEVEL_REGISTRY.keys())},
        )
    return Config


def _MmCompetitionOrderedConceptSchedule(SectionKey: str, ConceptPool: list[dict[str, Any]], RequiredCount: int, OrderedConceptGroups: dict[str, list[list[str]]]) -> list[dict[str, Any]] | None:
    """Return a section-internal ordered concept schedule for MM competition mocks.

    Students are trained to solve one concept family at a time inside a section.
    For mixed competition sections, keep the questions grouped in the same
    predictable training order while preserving the section's total count.
    """
    Groups = OrderedConceptGroups.get(SectionKey)
    if not Groups or RequiredCount <= 0:
        return None

    SpecByTitle = {str(Spec.get("title") or ""): Spec for Spec in ConceptPool}
    ResolvedGroups: list[list[dict[str, Any]]] = []
    for Group in Groups:
        Resolved = [SpecByTitle[Title] for Title in Group if Title in SpecByTitle]
        if Resolved:
            ResolvedGroups.append(Resolved)

    if not ResolvedGroups:
        return None

    Base = RequiredCount // len(ResolvedGroups)
    Remainder = RequiredCount % len(ResolvedGroups)
    Schedule: list[dict[str, Any]] = []
    for GroupIndex, GroupSpecs in enumerate(ResolvedGroups):
        GroupCount = Base + (1 if GroupIndex < Remainder else 0)
        for LocalIndex in range(GroupCount):
            Schedule.append(GroupSpecs[LocalIndex % len(GroupSpecs)])
    return Schedule


def _MmCompetitionChallengeLessons(Lessons: list[Lesson], SectionKey: str, ChallengeLessonFloors: dict[str, int]) -> list[Lesson]:
    if not Lessons:
        return []
    MinimumLessonNumber = ChallengeLessonFloors.get(SectionKey, 20)
    ChallengeLessons = [
        LessonRecord
        for LessonRecord in Lessons
        if int(getattr(LessonRecord, "lesson_number", 1) or 1) >= MinimumLessonNumber
    ]
    return ChallengeLessons or Lessons


def _MmCompetitionOrderedCandidates(Questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prefer the later/difficult generated rows inside the MM section generator.

    Normal MM practice sheets intentionally progress from warm-up to challenge.
    Competition mocks should draw from the challenge end of that same generator
    without changing DPS/Learning Path behaviour, so we consume generated rows
    in reverse question order.
    """
    return list(reversed(Questions))


def _DecimalOrIntFromAny(Value: Any) -> Decimal | None:
    try:
        Clean = str(Value).strip().replace(",", "")
        if Clean in {"", "+", "-", "−"}:
            return None
        return Decimal(Clean.replace("−", "-"))
    except Exception:
        return None


def _FormatCompetitionNumber(Value: Decimal) -> str:
    return _PlainDecimalText(Value) if "_PlainDecimalText" in globals() else str(Value.normalize())


def _MmCompetitionIsAddLessStack(Question: dict[str, Any]) -> bool:
    Operands = Question.get("operands") or []
    Operators = Question.get("operators") or []
    if not isinstance(Operands, list) or not Operands:
        return False
    if Operators and any(str(Operator or "").strip() not in {"", "+", "-", "−"} for Operator in Operators):
        return False
    return all(_DecimalOrIntFromAny(Operand) is not None for Operand in Operands)


def _MmCompetitionStackAnswer(Operands: list[Any], Operators: list[Any]) -> Decimal:
    Total = Decimal("0")
    for Index, Operand in enumerate(Operands):
        Value = _DecimalOrIntFromAny(Operand)
        if Value is None:
            continue
        RawOperator = str(Operators[Index] if Index < len(Operators) else "").strip()
        if Index > 0 and RawOperator in {"-", "−"}:
            Total -= abs(Value)
        else:
            Total += Value
    return Total


def _MmCompetitionSmartNumericOptions(CorrectAnswer: Decimal, Seed: str) -> list[dict[str, Any]]:
    Rng = random.Random(Seed)
    IsDecimal = CorrectAnswer != CorrectAnswer.to_integral_value()
    Quantum = Decimal("0.01") if IsDecimal else Decimal("1")
    BaseOffsets = [Decimal("1"), Decimal("2"), Decimal("3"), Decimal("5")]
    if IsDecimal:
        BaseOffsets = [Decimal("0.10"), Decimal("0.20"), Decimal("0.50"), Decimal("1.00")]
    Distractors: list[str] = []
    for Offset in BaseOffsets + [Offset * -1 for Offset in BaseOffsets]:
        Candidate = CorrectAnswer + Offset
        if IsDecimal:
            Candidate = Candidate.quantize(Quantum, rounding=ROUND_HALF_UP)
        CandidateText = _PlainDecimalText(Candidate)
        if CandidateText != _PlainDecimalText(CorrectAnswer) and CandidateText not in Distractors:
            Distractors.append(CandidateText)
        if len(Distractors) >= 3:
            break
    Values = [_PlainDecimalText(CorrectAnswer)] + Distractors[:3]
    Rng.shuffle(Values)
    Labels = ["A", "B", "C", "D"]
    return [
        {"label": Labels[Index], "value": Value, "is_correct": Value == _PlainDecimalText(CorrectAnswer), "display_order": Index + 1}
        for Index, Value in enumerate(Values)
    ]


def _DigitRange(Digits: int) -> tuple[int, int]:
    Digits = max(1, int(Digits or 1))
    return (10 ** (Digits - 1), (10 ** Digits) - 1)


def _MultiplicationPairForBodmasPattern(Rng: random.Random, LeftDigits: int, RightDigits: int) -> tuple[int, int]:
    LeftMin, LeftMax = _DigitRange(LeftDigits)
    RightMin, RightMax = _DigitRange(RightDigits)
    return Rng.randint(LeftMin, LeftMax), Rng.randint(RightMin, RightMax)


def _DivisiblePairForBodmasPattern(Rng: random.Random, DividendDigits: int, DivisorDigits: int) -> tuple[int, int, int]:
    DividendMin, DividendMax = _DigitRange(DividendDigits)
    DivisorMin, DivisorMax = _DigitRange(DivisorDigits)
    for _ in range(160):
        Divisor = Rng.randint(DivisorMin, DivisorMax)
        MinQuotient = max(2, (DividendMin + Divisor - 1) // Divisor)
        MaxQuotient = max(MinQuotient, DividendMax // Divisor)
        if MaxQuotient < MinQuotient:
            continue
        Quotient = Rng.randint(MinQuotient, MaxQuotient)
        Dividend = Divisor * Quotient
        if DividendMin <= Dividend <= DividendMax:
            return Dividend, Divisor, Quotient
    # Deterministic fallbacks preserve exact displayed digit patterns.
    if DividendDigits == 3 and DivisorDigits == 3:
        return 936, 312, 3
    if DividendDigits == 4 and DivisorDigits == 3:
        return 8736, 312, 28
    return _DivisiblePairForBodmas(Rng)


def _SignedTermText(Value: int) -> str:
    return f"({Value})" if Value < 0 else str(Value)


def _BuildMmCompetitionSolveEquationChallengeQuestion(*, Seed: str, VariantIndex: int = 0) -> dict[str, Any]:
    """Generate competition-only Solve Equation questions.

    This keeps the workbook-approved signed-integer arithmetic convention:
    two or three numbers only, single-digit or double-digit values only, and
    plus/minus operations only. Competition difficulty comes from signed values
    and subtraction of negatives, not from unsupported algebra or oversized terms.
    """
    Rng = random.Random(Seed)
    TermCount = 3 if VariantIndex % 3 != 0 else 2
    Values: list[int] = []
    Operators: list[str] = []

    for Index in range(TermCount):
        Magnitude = Rng.choice([
            Rng.randint(3, 9),
            Rng.randint(11, 49),
            Rng.randint(50, 99),
        ])
        Sign = -1 if Rng.random() < 0.45 else 1
        Values.append(Sign * Magnitude)
        if Index > 0:
            Operators.append(Rng.choice(["+", "-", "+", "-"]))

    # Ensure the expression is not a plain all-positive warm-up.
    if all(Value > 0 for Value in Values):
        Values[-1] = -Values[-1]

    # Keep a controlled mix of subtraction-of-negative cases across generated
    # rows, while still respecting the 2-3 term workbook convention.
    if TermCount == 3 and VariantIndex % 2 == 1:
        Operators[1] = "-"
        Values[2] = -abs(Values[2])

    Answer = Decimal(Values[0])
    ExpressionParts = [_SignedTermText(Values[0])]
    for Operator, Value in zip(Operators, Values[1:]):
        ExpressionParts.append(Operator)
        ExpressionParts.append(_SignedTermText(Value))
        if Operator == "-":
            Answer -= Decimal(Value)
        else:
            Answer += Decimal(Value)

    Expression = " ".join(ExpressionParts) + " = ?"
    CorrectAnswer = _PlainDecimalText(Answer)
    return {
        "question_number": 1,
        "display_type": "EXPRESSION_WORKSHEET",
        "question_text": Expression,
        "operands": Values,
        "operators": ["+"] + Operators,
        "correct_answer": CorrectAnswer,
        "options": _MmCompetitionSmartNumericOptions(Answer, Seed),
        "difficulty": "COMPETITION_CHALLENGE",
        "seed": Seed,
        "metadata": {
            "conceptFamily": "SOLVE_EQUATION",
            "competitionConceptKey": "Solve Equation Competition Challenge",
            "competitionSolveEquationProfile": "SIGNED_INTEGER_2_TO_3_TERM_WORKBOOK_STYLE",
            "maxTermCount": 3,
            "maxTermDigits": 2,
            "unsupportedAlgebraUsed": False,
        },
    }

def _PerfectSquareAtOrBelow(MaxValue: int, Rng: random.Random, MinimumRoot: int = 12) -> tuple[int, int]:
    Root = Rng.randint(MinimumRoot, max(MinimumRoot, int(MaxValue ** 0.5)))
    return Root * Root, Root


def _PerfectCubeAtOrBelow(MaxValue: int, Rng: random.Random, MinimumRoot: int = 8) -> tuple[int, int]:
    Roots = [Value for Value in range(MinimumRoot, 22) if Value ** 3 <= MaxValue]
    Root = Rng.choice(Roots or [MinimumRoot])
    return Root ** 3, Root


def _DivisiblePairForBodmas(Rng: random.Random, *, MinDivisor: int = 12, MaxDivisor: int = 96, MinQuotient: int = 18, MaxQuotient: int = 98) -> tuple[int, int, int]:
    for _ in range(80):
        Divisor = Rng.randint(MinDivisor, MaxDivisor)
        Quotient = Rng.randint(MinQuotient, MaxQuotient)
        Dividend = Divisor * Quotient
        if 100 <= Dividend <= 9999:
            return Dividend, Divisor, Quotient
    Divisor = 24
    Quotient = 37
    return Divisor * Quotient, Divisor, Quotient


# 2026-12-18 (Shailesh: "the % sums in MM should limit to 4d x 1d maximum"):
# the % part of a mock BODMAS sum is one digit, 1% to 9% or a round ten, like
# the practice sheets (mm/operands.PERCENT_ONE_DIGIT_CHOICES). Bases stay at
# 4 digits or fewer.


def _BuildMmCompetitionBodmasChallengeQuestion(*, Seed: str, VariantIndex: int = 0) -> dict[str, Any]:
    """Generate MM competition-only BODMAS with mixed challenge operands.

    This intentionally does not modify the normal MM DPS BODMAS generator. The
    mock exam must test competition readiness, so the multiplication/division
    pair is selected from a mixed pattern pool instead of locking every BODMAS
    question to the same pair. Displayed operands remain max 4 digits.
    """
    Rng = random.Random(Seed)
    PatternPool = [
        {"profile": "3D×3D_AND_4D÷3D", "multiply": (3, 3), "divide": (4, 3)},
        {"profile": "4D×3D_AND_3D÷3D", "multiply": (4, 3), "divide": (3, 3)},
        {"profile": "4D×2D_AND_4D÷3D", "multiply": (4, 2), "divide": (4, 3)},
        {"profile": "3D×2D_AND_3D÷3D", "multiply": (3, 2), "divide": (3, 3)},
        {"profile": "3D×3D_AND_3D÷3D", "multiply": (3, 3), "divide": (3, 3)},
        {"profile": "4D×3D_AND_4D÷3D", "multiply": (4, 3), "divide": (4, 3)},
        {"profile": "4D×2D_AND_3D÷3D", "multiply": (4, 2), "divide": (3, 3)},
        {"profile": "3D×2D_AND_4D÷3D", "multiply": (3, 2), "divide": (4, 3)},
    ]
    Pattern = PatternPool[(VariantIndex + Rng.randrange(len(PatternPool))) % len(PatternPool)]
    MultLeftDigits, MultRightDigits = Pattern["multiply"]
    DividendDigits, DivisorDigits = Pattern["divide"]
    MultLeft, MultRight = _MultiplicationPairForBodmasPattern(Rng, MultLeftDigits, MultRightDigits)
    Dividend, Divisor, Quotient = _DivisiblePairForBodmasPattern(Rng, DividendDigits, DivisorDigits)
    PatternProfile = str(Pattern["profile"])
    Template = (VariantIndex + Rng.randrange(6)) % 6

    if Template == 0:
        SquareRadicand, SquareRoot = _PerfectSquareAtOrBelow(9801, Rng, 18)
        PercentBase = Rng.randrange(1200, 9000, 100)
        Percent = Rng.choice(_MM_MOCK_ONE_DIGIT_PERCENTS)
        SubtractValue = Rng.randint(121, 987)
        Answer = Decimal(MultLeft * MultRight) + Decimal(SquareRoot) - Decimal(Quotient) + (Decimal(PercentBase) * Decimal(Percent) / Decimal(100)) - Decimal(SubtractValue)
        Expression = f"{MultLeft}×{MultRight} + √{SquareRadicand} - {Dividend}÷{Divisor} + {PercentBase}×{Percent}% - {SubtractValue} = ?"
    elif Template == 1:
        A = Rng.randint(120, 890)
        B = Rng.randint(80, 940)
        CubeRadicand, CubeRoot = _PerfectCubeAtOrBelow(9261, Rng, 9)
        SquareBase = Rng.randint(18, 96)
        Answer = Decimal(A + B) + Decimal(MultLeft * MultRight) + Decimal(CubeRoot) - Decimal(SquareBase ** 2) + Decimal(Quotient)
        Expression = f"({A}+{B}) + {MultLeft}×{MultRight} + ∛{CubeRadicand} - {SquareBase}² + {Dividend}÷{Divisor} = ?"
    elif Template == 2:
        SquareBase = Rng.randint(34, 98)
        CubeBase = Rng.randint(9, 21)
        PercentBase = Rng.randrange(1600, 9600, 100)
        Percent = Rng.choice(_MM_MOCK_ONE_DIGIT_PERCENTS)
        Answer = Decimal(SquareBase ** 2) + Decimal(CubeBase ** 3) + Decimal(MultLeft * MultRight) - Decimal(Quotient) + (Decimal(PercentBase) * Decimal(Percent) / Decimal(100))
        Expression = f"{SquareBase}² + {CubeBase}³ + {MultLeft}×{MultRight} - {Dividend}÷{Divisor} + {PercentBase}×{Percent}% = ?"
    elif Template == 3:
        Base = Rng.randrange(1800, 9800, 100)
        LessPercent = Rng.choice([Value for Value in _MM_MOCK_ONE_DIGIT_PERCENTS if Value <= 50])
        SquareRadicand, SquareRoot = _PerfectSquareAtOrBelow(9801, Rng, 20)
        CubeRadicand, CubeRoot = _PerfectCubeAtOrBelow(9261, Rng, 8)
        Answer = (Decimal(Base) - (Decimal(Base) * Decimal(LessPercent) / Decimal(100))) + Decimal(MultLeft * MultRight) - Decimal(Quotient) - Decimal(SquareRoot) + Decimal(CubeRoot)
        Expression = f"{Base} - {LessPercent}% + {MultLeft}×{MultRight} - {Dividend}÷{Divisor} - √{SquareRadicand} + ∛{CubeRadicand} = ?"
    elif Template == 4:
        AddValue = Rng.randint(340, 980)
        SquareRadicand, SquareRoot = _PerfectSquareAtOrBelow(9801, Rng, 16)
        Answer = Decimal(MultLeft * MultRight) - Decimal(Dividend) / Decimal(Divisor) + Decimal(AddValue) - Decimal(SquareRoot)
        Expression = f"{MultLeft}×{MultRight} - {Dividend}÷{Divisor} + {AddValue} - √{SquareRadicand} = ?"
    else:
        PercentBase = Rng.randrange(1100, 9900, 100)
        Percent = Rng.choice(_MM_MOCK_ONE_DIGIT_PERCENTS)
        CubeRadicand, CubeRoot = _PerfectCubeAtOrBelow(9261, Rng, 8)
        SubtractValue = Rng.randint(121, 987)
        Answer = Decimal(MultLeft * MultRight) + (Decimal(PercentBase) * Decimal(Percent) / Decimal(100)) - Decimal(Quotient) + Decimal(CubeRoot) - Decimal(SubtractValue)
        Expression = f"{MultLeft}×{MultRight} + {PercentBase}×{Percent}% - {Dividend}÷{Divisor} + ∛{CubeRadicand} - {SubtractValue} = ?"

    # Every displayed number inserted above is bounded to 4 digits by construction.
    Answer = Answer.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if Answer != Answer.to_integral_value() else Answer
    CorrectAnswer = _PlainDecimalText(Answer)
    return {
        "question_number": 1,
        "display_type": "EXPRESSION_WORKSHEET",
        "question_text": Expression,
        "operands": [],
        "operators": [],
        "correct_answer": CorrectAnswer,
        "options": _MmCompetitionSmartNumericOptions(Answer, Seed),
        "difficulty": "COMPETITION_CHALLENGE",
        "seed": Seed,
        "metadata": {
            "conceptFamily": "BODMAS",
            "competitionConceptKey": "BODMAS Competition Challenge",
            "competitionBodmasProfile": "ADVANCED_MIXED_PATTERN_MAX_4_DIGIT_OPERANDS",
            "competitionBodmasPatternProfile": PatternProfile,
            "maxDisplayedNumberDigits": 4,
        },
    }



def _MmCompetitionPadVisualAddLessRows(Question: dict[str, Any], *, SectionKey: str, ConceptTitle: str, Seed: str) -> dict[str, Any]:
    if SectionKey != "MM_VISUAL_ADD_LESS" or not _MmCompetitionIsAddLessStack(Question):
        return Question

    Updated = dict(Question)
    Operands = list(Updated.get("operands") or [])
    Operators = list(Updated.get("operators") or [])
    Metadata = _QuestionMetadata(Updated)
    Text = _NormalizedSearchText(ConceptTitle, Updated.get("question_text"), Metadata.get("competitionConceptKey"))
    ConceptFamily = str(Metadata.get("conceptFamily") or Metadata.get("concept_family") or "").upper()
    IsTwoDigitFastVisualisation = "2 digit" in Text and ("fast visualisation" in Text or "fast visualization" in Text)
    IsDecimalVisualAddLess = ConceptFamily == "DECIMAL_ADD_LESS" or ("decimal" in Text and "add" in Text and "less" in Text)
    Rng = random.Random(Seed)
    DecimalPlaces = int(Metadata.get("decimal_places") or 0)
    if IsDecimalVisualAddLess and DecimalPlaces <= 0:
        DecimalPlaces = max(
            (len(str(Operand).split(".", 1)[1]) for Operand in Operands if "." in str(Operand)),
            default=2,
        )

    def _WholeDigits(Value: Any) -> int | None:
        TextValue = str(Value).strip()
        if not TextValue:
            return None
        WholePart = TextValue.split(".", 1)[0].replace("-", "").lstrip("0")
        return len(WholePart) if WholePart else 1

    ExistingWholeDigits = [_WholeDigits(Operand) for Operand in Operands]
    ExistingWholeDigits = [Digits for Digits in ExistingWholeDigits if Digits is not None]
    HasAllFourDigitDecimalOperands = bool(ExistingWholeDigits) and all(Digits == 4 for Digits in ExistingWholeDigits)
    TargetMin = 7 if IsTwoDigitFastVisualisation else (3 if (IsDecimalVisualAddLess and HasAllFourDigitDecimalOperands) else (5 if IsDecimalVisualAddLess else 4))
    TargetMax = 7 if IsTwoDigitFastVisualisation else (4 if (IsDecimalVisualAddLess and HasAllFourDigitDecimalOperands) else (5 if IsDecimalVisualAddLess else 5))

    def _RandomVisualOperand() -> int | str:
        if IsTwoDigitFastVisualisation:
            return Rng.randint(21, 98)
        if IsDecimalVisualAddLess:
            Scale = 10 ** max(1, DecimalPlaces)
            if HasAllFourDigitDecimalOperands:
                RequiredWholeDigits = 4
            else:
                MissingDigits = [Digits for Digits in (2, 3, 4) if Digits not in ExistingWholeDigits]
                RequiredWholeDigits = MissingDigits[0] if MissingDigits else Rng.choice([2, 3, 4])
            MinimumWhole = 10 ** (RequiredWholeDigits - 1)
            MaximumWhole = (10 ** RequiredWholeDigits) - 1
            Raw = Rng.randint(MinimumWhole * Scale, (MaximumWhole * Scale) + (Scale - 1))
            if Raw % Scale == 0:
                Raw += Rng.randint(1, Scale - 1)
            Value = f"{Decimal(Raw) / Decimal(Scale):.{max(1, DecimalPlaces)}f}"
            ExistingWholeDigits.append(RequiredWholeDigits)
            return Value
        return Rng.randint(10, 9999)

    if len(Operands) > TargetMax:
        Operands = Operands[:TargetMax]
        Operators = Operators[:TargetMax]

    while len(Operands) < TargetMin:
        NewValue = _RandomVisualOperand()
        NewOperator = "-" if len(Operands) % 3 == 1 else "+"
        Operands.append(NewValue)
        Operators.append(NewOperator)

    if len(Operators) < len(Operands):
        Operators = Operators + ["+"] * (len(Operands) - len(Operators))
    Operators = Operators[:len(Operands)]

    CorrectAnswer = _MmCompetitionStackAnswer(Operands, Operators)
    Updated["operands"] = Operands
    Updated["operators"] = Operators
    Updated["correct_answer"] = _PlainDecimalText(CorrectAnswer)
    Updated["options"] = _MmCompetitionSmartNumericOptions(CorrectAnswer, Seed)
    Metadata = dict(Metadata)
    Metadata.update({
        "competitionVisualRowRule": "EXACTLY_7_ROWS" if IsTwoDigitFastVisualisation else "FOUR_TO_FIVE_ROWS",
        "competitionVisualRowCount": len(Operands),
        "mm_add_less_visual_operand_range": "2D_ONLY" if IsTwoDigitFastVisualisation else "2D_TO_4D",
    })
    Updated["metadata"] = Metadata
    return Updated



def _BuildMmCompetitionProfitLossQuestion(*, Seed: str, VariantTitle: str) -> dict[str, Any]:
    """Generate MM competition-only Profit/Loss variants.

    Normal MM Profit/Loss DPS generation stays untouched.  Competition mocks
    must rotate through Profit, Loss, Profit %, and Loss % so Section 9 does
    not collapse into only one financial subtype.
    """
    Rng = random.Random(Seed)
    VariantText = _NormalizedSearchText(VariantTitle)
    IsPercent = "%" in VariantTitle or "percent" in VariantText
    IsLoss = "loss" in VariantText

    CostPrice = Decimal(Rng.randrange(12000, 50001, 250))
    Rate = Decimal(Rng.choice([8, 10, 12, 15, 16, 18, 20, 22, 25, 28, 30, 32, 35, 40]))
    Amount = (CostPrice * Rate / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    if Amount <= 0:
        Amount = Decimal("500")

    if IsLoss:
        SellingPrice = CostPrice - Amount
        Result = (Amount * Decimal(100) / CostPrice).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if IsPercent else Amount
        Prompt = "Find Loss %" if IsPercent else "Find Loss"
    else:
        SellingPrice = CostPrice + Amount
        Result = (Amount * Decimal(100) / CostPrice).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if IsPercent else Amount
        Prompt = "Find Profit %" if IsPercent else "Find Profit"

    CorrectAnswer = _PlainDecimalText(Result)
    Suffix = "%" if IsPercent else ""
    Options = _MmCompetitionSmartNumericOptions(Result, Seed)
    if IsPercent:
        for Option in Options:
            ValueText = str(Option.get("value") or "")
            Option["value"] = ValueText if ValueText.endswith("%") else f"{ValueText}%"
            Option["is_correct"] = Option["value"] == f"{CorrectAnswer}%"

    return {
        "question_number": 1,
        "display_type": "FINANCIAL_TABLE",
        "question_text": Prompt,
        "operands": [_PlainDecimalText(CostPrice), _PlainDecimalText(SellingPrice)],
        "operators": ["Cost Price", "Selling Price"],
        "correct_answer": f"{CorrectAnswer}{Suffix}",
        "options": Options,
        "difficulty": "COMPETITION_CHALLENGE",
        "seed": Seed,
        "metadata": {
            "conceptFamily": "PROFIT_LOSS",
            "competitionConceptKey": Prompt,
            "competitionFinancialVariant": Prompt,
            "competitionProfitLossMixedVariant": True,
        },
    }

def _ApplyMmCompetitionQuestionShaping(Question: dict[str, Any], *, SectionKey: str, ConceptTitle: str, Seed: str) -> dict[str, Any]:
    ShapedQuestion = _MmCompetitionPadVisualAddLessRows(Question, SectionKey=SectionKey, ConceptTitle=ConceptTitle, Seed=Seed)
    return ShapedQuestion


def _BalanceCompetitionMockSectionCounts(
    SectionDefinitions: list[dict[str, Any]],
    SectionConceptPools: dict[str, list[dict[str, Any]]],
    CountsOverride: dict[str, int] | None,
    DefaultTotal: int,
    MarksTarget: int = 100,
) -> dict[str, int] | None:
    """Per-section question counts for a competition mock so the mock ALWAYS
    totals exactly MarksTarget marks (Shailesh, 2026-09-01: the Mock
    Studio's Section Allocation panel never got the same "always totals to
    a fixed number of marks" treatment MM/PM/BM assessment blueprints
    already have -- it just split "Total Questions" evenly across every
    section with zero notion that Concept Drill/Skill Stacker sections are
    worth 5 marks/question, so a 100-question MM mock actually totalled
    140 marks. This is that fix, extended to the mock flow. MarksTarget
    itself became admin-configurable the same day, 10-100 inclusive,
    defaulting to 100 -- see GenerateCompetitionMockDraft/
    CompetitionMockSectionPlan for where the admin's own choice comes in;
    every module/level goes through the same target here, whether it has
    a weighted section or not, per Shailesh: "that should not matter at
    all, if included then it will follow the rules it follows and if not
    included then 1 mark each rule follows according to the total number
    of questions set by the admin").

    Returns None when the level has no weighted (Skill Stacker/Concept
    Drill) section at all -- e.g. PM-L1, YLM -- so the caller falls back to
    the pre-2026-09-01 flat even-split behaviour untouched (still bounded
    by the same MarksTarget, just 1:1 with question count there); there is
    nothing to balance here when every question is worth the same 1 mark.

    Otherwise: 2026-09-03 (Shailesh) -- ANY section, weighted or flat, can
    now be pinned directly by CountsOverride (the admin's own input from
    the Mock Studio's Section Allocation panel, every box of which is now
    editable -- the first cut of this feature, 2026-09-01, only let the
    weighted section(s) be touched and silently discarded anything the
    admin typed into a flat section, which is exactly the "everything
    except Skill Stacker/Concept Drill stays greyed out" complaint this
    closes out). Concretely:
      - Weighted sections resolve to the admin's override if given, else a
        default question count of DefaultPerSection x MarksTarget/100 --
        2026-09-03: the previous default (a flat DefaultPerSection,
        completely unrelated to MarksTarget) could by itself exceed the
        admin's entire marks budget for any MarksTarget well below 100,
        making generation structurally impossible with nothing pinned.
        Scaling it by MarksTarget/100 leaves the documented 100-mark
        default (the only value that existed before 2026-09-01) exactly
        unchanged, while every lower MarksTarget now shrinks it
        proportionally so it can never alone exceed the chosen budget.
      - Flat sections the admin has touched are now pinned the same way --
        their marks (1/question) come straight out of the shared budget.
      - Flat sections the admin has NOT touched are the only thing that
        still floats, absorbing whatever marks are left after every
        pinned section (weighted + pinned flat), split evenly across them
        with the remainder handed to the first few in definition order --
        exactly mirroring _RedistributeSectionCounts' own remainder rule
        just below. At least one flat section must stay untouched (or the
        pinned total must land on MarksTarget exactly) for this to have
        anywhere to put a leftover mark; that's the same structural
        requirement the weighted-only version always had, just no longer
        assuming every flat section is available for it.
    Raises COMPETITION_MOCK_MARKS_INVALID if the admin's pinned counts
    (weighted + explicitly-set flat) alone already exceed MarksTarget
    marks, or leave marks nothing can absorb (no untouched flat section
    left) -- same guard _ResolveCompetitionMockQuestionMarks already uses
    for the generated question mix itself.
    """
    WeightedKeys = _CompetitionMockWeightedSectionKeys(SectionConceptPools)
    if not WeightedKeys:
        return None

    if CountsOverride:
        # Defense-in-depth, same bug class as the BM regression fix
        # (2026-08-07): if every key in the override is foreign to this
        # level's real section registry -- a section-key mismatch between
        # what the admin's Section Allocation panel sent and what this
        # level actually defines -- trust none of it and defer entirely
        # to the pre-2026-09-01 flat/override-passthrough path (return
        # None, same sentinel as "no weighted section"). That path's own
        # _RedistributeSectionCounts resolves every real section to 0
        # when nothing in the override matches, so
        # _CollectGeneratedQuestions ends up with 0 selected questions and
        # GenerateCompetitionMockDraft's existing COMPETITION_MOCK_GENERATION_EMPTY
        # check fails loudly -- exactly the same failure mode a mismatch
        # produced before this file's marks-balancing existed, not a new
        # one (a full-zero map here would trip the earlier <10 questions
        # check instead, with a less specific error).
        RealKeys = {Section["key"] for Section in SectionDefinitions}
        if not (set(CountsOverride.keys()) & RealKeys):
            return None

    FlatSections = [Section for Section in SectionDefinitions if Section["key"] not in WeightedKeys]
    WeightedSections = [Section for Section in SectionDefinitions if Section["key"] in WeightedKeys]
    Override = CountsOverride or {}

    # 2026-09-03 (Shailesh, live report: "i still see this error... wtf
    # bor?") -- root cause isolated via a live repro against IM-L2: an
    # UNTOUCHED weighted section's default question count was a flat
    # DefaultPerSection = round(DefaultTotal / section-count), completely
    # independent of MarksTarget. For IM-L2 (6 sections, DefaultTotal=100)
    # that put the untouched weighted section's default at 17 questions x
    # 5 marks/question = 85 marks -- BEFORE a single flat section got
    # anything -- so any MarksTarget below ~85 (most of the admin's own
    # 10-100 range) was structurally impossible with nothing pinned:
    # RemainingMarks went negative and COMPETITION_MOCK_MARKS_INVALID
    # fired on the section-plan PREVIEW itself, before the admin ever
    # touched a box. Confirmed live: GET .../mock-section-plan?...
    # &totalMarks=55 -> 400, weighted default still 17q/85marks regardless
    # of the 55-mark target.
    #
    # Fix: scale that same DefaultPerSection proportionally by
    # MarksTarget/100 -- at MarksTarget=100 (the only value that existed
    # before 2026-09-01, and still the default) this is bit-for-bit
    # identical to the old formula (round(X * 100 / 100) == X), so every
    # existing level's documented 100-mark default is unchanged. Below
    # 100 it now shrinks in step with the admin's chosen budget instead of
    # staying pinned to the 100-mark figure, so it can never by itself
    # exceed MarksTarget: DefaultPerSection x 5 was already proven <=100
    # by every level's own working 100-mark default (that's what made
    # MarksTarget=100 work pre-2026-09-01), so DefaultPerSection x
    # MarksTarget/100 x 5 <= MarksTarget for every MarksTarget in [10,100].
    DefaultPerSection = max(1, round(max(1, int(DefaultTotal or 1)) / max(1, len(SectionDefinitions))))

    # NB: same pre-existing quirk as the old weighted-only version had --
    # _NormalizeSectionCounts (the request-payload parser feeding
    # CountsOverride) drops any key the admin explicitly set to 0, so an
    # explicit "0" in a box is indistinguishable from an untouched box
    # here and falls through to the weighted default / flat float instead
    # of actually pinning at 0. Not new, not this fix's scope -- flagged
    # for whoever eventually tackles it.
    WeightedCounts: dict[str, int] = {}
    for Section in WeightedSections:
        Key = Section["key"]
        Raw = Override.get(Key)
        if Raw is not None:
            WeightedCounts[Key] = max(0, int(Raw))
        else:
            WeightedCounts[Key] = max(0, round(DefaultPerSection * float(MarksTarget) / 100.0))
    WeightedMarksTotal = sum(Count * _COMPETITION_CONCEPT_WEIGHTED_MARKS for Count in WeightedCounts.values())

    PinnedFlatCounts: dict[str, int] = {}
    FloatingFlatSections: list[dict[str, Any]] = []
    for Section in FlatSections:
        Key = Section["key"]
        Raw = Override.get(Key)
        if Raw is not None:
            PinnedFlatCounts[Key] = max(0, int(Raw))
        else:
            FloatingFlatSections.append(Section)
    PinnedFlatMarksTotal = sum(PinnedFlatCounts.values())  # 1 mark/question, flat

    RemainingMarks = float(MarksTarget) - WeightedMarksTotal - PinnedFlatMarksTotal

    if RemainingMarks < 0 or (not FloatingFlatSections and abs(RemainingMarks) > 1e-9):
        PinnedMarksTotal = WeightedMarksTotal + PinnedFlatMarksTotal
        PinnedQuestionTotal = sum(WeightedCounts.values()) + sum(PinnedFlatCounts.values())
        api_error(
            400,
            "COMPETITION_MOCK_MARKS_INVALID",
            f"This question allocation cannot total exactly {MarksTarget:g} marks: "
            f"{PinnedQuestionTotal} question(s) across the section(s) you've set are already worth "
            f"{PinnedMarksTotal:g} marks, leaving {RemainingMarks:g} for the remaining section(s). "
            f"Adjust the question counts so the totals can balance to {MarksTarget:g}.",
        )

    RemainingMarksInt = int(round(RemainingMarks))
    FloatingFlatCounts: dict[str, int] = {}
    if FloatingFlatSections:
        Base = RemainingMarksInt // len(FloatingFlatSections)
        Remainder = RemainingMarksInt % len(FloatingFlatSections)
        for Index, Section in enumerate(FloatingFlatSections):
            FloatingFlatCounts[Section["key"]] = Base + (1 if Index < Remainder else 0)

    Result: dict[str, int] = {}
    for Section in SectionDefinitions:
        Key = Section["key"]
        if Key in WeightedCounts:
            Result[Key] = WeightedCounts[Key]
        elif Key in PinnedFlatCounts:
            Result[Key] = PinnedFlatCounts[Key]
        else:
            Result[Key] = FloatingFlatCounts.get(Key, 0)
    return Result


def _DefaultSectionMarks(SectionDefinitions: list[dict[str, Any]], SectionConceptPools: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Starting marks per question for each section (2026-11-09, Shailesh:
    "just as we gave the freedom for section marking ... for the
    assessment workflow lets do the same thing for the mock workflow"):
    5 for a Skill Stacker / Concept Drill section, 1 otherwise. The admin
    can change any of them in the Mock Studio."""
    WeightedKeys = _CompetitionMockWeightedSectionKeys(SectionConceptPools)
    return {
        Section["key"]: int(_COMPETITION_CONCEPT_WEIGHTED_MARKS) if Section["key"] in WeightedKeys else int(DEFAULT_COMPETITION_MARKS_PER_QUESTION)
        for Section in SectionDefinitions
    }


def _DefaultMockSectionLayout(SectionDefinitions: list[dict[str, Any]], MarksBySection: dict[str, int], MarksTarget: int) -> dict[str, int]:
    """Starting question counts for a new mock (2026-11-09, Shailesh: "fix
    all the problems" -- the old default gave IM-L1/L2 17 Skill Stacker
    questions = 85 of 100 marks and PM-L2 0 questions in both Add/Less
    sections). Now:
      - every section is in;
      - each section above 1 mark starts at 2 questions (1 when Total
        Marks is under 50), so it never swallows the paper;
      - the 1-mark sections share whatever marks are left as evenly as
        possible (at least 1 question each);
      - a level with only 1-mark sections shares Total Marks evenly.
    A mock needs at least 10 questions, so when Total Marks is too small
    to keep a higher-mark section in and still reach 10 questions (e.g. a
    10-mark mock), those sections start left out (0) and the 1-mark
    sections share the marks; the admin can switch them back on. If a very
    small Total Marks still cannot hold every section, the counts stay at
    least 1 each and the studio shows the gap to fix."""
    Keys = [Section["key"] for Section in SectionDefinitions]
    Target = max(0, int(MarksTarget))
    HighKeys = [Key for Key in Keys if MarksBySection.get(Key, 1) > 1]
    FlatKeys = [Key for Key in Keys if MarksBySection.get(Key, 1) <= 1]
    Counts: dict[str, int] = {}
    if not FlatKeys:
        # Only higher-mark sections: share Total Marks across them.
        Remaining = Target
        for Index, Key in enumerate(HighKeys):
            Left = len(HighKeys) - Index
            Share = max(1, round(Remaining / Left / MarksBySection[Key]))
            Counts[Key] = Share
            Remaining -= Share * MarksBySection[Key]
        return Counts
    PerHigh = 2 if Target >= 50 else 1
    HighMarks = sum(PerHigh * MarksBySection[Key] for Key in HighKeys)
    if HighKeys and Target - HighMarks < len(FlatKeys) and PerHigh > 1:
        PerHigh = 1
        HighMarks = sum(MarksBySection[Key] for Key in HighKeys)
    if HighKeys and (Target - HighMarks) + PerHigh * len(HighKeys) < 10:
        PerHigh = 0
        HighMarks = 0
    for Key in HighKeys:
        Counts[Key] = PerHigh
    Left = max(0, Target - HighMarks)
    Base = Left // len(FlatKeys)
    Extra = Left % len(FlatKeys)
    for Index, Key in enumerate(FlatKeys):
        Counts[Key] = max(1, Base + (1 if Index < Extra else 0))
    return {Key: Counts[Key] for Key in Keys}


def _CompetitionMockSectionPlanSections(
    SectionDefinitions: list[dict[str, Any]],
    SectionConceptPools: dict[str, list[dict[str, Any]]],
    RequestedQuestionCount: int,
    DefaultTotal: int,
    MarksTarget: int = 100,
) -> tuple[list[dict[str, Any]], int]:
    """Shared by every CompetitionMockSectionPlan() module branch below:
    builds the section list -- tagged with isWeighted/marksPerQuestion so
    the Mock Studio's Section Allocation panel can label each box "5
    marks/question" vs "1 mark/question" (every section is admin-editable
    now, 2026-09-03 -- see _BalanceCompetitionMockSectionCounts) -- and
    returns the actual total question count. For a level with a weighted
    section this is now ALWAYS the marks-balanced total (see
    _BalanceCompetitionMockSectionCounts), not the raw RequestedQuestionCount
    a caller passed in; for a level with none, it's the old flat even-split
    against RequestedQuestionCount itself (which for a flat level already
    IS the marks total, one mark per question). MarksTarget is the admin's
    chosen total marks (10-100, default 100) -- irrelevant to the flat
    path since RequestedQuestionCount already carries that number there.
    """
    WeightedKeys = _CompetitionMockWeightedSectionKeys(SectionConceptPools)
    # 2026-11-09: the plan now carries each section's starting marks and the
    # fixed starting layout (see _DefaultMockSectionLayout). Total Marks is
    # the target for every level: on a level with only 1-mark sections the
    # Mock Studio sends its Total Marks box as TotalQuestions (one mark each).
    DefaultMarks = _DefaultSectionMarks(SectionDefinitions, SectionConceptPools)
    LayoutTarget = MarksTarget if WeightedKeys else max(1, int(RequestedQuestionCount or DefaultTotal))
    Layout = _DefaultMockSectionLayout(SectionDefinitions, DefaultMarks, LayoutTarget)
    Sections = [
        {
            "sectionKey": Section["key"],
            "sectionNumber": Section["number"],
            "sectionTitle": Section["title"],
            "questionCount": Layout.get(Section["key"], 0),
            "locked": True,
            "isWeighted": Section["key"] in WeightedKeys,
            "marksPerQuestion": float(DefaultMarks[Section["key"]]),
            "defaultMarksPerQuestion": DefaultMarks[Section["key"]],
            "included": Layout.get(Section["key"], 0) > 0,
        }
        for Section in SectionDefinitions
    ]
    return Sections, sum(Layout.values())


def _CompetitionMockLevelSectionConfig(ModuleRecord: Module, LevelRecord: Level) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]] | None:
    """(SectionDefinitions, SectionConceptPools) for whichever module/level
    this mock belongs to, or None for a module with no admin-curated
    section registry (the generic per-DPS pool further down, which has no
    concept-pool weighting to speak of). Mirrors the same _Is*Module
    dispatch CompetitionMockSectionPlan() already uses; kept separate from
    it because GenerateCompetitionMockDraft() only needs the
    (definitions, pools) pair, not a full preview-shaped response.
    """
    if _IsMasterModule(ModuleRecord):
        Config = _MmCompetitionLevelConfig(LevelRecord)
    elif _IsIntermediateModule(ModuleRecord):
        Config = _ImCompetitionLevelConfig(LevelRecord)
    elif _IsPreparatoryModule(ModuleRecord):
        Config = PmCompetitionLevelConfig(LevelRecord)
    elif _IsBridgeModule(ModuleRecord):
        Config = BmCompetitionLevelConfig(LevelRecord)
    elif _IsYoungLearnersModule(ModuleRecord):
        Config = YlmCompetitionLevelConfig(LevelRecord)
    else:
        return None
    return Config["sectionDefinitions"], Config["sectionConceptPools"]


def _RedistributeSectionCounts(
    TargetTotal: int,
    SectionDefinitions: list[dict[str, Any]],
    SectionCountsOverride: dict[str, int] | None,
    DefaultTotal: int,
) -> dict[str, int]:
    """Split TargetTotal across a level's sections -- the one shared
    implementation _MmSectionCountMap and _ImSectionCountMap both delegate
    to, so this fix (and any future one) lives in exactly one place for
    every current and future MM/IM level, not duplicated per module.

    No override: even split, base + remainder to the first few sections in
    definition order -- unchanged from before, and this is also what
    already correctly handles a section a level's own registry never
    defines at all (it's simply absent from SectionDefinitions, so the
    split only ever divides across however many sections the level
    actually has).

    With an override (the admin's live per-section allocation, e.g. from
    the mock-studio Section Allocation panel): a section given a positive
    count keeps that EXACT number -- an admin's deliberate custom
    allocation is never silently changed. A section left at 0 or missing
    from the override is OFF. Previously, omitting a section this way just
    shrank the mock's total by whatever that section would have carried
    (`RequestedQuestionCount = sum(SectionCountsOverride.values())` in
    GenerateCompetitionMockDraft). Now: if the admin's explicit positive
    allocations add up to less than TargetTotal -- exactly what happens
    when a section gets zeroed out without hand-rebalancing everything else
    -- the shortfall is spread evenly (remainder to the first few, in
    definition order) across whichever sections are still ON, so the
    mock's total always lands on its intended target instead of coming up
    short. If the explicit allocations already meet or exceed TargetTotal,
    they're honored as-is (an admin's specific numbers are never shrunk to
    fit).
    """
    if not SectionCountsOverride:
        Requested = max(1, int(TargetTotal or DefaultTotal))
        Base = Requested // len(SectionDefinitions)
        Remainder = Requested % len(SectionDefinitions)
        return {
            Section["key"]: Base + (1 if Index < Remainder else 0)
            for Index, Section in enumerate(SectionDefinitions)
        }

    Counts: dict[str, int] = {}
    ActiveKeys: list[str] = []
    for Section in SectionDefinitions:
        Key = Section["key"]
        Explicit = max(0, int(SectionCountsOverride.get(Key, 0) or 0))
        Counts[Key] = Explicit
        if Explicit > 0:
            ActiveKeys.append(Key)

    AllocatedSum = sum(Counts.values())
    Target = max(0, int(TargetTotal or 0)) or AllocatedSum
    Shortfall = Target - AllocatedSum
    if Shortfall > 0 and ActiveKeys:
        Base = Shortfall // len(ActiveKeys)
        Remainder = Shortfall % len(ActiveKeys)
        for Index, Key in enumerate(ActiveKeys):
            Counts[Key] += Base + (1 if Index < Remainder else 0)

    return Counts


def _DenseSectionNumbering(SectionDefinitions: list[dict[str, Any]], SectionCounts: dict[str, int]) -> dict[str, int]:
    """Sequential, gap-free section numbers (1..N) for every section that
    actually ends up with questions in it, in the level's own defined
    order -- skipping any section whose count is 0/omitted, whether that's
    because an admin zeroed it out via SectionCountsOverride or because a
    level's registry simply never defined it. Computed once per generation
    and used for every place a section number gets stamped (question
    metadata, section coverage, and therefore the persisted
    CompetitionMockQuestion rows every downstream screen -- exam-taking,
    results, instructions, admin review -- ultimately reads), so a gap
    never appears anywhere a student or admin can see it: whatever section
    comes next always gets the very next number, never the number it would
    have had in the full, un-omitted list.
    """
    Numbering: dict[str, int] = {}
    NextNumber = 1
    for Section in SectionDefinitions:
        Key = Section["key"]
        if int(SectionCounts.get(Key, 0) or 0) > 0:
            Numbering[Key] = NextNumber
            NextNumber += 1
    return Numbering


def _MmSectionCountMap(TotalQuestionCount: int, SectionDefinitions: list[dict[str, Any]], SectionCountsOverride: dict[str, int] | None = None) -> dict[str, int]:
    return _RedistributeSectionCounts(TotalQuestionCount, SectionDefinitions, SectionCountsOverride, DEFAULT_COMPETITION_MOCK_QUESTION_COUNT)


def _ImSectionCountMap(TotalQuestionCount: int, SectionDefinitions: list[dict[str, Any]], SectionCountsOverride: dict[str, int] | None = None) -> dict[str, int]:
    return _RedistributeSectionCounts(TotalQuestionCount, SectionDefinitions, SectionCountsOverride, IM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT)


def _ImCompetitionOrderedConceptSchedule(ConceptPool: list[dict[str, Any]], RequiredCount: int) -> list[dict[str, Any]] | None:
    """Return a section-internal ordered concept schedule for IM competition mocks.

    Same intent as MM's version: students train one concept family at a time
    inside a section, so a mixed section's questions stay grouped in a
    predictable order (the concept pool's own list order) rather than being
    shuffled concept-by-concept every question.
    """
    if not ConceptPool or RequiredCount <= 0:
        return None
    Base = RequiredCount // len(ConceptPool)
    Remainder = RequiredCount % len(ConceptPool)
    Schedule: list[dict[str, Any]] = []
    for Index, Spec in enumerate(ConceptPool):
        Count = Base + (1 if Index < Remainder else 0)
        Schedule.extend([Spec] * Count)
    return Schedule


def _MmCompetitionDigitConfig(ConceptTitle: str, ConceptFamily: str) -> dict[str, list[int]]:
    TitleText = (
        str(ConceptTitle or "")
        .upper()
        .replace("×", " X ")
        .replace("Ã—", " X ")
        .replace("÷", " DIVISION ")
        .replace("Ã·", " DIVISION ")
    )
    Match = re.search(r"([1-9])D\s*(?:X|DIVISION)\s*([1-9])D", TitleText)
    if not Match:
        return {}
    Digits = [int(Match.group(1)), int(Match.group(2))]
    if ConceptFamily in {"WHOLE_NUMBER_MULTIPLICATION", "DECIMAL_MULTIPLICATION"}:
        return {"multiplicationDigits": Digits}
    if ConceptFamily in {"WHOLE_NUMBER_DIVISION", "DECIMAL_DIVISION"}:
        return {"divisionDigits": Digits}
    return {}


def _MmCompetitionAddLessConfig(SectionKey: str, ConceptTitle: str, ConceptFamily: str) -> dict[str, Any]:
    Text = _NormalizedSearchText(ConceptTitle)
    IsFastVisualisation = "2 digit" in Text and ("fast visualisation" in Text or "fast visualization" in Text)
    IsVisualSection = SectionKey == "MM_VISUAL_ADD_LESS"
    IsMixedDigit = "mixed digit" in Text

    if "positive and negative answers" in Text:
        BorrowingMode = "MIXED_POSITIVE_NEGATIVE"
    elif "negative answers" in Text:
        BorrowingMode = "NEGATIVE_ONLY"
    elif "borrowing" in Text:
        BorrowingMode = "BORROWING_STANDARD"
    else:
        BorrowingMode = "STANDARD"

    Config: dict[str, Any] = {
        "isVisual": IsVisualSection and not IsFastVisualisation and ConceptFamily != "DECIMAL_ADD_LESS",
        "isFastVisualisation": IsFastVisualisation,
        "borrowingMode": BorrowingMode,
        "isMixedDigitAddLess": IsMixedDigit,
    }
    if IsFastVisualisation:
        Config["explicitDigitCount"] = 2
    return Config


def _GenerateMmCompetitionConceptBatch(
    *,
    ModuleRecord: Module,
    LevelRecord: Level,
    LessonRecord: Lesson | None,
    SectionDefinition: dict[str, Any],
    ConceptSpec: dict[str, Any],
    RequiredCount: int,
    Seed: str,
) -> list[dict[str, Any]]:
    ConceptFamily = str(ConceptSpec["conceptFamily"])
    ConceptTitle = str(ConceptSpec["title"])
    MixedOperationGroup = str(ConceptSpec.get("mixedOperationGroup") or "")
    DigitConfig = _MmCompetitionDigitConfig(ConceptTitle, ConceptFamily)
    AddLessConfig = _MmCompetitionAddLessConfig(SectionDefinition["key"], ConceptTitle, ConceptFamily) if ConceptFamily in {"ADD_LESS", "DECIMAL_ADD_LESS", "INTEGERS"} else {}
    if SectionDefinition.get("key") == "MM_BODMAS_PERCENTAGE" and ConceptFamily == "BODMAS":
        return [
            _BuildMmCompetitionBodmasChallengeQuestion(
                Seed=f"{Seed}-BODMAS-{Index}",
                VariantIndex=Index,
            )
            for Index in range(max(RequiredCount, 1))
        ][:RequiredCount]

    if SectionDefinition.get("key") == "MM_BODMAS_PERCENTAGE" and ConceptFamily == "SOLVE_EQUATION":
        return [
            _BuildMmCompetitionSolveEquationChallengeQuestion(
                Seed=f"{Seed}-SOLVE-EQUATION-{Index}",
                VariantIndex=Index,
            )
            for Index in range(max(RequiredCount, 1))
        ][:RequiredCount]

    if SectionDefinition.get("key") == "MM_FINANCIAL" and ConceptFamily == "PROFIT_LOSS":
        return [
            _BuildMmCompetitionProfitLossQuestion(
                Seed=f"{Seed}-PROFIT-LOSS-{Index}",
                VariantTitle=ConceptTitle,
            )
            for Index in range(max(RequiredCount, 1))
        ][:RequiredCount]

    Config = MMConfig(
        ModuleCode=getattr(ModuleRecord, "module_code", "MM") or "MM",
        LevelCode=getattr(LevelRecord, "level_code", "MM-L1") or "MM-L1",
        LessonNumber=int(getattr(LessonRecord, "lesson_number", 1) or 1),
        DpsNumber=SectionDefinition["number"],
        DpsTitle=ConceptTitle,
        LessonTitle=getattr(LessonRecord, "lesson_title", "Mock Exam") or "Mock Exam",
        QuestionCount=max(RequiredCount, 1),
        Seed=Seed,
        ConceptFamily=ConceptFamily,
        OperationFocus=OperationFocusForConcept(ConceptFamily),
        DigitPattern="MASTER_MODULE",
        Difficulty="MASTER",
        GeneratorConfig={
            "source": "MM_COMPETITION_SECTION_LOCKED_GENERATOR",
            "competitionSectionKey": SectionDefinition["key"],
            "competitionSectionNumber": SectionDefinition["number"],
            "competitionSectionTitle": SectionDefinition["title"],
            "mixedOperationGroup": MixedOperationGroup,
            **DigitConfig,
            **AddLessConfig,
            "activeSection": {
                "sectionNumber": SectionDefinition["number"],
                "sectionTitle": ConceptTitle,
                "questionCount": max(RequiredCount, 1),
                "conceptFamily": ConceptFamily,
                "mixedOperationGroup": MixedOperationGroup,
                **DigitConfig,
                **AddLessConfig,
            },
        },
    )
    Questions = GenerateMmQuestionSet(Config)
    return Questions[:RequiredCount]


def _CollectMmCompetitionSectionLockedQuestions(
    ModuleRecord: Module,
    LevelRecord: Level,
    Lessons: list[Lesson],
    TargetQuestionCount: int,
    SectionCountsOverride: dict[str, int] | None = None,
    ExcludedSignatures: set[str] | None = None,
    FreshnessWindowMockCount: int = MM_COMPETITION_RECENT_MOCK_FRESHNESS_WINDOW,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    # Resolved once, up front, for this level -- fails loudly here (before any
    # generation work happens) if this level has no registered mock structure,
    # instead of silently falling through to another level's sections.
    LevelConfig = _MmCompetitionLevelConfig(LevelRecord)
    SectionDefinitions = LevelConfig["sectionDefinitions"]
    SectionConceptPools = LevelConfig["sectionConceptPools"]
    ChallengeLessonFloors = LevelConfig["challengeLessonFloors"]
    OrderedConceptGroups = LevelConfig["orderedConceptGroups"]

    SectionCounts = _MmSectionCountMap(TargetQuestionCount, SectionDefinitions, SectionCountsOverride)
    # Sequential, gap-free display numbers for whichever sections actually
    # end up with questions -- see _DenseSectionNumbering's docstring. Used
    # below instead of each SectionDefinition's own static "number" so an
    # omitted section (whether zeroed by the admin or absent from this
    # level's own registry) never leaves a numbering gap anywhere
    # downstream (question metadata, section coverage, and therefore every
    # screen that reads them).
    DenseNumbers = _DenseSectionNumbering(SectionDefinitions, SectionCounts)
    Selected: list[dict[str, Any]] = []
    SectionCoverage: list[dict[str, Any]] = []
    RecentSignatures = set(ExcludedSignatures or set())
    UsedSignatures: set[str] = set()
    OrderedLessons = Lessons or [None]

    for SectionIndex, SectionDefinition in enumerate(SectionDefinitions):
        SectionKey = SectionDefinition["key"]
        RequiredCount = int(SectionCounts.get(SectionKey, 0) or 0)
        if RequiredCount <= 0:
            continue
        DisplayNumber = DenseNumbers[SectionKey]
        ConceptPool = SectionConceptPools.get(SectionKey, [])
        SectionQuestions: list[dict[str, Any]] = []
        ConceptCoverage: dict[str, int] = defaultdict(int)
        ConceptCoverageOrder: list[str] = []
        UsedWriteNumberPositions: set[int] = set()
        OrderedConceptSchedule = _MmCompetitionOrderedConceptSchedule(SectionKey, ConceptPool, RequiredCount, OrderedConceptGroups)
        Attempts = 0
        ChallengeLessons = _MmCompetitionChallengeLessons(Lessons, SectionKey, ChallengeLessonFloors) or OrderedLessons

        while len(SectionQuestions) < RequiredCount and Attempts < max(RequiredCount * 12, 48):
            if OrderedConceptSchedule:
                ConceptSpec = OrderedConceptSchedule[len(SectionQuestions)]
            else:
                ConceptSpec = ConceptPool[Attempts % len(ConceptPool)]
            LessonRecord = ChallengeLessons[(SectionIndex + Attempts) % len(ChallengeLessons)]
            Batch = _GenerateMmCompetitionConceptBatch(
                ModuleRecord=ModuleRecord,
                LevelRecord=LevelRecord,
                LessonRecord=LessonRecord,
                SectionDefinition=SectionDefinition,
                ConceptSpec=ConceptSpec,
                # Generate a full MM warm-up-to-challenge mini-set and select
                # from the challenge end. This keeps normal DPS generation
                # untouched while making competition mocks exam-worthy.
                RequiredCount=MM_COMPETITION_BATCH_SIZE,
                Seed=f"COMPETITION-MM-CHALLENGE-{SectionKey}-{ConceptSpec['conceptFamily']}-{uuid4().hex}-{Attempts}",
            )
            AcceptedFromThisTurn = False
            for Question in _MmCompetitionOrderedCandidates(Batch):
                Question = _ApplyMmCompetitionQuestionShaping(
                    Question,
                    SectionKey=SectionKey,
                    ConceptTitle=str(ConceptSpec["title"]),
                    Seed=f"MM-COMPETITION-SHAPE-{SectionKey}-{ConceptSpec['title']}-{Attempts}-{uuid4().hex}",
                )
                Metadata = Question.get("metadata") if isinstance(Question.get("metadata"), dict) else {}
                if str(ConceptSpec.get("title") or "").lower() == "write number from given position":
                    try:
                        PositionValue = int(Metadata.get("position"))
                    except Exception:
                        PositionValue = None
                    if PositionValue is not None and PositionValue in UsedWriteNumberPositions and len(UsedWriteNumberPositions) < 9:
                        continue
                Signature = _QuestionSignature(Question)
                if Signature in UsedSignatures:
                    continue
                if Signature in RecentSignatures and Attempts < max(RequiredCount * 4, 16):
                    continue
                UsedSignatures.add(Signature)
                Metadata = dict(Metadata)
                Metadata.update({
                    "competitionConceptKey": ConceptSpec["title"],
                    "competitionConceptName": ConceptSpec["title"],
                    "competitionAllowedConceptFamily": ConceptSpec["conceptFamily"],
                    "conceptName": ConceptSpec["title"],
                    "competitionSectionKey": SectionKey,
                    "competitionSectionNumber": DisplayNumber,
                    "competitionSectionTitle": _CompetitionSectionDisplayTitle(SectionDefinition, DisplayNumber),
                    "competitionSectionDisplayTitle": _CompetitionSectionDisplayTitle(SectionDefinition, DisplayNumber),
                    "competitionSectionLocked": True,
                    "competitionDifficultyProfile": "MM_COMPETITION_CHALLENGE",
                    "competitionChallengeLessonFloor": ChallengeLessonFloors.get(SectionKey, 20),
                    "section_number": DisplayNumber,
                    "section_title": _CompetitionSectionDisplayTitle(SectionDefinition, DisplayNumber),
                })
                QuestionCopy = dict(Question)
                QuestionCopy["metadata"] = Metadata
                SectionQuestions.append(_DecorateCompetitionSectionQuestion(QuestionCopy, SectionKey, SectionDefinition, DisplayNumber))
                if str(ConceptSpec.get("title") or "").lower() == "write number from given position":
                    PositionValue = Metadata.get("position")
                    if isinstance(PositionValue, int):
                        UsedWriteNumberPositions.add(PositionValue)
                ConceptName = str(ConceptSpec["title"])
                ConceptCoverage[ConceptName] += 1
                if ConceptName not in ConceptCoverageOrder:
                    ConceptCoverageOrder.append(ConceptName)
                AcceptedFromThisTurn = True
                break
            Attempts += 1
            if len(SectionQuestions) >= RequiredCount:
                break

        if len(SectionQuestions) < RequiredCount:
            api_error(
                400,
                "MM_COMPETITION_SECTION_GENERATION_INCOMPLETE",
                f"Could not generate the required {RequiredCount} fresh questions for {SectionDefinition['title']} without repeating the recent mock window.",
                {
                    "sectionKey": SectionKey,
                    "required": RequiredCount,
                    "generated": len(SectionQuestions),
                    "freshnessWindowMockCount": FreshnessWindowMockCount,
                    "recentBlockedSignatureCount": len(RecentSignatures),
                },
            )

        Selected.extend(SectionQuestions)
        SectionCoverage.append({
            "sectionKey": SectionKey,
            "sectionNumber": DisplayNumber,
            "sectionTitle": _CompetitionSectionDisplayTitle(SectionDefinition, DisplayNumber),
            "selectedQuestionCount": len(SectionQuestions),
            "availableQuestionCount": len(SectionQuestions),
            "locked": True,
            "concepts": [
                {"conceptName": Name, "selectedQuestionCount": ConceptCoverage[Name], "availableQuestionCount": ConceptCoverage[Name]}
                for Name in ConceptCoverageOrder
            ],
        })

    for Index, Question in enumerate(Selected, start=1):
        Question["question_number"] = Index

    CoveragePayload = {
        "targetQuestionCount": TargetQuestionCount,
        "selectedQuestionCount": len(Selected),
        "competitionStructure": "MM_10_SECTION_COMPETITION_MOCK_SECTION_LOCKED",
        "sectionCount": len(SectionCoverage),
        "sections": SectionCoverage,
        "generationErrors": [],
        "freshnessWindowMockCount": FreshnessWindowMockCount,
        "recentBlockedSignatureCount": len(RecentSignatures),
    }
    return Selected, CoveragePayload



def _GenerateImCompetitionConceptBatch(
    *,
    ModuleRecord: Module,
    LevelRecord: Level,
    LessonRecord: Lesson | None,
    SectionDefinition: dict[str, Any],
    ConceptSpec: dict[str, Any],
    RequiredCount: int,
    Seed: str,
) -> list[dict[str, Any]]:
    ConceptFamily = str(ConceptSpec["conceptFamily"])
    ConceptTitle = str(ConceptSpec["title"])
    ExtraFlags = {Key: Value for Key, Value in ConceptSpec.items() if Key not in {"conceptFamily", "title"}}

    Config = IMConfig(
        ModuleCode=getattr(ModuleRecord, "module_code", "IM") or "IM",
        LevelCode=getattr(LevelRecord, "level_code", "IM-L4") or "IM-L4",
        LessonNumber=int(getattr(LessonRecord, "lesson_number", 1) or 1),
        DpsNumber=SectionDefinition["number"],
        DpsTitle=ConceptTitle,
        LessonTitle=getattr(LessonRecord, "lesson_title", "Mock Exam") or "Mock Exam",
        QuestionCount=max(RequiredCount, 1),
        Seed=Seed,
        ConceptFamily=ConceptFamily,
        OperationFocus=ImOperationFocusForConcept(ConceptFamily),
        DigitPattern="INTERMEDIATE_MODULE",
        Difficulty="INTERMEDIATE",
        GeneratorConfig={
            "forceSingleSection": True,
            "source": "IM_COMPETITION_SECTION_LOCKED_GENERATOR",
            "competitionSectionKey": SectionDefinition["key"],
            "competitionSectionNumber": SectionDefinition["number"],
            "competitionSectionTitle": SectionDefinition["title"],
            **ExtraFlags,
        },
    )
    Questions = GenerateImQuestionSet(Config)
    return Questions[:RequiredCount]


def _CollectImCompetitionSectionLockedQuestions(
    ModuleRecord: Module,
    LevelRecord: Level,
    Lessons: list[Lesson],
    TargetQuestionCount: int,
    SectionCountsOverride: dict[str, int] | None = None,
    ExcludedSignatures: set[str] | None = None,
    FreshnessWindowMockCount: int = MM_COMPETITION_RECENT_MOCK_FRESHNESS_WINDOW,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    # Resolved once, up front, for this level -- fails loudly here (before any
    # generation work happens) if this level has no registered mock structure,
    # instead of silently falling through to another level's sections. IM
    # mocks are designed level by level (confirmed with Shailesh), so this
    # lookup is what lets IM-L1/L2/L3 get their own distinct structures later
    # without ever risking IM-L4's sections leaking into them.
    LevelConfig = _ImCompetitionLevelConfig(LevelRecord)
    SectionDefinitions = LevelConfig["sectionDefinitions"]
    SectionConceptPools = LevelConfig["sectionConceptPools"]

    SectionCounts = _ImSectionCountMap(TargetQuestionCount, SectionDefinitions, SectionCountsOverride)
    # Sequential, gap-free display numbers for whichever sections actually
    # end up with questions -- see _DenseSectionNumbering's docstring.
    DenseNumbers = _DenseSectionNumbering(SectionDefinitions, SectionCounts)
    Selected: list[dict[str, Any]] = []
    SectionCoverage: list[dict[str, Any]] = []
    RecentSignatures = set(ExcludedSignatures or set())
    UsedSignatures: set[str] = set()
    OrderedLessons = Lessons or [None]

    for SectionIndex, SectionDefinition in enumerate(SectionDefinitions):
        SectionKey = SectionDefinition["key"]
        RequiredCount = int(SectionCounts.get(SectionKey, 0) or 0)
        if RequiredCount <= 0:
            continue
        DisplayNumber = DenseNumbers[SectionKey]
        ConceptPool = SectionConceptPools.get(SectionKey, [])
        SectionQuestions: list[dict[str, Any]] = []
        ConceptCoverage: dict[str, int] = defaultdict(int)
        ConceptCoverageOrder: list[str] = []
        # One slot per required question, each pre-assigned to a concept by
        # _ImCompetitionOrderedConceptSchedule so every concept in the section
        # gets an equal (base, +1 for the remainder) share -- generating one
        # question per slot strictly in schedule order, instead of pulling a
        # multi-question batch per concept and greedily filling however many
        # slots happen to be open, is what actually guarantees that equal
        # split: a batch-based approach lets one concept's batch silently eat
        # slots the schedule meant for a different concept the moment any
        # duplicate gets skipped, which is exactly what under-represented some
        # concepts before.
        OrderedConceptSchedule = _ImCompetitionOrderedConceptSchedule(ConceptPool, RequiredCount) or []

        for SlotIndex, ConceptSpec in enumerate(OrderedConceptSchedule):
            LessonRecord = OrderedLessons[(SectionIndex + SlotIndex) % len(OrderedLessons)]
            AcceptedQuestion: dict[str, Any] | None = None
            for RetryIndex in range(IM_COMPETITION_SLOT_MAX_RETRIES):
                Batch = _GenerateImCompetitionConceptBatch(
                    ModuleRecord=ModuleRecord,
                    LevelRecord=LevelRecord,
                    LessonRecord=LessonRecord,
                    SectionDefinition=SectionDefinition,
                    ConceptSpec=ConceptSpec,
                    RequiredCount=1,
                    Seed=f"COMPETITION-IM-{SectionKey}-{ConceptSpec['conceptFamily']}-SLOT{SlotIndex}-{uuid4().hex}-{RetryIndex}",
                )
                if not Batch:
                    continue
                Candidate = Batch[0]
                Signature = _QuestionSignature(Candidate)
                if Signature in UsedSignatures:
                    continue
                if Signature in RecentSignatures and RetryIndex < IM_COMPETITION_SLOT_MAX_RETRIES // 2:
                    continue
                AcceptedQuestion = Candidate
                UsedSignatures.add(Signature)
                break

            if AcceptedQuestion is None:
                api_error(
                    400,
                    "IM_COMPETITION_SECTION_GENERATION_INCOMPLETE",
                    f"Could not generate a fresh '{ConceptSpec['title']}' question for {SectionDefinition['title']} without repeating the recent mock window.",
                    {
                        "sectionKey": SectionKey,
                        "conceptTitle": ConceptSpec["title"],
                        "slotIndex": SlotIndex,
                        "required": RequiredCount,
                        "generated": len(SectionQuestions),
                        "freshnessWindowMockCount": FreshnessWindowMockCount,
                        "recentBlockedSignatureCount": len(RecentSignatures),
                    },
                )

            Metadata = AcceptedQuestion.get("metadata") if isinstance(AcceptedQuestion.get("metadata"), dict) else {}
            Metadata = dict(Metadata)
            Metadata.update({
                "competitionConceptKey": ConceptSpec["title"],
                "competitionConceptName": ConceptSpec["title"],
                "competitionAllowedConceptFamily": ConceptSpec["conceptFamily"],
                "conceptName": ConceptSpec["title"],
                "competitionSectionKey": SectionKey,
                "competitionSectionNumber": DisplayNumber,
                "competitionSectionTitle": _CompetitionSectionDisplayTitle(SectionDefinition, DisplayNumber),
                "competitionSectionDisplayTitle": _CompetitionSectionDisplayTitle(SectionDefinition, DisplayNumber),
                "competitionSectionLocked": True,
                "competitionDifficultyProfile": f"IM_COMPETITION_{str(getattr(LevelRecord, 'level_code', '') or 'UNKNOWN').replace('-', '_')}",
                "section_number": DisplayNumber,
                "section_title": _CompetitionSectionDisplayTitle(SectionDefinition, DisplayNumber),
            })
            QuestionCopy = dict(AcceptedQuestion)
            QuestionCopy["metadata"] = Metadata
            SectionQuestions.append(_DecorateCompetitionSectionQuestion(QuestionCopy, SectionKey, SectionDefinition, DisplayNumber))
            ConceptName = str(ConceptSpec["title"])
            ConceptCoverage[ConceptName] += 1
            if ConceptName not in ConceptCoverageOrder:
                ConceptCoverageOrder.append(ConceptName)

        Selected.extend(SectionQuestions)
        SectionCoverage.append({
            "sectionKey": SectionKey,
            "sectionNumber": DisplayNumber,
            "sectionTitle": _CompetitionSectionDisplayTitle(SectionDefinition, DisplayNumber),
            "selectedQuestionCount": len(SectionQuestions),
            "availableQuestionCount": len(SectionQuestions),
            "locked": True,
            "concepts": [
                {"conceptName": Name, "selectedQuestionCount": ConceptCoverage[Name], "availableQuestionCount": ConceptCoverage[Name]}
                for Name in ConceptCoverageOrder
            ],
        })

    for Index, Question in enumerate(Selected, start=1):
        Question["question_number"] = Index

    CoveragePayload = {
        "targetQuestionCount": TargetQuestionCount,
        "selectedQuestionCount": len(Selected),
        "competitionStructure": "IM_8_SECTION_COMPETITION_MOCK_SECTION_LOCKED",
        "sectionCount": len(SectionCoverage),
        "sections": SectionCoverage,
        "generationErrors": [],
        "freshnessWindowMockCount": FreshnessWindowMockCount,
        "recentBlockedSignatureCount": len(RecentSignatures),
    }
    return Selected, CoveragePayload


def CompetitionMockSectionPlan(db: Session, *, LevelId: str, TotalQuestions: int | None = None, TotalMarks: int | None = None) -> dict[str, Any]:
    # Admin-chosen total marks for this mock, 10-100 inclusive, default 100
    # -- applies uniformly to every module/level below, whether it has a
    # weighted (Concept Drill/Skill Stacker) section or not (Shailesh,
    # 2026-09-01: "that should not matter at all"). A level with a weighted
    # section spends this on the balance in _BalanceCompetitionMockSectionCounts;
    # a flat level (no weighted section) never reads it at all -- its own
    # RequestedQuestionCount/TotalQuestions IS the marks total already, one
    # mark per question, unchanged from before.
    MarksTargetClamped = max(10, min(100, int(TotalMarks))) if TotalMarks else 100
    ModuleRecord, LevelRecord, Lessons, DpsRows = _LevelRecords(db, LevelId)
    if _IsMasterModule(ModuleRecord):
        # Resolved via the level registry (not the bare global) so that
        # previewing a mock plan for an unconfigured MM level fails loudly
        # here too, not just at actual generation time.
        MmLevelConfig = _MmCompetitionLevelConfig(LevelRecord)
        MmSectionDefinitions = MmLevelConfig["sectionDefinitions"]
        MmSectionConceptPools = MmLevelConfig["sectionConceptPools"]
        RequestedQuestionCount = int(TotalQuestions or MM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT)
        Sections, RequestedQuestionCount = _CompetitionMockSectionPlanSections(
            MmSectionDefinitions, MmSectionConceptPools, RequestedQuestionCount, MM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT, MarksTargetClamped,
        )
        return {
            "moduleId": ModuleRecord.id,
            "moduleCode": ModuleRecord.module_code,
            "moduleName": ModuleRecord.module_name,
            "levelId": LevelRecord.id,
            "levelCode": LevelRecord.level_code,
            "levelName": LevelRecord.level_name,
            "totalQuestions": RequestedQuestionCount,
            "structure": "MM_10_SECTION_COMPETITION_MOCK",
            "sections": Sections,
        }

    if _IsIntermediateModule(ModuleRecord):
        # Same reasoning as the MM branch above -- resolve via the level
        # registry so an unconfigured IM level (e.g. IM-L1/L2/L3 today) fails
        # loudly at preview time instead of silently showing IM-L4's sections
        # under a different level's name.
        ImLevelConfig = _ImCompetitionLevelConfig(LevelRecord)
        ImSectionDefinitions = ImLevelConfig["sectionDefinitions"]
        ImSectionConceptPools = ImLevelConfig["sectionConceptPools"]
        RequestedQuestionCount = int(TotalQuestions or IM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT)
        Sections, RequestedQuestionCount = _CompetitionMockSectionPlanSections(
            ImSectionDefinitions, ImSectionConceptPools, RequestedQuestionCount, IM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT, MarksTargetClamped,
        )
        return {
            "moduleId": ModuleRecord.id,
            "moduleCode": ModuleRecord.module_code,
            "moduleName": ModuleRecord.module_name,
            "levelId": LevelRecord.id,
            "levelCode": LevelRecord.level_code,
            "levelName": LevelRecord.level_name,
            "totalQuestions": RequestedQuestionCount,
            "structure": "IM_8_SECTION_COMPETITION_MOCK",
            "sections": Sections,
        }

    if _IsPreparatoryModule(ModuleRecord):
        # Same reasoning as the MM/IM branches above -- resolve via PM's own
        # level registry so an unconfigured PM level fails loudly at preview
        # time instead of silently falling through to the generic
        # non-sectioned pool below.
        PmLevelConfig = PmCompetitionLevelConfig(LevelRecord)
        PmSectionDefinitions = PmLevelConfig["sectionDefinitions"]
        PmSectionConceptPools = PmLevelConfig["sectionConceptPools"]
        RequestedQuestionCount = int(TotalQuestions or PM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT)
        Sections, RequestedQuestionCount = _CompetitionMockSectionPlanSections(
            PmSectionDefinitions, PmSectionConceptPools, RequestedQuestionCount, PM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT, MarksTargetClamped,
        )
        return {
            "moduleId": ModuleRecord.id,
            "moduleCode": ModuleRecord.module_code,
            "moduleName": ModuleRecord.module_name,
            "levelId": LevelRecord.id,
            "levelCode": LevelRecord.level_code,
            "levelName": LevelRecord.level_name,
            "totalQuestions": RequestedQuestionCount,
            "structure": "PM_SECTION_COMPETITION_MOCK",
            "sections": Sections,
        }

    if _IsBridgeModule(ModuleRecord):
        # Regression fix (2026-08-07, Shailesh, live-verification session):
        # BM had no branch here at all, so it fell all the way through to
        # the generic DPS-title fallback below -- which derives its own
        # sectionKey per section as `Title.upper().replace(" ", "_")[:80]`,
        # totally unrelated to BmCompetitionLevelConfig's real section keys
        # that CollectBmCompetitionSectionLockedQuestions/
        # _RedistributeSectionCounts actually key off of. The admin's Section
        # Allocation panel (built from THIS endpoint's sectionKey values) sent
        # those fallback keys back as SectionCountsOverride at generation
        # time; every key failed to match a real BmCompetitionLevelConfig
        # section, so every section's override resolved to 0, no section had
        # a positive RequiredCount, and CollectBmCompetitionSectionLockedQuestions
        # returned an empty question list -- with NO error, because "0
        # required questions" isn't itself invalid. The mock silently saved
        # as a DRAFT with total_questions = 0. Resolving via the real level
        # registry, same as MM/IM/PM above, makes the admin's live preview
        # keys the same keys generation actually understands.
        BmLevelConfig = BmCompetitionLevelConfig(LevelRecord)
        BmSectionDefinitions = BmLevelConfig["sectionDefinitions"]
        BmSectionConceptPools = BmLevelConfig["sectionConceptPools"]
        RequestedQuestionCount = int(TotalQuestions or BM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT)
        Sections, RequestedQuestionCount = _CompetitionMockSectionPlanSections(
            BmSectionDefinitions, BmSectionConceptPools, RequestedQuestionCount, BM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT, MarksTargetClamped,
        )
        return {
            "moduleId": ModuleRecord.id,
            "moduleCode": ModuleRecord.module_code,
            "moduleName": ModuleRecord.module_name,
            "levelId": LevelRecord.id,
            "levelCode": LevelRecord.level_code,
            "levelName": LevelRecord.level_name,
            "totalQuestions": RequestedQuestionCount,
            "structure": "BM_SECTION_COMPETITION_MOCK",
            "sections": Sections,
        }

    if _IsYoungLearnersModule(ModuleRecord):
        # Added 2026-08-11, Shailesh -- same fix-on-day-one reasoning as the
        # BM branch just above: without this branch, YLM would fall all the
        # way through to the generic DPS-title fallback below, whose
        # sectionKey values (derived from Title.upper().replace(" ", "_"))
        # would never match YLM_COMPETITION_LEVEL_REGISTRY's real section
        # keys (YLM_L1_ADDITION etc.), so every SectionCountsOverride the
        # admin's Section Allocation panel sends back at generation time
        # would resolve to 0 required questions per section and silently
        # produce an empty DRAFT mock -- exactly the bug class the BM
        # regression fix above already documents.
        YlmLevelConfig = YlmCompetitionLevelConfig(LevelRecord)
        YlmSectionDefinitions = YlmLevelConfig["sectionDefinitions"]
        YlmSectionConceptPools = YlmLevelConfig["sectionConceptPools"]
        RequestedQuestionCount = int(TotalQuestions or YLM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT)
        Sections, RequestedQuestionCount = _CompetitionMockSectionPlanSections(
            YlmSectionDefinitions, YlmSectionConceptPools, RequestedQuestionCount, YLM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT, MarksTargetClamped,
        )
        return {
            "moduleId": ModuleRecord.id,
            "moduleCode": ModuleRecord.module_code,
            "moduleName": ModuleRecord.module_name,
            "levelId": LevelRecord.id,
            "levelCode": LevelRecord.level_code,
            "levelName": LevelRecord.level_name,
            "totalQuestions": RequestedQuestionCount,
            "structure": "YLM_SECTION_COMPETITION_MOCK",
            "sections": Sections,
        }

    RequestedQuestionCount = int(TotalQuestions or DEFAULT_COMPETITION_MOCK_QUESTION_COUNT)
    SectionsByDps = _ActiveSectionsByDps(db, DpsRows)
    UniqueSections: dict[str, dict[str, Any]] = {}
    for DpsRecord in DpsRows:
        for Section in SectionsByDps.get(DpsRecord.id, []):
            Title = _NormalizeText(Section.section_title) or _NormalizeText(Section.concept_family) or DpsRecord.dps_title
            Key = Title.upper().replace(" ", "_")[:80]
            if Key not in UniqueSections:
                UniqueSections[Key] = {
                    "sectionKey": Key,
                    "sectionNumber": len(UniqueSections) + 1,
                    "sectionTitle": Title,
                    "questionCount": 0,
                    "locked": False,
                }
    if not UniqueSections:
        UniqueSections["GENERAL_COMPETITION_PRACTICE"] = {
            "sectionKey": "GENERAL_COMPETITION_PRACTICE",
            "sectionNumber": 1,
            "sectionTitle": "Mock Practice",
            "questionCount": RequestedQuestionCount,
            "locked": False,
        }
    Base = RequestedQuestionCount // len(UniqueSections)
    Remainder = RequestedQuestionCount % len(UniqueSections)
    Sections = list(UniqueSections.values())
    for Index, Section in enumerate(Sections):
        Section["questionCount"] = Base + (1 if Index < Remainder else 0)
    return {
        "moduleId": ModuleRecord.id,
        "moduleCode": ModuleRecord.module_code,
        "moduleName": ModuleRecord.module_name,
        "levelId": LevelRecord.id,
        "levelCode": LevelRecord.level_code,
        "levelName": LevelRecord.level_name,
        "totalQuestions": RequestedQuestionCount,
        "structure": "LEVEL_SECTION_COMPETITION_MOCK",
        "sections": Sections,
    }


def _TitleWithShownNumber(Title: Any, ShownNumber: Any) -> Any:
    """'Section 3 - Add/Less' shown as section 2 -> 'Section 2 - Add/Less'."""
    try:
        Number = int(ShownNumber)
    except Exception:
        return Title
    Match = re.match(r"^\s*Section\s+(\d+)\s*-\s*(.+)$", str(Title or ""))
    if Match and int(Match.group(1)) != Number:
        return f"Section {Number} - {Match.group(2).strip()}"
    return Title


def _WholeNumber(Raw: Any) -> int | None:
    """3, 3.0 and "3" -> 3; fractions, booleans and text -> None."""
    if isinstance(Raw, bool) or Raw is None:
        return None
    try:
        Value = Decimal(str(Raw).strip())
    except Exception:
        return None
    if not Value.is_finite() or Value != Value.to_integral_value():
        return None
    return int(Value)


def _ValidatedMockSectionPlan(
    SectionDefinitions: list[dict[str, Any]],
    SectionPlan: list[dict[str, Any]],
    MarksTarget: int,
) -> tuple[dict[str, int], dict[str, int]]:
    """The Mock Studio's section table (2026-11-09, Shailesh: per-section
    marks for mocks, same freedom as assessments). Returns (counts, marks)
    for every section of the level. Rules:
      - every section of the level is listed exactly once; a section left
        out has 0 questions;
      - marks per question are whole numbers from 1 to 100;
      - at least one section is in;
      - questions x marks over the included sections equal Total Marks
        exactly; the mock has 10-100 questions."""
    Known = {Section["key"]: Section for Section in SectionDefinitions}
    Counts: dict[str, int] = {}
    Marks: dict[str, int] = {}
    for Row in SectionPlan or []:
        Key = _NormalizeText((Row or {}).get("sectionKey"))
        if Key not in Known:
            api_error(400, "UNKNOWN_MOCK_SECTION", f"Section '{Key or '?'}' is not part of this level. Reload the page and try again.")
        if Key in Counts:
            api_error(400, "DUPLICATE_MOCK_SECTION", f"Section '{Known[Key]['title']}' is listed twice.")
        Count = _WholeNumber(Row.get("questionCount"))
        if Count is None or Count < 0:
            api_error(400, "INVALID_QUESTION_COUNT", f"Questions for '{Known[Key]['title']}' must be a whole number, 0 or more. Use 0 to leave the section out.")
        MarksEach = _WholeNumber(Row.get("marksPerQuestion"))
        if MarksEach is None or MarksEach < 1 or MarksEach > 100:
            api_error(400, "INVALID_SECTION_MARKS", f"Marks for each question in '{Known[Key]['title']}' must be a whole number from 1 to 100.")
        Counts[Key] = Count
        Marks[Key] = MarksEach
    Missing = [Section["title"] for Section in SectionDefinitions if Section["key"] not in Counts]
    if Missing:
        api_error(400, "FULL_SECTION_COVERAGE_REQUIRED", f"Every section must be listed. Missing: {', '.join(Missing)}. To leave one out, set its questions to 0.")
    if not any(Count > 0 for Count in Counts.values()):
        api_error(400, "MOCK_NEEDS_A_SECTION", "Keep at least one section in the mock.")
    QuestionTotal = sum(Counts.values())
    if QuestionTotal < 10:
        api_error(400, "INVALID_QUESTION_COUNT", "Mock exams must contain at least 10 questions.")
    if QuestionTotal > 100:
        api_error(400, "INVALID_QUESTION_COUNT", "Mock exams cannot exceed 100 questions.")
    MarksTotal = sum(Counts[Key] * Marks[Key] for Key in Counts)
    if MarksTotal != MarksTarget:
        Gap = MarksTotal - MarksTarget
        api_error(
            400,
            "COMPETITION_MOCK_MARKS_INVALID",
            f"The sections add up to {MarksTotal} marks, {abs(Gap)} {'over' if Gap > 0 else 'short of'} the Total Marks of {MarksTarget}. "
            "Change a section's questions or marks each so they add up exactly.",
        )
    return Counts, Marks


def _NormalizeSectionCounts(SectionCounts: dict[str, Any] | None) -> dict[str, int]:
    Normalized: dict[str, int] = {}
    for Key, Value in (SectionCounts or {}).items():
        CleanKey = _NormalizeText(Key)
        if not CleanKey:
            continue
        try:
            Count = int(Value)
        except Exception:
            Count = 0
        if Count > 0:
            Normalized[CleanKey] = Count
    return Normalized


def _SafeJsonLoads(Value: str | None, Fallback: Any) -> Any:
    if not Value:
        return Fallback
    try:
        return json.loads(Value)
    except Exception:
        return Fallback


def _NormalizeText(Value: Any) -> str:
    return str(Value or "").strip()


def _NormalizedSearchText(*Values: Any) -> str:
    return " ".join(_NormalizeText(Value).lower() for Value in Values if _NormalizeText(Value))


def _IsMasterModule(ModuleRecord: Module) -> bool:
    ModuleCode = _NormalizeText(getattr(ModuleRecord, "module_code", "")).upper()
    ModuleName = _NormalizeText(getattr(ModuleRecord, "module_name", "")).lower()
    return ModuleCode == "MM" or "master module" in ModuleName


def _IsIntermediateModule(ModuleRecord: Module) -> bool:
    ModuleCode = _NormalizeText(getattr(ModuleRecord, "module_code", "")).upper()
    ModuleName = _NormalizeText(getattr(ModuleRecord, "module_name", "")).lower()
    return ModuleCode == "IM" or "intermediate module" in ModuleName


def _IsPreparatoryModule(ModuleRecord: Module) -> bool:
    ModuleCode = _NormalizeText(getattr(ModuleRecord, "module_code", "")).upper()
    ModuleName = _NormalizeText(getattr(ModuleRecord, "module_name", "")).lower()
    return ModuleCode == "PM" or "preparatory module" in ModuleName


def _IsBridgeModule(ModuleRecord: Module) -> bool:
    ModuleCode = _NormalizeText(getattr(ModuleRecord, "module_code", "")).upper()
    ModuleName = _NormalizeText(getattr(ModuleRecord, "module_name", "")).lower()
    return ModuleCode == "BM" or "bridge module" in ModuleName


def _IsYoungLearnersModule(ModuleRecord: Module) -> bool:
    ModuleCode = _NormalizeText(getattr(ModuleRecord, "module_code", "")).upper()
    ModuleName = _NormalizeText(getattr(ModuleRecord, "module_name", "")).lower()
    return ModuleCode == "YLM" or "young learners module" in ModuleName


def _QuestionSourceText(Question: dict[str, Any], FallbackTitle: str) -> str:
    Metadata = Question.get("metadata") if isinstance(Question.get("metadata"), dict) else {}
    return _NormalizedSearchText(
        Metadata.get("sectionTitle"),
        Metadata.get("section_title"),
        Metadata.get("conceptFamily"),
        Metadata.get("concept_family"),
        Metadata.get("competitionConceptKey"),
        Metadata.get("sourceDpsTitle"),
        FallbackTitle,
        Question.get("question_text"),
    )


def _QuestionMetadata(Question: dict[str, Any]) -> dict[str, Any]:
    Metadata = Question.get("metadata")
    return Metadata if isinstance(Metadata, dict) else {}


def _QuestionConceptFamily(Question: dict[str, Any], FallbackTitle: str) -> str:
    Metadata = _QuestionMetadata(Question)
    RawConcept = (
        Metadata.get("concept_family")
        or Metadata.get("conceptFamily")
        or Metadata.get("competitionConceptKey")
        or FallbackTitle
    )
    return _NormalizeText(RawConcept).upper()


def _QuestionSectionTitleText(Question: dict[str, Any], FallbackTitle: str) -> str:
    Metadata = _QuestionMetadata(Question)
    return _NormalizedSearchText(
        Metadata.get("section_title"),
        Metadata.get("sectionTitle"),
        Metadata.get("source_section_title"),
        Metadata.get("sourceSectionTitle"),
        FallbackTitle,
        Question.get("question_text"),
    )


def _MmCompetitionSectionKeys(Question: dict[str, Any], FallbackTitle: str) -> list[str]:
    """Map generated MM questions into the approved 10 competition sections.

    The competition mock must reuse Learning Path Studio's MM generators while
    grouping generated questions by competition-family.  The mapping is based on
    the generator's concept-family metadata first and text only as a fallback so
    stale titles or section labels do not narrow a competition section to one
    small worksheet subtype.
    """
    ConceptFamily = _QuestionConceptFamily(Question, FallbackTitle)
    Text = _QuestionSourceText(Question, FallbackTitle)
    SectionText = _QuestionSectionTitleText(Question, FallbackTitle)

    SkillDrillFamilies = {"SKILL_STACKER", "CONCEPT_DRILL"}
    FinancialFamilies = {"SIMPLE_INTEREST", "PROFIT_LOSS", "FIND_SELLING_PRICE", "FIND_COST_PRICE"}
    BodmasPercentageFamilies = {"BODMAS", "PERCENTAGE_ADD_LESS", "PERCENTAGE_VALUE", "PERCENTAGE_INCREASE_DECREASE", "SOLVE_EQUATION"}
    PositionalFamilies = {"ANSWER_POSITION"}
    AddLessFamilies = {"ADD_LESS", "DECIMAL_ADD_LESS", "INTEGERS"}
    MultiplicationFamilies = {"WHOLE_NUMBER_MULTIPLICATION", "DECIMAL_MULTIPLICATION"}
    DivisionFamilies = {"WHOLE_NUMBER_DIVISION", "DECIMAL_DIVISION"}
    SquaresRootsFamilies = {"SQUARES", "SQUARE_ROOT"}
    CubesRootsFamilies = {"CUBES", "CUBE_ROOT"}

    if ConceptFamily in SkillDrillFamilies or any(Term in Text for Term in ["skill stacker", "concept drill"]):
        return ["MM_SKILL_DRILL"]

    if ConceptFamily in FinancialFamilies or any(Term in Text for Term in ["profit", "loss", "simple interest", "selling price", "cost price"]):
        return ["MM_FINANCIAL"]

    if ConceptFamily in BodmasPercentageFamilies or any(Term in Text for Term in ["bodmas", "percentage", "percent", "add percentage", "less percentage", "solve equation"]):
        return ["MM_BODMAS_PERCENTAGE"]

    if ConceptFamily in PositionalFamilies or any(Term in Text for Term in ["position", "placement", "natural number"]):
        return ["MM_POSITIONAL_PLACEMENT"]

    if ConceptFamily in AddLessFamilies or any(Term in Text for Term in ["add-less", "add less", "add/less", "borrowing", "integer", "fast visualisation", "fast visualization"]):
        # Both approved Add/Less competition sections must draw from the full MM
        # Add/Less family: ordinary stacks, decimals, fast visualisation,
        # integers, borrowing, exact digit sheets, and related workbook-valid
        # Add/Less variants.  Do not narrow Section 2 to only visual titles.
        return ["MM_ABACUS_ADD_LESS", "MM_VISUAL_ADD_LESS"]

    if ConceptFamily == "MULTIPLICATION_DIVISION_MIXED":
        if any(Term in SectionText for Term in ["division", "divide", "÷"]):
            return ["MM_DIVISION"]
        if any(Term in SectionText for Term in ["multiplication", " x ", "×", "times"]):
            return ["MM_MULTIPLICATION"]
        return ["MM_MULTIPLICATION", "MM_DIVISION"]

    if ConceptFamily in SquaresRootsFamilies or any(Term in Text for Term in ["square root", "squareroot", "squares"]):
        return ["MM_SQUARES_ROOTS"]

    if ConceptFamily in CubesRootsFamilies or any(Term in Text for Term in ["cube root", "cuberoot", "cubes"]):
        return ["MM_CUBES_ROOTS"]

    if ConceptFamily == "MIXED_SQUARE_CUBE":
        return ["MM_SQUARES_ROOTS", "MM_CUBES_ROOTS"]

    if ConceptFamily == "MIXED_ROOTS":
        return ["MM_SQUARES_ROOTS", "MM_CUBES_ROOTS"]

    if ConceptFamily in DivisionFamilies or any(Term in Text for Term in ["division", "÷", "divide"]):
        return ["MM_DIVISION"]

    if ConceptFamily in MultiplicationFamilies or any(Term in Text for Term in ["multiplication", "×", " x ", "times"]):
        return ["MM_MULTIPLICATION"]

    return []


def _NormalizeSignatureScalar(Value: Any) -> str:
    RawText = _NormalizeText(Value)
    if not RawText:
        return ""
    CollapsedText = re.sub(r"\s+", " ", RawText).strip().lower()
    try:
        DecimalValue = Decimal(CollapsedText)
    except Exception:
        return CollapsedText
    return _PlainDecimalText(DecimalValue)


def _NormalizeSignatureValue(Value: Any) -> Any:
    if isinstance(Value, dict):
        return {
            _NormalizeSignatureScalar(Key): _NormalizeSignatureValue(Value[Key])
            for Key in sorted(Value.keys(), key=lambda Item: _NormalizeSignatureScalar(Item))
        }
    if isinstance(Value, (list, tuple)):
        return [_NormalizeSignatureValue(Item) for Item in Value]
    return _NormalizeSignatureScalar(Value)


def _QuestionSignature(Question: dict[str, Any]) -> str:
    """Build a stable content signature for duplicate detection.

    Volatile fields such as seed, generated question number, source DPS, and
    mock id are intentionally excluded. The goal is to identify the same sum or
    prompt even when it appears in a different mock paper.
    """
    SignaturePayload = {
        "questionText": _NormalizeSignatureScalar(Question.get("question_text")),
        "operands": _NormalizeSignatureValue(Question.get("operands") or []),
        "operators": _NormalizeSignatureValue(Question.get("operators") or []),
        "correctAnswer": _NormalizeSignatureScalar(Question.get("correct_answer")),
    }
    return json.dumps(SignaturePayload, sort_keys=True, separators=(",", ":"))


def _StoredMockQuestionDict(QuestionRecord: CompetitionMockQuestion) -> dict[str, Any]:
    return {
        "question_text": QuestionRecord.question_text,
        "operands": _SafeJsonLoads(QuestionRecord.operands_json, []),
        "operators": _SafeJsonLoads(QuestionRecord.operators_json, []),
        "correct_answer": QuestionRecord.correct_answer,
        "metadata": _SafeJsonLoads(QuestionRecord.metadata_json, {}),
    }


def _RecentMmCompetitionQuestionSignatures(
    db: Session,
    *,
    ModuleRecord: Module,
    LevelRecord: Level,
    WindowMockCount: int = MM_COMPETITION_RECENT_MOCK_FRESHNESS_WINDOW,
) -> set[str]:
    RecentMocks = (
        db.query(CompetitionMockExam)
        .filter(
            CompetitionMockExam.module_id == ModuleRecord.id,
            CompetitionMockExam.level_id == LevelRecord.id,
            CompetitionMockExam.is_active == True,
            # Only earlier mocks count as "recent mocks" (2026-11-02).
            MockPaperCondition(),
        )
        .order_by(CompetitionMockExam.created_at.desc(), CompetitionMockExam.id.desc())
        .limit(max(0, int(WindowMockCount or 0)))
        .all()
    )
    MockIds = [MockRecord.id for MockRecord in RecentMocks]
    if not MockIds:
        return set()

    RecentQuestions = (
        db.query(CompetitionMockQuestion)
        .filter(CompetitionMockQuestion.mock_exam_id.in_(MockIds))
        .all()
    )
    return {
        _QuestionSignature(_StoredMockQuestionDict(QuestionRecord))
        for QuestionRecord in RecentQuestions
    }


def _AllocateCompetitionSectionCounts(TargetQuestionCount: int, AvailableBySection: dict[str, int]) -> dict[str, int]:
    ActiveSections = [
        Section["key"]
        for Section in MM_COMPETITION_SECTION_DEFINITIONS
        if AvailableBySection.get(Section["key"], 0) > 0
    ]
    if not ActiveSections:
        return {}

    Requested = max(1, TargetQuestionCount)
    Counts = {SectionKey: 0 for SectionKey in ActiveSections}
    Base = Requested // len(ActiveSections)
    Remainder = Requested % len(ActiveSections)
    for Index, SectionKey in enumerate(ActiveSections):
        Counts[SectionKey] = Base + (1 if Index < Remainder else 0)

    RemainingToAllocate = 0
    for SectionKey in list(Counts.keys()):
        Available = AvailableBySection.get(SectionKey, 0)
        if Counts[SectionKey] > Available:
            RemainingToAllocate += Counts[SectionKey] - Available
            Counts[SectionKey] = Available

    while RemainingToAllocate > 0:
        Added = False
        for SectionKey in ActiveSections:
            Available = AvailableBySection.get(SectionKey, 0)
            if Counts[SectionKey] < Available:
                Counts[SectionKey] += 1
                RemainingToAllocate -= 1
                Added = True
                if RemainingToAllocate <= 0:
                    break
        if not Added:
            break

    return {Key: Value for Key, Value in Counts.items() if Value > 0}


def _RoundRobinSelectFromConceptBuckets(
    ConceptBuckets: dict[str, list[dict[str, Any]]],
    RequiredCount: int,
    ExcludedSignatures: set[str] | None = None,
) -> list[dict[str, Any]]:
    Selected: list[dict[str, Any]] = []
    OrderedConcepts = sorted(ConceptBuckets.keys())
    CursorByConcept = {Concept: 0 for Concept in OrderedConcepts}
    Blocked = ExcludedSignatures or set()
    while len(Selected) < RequiredCount:
        AddedInPass = False
        for Concept in OrderedConcepts:
            Bucket = ConceptBuckets[Concept]
            Cursor = CursorByConcept[Concept]
            while Cursor < len(Bucket) and _QuestionSignature(Bucket[Cursor]) in Blocked:
                Cursor += 1
            CursorByConcept[Concept] = Cursor
            if Cursor < len(Bucket):
                Selected.append(Bucket[Cursor])
                CursorByConcept[Concept] = Cursor + 1
                AddedInPass = True
                if len(Selected) >= RequiredCount:
                    break
        if not AddedInPass:
            break
    return Selected


def _CompetitionQuestionConceptFamily(Question: dict[str, Any]) -> str:
    Metadata = Question.get("metadata") if isinstance(Question.get("metadata"), dict) else {}
    return str(Metadata.get("conceptFamily") or Metadata.get("concept_family") or "").upper()


def _ResolveCompetitionMockQuestionMarks(SelectedQuestions: list[dict[str, Any]]) -> list[float]:
    """Per-question marks for a competition mock, aligned 1:1 with
    SelectedQuestions. Flat scheme, mirroring DPS and assessments exactly
    (Shailesh, 2026-08-31: "we only need the concept drill and skill
    stacker sums to be of 5 marks, however number of these sums are there
    they would always be of 5 marks... all the other questions would be
    ... 1 mark each"): Concept Drill/Skill Stacker questions are always
    worth _COMPETITION_CONCEPT_WEIGHTED_MARKS (5); every other question is
    always worth DEFAULT_COMPETITION_MARKS_PER_QUESTION (1), regardless of
    how many of each end up selected. The exam's total is whatever that
    mix sums to -- there is no requirement (and no balancing) to force it
    to 100, unlike assessments' admin-configured, validated-at-save-time
    blueprints. A level with no Concept Drill/Skill Stacker questions at
    all naturally stays flat throughout, since no question's concept
    family will ever match the weighted set.
    """
    return [
        _COMPETITION_CONCEPT_WEIGHTED_MARKS
        if _CompetitionQuestionConceptFamily(Question) in _COMPETITION_CONCEPT_WEIGHTED_FAMILIES
        else DEFAULT_COMPETITION_MARKS_PER_QUESTION
        for Question in SelectedQuestions
    ]


def _QuestionConceptKey(Question: dict[str, Any], FallbackTitle: str) -> str:
    Metadata = Question.get("metadata") if isinstance(Question.get("metadata"), dict) else {}
    # Store the actual generated concept as the question concept tag.
    # Competition section titles are grouping labels only and must not overwrite
    # concept identity in the mock preview/student-facing cards.
    return (
        _NormalizeText(Metadata.get("competitionConceptKey"))
        or _NormalizeText(Metadata.get("sourceDpsTitle"))
        or _NormalizeText(Metadata.get("conceptTitle"))
        or _NormalizeText(Metadata.get("conceptName"))
        or _NormalizeText(Metadata.get("sectionTitle"))
        or _NormalizeText(Metadata.get("section_title"))
        or _NormalizeText(Metadata.get("conceptFamily"))
        or _NormalizeText(FallbackTitle)
        or "Mock Practice"
    )


def _QuestionSectionNumber(Question: dict[str, Any], FallbackNumber: int) -> int:
    Metadata = Question.get("metadata") if isinstance(Question.get("metadata"), dict) else {}
    try:
        return int(Metadata.get("section_number") or Metadata.get("sectionNumber") or FallbackNumber)
    except Exception:
        return FallbackNumber


def _BuildMockCode(ModuleCode: str, LevelCode: str) -> str:
    Timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    Suffix = uuid4().hex[:6].upper()
    return f"CMP-{ModuleCode}-{LevelCode}-{Timestamp}-{Suffix}".replace(" ", "-")


def _LevelRecords(db: Session, LevelId: str) -> tuple[Module, Level, list[Lesson], list[DPS]]:
    LevelRecord = db.get(Level, LevelId)
    if not LevelRecord or not LevelRecord.is_active:
        api_error(404, "LEVEL_NOT_FOUND", "The selected level was not found or is inactive.")
    ModuleRecord = db.get(Module, LevelRecord.module_id)
    if not ModuleRecord or not ModuleRecord.is_active:
        api_error(404, "MODULE_NOT_FOUND", "The selected module was not found or is inactive.")

    Lessons = (
        db.query(Lesson)
        .filter(Lesson.level_id == LevelRecord.id, Lesson.is_active == True)
        .order_by(Lesson.lesson_number.asc())
        .all()
    )
    LessonIds = [LessonRecord.id for LessonRecord in Lessons]
    DpsRows = (
        db.query(DPS)
        .filter(DPS.lesson_id.in_(LessonIds), DPS.is_active == True)
        .order_by(DPS.dps_number.asc())
        .all()
        if LessonIds
        else []
    )
    if not DpsRows:
        api_error(400, "NO_DPS_FOUND", "No active DPS records were found for the selected level.")
    return ModuleRecord, LevelRecord, Lessons, DpsRows


def _ActiveSectionsByDps(db: Session, DpsRows: list[DPS]) -> dict[str, list[DPSSection]]:
    DpsIds = [Row.id for Row in DpsRows]
    Sections = (
        db.query(DPSSection)
        .filter(DPSSection.dps_id.in_(DpsIds))
        .order_by(DPSSection.section_number.asc())
        .all()
        if DpsIds
        else []
    )
    ByDps: dict[str, list[DPSSection]] = defaultdict(list)
    for Section in Sections:
        ByDps[Section.dps_id].append(Section)
    return ByDps


def _CompetitionInstructions(ModuleRecord: Module, LevelRecord: Level, TotalQuestions: int, DurationSeconds: int, SectionCoverage: list[dict[str, Any]] | None = None) -> str:
    Minutes = max(1, round(DurationSeconds / 60))
    Base = (
        f"Mock practice for {ModuleRecord.module_name} / {LevelRecord.level_name}. "
        f"Answer all {TotalQuestions} questions within {Minutes} minutes. "
        "Focus on speed, accuracy, time management, and calm exam temperament."
    )
    # Section-locked papers (MM's 10 sections, IM's 8 sections) carry a real,
    # admin-chosen composition -- including sections the admin may have omitted
    # or resized -- so students should see exactly what's in the paper instead
    # of just a total question count.
    ActiveSections = [Row for Row in (SectionCoverage or []) if int(Row.get("selectedQuestionCount") or 0) > 0]
    if not ActiveSections:
        return Base
    Breakdown = "; ".join(
        f"{Row.get('sectionTitle')} ({int(Row.get('selectedQuestionCount') or 0)})"
        for Row in ActiveSections
    )
    return f"{Base} Sections: {Breakdown}."


def _CollectGeneratedQuestions(db: Session, ModuleRecord: Module, LevelRecord: Level, Lessons: list[Lesson], DpsRows: list[DPS], TargetQuestionCount: int, SectionCountsOverride: dict[str, int] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    IsMmMock = _IsMasterModule(ModuleRecord)
    IsImMock = _IsIntermediateModule(ModuleRecord)
    IsPmMock = _IsPreparatoryModule(ModuleRecord)
    IsBmMock = _IsBridgeModule(ModuleRecord)
    IsYlmMock = _IsYoungLearnersModule(ModuleRecord)

    if IsBmMock:
        # Bridge Module (added 2026-08-07, Shailesh) routes to its own
        # separate collector -- CollectBmCompetitionSectionLockedQuestions,
        # in bm_competition_mock_generation_service.py -- BM's own dedicated
        # engine and 6-section registry, zero shared code with PM's or any
        # other module's already-verified mock/assessment path.
        return CollectBmCompetitionSectionLockedQuestions(
            LevelRecord,
            TargetQuestionCount,
            SectionCountsOverride,
        )

    if IsYlmMock:
        # Young Learners Module (added 2026-08-11, Shailesh) routes to its
        # own separate collector -- CollectYlmCompetitionSectionLockedQuestions,
        # in ylm_competition_mock_generation_service.py -- YLM's own
        # dedicated engine and 2/3-section-per-level registry, zero shared
        # code with any other module's already-verified mock/assessment
        # path.
        return CollectYlmCompetitionSectionLockedQuestions(
            LevelRecord,
            TargetQuestionCount,
            SectionCountsOverride,
        )

    if IsPmMock:
        # PM-L1 gets its own section-locked collector too, following the
        # identical early-return shape as the IM branch below -- the generic
        # per-DPS round-robin path further down produces a flat, unsectioned
        # pool and would silently drop PM's Addition/Subtraction section
        # structure entirely.
        #
        # PM-L2 (added 2026-08-05, Shailesh) routes to its own separate
        # collector -- CollectPmL2CompetitionSectionLockedQuestions, in the
        # same pm_competition_mock_generation_service.py file -- rather than
        # a branch inside CollectPmCompetitionSectionLockedQuestions, so
        # PM-L1's already-verified code path above is never touched by
        # anything PM-L2-specific.
        if str(getattr(LevelRecord, "level_code", "") or "") == "PM-L2":
            return CollectPmL2CompetitionSectionLockedQuestions(
                LevelRecord,
                TargetQuestionCount,
                SectionCountsOverride,
            )
        # PM-L3 (added 2026-08-06, Shailesh) routes to its own separate
        # collector -- CollectPmL3CompetitionSectionLockedQuestions -- for
        # the same reason as the PM-L2 branch above: its own dedicated
        # engine and 5-section registry, zero shared code with PM-L1's
        # already-verified path below.
        if str(getattr(LevelRecord, "level_code", "") or "") == "PM-L3":
            return CollectPmL3CompetitionSectionLockedQuestions(
                LevelRecord,
                TargetQuestionCount,
                SectionCountsOverride,
            )
        # PM-L4 (added 2026-08-06, Shailesh) routes to its own separate
        # collector -- CollectPmL4CompetitionSectionLockedQuestions -- for
        # the same reason as the PM-L2/PM-L3 branches above: its own
        # dedicated engine and 6-section registry, zero shared code with
        # any earlier level's already-verified path.
        if str(getattr(LevelRecord, "level_code", "") or "") == "PM-L4":
            return CollectPmL4CompetitionSectionLockedQuestions(
                LevelRecord,
                TargetQuestionCount,
                SectionCountsOverride,
            )
        return CollectPmCompetitionSectionLockedQuestions(
            LevelRecord,
            TargetQuestionCount,
            SectionCountsOverride,
        )

    if IsImMock:
        # IM Level 4 gets the same dedicated, section-locked treatment as MM --
        # skip the generic per-DPS round-robin path entirely rather than
        # generating a throwaway pass through it first.
        RecentSignatures = _RecentMmCompetitionQuestionSignatures(
            db,
            ModuleRecord=ModuleRecord,
            LevelRecord=LevelRecord,
            WindowMockCount=MM_COMPETITION_RECENT_MOCK_FRESHNESS_WINDOW,
        )
        return _CollectImCompetitionSectionLockedQuestions(
            ModuleRecord,
            LevelRecord,
            Lessons,
            TargetQuestionCount,
            SectionCountsOverride,
            ExcludedSignatures=RecentSignatures,
            FreshnessWindowMockCount=MM_COMPETITION_RECENT_MOCK_FRESHNESS_WINDOW,
        )

    SectionsByDps = _ActiveSectionsByDps(db, DpsRows)
    GeneratedByConcept: dict[str, list[dict[str, Any]]] = defaultdict(list)
    MmGeneratedBySection: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    CoverageRows: list[dict[str, Any]] = []
    GenerationErrors: list[dict[str, Any]] = []

    for DpsRecord in DpsRows:
        Seed = f"COMPETITION-MOCK-DRAFT-{DpsRecord.id}-{uuid4().hex}"
        Sections = SectionsByDps.get(DpsRecord.id, [])
        try:
            Questions = generate_preview(db, DpsRecord, Seed)
        except Exception as Error:
            GenerationErrors.append({
                "dpsId": DpsRecord.id,
                "dpsTitle": DpsRecord.dps_title,
                "error": str(Error),
            })
            continue

        for Question in Questions:
            ConceptKey = _QuestionConceptKey(Question, DpsRecord.dps_title)
            QuestionCopy = dict(Question)
            Metadata = QuestionCopy.get("metadata") if isinstance(QuestionCopy.get("metadata"), dict) else {}
            Metadata = dict(Metadata)
            Metadata.update({
                "sourceDpsId": DpsRecord.id,
                "sourceDpsTitle": DpsRecord.dps_title,
                "sourceLessonId": DpsRecord.lesson_id,
                "competitionConceptKey": ConceptKey,
            })
            QuestionCopy["metadata"] = Metadata
            if IsMmMock:
                SectionKeys = _MmCompetitionSectionKeys(QuestionCopy, DpsRecord.dps_title)
                if SectionKeys:
                    for SectionKey in SectionKeys:
                        MmGeneratedBySection[SectionKey][ConceptKey].append(dict(QuestionCopy))
                else:
                    GeneratedByConcept[ConceptKey].append(QuestionCopy)
            else:
                GeneratedByConcept[ConceptKey].append(QuestionCopy)

        CoverageRows.append({
            "dpsId": DpsRecord.id,
            "dpsNumber": DpsRecord.dps_number,
            "dpsTitle": DpsRecord.dps_title,
            "sections": [
                {
                    "sectionNumber": Section.section_number,
                    "sectionTitle": Section.section_title,
                    "conceptFamily": Section.concept_family,
                    "questionCount": Section.question_count,
                }
                for Section in Sections
            ],
            "generatedQuestionCount": len(Questions),
        })

    if IsMmMock:
        # MM competition papers are not allowed to inherit mixed/stale DPS section
        # titles and then classify later. Generate directly from the approved
        # 10-section competition whitelist so every section receives only the
        # concepts that belong to that section.
        RecentSignatures = _RecentMmCompetitionQuestionSignatures(
            db,
            ModuleRecord=ModuleRecord,
            LevelRecord=LevelRecord,
            WindowMockCount=MM_COMPETITION_RECENT_MOCK_FRESHNESS_WINDOW,
        )
        return _CollectMmCompetitionSectionLockedQuestions(
            ModuleRecord,
            LevelRecord,
            Lessons,
            TargetQuestionCount,
            SectionCountsOverride,
            ExcludedSignatures=RecentSignatures,
            FreshnessWindowMockCount=MM_COMPETITION_RECENT_MOCK_FRESHNESS_WINDOW,
        )

    if not GeneratedByConcept:
        api_error(
            400,
            "COMPETITION_GENERATION_EMPTY",
            "No mock questions could be generated for this level.",
            {"generationErrors": GenerationErrors},
        )

    OrderedConcepts = sorted(GeneratedByConcept.keys())
    Selected = []
    CursorByConcept = {Concept: 0 for Concept in OrderedConcepts}

    while len(Selected) < TargetQuestionCount:
        AddedInPass = False
        for Concept in OrderedConcepts:
            Bucket = GeneratedByConcept[Concept]
            Cursor = CursorByConcept[Concept]
            if Cursor < len(Bucket):
                Selected.append(Bucket[Cursor])
                CursorByConcept[Concept] = Cursor + 1
                AddedInPass = True
                if len(Selected) >= TargetQuestionCount:
                    break
        if not AddedInPass:
            break

    if not Selected:
        api_error(400, "COMPETITION_GENERATION_EMPTY", "No mock questions were selected.")

    CoveragePayload = {
        "targetQuestionCount": TargetQuestionCount,
        "selectedQuestionCount": len(Selected),
        "conceptCount": len(OrderedConcepts),
        "concepts": [
            {"conceptName": Concept, "availableQuestionCount": len(GeneratedByConcept[Concept])}
            for Concept in OrderedConcepts
        ],
        "dpsCoverage": CoverageRows,
        "generationErrors": GenerationErrors,
    }
    return Selected, CoveragePayload




def _PlainDecimalText(Value: Decimal) -> str:
    if Value == Value.to_integral_value():
        return str(int(Value))
    Text = format(Value.normalize(), "f")
    if "." in Text:
        Text = Text.rstrip("0").rstrip(".")
    return "0" if Text in {"", "-0"} else Text


def _WorkbookPositionAnswerForDigits(NumberText: str, Position: int) -> Decimal:
    CleanDigits = "".join(Character for Character in str(NumberText) if Character.isdigit()) or "0"
    DigitCount = len(CleanDigits)
    NumberValue = Decimal(CleanDigits)
    Exponent = int(Position) - DigitCount
    if Exponent >= 0:
        return NumberValue * (Decimal(10) ** Exponent)
    return NumberValue / (Decimal(10) ** abs(Exponent))


def _BuildSameDigitPositionOptions(Question: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Build smart same-digit distractors for Write Number From Given Position.

    In competition mocks the student must solve the place-value task.  Options
    that mutate 5809 into 4809/6809 let students pattern-spot without solving,
    so every option here preserves the exact source digit sequence and varies
    only the decimal/place-value placement.
    """
    Metadata = Question.get("metadata") if isinstance(Question.get("metadata"), dict) else {}
    Mode = str(Metadata.get("answer_position_mode") or "").upper()
    QuestionText = str(Question.get("question_text") or "").lower()
    Operators = [str(Value or "").strip().lower() for Value in (Question.get("operators") or [])]
    ConceptText = _NormalizedSearchText(
        Metadata.get("competitionConceptKey"),
        Metadata.get("conceptTitle"),
        Metadata.get("conceptName"),
        Metadata.get("sectionTitle"),
        Metadata.get("section_title"),
        Question.get("display_type"),
    )
    IsWriteNumberQuestion = (
        Mode == "WRITE_NUMBER_FROM_GIVEN_POSITION_TABLE"
        or ("write" in QuestionText and "given position" in QuestionText)
        or Operators[:2] == ["position", "number"]
        or "write number" in ConceptText
        or "given position" in ConceptText
    )
    if not IsWriteNumberQuestion:
        return None

    Operands = Question.get("operands") or []
    if len(Operands) < 2:
        return None

    try:
        CorrectPosition = int(Operands[0])
    except Exception:
        CorrectPosition = int(Metadata.get("position") or 0)

    SourceNumber = str(
        Metadata.get("source_number")
        or Metadata.get("sourceNumber")
        or Metadata.get("number")
        or Operands[1]
        or ""
    ).strip()
    SourceDigits = "".join(Character for Character in SourceNumber if Character.isdigit())
    if not SourceDigits:
        return None

    CorrectValue = _WorkbookPositionAnswerForDigits(SourceDigits, CorrectPosition)
    CorrectText = _PlainDecimalText(CorrectValue)
    CandidatePositions = [
        CorrectPosition,
        CorrectPosition + 1,
        CorrectPosition - 1,
        CorrectPosition + 2,
        CorrectPosition - 2,
        CorrectPosition + 3,
        CorrectPosition - 3,
        0,
        1,
        -1,
        2,
        -2,
    ]

    Values: list[str] = []
    for CandidatePosition in CandidatePositions:
        CandidateText = _PlainDecimalText(_WorkbookPositionAnswerForDigits(SourceDigits, CandidatePosition))
        if CandidateText not in Values:
            Values.append(CandidateText)
        if len(Values) >= 6:
            break

    if CorrectText not in Values:
        Values.insert(0, CorrectText)

    Distractors = [Value for Value in Values if Value != CorrectText][:3]
    if len(Distractors) < 3:
        return None

    OptionValues = [CorrectText] + Distractors[:3]
    Rng = random.Random(str(Question.get("seed") or "MM-COMPETITION-POSITION-OPTIONS"))
    Rng.shuffle(OptionValues)
    Labels = ["A", "B", "C", "D"]
    return [
        {
            "label": Labels[Index],
            "value": Value,
            "is_correct": Value == CorrectText,
            "display_order": Index + 1,
        }
        for Index, Value in enumerate(OptionValues)
    ]


def _ApplyMmCompetitionOptionQualityGuards(Question: dict[str, Any]) -> dict[str, Any]:
    UpdatedQuestion = dict(Question)
    SameDigitOptions = _BuildSameDigitPositionOptions(UpdatedQuestion)
    if SameDigitOptions:
        UpdatedQuestion["options"] = SameDigitOptions
        UpdatedQuestion["correct_answer"] = next(Option["value"] for Option in SameDigitOptions if Option["is_correct"])
    return UpdatedQuestion


def _StoreQuestionOptions(db: Session, QuestionRecord: CompetitionMockQuestion, Options: list[dict[str, Any]]) -> None:
    Labels = ["A", "B", "C", "D", "E", "F"]
    for Index, Option in enumerate(Options or []):
        Label = _NormalizeText(Option.get("label")) or Labels[Index] if Index < len(Labels) else str(Index + 1)
        db.add(CompetitionMockQuestionOption(
            mock_question_id=QuestionRecord.id,
            option_label=Label[:1],
            option_value=PlainNumberString(Option.get("value", "")),
            is_correct=bool(Option.get("is_correct")),
            display_order=int(Option.get("display_order") or Index + 1),
        ))




def _NormalizeMockCodeInput(MockCode: str | None) -> str | None:
    RawValue = _NormalizeText(MockCode)
    if not RawValue:
        return None
    NormalizedValue = re.sub(r"\s+", "-", RawValue.strip()).upper()
    if not re.fullmatch(r"[A-Z0-9_-]{2,25}", NormalizedValue):
        api_error(400, "INVALID_MOCK_CODE", "Mock code must be 2-25 characters using only A-Z, 0-9, hyphen, or underscore.")
    return NormalizedValue


def _EnsureUniqueMockCode(db: Session, *, LevelId: str, MockCode: str) -> None:
    ExistingRecord = (
        db.query(CompetitionMockExam)
        .filter(CompetitionMockExam.level_id == LevelId, CompetitionMockExam.mock_code == MockCode)
        .first()
    )
    if ExistingRecord:
        api_error(400, "DUPLICATE_MOCK_CODE", "This mock code already exists for the selected level. Please use a different code.")
def _BuildCompetitionMockDraft(
    db: Session,
    *,
    LevelId: str,
    CreatedBy: User,
    Title: str | None = None,
    MockCode: str | None = None,
    TotalQuestions: int | None = None,
    TotalMarks: int | None = None,
    DurationSeconds: int | None = None,
    CompetitionScope: str = "GENERAL",
    DifficultyBand: str = "COMPETITION",
    SectionCounts: dict[str, Any] | None = None,
    SectionPlan: list[dict[str, Any]] | None = None,
    SetDetails: dict[str, Any] | None = None,
) -> CompetitionMockExam:
    """One draft mock, flushed but not committed: the caller commits, so one
    mock and a whole run of sets are made by the same code (2026-12-29)."""
    # Admin-chosen total marks, 10-100 inclusive, default 100 -- see
    # CompetitionMockSectionPlan's MarksTargetClamped for the same clamp,
    # kept in sync so the live preview and the actual generation always
    # agree on what a given TotalMarks value resolves to.
    MarksTargetClamped = max(10, min(100, int(TotalMarks))) if TotalMarks else 100
    ModuleRecord, LevelRecord, Lessons, DpsRows = _LevelRecords(db, LevelId)
    SectionCountsOverride = _NormalizeSectionCounts(SectionCounts)
    IsMmMock = _IsMasterModule(ModuleRecord)
    IsImMock = _IsIntermediateModule(ModuleRecord)
    IsPmMock = _IsPreparatoryModule(ModuleRecord)
    IsBmMock = _IsBridgeModule(ModuleRecord)
    IsYlmMock = _IsYoungLearnersModule(ModuleRecord)
    DefaultQuestionCount = (
        MM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT if IsMmMock
        else IM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT if IsImMock
        else PM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT if IsPmMock
        else BM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT if IsBmMock
        else YLM_DEFAULT_COMPETITION_MOCK_QUESTION_COUNT if IsYlmMock
        else DEFAULT_COMPETITION_MOCK_QUESTION_COUNT
    )
    DefaultDurationSeconds = (
        MM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS if IsMmMock
        else IM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS if IsImMock
        else PM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS if IsPmMock
        else BM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS if IsBmMock
        else YLM_DEFAULT_COMPETITION_MOCK_DURATION_SECONDS if IsYlmMock
        else DEFAULT_COMPETITION_MOCK_DURATION_SECONDS
    )
    # 2026-09-01 (Shailesh): a level with a weighted (Skill Stacker/Concept
    # Drill) section must always generate a mock totalling exactly
    # MarksTargetClamped marks -- same invariant MM/PM/BM assessment
    # blueprints already have, extended to the mock flow, which never had
    # it (see _BalanceCompetitionMockSectionCounts). When one exists, the
    # balanced count map is authoritative for every section. 2026-09-03:
    # every section in it -- weighted AND flat -- now honors whatever the
    # admin actually pinned via SectionCountsOverride (the Mock Studio's
    # Section Allocation panel makes every box editable, not just the
    # weighted one); only a section the admin left untouched still floats
    # to fill the remainder. A level with no weighted section (PM-L1,
    # YLM, ...) is untouched -- TotalQuestions there already IS the marks
    # total, one mark per question, so it just flows straight into
    # RequestedQuestionCount below same as always; MarksTargetClamped
    # only matters on the weighted path.
    LevelSectionConfig = _CompetitionMockLevelSectionConfig(ModuleRecord, LevelRecord)
    BalancedSectionCounts = None
    # 2026-11-09: the Mock Studio now sends its full section table -- each
    # section's questions (0 = left out) and whole marks per question --
    # and the paper must add up exactly to Total Marks. When it does, that
    # table is the whole plan: no floating sections, no rebalancing.
    SectionMarksSetting: dict[str, int] | None = None
    if SectionPlan is not None:
        if LevelSectionConfig is None:
            api_error(400, "MOCK_SECTIONS_UNAVAILABLE", "This level has no mock section design yet.")
        if TotalMarks is None or not (10 <= int(TotalMarks) <= 100):
            api_error(400, "INVALID_TOTAL_MARKS", "Total Marks must be a whole number from 10 to 100.")
        MarksTargetClamped = int(TotalMarks)
        PlanCounts, SectionMarksSetting = _ValidatedMockSectionPlan(LevelSectionConfig[0], SectionPlan, MarksTargetClamped)
        BalancedSectionCounts = {Key: Count for Key, Count in PlanCounts.items() if Count > 0}
    elif LevelSectionConfig is not None:
        SectionDefinitionsForBalance, SectionConceptPoolsForBalance = LevelSectionConfig
        BalancedSectionCounts = _BalanceCompetitionMockSectionCounts(
            SectionDefinitionsForBalance, SectionConceptPoolsForBalance, SectionCountsOverride, DefaultQuestionCount, MarksTargetClamped,
        )
    if BalancedSectionCounts is not None:
        SectionCountsOverride = BalancedSectionCounts
        RequestedQuestionCount = sum(BalancedSectionCounts.values())
    else:
        RequestedQuestionCount = int(TotalQuestions or sum(SectionCountsOverride.values()) or DefaultQuestionCount)
    if RequestedQuestionCount < 10:
        api_error(400, "INVALID_QUESTION_COUNT", "Mock exams must contain at least 10 questions.")
    # 100, not 300: every question is worth at least 1 mark, and a mock's
    # total marks are capped at 100 (10-100, admin-chosen) whether or not
    # the level has a weighted section -- so 100 questions is the most any
    # competition mock can ever legitimately contain. This is a hard
    # server-side floor under MarksTargetClamped, independent of it: it
    # catches a flat level's raw TotalQuestions/SectionCountsOverride too,
    # which never goes through MarksTargetClamped at all.
    if RequestedQuestionCount > 100:
        api_error(400, "INVALID_QUESTION_COUNT", "Mock exams cannot exceed 100 questions (100 marks) in this package.")

    RequestedDurationSeconds = int(DurationSeconds or DefaultDurationSeconds)
    if RequestedDurationSeconds < 300:
        api_error(400, "INVALID_DURATION", "Mock duration must be at least 5 minutes.")

    # RequestedQuestionCount is already the right target at this point --
    # the admin's own TotalQuestions when they set one, else the sum of
    # their section overrides, else the level default (see the assignment
    # above). It used to get unconditionally overwritten here with
    # `sum(SectionCountsOverride.values())` any time an override was
    # present, which silently threw away an explicit TotalQuestions the
    # moment the admin touched a single section box -- that's exactly what
    # made omitting a section shrink the mock instead of redistributing its
    # share (see _RedistributeSectionCounts). Keeping TotalQuestions
    # authoritative here is what lets that redistribution actually reach a
    # student-visible mock.
    SelectedQuestions, CoveragePayload = _CollectGeneratedQuestions(db, ModuleRecord, LevelRecord, Lessons, DpsRows, RequestedQuestionCount, SectionCountsOverride)
    ActualQuestionCount = len(SelectedQuestions)
    if ActualQuestionCount <= 0:
        # Defense-in-depth (2026-08-07, Shailesh, live-verification session):
        # a section-key mismatch between CompetitionMockSectionPlan (what the
        # admin's Section Allocation panel is built from) and a module's real
        # generation-time section registry -- exactly the BM bug just fixed
        # above -- makes every SectionCountsOverride key fail to match, every
        # section's RequiredCount resolve to 0, and the collector return an
        # empty list with no error of its own (0 required questions isn't
        # itself invalid at that layer). Without this check, that silently
        # saves a DRAFT mock with 0 questions while still showing the admin
        # a "Draft mock generated" success message. Fail loudly here instead,
        # for every module, so this bug class can never again ship a
        # phantom-success empty mock.
        api_error(
            400,
            "COMPETITION_MOCK_GENERATION_EMPTY",
            "No questions could be generated for this mock. This usually means the section "
            "allocation sent to the server doesn't match this level's real section keys — "
            "please reload the page and try again, or report this if it persists.",
        )
    for CoverageSection in CoveragePayload.get("sections") or []:
        if isinstance(CoverageSection, dict) and CoverageSection.get("sectionNumber") is not None:
            CoverageSection["sectionTitle"] = _TitleWithShownNumber(CoverageSection.get("sectionTitle"), CoverageSection.get("sectionNumber"))
    if SectionMarksSetting is not None:
        # Each question is worth its section's marks; the paper must come
        # out exactly as planned, section by section, or nothing is saved.
        QuestionMarksByPosition = []
        GeneratedBySection: dict[str, int] = {}
        for Question in SelectedQuestions:
            Metadata = Question.get("metadata") if isinstance(Question.get("metadata"), dict) else {}
            Key = _NormalizeText(Metadata.get("competitionSectionKey"))
            if Key not in SectionMarksSetting:
                api_error(500, "MOCK_QUESTION_SECTION_UNKNOWN", "A generated question did not come from a known section. Please try again.")
            GeneratedBySection[Key] = GeneratedBySection.get(Key, 0) + 1
            QuestionMarksByPosition.append(float(SectionMarksSetting[Key]))
        Short = [
            f"{Section['title']} ({GeneratedBySection.get(Section['key'], 0)} of {BalancedSectionCounts[Section['key']]})"
            for Section in LevelSectionConfig[0]
            if GeneratedBySection.get(Section["key"], 0) != BalancedSectionCounts.get(Section["key"], 0)
        ]
        if Short:
            api_error(
                400,
                "MOCK_SECTION_SHORT",
                "Not enough different questions could be made for: " + "; ".join(Short) + ". Lower that section's questions and raise its marks or another section's.",
            )
        if abs(sum(QuestionMarksByPosition) - MarksTargetClamped) > 1e-9:
            api_error(500, "COMPETITION_MOCK_MARKS_INVALID", "The generated paper did not add up to Total Marks. Please try again.")
    else:
        QuestionMarksByPosition = _ResolveCompetitionMockQuestionMarks(SelectedQuestions)
    DisplayMockCode = _NormalizeMockCodeInput(MockCode) or _BuildMockCode(ModuleRecord.module_code, LevelRecord.level_code)
    _EnsureUniqueMockCode(db, LevelId=LevelRecord.id, MockCode=DisplayMockCode)
    MockTitle = Title or f"{LevelRecord.level_code} Mock Practice {datetime.now(timezone.utc).strftime('%d %b %Y %H:%M')}"

    ExamRecord = CompetitionMockExam(
        title=MockTitle,
        mock_code=DisplayMockCode,
        module_id=ModuleRecord.id,
        level_id=LevelRecord.id,
        competition_scope=CompetitionScope or "GENERAL",
        difficulty_band=DifficultyBand or "COMPETITION",
        total_questions=ActualQuestionCount,
        total_marks=sum(QuestionMarksByPosition),
        # One value when every question is worth the same; otherwise the
        # marks live on each question (set per section).
        marks_per_question=QuestionMarksByPosition[0] if len(set(QuestionMarksByPosition)) == 1 else DEFAULT_COMPETITION_MARKS_PER_QUESTION,
        duration_seconds=RequestedDurationSeconds,
        status="DRAFT",
        instructions=_CompetitionInstructions(ModuleRecord, LevelRecord, ActualQuestionCount, RequestedDurationSeconds, CoveragePayload.get("sections")),
        syllabus_coverage_json=json.dumps(CoveragePayload),
        generation_config_json=json.dumps({
            "engine": "COMPETITION_MOCK_GENERATOR_FOUNDATION",
            "requestedQuestionCount": RequestedQuestionCount,
            "actualQuestionCount": ActualQuestionCount,
            "source": "LEVEL_DPS_GENERATORS",
            "competitionStructure": CoveragePayload.get("competitionStructure", "BALANCED_CONCEPT_ROTATION"),
            "sectionCounts": SectionCountsOverride,
            "sectionMarks": SectionMarksSetting,
            "marksMode": "SECTION_SET" if SectionMarksSetting is not None else "CONCEPT_RULE",
            "freshnessWindowMockCount": CoveragePayload.get("freshnessWindowMockCount"),
            "recentBlockedSignatureCount": CoveragePayload.get("recentBlockedSignatureCount"),
            **({"mockSet": SetDetails} if SetDetails else {}),
        }),
        created_by_user_id=CreatedBy.id if CreatedBy else None,
        is_active=True,
    )
    db.add(ExamRecord)
    db.flush()

    ConceptSectionNumbers: dict[str, int] = {}
    for Index, RawQuestion in enumerate(SelectedQuestions, start=1):
        Question = _ApplyMmCompetitionOptionQualityGuards(RawQuestion) if _IsMasterModule(ModuleRecord) else RawQuestion
        Metadata = Question.get("metadata") if isinstance(Question.get("metadata"), dict) else {}
        ConceptKey = _QuestionConceptKey(Question, f"Section {Index}")
        ExistingSectionNumber = Metadata.get("competitionSectionNumber")
        ExistingSectionTitle = _NormalizeText(Metadata.get("competitionSectionTitle"))
        if ExistingSectionNumber and ExistingSectionTitle:
            try:
                SectionNumber = int(ExistingSectionNumber)
            except Exception:
                SectionNumber = len(ConceptSectionNumbers) + 1
            SectionTitle = ExistingSectionTitle
        else:
            if ConceptKey not in ConceptSectionNumbers:
                ConceptSectionNumbers[ConceptKey] = len(ConceptSectionNumbers) + 1
            SectionNumber = ConceptSectionNumbers[ConceptKey]
            SectionTitle = ConceptKey
        # 2026-11-09: a title that carries its own number ("Section 3 -
        # Add/Less") must show the number students actually see. YLM/PM/BM
        # renumbered sections after one was left out but kept the old
        # number in the title.
        SectionTitle = _TitleWithShownNumber(SectionTitle, SectionNumber)
        QuestionMetadata = dict(Metadata)
        QuestionMetadata.update({
            "competitionSectionNumber": SectionNumber,
            "competitionSectionTitle": SectionTitle,
            "sourceQuestionNumber": Question.get("question_number"),
        })
        QuestionRecord = CompetitionMockQuestion(
            mock_exam_id=ExamRecord.id,
            section_number=SectionNumber,
            section_title=SectionTitle,
            question_number=Index,
            display_type=str(Question.get("display_type") or "VERTICAL"),
            question_text=Question.get("question_text"),
            operands_json=json.dumps(Question.get("operands") or []),
            operators_json=json.dumps(Question.get("operators") or []),
            correct_answer=PlainNumberString(Question.get("correct_answer")),
            explanation=Question.get("explanation"),
            difficulty=str(Question.get("difficulty") or DifficultyBand or "COMPETITION"),
            concept_family=str(Metadata.get("conceptFamily") or Metadata.get("concept_family") or ConceptKey)[:100],
            concept_tag=ConceptKey[:100],
            source_type="LEVEL_DPS_GENERATOR",
            source_reference_id=str(Metadata.get("sourceDpsId") or ""),
            seed=str(Question.get("seed") or ""),
            marks=QuestionMarksByPosition[Index - 1],
            metadata_json=json.dumps(QuestionMetadata),
        )
        db.add(QuestionRecord)
        db.flush()
        _StoreQuestionOptions(db, QuestionRecord, Question.get("options") or [])

    return ExamRecord


def GenerateCompetitionMockDraft(db: Session, **Values: Any) -> dict[str, Any]:
    ExamRecord = _BuildCompetitionMockDraft(db, **Values)
    db.commit()
    db.refresh(ExamRecord)
    return CompetitionMockExamPayload(db, ExamRecord, IncludeQuestions=True)



def DeleteCompetitionMockExam(db: Session, *, MockExamId: str) -> dict[str, Any]:
    ExamRecord = db.get(CompetitionMockExam, MockExamId)
    if not ExamRecord:
        api_error(404, "COMPETITION_MOCK_NOT_FOUND", "Mock exam was not found.")

    # 2026-09 Annual Competition immutability guard: this exam may be a
    # level's *official, frozen* Annual Competition paper (linked via
    # CompetitionEventLevelPaper.mock_exam_id), not just a practice mock.
    # Deleting it unconditionally -- this function's normal behavior for
    # practice mocks, which are always re-editable -- would silently destroy
    # submitted competition results if ever run on an official paper. Reject
    # once the parent event has locked results (results_release_at set) or
    # once any real student attempt exists against that paper; otherwise
    # (still PENDING, no attempts, no release date set) deletion is safe and
    # falls through to the normal practice-mock cascade below.
    LinkedLevelPapers = (
        db.query(CompetitionEventLevelPaper)
        .filter(CompetitionEventLevelPaper.mock_exam_id == MockExamId)
        .all()
    )
    if LinkedLevelPapers:
        LevelPaperIds = [LevelPaper.id for LevelPaper in LinkedLevelPapers]
        HasAttempts = (
            db.query(CompetitionEventAttempt)
            .filter(CompetitionEventAttempt.level_paper_id.in_(LevelPaperIds))
            .first()
            is not None
        )
        LinkedEventIds = {LevelPaper.event_id for LevelPaper in LinkedLevelPapers}
        HasReleaseLockedEvent = (
            db.query(CompetitionEvent)
            .filter(CompetitionEvent.id.in_(LinkedEventIds), CompetitionEvent.results_release_at.isnot(None))
            .first()
            is not None
        )
        if HasAttempts or HasReleaseLockedEvent:
            api_error(
                409,
                "COMPETITION_MOCK_LOCKED_BY_ANNUAL_EVENT",
                "This mock exam is the official paper for an Annual Competition level with real attempts or a locked results date, and cannot be deleted or regenerated.",
            )

    Questions = db.query(CompetitionMockQuestion).filter(CompetitionMockQuestion.mock_exam_id == MockExamId).all()
    QuestionIds = [Question.id for Question in Questions]
    Assignments = db.query(CompetitionMockAssignment).filter(CompetitionMockAssignment.mock_exam_id == MockExamId).all()
    AssignmentIds = [Assignment.id for Assignment in Assignments]
    Attempts = db.query(CompetitionMockAttempt).filter(CompetitionMockAttempt.mock_exam_id == MockExamId).all()
    AttemptIds = [Attempt.id for Attempt in Attempts]

    DeletedSummary = {
        "mockExamId": MockExamId,
        "title": ExamRecord.title,
        "questionsDeleted": len(QuestionIds),
        "assignmentsDeleted": len(AssignmentIds),
        "attemptsDeleted": len(AttemptIds),
    }

    if AttemptIds:
        db.query(CompetitionMockResultSummary).filter(CompetitionMockResultSummary.mock_attempt_id.in_(AttemptIds)).delete(synchronize_session=False)
        db.query(CompetitionMockAttemptAnswer).filter(CompetitionMockAttemptAnswer.mock_attempt_id.in_(AttemptIds)).delete(synchronize_session=False)
    if QuestionIds:
        db.query(CompetitionMockQuestionOption).filter(CompetitionMockQuestionOption.mock_question_id.in_(QuestionIds)).delete(synchronize_session=False)
    db.query(CompetitionMockAttempt).filter(CompetitionMockAttempt.mock_exam_id == MockExamId).delete(synchronize_session=False)
    db.query(CompetitionMockAssignment).filter(CompetitionMockAssignment.mock_exam_id == MockExamId).delete(synchronize_session=False)
    db.query(CompetitionMockQuestion).filter(CompetitionMockQuestion.mock_exam_id == MockExamId).delete(synchronize_session=False)
    db.delete(ExamRecord)
    db.commit()
    return DeletedSummary


def ArchiveCompetitionMockExam(db: Session, *, MockExamId: str) -> dict[str, Any]:
    ExamRecord = db.get(CompetitionMockExam, MockExamId)
    if not ExamRecord or not ExamRecord.is_active:
        api_error(404, "COMPETITION_MOCK_NOT_FOUND", "Mock exam was not found.")

    ExamRecord.status = "ARCHIVED"
    ExamRecord.archived_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(ExamRecord)
    return CompetitionMockExamPayload(db, ExamRecord, IncludeQuestions=False)

def _CorrectedCopyReadyStatus(ExamRecord: CompetitionMockExam) -> str:
    """Shailesh, 22 Dec 2026: a corrected copy made by a backfill (18 / 21
    Dec) that no student holds yet shows "READY", not "DRAFT", so nobody
    mistakes it for an unfinished paper. It is assignable exactly like any
    DRAFT mock; only the label differs (the stored status stays DRAFT)."""
    if ExamRecord.status == "DRAFT":
        Config = _SafeJsonLoads(ExamRecord.generation_config_json, {})
        if isinstance(Config, dict) and Config.get("correctedCopyNote"):
            return "READY"
    return ExamRecord.status


def CompetitionMockExamPayload(db: Session, ExamRecord: CompetitionMockExam, IncludeQuestions: bool = False, EffectiveStatus: str | None = None) -> dict[str, Any]:
    ModuleRecord = db.get(Module, ExamRecord.module_id)
    LevelRecord = db.get(Level, ExamRecord.level_id)
    Payload: dict[str, Any] = {
        "mockExamId": ExamRecord.id,
        "mockCode": ExamRecord.mock_code,
        "title": ExamRecord.title,
        "moduleId": ExamRecord.module_id,
        "moduleCode": ModuleRecord.module_code if ModuleRecord else None,
        "moduleName": ModuleRecord.module_name if ModuleRecord else None,
        "levelId": ExamRecord.level_id,
        "levelCode": LevelRecord.level_code if LevelRecord else None,
        "levelName": LevelRecord.level_name if LevelRecord else None,
        "competitionScope": ExamRecord.competition_scope,
        "difficultyBand": ExamRecord.difficulty_band,
        "totalQuestions": ExamRecord.total_questions,
        "totalMarks": ExamRecord.total_marks,
        "marksPerQuestion": ExamRecord.marks_per_question,
        "durationSeconds": ExamRecord.duration_seconds,
        # EffectiveStatus (2026-07-19, Shailesh): ExamRecord.status only ever
        # holds DRAFT or ARCHIVED -- it is never flipped to ASSIGNED anywhere,
        # even after real student assignments exist (those live entirely on
        # CompetitionMockAssignment). Left alone, every assigned mock would
        # display "DRAFT" forever and the admin's "Assigned" status filter
        # would be permanently unreachable. ListCompetitionMockDrafts computes
        # this from real assignment rows and passes it through; every other
        # caller leaves it None and gets the raw DB column, unchanged.
        "status": EffectiveStatus or _CorrectedCopyReadyStatus(ExamRecord),
        "instructions": ExamRecord.instructions,
        "syllabusCoverage": _SafeJsonLoads(ExamRecord.syllabus_coverage_json, {}),
        "generationConfig": _SafeJsonLoads(ExamRecord.generation_config_json, {}),
        "createdAt": ExamRecord.created_at.isoformat() if ExamRecord.created_at else None,
        "updatedAt": ExamRecord.updated_at.isoformat() if ExamRecord.updated_at else None,
        "archivedAt": ExamRecord.archived_at.isoformat() if ExamRecord.archived_at else None,
    }
    if IncludeQuestions:
        Questions = (
            db.query(CompetitionMockQuestion)
            .filter(CompetitionMockQuestion.mock_exam_id == ExamRecord.id)
            .order_by(CompetitionMockQuestion.question_number.asc())
            .all()
        )
        OptionsByQuestion: dict[str, list[CompetitionMockQuestionOption]] = defaultdict(list)
        if Questions:
            Options = (
                db.query(CompetitionMockQuestionOption)
                .filter(CompetitionMockQuestionOption.mock_question_id.in_([Question.id for Question in Questions]))
                .order_by(CompetitionMockQuestionOption.display_order.asc())
                .all()
            )
            for Option in Options:
                OptionsByQuestion[Option.mock_question_id].append(Option)
        Payload["questions"] = [
            {
                "mockQuestionId": Question.id,
                "sectionNumber": Question.section_number,
                "sectionTitle": Question.section_title,
                "questionNumber": Question.question_number,
                "displayType": Question.display_type,
                "questionText": Question.question_text,
                "operands": _SafeJsonLoads(Question.operands_json, []),
                "operators": _SafeJsonLoads(Question.operators_json, []),
                "correctAnswer": Question.correct_answer,
                "difficulty": Question.difficulty,
                "conceptFamily": Question.concept_family,
                "conceptTag": Question.concept_tag,
                "marks": Question.marks,
                "options": [
                    {
                        "optionId": Option.id,
                        "label": Option.option_label,
                        "value": Option.option_value,
                        "isCorrect": Option.is_correct,
                        "displayOrder": Option.display_order,
                    }
                    for Option in OptionsByQuestion.get(Question.id, [])
                ],
            }
            for Question in Questions
        ]
    return Payload


_NaturalSortSplitPattern = re.compile(r"(\d+)")


def _NaturalSortKey(TitleValue: str) -> list:
    # Splits "Master Module - Mock 10" into ["master module - mock ", 10, ""]
    # so titles sort as text-then-number instead of pure lexicographic order
    # (which would put "Mock 10" before "Mock 2"). re.split with one capturing
    # group always alternates text/digits/text/..., so every even index is a
    # string and every odd index is an int -- comparisons never mix types.
    return [
        int(Chunk) if Chunk.isdigit() else Chunk.lower()
        for Chunk in _NaturalSortSplitPattern.split(TitleValue or "")
    ]


def ListCompetitionMockDrafts(db: Session, LevelId: str | None = None) -> list[dict[str, Any]]:
    """Every Competition Mock paper for Manage Mocks -- and nothing else.

    2026-11-02 (Shailesh): "no annual competition papers be it official or
    practice should ever show up there" and "all the mocks that are in the
    system must be visible at all times no matter what". Annual Competition
    papers share this table (see app/services/mock_paper_scope.py) and had
    filled the old 500-row cap: 496 of the 500 rows were annual papers and 31
    of the 35 real mocks were never shown. They are now left out in SQL, and
    there is no row cap at all -- the mock library itself is small (35 papers
    on 2 Nov 2026) and every one of them must always be listed."""
    Query = db.query(CompetitionMockExam).filter(CompetitionMockExam.is_active == True, MockPaperCondition())
    if LevelId:
        Query = Query.filter(CompetitionMockExam.level_id == LevelId)
    Rows = Query.order_by(CompetitionMockExam.created_at.desc()).all()

    AssignedMockIds: set[str] = set()
    if Rows:
        AssignedMockIds = {
            RowValue[0]
            for RowValue in db.query(CompetitionMockAssignment.mock_exam_id)
            .filter(
                CompetitionMockAssignment.mock_exam_id.in_([Row.id for Row in Rows]),
                CompetitionMockAssignment.is_active == True,
            )
            .distinct()
            .all()
        }

    Payloads = [
        CompetitionMockExamPayload(
            db,
            Row,
            IncludeQuestions=False,
            # A CLOSED mock (2026-12-02) keeps showing CLOSED, not ASSIGNED.
            EffectiveStatus="ASSIGNED" if Row.id in AssignedMockIds and Row.status not in {"ARCHIVED", "CLOSED"} else None,
        )
        for Row in Rows
    ]

    # Naming-tree grouping (2026-07-19, Shailesh): the list used to be pure
    # created_at DESC, which interleaves every naming series ("Mock 10", then
    # "Pre Mock 6", then "Mock 9", ...) whenever papers weren't created in a
    # tidy sequence. Sorting by natural-sort title instead groups "Mock 1, 2,
    # 3..." together and "Pre Mock 1, 2, 3..." together (and the same for any
    # other title prefix), while Python's stable sort keeps created_at DESC
    # as the tiebreaker for exact-duplicate titles.
    Payloads.sort(key=lambda PayloadValue: _NaturalSortKey(PayloadValue.get("title") or ""))
    return Payloads
