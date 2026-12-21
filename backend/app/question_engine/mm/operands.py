import random
import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from app.question_engine.mm.config import MMConfig
from app.question_engine import workbook_skill_drill as Workbook


def DifficultyStage(QuestionIndex: int) -> str:
    if QuestionIndex < 2:
        return "WARM_UP"
    if QuestionIndex < 4:
        return "STANDARD"
    if QuestionIndex < 6:
        return "MIXED_STEP"
    if QuestionIndex < 8:
        return "ADVANCED"
    return "CHALLENGE"


def _DecimalPlaces(Stage: str) -> int:
    return 1 if Stage in {"WARM_UP", "STANDARD"} else 2


def _NumberRange(Stage: str) -> tuple[int, int]:
    Ranges = {
        "WARM_UP": (10, 99),
        "STANDARD": (50, 250),
        "MIXED_STEP": (100, 750),
        "ADVANCED": (500, 2500),
        "CHALLENGE": (1000, 9000),
    }
    return Ranges.get(Stage, (10, 99))

def _LessonBand(Config: MMConfig) -> int:
    LessonNumber = max(1, min(30, int(Config.LessonNumber or 1)))
    return min(6, ((LessonNumber - 1) // 5) + 1)


def _ScaleRangeByLesson(Minimum: int, Maximum: int, Config: MMConfig) -> tuple[int, int]:
    Band = _LessonBand(Config)
    Scale = [1, 1, 2, 3, 5, 7][Band - 1]
    return max(1, Minimum * Scale), max(2, Maximum * Scale)


def _AddLessTitleText(Config: MMConfig) -> str:
    Parts = [str(Config.DpsTitle or ""), str(Config.LessonTitle or "")]
    if isinstance(Config.GeneratorConfig, dict):
        ActiveSection = Config.GeneratorConfig.get("activeSection")
        if isinstance(ActiveSection, dict):
            Parts.extend([
                str(ActiveSection.get("sectionTitle") or ""),
                str(ActiveSection.get("title") or ""),
            ])
    return " ".join(
        " ".join(Parts)
        .lower()
        .replace("-", " ")
        .replace("_", " ")
        .replace("&", " and ")
        .split()
    )


def _IsFastVisualisationConcept(Config: MMConfig) -> bool:
    return bool(Config.GeneratorConfig.get("isFastVisualisation", False))


def _IsMixedDigitAddLessConcept(Config: MMConfig) -> bool:
    return bool(Config.GeneratorConfig.get("isMixedDigitAddLess", False))


def _IsMmAddLessVisualConcept(Config: MMConfig) -> bool:
    return bool(Config.GeneratorConfig.get("isVisual", False))


def _IsDecimalVisualAddLessConcept(Config: MMConfig) -> bool:
    return Config.ConceptFamily == "DECIMAL_ADD_LESS" and "visual" in _AddLessTitleText(Config)


def _ExplicitAddLessDigitCount(Config: MMConfig) -> int | None:
    return Config.GeneratorConfig.get("explicitDigitCount")


def _IsDecimalConcept(Config: MMConfig) -> bool:
    if Config.ConceptFamily in ("DECIMAL_ADD_LESS", "DECIMAL_MULTIPLICATION", "DECIMAL_DIVISION"):
        return True
    return bool(Config.GeneratorConfig.get("isDecimal", False))


def _AddLessDecimalPlaces(Config: MMConfig, Stage: str) -> int:
    if _ExplicitAddLessDigitCount(Config) is not None:
        return 0
    if not _IsDecimalConcept(Config):
        return 0
    # 2026-10-07 (Shailesh, Annual Competition MM-1 / MM-2 "Decimal Add-Less
    # (Visual)": "keep 2 numbers after the decimal point"). Opt-in only via
    # GeneratorConfig["addLessDecimalPlacesOverride"] -- every other caller
    # (which never sets this key) falls through to the exact lines below,
    # so its output is unchanged.
    PlacesOverride = Config.GeneratorConfig.get("addLessDecimalPlacesOverride") if isinstance(Config.GeneratorConfig, dict) else None
    if PlacesOverride:
        return max(1, min(3, int(PlacesOverride)))
    Band = _LessonBand(Config)
    if Band <= 2:
        return 1 if Stage == "WARM_UP" else 2
    return 2


def _AddLessValueRange(Config: MMConfig, Stage: str) -> tuple[int, int]:
    if _IsMmAddLessVisualConcept(Config) or _IsDecimalVisualAddLessConcept(Config):
        return _DigitRange(2)[0], _DigitRange(4)[1]
    ExplicitDigits = _ExplicitAddLessDigitCount(Config)
    if ExplicitDigits is not None:
        return _DigitRange(ExplicitDigits)
    if _IsMixedDigitAddLessConcept(Config):
        return _DigitRange(2)[0], _DigitRange(4)[1]
    return _ScaleRangeByLesson(*_NumberRange(Stage), Config)


def _RandMixedDigitAddLessValue(Rng: random.Random) -> Decimal:
    Digits = Rng.choice([2, 3, 4])
    Minimum, Maximum = _DigitRange(Digits)
    return Decimal(Rng.randint(Minimum, Maximum))


def _RandMmAddLessVisualValue(Rng: random.Random) -> Decimal:
    Digits = Rng.choice([2, 3, 4])
    Minimum, Maximum = _DigitRange(Digits)
    return Decimal(Rng.randint(Minimum, Maximum))


def _RandDecimalWithWholeDigits(Rng: random.Random, WholeDigits: int, Places: int) -> Decimal:
    Minimum, Maximum = _DigitRange(max(2, min(4, WholeDigits)))
    Scale = 10 ** max(1, Places)
    Raw = Rng.randint(Minimum * Scale, (Maximum * Scale) + (Scale - 1))
    if Raw % Scale == 0:
        Raw += Rng.randint(1, Scale - 1)
    return Decimal(Raw) / Decimal(Scale)


def _RandDecimalWithWholeDigitWindow(
    Rng: random.Random,
    WholeDigits: int,
    Places: int,
    MinimumWhole: int | None = None,
    MaximumWhole: int | None = None,
) -> Decimal:
    Minimum, Maximum = _DigitRange(max(2, min(4, WholeDigits)))
    if MinimumWhole is not None:
        Minimum = max(Minimum, MinimumWhole)
    if MaximumWhole is not None:
        Maximum = min(Maximum, MaximumWhole)
    if Minimum > Maximum:
        Minimum, Maximum = _DigitRange(max(2, min(4, WholeDigits)))
    Scale = 10 ** max(1, Places)
    Raw = Rng.randint(Minimum * Scale, (Maximum * Scale) + (Scale - 1))
    if Raw % Scale == 0:
        Raw += Rng.randint(1, Scale - 1)
    return Decimal(Raw) / Decimal(Scale)


def _DecimalVisualAddLessWholeDigitPlan(Rng: random.Random, Config: "MMConfig | None" = None) -> list[int]:
    """2026-09-17 (Shailesh, teacher concern -- Annual Competition's
    MM-L1/MM-L2 "Decimal Add-Less (Visual)" pool, annual_competition_paper_
    registry.py's _MM_DECIMAL_ADD_LESS_POOL): "ease it out ... still
    challenging but gettable." This plan used to be unconditionally either
    3-4 rows all at 4 digits, or 5 rows mixing 2/3/4-digit values -- the
    single toughest Add/Less spot in the whole IM/MM set, and had no
    override hook at all. GeneratorConfig["maxWholeDigits"] (caps every
    row's whole-number digit width) and ["rowCountCap"] (caps row count) are
    new, opt-in overrides -- every other MM caller of this decimal-visual
    path (which never sets these keys) gets MaxWholeDigits=4/no row cap,
    the exact same values and even the exact same random-call sequence as
    before this change, so its output is provably unchanged.
    """
    MaxWholeDigits = 4
    RowCountCap: int | None = None
    if Config is not None and isinstance(Config.GeneratorConfig, dict):
        ConfiguredMaxDigits = Config.GeneratorConfig.get("maxWholeDigits")
        if ConfiguredMaxDigits:
            MaxWholeDigits = max(2, min(4, int(ConfiguredMaxDigits)))
        ConfiguredRowCap = Config.GeneratorConfig.get("rowCountCap")
        if ConfiguredRowCap:
            RowCountCap = max(2, int(ConfiguredRowCap))

    if Rng.choice([True, False]):
        RowCount = Rng.choice([3, 4])
        if RowCountCap is not None:
            RowCount = min(RowCount, RowCountCap)
        return [MaxWholeDigits] * RowCount

    # Built to land on the target length directly (RequiredDigits padded up
    # to EffectiveRowCount, then shuffled) rather than building a fixed
    # 5-item list and truncating it afterwards -- truncating a post-shuffle
    # list can randomly drop the one guaranteed occurrence of a required
    # digit width (e.g. the single "2"), which would silently make a capped
    # row count fail _ValidateMmAddLessVisual's own required-digit-mix
    # check more often than not. With MaxWholeDigits=4/RowCountCap=None
    # (every existing caller), RequiredDigits is exactly [2, 3, 4] and
    # EffectiveRowCount is exactly 5, so this produces the identical value
    # and even the identical random-call sequence (two Rng.choice calls
    # building the list, then one Rng.shuffle) as the original
    # [2, 3, 4, Rng.choice(...), Rng.choice(...)] + shuffle -- provably
    # unchanged for every caller that doesn't set these new overrides.
    DigitChoices = [Digit for Digit in (2, 3, 4) if Digit <= MaxWholeDigits] or [MaxWholeDigits]
    RequiredDigits = list(dict.fromkeys([min(2, MaxWholeDigits), min(3, MaxWholeDigits), MaxWholeDigits]))
    EffectiveRowCount = max(RowCountCap if RowCountCap is not None else 5, len(RequiredDigits))
    Digits = list(RequiredDigits)
    while len(Digits) < EffectiveRowCount:
        Digits.append(Rng.choice(DigitChoices))
    Rng.shuffle(Digits)
    return Digits


def _AddLessRowCount(Config: MMConfig, Stage: str) -> int:
    if _IsFastVisualisationConcept(Config):
        return 7

    Band = _LessonBand(Config)
    if _IsMmAddLessVisualConcept(Config):
        return 4 if Stage in {"WARM_UP", "STANDARD"} or Band <= 3 else 5

    if Stage in {"WARM_UP", "STANDARD"}:
        RowCount = 3
    elif Band <= 2:
        RowCount = 4
    elif Band <= 4:
        RowCount = 5
    else:
        RowCount = 6
    return RowCount


def _Quantize(Value: Decimal, Places: int) -> Decimal:
    Unit = Decimal("1") if Places <= 0 else Decimal("1").scaleb(-Places)
    return Value.quantize(Unit, rounding=ROUND_HALF_UP)


def _AsDisplayNumber(Value: Decimal | int | float) -> int | float:
    DecimalValue = Value if isinstance(Value, Decimal) else Decimal(str(Value))
    if DecimalValue == DecimalValue.to_integral_value():
        return int(DecimalValue)
    return float(DecimalValue.normalize())


def _RandDecimal(Rng: random.Random, Minimum: int, Maximum: int, Places: int) -> Decimal:
    Scale = 10 ** Places
    Raw = Rng.randint(Minimum * Scale, Maximum * Scale)
    if Places > 0 and Raw % Scale == 0:
        Raw += Rng.randint(1, Scale - 1)
    return Decimal(Raw) / Decimal(Scale)


def _DigitRange(Digits: int) -> tuple[int, int]:
    if Digits <= 1:
        return 1, 9
    return 10 ** (Digits - 1), (10 ** Digits) - 1


def _IsTrivialScaleOperand(Value: int | float | str | Decimal) -> bool:
    """Block operands that turn multiplication/division into place shifting.

    For competition mocks, visible values such as 1, 10, 20, 50, 100, 1000,
    and decimal equivalents like 0.10 are too easy because students can solve by
    identity or zero shifting instead of calculation. Single digits 2-9 remain
    valid for explicit 1D workbook patterns.
    """
    try:
        DecimalValue = abs(Value if isinstance(Value, Decimal) else Decimal(str(Value).strip().replace(",", "")))
    except Exception:
        return False
    if DecimalValue == 0:
        return True
    if DecimalValue == 1:
        return True

    NormalizedText = format(DecimalValue.normalize(), "f").replace(".", "").lstrip("0")
    if not NormalizedText:
        return True
    if len(NormalizedText) <= 1:
        return False
    return NormalizedText[0] != "0" and set(NormalizedText[1:]) == {"0"}


def _HasTrivialScaleOperand(Values: list[int | float | str | Decimal]) -> bool:
    return any(_IsTrivialScaleOperand(Value) for Value in Values)


def _NormalisedPatternTitle(Config: MMConfig) -> str:
    return ""


def _ExtractMultiplicationDigits(Config: MMConfig) -> tuple[int, int] | None:
    Digits = Config.GeneratorConfig.get("multiplicationDigits")
    if Digits and len(Digits) == 2:
        return Digits[0], Digits[1]
    return None

def _ExtractDivisionDigits(Config: MMConfig) -> tuple[int, int] | None:
    Digits = Config.GeneratorConfig.get("divisionDigits")
    if Digits and len(Digits) == 2:
        return Digits[0], Digits[1]
    return None


def _MultiplicationDigits(Config: MMConfig, Stage: str) -> tuple[int, int]:
    Digits = Config.GeneratorConfig.get("multiplicationDigits")
    if Digits and len(Digits) == 2:
        return Digits[0], Digits[1]
    
    # Fallback to defaults
    if Stage == "WARM_UP": return 2, 1
    if Stage == "STANDARD": return 2, 2
    if Stage == "MIXED_STEP": return 3, 2
    if Stage == "ADVANCED": return 3, 3
    return 4, 2


def _DivisionDigits(Config: MMConfig, Stage: str) -> tuple[int, int]:
    Digits = Config.GeneratorConfig.get("divisionDigits")
    if Digits and len(Digits) == 2:
        return Digits[0], Digits[1]

    # Fallback to defaults
    if Stage == "WARM_UP": return 2, 1
    if Stage == "STANDARD": return 3, 1
    if Stage == "MIXED_STEP": return 4, 2
    if Stage == "ADVANCED": return 5, 2
    return 5, 3



def _BorrowingAnswerMode(Config: MMConfig) -> str:
    return Config.GeneratorConfig.get("borrowingMode", "STANDARD")


def _BuildBorrowingAddLess(
    Config: MMConfig,
    Rng: random.Random,
    QuestionNumber: int,
    RequireNegativeAnswer: bool,
) -> tuple[list[int | float], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    Places = _AddLessDecimalPlaces(Config, Stage)
    Minimum, Maximum = _ScaleRangeByLesson(*_NumberRange(Stage), Config)
    RowCount = _AddLessRowCount(Config, Stage)
    # 2026-09-17 (Shailesh, relaying a teacher concern about the Annual
    # Competition's "Add/Less 4D 4R (Abacus) - Borrowing" pools specifically
    # -- IM-L4 and MM-L1/MM-L2's shared _IM_L4_ADD_LESS_BORROWING_POOL /
    # _MM_ADD_LESS_BORROWING_POOL in annual_competition_paper_registry.py:
    # "ease it out ... either by reducing the number of digits or by
    # reducing the number of rows ... still challenging but gettable."
    # Opt-in only via GeneratorConfig["addLessRowCountOverride"] -- every
    # other MM DPS/lesson/assessment caller of this borrowing path (which
    # never sets this key) keeps today's row count completely unchanged.
    # Row count was chosen over digit magnitude here specifically because
    # the RequireNegativeAnswer==True branch below hardcodes its operand/
    # ceiling ranges (1000-9000, 99999) to guarantee a genuinely negative
    # final answer without overflow -- reworking those thresholds to be
    # digit-count-parametric would touch a delicate, already-tuned
    # correctness routine for no real benefit, whereas one fewer row is a
    # clean, structurally safe ease (FirstValue + >=1 middle row + the
    # forced-negative final row is still a coherent "mixed stack").
    RowCountOverride = Config.GeneratorConfig.get("addLessRowCountOverride") if isinstance(Config.GeneratorConfig, dict) else None
    if RowCountOverride:
        RowCount = int(RowCountOverride)

    if RequireNegativeAnswer and _IsDecimalVisualAddLessConcept(Config):
        Plan = _DecimalVisualAddLessWholeDigitPlan(Rng, Config)
        if not all(Digits == 4 for Digits in Plan):
            LastFourIndex = max(Index for Index, Digits in enumerate(Plan) if Digits == 4)
            Plan.append(Plan.pop(LastFourIndex))
        RowCount = len(Plan)
        SignedOperands: list[Decimal] = []
        Operators: list[str] = []
        RunningTotal = Decimal(0)

        for RowIndex, WholeDigits in enumerate(Plan[:-1]):
            MaximumWhole = 2400 if WholeDigits == 4 else None
            Value = _RandDecimalWithWholeDigitWindow(Rng, WholeDigits, Places, MaximumWhole=MaximumWhole)
            if RowIndex == 0 or RowIndex % 3 != 0:
                SignedOperands.append(Value)
                Operators.append("" if RowIndex == 0 else "+")
                RunningTotal += Value
            else:
                SignedOperands.append(-Value)
                Operators.append("-")
                RunningTotal -= Value

        FinalSubtraction = _RandDecimalWithWholeDigitWindow(Rng, Plan[-1], Places, MinimumWhole=7000)
        SignedOperands.append(-FinalSubtraction)
        Operators.append("-")
        CorrectAnswer = _Quantize(sum(SignedOperands, Decimal(0)), Places)

        if CorrectAnswer >= 0:
            FinalSubtraction = _RandDecimalWithWholeDigitWindow(Rng, 4, Places, MinimumWhole=9000)
            SignedOperands[-1] = -FinalSubtraction
            CorrectAnswer = _Quantize(sum(SignedOperands, Decimal(0)), Places)

        DisplayOperands = [f"{Value:.{Places}f}" for Value in SignedOperands]
        return DisplayOperands, Operators, CorrectAnswer, {
            "decimal_places": Places,
            "row_count": RowCount,
            "lesson_band": _LessonBand(Config),
            "add_less_layout": "LEFT_MINUS_OPERATOR_ONLY",
            "borrowing_answer_mode": "NEGATIVE",
            "borrowing_negative_answer_required": True,
            "borrowing_stack_not_all_negative": True,
            "mm_add_less_visual_operand_range": "2D_TO_4D",
            "mm_add_less_visual_row_rule": "DECIMAL_VISUAL_APPROVED_PATTERN",
            "mm_add_less_visual_max_rows": 5,
        }

    if RequireNegativeAnswer and _IsMmAddLessVisualConcept(Config):
        RowCount = max(4, min(5, RowCount))
        SignedOperands: list[Decimal] = []
        Operators: list[str] = []
        RunningTotal = Decimal(0)

        def _RandNegativeBorrowingVisualValue() -> Decimal:
            return Decimal(Rng.randrange(1000, 2601, 25))

        FirstValue = _RandNegativeBorrowingVisualValue()
        SignedOperands.append(FirstValue)
        Operators.append("")
        RunningTotal += FirstValue

        for RowIndex in range(1, RowCount - 1):
            Value = _RandNegativeBorrowingVisualValue()
            UseSubtraction = RowIndex % 3 == 0
            if UseSubtraction:
                SignedOperands.append(-Value)
                Operators.append("-")
                RunningTotal -= Value
            else:
                SignedOperands.append(Value)
                Operators.append("+")
                RunningTotal += Value

        FinalSubtraction = min(Decimal(9999), abs(RunningTotal) + _RandNegativeBorrowingVisualValue())
        SignedOperands.append(-FinalSubtraction)
        Operators.append("-")
        CorrectAnswer = sum(SignedOperands, Decimal(0))

        if CorrectAnswer >= 0:
            SignedOperands[-1] = -min(Decimal(9999), RunningTotal + Decimal(Rng.randrange(1200, 2601, 25)))
            CorrectAnswer = sum(SignedOperands, Decimal(0))

        if CorrectAnswer >= 0:
            SignedOperands[0] = Decimal(1000)
            CorrectAnswer = sum(SignedOperands, Decimal(0))

        DisplayOperands = [_AsDisplayNumber(Value) for Value in SignedOperands]
        return DisplayOperands, Operators, CorrectAnswer, {
            "decimal_places": Places,
            "row_count": RowCount,
            "lesson_band": _LessonBand(Config),
            "add_less_layout": "LEFT_MINUS_OPERATOR_ONLY",
            "borrowing_answer_mode": "NEGATIVE",
            "borrowing_negative_answer_required": True,
            "borrowing_stack_not_all_negative": True,
            "mm_add_less_visual_operand_range": "2D_TO_4D",
            "mm_add_less_visual_row_rule": "FOUR_TO_FIVE_ROWS",
            "mm_add_less_visual_max_rows": 5,
        }

    if RequireNegativeAnswer:
        # Master Module negative borrowing sheets must use only 4-digit/5-digit
        # operands while preserving a mixed stack and a negative final answer.
        # This floor is skipped when addLessRowCountOverride explicitly set a
        # lower row count above -- every other caller (RowCountOverride is
        # None) keeps this floor exactly as before.
        if not RowCountOverride:
            RowCount = max(4, RowCount)
        SignedOperands: list[Decimal] = []
        Operators: list[str] = []
        RunningTotal = Decimal(0)

        Scale = Decimal(10) ** Places if _IsDecimalConcept(Config) else Decimal(1)

        FirstValue = Decimal(Rng.randrange(1000, 9001, 25)) / Scale
        SignedOperands.append(FirstValue)
        Operators.append("")
        RunningTotal += FirstValue

        for RowIndex in range(1, RowCount - 1):
            Value = Decimal(Rng.randrange(1000, 9001, 25)) / Scale
            UseSubtraction = RowIndex % 3 == 0
            if UseSubtraction:
                SignedOperands.append(-Value)
                Operators.append("-")
                RunningTotal -= Value
            else:
                SignedOperands.append(Value)
                Operators.append("+")
                RunningTotal += Value

        FinalSubtraction = abs(RunningTotal) + Decimal(Rng.randrange(1000, 9001, 25)) / Scale
        if FinalSubtraction > Decimal(99999) / Scale:
            FinalSubtraction = Decimal(Rng.randrange(50000, 95001, 25)) / Scale
        SignedOperands.append(-FinalSubtraction)
        Operators.append("-")
        CorrectAnswer = sum(SignedOperands, Decimal(0))

        if CorrectAnswer >= 0:
            ExtraNeeded = CorrectAnswer + Decimal(Rng.randrange(1000, 9001, 25)) / Scale
            Replacement = min(Decimal(99999) / Scale, abs(SignedOperands[-1]) + ExtraNeeded)
            SignedOperands[-1] = -Replacement
            CorrectAnswer = sum(SignedOperands, Decimal(0))

        if _IsDecimalConcept(Config) and Places > 0:
            DisplayOperands = [f"{Value:.{Places}f}" for Value in SignedOperands]
        else:
            DisplayOperands = [_AsDisplayNumber(Value) for Value in SignedOperands]

        return DisplayOperands, Operators, CorrectAnswer, {
            "decimal_places": Places,
            "row_count": RowCount,
            "lesson_band": _LessonBand(Config),
            "add_less_layout": "LEFT_MINUS_OPERATOR_ONLY",
            "borrowing_answer_mode": "NEGATIVE",
            "borrowing_negative_answer_required": True,
            "borrowing_stack_not_all_negative": True,
            "borrowing_negative_operand_digit_rule": "4D_OR_5D_ONLY",
        }

    PositiveRows: list[Decimal] = []
    NegativeRows: list[Decimal] = []

    # First row remains positive so the stack never becomes an all-negative list.
    FirstValue = _RandDecimal(Rng, max(1, Minimum // 3), max(3, Maximum // 4), Places)
    PositiveRows.append(FirstValue)
    SignedOperands: list[Decimal] = [FirstValue]
    Operators: list[str] = [""]
    RunningTotal = FirstValue

    for RowIndex in range(1, RowCount - 1):
        PreferSubtraction = Rng.random() < (0.65 if RequireNegativeAnswer else 0.45)
        Value = _RandDecimal(Rng, max(1, Minimum // 4), max(3, Maximum // 3), Places)
        if PreferSubtraction:
            Operators.append("-")
            SignedOperands.append(-Value)
            NegativeRows.append(Value)
            RunningTotal -= Value
        else:
            Operators.append("+")
            SignedOperands.append(Value)
            PositiveRows.append(Value)
            RunningTotal += Value

    if RequireNegativeAnswer:
        # Final subtraction is sized from the current running total so the final
        # answer is genuinely negative, matching the workbook concept.
        Extra = _RandDecimal(Rng, max(1, Minimum // 5), max(3, Maximum // 5), Places)
        LastValue = (RunningTotal if RunningTotal > 0 else Decimal(0)) + Extra
        LastValue = _Quantize(LastValue, Places)
        if LastValue <= 0:
            LastValue = Extra
        Operators.append("-")
        SignedOperands.append(-LastValue)
        NegativeRows.append(LastValue)
        RunningTotal -= LastValue
    else:
        # Positive-answer borrowing practice still includes at least one
        # subtraction row, but the final result stays positive.
        if not NegativeRows:
            LastValue = min(FirstValue / Decimal(2), _RandDecimal(Rng, 1, max(2, Maximum // 5), Places))
            LastValue = _Quantize(max(Decimal(1).scaleb(-Places), LastValue), Places)
            Operators.append("-")
            SignedOperands.append(-LastValue)
            NegativeRows.append(LastValue)
            RunningTotal -= LastValue
        else:
            AddValue = abs(RunningTotal) + _RandDecimal(Rng, max(1, Minimum // 5), max(3, Maximum // 4), Places)
            AddValue = _Quantize(AddValue, Places)
            Operators.append("+")
            SignedOperands.append(AddValue)
            PositiveRows.append(AddValue)
            RunningTotal += AddValue
        if RunningTotal <= 0:
            LiftValue = abs(RunningTotal) + _RandDecimal(Rng, 1, max(3, Maximum // 5), Places)
            Operators[-1] = "+"
            SignedOperands[-1] = _Quantize(LiftValue, Places)
            RunningTotal += SignedOperands[-1] if SignedOperands[-1] > 0 else abs(SignedOperands[-1])

    CorrectAnswer = _Quantize(RunningTotal, Places)

    # Hard guards: this concept must not silently produce the wrong sign or an
    # all-negative stack. Retry safety is handled by deterministic outer loops.
    if RequireNegativeAnswer and CorrectAnswer >= 0:
        Correction = CorrectAnswer + _RandDecimal(Rng, 1, max(3, Maximum // 5), Places)
        Correction = _Quantize(Correction, Places)
        Operators[-1] = "-"
        SignedOperands[-1] = -abs(SignedOperands[-1]) - Correction
        CorrectAnswer = _Quantize(sum(SignedOperands), Places)

    if all(Value < 0 for Value in SignedOperands):
        SignedOperands[0] = abs(SignedOperands[0])
        CorrectAnswer = _Quantize(sum(SignedOperands), Places)

    if _IsDecimalConcept(Config) and Places > 0:
        DisplayOperands = [f"{Value:.{Places}f}" for Value in SignedOperands]
    else:
        DisplayOperands = [_AsDisplayNumber(Value) for Value in SignedOperands]

    return DisplayOperands, Operators, CorrectAnswer, {
        "decimal_places": Places,
        "row_count": RowCount,
        "lesson_band": _LessonBand(Config),
        "add_less_layout": "LEFT_MINUS_OPERATOR_ONLY",
        "borrowing_answer_mode": "NEGATIVE" if RequireNegativeAnswer else "POSITIVE",
        "borrowing_negative_answer_required": RequireNegativeAnswer,
        "borrowing_stack_not_all_negative": True,
    }

def GenerateAddLess(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    BorrowingMode = _BorrowingAnswerMode(Config)
    if BorrowingMode == "NEGATIVE_ONLY":
        return _BuildBorrowingAddLess(Config, Rng, QuestionNumber, True)
    if BorrowingMode == "MIXED_POSITIVE_NEGATIVE":
        # 2026-09-09 fix (Shailesh, confirmed): this used to key off
        # QuestionNumber % 2 == 1, which is deterministic PER-CALL parity,
        # not a genuine per-question coin flip. That's harmless for a caller
        # that consumes an entire 1..N batch in sequence (every DPS/
        # assessment caller) -- alternating parity still nets out to roughly
        # half negative, half positive across the batch. It silently breaks
        # for the Competition Mock collector
        # (_CollectMmCompetitionSectionLockedQuestions/
        # _MmCompetitionOrderedCandidates in competition_mock_generation_
        # service.py), which generates each batch at
        # MM_COMPETITION_BATCH_SIZE=5 (odd) and always accepts starting from
        # the reversed (challenge) end -- i.e. almost always
        # QuestionNumber==5 (odd) for every accepted question, every batch.
        # Live-generated a full "4D 4R Add/Less with Borrowing... positive
        # and negative final answers" section end-to-end while investigating
        # the Annual Competition rebuild and found all 50 final answers
        # negative, zero positive -- confirmed empirically, not just in
        # theory. Rng is freshly seeded per question by every caller (see
        # generator.py's per-SectionQuestionNumber Rng construction), so a
        # real per-question coin flip here is both genuinely random per
        # question AND immune to whatever order/subset of a batch a caller
        # happens to consume.
        return _BuildBorrowingAddLess(Config, Rng, QuestionNumber, Rng.random() < 0.5)

    Stage = DifficultyStage(QuestionNumber - 1)
    Places = _AddLessDecimalPlaces(Config, Stage)
    Minimum, Maximum = _AddLessValueRange(Config, Stage)

    IsMixedDigitAddLess = _IsMixedDigitAddLessConcept(Config)
    IsMmAddLessVisual = _IsMmAddLessVisualConcept(Config)
    IsDecimalVisualAddLess = _IsDecimalVisualAddLessConcept(Config)
    DecimalVisualWholeDigits = _DecimalVisualAddLessWholeDigitPlan(Rng, Config) if IsDecimalVisualAddLess else []
    RowCount = len(DecimalVisualWholeDigits) if IsDecimalVisualAddLess else _AddLessRowCount(Config, Stage)
    if IsMmAddLessVisual:
        InitialValue = _RandMmAddLessVisualValue(Rng)
    elif IsDecimalVisualAddLess:
        InitialValue = _RandDecimalWithWholeDigits(Rng, DecimalVisualWholeDigits[0], Places)
    elif IsMixedDigitAddLess:
        InitialValue = _RandMixedDigitAddLessValue(Rng)
    else:
        InitialValue = _RandDecimal(Rng, Minimum, Maximum, Places)
    Values: list[Decimal] = [InitialValue]
    Operators = [""]
    RunningTotal = Values[0]

    for RowIndex in range(1, RowCount):
        Sign = Rng.choice(["+", "-"])
        if IsMmAddLessVisual:
            Value = _RandMmAddLessVisualValue(Rng)
        elif IsDecimalVisualAddLess:
            Value = _RandDecimalWithWholeDigits(Rng, DecimalVisualWholeDigits[RowIndex], Places)
        elif IsMixedDigitAddLess:
            Value = _RandMixedDigitAddLessValue(Rng)
        elif _ExplicitAddLessDigitCount(Config) is not None:
            Value = _RandDecimal(Rng, Minimum, Maximum, Places)
        else:
            Value = _RandDecimal(Rng, max(1, Minimum // 4), max(2, Maximum // 3), Places)

        # Workbook-style Add/Less sheets should remain solvable and non-negative unless
        # the sheet explicitly belongs to a borrowing negative-answer concept.
        if Sign == "-" and RunningTotal - Value < 0:
            Sign = "+"

        Operators.append(Sign)
        Values.append(Value)
        RunningTotal = RunningTotal + Value if Sign == "+" else RunningTotal - Value

    CorrectAnswer = _Quantize(RunningTotal, Places)
    SignedOperands = [Values[0]] + [
        Values[Index] if Operators[Index] == "+" else -Values[Index]
        for Index in range(1, len(Values))
    ]
    if _IsDecimalConcept(Config) and Places > 0:
        DisplayOperands = [f"{Value:.{Places}f}" for Value in SignedOperands]
    else:
        DisplayOperands = [_AsDisplayNumber(Value) for Value in SignedOperands]

    return DisplayOperands, Operators, CorrectAnswer, {
        "decimal_places": Places,
        "row_count": RowCount,
        "lesson_band": _LessonBand(Config),
        "add_less_layout": "LEFT_MINUS_OPERATOR_ONLY",
        "mixed_digit_range": "2D_TO_4D" if IsMixedDigitAddLess else None,
        "mm_add_less_visual_operand_range": "2D_TO_4D" if (IsMmAddLessVisual or IsDecimalVisualAddLess) else None,
        "mm_add_less_visual_row_rule": "EXACTLY_7_ROWS" if _IsFastVisualisationConcept(Config) else ("FOUR_TO_FIVE_ROWS" if (IsMmAddLessVisual or IsDecimalVisualAddLess) else None),
        "mm_add_less_visual_max_rows": 7 if _IsFastVisualisationConcept(Config) else (5 if (IsMmAddLessVisual or IsDecimalVisualAddLess) else None),
    }


def GenerateDecimalAddLess(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    return GenerateAddLess(Config, Rng, QuestionNumber)


DECIMAL_MULTIPLICATION_PATTERNS: tuple[tuple[int, int], ...] = (
    (1, 1),
    (2, 1),
    (3, 1),
    (4, 1),
    (2, 2),
    (3, 2),
    (4, 2),
    (3, 3),
)


def _CanonicalMultiplicationPattern(LeftDigits: int, RightDigits: int) -> tuple[int, int]:
    return (max(LeftDigits, RightDigits), min(LeftDigits, RightDigits))


def _DecimalMultiplicationPatternsForLesson(Config: MMConfig) -> list[tuple[int, int]]:
    ExplicitPattern = _ExtractMultiplicationDigits(Config)
    if ExplicitPattern is not None:
        CanonicalPattern = _CanonicalMultiplicationPattern(*ExplicitPattern)
        if CanonicalPattern in DECIMAL_MULTIPLICATION_PATTERNS:
            return [CanonicalPattern]

    LessonNumber = int(Config.LessonNumber or 1)
    if LessonNumber <= 8:
        return [(1, 1), (2, 1), (2, 2), (3, 1)]
    if LessonNumber <= 13:
        return [(2, 1), (2, 2), (3, 1), (3, 2), (4, 1)]
    if LessonNumber <= 18:
        return [(3, 2), (4, 1), (4, 2), (3, 3), (2, 2)]
    return [(4, 2), (3, 3), (3, 2), (4, 1), (2, 2), (2, 1)]


def _GeneratePatternWholeOperand(Rng: random.Random, Digits: int) -> int:
    Minimum, Maximum = _DigitRange(Digits)
    if Digits == 1:
        Minimum = max(2, Minimum)
    return Rng.randint(Minimum, Maximum)


def _DecimalShiftOptions(Value: int) -> list[int]:
    DigitCount = len(str(abs(Value)))
    # Workbook Decimal Multiplication Visual sheets frequently use leading-zero
    # decimal placements such as 0.003, 0.00014, 0.001, and 0.0006.
    # Pattern classification still happens after removing the decimal point;
    # these wider shift options only control presentation.
    MaxShift = min(DigitCount + 4, 5)
    return list(range(0, MaxShift + 1))


def _FormatDecimalOperandFromWhole(Value: int, DecimalPlaces: int) -> str:
    if DecimalPlaces <= 0:
        return str(Value)
    Raw = str(abs(Value))
    if DecimalPlaces >= len(Raw):
        Raw = "0" * (DecimalPlaces - len(Raw) + 1) + Raw
    SplitAt = len(Raw) - DecimalPlaces
    WholePart = Raw[:SplitAt] or "0"
    DecimalPart = Raw[SplitAt:]
    Sign = "-" if Value < 0 else ""
    return f"{Sign}{WholePart}.{DecimalPart}"


def _DisplayDecimalMultiplicationOperand(Value: int, DecimalPlaces: int) -> int | str:
    if DecimalPlaces <= 0:
        return Value
    return _FormatDecimalOperandFromWhole(Value, DecimalPlaces)


def _DecimalPlacesInOperand(Value: int | float | str) -> int:
    Text = str(Value)
    return len(Text.split(".", 1)[1]) if "." in Text else 0


def _DecimalMultiplicationShiftTemplatesForLesson(LessonNumber: int) -> list[tuple[int, int]]:
    if LessonNumber <= 8:
        return [
            (3, 0),
            (1, 3),
            (0, 2),
            (4, 1),
            (2, 2),
            (5, 1),
            (1, 1),
            (0, 1),
            (1, 4),
            (2, 0),
        ]
    if LessonNumber <= 13:
        return [
            (3, 0),
            (2, 3),
            (3, 2),
            (1, 3),
            (2, 2),
            (4, 1),
            (5, 1),
            (1, 1),
            (0, 1),
            (1, 0),
        ]
    if LessonNumber <= 18:
        return [
            (1, 0),
            (0, 1),
            (1, 1),
            (2, 1),
            (1, 2),
            (2, 2),
            (3, 1),
            (1, 3),
            (0, 2),
            (2, 0),
        ]
    return [
        (1, 0),
        (0, 1),
        (1, 1),
        (2, 1),
        (1, 2),
        (2, 2),
        (3, 1),
        (1, 3),
        (0, 2),
        (2, 0),
    ]


def _SelectDecimalMultiplicationShiftPair(
    Rng: random.Random,
    LessonNumber: int,
    QuestionNumber: int,
    LeftWhole: int,
    RightWhole: int,
) -> tuple[int, int] | None:
    LeftOptions = set(_DecimalShiftOptions(LeftWhole))
    RightOptions = set(_DecimalShiftOptions(RightWhole))
    Templates = _DecimalMultiplicationShiftTemplatesForLesson(LessonNumber)
    OrderedTemplates = Templates[(QuestionNumber - 1) % len(Templates):] + Templates[:(QuestionNumber - 1) % len(Templates)]

    for LeftShift, RightShift in OrderedTemplates:
        if (
            LeftShift in LeftOptions
            and RightShift in RightOptions
            and LeftShift + RightShift > 0
            and LeftShift + RightShift <= 6
        ):
            return LeftShift, RightShift

    CandidatePairs = [
        (LeftShift, RightShift)
        for LeftShift in LeftOptions
        for RightShift in RightOptions
        if LeftShift + RightShift > 0 and LeftShift + RightShift <= 6
    ]
    if not CandidatePairs:
        return None
    return Rng.choice(CandidatePairs)


def _MaybeSwapDecimalMultiplicationOperands(
    Rng: random.Random,
    QuestionNumber: int,
    LeftWhole: int,
    RightWhole: int,
    LeftShift: int,
    RightShift: int,
) -> tuple[int, int, int, int]:
    # Workbook sheets freely alternate decimal × whole, whole × decimal, and
    # decimal × decimal. Swapping is presentation-only and does not change the
    # underlying abacus pattern because multiplication is commutative.
    if QuestionNumber % 3 == 0 or (QuestionNumber % 5 == 0 and Rng.random() < 0.7):
        return RightWhole, LeftWhole, RightShift, LeftShift
    return LeftWhole, RightWhole, LeftShift, RightShift


def GenerateDecimalMultiplication(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    PatternOptions = _DecimalMultiplicationPatternsForLesson(Config)
    Pattern = PatternOptions[(QuestionNumber - 1) % len(PatternOptions)]
    LeftDigits, RightDigits = Pattern
    LessonNumber = int(Config.LessonNumber or 1)

    # Generate the abacus multiplication first as whole-number operands.
    # Decimal placement is applied only after the underlying pattern is fixed.
    for _Attempt in range(160):
        LeftWhole = _GeneratePatternWholeOperand(Rng, LeftDigits)
        RightWhole = _GeneratePatternWholeOperand(Rng, RightDigits)
        if _HasTrivialScaleOperand([LeftWhole, RightWhole]):
            continue
        WholeProduct = LeftWhole * RightWhole
        if WholeProduct >= 1000000:
            continue

        ShiftPair = _SelectDecimalMultiplicationShiftPair(Rng, LessonNumber, QuestionNumber + _Attempt, LeftWhole, RightWhole)
        if ShiftPair is None:
            continue
        LeftShift, RightShift = ShiftPair
        DisplayLeftWhole, DisplayRightWhole, DisplayLeftShift, DisplayRightShift = _MaybeSwapDecimalMultiplicationOperands(
            Rng, QuestionNumber + _Attempt, LeftWhole, RightWhole, LeftShift, RightShift
        )

        if (DisplayLeftShift > 0 and DisplayLeftWhole % 10 == 0) or (DisplayRightShift > 0 and DisplayRightWhole % 10 == 0):
            continue

        LeftOperand = _DisplayDecimalMultiplicationOperand(DisplayLeftWhole, DisplayLeftShift)
        RightOperand = _DisplayDecimalMultiplicationOperand(DisplayRightWhole, DisplayRightShift)
        if _HasTrivialScaleOperand([LeftOperand, RightOperand]):
            continue
        TotalDecimalPlaces = _DecimalPlacesInOperand(LeftOperand) + _DecimalPlacesInOperand(RightOperand)
        CorrectAnswer = _Quantize(Decimal(WholeProduct) / (Decimal(10) ** TotalDecimalPlaces), TotalDecimalPlaces)

        return [LeftOperand, RightOperand], ["", "×"], CorrectAnswer, {
            "left_digits": LeftDigits,
            "right_digits": RightDigits,
            "underlying_left": LeftWhole,
            "underlying_right": RightWhole,
            "underlying_product": WholeProduct,
            "decimal_places": TotalDecimalPlaces,
            "decimal_pattern_rule": "DIGIT_COUNT_AFTER_DECIMAL_REMOVAL",
            "decimal_variation_rule": "WORKBOOK_STYLE_SHIFT_TEMPLATES",
        }

    # Conservative fallback should almost never be used, but keeps preview generation safe.
    LeftDigits, RightDigits = (2, 1)
    LeftWhole = _GeneratePatternWholeOperand(Rng, LeftDigits)
    RightWhole = _GeneratePatternWholeOperand(Rng, RightDigits)
    LeftOperand = _DisplayDecimalMultiplicationOperand(LeftWhole, 1)
    RightOperand = RightWhole
    CorrectAnswer = _Quantize(Decimal(LeftWhole * RightWhole) / Decimal(10), 1)
    return [LeftOperand, RightOperand], ["", "×"], CorrectAnswer, {
        "left_digits": LeftDigits,
        "right_digits": RightDigits,
        "underlying_left": LeftWhole,
        "underlying_right": RightWhole,
        "underlying_product": LeftWhole * RightWhole,
        "decimal_places": 1,
        "decimal_pattern_rule": "DIGIT_COUNT_AFTER_DECIMAL_REMOVAL",
    }


DECIMAL_DIVISION_PATTERNS: tuple[tuple[int, int], ...] = (
    (2, 1),
    (3, 1),
    (4, 1),
    (5, 1),
    (3, 2),
    (4, 2),
    (5, 2),
    (6, 2),
    (4, 3),
    (5, 3),
    (6, 3),
)


def _DecimalDivisionPatternsForLesson(Config: MMConfig) -> list[tuple[int, int]]:
    ExplicitPattern = _ExtractDivisionDigits(Config)
    if ExplicitPattern is not None and ExplicitPattern in DECIMAL_DIVISION_PATTERNS:
        return [ExplicitPattern]

    LessonNumber = int(Config.LessonNumber or 1)
    if LessonNumber <= 11:
        return [(2, 1), (3, 1), (2, 1), (3, 2)]
    if LessonNumber <= 15:
        return [(2, 1), (3, 1), (4, 1), (3, 2), (4, 2)]
    if LessonNumber <= 22:
        return [(3, 1), (4, 1), (3, 2), (4, 2), (5, 2), (6, 2), (4, 3)]
    return [(4, 1), (4, 2), (5, 2), (6, 2), (4, 3), (5, 3), (6, 3), (3, 2)]


def _GenerateDivisionBase(Rng: random.Random, DividendDigits: int, DivisorDigits: int) -> tuple[int, int, int] | None:
    DivisorMin, DivisorMax = _DigitRange(DivisorDigits)
    DividendMin, DividendMax = _DigitRange(DividendDigits)

    for _Attempt in range(120):
        Divisor = Rng.randint(DivisorMin, DivisorMax)
        if Divisor == 0 or _IsTrivialScaleOperand(Divisor):
            continue

        MinQuotient = max(11, (DividendMin + Divisor - 1) // Divisor)
        MaxQuotient = max(MinQuotient, DividendMax // Divisor)
        if MinQuotient > MaxQuotient:
            continue

        Quotient = Rng.randint(MinQuotient, MaxQuotient)
        if Quotient <= 10 or _IsTrivialScaleOperand(Quotient):
            continue
        Dividend = Divisor * Quotient
        if DividendMin <= Dividend <= DividendMax:
            return Dividend, Divisor, Quotient

    return None


def _DisplayDecimalDivisionOperand(Value: int, DecimalPlaces: int) -> int | str:
    if DecimalPlaces <= 0:
        return Value
    return _FormatDecimalOperandFromWhole(Value, DecimalPlaces)


def _DecimalDivisionShiftTemplatesForLesson(LessonNumber: int) -> list[tuple[int, int]]:
    if LessonNumber <= 11:
        return [
            (1, 0),
            (2, 1),
            (2, 0),
            (2, 2),
            (3, 2),
            (3, 1),
            (1, 1),
            (0, 1),
        ]
    if LessonNumber <= 15:
        return [
            (1, 1),
            (2, 1),
            (3, 2),
            (4, 3),
            (1, 0),
            (2, 0),
            (3, 1),
            (0, 1),
            (1, 2),
        ]
    if LessonNumber <= 22:
        return [
            (3, 2),
            (2, 1),
            (1, 1),
            (4, 2),
            (4, 3),
            (1, 0),
            (2, 0),
            (0, 1),
            (3, 1),
        ]
    return [
        (2, 1),
        (3, 2),
        (1, 1),
        (4, 2),
        (5, 2),
        (3, 0),
        (1, 0),
        (0, 1),
        (4, 3),
    ]


def _SelectDecimalDivisionShiftPair(
    Rng: random.Random,
    LessonNumber: int,
    QuestionNumber: int,
    DividendWhole: int,
    DivisorWhole: int,
) -> tuple[int, int] | None:
    DividendOptions = set(_DecimalShiftOptions(DividendWhole))
    DivisorOptions = set(_DecimalShiftOptions(DivisorWhole))
    Templates = _DecimalDivisionShiftTemplatesForLesson(LessonNumber)
    OrderedTemplates = Templates[(QuestionNumber - 1) % len(Templates):] + Templates[:(QuestionNumber - 1) % len(Templates)]

    for DividendShift, DivisorShift in OrderedTemplates:
        if (
            DividendShift in DividendOptions
            and DivisorShift in DivisorOptions
            and DividendShift + DivisorShift > 0
            and DividendShift + DivisorShift <= 7
        ):
            return DividendShift, DivisorShift

    CandidatePairs = [
        (DividendShift, DivisorShift)
        for DividendShift in DividendOptions
        for DivisorShift in DivisorOptions
        if DividendShift + DivisorShift > 0 and DividendShift + DivisorShift <= 7
    ]
    if not CandidatePairs:
        return None
    return Rng.choice(CandidatePairs)


def _DecimalDivisionAnswer(DividendWhole: int, DivisorWhole: int, DividendShift: int, DivisorShift: int) -> Decimal:
    return (
        Decimal(DividendWhole)
        * (Decimal(10) ** DivisorShift)
        / (Decimal(DivisorWhole) * (Decimal(10) ** DividendShift))
    )


def _DecimalDivisionAnswerPlaces(DividendShift: int, DivisorShift: int) -> int:
    # Base whole-number division is generated with an integer quotient. Decimal
    # placement only moves the decimal point, so the answer needs at most the
    # positive shift difference as decimal places.
    return max(0, DividendShift - DivisorShift)


def GenerateDecimalDivision(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    PatternOptions = _DecimalDivisionPatternsForLesson(Config)
    Pattern = PatternOptions[(QuestionNumber - 1) % len(PatternOptions)]
    DividendDigits, DivisorDigits = Pattern
    LessonNumber = int(Config.LessonNumber or 1)

    # Generate the whole-number abacus division pattern first. Decimal placement
    # is applied only after the underlying dividend/divisor digit pattern is fixed.
    for _Attempt in range(180):
        Base = _GenerateDivisionBase(Rng, DividendDigits, DivisorDigits)
        if Base is None:
            continue
        DividendWhole, DivisorWhole, WholeQuotient = Base

        ShiftPair = _SelectDecimalDivisionShiftPair(Rng, LessonNumber, QuestionNumber + _Attempt, DividendWhole, DivisorWhole)
        if ShiftPair is None:
            continue
        DividendShift, DivisorShift = ShiftPair

        if (DividendShift > 0 and DividendWhole % 10 == 0) or (DivisorShift > 0 and DivisorWhole % 10 == 0):
            continue

        CorrectAnswer = _DecimalDivisionAnswer(DividendWhole, DivisorWhole, DividendShift, DivisorShift)
        if CorrectAnswer <= 0 or CorrectAnswer > Decimal("200000"):
            continue

        AnswerPlaces = _DecimalDivisionAnswerPlaces(DividendShift, DivisorShift)
        CorrectAnswer = _Quantize(CorrectAnswer, AnswerPlaces)
        DividendOperand = _DisplayDecimalDivisionOperand(DividendWhole, DividendShift)
        DivisorOperand = _DisplayDecimalDivisionOperand(DivisorWhole, DivisorShift)
        if _HasTrivialScaleOperand([DividendOperand, DivisorOperand]):
            continue

        return [DividendOperand, DivisorOperand], ["", "÷"], CorrectAnswer, {
            "dividend_digits": DividendDigits,
            "divisor_digits": DivisorDigits,
            "underlying_dividend": DividendWhole,
            "underlying_divisor": DivisorWhole,
            "underlying_quotient": WholeQuotient,
            "dividend_decimal_places": DividendShift,
            "divisor_decimal_places": DivisorShift,
            "decimal_pattern_rule": "DIGIT_COUNT_AFTER_DECIMAL_REMOVAL_AND_LEADING_ZERO_NORMALIZATION",
            "decimal_variation_rule": "WORKBOOK_STYLE_DIVISION_SHIFT_TEMPLATES",
        }

    # Conservative fallback should almost never be used, but keeps preview generation safe.
    DividendWhole, DivisorWhole, WholeQuotient = 156, 12, 13
    UnderlyingDivisorWhole = DivisorWhole
    DividendOperand = _DisplayDecimalDivisionOperand(DividendWhole, 1)
    DivisorOperand = _DisplayDecimalDivisionOperand(DivisorWhole, 1)
    CorrectAnswer = Decimal("13")
    return [DividendOperand, DivisorOperand], ["", "÷"], CorrectAnswer, {
        "dividend_digits": 2,
        "divisor_digits": 1,
        "underlying_dividend": DividendWhole,
        "underlying_divisor": UnderlyingDivisorWhole,
        "underlying_quotient": WholeQuotient,
        "dividend_decimal_places": 1,
        "divisor_decimal_places": 1,
        "decimal_pattern_rule": "DIGIT_COUNT_AFTER_DECIMAL_REMOVAL_AND_LEADING_ZERO_NORMALIZATION",
    }


def _GenerateWholeNumberMultiplicationByDigits(
    Rng: random.Random,
    LeftDigits: int,
    RightDigits: int,
    MixedVariant: str | None = None,
) -> tuple[list[int | float], list[str], Decimal, dict]:
    LeftMin, LeftMax = _DigitRange(LeftDigits)
    RightMin, RightMax = _DigitRange(RightDigits)
    Left = Rng.randint(LeftMin, LeftMax)
    Right = Rng.randint(RightMin, RightMax)
    for _Attempt in range(120):
        if not _HasTrivialScaleOperand([Left, Right]):
            break
        Left = Rng.randint(LeftMin, LeftMax)
        Right = Rng.randint(RightMin, RightMax)
    CorrectAnswer = Decimal(Left * Right)
    Metadata = {"left_digits": LeftDigits, "right_digits": RightDigits}
    if MixedVariant:
        Metadata["mixed_pattern_variant"] = MixedVariant
        Metadata["mixed_pattern_family"] = "WHOLE_NUMBER_MULTIPLICATION"
    return [Left, Right], ["", "×"], CorrectAnswer, Metadata


def GenerateWholeNumberMultiplication(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    LeftDigits, RightDigits = _MultiplicationDigits(Config, Stage)
    return _GenerateWholeNumberMultiplicationByDigits(Rng, LeftDigits, RightDigits)


def _GenerateWholeNumberDivisionByDigits(
    Rng: random.Random,
    DividendDigits: int,
    DivisorDigits: int,
    MixedVariant: str | None = None,
) -> tuple[list[int | float], list[str], Decimal, dict]:
    DivisorMin, DivisorMax = _DigitRange(DivisorDigits)
    DividendMin, DividendMax = _DigitRange(DividendDigits)
    Divisor = max(DivisorMin, 2)
    Quotient = 11
    Dividend = Divisor * Quotient
    for _Attempt in range(160):
        Divisor = Rng.randint(DivisorMin, DivisorMax)
        if _IsTrivialScaleOperand(Divisor):
            continue
        MinQuotient = max(11, (DividendMin + Divisor - 1) // Divisor)
        MaxQuotient = max(MinQuotient, DividendMax // Divisor)
        if MinQuotient > MaxQuotient:
            continue
        Quotient = Rng.randint(MinQuotient, MaxQuotient)
        if Quotient <= 10 or _IsTrivialScaleOperand(Quotient):
            continue
        Dividend = Divisor * Quotient
        if DividendMin <= Dividend <= DividendMax:
            break
    CorrectAnswer = Decimal(Quotient)
    Metadata = {"dividend_digits": DividendDigits, "divisor_digits": DivisorDigits}
    if MixedVariant:
        Metadata["mixed_pattern_variant"] = MixedVariant
        Metadata["mixed_pattern_family"] = "WHOLE_NUMBER_DIVISION"
    return [Dividend, Divisor], ["", "÷"], CorrectAnswer, Metadata


def GenerateWholeNumberDivision(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    DividendDigits, DivisorDigits = _DivisionDigits(Config, Stage)
    return _GenerateWholeNumberDivisionByDigits(Rng, DividendDigits, DivisorDigits)


def GenerateIntegers(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    MaxAbs = {"WARM_UP": 20, "STANDARD": 50, "MIXED_STEP": 100, "ADVANCED": 250, "CHALLENGE": 500}.get(Stage, 50) * _LessonBand(Config)
    RowCount = 3 if Stage in {"WARM_UP", "STANDARD"} else 4

    # Integer worksheets are displayed as signed vertical stacks. The displayed
    # value of each row is the signed operand itself, so the correct answer must
    # be the direct sum of the signed operands. Do not combine signed operands
    # with a second operator layer, because that can mark a mathematically wrong
    # option as correct when the renderer shows the signed rows.
    Values: list[int] = []
    for RowIndex in range(RowCount):
        Value = Rng.randint(1, MaxAbs)
        Sign = -1 if Rng.random() < (0.45 if RowIndex else 0.35) else 1
        Values.append(Sign * Value)

    # A worksheet may contain multiple negative operands, but never all negative
    # operands. Force at least one positive row while keeping the question varied.
    if all(Value < 0 for Value in Values):
        PositiveIndex = Rng.randrange(RowCount)
        Values[PositiveIndex] = abs(Values[PositiveIndex])

    # Keep at least one negative row for the integer concept unless the random
    # sample somehow produced only positives. This preserves the intended signed
    # integer practice without allowing the all-negative pattern.
    if all(Value > 0 for Value in Values):
        NegativeIndex = Rng.randrange(RowCount)
        Values[NegativeIndex] = -abs(Values[NegativeIndex])

    Operators = [""] * RowCount
    CorrectAnswer = sum(Decimal(Value) for Value in Values)
    return Values, Operators, CorrectAnswer, {
        "row_count": RowCount,
        "integer_range": MaxAbs,
        "allow_negative_answer": True,
        "integer_display_mode": "SIGNED_OPERAND_SUM",
        "integer_no_all_negative_rows": True,
    }


def _FormatBodmasNumber(Value: Decimal | int | float) -> str:
    DecimalValue = Value if isinstance(Value, Decimal) else Decimal(str(Value))
    if DecimalValue == DecimalValue.to_integral_value():
        return str(int(DecimalValue))
    return format(DecimalValue.normalize(), "f")


def _GenerateBodmasMultiplicationTermByDigits(Rng: random.Random, LeftDigits: int, RightDigits: int) -> tuple[int, int, int]:
    """Generate a stronger MM BODMAS multiplication term.

    The visible operands are digit-controlled and never exceed 4 digits. This
    keeps the question card workbook-readable while allowing challenging
    patterns such as 4D × 2D and 4D × 3D in BODMAS expressions.
    """
    SafeLeftDigits = min(max(int(LeftDigits), 1), 4)
    SafeRightDigits = min(max(int(RightDigits), 1), 4)
    LeftMinimum, LeftMaximum = _DigitRange(SafeLeftDigits)
    RightMinimum, RightMaximum = _DigitRange(SafeRightDigits)
    Left = Right = 0
    for _ in range(60):
        Left = Rng.randint(LeftMinimum, min(LeftMaximum, 9999))
        Right = Rng.randint(RightMinimum, min(RightMaximum, 9999))
        # Same guard as the standalone whole-number multiplication generator
        # -- an embedded BODMAS multiplication term must not be skippable by
        # inspection either. Fixed 2026-07-18.
        if not _HasTrivialScaleOperand([Left, Right]):
            break
    return Left, Right, Left * Right


def _GenerateBodmasDivisionTermByDigits(Rng: random.Random, DividendDigits: int, DivisorDigits: int) -> tuple[int, int, int]:
    """Generate exact-style MM BODMAS division with a 5D-or-smaller dividend.

    The visible dividend and divisor are controlled by digit length. The quotient
    is selected so the final visible dividend remains within the requested digit
    band and never exceeds 5 digits.

    2026-08-21 (Shailesh, BODMAS developer-note fix): widened from a 4-digit cap
    to 5 digits so MM BODMAS can generate the note's required "5-digit ÷ 2-digit"
    division pattern from Lesson 11 onward, alongside the existing 4-digit ÷
    3-digit pattern. The readability cap this exists to protect (workbook cards
    staying short) is enforced separately by _BodmasPayload's 7-raw-number limit,
    not by this digit cap -- a single 5-digit number is still one readable value.
    """
    SafeDividendDigits = min(max(int(DividendDigits), 1), 5)
    SafeDivisorDigits = min(max(int(DivisorDigits), 1), 4)
    DividendMinimum, DividendMaximum = _DigitRange(SafeDividendDigits)
    DivisorMinimum, DivisorMaximum = _DigitRange(SafeDivisorDigits)
    DividendMaximum = min(DividendMaximum, 99999)
    DivisorMaximum = min(DivisorMaximum, 9999)

    for _ in range(120):
        Divisor = Rng.randint(max(2, DivisorMinimum), DivisorMaximum)
        # Same guard as _GenerateWholeNumberDivisionByDigits -- a BODMAS
        # division term's divisor must not be trivial either. Fixed
        # 2026-07-18.
        if _IsTrivialScaleOperand(Divisor):
            continue
        MinQuotient = max(2, (DividendMinimum + Divisor - 1) // Divisor)
        MaxQuotient = max(MinQuotient, DividendMaximum // Divisor)
        if MaxQuotient >= MinQuotient:
            Quotient = Rng.randint(MinQuotient, MaxQuotient)
            Dividend = Divisor * Quotient
            if DividendMinimum <= Dividend <= DividendMaximum:
                return Divisor, Quotient, Dividend

    # Safe deterministic fallback for rare narrow ranges.
    Divisor = max(2, min(DivisorMaximum, max(DivisorMinimum, 100 if SafeDivisorDigits >= 3 else 10)))
    if _IsTrivialScaleOperand(Divisor):
        Divisor = min(DivisorMaximum, Divisor + 1)
    Quotient = max(2, min(DividendMaximum // Divisor, 99))
    Dividend = Divisor * Quotient
    if Dividend < DividendMinimum:
        Quotient = max(2, (DividendMinimum + Divisor - 1) // Divisor)
        Dividend = min(DividendMaximum, Divisor * Quotient)
    return Divisor, Quotient, Dividend


def _BodmasRawNumberCount(ExpressionUnits: list[str]) -> int:
    # Workbook BODMAS rows must stay short enough for the DPS/MCQ card.
    # Count every visible numeric value, including operands inside ×/÷,
    # roots, powers, percentages, and bracketed percentage terms.
    Count = 0
    for Unit in ExpressionUnits:
        Count += len(re.findall(r"\d+(?:\.\d+)?", Unit))
    return Count


def _BodmasPayload(ExpressionTokens: list[str], CorrectAnswer: Decimal, Pattern: str, LessonStage: str) -> tuple[list[str], list[str], Decimal, dict]:
    Expression = " ".join(ExpressionTokens)
    ExpressionUnits = [Token for Token in ExpressionTokens if Token not in {"+", "-", "×", "÷"}]
    RawNumberCount = _BodmasRawNumberCount(ExpressionUnits)
    if RawNumberCount > 7:
        raise ValueError(f"BODMAS expression exceeded workbook numeric limit: {Expression}")
    return ExpressionUnits, [""] * len(ExpressionUnits), CorrectAnswer, {
        "question_text": Expression,
        "bodmas_pattern": Pattern,
        "bodmas_lesson_stage": LessonStage,
        "bodmas_expression_unit_count": len(ExpressionUnits),
        "bodmas_raw_number_count": RawNumberCount,
        "bodmas_workbook_progressive": True,
        "bodmas_max_expression_units": 7,
        "bodmas_max_raw_numbers": 7,
    }


"""2026-08-21 (Shailesh, explicit): the block below replaces MM's old BODMAS
implementation (7 near-duplicate stage functions dispatched by ad-hoc lesson
thresholds that did not match the required curriculum) with the lesson-wise
progression specified in MathPath_Master_Module_BODMAS_Developer_Note.pdf:

    Lessons 1-10  (Foundation)    : 2D x 2D mult, 4D / 2D div, squares (2D/3D),
                                     add/sub with 4D and 2D numbers.
    Lessons 11-15 (Developing)    : 3D x 2D mult, 5D/2D and 4D/3D div,
                                     squares (2D/3D), add/sub with 4D and 3D.
    Lessons 16-20 (Advanced I)    : 3D x 3D mult, + decimal mult/div and cube
                                     roots newly unlocked, same div/square/add-sub.
    Lessons 21-25 (Advanced II)   : as Advanced I, + percentage newly unlocked.
    Lessons 26-30 (Mastery)       : as Advanced II, + square roots newly unlocked.

Every question is built from the SAME generic engine (_BuildBodmasQuestion) --
nothing here is hardcoded per lesson. A lesson only ever picks a
_BodmasStageSpec (which concepts are unlocked and which digit widths apply),
and the engine then randomly composes a subset of that stage's unlocked
concepts into one expression (developer note rule 1: "every question need not
contain every concept ... randomly combine suitable concepts"). Concepts are
never available before their stage unlocks them (rule 2), the workbook's
existing 7-raw-number readability cap is respected (rule 4, enforced by
_BodmasPayload), multiplication/division/square/cube-root/square-root terms
are left unbracketed because they already bind tighter than +/- under BODMAS
(no misleading brackets, rule 3), division terms are constructed to divide
exactly (rule 5), decimal terms are computed with exact Decimal arithmetic and
rounded only once at the very end when a decimal-producing concept was used
(rule 6), percentage is applied as straight multiplication by the percentage
rather than an additive adjustment (rule 7), square/cube roots are always
built from a perfect square/cube so the root is exact (rule 8), and a
sign-retry loop with a guaranteed all-addition fallback keeps the final answer
non-negative (rule 10).
"""


@dataclass(frozen=True)
class _BodmasStageSpec:
    Name: str
    MinLesson: int
    MultiplicandDigits: int
    MultiplierDigits: int
    DivisionPatterns: tuple[tuple[int, int], ...]  # (dividend_digits, divisor_digits) choices
    AnchorPrimaryDigits: int
    AnchorSecondaryDigits: int
    AllowCubeRoot: bool
    AllowPercentage: bool
    AllowSquareRoot: bool
    AllowDecimal: bool
    StageTag: str


_BODMAS_STAGES: tuple[_BodmasStageSpec, ...] = (
    _BodmasStageSpec(
        Name="FOUNDATION", MinLesson=1,
        MultiplicandDigits=2, MultiplierDigits=2, DivisionPatterns=((4, 2),),
        AnchorPrimaryDigits=4, AnchorSecondaryDigits=2,
        AllowCubeRoot=False, AllowPercentage=False, AllowSquareRoot=False, AllowDecimal=False,
        StageTag="LESSON_1_10_FOUNDATION",
    ),
    _BodmasStageSpec(
        Name="DEVELOPING", MinLesson=11,
        MultiplicandDigits=3, MultiplierDigits=2, DivisionPatterns=((5, 2), (4, 3)),
        AnchorPrimaryDigits=4, AnchorSecondaryDigits=3,
        AllowCubeRoot=False, AllowPercentage=False, AllowSquareRoot=False, AllowDecimal=False,
        StageTag="LESSON_11_15_DEVELOPING",
    ),
    _BodmasStageSpec(
        Name="ADVANCED_I", MinLesson=16,
        MultiplicandDigits=3, MultiplierDigits=3, DivisionPatterns=((5, 2), (4, 3)),
        AnchorPrimaryDigits=4, AnchorSecondaryDigits=3,
        AllowCubeRoot=True, AllowPercentage=False, AllowSquareRoot=False, AllowDecimal=True,
        StageTag="LESSON_16_20_ADVANCED_I",
    ),
    _BodmasStageSpec(
        Name="ADVANCED_II", MinLesson=21,
        MultiplicandDigits=3, MultiplierDigits=3, DivisionPatterns=((5, 2), (4, 3)),
        AnchorPrimaryDigits=4, AnchorSecondaryDigits=3,
        AllowCubeRoot=True, AllowPercentage=True, AllowSquareRoot=False, AllowDecimal=True,
        StageTag="LESSON_21_25_ADVANCED_II",
    ),
    _BodmasStageSpec(
        Name="MASTERY", MinLesson=26,
        MultiplicandDigits=3, MultiplierDigits=3, DivisionPatterns=((5, 2), (4, 3)),
        AnchorPrimaryDigits=4, AnchorSecondaryDigits=3,
        AllowCubeRoot=True, AllowPercentage=True, AllowSquareRoot=True, AllowDecimal=True,
        StageTag="LESSON_26_30_MASTERY",
    ),
)


def _BodmasStageForLesson(LessonNumber: int) -> _BodmasStageSpec:
    Selected = _BODMAS_STAGES[0]
    for StageSpec in _BODMAS_STAGES:
        if LessonNumber >= StageSpec.MinLesson:
            Selected = StageSpec
    return Selected


def _BodmasAnchorNumber(Rng: random.Random, Digits: int) -> int:
    Minimum, Maximum = _DigitRange(Digits)
    Value = Minimum
    for _ in range(40):
        Value = Rng.randint(Minimum, Maximum)
        if not _IsTrivialScaleOperand(Value):
            return Value
    return Value


def _BodmasSquareTerm(Rng: random.Random) -> tuple[str, Decimal]:
    # "Squares of 2-digit and 3-digit numbers" -- the 3-digit base is kept in a
    # modest sub-range (rather than the full 100-999 span) so the squared
    # result stays a workbook-readable value, per rule 4 (no impractically
    # large final values).
    if Rng.choice((True, False)):
        Base = Rng.randint(12, 99)
    else:
        Base = Rng.randint(100, 260)
    return f"{Base}²", Decimal(Base * Base)


def _BodmasCubeRootTerm(Rng: random.Random) -> tuple[str, Decimal]:
    Root = Rng.randint(12, 85)
    return f"∛{Root ** 3}", Decimal(Root)  # perfect cube -> exact root, rule 8


def _BodmasSquareRootTerm(Rng: random.Random) -> tuple[str, Decimal]:
    Root = Rng.randint(13, 99)
    return f"√{Root ** 2}", Decimal(Root)  # perfect square -> exact root, rule 8


# 2026-12-18 (teachers' and students' complaints, via Shailesh): "the % sums
# in MM should limit to 4d x 1d maximum". The base has at most 4 digits
# (decimal digits counted) and the percent is one digit: 1% to 9%, or a round
# ten, 10% to 90% (Shailesh chose the round tens too). It covers the Add and
# Less Percentage sections and the % part of BODMAS in practice sheets, mocks
# and assessments. The Annual Competition keeps the client's own rules
# (Shailesh: "leaave the annual competition"), so annual papers (DigitPattern
# ANNUAL_COMPETITION) still use the September rules below.
PERCENT_MAX_BASE_DIGITS = 4
PERCENT_ONE_DIGIT_CHOICES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 30, 40, 50, 60, 70, 80, 90]


def IsAnnualCompetitionConfig(Config: MMConfig | None) -> bool:
    return str(getattr(Config, "DigitPattern", "") or "") == "ANNUAL_COMPETITION"


def IsOneDigitPercent(Percent: Decimal) -> bool:
    return Percent == Percent.to_integral_value() and int(Percent) in PERCENT_ONE_DIGIT_CHOICES


def _BodmasPercentTerm(Rng: random.Random, Legacy: bool = False) -> tuple[str, Decimal]:
    # Rule 7: percentage is straight multiplication by the percentage --
    # "640 x 25% = 160" -- never an additive increase/decrease of the base.
    Base = Rng.randrange(220, 9200, 10)
    if Legacy:
        Percent = Rng.choice([5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 75, 80, 90])
    else:
        Percent = Rng.choice(PERCENT_ONE_DIGIT_CHOICES)
    Value = (Decimal(Base) * Decimal(Percent)) / Decimal(100)
    return f"{Base} × {Percent}%", Value


def _BodmasDecimalMultiplicationTerm(Rng: random.Random) -> tuple[str, Decimal]:
    A = _RandDecimal(Rng, 12, 96, Rng.choice([1, 2]))
    B = _RandDecimal(Rng, 3, 42, Rng.choice([1, 2]))
    return f"{_FormatBodmasNumber(A)} × {_FormatBodmasNumber(B)}", A * B


def _BodmasDecimalDivisionTerm(Rng: random.Random) -> tuple[str, Decimal]:
    # Built so the division is exact by construction (divisor and quotient are
    # each genuinely fractional -- _RandDecimal never returns a whole number --
    # and the dividend is their exact product), matching rule 5's preference
    # for exact division and rule 6's "don't round intermediate values"
    # without needing any rounding at all here.
    Divisor = _RandDecimal(Rng, 2, 45, 1)
    Quotient = _RandDecimal(Rng, 4, 60, 1)
    Dividend = Divisor * Quotient
    return f"{_FormatBodmasNumber(Dividend)} ÷ {_FormatBodmasNumber(Divisor)}", Quotient


def _BodmasBracketSumTerm(Rng: random.Random, PrimaryDigits: int, SecondaryDigits: int) -> tuple[str, Decimal]:
    # Rule 3: use brackets meaningfully. This groups two plain numbers into one
    # visible unit so the expression genuinely contains a bracketed sub-sum
    # (matching the workbook's own bracket-sum style), rather than a bracket
    # dropped in for decoration.
    X = _BodmasAnchorNumber(Rng, PrimaryDigits)
    Y = _BodmasAnchorNumber(Rng, SecondaryDigits)
    if Rng.choice((True, False)) and X != Y:
        Hi, Lo = max(X, Y), min(X, Y)
        return f"({Hi} - {Lo})", Decimal(Hi - Lo)
    return f"({X} + {Y})", Decimal(X + Y)


def _BuildBodmasQuestion(
    Config: MMConfig, Rng: random.Random, QuestionNumber: int, StageSpec: _BodmasStageSpec
) -> tuple[list[str], list[str], Decimal, dict]:
    for _Attempt in range(50):
        Terms: list[tuple[str, Decimal]] = []

        AnchorDigits = StageSpec.AnchorPrimaryDigits if QuestionNumber % 2 == 0 else StageSpec.AnchorSecondaryDigits
        AnchorValue = _BodmasAnchorNumber(Rng, AnchorDigits)
        Terms.append((str(AnchorValue), Decimal(AnchorValue)))

        MLeft, MRight, MProduct = _GenerateBodmasMultiplicationTermByDigits(
            Rng, StageSpec.MultiplicandDigits, StageSpec.MultiplierDigits
        )
        Terms.append((f"{MLeft} × {MRight}", Decimal(MProduct)))

        DividendDigits, DivisorDigits = Rng.choice(StageSpec.DivisionPatterns)
        Divisor, Quotient, Dividend = _GenerateBodmasDivisionTermByDigits(Rng, DividendDigits, DivisorDigits)
        Terms.append((f"{Dividend} ÷ {Divisor}", Decimal(Quotient)))

        HasDecimalTerm = False
        FillersUsed: list[str] = []

        # Rule 2: only offer concepts this stage has actually unlocked.
        Candidates = ["SECOND_ANCHOR", "SQUARE", "BRACKET_SUM"]
        if StageSpec.AllowCubeRoot:
            Candidates.append("CUBE_ROOT")
        if StageSpec.AllowPercentage:
            Candidates.append("PERCENT")
        if StageSpec.AllowSquareRoot:
            Candidates.append("SQUARE_ROOT")
        if StageSpec.AllowDecimal:
            Candidates.append("DECIMAL_MULT")
            Candidates.append("DECIMAL_DIV")
        Rng.shuffle(Candidates)

        # Rule 1: not every allowed concept has to appear -- randomly combine a
        # suitable subset. Rule 4: stay within the workbook's readability cap
        # (_BodmasPayload enforces <=7 raw numbers; tracked here too so we do
        # not even attempt an over-budget candidate).
        for Candidate in Candidates:
            if len(FillersUsed) >= 3:
                break
            if Rng.random() >= 0.6:
                continue

            if Candidate == "SECOND_ANCHOR":
                Value2 = _BodmasAnchorNumber(Rng, StageSpec.AnchorSecondaryDigits)
                Text, Value = str(Value2), Decimal(Value2)
            elif Candidate == "SQUARE":
                Text, Value = _BodmasSquareTerm(Rng)
            elif Candidate == "BRACKET_SUM":
                Text, Value = _BodmasBracketSumTerm(Rng, StageSpec.AnchorPrimaryDigits, StageSpec.AnchorSecondaryDigits)
            elif Candidate == "CUBE_ROOT":
                Text, Value = _BodmasCubeRootTerm(Rng)
            elif Candidate == "PERCENT":
                Text, Value = _BodmasPercentTerm(Rng, Legacy=IsAnnualCompetitionConfig(Config))
            elif Candidate == "SQUARE_ROOT":
                Text, Value = _BodmasSquareRootTerm(Rng)
            elif Candidate == "DECIMAL_MULT":
                Text, Value = _BodmasDecimalMultiplicationTerm(Rng)
            elif Candidate == "DECIMAL_DIV":
                Text, Value = _BodmasDecimalDivisionTerm(Rng)
            else:
                continue

            CandidateCost = _BodmasRawNumberCount([Text])
            CurrentCost = _BodmasRawNumberCount([Unit for Unit, _ in Terms])
            if CurrentCost + CandidateCost > 7:
                continue

            Terms.append((Text, Value))
            FillersUsed.append(Candidate)
            if Candidate in ("PERCENT", "DECIMAL_MULT", "DECIMAL_DIV"):
                HasDecimalTerm = True

        # Rule 10: keep the final answer non-negative. Try random +/- sign
        # combinations first; an all-addition assignment is always available
        # as a guaranteed non-negative fallback (every term value is >= 0).
        CorrectAnswer: Decimal | None = None
        ChosenSigns: list[str] | None = None
        for _SignAttempt in range(40):
            Signs = ["+"] + [Rng.choice(("+", "-")) for _ in range(len(Terms) - 1)]
            Total = Decimal(0)
            for Sign, (_, Value) in zip(Signs, Terms):
                Total = Total + Value if Sign == "+" else Total - Value
            if Total >= 0:
                CorrectAnswer, ChosenSigns = Total, Signs
                break
        if CorrectAnswer is None:
            ChosenSigns = ["+"] * len(Terms)
            CorrectAnswer = sum((Value for _, Value in Terms), Decimal(0))

        if HasDecimalTerm:
            CorrectAnswer = _Quantize(CorrectAnswer, 2)

        # Terms are already atomic (multiplication/division/root/power/percent
        # all bind tighter than +/- under BODMAS), so no brackets are needed
        # around them -- only BRACKET_SUM carries its own explicit brackets.
        Units: list[str] = []
        for Index, (Sign, (Text, _Value)) in enumerate(zip(ChosenSigns, Terms)):
            if Index > 0:
                Units.append(Sign)
            Units.append(Text)

        PatternSuffix = "+".join(FillersUsed) if FillersUsed else "BASELINE"
        Pattern = f"{StageSpec.Name}_{PatternSuffix}"

        try:
            return _BodmasPayload(Units, CorrectAnswer, Pattern, StageSpec.StageTag)
        except ValueError:
            continue

    raise ValueError(
        f"MM BODMAS lesson {Config.LessonNumber}: could not build a valid expression within the "
        f"workbook's 7-raw-number readability limit after 50 attempts (stage={StageSpec.Name})"
    )


def GenerateBodmas(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    LessonNumber = int(Config.LessonNumber or 1)
    StageSpec = _BodmasStageForLesson(LessonNumber)
    return _BuildBodmasQuestion(Config, Rng, QuestionNumber, StageSpec)


def _NumericDigitCount(Value: Decimal) -> int:
    return len("".join(Character for Character in format(Value, "f") if Character.isdigit()))


def _TrimmedNumericDigitCount(Value: Decimal) -> int:
    """Digit count AFTER stripping insignificant trailing decimal zeros --
    unlike _NumericDigitCount above, which counts every digit character
    literally (so "1250.00" would wrongly count as 6 digits, not 4). Mirrors
    _AsDisplayNumber's own normalization (int when whole, else normalize())
    so this always matches what the student is actually shown/asked to
    type."""
    Normalized = Value.to_integral_value() if Value == Value.to_integral_value() else Value.normalize()
    return len("".join(Character for Character in format(Normalized, "f") if Character.isdigit()))


def GeneratePercentageAddLess(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    Band = _LessonBand(Config)
    BaseRanges = {
        1: (100, 750),
        2: (250, 1500),
        3: (500, 3000),
        4: (750, 7000),
        5: (1000, 15000),
        6: (1500, 25000),
    }
    BaseMin, BaseMax = BaseRanges.get(Band, (100, 750))

    ActiveSectionTitle = ""
    if isinstance(Config.GeneratorConfig, dict) and isinstance(Config.GeneratorConfig.get("activeSection"), dict):
        ActiveSectionTitle = str(Config.GeneratorConfig.get("activeSection", {}).get("sectionTitle") or Config.GeneratorConfig.get("activeSection", {}).get("title") or "")
    TitleText = f" {ActiveSectionTitle or Config.DpsTitle} ".lower()
    if "less" in TitleText and "add" not in TitleText:
        Operator = "-%"
    elif "add" in TitleText and "less" not in TitleText:
        Operator = "×%"
    else:
        Operator = Rng.choice(["×%", "-%"])

    Legacy = IsAnnualCompetitionConfig(Config)
    if not Legacy:
        return _GenerateOneDigitPercentage(Config, Rng, Stage, Band, BaseMin, BaseMax, Operator)

    if Operator == "-%":
        PercentChoices = [5, 8, 10, 12, 15, 18, 20, 22, 25, 30, 35, 40, 45, 50]
    elif Stage in {"WARM_UP", "STANDARD"}:
        PercentChoices = [5, 10, 15, 20, 25, 30, 40, 50]
    elif Stage == "MIXED_STEP":
        PercentChoices = [5, 8, 10, 12, 15, 18, 20, 22, 25, 30, 35, 45, 50]
    else:
        PercentChoices = [5, 7.5, 10, 12.5, 15, 17.5, 20, 25, 30, 35, 40, 45, 50, 60, 70]

    LakhCap = Decimal("100000")
    # Shailesh, 2026-09-15: "the mm add/less percentage problem also needs
    # to be addressed for the competition that is across both the flows
    # official and practice" -- final answers must never exceed 5 TOTAL
    # digits (integer + decimal digits combined, trailing zeros excluded).
    # This generator is the single shared implementation behind DPS,
    # Assessment, Mock Exam, and Annual Competition (both official and
    # practice), all of which call it via GenerateMmQuestionSet, so one fix
    # here covers every flow.
    MaxTotalDigits = 5
    Base = Decimal(0)
    Percent = Decimal(0)
    CorrectAnswer = Decimal(0)
    for Attempt in range(60):
        Percent = Decimal(str(Rng.choice(PercentChoices)))
        if Operator == "-%":
            # Less Percentage must use whole-number base and whole-number percent.
            Step = 10 if BaseMax >= 1000 else 1
            Base = Decimal(Rng.randrange(BaseMin, BaseMax + 1, Step))
            Percent = Decimal(int(Percent))
        else:
            if Band >= 3 and Rng.random() < 0.45:
                Base = _RandDecimal(Rng, BaseMin, min(BaseMax, 9999), 2)
            else:
                Step = 10 if BaseMax >= 1000 else 1
                Base = Decimal(Rng.randrange(BaseMin, min(BaseMax, 999999) + 1, Step))

        if Operator == "×%" and _NumericDigitCount(Base) > 6:
            continue
        if Operator == "-%" and (Base != Base.to_integral_value() or Percent != Percent.to_integral_value()):
            continue

        PercentValue = Base * Percent / Decimal(100)
        CorrectAnswer = PercentValue if Operator == "×%" else Base - PercentValue
        CorrectAnswer = _Quantize(CorrectAnswer, 2)
        if Decimal(0) <= CorrectAnswer <= LakhCap and _TrimmedNumericDigitCount(CorrectAnswer) <= MaxTotalDigits:
            break
    else:
        # Fallback (all 60 attempts rejected -- vanishingly rare given the
        # ranges/percent choices above, but must still respect the same
        # 5-digit cap deterministically). min(BaseMax, 9999) at 10% keeps
        # this within 5 digits for every band currently defined; if a
        # future band ever pushes BaseMax high enough to break that, this
        # fallback would need its own explicit clamp.
        Percent = Decimal("10")
        Base = Decimal(min(BaseMax, 9999))
        CorrectAnswer = _Quantize(Base * Percent / Decimal(100) if Operator == "×%" else Base - (Base * Percent / Decimal(100)), 2)

    return [_AsDisplayNumber(Base), _AsDisplayNumber(Percent)], ["", Operator], CorrectAnswer, {
        "percentage_mode": "ADD_PERCENTAGE" if Operator == "×%" else "LESS_PERCENTAGE",
        "base_amount": _AsDisplayNumber(Base),
        "percentage_operator": Operator,
        "percentage_workbook_rule": "BASE_TIMES_PERCENT" if Operator == "×%" else "BASE_MINUS_PERCENT_OF_BASE",
        "lakh_range_cap": int(LakhCap),
        "two_part_only": True,
        "lesson_band": Band,
        "add_percentage_max_numeric_digits": 6 if Operator == "×%" else None,
        "less_percentage_whole_numbers_only": Operator == "-%",
        "correct_answer_max_total_digits": MaxTotalDigits,
    }


def _PercentagePayload(Base: Decimal, Percent: Decimal, Operator: str, CorrectAnswer: Decimal, Band: int, LakhCap: Decimal, MaxTotalDigits: int, OneDigitRule: bool) -> tuple[list[int | float], list[str], Decimal, dict]:
    Metadata = {
        "percentage_mode": "ADD_PERCENTAGE" if Operator == "×%" else "LESS_PERCENTAGE",
        "base_amount": _AsDisplayNumber(Base),
        "percentage_operator": Operator,
        "percentage_workbook_rule": "BASE_TIMES_PERCENT" if Operator == "×%" else "BASE_MINUS_PERCENT_OF_BASE",
        "lakh_range_cap": int(LakhCap),
        "two_part_only": True,
        "lesson_band": Band,
        "add_percentage_max_numeric_digits": (PERCENT_MAX_BASE_DIGITS if OneDigitRule else 6) if Operator == "×%" else None,
        "less_percentage_whole_numbers_only": Operator == "-%",
        "correct_answer_max_total_digits": MaxTotalDigits,
    }
    if OneDigitRule:
        Metadata["percentage_rule"] = "BASE_4D_PERCENT_1D"
    return [_AsDisplayNumber(Base), _AsDisplayNumber(Percent)], ["", Operator], CorrectAnswer, Metadata


def _OneDigitPercentChoices(Operator: str, Stage: str) -> list[int]:
    """1% to 9% and the round tens (2026-12-18). Warm-up sums keep to the
    friendlier ones; Less keeps to 50% at most, as before."""
    if Stage in {"WARM_UP", "STANDARD"}:
        Choices = [2, 4, 5, 10, 20, 30, 40, 50]
    elif Stage == "MIXED_STEP":
        Choices = [2, 3, 4, 5, 6, 8, 10, 20, 30, 40, 50, 60]
    else:
        Choices = list(PERCENT_ONE_DIGIT_CHOICES)
    if Operator == "-%":
        Choices = [Value for Value in Choices if Value <= 50]
    return Choices


def _GenerateOneDigitPercentage(Config: MMConfig, Rng: random.Random, Stage: str, Band: int, BaseMin: int, BaseMax: int, Operator: str) -> tuple[list[int | float], list[str], Decimal, dict]:
    """Base x percent (Add) or base - percent of base (Less) with a base of at
    most 4 digits (decimal digits counted) and a one-digit percent
    (2026-12-18). The percent of the base is exact to 2 decimal places, so the
    answer a child works out is never rounded; the answer keeps the
    September cap of 5 digits."""
    LakhCap = Decimal("100000")
    MaxTotalDigits = 5
    WholeMax = min(BaseMax, 9999)
    WholeMin = min(BaseMin, WholeMax)
    Choices = _OneDigitPercentChoices(Operator, Stage)
    for _Attempt in range(80):
        Percent = Decimal(Rng.choice(Choices))
        if Operator == "×%" and Band >= 3 and Rng.random() < 0.45:
            # Decimal bases: 4 digits in all, 3 whole + 1 decimal or 2 + 2.
            if Rng.random() < 0.5:
                Base = Decimal(Rng.randint(1000, 9999)) / Decimal(10)
            else:
                Base = Decimal(Rng.randint(1000, 9999)) / Decimal(100)
        else:
            Step = 10 if WholeMax >= 1000 else 1
            Base = Decimal(Rng.randrange(WholeMin, WholeMax + 1, Step))
        if _TrimmedNumericDigitCount(Base) > PERCENT_MAX_BASE_DIGITS:
            continue
        PercentValue = Base * Percent / Decimal(100)
        if PercentValue != PercentValue.quantize(Decimal("0.01")):
            continue
        CorrectAnswer = PercentValue if Operator == "×%" else Base - PercentValue
        CorrectAnswer = _Quantize(CorrectAnswer, 2)
        if Decimal(0) <= CorrectAnswer <= LakhCap and _TrimmedNumericDigitCount(CorrectAnswer) <= MaxTotalDigits:
            return _PercentagePayload(Base, Percent, Operator, CorrectAnswer, Band, LakhCap, MaxTotalDigits, True)
    # Vanishingly rare: a safe whole-number sum within every limit.
    Base, Percent = Decimal(min(WholeMax, 2500)), Decimal(10)
    PercentValue = Base * Percent / Decimal(100)
    CorrectAnswer = _Quantize(PercentValue if Operator == "×%" else Base - PercentValue, 2)
    return _PercentagePayload(Base, Percent, Operator, CorrectAnswer, Band, LakhCap, MaxTotalDigits, True)


def GeneratePercentageValue(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    # Percentage calculation format (for example, "25% of 800") is currently
    # disabled for MM because the workbook convention for active percentage
    # sheets is Add/Less Percentage only: base × percent% or base - percent%.
    # Keep this safe fallback so old/ambiguous concept routing cannot leak
    # percentage-calculation questions into Add/Less Percentage sheets.
    return GeneratePercentageAddLess(Config, Rng, QuestionNumber)


def GeneratePercentageIncreaseDecrease(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    return GeneratePercentageAddLess(Config, Rng, QuestionNumber)


def _MoneyRange(Config: MMConfig, Stage: str) -> tuple[int, int]:
    Band = _LessonBand(Config)
    BaseRanges = {
        1: (1000, 6000),
        2: (1500, 10000),
        3: (2500, 15000),
        4: (5000, 30000),
        5: (7500, 40000),
        6: (10000, 45000),
    }
    Minimum, Maximum = BaseRanges.get(Band, (1000, 6000))
    return Minimum, min(Maximum, 50000)


def _CleanMoney(Value: Decimal) -> Decimal:
    return _Quantize(Value, 2)


def _FinancialPercentChoices(Config: MMConfig, Stage: str) -> list[Decimal]:
    if Stage in {"WARM_UP", "STANDARD"}:
        Choices = [5, 10, 15, 20, 25, 30]
    elif Stage == "MIXED_STEP":
        Choices = [5, 8, 10, 12, 15, 18, 20, 22, 25, 30]
    elif Stage == "ADVANCED":
        Choices = [2.5, 5, 7.5, 10, 12.5, 15, 18, 20, 25, 30, 35]
    else:
        Choices = [1, 2.5, 5, 7.5, 10, 12.5, 15, 17.5, 20, 25, 30, 35, 40]
    return [Decimal(str(Value)) for Value in Choices]


def _FinancialMode(Config: MMConfig, QuestionNumber: int) -> str:
    Text = f" {Config.DpsTitle} ".lower()
    if "selling price" in Text:
        return "FIND_SELLING_PRICE"
    if "cost price" in Text:
        return "FIND_COST_PRICE"
    if "profit" in Text and "loss" not in Text:
        return "PROFIT"
    if "loss" in Text and "profit" not in Text:
        return "LOSS"
    return "PROFIT" if QuestionNumber % 2 == 1 else "LOSS"


def _ProfitLossVariant(Config: MMConfig, QuestionNumber: int) -> str:
    Text = f" {Config.DpsTitle} ".lower()
    HasProfit = "profit" in Text
    HasLoss = "loss" in Text

    if HasProfit and not HasLoss:
        Sequence = ["PROFIT", "PROFIT_PERCENT"]
    elif HasLoss and not HasProfit:
        Sequence = ["LOSS", "LOSS_PERCENT"]
    else:
        # A generic Profit/Loss section must cover all four workbook variants
        # instead of alternating only Profit and Loss %.
        Sequence = ["PROFIT", "PROFIT_PERCENT", "LOSS", "LOSS_PERCENT"]

    return Sequence[(QuestionNumber - 1) % len(Sequence)]


def GenerateProfitLoss(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    Minimum, Maximum = _MoneyRange(Config, Stage)
    Percent = Rng.choice(_FinancialPercentChoices(Config, Stage))
    Variant = _ProfitLossVariant(Config, QuestionNumber)
    IsLoss = Variant.startswith("LOSS")

    CostPrice = Decimal(0)
    SellingPrice = Decimal(0)
    for _ in range(40):
        Percent = Rng.choice(_FinancialPercentChoices(Config, Stage))
        EffectiveMaximum = Maximum
        if not IsLoss:
            EffectiveMaximum = min(EffectiveMaximum, int(Decimal(50000) / (Decimal(1) + Percent / Decimal(100))))
        CostPrice = Decimal(Rng.randrange(Minimum, max(Minimum, EffectiveMaximum) + 1, 25))
        Change = _CleanMoney(CostPrice * Percent / Decimal(100))
        SellingPrice = _CleanMoney(CostPrice - Change) if IsLoss else _CleanMoney(CostPrice + Change)
        if CostPrice <= Decimal(50000) and SellingPrice <= Decimal(50000):
            break

    Change = _CleanMoney(abs(SellingPrice - CostPrice))

    if Variant == "LOSS":
        CorrectAnswer = Change
        QuestionText = "Find Loss"
        AnswerKind = "LOSS"
    elif Variant == "LOSS_PERCENT":
        CorrectAnswer = Percent
        QuestionText = "Find Loss %"
        AnswerKind = "LOSS_PERCENT"
    elif Variant == "PROFIT_PERCENT":
        CorrectAnswer = Percent
        QuestionText = "Find Profit %"
        AnswerKind = "PROFIT_PERCENT"
    else:
        CorrectAnswer = Change
        QuestionText = "Find Profit"
        AnswerKind = "PROFIT"

    return [_AsDisplayNumber(CostPrice), _AsDisplayNumber(SellingPrice)], ["Cost Price", "Selling Price"], _CleanMoney(CorrectAnswer), {
        "financial_mode": "LOSS" if IsLoss else "PROFIT",
        "answer_kind": AnswerKind,
        "question_text": QuestionText,
        "cost_price": _AsDisplayNumber(CostPrice),
        "selling_price": _AsDisplayNumber(SellingPrice),
        "percentage": _AsDisplayNumber(Percent),
        "money_cap": 50000,
    }


def GenerateFindSellingPrice(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    Minimum, Maximum = _MoneyRange(Config, Stage)
    IsLoss = "loss" in f" {Config.DpsTitle} ".lower() or ("profit" not in f" {Config.DpsTitle} ".lower() and QuestionNumber % 2 == 0)

    CostPrice = Decimal(0)
    SellingPrice = Decimal(0)
    Percent = Decimal(0)
    for _ in range(40):
        Percent = Rng.choice(_FinancialPercentChoices(Config, Stage))
        EffectiveMaximum = Maximum
        if not IsLoss:
            EffectiveMaximum = min(EffectiveMaximum, int(Decimal(50000) / (Decimal(1) + Percent / Decimal(100))))
        CostPrice = Decimal(Rng.randrange(Minimum, max(Minimum, EffectiveMaximum) + 1, 25))
        SellingPrice = _CleanMoney(CostPrice - (CostPrice * Percent / Decimal(100))) if IsLoss else _CleanMoney(CostPrice + (CostPrice * Percent / Decimal(100)))
        if CostPrice <= Decimal(50000) and SellingPrice <= Decimal(50000):
            break

    PercentLabel = "Loss %" if IsLoss else "Profit %"
    return [_AsDisplayNumber(CostPrice), _AsDisplayNumber(Percent)], ["Cost Price", PercentLabel], SellingPrice, {
        "financial_mode": "FIND_SELLING_PRICE",
        "question_text": "Find Selling Price",
        "cost_price": _AsDisplayNumber(CostPrice),
        "percentage": _AsDisplayNumber(Percent),
        "percentage_type": PercentLabel,
        "selling_price_cap": 50000,
    }


def GenerateFindCostPrice(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    Minimum, Maximum = _MoneyRange(Config, Stage)
    Percent = Rng.choice(_FinancialPercentChoices(Config, Stage))
    CostPrice = Decimal(Rng.randrange(Minimum, Maximum + 1, 25))
    IsLoss = "loss" in f" {Config.DpsTitle} ".lower() or ("profit" not in f" {Config.DpsTitle} ".lower() and QuestionNumber % 2 == 0)
    SellingPrice = _CleanMoney(CostPrice - (CostPrice * Percent / Decimal(100))) if IsLoss else _CleanMoney(CostPrice + (CostPrice * Percent / Decimal(100)))
    if SellingPrice > Decimal(50000):
        SellingPrice = Decimal(50000)
        if IsLoss:
            CostPrice = _CleanMoney(SellingPrice / (Decimal(1) - (Percent / Decimal(100))))
        else:
            CostPrice = _CleanMoney(SellingPrice / (Decimal(1) + (Percent / Decimal(100))))
    PercentLabel = "Loss %" if IsLoss else "Profit %"
    return [_AsDisplayNumber(SellingPrice), _AsDisplayNumber(Percent)], ["Selling Price", PercentLabel], _CleanMoney(CostPrice), {
        "financial_mode": "FIND_COST_PRICE",
        "question_text": "Find Cost Price",
        "selling_price": _AsDisplayNumber(SellingPrice),
        "percentage": _AsDisplayNumber(Percent),
        "percentage_type": PercentLabel,
        "money_cap": 50000,
    }





# 2026-12-18 (teachers' and students' complaints, via Shailesh): "For MM 2 to 4
# digits max and if it is decimal number too ensure including decimal it should
# not go beyond 4 digits". The number given has 2 to 4 digits (decimal digits
# counted), and bigger numbers are doubled fewer times so the answer never has
# more than 5 digits (Shailesh, option 1). Was 10-50 doubled 8-12 times (up to
# 102,400).
SKILL_STACKER_MIN_GIVEN_DIGITS = 2
SKILL_STACKER_MAX_GIVEN_DIGITS = 4
SKILL_STACKER_MAX_ANSWER_DIGITS = 5
SKILL_STACKER_TIMES_LIMITS = (3, 12)
# per band: (lowest ADD, highest ADD, fewest times, most times)
_SKILL_STACKER_BANDS = {
    "SMALL": (10, 99, 8, 12),
    "MEDIUM": (100, 999, 5, 10),
    "LARGE": (1000, 9999, 3, 7),
}


def SkillStackerDigits(Value) -> int:
    """Digits as the student sees the number: whole and decimal digits,
    trailing decimal zeros dropped."""
    Number = Decimal(str(Value))
    Number = Number.to_integral_value() if Number == Number.to_integral_value() else Number.normalize()
    return len("".join(Character for Character in format(abs(Number), "f") if Character.isdigit()))


def _SkillStackerAnswer(AddValue, Times: int) -> Decimal:
    return Decimal(str(AddValue)) * (Decimal(2) ** (int(Times) - 1))


def _SkillStackerMagnitudeBand(Config: MMConfig, QuestionNumber: int) -> str:
    """Questions 1-2 give a 2-digit number, 3-4 a 3-digit number and 5 a
    4-digit number (five sums per Skill Stacker section)."""
    NormalizedQuestionNumber = max(1, min(5, int(QuestionNumber or 1)))
    Pattern = ["SMALL", "SMALL", "MEDIUM", "MEDIUM", "LARGE"]
    return Pattern[NormalizedQuestionNumber - 1]


def _SkillStackerTimesThatFit(AddValue: int, Band: str) -> list[int]:
    _, _, FewestTimes, MostTimes = _SKILL_STACKER_BANDS[Band]
    return [
        Times for Times in range(MostTimes, FewestTimes - 1, -1)
        if SkillStackerDigits(_SkillStackerAnswer(AddValue, Times)) <= SKILL_STACKER_MAX_ANSWER_DIGITS
    ]


def _SkillStackerPairFromBand(PairSlot: int, Band: str) -> tuple[int, int]:
    """A deterministic ADD/TIMES pair for the band: ADD spread across the
    band's range by the slot, then the most doublings that keep the answer
    within 5 digits, stepping down with the slot for variety."""
    Lowest, Highest, _, _ = _SKILL_STACKER_BANDS[Band]
    Span = Highest - Lowest + 1
    AddValue = Lowest + ((PairSlot * 37 + 11) % Span)
    Fits = _SkillStackerTimesThatFit(AddValue, Band)
    Times = Fits[(PairSlot // 3) % min(len(Fits), 3)]
    return AddValue, Times


def _SkillStackerUniquePair(Config: MMConfig, QuestionNumber: int) -> tuple[int, int]:
    """Return a deterministic ADD/TIMES pair for Skill Stacker.

    Hard rules (2026-12-18):
    - ADD has 2 to 4 digits: questions 1-2 two digits, 3-4 three, 5 four.
    - The answer never has more than 5 digits; bigger numbers are doubled
      fewer times (TIMES 3-12).
    - Question numbers are intentionally capped to 1–5 because every Skill
      Stacker section is limited to exactly five sums.
    - Pair selection includes lesson, DPS, section, and question slot so the five
      rows inside a sheet stay unique and sheets vary.
    """
    LessonNumber = max(1, min(30, int(Config.LessonNumber or 1)))
    DpsNumber = max(1, min(5, int(Config.DpsNumber or 1)))
    SectionNumber = 1
    if isinstance(Config.GeneratorConfig, dict):
        ActiveSection = Config.GeneratorConfig.get("activeSection")
        if isinstance(ActiveSection, dict):
            try:
                SectionNumber = max(1, int(ActiveSection.get("sectionNumber") or ActiveSection.get("order") or 1))
            except Exception:
                SectionNumber = 1

    NormalizedQuestionNumber = max(1, min(5, int(QuestionNumber or 1)))
    WorkbookSlot = ((LessonNumber - 1) * 25) + ((DpsNumber - 1) * 5) + (NormalizedQuestionNumber - 1)
    SectionOffset = (SectionNumber - 1) * 150
    PairSlot = WorkbookSlot + SectionOffset
    Band = _SkillStackerMagnitudeBand(Config, NormalizedQuestionNumber)

    return _SkillStackerPairFromBand(PairSlot, Band)


MM_SKILL_DRILL_SECTION_SIZE = 5


def UsesWorkbookShapes(Config: MMConfig) -> bool:
    """21 Dec 2026 (Shailesh): MM Skill Stacker and Concept Drill follow the
    workbook sums exactly (app.question_engine.workbook_skill_drill).
    Annual Competition papers keep their own rules."""
    return Workbook.IsWorkbookShapeConfig(Config.LevelCode, Config.DigitPattern)


def _WorkbookGeneratorConfig(Config: MMConfig) -> dict:
    return Config.GeneratorConfig if isinstance(Config.GeneratorConfig, dict) else {}


def GenerateSkillStacker(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    if UsesWorkbookShapes(Config):
        Shape = Workbook.AddTimesShapeFor(Config.LevelCode, Config.LessonNumber, Config.DpsNumber, QuestionNumber,
                                          MM_SKILL_DRILL_SECTION_SIZE, _WorkbookGeneratorConfig(Config), Config.Seed)
        if Shape is not None:
            AddValue, Times, CorrectAnswer, Places = Workbook.MakeAddTimes(Shape, Rng)
            return [Workbook.DisplayNumber(AddValue, Places), Times], ["Add", "Times"], CorrectAnswer, {
                "question_text": "Concept Drill" if Shape.Method == Workbook.ABACUS else "Skill Stacker",
                "skill_stacker_method": Shape.Method,
                "workbook_shape": f"L{Shape.Lesson} DPS{Shape.Dps} {Shape.Add} x {Shape.Times}",
            }
    AddValue, Times = _SkillStackerUniquePair(Config, QuestionNumber)
    CorrectAnswer = _SkillStackerAnswer(AddValue, Times)
    return [AddValue, Times], ["Add", "Times"], CorrectAnswer, {
        "question_text": "Skill Stacker",
        "skill_stacker_mode": "REPEATED_DOUBLING_ACCUMULATION",
        "skill_stacker_uniqueness": "LESSON_DPS_QUESTION_PAIR_POOL",
    }

def _ConceptDrillRanges(Config: MMConfig, Stage: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """Return MM-wide Concept Drill ranges.

    Concept Drill is an abacus repeated-less drill. FROM must remain 4D–5D,
    and every generated pair must support between 10 to 17 repeated LESS steps.
    """
    FromRange = (1000, 99999)
    LessRanges = {
        "WARM_UP": (90, 450),
        "STANDARD": (150, 900),
        "MIXED_STEP": (250, 1800),
        "ADVANCED": (400, 3500),
        "CHALLENGE": (750, 7500),
    }
    return FromRange, LessRanges.get(Stage, (150, 900))


def _ConceptDrillUniquePair(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[int, int, int]:
    """Return a workbook-safe FROM/LESS pair and StepCount for 10-17 steps.

    Hard rules:
    - FROM is always 4D–5D.
    - LESS is positive.
    - Answer is the remainder: FROM % LESS.
    - Number of subtraction steps is exactly StepCount (between 10 and 17).
    """
    Stage = DifficultyStage(QuestionNumber - 1)
    (FromMin, FromMax), (LessMin, LessMax) = _ConceptDrillRanges(Config, Stage)

    LessonNumber = max(1, min(30, int(Config.LessonNumber or 1)))
    DpsNumber = max(1, min(5, int(Config.DpsNumber or 1)))
    NormalizedQuestionNumber = max(1, min(5, int(QuestionNumber or 1)))
    WorkbookSlot = ((LessonNumber - 1) * 25) + ((DpsNumber - 1) * 5) + (NormalizedQuestionNumber - 1)

    for Attempt in range(80):
        StepCount = Rng.randint(10, 17)
        LessValue = Rng.randint(LessMin, LessMax)
        LessValue = max(1, min(LessValue, (FromMax - 1) // StepCount))

        MinimumAnswer = max(0, FromMin - (LessValue * StepCount))
        MaximumAnswer = min(LessValue - 1, FromMax - (LessValue * StepCount))
        if MaximumAnswer < MinimumAnswer:
            continue

        AnswerSpan = MaximumAnswer - MinimumAnswer + 1
        AnswerValue = MinimumAnswer + ((WorkbookSlot * 97 + Attempt * 31 + Rng.randint(0, max(0, AnswerSpan - 1))) % AnswerSpan)
        FromValue = (LessValue * StepCount) + AnswerValue
        if 1000 <= FromValue <= 99999 and 0 <= AnswerValue < LessValue:
            return FromValue, LessValue, StepCount

    SafeStepCount = 10 + ((WorkbookSlot * 13) % 8)
    SafeLessValue = 300 + ((WorkbookSlot * 37) % 700)
    SafeAnswerValue = 0 + ((WorkbookSlot * 53) % SafeLessValue)
    SafeFromValue = (SafeLessValue * SafeStepCount) + SafeAnswerValue
    if SafeFromValue < 1000:
        SafeFromValue += 1000
    if SafeFromValue > 99999:
        SafeFromValue = 99999
        SafeLessValue = 99999 // SafeStepCount
        SafeAnswerValue = SafeFromValue - (SafeLessValue * SafeStepCount)
    return SafeFromValue, SafeLessValue, SafeStepCount


def GenerateConceptDrill(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    if UsesWorkbookShapes(Config):
        Shape = Workbook.FromLessShapeFor(Config.LevelCode, Config.LessonNumber, Config.DpsNumber, QuestionNumber,
                                          MM_SKILL_DRILL_SECTION_SIZE, _WorkbookGeneratorConfig(Config), Config.Seed)
        if Shape is not None:
            FromValue, LessValue, CorrectAnswer, FromPlaces, LessPlaces = Workbook.MakeFromLess(Shape, Rng)
            return [Workbook.DisplayNumber(FromValue, FromPlaces), Workbook.DisplayNumber(LessValue, LessPlaces)], ["From", "Less"], CorrectAnswer, {
                "question_text": "Concept Drill",
                "concept_drill_mode": "WORKBOOK_TAKE_AWAYS",
                "concept_drill_step_count": Workbook.TakeAways(Shape),
                "workbook_shape": f"L{Shape.Lesson} DPS{Shape.Dps} {Shape.From} / {Shape.Less}",
            }
    FromValue, LessValue, StepCount = _ConceptDrillUniquePair(Config, Rng, QuestionNumber)
    CorrectAnswer = Decimal(FromValue % LessValue)
    return [FromValue, LessValue], ["From", "Less"], CorrectAnswer, {
        "question_text": "Concept Drill",
        "concept_drill_mode": "VARIABLE_STEP_REPEATED_SUBTRACTION",
        "concept_drill_step_count": StepCount,
    }


def _AnswerPositionTitle(Config: MMConfig) -> str:
    return " ".join(f" {Config.DpsTitle} ".lower().split())


def _PowerOfTenDecimal(Position: int) -> Decimal:
    if Position >= 0:
        return Decimal(10) ** Position
    return Decimal(1) / (Decimal(10) ** abs(Position))


def _WorkbookPositionAnswer(NumberValue: int, Position: int) -> Decimal:
    """Return workbook answer for Write Number from the Given Position.

    Workbook rule:
    - Place the complete number so its first digit starts at the requested
      position on the place-value scale.
    - Example: position -2 with number 56 => 0.0056.
    - Formula: number × 10^(position - digit_count(number)).
    """
    DigitCount = len(str(abs(int(NumberValue))))
    Exponent = int(Position) - DigitCount
    if Exponent >= 0:
        return Decimal(NumberValue) * (Decimal(10) ** Exponent)
    return Decimal(NumberValue) / (Decimal(10) ** abs(Exponent))


def _WorkbookPositionDecimalPlaces(NumberValue: int, Position: int) -> int:
    DigitCount = len(str(abs(int(NumberValue))))
    Exponent = int(Position) - DigitCount
    return abs(Exponent) if Exponent < 0 else 0


def _WorkbookPositionChoices(Config: MMConfig, Stage: str) -> list[int]:
    Band = _LessonBand(Config)
    if Band <= 2:
        return [-2, -1, 0, 1, 2]
    if Band <= 4:
        return [-4, -3, -2, -1, 0, 1, 2]
    return [-5, -4, -3, -2, -1, 0, 1, 2, 3]


def _WorkbookPositionNumber(Config: MMConfig, Rng: random.Random, Stage: str) -> int:
    Band = _LessonBand(Config)
    if Stage in {"WARM_UP", "STANDARD"}:
        DigitLength = 2 if Band <= 2 else Rng.choice([2, 3])
    elif Stage == "MIXED_STEP":
        DigitLength = Rng.choice([2, 3, 4])
    elif Stage == "ADVANCED":
        DigitLength = Rng.choice([3, 4, 5])
    else:
        DigitLength = Rng.choice([3, 4, 5, 6])

    Minimum, Maximum = _DigitRange(DigitLength)
    return Rng.randint(Minimum, Maximum)



def _FirstNaturalDigitPositionFromDecimalText(ValueText: str) -> int:
    """Return the workbook position of the first non-zero/natural digit.

    Workbook scale for decimal multiplication answer placement:
    2001 -> 4, 213.5 -> 3, 2.06 -> 1, 0.351 -> 0,
    0.03 -> -1, 0.003 -> -2.
    """
    CleanText = str(ValueText).strip().replace(",", "")
    if CleanText.startswith("+") or CleanText.startswith("-"):
        CleanText = CleanText[1:]
    IntegerPart, _, DecimalPart = CleanText.partition(".")
    IntegerPart = IntegerPart or "0"
    IntegerDigits = IntegerPart.lstrip("0")
    if IntegerDigits:
        return len(IntegerDigits)

    for Index, Character in enumerate(DecimalPart):
        if Character.isdigit() and Character != "0":
            return -Index
    return 0


def _DecimalPlacementSignificantDigitCount(ValueText: str) -> int:
    """Count significant operand digits after removing decimal notation.

    Leading zeros are ignored so values such as 0.0073 count as 2D, matching
    the workbook digit-pattern convention used for decimal multiplication.
    """
    DigitsOnly = "".join(Character for Character in str(ValueText) if Character.isdigit())
    NormalizedDigits = DigitsOnly.lstrip("0")
    return len(NormalizedDigits or "0")


def _GenerateDecimalPlacementOperandForPosition(TargetPosition: int, SeedValue: int) -> str:
    """Create a compact workbook-style operand with the requested first-digit position.

    The generated value is deterministic from lesson/DPS/question seed so the
    examples vary without becoming random or repeated-looking across previews.
    Decimal multiplication answer-placement operands are capped to a maximum
    underlying 5D pattern so unsupported 6D × 2D style questions cannot appear.
    """
    FirstDigit = str((SeedValue % 8) + 1)
    SecondDigit = str(((SeedValue // 3) % 9) + 1)
    ThirdDigit = str(((SeedValue // 7) % 9) + 1)
    FourthDigit = str(((SeedValue // 11) % 9) + 1)
    MaxUnderlyingDigits = 5

    if TargetPosition >= 1:
        IntegerDigits = (FirstDigit + SecondDigit + ThirdDigit + FourthDigit + "246813579")[:TargetPosition]
        RemainingDigitSlots = max(0, MaxUnderlyingDigits - len(IntegerDigits))
        if RemainingDigitSlots == 0 or TargetPosition >= 4 and SeedValue % 2 == 0:
            return IntegerDigits
        DecimalTailLength = min(1 + (SeedValue % 3), RemainingDigitSlots)
        DecimalTail = (SecondDigit + FourthDigit + ThirdDigit + "579")[:DecimalTailLength]
        return f"{IntegerDigits}.{DecimalTail}"

    if TargetPosition == 0:
        DecimalTailLength = min(2 + (SeedValue % 3), MaxUnderlyingDigits)
        DecimalTail = (FirstDigit + ThirdDigit + SecondDigit + FourthDigit + "864")[:DecimalTailLength]
        return f"0.{DecimalTail}"

    LeadingZeros = "0" * abs(TargetPosition)
    TailLength = min(1 + (SeedValue % 3), MaxUnderlyingDigits)
    Tail = (FirstDigit + SecondDigit + ThirdDigit + FourthDigit + "975")[:TailLength]
    return f"0.{LeadingZeros}{Tail}"


def _DecimalMultiplicationPlacementOperands(Config: MMConfig, QuestionNumber: int) -> tuple[str, str, int]:
    """Generate workbook-aligned answer-placement operands.

    The answer is not product decimal places. It is the sum of the workbook
    first-natural-digit positions of both operands.
    """
    LessonNumber = max(1, int(Config.LessonNumber or 1))
    DpsNumber = max(1, int(Config.DpsNumber or 1))
    Slot = ((LessonNumber - 1) * 5 * 10) + ((DpsNumber - 1) * 10) + max(1, QuestionNumber)
    WorkbookPairs = [
        (1, -2),    # 2.2 × 0.004 -> -1
        (-2, -3),  # 0.001 × 0.0009 -> -5
        (4, -2),   # 2001 × 0.003 -> 2
        (0, 0),     # 0.351 × 0.2 -> 0
        (3, -2),   # 213.5 × 0.0022 -> 1
        (-2, -2),  # 0.0031 × 0.002 -> -4
        (0, 1),     # 0.1023 × 4 -> 1
        (1, -2),
        (-1, -3),
        (2, -2),
    ]
    LeftPosition, RightPosition = WorkbookPairs[(QuestionNumber - 1) % len(WorkbookPairs)]
    if (LessonNumber + DpsNumber + QuestionNumber) % 4 == 0:
        LeftPosition, RightPosition = RightPosition, LeftPosition

    LeftText = _GenerateDecimalPlacementOperandForPosition(LeftPosition, Slot + 17)
    RightText = _GenerateDecimalPlacementOperandForPosition(RightPosition, Slot + 43)
    CorrectPosition = _FirstNaturalDigitPositionFromDecimalText(LeftText) + _FirstNaturalDigitPositionFromDecimalText(RightText)
    return LeftText, RightText, CorrectPosition

def GenerateAnswerPosition(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    """Generate workbook-specific position/placement questions.

    This covers separate MM workbook concepts:
    - Find the Position of the First Natural Number
    - Write the Number from the Given Position
    - Decimal Multiplication Answer Position / Answer Placement

    Each branch is concept-specific so a multiplication/division or equation
    routing change cannot leak into the position workbook task.
    """
    Title = _AnswerPositionTitle(Config)
    Stage = DifficultyStage(QuestionNumber - 1)

    if "write" in Title and "given position" in Title:
        PositionChoices = _WorkbookPositionChoices(Config, Stage)
        # Normal DPS sheets keep a workbook-style spread, but competition mocks
        # repeatedly sample the challenge row from short batches. Use the seeded
        # generator in that mode so mocks do not keep landing on one position.
        Position = PositionChoices[(QuestionNumber - 1) % len(PositionChoices)]
        if Config.GeneratorConfig.get("source") == "MM_COMPETITION_SECTION_LOCKED_GENERATOR" or Rng.random() < 0.35:
            Position = Rng.choice(PositionChoices)

        NumberValue = _WorkbookPositionNumber(Config, Rng, Stage)
        CorrectAnswer = _WorkbookPositionAnswer(NumberValue, Position)
        CorrectAnswer = _Quantize(CorrectAnswer, _WorkbookPositionDecimalPlaces(NumberValue, Position))

        return [Position, NumberValue], ["Position", "Number"], CorrectAnswer, {
            "question_text": "Write the Number from the Given Position",
            "answer_position_mode": "WRITE_NUMBER_FROM_GIVEN_POSITION_TABLE",
            "source_number": str(NumberValue),
            "position": Position,
            "position_number_table": True,
            "workbook_display": "POSITION_NUMBER_TABLE",
        }

    if "decimal" in Title or "answer placement" in Title or "answer position" in Title:
        LeftText, RightText, CorrectPosition = _DecimalMultiplicationPlacementOperands(Config, QuestionNumber)
        QuestionText = f"{LeftText} × {RightText} = ?"
        return [LeftText, RightText], ["", "×"], Decimal(CorrectPosition), {
            "question_text": QuestionText,
            "answer_position_mode": "DECIMAL_MULTIPLICATION_PLACEMENT",
            "left_position": _FirstNaturalDigitPositionFromDecimalText(LeftText),
            "right_position": _FirstNaturalDigitPositionFromDecimalText(RightText),
        }

    def _FirstNaturalUniqueNumber(Config: MMConfig, QuestionNumber: int) -> str:
        """Create a deterministic, workbook-style non-repeating number.

        The workbook treats this concept as repeated place-value recognition, so
        students should not see the same source number again in later DPS sheets.
        The slot formula below gives each lesson/DPS/question a stable unique
        source value while cycling through positive, zero, and negative position
        bands from the workbook.
        """
        LessonNumber = max(1, min(30, int(Config.LessonNumber or 1)))
        DpsNumber = max(1, min(5, int(Config.DpsNumber or 1)))
        Slot = ((LessonNumber - 1) * 5 * 10) + ((DpsNumber - 1) * 10) + max(1, QuestionNumber)
        PositionCycle = [1, 2, -2, -1, 3, 0, -3, 2, -4, 1]
        TargetPosition = PositionCycle[(Slot - 1) % len(PositionCycle)]
        Offset = Slot * 37
        UniqueSuffix = f"{Slot:04d}"

        if TargetPosition >= 1:
            Minimum = 10 ** (TargetPosition - 1)
            Maximum = (10 ** TargetPosition) - 1
            IntegerValue = Minimum + (Offset % (Maximum - Minimum + 1))
            return f"{IntegerValue}.{UniqueSuffix}"

        FirstDigit = 1 + (Offset % 9)
        if TargetPosition == 0:
            return f"0.{FirstDigit}{UniqueSuffix}"

        LeadingZeros = abs(TargetPosition)
        return f"0.{('0' * LeadingZeros)}{FirstDigit}{UniqueSuffix}"

    NumberText = _FirstNaturalUniqueNumber(Config, QuestionNumber)

    def _FirstNaturalPosition(ValueText: str) -> int:
        CleanValue = str(ValueText).strip().replace(",", "")
        IntegerPart, _, DecimalPart = CleanValue.partition(".")
        IntegerDigits = IntegerPart.lstrip("+-") or "0"
        if any(Char != "0" for Char in IntegerDigits):
            return len(IntegerDigits.lstrip("0"))
        LeadingDecimalZeros = 0
        for Char in DecimalPart:
            if Char == "0":
                LeadingDecimalZeros += 1
                continue
            if Char.isdigit():
                return -LeadingDecimalZeros
        return 0

    CorrectAnswer = Decimal(_FirstNaturalPosition(NumberText))
    return [NumberText], ["Number"], CorrectAnswer, {
        "question_text": "",
        "answer_position_mode": "FIRST_NATURAL_NUMBER_POSITION",
        "source_number": NumberText,
        "workbook_display": "FIRST_NATURAL_NUMBER_CARD",
    }


def GenerateSimpleInterest(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    PrincipalRanges = {
        "WARM_UP": (1000, 12000),
        "STANDARD": (2500, 25000),
        "MIXED_STEP": (5000, 40000),
        "ADVANCED": (7500, 75000),
        "CHALLENGE": (10000, 99975),
    }
    Minimum, Maximum = PrincipalRanges.get(Stage, (1000, 25000))
    Principal = Decimal(Rng.randrange(Minimum, Maximum + 1, 25))
    Rate = Decimal(Rng.randint(1, 9))
    TermChoices = [2, 3, 4, 5, 6] if Stage in {"WARM_UP", "STANDARD"} else [2, 3, 4, 5, 6, 7, 8, 9]
    Term = Decimal(str(Rng.choice(TermChoices)))
    CorrectAnswer = _CleanMoney(Principal * Term * Rate / Decimal(100))
    return [_AsDisplayNumber(Principal), _AsDisplayNumber(Term), _AsDisplayNumber(Rate)], ["Principal", "Term (Years)", "Rate of Interest"], CorrectAnswer, {
        "financial_mode": "SIMPLE_INTEREST",
        "question_text": "Find Simple Interest",
        "principal": _AsDisplayNumber(Principal),
        "term_years": _AsDisplayNumber(Term),
        "rate_percent": _AsDisplayNumber(Rate),
        "principal_max_digits": 5,
        "single_digit_rate_only": True,
        "time_limited_for_known_patterns": True,
    }


def _FindTokenPosition(Text: str, Tokens: list[str]) -> int | None:
    Positions = [Text.find(Token) for Token in Tokens if Text.find(Token) >= 0]
    return min(Positions) if Positions else None


def _MixedMultiplicationDivisionOperationSequence(Config: MMConfig) -> list[str]:
    """Return lesson-aware operation variants for mixed multiplication/division sheets.

    Mixed Pattern means a balanced review of the operation family, not merely a
    whole/decimal split. Standalone decimal sections remain decimal-only, but
    true mixed sections cycle through the digit patterns introduced by the
    current lesson and include decimal mechanisms as one part of the review.
    """
    GeneratorConfig = Config.GeneratorConfig if isinstance(Config.GeneratorConfig, dict) else {}
    MixedOperationGroup = str(GeneratorConfig.get("mixedOperationGroup") or "").upper()
    ActiveSection = GeneratorConfig.get("activeSection") if isinstance(GeneratorConfig.get("activeSection"), dict) else {}
    ActiveSectionTitle = str(ActiveSection.get("sectionTitle") or ActiveSection.get("title") or "")
    SourceDpsTitle = str(GeneratorConfig.get("sourceDpsTitle") or Config.DpsTitle)
    SourceLessonTitle = str(GeneratorConfig.get("sourceLessonTitle") or Config.LessonTitle)
    SectionText = " ".join(
        f" {Config.DpsTitle} {ActiveSectionTitle} ".lower().replace("×", " x ").replace("÷", " division ").split()
    )
    FullText = " ".join(
        f" {SourceDpsTitle} {SourceLessonTitle} {Config.DpsTitle} {Config.LessonTitle} {ActiveSectionTitle} "
        .lower()
        .replace("×", " x ")
        .replace("÷", " division ")
        .split()
    )
    HasDecimalMultiplication = (
        "decimal multiplication" in FullText
        or "decimal number multiplication" in FullText
        or "multiplication of decimal" in FullText
    )
    HasDecimalDivision = (
        "decimal division" in FullText
        or "division of decimal" in FullText
        or "decimal number division" in FullText
    )
    MixedDpsText = " ".join(f" {SourceDpsTitle} {Config.DpsTitle} {ActiveSectionTitle} ".lower().split())
    IsTrueMixedPattern = "mixed pattern" in MixedDpsText

    LessonNumber = int(Config.LessonNumber or 1)

    MultiplicationVariants = ["MUL_2D_2D"]
    if LessonNumber >= 8:
        MultiplicationVariants.append("MUL_DECIMAL")
    if LessonNumber >= 14:
        MultiplicationVariants.append("MUL_3D_2D")
    if LessonNumber >= 20:
        MultiplicationVariants.extend(["MUL_4D_1D", "MUL_4D_2D"])
    if LessonNumber >= 23:
        MultiplicationVariants.append("MUL_3D_3D")

    # Mixed Division must be truly mixed across division pattern families.
    # Do not include 2D ÷ 1D in mixed sections, and never allow a divisor of 1.
    # The sequence below intentionally combines whole-number and decimal division
    # so a 10-question mixed Division section cannot collapse into all-decimal
    # or all-basic whole-number practice.
    DivisionVariants = [
        "DIV_3D_1D",
        "DIV_4D_1D",
        "DIV_3D_2D",
        "DIV_4D_2D",
        "DIV_DECIMAL",
        "DIV_5D_2D",
        "DIV_4D_3D",
        "DIV_DECIMAL",
        "DIV_5D_3D",
        "DIV_6D_3D",
    ]

    if MixedOperationGroup == "MULTIPLICATION":
        if HasDecimalMultiplication and not IsTrueMixedPattern:
            return ["DECIMAL_MULTIPLICATION"]
        return MultiplicationVariants
    if MixedOperationGroup == "DIVISION":
        if HasDecimalDivision and not IsTrueMixedPattern:
            return ["DECIMAL_DIVISION"]
        return DivisionVariants

    Text = FullText
    Operations: list[tuple[int, str]] = []

    DecimalMultiplicationPos = _FindTokenPosition(Text, ["decimal multiplication", "decimal x"])
    DecimalDivisionPos = _FindTokenPosition(Text, ["decimal division", "decimal divide"])

    WholeMultiplicationPos = _FindTokenPosition(
        Text,
        [
            "1d x",
            "2d x",
            "3d x",
            "4d x",
            "5d x",
            "6d x",
            "multiplication by",
            "mixed pattern multiplication",
        ],
    )
    WholeDivisionPos = _FindTokenPosition(
        Text,
        [
            "1d division",
            "2d division",
            "3d division",
            "4d division",
            "5d division",
            "6d division",
            "division by",
        ],
    )

    if DecimalMultiplicationPos is not None:
        Operations.append((DecimalMultiplicationPos, "DECIMAL_MULTIPLICATION"))
    if DecimalDivisionPos is not None:
        Operations.append((DecimalDivisionPos, "DECIMAL_DIVISION"))
    if WholeMultiplicationPos is not None:
        Operations.append((WholeMultiplicationPos, "WHOLE_NUMBER_MULTIPLICATION"))
    if WholeDivisionPos is not None:
        Operations.append((WholeDivisionPos, "WHOLE_NUMBER_DIVISION"))

    if not Operations:
        if "decimal" in Text:
            return ["DECIMAL_MULTIPLICATION", "DECIMAL_DIVISION"]
        # Generic mixed multiplication/division sheets should test both the
        # whole-number mechanisms and the decimal mechanisms in their respective
        # parent sections. The section-level mixedOperationGroup override above
        # keeps visible output grouped as Multiplication and Division.
        return [
            "WHOLE_NUMBER_MULTIPLICATION",
            "DECIMAL_MULTIPLICATION",
            "WHOLE_NUMBER_DIVISION",
            "DECIMAL_DIVISION",
        ]

    Ordered = [Operation for _, Operation in sorted(Operations, key=lambda Item: Item[0])]
    Deduped: list[str] = []
    for Operation in Ordered:
        if Operation not in Deduped:
            Deduped.append(Operation)
    return Deduped



def _SignedTermText(Value: int, ParenthesisePositive: bool = False) -> str:
    if Value < 0:
        return f"({Value})"
    return f"({Value})" if ParenthesisePositive else str(Value)


def GenerateSolveEquation(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    """Generate workbook-style signed integer expressions for Solve the Equation.

    The MM workbook examples for this section are arithmetic expressions with
    positive and negative integers, such as:
    5 + (-8), (-7) + (-6), 9 - (-3), (15) + (25).
    Therefore this generator must not create generic algebra equations like
    x + 3 = 7.
    """
    Stage = DifficultyStage(QuestionNumber - 1)
    MaxAbs = {
        "WARM_UP": 12,
        "STANDARD": 25,
        "MIXED_STEP": 50,
        "ADVANCED": 100,
        "CHALLENGE": 250,
    }.get(Stage, 25) * _LessonBand(Config)

    Pattern = (QuestionNumber - 1) % 5

    if Pattern == 0:
        Left = Rng.randint(3, MaxAbs)
        Right = -Rng.randint(2, MaxAbs)
        QuestionText = f"{_SignedTermText(Left)} + {_SignedTermText(Right)}"
        CorrectAnswer = Decimal(Left + Right)
    elif Pattern == 1:
        Left = -Rng.randint(2, MaxAbs)
        Right = -Rng.randint(2, MaxAbs)
        QuestionText = f"{_SignedTermText(Left)} + {_SignedTermText(Right)}"
        CorrectAnswer = Decimal(Left + Right)
    elif Pattern == 2:
        Left = -Rng.randint(5, MaxAbs)
        Right = -Rng.randint(5, MaxAbs)
        QuestionText = f"{_SignedTermText(Left)} + {_SignedTermText(Right)}"
        CorrectAnswer = Decimal(Left + Right)
    elif Pattern == 3:
        Left = Rng.randint(5, MaxAbs)
        Right = -Rng.randint(2, MaxAbs)
        QuestionText = f"{_SignedTermText(Left)} - {_SignedTermText(Right)}"
        CorrectAnswer = Decimal(Left - Right)
    else:
        Left = Rng.randint(5, MaxAbs)
        Right = Rng.randint(5, MaxAbs)
        QuestionText = f"{_SignedTermText(Left, True)} + {_SignedTermText(Right, True)}"
        CorrectAnswer = Decimal(Left + Right)

    return [QuestionText], [""], CorrectAnswer, {
        "question_text": QuestionText,
        "solve_equation_mode": "WORKBOOK_SIGNED_INTEGER_EXPRESSION",
        "workbook_display": "SIGNED_INTEGER_EXPRESSION",
        "allow_negative_answer": True,
    }


def GenerateMmQuestion(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    ConceptFamily = Config.ConceptFamily
    if ConceptFamily == "ADD_LESS":
        return GenerateAddLess(Config, Rng, QuestionNumber)
    if ConceptFamily == "DECIMAL_ADD_LESS":
        return GenerateDecimalAddLess(Config, Rng, QuestionNumber)
    if ConceptFamily == "DECIMAL_MULTIPLICATION":
        return GenerateDecimalMultiplication(Config, Rng, QuestionNumber)
    if ConceptFamily == "DECIMAL_DIVISION":
        return GenerateDecimalDivision(Config, Rng, QuestionNumber)
    if ConceptFamily == "WHOLE_NUMBER_MULTIPLICATION":
        return GenerateWholeNumberMultiplication(Config, Rng, QuestionNumber)
    if ConceptFamily == "WHOLE_NUMBER_DIVISION":
        return GenerateWholeNumberDivision(Config, Rng, QuestionNumber)
    if ConceptFamily == "INTEGERS":
        return GenerateIntegers(Config, Rng, QuestionNumber)
    if ConceptFamily == "BODMAS":
        return GenerateBodmas(Config, Rng, QuestionNumber)
    if ConceptFamily == "PERCENTAGE_ADD_LESS":
        return GeneratePercentageAddLess(Config, Rng, QuestionNumber)
    if ConceptFamily == "PERCENTAGE_VALUE":
        return GeneratePercentageValue(Config, Rng, QuestionNumber)
    if ConceptFamily == "PERCENTAGE_INCREASE_DECREASE":
        return GeneratePercentageIncreaseDecrease(Config, Rng, QuestionNumber)
    if ConceptFamily == "SQUARES":
        return GenerateSquares(Config, Rng, QuestionNumber)
    if ConceptFamily == "CUBES":
        return GenerateCubes(Config, Rng, QuestionNumber)
    if ConceptFamily == "SQUARE_ROOT":
        return GenerateSquareRoot(Config, Rng, QuestionNumber)
    if ConceptFamily == "CUBE_ROOT":
        return GenerateCubeRoot(Config, Rng, QuestionNumber)
    if ConceptFamily == "MIXED_SQUARE_CUBE":
        return GenerateMixedSquareCube(Config, Rng, QuestionNumber)
    if ConceptFamily == "MIXED_ROOTS":
        return GenerateMixedRoots(Config, Rng, QuestionNumber)
    if ConceptFamily == "SIMPLE_INTEREST":
        return GenerateSimpleInterest(Config, Rng, QuestionNumber)
    if ConceptFamily == "PROFIT_LOSS":
        return GenerateProfitLoss(Config, Rng, QuestionNumber)
    if ConceptFamily == "FIND_SELLING_PRICE":
        return GenerateFindSellingPrice(Config, Rng, QuestionNumber)
    if ConceptFamily == "FIND_COST_PRICE":
        return GenerateFindCostPrice(Config, Rng, QuestionNumber)
    if ConceptFamily == "SKILL_STACKER":
        return GenerateSkillStacker(Config, Rng, QuestionNumber)
    if ConceptFamily == "CONCEPT_DRILL":
        return GenerateConceptDrill(Config, Rng, QuestionNumber)
    if ConceptFamily == "ANSWER_POSITION":
        return GenerateAnswerPosition(Config, Rng, QuestionNumber)
    if ConceptFamily == "SOLVE_EQUATION":
        return GenerateSolveEquation(Config, Rng, QuestionNumber)
    if ConceptFamily == "MULTIPLICATION_DIVISION_MIXED":
        OperationSequence = _MixedMultiplicationDivisionOperationSequence(Config)
        Operation = OperationSequence[(QuestionNumber - 1) % len(OperationSequence)]
        if Operation in {"DECIMAL_MULTIPLICATION", "MUL_DECIMAL"}:
            Operands, Operators, CorrectAnswer, Metadata = GenerateDecimalMultiplication(Config, Rng, QuestionNumber)
            Metadata["mixed_pattern_variant"] = "DECIMAL_MULTIPLICATION"
            Metadata["mixed_pattern_family"] = "DECIMAL_MULTIPLICATION"
            return Operands, Operators, CorrectAnswer, Metadata
        if Operation in {"DECIMAL_DIVISION", "DIV_DECIMAL"}:
            Operands, Operators, CorrectAnswer, Metadata = GenerateDecimalDivision(Config, Rng, QuestionNumber)
            Metadata["mixed_pattern_variant"] = "DECIMAL_DIVISION"
            Metadata["mixed_pattern_family"] = "DECIMAL_DIVISION"
            return Operands, Operators, CorrectAnswer, Metadata

        MultiplicationPatternDigits = {
            "WHOLE_NUMBER_MULTIPLICATION": (2, 2),
            "MUL_3D_1D": (3, 1),
            "MUL_4D_1D": (4, 1),
            "MUL_2D_2D": (2, 2),
            "MUL_3D_2D": (3, 2),
            "MUL_4D_2D": (4, 2),
            "MUL_3D_3D": (3, 3),
        }
        DivisionPatternDigits = {
            "WHOLE_NUMBER_DIVISION": (3, 1),
            "DIV_2D_1D": (2, 1),
            "DIV_3D_1D": (3, 1),
            "DIV_4D_1D": (4, 1),
            "DIV_3D_2D": (3, 2),
            "DIV_4D_2D": (4, 2),
            "DIV_5D_2D": (5, 2),
            "DIV_6D_2D": (6, 2),
            "DIV_4D_3D": (4, 3),
            "DIV_5D_3D": (5, 3),
            "DIV_6D_3D": (6, 3),
        }
        if Operation in MultiplicationPatternDigits:
            LeftDigits, RightDigits = MultiplicationPatternDigits[Operation]
            return _GenerateWholeNumberMultiplicationByDigits(Rng, LeftDigits, RightDigits, Operation)
        DividendDigits, DivisorDigits = DivisionPatternDigits.get(Operation, (3, 1))
        return _GenerateWholeNumberDivisionByDigits(Rng, DividendDigits, DivisorDigits, Operation)
    raise ValueError(f"Unsupported Master Module concept: {ConceptFamily}")


# Backward-compatible name used by existing generator.py import in Package 1.
def GeneratePackage1Question(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float], list[str], Decimal, dict]:
    return GenerateMmQuestion(Config, Rng, QuestionNumber)


def _CompactDisplay(Value: int | Decimal) -> str:
    return str(Value)


def _SquareTitleText(Config: MMConfig) -> str:
    return " ".join(
        f" {Config.DpsTitle or ''} {Config.LessonTitle or ''} "
        .lower()
        .replace("-", " ")
        .replace("_", " ")
        .replace("&", " and ")
        .split()
    )


def _SquareBaseDigitTargets(Config: MMConfig) -> list[int] | None:
    """Return exact workbook base-number digit targets from the active
    title, mirroring _SquareRootRadicandDigitTargets's own title-parsing
    convention below -- just applied to the plain Squares concept, where
    the constrained value is the number being squared (the base), not a
    radicand. A title such as "Squares - 2 & 3 Digit Number" must generate
    2-digit and 3-digit base numbers only (e.g. (45)^2 or (123)^2). This
    intentionally keys off the active title so later generic difficulty-band
    tuning of _SquareBaseRange can never leak into an explicit workbook
    sheet. Guards against "square root" titles matching too (those go
    through _SquareRootRadicandDigitTargets instead).
    """
    Text = _SquareTitleText(Config)
    if "square" not in Text or "root" in Text:
        return None

    RangeMatch = re.search(r"\b([1-6])\s*(?:and|to|/)\s*([1-6])\s*digit", Text)
    if RangeMatch:
        Start = int(RangeMatch.group(1))
        End = int(RangeMatch.group(2))
        Lower, Upper = sorted((Start, End))
        return list(range(Lower, Upper + 1))

    DigitMatches = []
    for Match in re.finditer(r"\b([1-6])\s*digit", Text):
        DigitValue = int(Match.group(1))
        if DigitValue not in DigitMatches:
            DigitMatches.append(DigitValue)
    if len(DigitMatches) >= 2:
        return DigitMatches

    SingleMatch = re.search(r"\b([1-6])\s*digit", Text)
    if SingleMatch:
        return [int(SingleMatch.group(1))]

    return None


def _BaseRangeForDigits(DigitCount: int) -> tuple[int, int]:
    Lower = 10 ** (DigitCount - 1) if DigitCount > 1 else 1
    Upper = (10 ** DigitCount) - 1
    return Lower, Upper


def _SquareBaseRange(Config: MMConfig, Stage: str) -> tuple[int, int]:
    ExplicitTargets = _SquareBaseDigitTargets(Config)
    if ExplicitTargets:
        MinimumsAndMaximums = [_BaseRangeForDigits(Target) for Target in ExplicitTargets]
        return min(Minimum for Minimum, _ in MinimumsAndMaximums), max(Maximum for _, Maximum in MinimumsAndMaximums)

    Band = _LessonBand(Config)
    if Band <= 2:
        Ranges = {
            "WARM_UP": (11, 30),
            "STANDARD": (21, 50),
            "MIXED_STEP": (31, 75),
            "ADVANCED": (50, 95),
            "CHALLENGE": (70, 125),
        }
    elif Band <= 4:
        Ranges = {
            "WARM_UP": (35, 90),
            "STANDARD": (50, 125),
            "MIXED_STEP": (75, 175),
            "ADVANCED": (100, 250),
            "CHALLENGE": (150, 350),
        }
    else:
        Ranges = {
            "WARM_UP": (75, 175),
            "STANDARD": (100, 250),
            "MIXED_STEP": (150, 400),
            "ADVANCED": (250, 650),
            "CHALLENGE": (400, 900),
        }
    return Ranges.get(Stage, (11, 99))


def _CubeBaseRange(Config: MMConfig, Stage: str) -> tuple[int, int]:
    Band = _LessonBand(Config)
    if Band <= 3:
        Ranges = {
            "WARM_UP": (5, 12),
            "STANDARD": (8, 18),
            "MIXED_STEP": (12, 25),
            "ADVANCED": (18, 35),
            "CHALLENGE": (25, 50),
        }
    elif Band <= 4:
        Ranges = {
            "WARM_UP": (12, 25),
            "STANDARD": (18, 40),
            "MIXED_STEP": (25, 55),
            "ADVANCED": (40, 75),
            "CHALLENGE": (60, 95),
        }
    else:
        Ranges = {
            "WARM_UP": (20, 45),
            "STANDARD": (35, 65),
            "MIXED_STEP": (50, 85),
            "ADVANCED": (65, 120),
            "CHALLENGE": (90, 160),
        }
    return Ranges.get(Stage, (5, 20))


def _SquareRootTitleText(Config: MMConfig) -> str:
    return " ".join(
        f" {Config.DpsTitle or ''} {Config.LessonTitle or ''} "
        .lower()
        .replace("-", " ")
        .replace("_", " ")
        .replace("&", " and ")
        .split()
    )


def _SquareRootRadicandDigitTargets(Config: MMConfig) -> list[int] | None:
    """Return exact workbook radicand digit targets from the active title.

    Square-root sheets are digit-range concepts. A title such as
    "Square Root - 5 Digit Number" must generate 5-digit radicands only;
    "Square Root 3 & 4 Digit Number" must generate only 3- and 4-digit
    radicands. This intentionally keys off the active title so later generic
    root range changes cannot leak into explicit workbook sheets.
    """
    Text = _SquareRootTitleText(Config)
    if "square root" not in Text:
        return None

    RangeMatch = re.search(r"\b([3-6])\s*(?:and|to|/)\s*([3-6])\s*digit", Text)
    if RangeMatch:
        Start = int(RangeMatch.group(1))
        End = int(RangeMatch.group(2))
        Lower, Upper = sorted((Start, End))
        return list(range(Lower, Upper + 1))

    DigitMatches = []
    for Match in re.finditer(r"\b([3-6])\s*digit", Text):
        DigitValue = int(Match.group(1))
        if DigitValue not in DigitMatches:
            DigitMatches.append(DigitValue)
    if len(DigitMatches) >= 2:
        return DigitMatches

    SingleMatch = re.search(r"\b([3-6])\s*digit", Text)
    if SingleMatch:
        return [int(SingleMatch.group(1))]

    return None


def _RootRangeForRadicandDigits(DigitCount: int) -> tuple[int, int]:
    LowerRadicand = 10 ** (DigitCount - 1)
    UpperRadicand = (10 ** DigitCount) - 1
    MinimumRoot = 1
    while MinimumRoot * MinimumRoot < LowerRadicand:
        MinimumRoot += 1
    MaximumRoot = int(UpperRadicand ** 0.5)
    return MinimumRoot, MaximumRoot


def _CubeRootRadicandDigitTargets(Config: MMConfig) -> list[int] | None:
    """Return exact workbook cube-root radicand digit targets from the active title.

    Dedicated cube-root sheets must generate exactly the digit range stated in
    the section/DPS title. Mixed cube-root sheets intentionally return None so
    they keep their mixed progression.
    """
    Text = _SquareRootTitleText(Config)
    if "cube root" not in Text:
        return None
    if "mixed" in Text:
        return None

    RangeMatch = re.search(r"\b([3-6])\s*(?:and|to|/)\s*([3-6])\s*digit", Text)
    if RangeMatch:
        Start = int(RangeMatch.group(1))
        End = int(RangeMatch.group(2))
        Lower, Upper = sorted((Start, End))
        return list(range(Lower, Upper + 1))

    DigitMatches = []
    for Match in re.finditer(r"\b([3-6])\s*digit", Text):
        DigitValue = int(Match.group(1))
        if DigitValue not in DigitMatches:
            DigitMatches.append(DigitValue)
    if DigitMatches:
        return DigitMatches

    return None


def _CubeRootRangeForRadicandDigits(DigitCount: int) -> tuple[int, int]:
    LowerRadicand = 10 ** (DigitCount - 1)
    UpperRadicand = (10 ** DigitCount) - 1
    MinimumRoot = 1
    while MinimumRoot ** 3 < LowerRadicand:
        MinimumRoot += 1
    MaximumRoot = MinimumRoot
    while (MaximumRoot + 1) ** 3 <= UpperRadicand:
        MaximumRoot += 1
    return MinimumRoot, MaximumRoot


def _SquareRootBaseRange(Config: MMConfig, Stage: str) -> tuple[int, int]:
    ExplicitTargets = _SquareRootRadicandDigitTargets(Config)
    if ExplicitTargets:
        # Generate within the full explicit radicand target band. Question-level
        # selection happens in GenerateSquareRoot so mixed 3/4-digit sheets can
        # alternate cleanly without crossing into unintended digit ranges.
        MinimumsAndMaximums = [_RootRangeForRadicandDigits(Target) for Target in ExplicitTargets]
        return min(Minimum for Minimum, _ in MinimumsAndMaximums), max(Maximum for _, Maximum in MinimumsAndMaximums)

    Band = _LessonBand(Config)
    if Band <= 4:
        Ranges = {
            "WARM_UP": (20, 50),
            "STANDARD": (35, 75),
            "MIXED_STEP": (50, 99),
            "ADVANCED": (75, 150),
            "CHALLENGE": (100, 220),
        }
    elif Band == 5:
        Ranges = {
            "WARM_UP": (40, 90),
            "STANDARD": (60, 140),
            "MIXED_STEP": (90, 220),
            "ADVANCED": (150, 320),
            "CHALLENGE": (220, 450),
        }
    else:
        Ranges = {
            "WARM_UP": (70, 160),
            "STANDARD": (120, 260),
            "MIXED_STEP": (180, 420),
            "ADVANCED": (300, 650),
            "CHALLENGE": (500, 900),
        }
    return Ranges.get(Stage, (20, 99))


def _CubeRootBaseRange(Config: MMConfig, Stage: str) -> tuple[int, int]:
    ExplicitTargets = _CubeRootRadicandDigitTargets(Config)
    if ExplicitTargets:
        SafeTargets = [Target for Target in ExplicitTargets if Target <= 6]
        if not SafeTargets:
            SafeTargets = [6]
        MinimumsAndMaximums = [_CubeRootRangeForRadicandDigits(Target) for Target in SafeTargets]
        return min(Minimum for Minimum, _ in MinimumsAndMaximums), min(99, max(Maximum for _, Maximum in MinimumsAndMaximums))

    Band = _LessonBand(Config)
    if Band <= 3:
        Ranges = {
            "WARM_UP": (10, 16),
            "STANDARD": (12, 20),
            "MIXED_STEP": (15, 25),
            "ADVANCED": (20, 35),
            "CHALLENGE": (30, 45),
        }
    elif Band <= 4:
        Ranges = {
            "WARM_UP": (12, 22),
            "STANDARD": (18, 32),
            "MIXED_STEP": (25, 45),
            "ADVANCED": (35, 65),
            "CHALLENGE": (50, 90),
        }
    else:
        Ranges = {
            "WARM_UP": (20, 45),
            "STANDARD": (35, 70),
            "MIXED_STEP": (50, 100),
            "ADVANCED": (80, 140),
            "CHALLENGE": (120, 180),
        }
    Minimum, Maximum = Ranges.get(Stage, (10, 25))
    Maximum = min(Maximum, 99)
    if Minimum > Maximum:
        Minimum = max(10, Maximum - 25)
    return Minimum, Maximum


def GenerateSquares(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    ExplicitTargets = _SquareBaseDigitTargets(Config)
    TargetDigits = None
    if ExplicitTargets:
        TargetDigits = ExplicitTargets[(QuestionNumber - 1) % len(ExplicitTargets)]
        Minimum, Maximum = _BaseRangeForDigits(TargetDigits)
    else:
        Minimum, Maximum = _SquareBaseRange(Config, Stage)

    # Unlike GenerateSquareRoot/GenerateCubeRoot below, no defensive re-roll
    # loop is needed here: Base is drawn directly from the exact digit-count
    # band, with no squaring/rooting transformation in between that could
    # push it outside that band the way a root's radicand can.
    Base = Rng.randint(Minimum, Maximum)
    CorrectAnswer = Decimal(Base * Base)
    QuestionText = f"({Base})²"
    return [QuestionText], [""], CorrectAnswer, {
        "package_3_concept": "SQUARES",
        "compact_expression": True,
        "question_text": QuestionText,
        "base_value": Base,
        "lesson_band": _LessonBand(Config),
        "base_digit_target": TargetDigits,
    }


def GenerateCubes(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    Minimum, Maximum = _CubeBaseRange(Config, Stage)
    Base = Rng.randint(Minimum, Maximum)
    CorrectAnswer = Decimal(Base ** 3)
    QuestionText = f"({Base})³"
    return [QuestionText], [""], CorrectAnswer, {
        "package_3_concept": "CUBES",
        "compact_expression": True,
        "question_text": QuestionText,
        "base_value": Base,
        "lesson_band": _LessonBand(Config),
    }


def GenerateSquareRoot(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    ExplicitTargets = _SquareRootRadicandDigitTargets(Config)
    TargetDigits = None
    if ExplicitTargets:
        TargetDigits = ExplicitTargets[(QuestionNumber - 1) % len(ExplicitTargets)]
        Minimum, Maximum = _RootRangeForRadicandDigits(TargetDigits)
    else:
        Minimum, Maximum = _SquareRootBaseRange(Config, Stage)

    Root = Rng.randint(Minimum, Maximum)
    Radicand = Root * Root
    if TargetDigits is not None:
        # Defensive guard: keep trying within the explicit digit band so the
        # visible radicand always follows the sheet title exactly.
        for _ in range(25):
            if len(str(Radicand)) == TargetDigits:
                break
            Root = Rng.randint(Minimum, Maximum)
            Radicand = Root * Root

    CorrectAnswer = Decimal(Root)
    QuestionText = f"√{Radicand}"
    return [QuestionText], [""], CorrectAnswer, {
        "package_3_concept": "SQUARE_ROOT",
        "compact_expression": True,
        "question_text": QuestionText,
        "root_value": Root,
        "radicand": Radicand,
        "perfect_root_only": True,
        "lesson_band": _LessonBand(Config),
        "radicand_digit_target": TargetDigits,
        "radicand_digit_count": len(str(Radicand)),
    }


def GenerateCubeRoot(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    Stage = DifficultyStage(QuestionNumber - 1)
    ExplicitTargets = _CubeRootRadicandDigitTargets(Config)
    TargetDigits = None
    if ExplicitTargets:
        TargetDigits = min(6, ExplicitTargets[(QuestionNumber - 1) % len(ExplicitTargets)])
        Minimum, Maximum = _CubeRootRangeForRadicandDigits(TargetDigits)
        Maximum = min(Maximum, 99)
    else:
        Minimum, Maximum = _CubeRootBaseRange(Config, Stage)

    Root = Rng.randint(Minimum, Maximum)
    Radicand = Root ** 3
    if TargetDigits is not None:
        for _ in range(25):
            if len(str(Radicand)) == TargetDigits:
                break
            Root = Rng.randint(Minimum, Maximum)
            Radicand = Root ** 3

    CorrectAnswer = Decimal(Root)
    QuestionText = f"∛{Radicand}"
    return [QuestionText], [""], CorrectAnswer, {
        "package_3_concept": "CUBE_ROOT",
        "compact_expression": True,
        "question_text": QuestionText,
        "root_value": Root,
        "radicand": Radicand,
        "perfect_root_only": True,
        "lesson_band": _LessonBand(Config),
        "radicand_digit_target": TargetDigits,
        "radicand_digit_count": len(str(Radicand)),
    }


def GenerateMixedSquareCube(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    return GenerateSquares(Config, Rng, QuestionNumber) if QuestionNumber % 2 else GenerateCubes(Config, Rng, QuestionNumber)


def GenerateMixedRoots(Config: MMConfig, Rng: random.Random, QuestionNumber: int) -> tuple[list[int | float | str], list[str], Decimal, dict]:
    TitleText = f" {Config.DpsTitle} ".lower()
    if "square root" in TitleText and "cube root" not in TitleText:
        return GenerateSquareRoot(Config, Rng, QuestionNumber)
    if "cube root" in TitleText and "square root" not in TitleText and "squares" not in TitleText and "cubes" not in TitleText:
        return GenerateCubeRoot(Config, Rng, QuestionNumber)
    if QuestionNumber % 3 == 1:
        return GenerateCubeRoot(Config, Rng, QuestionNumber)
    if QuestionNumber % 3 == 2:
        return GenerateSquares(Config, Rng, QuestionNumber)
    return GenerateCubes(Config, Rng, QuestionNumber)
