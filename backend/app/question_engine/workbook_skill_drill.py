"""Skill Stacker and Concept Drill sums shaped on the client workbooks.

Shailesh, 21 Dec 2026: "we need to follow the data that you have from the
workbooks ... the workbooks have exactly the way how difficulty increases for
each level each lesson and each sheet across IM and MM".

Every sum below is copied from the workbooks (IM1 Lvl 5, IM2 Lvl 6, IM3 Lvl 7
New, LEVEL 8, MM Level 9 MASTER MODULE; read 21 Dec 2026), in workbook order,
with the lesson and DPS it sits on. A generated sum keeps the workbook sum's
shape exactly:

- the same number of whole digits and decimal places in every number;
- the same Times;
- for Concept Drill, the same number of take-aways (From // Less);
- the numbers themselves move by about 10% at most, so a retry is not a copy.

Decisions (Shailesh, 21 Dec):
1. The big Add x Times sums of IM-L1, IM-L2 and MM lessons 9 and 23 are
   "Concept Drill (Abacus)" in the workbooks: workbook-size numbers, answer
   Add x Times (no doubling).
2. Visual Skill Stacker keeps the 18 Dec cap: the answer never has more than
   5 digits (decimal digits counted); a bigger answer gets fewer doublings.
3. Same shape, slightly varied numbers.
4. Section sizes stay as they were (IM 2, MM 5): a section with more sums
   than its workbook sheet takes the next workbook sums of the level, in
   workbook order.

Annual Competition papers do not come through here.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR

VISUAL = "VISUAL"
ABACUS = "ABACUS"
SKILL_STACKER_MAX_ANSWER_DIGITS = 5  # decimal digits counted


@dataclass(frozen=True)
class AddTimesShape:
    Lesson: int
    Dps: int
    Add: str
    Times: int
    Method: str  # VISUAL (doubling) or ABACUS (Add x Times)


@dataclass(frozen=True)
class FromLessShape:
    Lesson: int
    Dps: int
    From: str
    Less: str


def _A(Lesson: int, Dps: int, Add: str, Times: int, Method: str) -> AddTimesShape:
    return AddTimesShape(Lesson, Dps, Add, Times, Method)


def _F(Lesson: int, Dps: int, From: str, Less: str) -> FromLessShape:
    return FromLessShape(Lesson, Dps, From, Less)


# ---------------------------------------------------------------------------
# The workbook sums, in workbook order.
# ---------------------------------------------------------------------------

_IM_L1_ADD = [
    _A(1, 1, "10356", 5, ABACUS), _A(2, 1, "17658", 5, ABACUS), _A(3, 1, "18347", 5, ABACUS),
    _A(4, 1, "20476", 5, ABACUS), _A(6, 1, "28156", 5, ABACUS), _A(7, 4, "31978", 5, ABACUS),
    _A(8, 2, "35419", 5, ABACUS), _A(9, 4, "39674", 6, ABACUS), _A(10, 4, "40418", 6, ABACUS),
]
_IM_L1_FROM_WHOLE = [
    _F(1, 1, "16538", "4851"), _F(2, 1, "20473", "1896"), _F(3, 1, "22479", "4479"),
    _F(4, 1, "25738", "5018"), _F(6, 1, "26527", "6984"), _F(7, 4, "28761", "7853"),
    _F(8, 2, "30168", "6429"), _F(9, 4, "35873", "7985"), _F(10, 4, "35873", "9436"),
]

_IM_L2_ADD = [
    _A(1, 1, "154387", 5, ABACUS), _A(1, 1, "278439", 5, ABACUS),
    _A(2, 1, "387631", 5, ABACUS), _A(2, 1, "449623", 5, ABACUS),
    _A(3, 1, "416390", 5, ABACUS), _A(3, 1, "521758", 5, ABACUS),
    _A(4, 1, "247489", 5, ABACUS), _A(4, 1, "364109", 5, ABACUS),
    _A(6, 1, "408156", 5, ABACUS), _A(6, 1, "317590", 5, ABACUS),
    _A(7, 4, "378192", 5, ABACUS), _A(7, 4, "463920", 5, ABACUS),
    _A(8, 2, "416723", 5, ABACUS), _A(8, 2, "542711", 5, ABACUS),
    _A(9, 4, "538192", 6, ABACUS), _A(9, 4, "487136", 6, ABACUS),
    _A(10, 4, "590386", 6, ABACUS), _A(10, 4, "608459", 6, ABACUS),
]
_IM_L2_FROM_WHOLE = [
    _F(1, 1, "170998", "10347"), _F(2, 1, "532905", "32575"), _F(3, 1, "341762", "54176"),
    _F(4, 1, "227690", "31859"), _F(6, 1, "3178", "673"), _F(7, 4, "5833", "498"),
    _F(8, 2, "6795", "576"), _F(9, 4, "6238", "597"), _F(10, 4, "6984", "653"),
]
_IM_L2_FROM_DECIMAL = [
    _F(1, 1, "1025.78", "103.76"), _F(2, 1, "3109.77", "376.54"), _F(3, 1, "189.74", "14.35"),
    _F(4, 1, "202.64", "38.72"), _F(6, 1, "178.36", "9.85"), _F(7, 4, "313.87", "26.53"),
    _F(8, 2, "423.74", "35.98"), _F(9, 4, "522.76", "49.17"), _F(10, 4, "628.57", "58.96"),
]

_IM_L3_ADD = [
    _A(1, 1, "1", 10, VISUAL), _A(1, 1, "3", 10, VISUAL),
    _A(2, 1, "2", 10, VISUAL), _A(2, 1, "5", 10, VISUAL),
    _A(3, 1, "4", 10, VISUAL), _A(3, 1, "7", 10, VISUAL),
    _A(4, 1, "6", 10, VISUAL), _A(4, 1, "9", 10, VISUAL),
    _A(6, 1, "8", 10, VISUAL), _A(6, 1, "10", 10, VISUAL),
    _A(9, 5, "11", 10, VISUAL), _A(9, 5, "12", 10, VISUAL),
    _A(10, 5, "13", 10, VISUAL), _A(10, 5, "14", 10, VISUAL),
]
_IM_L3_FROM_WHOLE = [
    _F(1, 1, "2385", "127"), _F(2, 1, "3672", "243"), _F(3, 1, "4974", "373"),
    _F(4, 1, "5428", "486"), _F(6, 1, "4135", "358"), _F(9, 5, "4135", "358"),
    _F(10, 5, "6739", "489"),
]
_IM_L3_FROM_DECIMAL = [
    _F(1, 1, "100.05", "9.76"), _F(2, 1, "118.95", "6.43"), _F(3, 1, "136.76", "7.94"),
    _F(4, 1, "154.79", "8.69"), _F(6, 1, "178.36", "9.85"), _F(9, 5, "178.36", "9.85"),
    _F(10, 5, "278.39", "10.76"),
]

_IM_L4_ADD = [
    _A(1, 1, "16", 10, VISUAL), _A(1, 1, "23", 10, VISUAL),
    _A(2, 1, "1.76", 12, VISUAL), _A(2, 1, "2.35", 10, VISUAL),
    _A(3, 1, "17", 12, VISUAL), _A(3, 1, "22", 10, VISUAL),
    _A(4, 1, "19", 12, VISUAL), _A(4, 1, "26", 10, VISUAL),
    _A(6, 4, "4.76", 10, VISUAL), _A(6, 4, "28", 12, VISUAL),
    _A(7, 4, "6.58", 8, VISUAL), _A(7, 4, "46", 12, VISUAL),
    _A(8, 1, "47", 12, VISUAL), _A(8, 1, "6.38", 10, VISUAL),
    _A(9, 3, "7.29", 10, VISUAL), _A(9, 3, "53", 12, VISUAL),
    _A(10, 4, "8.19", 10, VISUAL), _A(10, 4, "64", 12, VISUAL),
    _A(12, 1, "9.72", 10, VISUAL), _A(12, 1, "76", 12, VISUAL),
]
_IM_L4_FROM_WHOLE = [
    _F(1, 1, "31890", "2782"), _F(2, 1, "22795", "3985"), _F(3, 1, "38672", "4972"),
    _F(4, 1, "39786", "8136"), _F(6, 5, "10000", "2548"), _F(7, 4, "48756", "3874"),
    _F(8, 1, "31890", "2782"), _F(12, 1, "50917", "8759"),
]
_IM_L4_FROM_DECIMAL = [
    _F(1, 1, "315.75", "28.9"), _F(2, 1, "895.68", "64.93"), _F(3, 1, "1895.93", "94.67"),
    _F(4, 1, "6211.93", "588.59"), _F(6, 5, "1008.93", "72.96"), _F(7, 4, "518.96", "43.28"),
    _F(8, 1, "1315.75", "97.12"), _F(12, 1, "1210.34", "93.86"),
]

_MM_ADD_VISUAL = [
    _A(3, 1, "18", 12, VISUAL), _A(3, 1, "24", 10, VISUAL),
    _A(5, 2, "19", 12, VISUAL), _A(5, 2, "23", 10, VISUAL),
    _A(8, 3, "52", 10, VISUAL), _A(8, 3, "65", 10, VISUAL),
    _A(10, 5, "34", 12, VISUAL),
    _A(11, 2, "24", 12, VISUAL), _A(11, 2, "43", 10, VISUAL), _A(11, 2, "78", 8, VISUAL),
    _A(11, 2, "112", 6, VISUAL), _A(11, 2, "226", 6, VISUAL),
    _A(11, 3, "198", 8, VISUAL), _A(11, 3, "567", 8, VISUAL), _A(11, 3, "1124", 6, VISUAL),
    _A(11, 3, "2046", 6, VISUAL), _A(11, 3, "4369", 6, VISUAL),
    _A(16, 3, "314", 6, VISUAL), _A(16, 3, "1235", 5, VISUAL),
    # Lesson 19 DPS 1 prints "823, 8" under a From/Less heading straight after
    # Add 634 Times 8; From 823 Less 8 would be 102 take-aways, so it is read
    # as the sheet's second Add x Times.
    _A(19, 1, "634", 8, VISUAL), _A(19, 1, "823", 8, VISUAL),
    _A(22, 3, "72", 13, VISUAL), _A(22, 3, "124", 12, VISUAL),
    _A(25, 2, "22.5", 8, VISUAL), _A(25, 2, "58.9", 5, VISUAL),
    _A(28, 5, "84", 12, VISUAL), _A(28, 5, "10.23", 10, VISUAL),
]
_MM_ADD_ABACUS = [
    _A(9, 2, "4876", 9, ABACUS), _A(9, 2, "23657", 5, ABACUS),
    _A(23, 1, "20768", 9, ABACUS), _A(23, 1, "52479", 5, ABACUS),
    _A(28, 5, "2013.75", 9, ABACUS),
]
_MM_FROM = [
    _F(3, 1, "2056", "278"), _F(3, 1, "315.75", "35.45"),
    _F(4, 3, "3005", "423"), _F(4, 3, "400.8", "35.7"),
    _F(8, 3, "2348", "226"), _F(8, 3, "190.45", "17.58"),
    _F(9, 2, "7652", "587"), _F(9, 2, "62349", "3695"),
    _F(10, 5, "265.08", "12.75"),
    _F(16, 1, "5635", "185"), _F(16, 1, "225.5", "15.75"),
    _F(16, 5, "325.68", "31.7"), _F(16, 5, "10860", "987"),
    _F(19, 4, "487.15", "22.75"), _F(19, 4, "1040.86", "105.25"),
    _F(23, 1, "9076", "876"), _F(23, 1, "2397.65", "418.29"),
    _F(28, 5, "1618.58", "157.95"),
]

# Practice sheets whose Add x Times is the workbook's abacus kind. Lesson 28
# DPS 5 also prints one abacus Add x Times (2013.75 x 9) above its visual
# Skill Stacker, but the platform's sheet has a single (visual) Skill Stacker
# section, which follows the visual sums; 2013.75 x 9 is the last abacus sum
# of the level and appears on the Lesson 9 and 23 sheets.
MM_ABACUS_ADD_SHEETS = {(9, 2), (23, 1)}
IM_ABACUS_ADD_LEVELS = {"IM-L1", "IM-L2"}

ABACUS_ADD_SECTION_TITLE = "Concept Drill (Abacus)"


def WorkbookLevelKey(LevelCode: str | None) -> str | None:
    Code = str(LevelCode or "").upper()
    if Code in {"IM-L1", "IM-L2", "IM-L3", "IM-L4"}:
        return Code
    if Code.startswith("MM"):
        return "MM"
    return None


def AddTimesSequence(LevelCode: str, LessonNumber: int | None = None, DpsNumber: int | None = None) -> list[AddTimesShape]:
    Key = WorkbookLevelKey(LevelCode)
    if Key == "IM-L1":
        return _IM_L1_ADD
    if Key == "IM-L2":
        return _IM_L2_ADD
    if Key == "IM-L3":
        return _IM_L3_ADD
    if Key == "IM-L4":
        return _IM_L4_ADD
    if Key == "MM":
        if LessonNumber is not None and DpsNumber is not None and (int(LessonNumber), int(DpsNumber)) in MM_ABACUS_ADD_SHEETS:
            return _MM_ADD_ABACUS
        return _MM_ADD_VISUAL
    return []


def FromLessSequence(LevelCode: str, Decimal_: bool | None = None) -> list[FromLessShape]:
    """IM-L2..L4 keep whole and decimal drills apart (sum 1 whole, sum 2
    decimal on every workbook sheet); IM-L1 has whole only; MM mixes them in
    workbook order."""
    Key = WorkbookLevelKey(LevelCode)
    if Key == "IM-L1":
        return _IM_L1_FROM_WHOLE
    Pairs = {
        "IM-L2": (_IM_L2_FROM_WHOLE, _IM_L2_FROM_DECIMAL),
        "IM-L3": (_IM_L3_FROM_WHOLE, _IM_L3_FROM_DECIMAL),
        "IM-L4": (_IM_L4_FROM_WHOLE, _IM_L4_FROM_DECIMAL),
    }
    if Key in Pairs:
        Whole, Dec = Pairs[Key]
        return Dec if Decimal_ else Whole
    if Key == "MM":
        return _MM_FROM
    return []


def IsAbacusAddSheet(LevelCode: str, LessonNumber: int | None, DpsNumber: int | None) -> bool:
    Key = WorkbookLevelKey(LevelCode)
    if Key in IM_ABACUS_ADD_LEVELS:
        return True
    if Key == "MM" and LessonNumber is not None and DpsNumber is not None:
        return (int(LessonNumber), int(DpsNumber)) in MM_ABACUS_ADD_SHEETS
    return False


# ---------------------------------------------------------------------------
# Which workbook sum a question follows.
# ---------------------------------------------------------------------------

def _SheetWindow(Sequence: list, LevelCode: str, LessonNumber: int, DpsNumber: int, Count: int) -> list:
    """The workbook sums for one practice sheet: the sheet's own sums first,
    then the level's next ones in workbook order (IM sheets match on lesson,
    MM on lesson and DPS). Near the end of the level the window slides back
    so it stays full."""
    if not Sequence:
        return []
    IsIm = WorkbookLevelKey(LevelCode) != "MM"
    Target = (int(LessonNumber or 1), 0 if IsIm else int(DpsNumber or 1))
    Start = len(Sequence) - 1
    for Index, Shape in enumerate(Sequence):
        Key = (Shape.Lesson, 0 if IsIm else Shape.Dps)
        if Key >= Target:
            Start = Index
            break
    Count = max(1, int(Count))
    Start = max(0, min(Start, len(Sequence) - Count))
    return [Sequence[(Start + Offset) % len(Sequence)] for Offset in range(Count)]


def _StableNumber(Text: str) -> int:
    return int(hashlib.sha256(Text.encode("utf-8")).hexdigest()[:12], 16)


def _LevelPick(Sequence: list, SeedText: str, QuestionNumber: int, Count: int) -> object:
    """Mocks and level-wide assessments have no lesson: sums are spread evenly
    across the whole level's workbook sums, in workbook order, from a start
    fixed by the paper's seed."""
    Size = len(Sequence)
    Stride = max(1, Size // max(1, int(Count)))
    Offset = _StableNumber(SeedText) % Size
    return Sequence[(Offset + (max(1, int(QuestionNumber)) - 1) * Stride) % Size]


def IsLevelPoolConfig(GeneratorConfig: dict | None) -> bool:
    """Mock and registry assessment sections carry no real lesson/DPS."""
    if not isinstance(GeneratorConfig, dict):
        return False
    Source = str(GeneratorConfig.get("source") or "")
    return bool(
        GeneratorConfig.get("competitionSectionKey")
        or GeneratorConfig.get("assessmentSectionKey")
        or "COMPETITION" in Source
        or Source == "ASSESSMENT_SECTION_REGISTRY"
    )


def IsWorkbookShapeConfig(LevelCode: str | None, DigitPattern: str | None) -> bool:
    return WorkbookLevelKey(LevelCode) is not None and str(DigitPattern or "") != "ANNUAL_COMPETITION"


def _SeedRoot(Seed: str | None) -> str:
    """The section's own seed. (Never split on "-MM-": mock seeds such as
    "COMPETITION-MM-CHALLENGE-..." would all collapse to one start.)"""
    return str(Seed or "")


def AddTimesShapeFor(LevelCode: str, LessonNumber: int, DpsNumber: int, QuestionNumber: int, Count: int,
                     GeneratorConfig: dict | None, Seed: str | None) -> AddTimesShape | None:
    if IsLevelPoolConfig(GeneratorConfig):
        Key = WorkbookLevelKey(LevelCode)
        Sequence = _MM_ADD_VISUAL if Key == "MM" else AddTimesSequence(LevelCode)
        if not Sequence:
            return None
        return _LevelPick(Sequence, f"{_SeedRoot(Seed)}-ADD", QuestionNumber, Count)
    Sequence = AddTimesSequence(LevelCode, LessonNumber, DpsNumber)
    Window = _SheetWindow(Sequence, LevelCode, LessonNumber, DpsNumber, Count)
    if not Window:
        return None
    return Window[(max(1, int(QuestionNumber)) - 1) % len(Window)]


def _ImDecimalPosition(LevelCode: str, QuestionNumber: int) -> bool:
    return WorkbookLevelKey(LevelCode) in {"IM-L2", "IM-L3", "IM-L4"} and int(QuestionNumber) % 2 == 0


def FromLessShapeFor(LevelCode: str, LessonNumber: int, DpsNumber: int, QuestionNumber: int, Count: int,
                     GeneratorConfig: dict | None, Seed: str | None) -> FromLessShape | None:
    Key = WorkbookLevelKey(LevelCode)
    QuestionNumber = max(1, int(QuestionNumber))
    if Key == "MM":
        Sequence = _MM_FROM
        if IsLevelPoolConfig(GeneratorConfig):
            return _LevelPick(Sequence, f"{_SeedRoot(Seed)}-FROM", QuestionNumber, Count)
        Window = _SheetWindow(Sequence, LevelCode, LessonNumber, DpsNumber, Count)
        return Window[(QuestionNumber - 1) % len(Window)] if Window else None
    if Key is None:
        return None
    if Key == "IM-L1":
        Sequence = _IM_L1_FROM_WHOLE
        if IsLevelPoolConfig(GeneratorConfig):
            return _LevelPick(Sequence, f"{_SeedRoot(Seed)}-FROM", QuestionNumber, Count)
        Window = _SheetWindow(Sequence, LevelCode, LessonNumber, DpsNumber, Count)
        return Window[(QuestionNumber - 1) % len(Window)] if Window else None
    # IM-L2..L4: odd sums whole, even sums decimal, as on every workbook sheet.
    IsDecimal = _ImDecimalPosition(LevelCode, QuestionNumber)
    Sequence = FromLessSequence(LevelCode, IsDecimal)
    KindCount = max(1, (int(Count) + (0 if IsDecimal else 1)) // 2)
    KindPosition = (QuestionNumber + 1) // 2
    if IsLevelPoolConfig(GeneratorConfig):
        return _LevelPick(Sequence, f"{_SeedRoot(Seed)}-FROM-{'D' if IsDecimal else 'W'}", KindPosition, KindCount)
    Window = _SheetWindow(Sequence, LevelCode, LessonNumber, DpsNumber, KindCount)
    return Window[(KindPosition - 1) % len(Window)] if Window else None


def AllowedAddTimesShapes(LevelCode: str, LessonNumber: int, DpsNumber: int, Count: int,
                          GeneratorConfig: dict | None) -> list[AddTimesShape]:
    if IsLevelPoolConfig(GeneratorConfig):
        return list(_MM_ADD_VISUAL if WorkbookLevelKey(LevelCode) == "MM" else AddTimesSequence(LevelCode))
    return _SheetWindow(AddTimesSequence(LevelCode, LessonNumber, DpsNumber), LevelCode, LessonNumber, DpsNumber, Count)


def AllowedFromLessShapes(LevelCode: str, LessonNumber: int, DpsNumber: int, Count: int,
                          GeneratorConfig: dict | None) -> list[FromLessShape]:
    Key = WorkbookLevelKey(LevelCode)
    if Key in {"MM", "IM-L1"}:
        Sequence = FromLessSequence(LevelCode)
        if IsLevelPoolConfig(GeneratorConfig):
            return list(Sequence)
        return _SheetWindow(Sequence, LevelCode, LessonNumber, DpsNumber, Count)
    if Key is None:
        return []
    Shapes: list[FromLessShape] = []
    for IsDecimal in (False, True):
        Sequence = FromLessSequence(LevelCode, IsDecimal)
        if IsLevelPoolConfig(GeneratorConfig):
            Shapes.extend(Sequence)
        else:
            KindCount = max(1, (int(Count) + (0 if IsDecimal else 1)) // 2)
            Shapes.extend(_SheetWindow(Sequence, LevelCode, LessonNumber, DpsNumber, KindCount))
    return Shapes


# ---------------------------------------------------------------------------
# Number shapes.
# ---------------------------------------------------------------------------

def _Places(Text: str) -> int:
    return len(Text.split(".")[1]) if "." in Text else 0


def _WholeDigits(Value: Decimal) -> int:
    return len(str(int(abs(Value)))) if abs(Value) >= 1 else 1


def _Units(Value: Decimal, Places: int) -> int:
    return int((Value * (Decimal(10) ** Places)).to_integral_value())


def _FromUnits(Units: int, Places: int) -> Decimal:
    return (Decimal(Units) / (Decimal(10) ** Places)).quantize(Decimal(1).scaleb(-Places))


def _Band(Text: str) -> tuple[int, int, int]:
    """(lowest units, highest units, places): about +/-10% of the workbook
    number, never changing its whole-digit count or decimal places. Numbers
    under 10 units stay exact; 10-19 units move by one."""
    Places = _Places(Text)
    Base = _Units(Decimal(Text), Places)
    if Base < 10:
        Spread = 0
    elif Base < 20:
        Spread = 1
    else:
        Spread = max(1, Base // 10)
    Low, High = Base - Spread, Base + Spread
    Digits = _WholeDigits(Decimal(Text))
    Scale = 10 ** Places
    Low = max(Low, (10 ** (Digits - 1) if Digits > 1 else 0) * Scale + (0 if Places == 0 else 1), 1)
    High = min(High, (10 ** Digits) * Scale - 1)
    return Low, High, Places


def _InBand(Value: Decimal, Text: str) -> bool:
    Low, High, Places = _Band(Text)
    if Value != Value.quantize(Decimal(1).scaleb(-Places)):
        return False
    if _WholeDigits(Value) != _WholeDigits(Decimal(Text)):
        return False
    return Low <= _Units(Value, Places) <= High


def _EndsInZero(Units: int) -> bool:
    return Units % 10 == 0


def _PickInBand(Rng: random.Random, Text: str, AvoidZeroEnd: bool) -> Decimal:
    Low, High, Places = _Band(Text)
    Choices = list(range(Low, High + 1))
    if AvoidZeroEnd and (High - Low) >= 1:
        NonZero = [Units for Units in Choices if not _EndsInZero(Units)]
        Choices = NonZero or Choices
    return _FromUnits(Rng.choice(Choices), Places)


def DisplayNumber(Value: Decimal, Places: int) -> int | str:
    """Whole numbers as int; decimals keep the workbook's places ("28.9")."""
    if Places == 0:
        return int(Value)
    return format(Value.quantize(Decimal(1).scaleb(-Places)), "f")


def AnswerDigits(Value: Decimal) -> int:
    Number = Value.to_integral_value() if Value == Value.to_integral_value() else Value.normalize()
    return len("".join(Character for Character in format(abs(Number), "f") if Character.isdigit()))


def AddTimesAnswer(Add: Decimal, Times: int, Method: str) -> Decimal:
    if Method == ABACUS:
        return Add * Decimal(Times)
    return Add * (Decimal(2) ** (int(Times) - 1))


def CappedTimes(Add: Decimal, Shape: AddTimesShape) -> int:
    """Visual sums: the workbook's Times, cut back only as far as needed for
    an answer of at most 5 digits, decimal digits counted (18 Dec rule; kept
    and confirmed by Shailesh 21 Dec: 1.76 doubled 12 times = 3604.48 has 6
    digits, so it is doubled 10 times = 901.12)."""
    Times = int(Shape.Times)
    if Shape.Method != VISUAL:
        return Times
    while Times > 1 and AnswerDigits(AddTimesAnswer(Add, Times, VISUAL)) > SKILL_STACKER_MAX_ANSWER_DIGITS:
        Times -= 1
    return Times


def MakeAddTimes(Shape: AddTimesShape, Rng: random.Random) -> tuple[Decimal, int, Decimal, int]:
    """(Add, Times, answer, decimal places)."""
    Add = _PickInBand(Rng, Shape.Add, AvoidZeroEnd=_Places(Shape.Add) > 0 or Decimal(Shape.Add) >= 20)
    Times = CappedTimes(Add, Shape)
    return Add, Times, AddTimesAnswer(Add, Times, Shape.Method), _Places(Shape.Add)


def TakeAways(Shape: FromLessShape) -> int:
    return int((Decimal(Shape.From) / Decimal(Shape.Less)).to_integral_value(rounding=ROUND_FLOOR))


def MakeFromLess(Shape: FromLessShape, Rng: random.Random) -> tuple[Decimal, Decimal, Decimal, int, int]:
    """(From, Less, answer, From places, Less places). Less is taken away
    exactly as many times as in the workbook sum; the answer (what is left)
    is never 0 and, where the numbers allow, not a tiny leftover."""
    TakeAwayCount = TakeAways(Shape)
    FromPlaces, LessPlaces = _Places(Shape.From), _Places(Shape.Less)
    LessLow, LessHigh, _ = _Band(Shape.Less)
    LessStep = Decimal(1).scaleb(-LessPlaces)
    for _Attempt in range(60):
        From = _PickInBand(Rng, Shape.From, AvoidZeroEnd=FromPlaces > 0)
        # Less must sit in (From / (k + 1), From / k] so it goes exactly k times.
        LowUnits = _Units((From / Decimal(TakeAwayCount + 1)).quantize(LessStep, rounding=ROUND_FLOOR), LessPlaces) + 1
        HighUnits = _Units((From / Decimal(TakeAwayCount)).quantize(LessStep, rounding=ROUND_FLOOR), LessPlaces)
        Low, High = max(LessLow, LowUnits), min(LessHigh, HighUnits)
        Candidates = [Units for Units in range(Low, High + 1) if not _EndsInZero(Units)]
        Rng.shuffle(Candidates)
        for Units in Candidates:
            Less = _FromUnits(Units, LessPlaces)
            Left = From - Less * TakeAwayCount
            if Left <= 0 or Left >= Less:
                continue
            if Left < Less * Decimal("0.05"):
                continue
            if _WholeDigits(Less) != _WholeDigits(Decimal(Shape.Less)):
                continue
            return From, Less, Left, FromPlaces, LessPlaces
    From, Less = Decimal(Shape.From), Decimal(Shape.Less)
    return From, Less, From - Less * TakeAwayCount, FromPlaces, LessPlaces


def AddTimesFitsShape(Add: Decimal, Times: int, Answer: Decimal, Shape: AddTimesShape) -> bool:
    if not _InBand(Add, Shape.Add) and Add != Decimal(Shape.Add):
        return False
    if int(Times) != CappedTimes(Add, Shape):
        return False
    return Answer == AddTimesAnswer(Add, int(Times), Shape.Method)


def FromLessFitsShape(From: Decimal, Less: Decimal, Answer: Decimal, Shape: FromLessShape) -> bool:
    IsExact = From == Decimal(Shape.From) and Less == Decimal(Shape.Less)
    if not IsExact and not (_InBand(From, Shape.From) and _InBand(Less, Shape.Less)):
        return False
    if Less <= 0:
        return False
    TakeAwayCount = int((From / Less).to_integral_value(rounding=ROUND_FLOOR))
    if TakeAwayCount != TakeAways(Shape):
        return False
    Left = From - Less * TakeAwayCount
    if Left <= 0:
        return False
    return abs(Answer - Left) < Decimal("0.0001")
