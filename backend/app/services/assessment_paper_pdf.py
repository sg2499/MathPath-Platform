"""Hard-copy PDF of a published level assessment (2026-12-09, Shailesh).

"the creation and everything else remains as it is only the hard copy version
gets created through the pdf adhering to all the rules and formats for the hard
copy across different levels" ... "the visuals, structuring, layout should be
taken from the old formats but the new pdfs must be visually top notch, world
class and professional ... the numbers ... must follow the alignment perfectly
and the operation symbols must be aligned in a vertical stack perfectly".

The paper is drawn from the stored version (the exact questions, order, marks
and answers every online student gets). Its structure is MathPath's printed
papers (IM-2, IM-3, IM-4, Master Module): a header, the student details, one
lettered section at a time, each question type in its own table (column sums
ten to a row, SL | number | x | number | answer in two blocks ...) and a
Marks & Progress Report page. Its look is new:

- Fredoka for headings (the logo's rounded letters) and Nunito for text and
  numbers. Nunito's digits are all one width, so place values line up.
- Column sums are drawn, not typed: every number in a column is right-aligned
  to one edge (decimals padded to the same places, as the online paper does),
  and every + and - sits in one column of its own. On the answer key the
  answer lines up under the same digits.
- Rounded tables, soft versions of the old blue / yellow / pink cells, a
  lettered badge per section with an ABACUS or VISUAL tag, and an abacus-bead
  rule as the paper's signature. Black and white keeps the same layout.

The answer key prints the stored answers, and only after every one has been
worked out again independently (CheckAnswer); any disagreement stops the key,
so a wrong key can never be printed.
"""
from __future__ import annotations

import io
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas
from app.services.assessment_section_methods import MethodLabel, QuestionMethod, SectionMethods
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageTemplate,
    Flowable,
    Image,
    KeepInFrame,
    KeepTogether,
    PageBreak,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

# ---------------------------------------------------------------- fonts

_FONT_FILES = {
    "MP-Body": "Nunito-Regular.ttf",
    "MP-Semi": "Nunito-SemiBold.ttf",
    "MP-Bold": "Nunito-Bold.ttf",
    "MP-Black": "Nunito-ExtraBold.ttf",
    "MP-Head": "Fredoka-SemiBold.ttf",
    "MP-HeadMed": "Fredoka-Medium.ttf",
}
_FALLBACK_FILES = (
    (str(Path(__file__).resolve().parent.parent / "assets" / "fonts" / "DejaVuSans.ttf"), str(Path(__file__).resolve().parent.parent / "assets" / "fonts" / "DejaVuSans-Bold.ttf")),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
)
ASSETS = Path(__file__).resolve().parent.parent / "assets"
FONT_DIRS = [ASSETS / "fonts"]
_GLYPHS: dict[str, set[int]] = {}
F_BODY = F_SEMI = F_BOLD = F_BLACK = F_HEAD = F_HEADMED = "Helvetica"
F_FALLBACK = F_FALLBACK_BOLD = "Helvetica"


def _Register(Name: str, Path_: Path) -> bool:
    try:
        Font = TTFont(Name, str(Path_))
        pdfmetrics.registerFont(Font)
        _GLYPHS[Name] = set(getattr(Font.face, "charToGlyph", {}).keys())
        return True
    except Exception:
        return False


def _RegisterFonts() -> None:
    global F_BODY, F_SEMI, F_BOLD, F_BLACK, F_HEAD, F_HEADMED, F_FALLBACK, F_FALLBACK_BOLD
    for Regular, Bold in _FALLBACK_FILES:
        if Path(Regular).exists() and Path(Bold).exists():
            if _Register("MP-Fallback", Path(Regular)) and _Register("MP-FallbackBold", Path(Bold)):
                F_FALLBACK, F_FALLBACK_BOLD = "MP-Fallback", "MP-FallbackBold"
                break
    Folder = next((d for d in FONT_DIRS if all((d / f).is_file() for f in _FONT_FILES.values())), None)
    if Folder and all(_Register(Name, Folder / File) for Name, File in _FONT_FILES.items()):
        F_BODY, F_SEMI, F_BOLD, F_BLACK, F_HEAD, F_HEADMED = "MP-Body", "MP-Semi", "MP-Bold", "MP-Black", "MP-Head", "MP-HeadMed"
        pdfmetrics.registerFontFamily("MP-Body", normal="MP-Body", bold="MP-Bold", italic="MP-Body", boldItalic="MP-Bold")
        pdfmetrics.registerFontFamily("MP-Semi", normal="MP-Semi", bold="MP-Black", italic="MP-Semi", boldItalic="MP-Black")
    elif F_FALLBACK != "Helvetica":
        F_BODY = F_SEMI = F_HEADMED = F_FALLBACK
        F_BOLD = F_BLACK = F_HEAD = F_FALLBACK_BOLD


_RegisterFonts()


def _Supported(Font: str, Char: str) -> bool:
    Glyphs = _GLYPHS.get(Font)
    return True if Glyphs is None else ord(Char) in Glyphs


def _FallbackFor(Font: str) -> str:
    return F_FALLBACK_BOLD if Font in (F_BOLD, F_BLACK, F_HEAD) else F_FALLBACK


def _Runs(Text: str, Font: str) -> list[tuple[str, str]]:
    """Splits text into runs a font can draw; a glyph the font lacks (Nunito
    has no ∛) is drawn in the fallback face."""
    Runs: list[tuple[str, str]] = []
    for Char in Text:
        Use = Font if _Supported(Font, Char) else _FallbackFor(Font)
        if Runs and Runs[-1][1] == Use:
            Runs[-1] = (Runs[-1][0] + Char, Use)
        else:
            Runs.append((Char, Use))
    return Runs


def TextWidth(Text: str, Font: str, Size: float) -> float:
    return sum(pdfmetrics.stringWidth(Run, F, Size) for Run, F in _Runs(Text, Font))


def DrawText(Canvas, X: float, Y: float, Text: str, Font: str, Size: float, Align: str = "left") -> None:
    Width = TextWidth(Text, Font, Size)
    if Align == "right":
        X -= Width
    elif Align == "center":
        X -= Width / 2
    for Run, F in _Runs(Text, Font):
        Canvas.setFont(F, Size)
        Canvas.drawString(X, Y, Run)
        X += pdfmetrics.stringWidth(Run, F, Size)


def Markup(Text: str, Font: str) -> str:
    """Escaped paragraph markup with fallback-font runs where needed."""
    Out = []
    for Run, F in _Runs(str(Text), Font):
        Safe = Run.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        Out.append(Safe if F == Font else f'<font name="{F}">{Safe}</font>')
    return "".join(Out)


def _Esc(Text: Any) -> str:
    return str(Text if Text is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------- logo

# Made once from frontend/public/mathpath-logo.png (720 px wide, on white, in
# colour and in grey), so printing needs no image library.
LOGO_RATIO = 345 / 720
_LogoCache: dict[str, bytes | None] = {}


def _LogoBytes(Colour: bool) -> bytes | None:
    Key = "colour" if Colour else "grey"
    if Key not in _LogoCache:
        File = ASSETS / "assessment_paper" / f"logo-{Key}.png"
        _LogoCache[Key] = File.read_bytes() if File.is_file() else None
    return _LogoCache[Key]


def _Logo(Width: float, Colour: bool):
    Data = _LogoBytes(Colour)
    if not Data:
        return Paragraph("MathPath", ParagraphStyle("lg", fontName=F_HEAD, fontSize=18))
    return Image(io.BytesIO(Data), width=Width, height=Width * LOGO_RATIO)


# ---------------------------------------------------------------- palette

def _C(Hex: str):
    return colors.HexColor(Hex)


class Palette:
    def __init__(self, Colour: bool):
        self.Colour = Colour
        if Colour:
            self.Ink = _C("#1B2440")
            self.Muted = _C("#687089")
            self.Faint = _C("#A3AABB")
            self.Line = _C("#D3DAE4")
            self.Frame = _C("#9BA7B9")
            self.Magenta = _C("#D6247F")
            self.Blue = _C("#1F8FD0")
            self.Band = _C("#EAF6E7")
            self.BandEdge = _C("#BFE0B8")
            self.Badge = _C("#2E9D5A")
            self.NumFill = _C("#E5F2FC")
            self.NumInk = _C("#1D6FA8")
            self.QFill = _C("#FFF8D9")
            self.QRule = _C("#EFE2A6")
            self.AFill = _C("#FDEBF4")
            self.AEdge = _C("#E9A9C9")
            self.Head = _C("#F2F5F9")
            self.Panel = _C("#F6F8FB")
            self.KeyInk = _C("#0B5CAD")
            self.BeadA = [_C("#D6247F"), _C("#E862A6")]
            self.BeadB = [_C("#1F8FD0"), _C("#5BB2E6")]
            self.Rod = _C("#B8C1CF")
        else:
            self.Ink = _C("#111111")
            self.Muted = _C("#505050")
            self.Faint = _C("#8A8A8A")
            self.Line = _C("#B5B5B5")
            self.Frame = _C("#555555")
            self.Magenta = _C("#222222")
            self.Blue = _C("#222222")
            self.Band = _C("#F0F0F0")
            self.BandEdge = _C("#BDBDBD")
            self.Badge = _C("#111111")
            self.NumFill = _C("#F5F5F5")
            self.NumInk = _C("#111111")
            self.QFill = colors.white
            self.QRule = _C("#D9D9D9")
            self.AFill = colors.white
            self.AEdge = _C("#555555")
            self.Head = _C("#F0F0F0")
            self.Panel = _C("#F7F7F7")
            self.KeyInk = _C("#000000")
            self.BeadA = [_C("#3A3A3A"), _C("#8C8C8C")]
            self.BeadB = [_C("#3A3A3A"), _C("#8C8C8C")]
            self.Rod = _C("#9E9E9E")


def PS(Name: str, Font: str, Size: float, Colour, Align=TA_LEFT, Leading: float | None = None, Space: float = 0) -> ParagraphStyle:
    return ParagraphStyle(Name, fontName=Font, fontSize=Size, leading=Leading or Size * 1.25, textColor=Colour, alignment=Align, spaceAfter=Space)


# ---------------------------------------------------------------- values

def FormatValue(Value: Any) -> str:
    """The number exactly as the online paper shows it (MathQuestionDisplay's
    FormatValue): integers as they are, floats without float noise."""
    if Value is None:
        return ""
    if isinstance(Value, bool):
        return str(Value)
    if isinstance(Value, int):
        return str(Value)
    if isinstance(Value, float):
        if Value.is_integer():
            return str(int(Value))
        Text = f"{Value:.8f}".rstrip("0").rstrip(".")
        return Text
    return str(Value).strip()


def _Minus(Text: str) -> str:
    return Text.replace("-", "−") if re.fullmatch(r"-?[\d.,]+", Text or "") else Text


def StackRows(Operands: list[Any], Operators: list[str]) -> list[str]:
    """Column-sum rows as the online stack shows them (VerticalQuestion's
    BuildStackRows): the first row has no sign; a negative number, or one after
    a minus, is shown with a minus; additions are shown plain (IM-2 style)."""
    Rows: list[str] = []
    for Index, Operand in enumerate(Operands):
        Text = FormatValue(Operand)
        Operator = "" if Index == 0 else str(Operators[Index] if Index < len(Operators) else "").strip()
        Negative = Text.startswith("-")
        Digits = Text[1:] if Negative else Text
        if Negative or Operator in ("-", "−"):
            Rows.append("−" + Digits)
        else:
            Rows.append(Digits)
    return Rows


def ExpressionText(Question: dict[str, Any]) -> str:
    """The one-line sum exactly as the online paper writes it (stored question
    text first, else built from the numbers the way BuildExpression does)."""
    Stored = (Question.get("questionText") or (Question.get("metadata") or {}).get("question_text") or "").strip()
    if Stored:
        Text = Stored
    else:
        Operands = Question.get("operands") or []
        Operators = [str(o or "").strip() for o in (Question.get("operators") or [])]
        Parts = []
        for Index, Operand in enumerate(Operands):
            Value = FormatValue(Operand)
            if Index == 0:
                Parts.append(Value)
                continue
            Op = Operators[Index] if Index < len(Operators) and Operators[Index] else "+"
            Parts.append({"+%": f"+ {Value}%", "-%": f"− {Value}%", "×%": f"× {Value}%", "%": f"% {Value}"}.get(Op, f"{Op} {Value}"))
        Text = " ".join(Parts)
    Text = re.sub(r"\s*=\s*\?\s*$", "", Text)
    Text = re.sub(r"(?<=\s)-(?=\s)", "−", Text)
    Text = re.sub(r"(?<=\()-(?=\d)", "−", Text)
    Text = Text.replace(" -% ", " −% ")
    return Text


def KeyAnswerText(Question: dict[str, Any]) -> str:
    """The stored answer as the key prints it. A decimal column sum keeps its
    question's decimal places (4.4 is printed 4.40 when the sum is set to 2
    places); the value itself is never changed or rounded."""
    Text = FormatValue(Question.get("correctAnswer"))
    Places = (Question.get("metadata") or {}).get("decimal_places")
    Display = str(Question.get("displayType") or "").upper()
    if Display in ("VERTICAL", "VISUAL_STACK", "STACK") and isinstance(Places, int) and Places > 0 and re.fullmatch(r"-?\d+(\.\d+)?", Text):
        Current = len(Text.split(".")[1]) if "." in Text else 0
        if Current < Places:
            Text = (Text if "." in Text else Text + ".") + "0" * (Places - Current)
    return Text


def SectionTopic(Title: str) -> str:
    Text = re.sub(r"^\s*Section\s+\d+\s*[-–:]\s*", "", Title or "").strip()
    return Text.upper()


def SectionLetter(Number: int) -> str:
    return chr(ord("A") + Number - 1) if 1 <= Number <= 26 else str(Number)


def LevelDisplayName(ModuleCode: str, LevelCode: str, LevelName: str | None) -> str:
    Match = re.search(r"L(\d+)$", LevelCode or "")
    Number = Match.group(1) if Match else ""
    Base = {
        "IM": "Intermediate Level",
        "PM": "Preparatory Level",
        "YLM": "Young Learners Level",
        "BM": "Bridge Level",
    }.get((ModuleCode or "").upper())
    if (ModuleCode or "").upper() == "MM":
        return "Master Module" + (f" – Level {Number}" if Number and Number != "1" else "")
    if Base and Number:
        return f"{Base} – {Number}"
    return LevelName or LevelCode or ""


def _Num(Value: Any) -> Decimal | None:
    try:
        Text = FormatValue(Value).replace(",", "").replace("−", "-").strip()
        return Decimal(Text)
    except (InvalidOperation, ValueError):
        return None


def _Round2(Value: Decimal) -> Decimal:
    return Value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------- answer checks

class AnswerCheckError(Exception):
    pass


def _SafeEvaluate(Expression: str) -> Decimal | None:
    """Exact Decimal value of a paper expression (+ − × ÷, brackets, ², ³, √, ∛).
    Returns None when the text is not a plain arithmetic expression."""
    Text = Expression.replace("−", "-").replace("×", "*").replace("x", "*").replace("÷", "/").replace(" ", "")
    if not Text or re.search(r"[^0-9.+\-*/()²³√∛]", Text):
        return None
    Tokens = re.findall(r"\d+\.?\d*|[+\-*/()²³√∛]", Text)
    if "".join(Tokens) != Text:
        return None
    Position = 0

    def Peek():
        return Tokens[Position] if Position < len(Tokens) else None

    def Take():
        nonlocal Position
        Token = Tokens[Position]
        Position += 1
        return Token

    def Root(Value: Decimal, Degree: int) -> Decimal:
        Guess = Decimal(round(float(Value) ** (1.0 / Degree)))
        if Guess ** Degree != Value:
            raise AnswerCheckError("ROOT_NOT_EXACT")
        return Guess

    def Factor() -> Decimal:
        Token = Peek()
        if Token == "-":
            Take()
            return -Factor()
        if Token == "+":
            Take()
            return Factor()
        if Token in ("√", "∛"):
            Take()
            return Root(Factor(), 2 if Token == "√" else 3)
        if Token == "(":
            Take()
            Value = Expr()
            if Take() != ")":
                raise AnswerCheckError("BRACKET")
            Base = Value
        else:
            Base = Decimal(Take())
        while Peek() in ("²", "³"):
            Base = Base ** (2 if Take() == "²" else 3)
        return Base

    def Term() -> Decimal:
        Value = Factor()
        while Peek() in ("*", "/"):
            if Take() == "*":
                Value *= Factor()
            else:
                Value /= Factor()
        return Value

    def Expr() -> Decimal:
        Value = Term()
        while Peek() in ("+", "-"):
            if Take() == "+":
                Value += Term()
            else:
                Value -= Term()
        return Value

    try:
        from decimal import localcontext

        with localcontext() as Context:
            Context.prec = 40
            Value = Expr()
        if Position != len(Tokens):
            return None
        return Value
    except AnswerCheckError:
        raise
    except Exception:
        return None


def _Matches(Worked: Decimal, Stored: Decimal) -> bool:
    """The stored answer equals the worked answer exactly, or (for a sum that
    does not come out exactly) the worked answer rounded to 2 decimals."""
    return Worked == Stored or _Round2(Worked) == Stored


def _Position(Value: Decimal) -> int:
    """Workbook position of a number's first non-zero digit: the count of
    whole-number digits, or minus the zeros straight after the point."""
    Value = abs(Value)
    if Value >= 1:
        return len(str(int(Value)))
    Text = format(Value.normalize(), "f").split(".")[1]
    return -(len(Text) - len(Text.lstrip("0")))


def CheckAnswer(Question: dict[str, Any]) -> str:
    """Works the question out again, independently of the generator, and
    returns how it was checked. Raises AnswerCheckError on a disagreement."""
    Display = str(Question.get("displayType") or "").upper()
    Operands = Question.get("operands") or []
    Operators = [str(o or "").strip() for o in (Question.get("operators") or [])]
    StoredText = FormatValue(Question.get("correctAnswer"))
    Metadata = Question.get("metadata") or {}

    def Fail(Worked: Any) -> None:
        raise AnswerCheckError(f"Q{Question.get('questionNumber')}: stored {StoredText}, worked {Worked}")

    if "," in StoredText:  # quotient, remainder
        if len(Operands) == 2:
            A, B = _Num(Operands[0]), _Num(Operands[1])
            if A is not None and B:
                Q, R = divmod(A, B)
                Parts = [p.strip() for p in StoredText.split(",")]
                if [Decimal(Parts[0]), Decimal(Parts[1])] != [Q, R]:
                    Fail(f"{Q}, {R}")
                return "quotient-remainder"
        return "unchecked"

    Stored = _Num(StoredText)
    if Stored is None:
        return "unchecked"

    if Display in ("VERTICAL", "VISUAL_STACK", "STACK"):
        Total = Decimal(0)
        for Row in StackRows(Operands, Operators):
            Value = _Num(Row.replace("−", "-"))
            if Value is None:
                return "unchecked"
            Total += Value
        if Total != Stored:
            Fail(Total)
        return "column-sum"

    if Display == "FINANCIAL_TABLE":
        Mode = str(Metadata.get("financial_mode") or "").upper()
        Caption = str(Question.get("questionText") or "").lower()
        Values = [_Num(v) for v in Operands]
        if Mode == "SIMPLE_INTEREST":
            P, T, R = Values[:3]
            Worked = P * T * R / 100
        elif Mode in ("PROFIT", "LOSS"):
            Cp, Sp = Values[:2]
            Diff = (Sp - Cp) if Mode == "PROFIT" else (Cp - Sp)
            Worked = Diff * 100 / Cp if "%" in Caption else Diff
        elif Mode == "FIND_SELLING_PRICE":
            Cp, Pct = Values[:2]
            Loss = "loss" in " ".join(Operators).lower()
            Worked = Cp - Cp * Pct / 100 if Loss else Cp + Cp * Pct / 100
        elif Mode == "FIND_COST_PRICE":
            Sp, Pct = Values[:2]
            Loss = "loss" in " ".join(Operators).lower()
            Worked = Sp / (1 - Pct / 100) if Loss else Sp / (1 + Pct / 100)
        else:
            return "unchecked"
        if not _Matches(Worked, Stored):
            Fail(Worked)
        return "financial"

    if Display in ("SKILL_STACKER_TABLE", "CONCEPT_DRILL_TABLE", "CONCEPT_DRILL_MULTIPLY", "CONCEPT_DRILL_DIVIDE"):
        A, B = _Num(Operands[0]), _Num(Operands[1])
        Labels = [o.upper() for o in Operators]
        if Labels[:2] == ["ADD", "TIMES"]:
            Linear = A * B
            Doubling = A * (2 ** (int(B) - 1))
            if Stored not in (Linear, Doubling):
                Fail(f"{Linear} or {Doubling}")
            return "skill-stacker"
        if Labels[:2] == ["FROM", "LESS"]:
            if Stored != A % B:
                Fail(A % B)
            return "concept-drill"
        return "unchecked"

    if Display == "ANSWER_POSITION":
        Labels = [o.upper() for o in Operators]
        if Labels[:2] == ["POSITION", "NUMBER"]:
            Position = int(_Num(Operands[0]))
            # the digits of the number, point removed (2.6884 at -1 is 0.026884)
            Digits = FormatValue(Operands[1]).replace("-", "").replace(".", "").lstrip("0")
            if not Digits.isdigit():
                return "unchecked"
            Worked = Decimal("0." + Digits) * (Decimal(10) ** Position)
            if Worked != Stored:
                Fail(Worked)
            return "write-from-position"
        if Labels == ["NUMBER"]:
            Worked = _Position(_Num(Operands[0]))
            if Worked != Stored:
                Fail(Worked)
            return "position"
        Text = ExpressionText(Question)
        Value = _SafeEvaluate(Text)
        if Value is None:
            return "unchecked"
        A, B = (_Num(Operands[0]), _Num(Operands[1])) if len(Operands) == 2 else (None, None)
        Candidates = {_Position(Value)}
        if A is not None and B is not None:
            Candidates.add(_Position(A) + _Position(B))
            Candidates.add(_Position(A) + _Position(B) - 1)
        if int(Stored) not in Candidates:
            Fail(Candidates)
        return "answer-position"

    if Display in ("EXPRESSION_WORKSHEET", "EXPRESSION", "COMPACT_EXPRESSION"):
        Text = ExpressionText(Question)
        if "%" in Text and len(Operands) == 2:
            Base, Pct = _Num(Operands[0]), _Num(Operands[1])
            Op = Operators[1] if len(Operators) > 1 else ""
            Worked = {"×%": Base * Pct / 100, "-%": Base - Base * Pct / 100, "+%": Base + Base * Pct / 100}.get(Op)
            if Worked is None:
                return "unchecked"
            if not _Matches(Worked, Stored):
                Fail(Worked)
            return "percentage"
        Value = _SafeEvaluate(Text)
        if Value is None:
            return "unchecked"
        if not _Matches(Value, Stored):
            Fail(Value)
        return "expression"

    return "unchecked"


def CheckAllAnswers(Questions: list[dict[str, Any]]) -> dict[str, int]:
    Summary: dict[str, int] = {}
    Problems: list[str] = []
    for Question in Questions:
        try:
            Kind = CheckAnswer(Question)
        except AnswerCheckError as Error:
            Problems.append(str(Error))
            continue
        Summary[Kind] = Summary.get(Kind, 0) + 1
    if Problems:
        raise AnswerCheckError("; ".join(Problems))
    return Summary


# ---------------------------------------------------------------- grouping

def _Kind(Question: dict[str, Any]) -> str:
    Display = str(Question.get("displayType") or "").upper()
    Operators = [str(o or "").strip() for o in (Question.get("operators") or [])]
    Operands = Question.get("operands") or []
    Upper = [o.upper() for o in Operators]
    if Display in ("VERTICAL", "VISUAL_STACK", "STACK", ""):
        return "stack"
    if Display == "ANSWER_POSITION":
        if Upper[:2] == ["POSITION", "NUMBER"]:
            return "position-table"
        if Upper == ["NUMBER"]:
            return "first-natural"
        return "expression"
    if Display == "FINANCIAL_TABLE":
        return "financial"
    if Display == "COMPACT_EXPRESSION":
        return "compact"
    if Display in ("SKILL_STACKER_TABLE", "CONCEPT_DRILL_TABLE", "CONCEPT_DRILL_MULTIPLY", "CONCEPT_DRILL_DIVIDE", "CONCEPT_DRILL_RANGE_SUM"):
        return "pair"
    if len(Operands) == 2 and len(Operators) >= 2 and Operators[1] in ("×", "÷", "x", "X", "/"):
        return "binary"
    return "expression"


def _GroupKey(Question: dict[str, Any]) -> tuple:
    Kind = _Kind(Question)
    Operators = tuple(str(o or "").strip().upper() for o in (Question.get("operators") or []))
    if Kind == "pair":
        Range = str(Question.get("displayType") or "").upper() == "CONCEPT_DRILL_RANGE_SUM"
        return (Kind, Operators[:2], "" if Range else str(Question.get("questionText") or (Question.get("metadata") or {}).get("question_text") or "").strip().upper(), Range)
    if Kind == "financial":
        return (Kind, Operators)
    if Kind == "position-table":
        return (Kind, str(Question.get("questionText") or "").strip().upper())
    return (Kind,)


def BuildSections(Questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    Sections: list[dict[str, Any]] = []
    for Question in sorted(Questions, key=lambda q: int(q.get("questionNumber") or 0)):
        Metadata = Question.get("metadata") or {}
        Number = int(Metadata.get("assessmentSectionNumber") or 1)
        Title = str(Metadata.get("assessmentSectionTitle") or Metadata.get("lesson_title") or f"Section {Number}")
        if not Sections or Sections[-1]["number"] != Number:
            Sections.append({"number": Number, "title": Title, "key": str(Metadata.get("assessmentSectionKey") or ""), "questions": [], "groups": []})
        Sections[-1]["questions"].append(Question)
    for Section in Sections:
        for Question in Section["questions"]:
            Key = _GroupKey(Question)
            if not Section["groups"] or Section["groups"][-1]["key"] != Key:
                Section["groups"].append({"key": Key, "kind": Key[0], "questions": []})
            Section["groups"][-1]["questions"].append(Question)
        Section["marks"] = sum(_Marks(q) for q in Section["questions"])
        Each = sorted({_Marks(q) for q in Section["questions"]})
        Section["marksEach"] = Each[0] if len(Each) == 1 else None
    return Sections


def _Marks(Question: dict[str, Any]) -> float:
    for Key in ("marks", "questionMarks"):
        if Question.get(Key) not in (None, ""):
            return float(Question[Key])
    return float((Question.get("metadata") or {}).get("questionMarks") or 1)


def _MarksText(Value: float) -> str:
    return str(int(Value)) if float(Value).is_integer() else f"{Value:g}"




# ---------------------------------------------------------------- page geometry

PAGE_W, PAGE_H = A4
MARGIN_X = 14 * mm
CONTENT_W = PAGE_W - 2 * MARGIN_X
ROW_H = 8.2 * mm


class Density:
    """Row metrics. A section is drawn at the roomy setting when it fits; the
    compact one is used only when that is what keeps the section on one page."""

    def __init__(self, Compact: bool = False):
        self.Compact = Compact
        self.RowH = 7.0 * mm if Compact else ROW_H
        self.HeadH = 5.8 * mm if Compact else 6.4 * mm
        self.Pitch = 6.0 * mm if Compact else 6.9 * mm
        self.NumRowH = 6.0 * mm if Compact else 6.6 * mm
        self.AnswerH = 9.0 * mm if Compact else 10.5 * mm
GUTTER = 4 * mm
NUMBER_SIZE = 12.5


def _PadDecimals(Digits: str, Places: int) -> str:
    if Places <= 0:
        return Digits
    Whole, _, Fraction = Digits.partition(".")
    return f"{Whole}.{Fraction.ljust(Places, '0')}"


def _Places(Digits: str) -> int:
    return len(Digits.split(".")[1]) if "." in Digits else 0


def StackParts(Operands: list[Any], Operators: list[str]) -> list[tuple[str, str]]:
    """(sign, digits) for each row of a column sum, as the online stack shows
    it: the first row carries a sign only when it is negative; every later row
    shows + or −. Decimals are padded to the same places so the points line up
    (the online decimal stack pads the same way); the values never change."""
    Rows: list[tuple[str, str]] = []
    for Index, Operand in enumerate(Operands):
        Text = FormatValue(Operand)
        Operator = "" if Index == 0 else str(Operators[Index] if Index < len(Operators) else "").strip()
        Negative = Text.startswith("-")
        Digits = Text[1:] if Negative else Text
        Sign = "−" if (Negative or Operator in ("-", "−")) else ("" if Index == 0 else "+")
        Rows.append((Sign, Digits))
    Places = max((_Places(d) for _, d in Rows), default=0)
    return [(s, _PadDecimals(d, Places)) for s, d in Rows]


def StackAnswerParts(Question: dict[str, Any], Rows: list[tuple[str, str]]) -> tuple[str, str]:
    Text = KeyAnswerText(Question)
    Negative = Text.startswith("-")
    Digits = Text[1:] if Negative else Text
    Places = max((_Places(d) for _, d in Rows), default=0)
    if Places and re.fullmatch(r"\d+(\.\d+)?", Digits) and _Places(Digits) < Places:
        Digits = _PadDecimals(Digits, Places)
    return ("−" if Negative else "", Digits)


# ---------------------------------------------------------------- drawn pieces

class Cell(Flowable):
    """A single line that never wraps: it steps down in size until it fits."""

    def __init__(self, Text: str, Font: str, Size: float, Colour, Align: str = "center", Pad: float = 2.2 * mm, MinSize: float = 6.5, PadRight: float | None = None):
        super().__init__()
        self.Text, self.Font, self.Size, self.Colour, self.Align, self.Pad, self.MinSize = str(Text), Font, Size, Colour, Align, Pad, MinSize
        self.PadRight = Pad if PadRight is None else PadRight
        self.Use = Size
        self.W = 0

    def wrap(self, AvailWidth, AvailHeight):
        Size = self.Size
        while Size > self.MinSize and TextWidth(self.Text, self.Font, Size) > AvailWidth - self.Pad - self.PadRight:
            Size -= 0.25
        self.Use, self.W = Size, AvailWidth
        return AvailWidth, Size * 1.05

    def draw(self):
        self.canv.setFillColor(self.Colour)
        Y = self.Use * 0.2
        if self.Align == "right":
            DrawText(self.canv, self.W - self.PadRight, Y, self.Text, self.Font, self.Use, "right")
        elif self.Align == "left":
            DrawText(self.canv, self.Pad, Y, self.Text, self.Font, self.Use, "left")
        else:
            DrawText(self.canv, self.W / 2, Y, self.Text, self.Font, self.Use, "center")


class StackGeometry:
    """x positions for one column sum.

    - Every number in the section ends on one common right edge (the same in
      every column), so units sit under units and points under points.
    - Each sum's signs form their own column, placed just left of that sum's
      widest number: aligned top to bottom, and close to the numbers rather
      than out at the edge of the box.
    - On the key the answer ends on the same right edge; if it is wider than
      the rows or narrower, a negative answer's minus sits right against it.
    """

    def __init__(self, Rows: list[tuple[str, str]], Answer: tuple[str, str] | None, CellW: float, Size: float | None = None, NumWidth: float | None = None):
        Digits = [d for _, d in Rows] + ([Answer[1]] if Answer else [])
        Fixed = Size is not None
        Size = Size or NUMBER_SIZE
        while True:
            NumW = NumWidth if (Fixed and NumWidth) else max(TextWidth(d, F_BOLD, Size) for d in Digits)
            SignW = TextWidth("−", F_BOLD, Size)
            Gap = 0.2 * Size
            Block = SignW + Gap + NumW
            if Fixed or Block <= CellW - 2.2 * mm or Size <= 7:
                break
            Size -= 0.25
        self.Size = Size
        self.NumRight = (CellW + Block) / 2
        RowsW = max((TextWidth(d, F_BOLD, Size) for _, d in Rows), default=0)
        self.SignX = self.NumRight - RowsW - Gap - SignW / 2
        AnswerW = TextWidth(Answer[1], F_BLACK, Size) if Answer else 0
        # a negative answer is a signed number, so its minus sits tight against it
        self.AnswerSignX = self.NumRight - AnswerW - Gap - SignW / 2


class StackCell(Flowable):
    def __init__(self, Rows, Geometry: StackGeometry, CellW: float, Depth: int, P: Palette, Pitch: float = 6.9 * mm, Blank: bool = False):
        super().__init__()
        self.Rows, self.G, self.W, self.Depth, self.P, self.Blank = Rows, Geometry, CellW, Depth, P, Blank
        self.Pitch = Pitch
        self.H = Depth * self.Pitch + 1.6 * mm

    def wrap(self, AvailWidth, AvailHeight):
        return self.W, self.H

    def draw(self):
        C, P, G = self.canv, self.P, self.G
        Top = self.H - 0.8 * mm
        if self.Blank:
            return
        for Index in range(self.Depth):
            if Index:
                C.setStrokeColor(P.QRule)
                C.setLineWidth(0.4)
                Y = Top - Index * self.Pitch
                C.line(1.6 * mm, Y, self.W - 1.6 * mm, Y)
            if Index >= len(self.Rows):
                continue
            Sign, Digits = self.Rows[Index]
            Base = Top - (Index + 1) * self.Pitch + (self.Pitch - G.Size * 0.72) / 2
            if Sign:
                C.setFillColor(P.Muted if Sign == "+" else P.Ink)
                DrawText(C, G.SignX, Base, Sign, F_BOLD, G.Size, "center")
            C.setFillColor(P.Ink)
            DrawText(C, G.NumRight, Base, Digits, F_BOLD, G.Size, "right")


class StackAnswer(Flowable):
    def __init__(self, Answer: tuple[str, str] | None, Geometry: StackGeometry, CellW: float, P: Palette, Height: float = 10.5 * mm):
        super().__init__()
        self.Answer, self.G, self.W, self.P = Answer, Geometry, CellW, P
        self.H = Height

    def wrap(self, AvailWidth, AvailHeight):
        return self.W, self.H

    def draw(self):
        if not self.Answer:
            return
        C, G = self.canv, self.G
        Base = (self.H - G.Size * 0.72) / 2
        C.setFillColor(self.P.KeyInk)
        if self.Answer[0]:
            DrawText(C, G.AnswerSignX, Base, self.Answer[0], F_BLACK, G.Size, "center")
        DrawText(C, G.NumRight, Base, self.Answer[1], F_BLACK, G.Size, "right")


class BeadRule(Flowable):
    """The paper's signature: an abacus rod with soroban (bicone) beads."""

    def __init__(self, Width: float, P: Palette, Height: float = 4.6 * mm, Left: int = 4, Right: int = 1):
        super().__init__()
        self.W, self.P, self.H, self.Left, self.Right = Width, P, Height, Left, Right

    def wrap(self, AvailWidth, AvailHeight):
        return self.W, self.H

    def _Bead(self, X: float, Y: float, W: float, H: float, Fill):
        C = self.canv
        Path_ = C.beginPath()
        Path_.moveTo(X - W / 2, Y)
        Path_.lineTo(X - W / 4.2, Y + H / 2)
        Path_.lineTo(X + W / 4.2, Y + H / 2)
        Path_.lineTo(X + W / 2, Y)
        Path_.lineTo(X + W / 4.2, Y - H / 2)
        Path_.lineTo(X - W / 4.2, Y - H / 2)
        Path_.close()
        C.setFillColor(Fill)
        C.setStrokeColor(colors.white)
        C.setLineWidth(0.5)
        C.drawPath(Path_, fill=1, stroke=1)

    def draw(self):
        C, P = self.canv, self.P
        Y = self.H / 2
        C.setStrokeColor(P.Rod)
        C.setLineWidth(0.9)
        C.line(0, Y, self.W, Y)
        BW, BH = 4.4 * mm, 3.6 * mm
        for Index in range(self.Left):
            self._Bead(BW / 2 + Index * BW * 0.98, Y, BW, BH, P.BeadA[Index % 2])
        for Index in range(self.Right):
            self._Bead(self.W - BW / 2 - Index * BW * 0.98, Y, BW, BH, P.BeadB[Index % 2])


class SectionHeader(Flowable):
    def __init__(self, Section: dict[str, Any], P: Palette, Width: float = CONTENT_W):
        super().__init__()
        self.S, self.P, self.W = Section, P, Width
        self.H = 10.6 * mm
        Topic = re.sub(r"^\s*Section\s+\d+\s*[-–:]\s*", "", Section["title"] or "").strip()
        Topic = re.sub(r"\s*\((abacus|visual)\)\s*$", "", Topic, flags=re.I).strip()
        self.Topic = Topic
        self.Methods: list[str] = list(Section.get("methods") or [])
        self.Method = MethodLabel(self.Methods).upper() if self.Methods else None

    def wrap(self, AvailWidth, AvailHeight):
        return self.W, self.H

    def draw(self):
        C, P, S = self.canv, self.P, self.S
        C.setFillColor(P.Band)
        C.setStrokeColor(P.BandEdge)
        C.setLineWidth(0.6)
        C.roundRect(0, 0, self.W, self.H, 2.8 * mm, fill=1, stroke=1)
        R = 3.9 * mm
        CX, CY = 2.2 * mm + R, self.H / 2
        C.setFillColor(P.Badge)
        C.circle(CX, CY, R, fill=1, stroke=0)
        C.setFillColor(colors.white)
        DrawText(C, CX, CY - 3.9, SectionLetter(S["number"]), F_HEAD, 12, "center")
        # right side: questions, marks each, and the section's marks
        Count = len(S["questions"])
        Each = S["marksEach"]
        Detail = f"{Count} question{'s' if Count != 1 else ''}" + (f"  ·  {_MarksText(Each)} mark{'s' if Each != 1 else ''} each" if Each else "")
        Marks = f"{_MarksText(S['marks'])} marks"
        MarksW = TextWidth(Marks, F_HEAD, 12.5)
        C.setFillColor(P.Ink)
        DrawText(C, self.W - 3.5 * mm, CY - 4.2, Marks, F_HEAD, 12.5, "right")
        C.setFillColor(P.Muted)
        DetailRight = self.W - 3.5 * mm - MarksW - 3.2 * mm
        DrawText(C, DetailRight, CY - 3, Detail, F_SEMI, 8, "right")
        # title, shrunk if it would run into the right side
        Left = CX + R + 3 * mm
        # one tag per method (ABACUS in blue, VISUAL in pink)
        Chips = [(Method, TextWidth(Method, F_BLACK, 6.6) + 4.4 * mm) for Method in self.Methods]
        ChipsW = sum(W for _, W in Chips) + 1.6 * mm * max(0, len(Chips) - 1)
        Room = DetailRight - TextWidth(Detail, F_SEMI, 8) - 4 * mm - Left - (ChipsW + 2.5 * mm if Chips else 0)
        Size = 12.5
        while Size > 8 and TextWidth(self.Topic, F_HEAD, Size) > Room:
            Size -= 0.25
        C.setFillColor(P.Ink)
        DrawText(C, Left, CY - Size * 0.34, self.Topic, F_HEAD, Size, "left")
        X = Left + TextWidth(self.Topic, F_HEAD, Size) + 2.5 * mm
        for Method, ChipW in Chips:
            Tone = P.Blue if Method == "ABACUS" else P.Magenta
            C.setStrokeColor(Tone)
            C.setFillColor(colors.white)
            C.setLineWidth(0.8)
            C.roundRect(X, CY - 2.3 * mm, ChipW, 4.6 * mm, 2.3 * mm, fill=1, stroke=1)
            C.setFillColor(Tone)
            DrawText(C, X + ChipW / 2, CY - 2.3, Method, F_BLACK, 6.6, "center")
            X += ChipW + 1.6 * mm


FRAME_H = PAGE_H - 32 * mm


class ContinuedBar(Flowable):
    """Shown only when a section's later block starts a new page: a slim bar
    naming the section, so every page says which section it belongs to.
    Anywhere else on a page it takes no space at all."""

    def __init__(self, Header: "SectionHeader", P: Palette):
        super().__init__()
        self.Header, self.P = Header, P
        self.Show = False

    def wrap(self, AvailWidth, AvailHeight):
        self.Show = AvailHeight >= FRAME_H - 1 * mm
        self.W = AvailWidth
        return (AvailWidth, 7.6 * mm) if self.Show else (AvailWidth, 0)

    def draw(self):
        if not self.Show:
            return
        C, P, H = self.canv, self.P, self.Header
        Y = 2.4 * mm
        C.setFillColor(P.Band)
        C.setStrokeColor(P.BandEdge)
        C.setLineWidth(0.5)
        C.roundRect(0, Y - 0.4 * mm, self.W, 5.4 * mm, 2.2 * mm, fill=1, stroke=1)
        C.setFillColor(P.Badge)
        C.circle(3.6 * mm, Y + 2.3 * mm, 2.1 * mm, fill=1, stroke=0)
        C.setFillColor(colors.white)
        DrawText(C, 3.6 * mm, Y + 1.25 * mm, SectionLetter(H.S["number"]), F_HEAD, 7.6, "center")
        C.setFillColor(P.Ink)
        Label = H.Topic + (f" ({MethodLabel(H.Methods)})" if H.Methods else "")
        DrawText(C, 7.2 * mm, Y + 1.15 * mm, Label, F_HEAD, 9, "left")
        C.setFillColor(P.Muted)
        DrawText(C, 7.2 * mm + TextWidth(Label, F_HEAD, 9) + 2 * mm, Y + 1.25 * mm, "continued", F_SEMI, 7.6, "left")
        DrawText(C, self.W - 3 * mm, Y + 1.25 * mm, f"{_MarksText(H.S['marks'])} marks", F_BOLD, 7.6, "right")


class SectionBlock(Flowable):
    """One whole section, moved as a single piece. wrap() picks the first
    variant (roomy, then compact) that fits the space left on the page; if none
    does, the section goes to the next page. Only at the top of a page, when
    even the compact variant is taller than a page, does split() hand over the
    block-by-block fallback."""

    def __init__(self, Variants: list[list], Fallback: list):
        super().__init__()
        self.Variants, self.Fallback = Variants, Fallback
        self.Chosen, self.W, self.H = Variants[0], CONTENT_W, 0

    def _Height(self, Flows, Width) -> float:
        return sum(f.wrap(Width, FRAME_H * 4)[1] for f in Flows)

    def wrap(self, AvailWidth, AvailHeight):
        self.W = AvailWidth
        Heights = [self._Height(v, AvailWidth) for v in self.Variants]
        for Flows, Height in zip(self.Variants, Heights):
            if Height <= AvailHeight + 0.01:
                self.Chosen, self.H = Flows, Height
                return AvailWidth, Height
        self.Chosen, self.H = self.Variants[0], Heights[0]
        return AvailWidth, Heights[0]

    def split(self, AvailWidth, AvailHeight):
        if AvailHeight >= FRAME_H - 1 * mm:
            return self.Fallback
        return []

    def draw(self):
        Y = self.H
        for Item in self.Chosen:
            _, Height = Item.wrap(self.W, FRAME_H * 4)
            Y -= Height
            Item.drawOn(self.canv, 0, Y)


class NumberBadge(Flowable):
    def __init__(self, Number: int, P: Palette):
        super().__init__()
        self.Number, self.P = Number, P

    def wrap(self, AvailWidth, AvailHeight):
        return 6 * mm, 6 * mm

    def draw(self):
        C = self.canv
        C.setFillColor(self.P.Blue)
        C.circle(3 * mm, 3 * mm, 2.9 * mm, fill=1, stroke=0)
        C.setFillColor(colors.white)
        DrawText(C, 3 * mm, 3 * mm - 3.1, str(self.Number), F_HEAD, 9, "center")


class Pill(Flowable):
    def __init__(self, Text: str, Tone, Size: float = 7.2, Filled: bool = True):
        super().__init__()
        self.Text, self.Tone, self.Size, self.Filled = Text, Tone, Size, Filled
        self.W = TextWidth(Text, F_BLACK, Size) + 6 * mm
        self.H = Size * 1.9

    def wrap(self, AvailWidth, AvailHeight):
        return self.W, self.H

    def draw(self):
        C = self.canv
        C.setFillColor(self.Tone if self.Filled else colors.white)
        C.setStrokeColor(self.Tone)
        C.setLineWidth(0.8)
        C.roundRect(0, 0, self.W, self.H, self.H / 2, fill=1, stroke=1)
        C.setFillColor(colors.white if self.Filled else self.Tone)
        DrawText(C, self.W / 2, self.H / 2 - self.Size * 0.35, self.Text, F_BLACK, self.Size, "center")


class StudentCard(Flowable):
    def __init__(self, P: Palette, Level: str, TotalMarks: str, Width: float = CONTENT_W):
        super().__init__()
        self.P, self.Level, self.TotalMarks, self.W = P, Level, TotalMarks, Width
        self.H = 25 * mm

    def wrap(self, AvailWidth, AvailHeight):
        return self.W, self.H

    def _Field(self, X, Y, W, Label, Value=None):
        C, P = self.canv, self.P
        C.setFillColor(P.Muted)
        DrawText(C, X, Y + 6.2 * mm, Label.upper(), F_BLACK, 6.4, "left")
        if Value:
            Size = 10.5
            while Size > 7 and TextWidth(Value, F_HEADMED, Size) > W:
                Size -= 0.25
            C.setFillColor(P.Ink)
            DrawText(C, X, Y + 1.3 * mm, Value, F_HEADMED, Size, "left")
        else:
            C.setStrokeColor(P.Faint)
            C.setLineWidth(0.6)
            C.line(X, Y + 0.6 * mm, X + W, Y + 0.6 * mm)

    def draw(self):
        C, P = self.canv, self.P
        C.setFillColor(P.Panel)
        C.setStrokeColor(P.Line)
        C.setLineWidth(0.7)
        C.roundRect(0, 0, self.W, self.H, 3 * mm, fill=1, stroke=1)
        ScoreW = 38 * mm
        Inner = self.W - ScoreW - 9 * mm
        X0 = 4.5 * mm
        Cols = [Inner * 0.46, Inner * 0.28, Inner * 0.26]
        Gap = 4 * mm
        Row1, Row2 = 13.3 * mm, 2.6 * mm
        X = X0
        for (Label, Value), W in zip([("Student Name", None), ("Student Code", None), ("Date", None)], Cols):
            self._Field(X, Row1, W - Gap, Label, Value)
            X += W
        X = X0
        for (Label, Value), W in zip([("Batch / Centre", None), ("Assessor", None), ("Assessed Level", self.Level)], Cols):
            self._Field(X, Row2, W - Gap, Label, Value)
            X += W
        # the score box
        SX = self.W - ScoreW - 3 * mm
        C.setFillColor(P.AFill)
        C.setStrokeColor(P.AEdge)
        C.setLineWidth(0.9)
        C.roundRect(SX, 3 * mm, ScoreW, self.H - 6 * mm, 2.6 * mm, fill=1, stroke=1)
        C.setFillColor(P.Magenta)
        DrawText(C, SX + ScoreW / 2, self.H - 8 * mm, "MARKS OBTAINED", F_BLACK, 6.6, "center")
        C.setFillColor(P.Ink)
        DrawText(C, SX + ScoreW - 4 * mm, 6.2 * mm, f"/ {self.TotalMarks}", F_HEAD, 15, "right")


class Ruled(Flowable):
    """A rounded box with writing lines (mentor comments)."""

    def __init__(self, Width: float, Height: float, P: Palette, Lines: int = 4):
        super().__init__()
        self.W, self.H, self.P, self.Lines = Width, Height, P, Lines

    def wrap(self, AvailWidth, AvailHeight):
        return self.W, self.H

    def draw(self):
        C, P = self.canv, self.P
        C.setFillColor(colors.white)
        C.setStrokeColor(P.Line)
        C.setLineWidth(0.7)
        C.roundRect(0, 0, self.W, self.H, 3 * mm, fill=1, stroke=1)
        C.setStrokeColor(P.Line)
        C.setLineWidth(0.4)
        Step = self.H / (self.Lines + 1)
        for Index in range(1, self.Lines + 1):
            C.line(5 * mm, Index * Step, self.W - 5 * mm, Index * Step)


class Tick(Flowable):
    def __init__(self, Text: str, P: Palette):
        super().__init__()
        self.Text, self.P = Text, P

    def wrap(self, AvailWidth, AvailHeight):
        self.W = AvailWidth
        return AvailWidth, 6 * mm

    def draw(self):
        C, P = self.canv, self.P
        C.setStrokeColor(P.Frame)
        C.setFillColor(colors.white)
        C.setLineWidth(0.9)
        C.roundRect(0, 1.2 * mm, 4 * mm, 4 * mm, 0.8 * mm, fill=1, stroke=1)
        C.setFillColor(P.Ink)
        DrawText(C, 6 * mm, 2.1 * mm, self.Text, F_BOLD, 9.5, "left")


# ---------------------------------------------------------------- tables

def _TableStyle(P: Palette, Rows: int, Cols: int) -> list:
    return [
        ("ROUNDEDCORNERS", [2.6 * mm] * 4),
        ("BOX", (0, 0), (-1, -1), 0.8, P.Frame),
        ("INNERGRID", (0, 0), (-1, -1), 0.45, P.Line),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]


def SideBySide(Left, Right, Width: float = CONTENT_W):
    Half = (Width - GUTTER) / 2
    T = Table([[Left, "", Right]], colWidths=[Half, GUTTER, Half])
    T.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return T


class _Paper:
    def __init__(self, Payload: dict[str, Any], Copy: str, Colour: bool):
        self.Payload = Payload
        self.Key = Copy == "answers"
        self.D = Density(False)
        self.P = Palette(Colour)
        self.Level = LevelDisplayName(Payload.get("moduleCode", ""), Payload.get("levelCode", ""), Payload.get("levelName")).replace(" – ", " ")
        self.Title = Payload.get("blueprintTitle") or ""
        self.Minutes = int(round(float(Payload.get("durationMinutes") or (Payload.get("durationSeconds") or 3600) / 60)))
        self.TotalMarks = _MarksText(float(Payload.get("totalMarks") or 100))
        self.Sections = BuildSections(Payload.get("questions") or [])
        LevelCode = Payload.get("levelCode", "")
        for Section in self.Sections:
            Section["methods"] = SectionMethods(LevelCode, Section.get("key"), Section.get("title"), Section["questions"])
            for Group in Section["groups"]:
                Group["method"] = QuestionMethod(LevelCode, Section.get("key"), Section.get("title"), Group["questions"][0])
                Group["partMethod"] = Group["method"] if len(Section["methods"]) > 1 else None
        self.QuestionCount = sum(len(s["questions"]) for s in self.Sections)
        self.Rounded = self._AnyRoundedAnswer()
        self.Methods = {m for s in self.Sections for m in s["methods"]}

    def _AnyRoundedAnswer(self) -> bool:
        for Section in self.Sections:
            for Question in Section["questions"]:
                if _Kind(Question) != "expression":
                    continue
                Value = _SafeEvaluate(ExpressionText(Question))
                Stored = _Num(Question.get("correctAnswer"))
                if Value is not None and Stored is not None and Value != Stored:
                    return True
        return False

    # ---- cells
    def Sl(self, Question):
        return Cell(str(int(Question["questionNumber"])), F_HEAD, 10, self.P.NumInk)

    def Number(self, Value, Align="right", Size=NUMBER_SIZE):
        return Cell(_Minus(FormatValue(Value)), F_BOLD, Size, self.P.Ink, Align, Pad=3.2 * mm)

    def Answer(self, Question, Align="center"):
        if not self.Key:
            return ""
        return Cell(_Minus(KeyAnswerText(Question)), F_BLACK, NUMBER_SIZE, self.P.KeyInk, Align, Pad=3.2 * mm)

    def HeadCell(self, Text, Align="center"):
        return Cell(Text.upper(), F_BLACK, 6.8, self.P.Muted, Align, Pad=2 * mm, MinSize=5)

    def Grid(self, Header: list, Widths: list, Body: list, Fills: list, Repeat: bool = True, RowH: float | None = None):
        """A question table. A body row given as None is a blank filler row
        (light grey, no lines inside), used so that tables standing side by
        side, or one after another in a section, are exactly the same size."""
        P = self.P
        Blank = [i for i, Row in enumerate(Body) if Row is None]
        Body = [[""] * len(Widths) if Row is None else Row for Row in Body]
        Data = [[self.HeadCell(h) if h else "" for h in Header]] + Body
        T = Table(Data, colWidths=Widths, rowHeights=[self.D.HeadH] + [RowH or self.D.RowH] * len(Body), repeatRows=1 if Repeat else 0, hAlign="LEFT")
        Style = _TableStyle(P, len(Data), len(Widths)) + [("BACKGROUND", (0, 0), (-1, 0), P.Head), ("LINEBELOW", (0, 0), (-1, 0), 0.7, P.Frame)]
        Fill = {"sl": P.NumFill, "q": P.QFill, "a": P.AFill}
        for Col, Kind in enumerate(Fills):
            if Kind in Fill and Body:
                Style.append(("BACKGROUND", (Col, 1), (Col, -1), Fill[Kind]))
        for Row in Blank:
            Style += [("BACKGROUND", (0, Row + 1), (-1, Row + 1), P.Panel), ("LINEBEFORE", (1, Row + 1), (-1, Row + 1), 0.6, P.Panel)]
        T.setStyle(TableStyle(Style))
        return T

    @staticmethod
    def _Pad(Items: list, Rows: int) -> list:
        return list(Items) + [None] * (Rows - len(Items))

    def Caption(self, Text: str, Method: str | None = None):
        """A small heading over a table; in a section whose parts use different
        methods it also names this part's method."""
        Bullet = Markup("◆", F_HEAD)
        Tag = ""
        if Method:
            Tone = (self.P.Blue if Method == "ABACUS" else self.P.Magenta).hexval()
            Tag = f'&nbsp;&nbsp;<font name="{F_BLACK}" size="7.2" color="{Tone}">{Method}</font>'
        return Paragraph(f'<font color="{self.P.Magenta.hexval()}">{Bullet}</font>&nbsp;&nbsp;{Markup(Text, F_HEAD)}{Tag}', PS("cap", F_HEAD, 9.6, self.P.Ink, Leading=13))

    # ---- question groups
    def StackBlocks(self, Group) -> list:
        P = self.P
        Out = []
        Questions = Group["questions"]
        ColW = CONTENT_W / 10
        # one number size for the whole section, so every column reads the same
        AllRows = [StackParts(q.get("operands") or [], q.get("operators") or []) for q in Questions]
        AllAnswers = [StackAnswerParts(q, r) if self.Key else None for q, r in zip(Questions, AllRows)]
        GroupSize = min(StackGeometry(r, a, ColW).Size for r, a in zip(AllRows, AllAnswers))
        # and one sign column and one right edge for every column of the section
        GroupNumW = max(TextWidth(d, F_BOLD, GroupSize) for r, a in zip(AllRows, AllAnswers) for d in [x for _, x in r] + ([a[1]] if a else []))
        # every block in the section is the same size: ten columns wide (unused
        # columns are left blank and grey) and as deep as the longest sum
        Depth = max(len(r) for r in AllRows)
        for Start in range(0, len(Questions), 10):
            Block = Questions[Start:Start + 10]
            Rows = [StackParts(q.get("operands") or [], q.get("operators") or []) for q in Block]
            Answers = [StackAnswerParts(q, r) if self.Key else None for q, r in zip(Block, Rows)]
            Geo = [StackGeometry(r, a, ColW, GroupSize, GroupNumW) for r, a in zip(Rows, Answers)]
            Spare = 10 - len(Block)
            Data = [
                [Cell(str(int(q["questionNumber"])), F_HEAD, 10, P.NumInk) for q in Block] + [""] * Spare,
                [StackCell(r, g, ColW, Depth, P, self.D.Pitch) for r, g in zip(Rows, Geo)] + [StackCell([], Geo[0], ColW, Depth, P, self.D.Pitch, Blank=True)] * Spare,
                [StackAnswer(a, g, ColW, P, self.D.AnswerH) for a, g in zip(Answers, Geo)] + [""] * Spare,
            ]
            T = Table(Data, colWidths=[ColW] * 10, rowHeights=[self.D.NumRowH, None, self.D.AnswerH], hAlign="LEFT")
            Style = _TableStyle(P, 3, 10) + [
                ("BACKGROUND", (0, 0), (-1, 0), P.NumFill),
                ("BACKGROUND", (0, 1), (-1, 1), P.QFill),
                ("BACKGROUND", (0, 2), (-1, 2), P.AFill),
                ("LINEBELOW", (0, 0), (-1, 0), 0.7, P.Frame),
                ("LINEBELOW", (0, 1), (len(Block) - 1, 1), 1.5, P.Ink),
            ]
            if Spare:
                First = len(Block)
                Style += [("BACKGROUND", (First, 0), (-1, -1), P.Panel)]
            T.setStyle(TableStyle(Style))
            Out.append(T)
        return Out

    def _Chunks(self, Questions: list, Size: int = 20) -> list[list]:
        return [Questions[i:i + Size] for i in range(0, len(Questions), Size)]

    def _TwoUp(self, Questions, Build) -> list:
        """Questions in two blocks side by side (1–10 | 11–20), as on the old
        papers. Both blocks, and every pair of blocks in the section, have the
        same number of rows; spare rows are left blank and grey."""
        Out = []
        Rows = min(10, (len(Questions) + 1) // 2) or 1
        Width = (CONTENT_W - GUTTER) / 2
        for Start in range(0, len(Questions), 2 * Rows):
            Chunk = Questions[Start:Start + 2 * Rows]
            Out.append(SideBySide(Build(self._Pad(Chunk[:Rows], Rows), Width), Build(self._Pad(Chunk[Rows:], Rows), Width)))
        return Out

    def BinaryGroup(self, Group) -> list:
        # a division answered as "quotient, remainder" gets two answer boxes
        Remainder = any("," in FormatValue(q.get("correctAnswer")) for q in Group["questions"])

        def Build(Qs, W):
            if Remainder:
                Widths = [W * 0.1, W * 0.22, W * 0.08, W * 0.2, W * 0.2, W * 0.2]
            else:
                Widths = [W * 0.11, W * 0.25, W * 0.09, W * 0.22, W * 0.33]
            Body = []
            # the second numbers are right-aligned among themselves, with the
            # widest one sitting just after the sign, not out at the box edge
            BW = max((TextWidth(_Minus(FormatValue((Q.get("operands") or ["", ""])[1])), F_BOLD, NUMBER_SIZE) for Q in Qs if Q), default=0)
            BPad = max(2.4 * mm, Widths[3] - BW - 2.6 * mm)
            for Q in Qs:
                if Q is None:
                    Body.append(None)
                    continue
                Ops = Q.get("operands") or []
                Op = str((Q.get("operators") or ["", ""])[1]).replace("x", "×").replace("X", "×").replace("/", "÷")
                Row = [self.Sl(Q), self.Number(Ops[0]), Cell(Op, F_BOLD, NUMBER_SIZE, self.P.Muted),
                       Cell(_Minus(FormatValue(Ops[1])), F_BOLD, NUMBER_SIZE, self.P.Ink, "right", Pad=1.5 * mm, PadRight=BPad)]
                if Remainder:
                    Parts = [p.strip() for p in KeyAnswerText(Q).split(",")] if self.Key else ["", ""]
                    Parts = (Parts + ["", ""])[:2]
                    Row += [Cell(_Minus(x), F_BLACK, NUMBER_SIZE, self.P.KeyInk, "right", Pad=3.2 * mm) if x else "" for x in Parts]
                else:
                    Row.append(self.Answer(Q, "right"))
                Body.append(Row)
            if Remainder:
                return self.Grid(["SL", "Number", "", "Number", "Quotient", "Remainder"], Widths, Body, ["sl", "q", "q", "q", "a", "a"])
            return self.Grid(["SL", "Number", "", "Number", "Answer"], Widths, Body, ["sl", "q", "q", "q", "a"])

        return self._TwoUp(Group["questions"], Build)

    def CompactGroup(self, Group) -> list:
        def Build(Qs, W):
            Widths = [W * 0.13, W * 0.42, W * 0.45]
            Body = [None if Q is None else [self.Sl(Q), Cell(ExpressionText(Q), F_BOLD, NUMBER_SIZE, self.P.Ink), self.Answer(Q, "right")] for Q in Qs]
            return self.Grid(["SL", "Question", "Answer"], Widths, Body, ["sl", "q", "a"])

        return self._TwoUp(Group["questions"], Build)

    def ExpressionGroup(self, Group) -> list:
        Questions = Group["questions"]
        Out = []
        if str(Questions[0].get("displayType") or "").upper() == "ANSWER_POSITION":
            Out.append(self.Caption("Find the position of the answer"))
            Out.append(Spacer(1, 1.4 * mm))
        if all(len(ExpressionText(q)) <= 20 for q in Questions) and len(Questions) >= 6:
            def Build(Qs, W):
                Widths = [W * 0.12, W * 0.55, W * 0.33]
                Body = [None if Q is None else [self.Sl(Q), Cell(ExpressionText(Q), F_BOLD, 11.5, self.P.Ink, "left", Pad=3 * mm), self.Answer(Q, "right")] for Q in Qs]
                return self.Grid(["SL", "Question", "Answer"], Widths, Body, ["sl", "q", "a"])

            return Out + self._TwoUp(Questions, Build)
        Widths = [CONTENT_W * 0.07, CONTENT_W * 0.63, CONTENT_W * 0.30]
        Style = PS("ex", F_BOLD, 11.5, self.P.Ink, TA_LEFT, 14)
        Body = []
        for Q in Questions:
            Text = Paragraph(Markup(ExpressionText(Q), F_BOLD), Style)
            Holder = Table([[Text]], colWidths=[Widths[1]])
            Holder.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 3.2 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 2 * mm),
                                        ("TOPPADDING", (0, 0), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2)]))
            Body.append([self.Sl(Q), Holder, self.Answer(Q, "right")])
        T = self.Grid(["SL", "Question", "Answer"], Widths, Body, ["sl", "q", "a"])
        return Out + [T]

    def PositionGroup(self, Group, Width=None, Rows=0) -> list:
        Questions = Group["questions"]
        W = Width or (CONTENT_W - GUTTER) / 2
        Widths = [W * 0.12, W * 0.24, W * 0.3, W * 0.34]
        Body = [None if q is None else [self.Sl(q), self.Number((q.get("operands") or [""])[0], "center"), self.Number((q.get("operands") or ["", ""])[1]), self.Answer(q, "right")] for q in self._Pad(Questions, Rows)]
        Caption = str(Questions[0].get("questionText") or "Write the number from the given position")
        return [self.Caption(Caption), Spacer(1, 1.4 * mm), self.Grid(["SL", "Position", "Number", "Answer"], Widths, Body, ["sl", "q", "q", "a"])]

    def FirstNaturalGroup(self, Group, Width=None, Rows=0) -> list:
        Questions = Group["questions"]
        W = Width or (CONTENT_W - GUTTER) / 2
        Widths = [W * 0.14, W * 0.5, W * 0.36]
        Body = [None if q is None else [self.Sl(q), self.Number((q.get("operands") or [""])[0]), self.Answer(q)] for q in self._Pad(Questions, Rows)]
        return [self.Caption("Find the position of the first natural number"), Spacer(1, 1.4 * mm), self.Grid(["SL", "Number", "Position"], Widths, Body, ["sl", "q", "a"])]

    def PairGroup(self, Group, Width=None, Rows=0) -> list:
        Questions = Group["questions"]
        W = Width or (CONTENT_W - GUTTER) / 2
        Labels = [str(o or "").strip() for o in (Questions[0].get("operators") or ["", ""])][:2]
        if Group["key"][3]:  # range sum: FROM / TO with a caption per row
            Widths = [W * 0.1, W * 0.34, W * 0.16, W * 0.16, W * 0.24]
            Body = [None if q is None else [self.Sl(q), Cell(str(q.get("questionText") or ""), F_SEMI, 9, self.P.Ink), self.Number(q["operands"][0]), self.Number(q["operands"][1]), self.Answer(q, "right")] for q in self._Pad(Questions, Rows)]
            return [self.Grid(["SL", "", Labels[0], Labels[1], "Answer"], Widths, Body, ["sl", "q", "q", "q", "a"])]
        Widths = [W * 0.12, W * 0.26, W * 0.26, W * 0.36]
        Body = [None if q is None else [self.Sl(q), self.Number(q["operands"][0]), self.Number(q["operands"][1]), self.Answer(q, "right")] for q in self._Pad(Questions, Rows)]
        Out = []
        if Group["key"][2]:
            Out += [self.Caption(Group["key"][2].title(), Group.get("partMethod")), Spacer(1, 1.4 * mm)]
        return Out + [self.Grid(["SL", Labels[0], Labels[1], "Answer"], Widths, Body, ["sl", "q", "q", "a"])]

    def FinancialGroup(self, Group) -> list:
        Questions = Group["questions"]
        Labels = [str(o or "").strip() for o in (Questions[0].get("operators") or [])]
        Captions = [str(q.get("questionText") or "").strip() for q in Questions]
        Finds = [re.sub(r"^\s*find\s+", "", c, flags=re.I) for c in Captions]
        Same = len(set(Captions)) == 1
        Cols = len(Labels)

        def Show(Label, Value):
            Text = FormatValue(Value)
            return Text + "%" if ("%" in Label or "RATE" in Label.upper()) else Text

        Out = []
        if Same:
            Out += [self.Caption(Captions[0].title() if Captions[0] else "Answer"), Spacer(1, 1.4 * mm)]
            Widths = [CONTENT_W * 0.07] + [CONTENT_W * (0.6 / Cols)] * Cols + [CONTENT_W * 0.33]
            Body = [[self.Sl(q)] + [self.Number(Show(Labels[i], v)) for i, v in enumerate(q.get("operands") or [])] + [self.Answer(q, "right")] for q in Questions]
            return Out + [self.Grid(["SL"] + Labels + [Finds[0] or "Answer"], Widths, Body, ["sl"] + ["q"] * Cols + ["a"])]
        Widths = [CONTENT_W * 0.07] + [CONTENT_W * (0.44 / Cols)] * Cols + [CONTENT_W * 0.18, CONTENT_W * 0.31]
        Body = [[self.Sl(q)] + [self.Number(Show(Labels[i], v)) for i, v in enumerate(q.get("operands") or [])]
                + [Cell(Finds[n], F_HEAD, 10, self.P.Magenta), self.Answer(q, "right")] for n, q in enumerate(Questions)]
        return [self.Grid(["SL"] + Labels + ["Find", "Answer"], Widths, Body, ["sl"] + ["q"] * Cols + ["q", "a"])]

    def _Small(self, Group, Width, Rows=0) -> list:
        return {"pair": self.PairGroup, "first-natural": self.FirstNaturalGroup, "position-table": self.PositionGroup}[Group["kind"]](Group, Width, Rows)

    def SectionFlowables(self, Section) -> list:
        """A whole section on one page (Shailesh, 9 Dec: "one section is cleanly
        available in place only, without breaking over to the next page"):
        roomy rows if the section fits where it is, compact rows if that is what
        makes it fit there, otherwise it starts on the next page (roomy if it
        fits a page, else compact). Only a section taller than a whole page even
        when compact is split, block by block, each later page opening with a
        "continued" bar."""
        Variants = []
        for Compact in (False, True):
            self.D = Density(Compact)
            Header, Pieces = self._SectionPieces(Section)
            Flows: list = [Header, Spacer(1, 2.2 * mm)]
            for Index, Piece in enumerate(Pieces):
                Flows += Piece
                if Index < len(Pieces) - 1:
                    Flows.append(Spacer(1, 2.6 * mm))
            Variants.append(Flows)
        self.D = Density(False)
        Header, Pieces = self._SectionPieces(Section)
        Fallback: list = []
        for Index, Piece in enumerate(Pieces):
            Fallback.append(KeepTogether(([Header, Spacer(1, 2.2 * mm)] if Index == 0 else [ContinuedBar(Header, self.P)]) + Piece))
            Fallback.append(Spacer(1, 2.6 * mm))
        return [SectionBlock(Variants, Fallback), Spacer(1, 5 * mm)]

    def _SectionPieces(self, Section) -> tuple:
        Pieces: list[list] = []
        Groups = Section["groups"]
        Index = 0
        while Index < len(Groups):
            Group = Groups[Index]
            Next = Groups[Index + 1] if Index + 1 < len(Groups) else None
            Small = lambda g: bool(g) and g["kind"] in ("pair", "first-natural", "position-table") and len(g["questions"]) <= 6
            if Small(Group) and Small(Next):
                Half = (CONTENT_W - GUTTER) / 2
                Rows = max(len(Group["questions"]), len(Next["questions"]))
                Pieces.append([SideBySide(self._Small(Group, Half, Rows), self._Small(Next, Half, Rows))])
                Index += 2
                continue
            Kind = Group["kind"]
            if Kind == "stack":
                Pieces.extend([[b] for b in self.StackBlocks(Group)])
            else:
                Builder = {"binary": self.BinaryGroup, "compact": self.CompactGroup, "expression": self.ExpressionGroup,
                           "position-table": self.PositionGroup, "first-natural": self.FirstNaturalGroup,
                           "pair": self.PairGroup, "financial": self.FinancialGroup}[Kind]
                Pieces.append(Builder(Group))
            Index += 1
        return SectionHeader(Section, self.P), Pieces

    # ---- first page
    def Masthead(self) -> list:
        """The cover page: the paper's details, the student's details, the
        instructions in one numbered box and the list of sections. The
        questions start on page 2."""
        P = self.P
        Title = [
            Paragraph("ANSWER KEY" if self.Key else "FINAL ASSESSMENT", PS("t1", F_HEAD, 25, P.Ink, TA_RIGHT, 28)),
            Paragraph(Markup(self.Level, F_HEADMED), PS("t2", F_HEADMED, 16, P.Magenta, TA_RIGHT, 20)),
            Paragraph(Markup(self.Title, F_SEMI), PS("t3", F_SEMI, 9, P.Muted, TA_RIGHT, 12)),
        ]
        Head = Table([[_Logo(54 * mm, P.Colour), Title]], colWidths=[60 * mm, CONTENT_W - 60 * mm])
        Head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        Facts = [(f"{self.Minutes}", "minutes"), (self.TotalMarks, "marks"), (str(self.QuestionCount), "questions"), (str(len(self.Sections)), "sections")]
        Tiles = [[Paragraph(f'{v}<br/><font name="{F_BLACK}" size="7" color="{P.Muted.hexval()}">{l.upper()}</font>', PS("ft", F_HEAD, 17, P.Ink, TA_CENTER, 17)) for v, l in Facts]]
        Strip = Table(Tiles, colWidths=[CONTENT_W / 4] * 4, rowHeights=[13.5 * mm])
        Strip.setStyle(TableStyle([("ROUNDEDCORNERS", [3 * mm] * 4), ("BACKGROUND", (0, 0), (-1, -1), P.Panel), ("BOX", (0, 0), (-1, -1), 0.6, P.Line),
                                   ("LINEAFTER", (0, 0), (2, 0), 0.5, P.Line), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        Out = [Head, Spacer(1, 3 * mm), BeadRule(CONTENT_W, P), Spacer(1, 4 * mm), Strip, Spacer(1, 4.5 * mm)]
        if self.Key:
            Out += [Pill("TEACHER COPY  ·  NOT FOR STUDENTS", P.Magenta, 7.6), Spacer(1, 4.5 * mm)]
        else:
            Out += [self.BoxTitle("Student details"), Spacer(1, 1.6 * mm), StudentCard(P, self.Level, self.TotalMarks), Spacer(1, 4.5 * mm)]
        Out += [self.InstructionsBox(), Spacer(1, 4.5 * mm), self.BoxTitle("Sections in this paper"), Spacer(1, 1.6 * mm), self.SectionsOverview()]
        Closing = ("Record each student's marks section by section on the Marks & Progress Report page of their paper."
                   if self.Key else "Do not turn over until your teacher tells you to begin.  All the best!")
        Out += [Spacer(1, 5 * mm), Paragraph(Markup(Closing, F_HEADMED), PS("close", F_HEADMED, 10.5, P.Magenta if not self.Key else P.Muted, TA_CENTER, 14))]
        # the cover is always exactly one page: a long cover (ten sections and
        # every instruction) is scaled down slightly rather than spilling over
        return [KeepInFrame(CONTENT_W, FRAME_H - 0.5 * mm, Out, mode="shrink"), PageBreak()]

    def BoxTitle(self, Text: str):
        return Paragraph(Markup(Text, F_HEAD), PS("bt", F_HEAD, 12, self.P.Ink, TA_LEFT, 15))

    def InstructionItems(self) -> list[str]:
        Remainder = any("," in FormatValue(q.get("correctAnswer")) for s in self.Sections for q in s["questions"])
        Sections = len(self.Sections)
        if self.Key:
            Items = [
                "Every answer in this key is the exact answer the online paper is marked against, and each one has been worked out again and checked before printing.",
                "Give the marks shown on each section's bar for every correct answer, and nothing for a wrong or blank answer.",
                "Accept the same value written another way, such as 4.4 for 4.40 or 07 for 7.",
            ]
            if self.Rounded:
                Items.append("A BODMAS answer that does not come out exactly is shown rounded to 2 decimal places.")
            if Remainder:
                Items.append("A division answered with a remainder needs both the quotient and the remainder right.")
            Items.append("Add up the marks for each section, then the total out of " + self.TotalMarks + ".")
            return Items
        Items = [
            "Fill in your name, student code, date and batch / centre in the boxes above before you begin.",
            f"You have {self.Minutes} minutes. The paper has {Sections} section{'s' if Sections != 1 else ''} and {self.QuestionCount} questions, worth {self.TotalMarks} marks in all.",
            "Write each answer neatly in its " + ("pink " if self.P.Colour else "") + "answer box.",
        ]
        if "ABACUS" in self.Methods and "VISUAL" in self.Methods:
            Items.append("Sections marked ABACUS: use your abacus. Sections marked VISUAL: solve them in your head.")
        elif "ABACUS" in self.Methods:
            Items.append("Sections marked ABACUS: use your abacus.")
        elif "VISUAL" in self.Methods:
            Items.append("Sections marked VISUAL: solve them in your head.")
        if self.Rounded:
            Items.append("If a BODMAS answer does not come out exactly, round it to 2 decimal places.")
        if Remainder:
            Items.append("For a division with a remainder, write the quotient and the remainder in their own boxes.")
        Items += [
            "Changed your mind? Strike the answer out and write the new one clearly beside it.",
            "Check every answer before you hand in your paper.",
        ]
        return Items

    def InstructionsBox(self):
        P = self.P
        Text = PS("ins", F_SEMI, 9.4, P.Ink, TA_LEFT, 12.6)
        Rows = [[Paragraph(Markup("Marking guide" if self.Key else "Instructions", F_HEAD), PS("ibt", F_HEAD, 12, P.Ink, TA_LEFT, 15)), ""]]
        for Index, Item in enumerate(self.InstructionItems(), 1):
            Rows.append([NumberBadge(Index, P), Paragraph(Markup(Item, F_SEMI), Text)])
        T = Table(Rows, colWidths=[12 * mm, CONTENT_W - 12 * mm])
        T.setStyle(TableStyle([
            ("ROUNDEDCORNERS", [3 * mm] * 4), ("BACKGROUND", (0, 0), (-1, -1), P.Panel), ("BOX", (0, 0), (-1, -1), 0.6, P.Line),
            ("SPAN", (0, 0), (-1, 0)), ("LINEBELOW", (0, 0), (-1, 0), 0.5, P.Line),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (0, -1), 4.5 * mm), ("LEFTPADDING", (1, 1), (1, -1), 1 * mm), ("RIGHTPADDING", (1, 0), (1, -1), 5 * mm),
            ("TOPPADDING", (0, 0), (-1, 0), 3 * mm), ("BOTTOMPADDING", (0, 0), (-1, 0), 2.6 * mm),
            ("TOPPADDING", (0, 1), (-1, -1), 1.35 * mm), ("BOTTOMPADDING", (0, 1), (-1, -1), 1.35 * mm),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 3.2 * mm),
        ]))
        return T

    def SectionsOverview(self):
        P = self.P
        Widths = [CONTENT_W * 0.1, CONTENT_W * 0.4, CONTENT_W * 0.14, CONTENT_W * 0.12, CONTENT_W * 0.12, CONTENT_W * 0.12]
        Body = []
        for S in self.Sections:
            H = SectionHeader(S, P)
            Tone = P.Faint if not H.Methods else (P.Blue if H.Methods == ["ABACUS"] else P.Magenta if H.Methods == ["VISUAL"] else P.Ink)
            Method = Cell(" + ".join(H.Methods) or "–", F_BLACK, 7.4, Tone)
            Each = _MarksText(S["marksEach"]) if S["marksEach"] else "–"
            Body.append([Cell(SectionLetter(S["number"]), F_HEAD, 11, P.NumInk), Cell(H.Topic, F_SEMI, 9.6, P.Ink, "left", Pad=3 * mm), Method,
                         Cell(str(len(S["questions"])), F_BOLD, 10, P.Ink), Cell(Each, F_BOLD, 10, P.Ink), Cell(_MarksText(S["marks"]), F_HEAD, 10.5, P.Ink)])
        Body.append(["", Cell("Total", F_HEAD, 10.5, P.Ink, "right", Pad=3 * mm), "", Cell(str(self.QuestionCount), F_HEAD, 10.5, P.Ink), "", Cell(self.TotalMarks, F_HEAD, 10.5, P.Ink)])
        Rows = len(self.Sections)
        RowH = 6.6 * mm if Rows <= 8 else 5.9 * mm
        T = self.Grid(["Section", "Topic", "Method", "Questions", "Marks each", "Marks"], Widths, Body, ["sl", "", "", "", "", ""], Repeat=False, RowH=RowH)
        T.setStyle(TableStyle([("BACKGROUND", (0, -1), (-1, -1), P.Band), ("LINEABOVE", (0, -1), (-1, -1), 0.9, P.Frame)]))
        return T

    def EndOfPaper(self) -> list:
        P = self.P
        Line = Table([[BeadRule(30 * mm, P, Left=3, Right=0), Paragraph("End of answer key" if self.Key else "End of paper", PS("eop", F_HEAD, 11, P.Ink, TA_CENTER)), BeadRule(30 * mm, P, Left=0, Right=3)]],
                     colWidths=[CONTENT_W * 0.3, CONTENT_W * 0.4, CONTENT_W * 0.3])
        Line.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 0), (0, 0), "RIGHT"), ("ALIGN", (2, 0), (2, 0), "LEFT")]))
        if self.Key:
            return [Spacer(1, 3 * mm), Line]
        Note = "Check every answer before you hand in your paper. Well done!"
        return [Spacer(1, 3 * mm), KeepTogether([Line, Paragraph(Note, PS("eon", F_SEMI, 8.6, P.Muted, TA_CENTER))])]

    # ---- report page
    def ReportPage(self) -> list:
        P = self.P
        Out = [
            Paragraph("Marks &amp; Progress Report", PS("rt", F_HEAD, 21, P.Ink, TA_LEFT, 25)),
            Paragraph(Markup(f"{self.Level}  ·  {self.Title}", F_SEMI), PS("rs", F_SEMI, 9, P.Muted, TA_LEFT, 12)),
            Spacer(1, 2.5 * mm), BeadRule(CONTENT_W, P), Spacer(1, 3.5 * mm),
        ]

        def Field(Label, Value=None):
            Lab = f'<font name="{F_BLACK}" size="6.6" color="{P.Muted.hexval()}">{Label.upper()}</font>'
            Val = Markup(Value, F_HEADMED) if Value else ""
            return Paragraph(f"{Lab}<br/>{Val}", PS("fld", F_HEADMED, 10.5, P.Ink, TA_LEFT, 13))

        Info = Table([[Field("Student Name"), Field("Student Code"), Field("Batch / Centre")],
                      [Field("Assessment Date"), Field("Mentor"), Field("Assessed Level", self.Level)]],
                     colWidths=[CONTENT_W * 0.4, CONTENT_W * 0.3, CONTENT_W * 0.3], rowHeights=[12 * mm, 12 * mm])
        Info.setStyle(TableStyle([("ROUNDEDCORNERS", [3 * mm] * 4), ("BACKGROUND", (0, 0), (-1, -1), P.Panel), ("BOX", (0, 0), (-1, -1), 0.6, P.Line),
                                  ("INNERGRID", (0, 0), (-1, -1), 0.4, P.Line), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 3.5 * mm), ("TOPPADDING", (0, 0), (-1, -1), 2.2 * mm)]))
        Out += [Info, Spacer(1, 5 * mm)]
        Widths = [CONTENT_W * 0.1, CONTENT_W * 0.37, CONTENT_W * 0.12, CONTENT_W * 0.12, CONTENT_W * 0.15, CONTENT_W * 0.14]
        Body = []
        for S in self.Sections:
            Header = SectionHeader(S, P)
            Body.append([Cell(SectionLetter(S["number"]), F_HEAD, 11, P.NumInk), Cell(Header.Topic + (f" ({MethodLabel(Header.Methods)})" if Header.Methods else ""), F_SEMI, 9.4, P.Ink, "left", Pad=3 * mm),
                         Cell(str(len(S["questions"])), F_BOLD, 10, P.Ink), Cell(_MarksText(S["marks"]), F_BOLD, 10, P.Ink), "", ""])
        Body.append(["", Cell("Total", F_HEAD, 11, P.Ink, "right", Pad=3 * mm), Cell(str(self.QuestionCount), F_HEAD, 11, P.Ink),
                     Cell(self.TotalMarks, F_HEAD, 11, P.Ink), Cell(f"/ {self.TotalMarks}", F_HEAD, 11, P.Ink, "right", Pad=3 * mm), ""])
        T = self.Grid(["Section", "Category", "Questions", "Max Marks", "Marks Obtained", "Remarks"], Widths, Body, ["sl", "", "", "", "a", ""], Repeat=False)
        T.setStyle(TableStyle([("BACKGROUND", (0, -1), (-1, -1), P.Band), ("BACKGROUND", (4, -1), (4, -1), P.AFill), ("LINEABOVE", (0, -1), (-1, -1), 1, P.Frame)]))
        Out += [T, Spacer(1, 5 * mm)]
        Outcome = Table([[Tick("Passed: ready for the next level", P), Tick("Reassessment advised", P)],
                         [Field("Percentage"), Field("Next review date")]],
                        colWidths=[CONTENT_W / 2] * 2, rowHeights=[10 * mm, 12 * mm])
        Outcome.setStyle(TableStyle([("ROUNDEDCORNERS", [3 * mm] * 4), ("BOX", (0, 0), (-1, -1), 0.6, P.Line), ("INNERGRID", (0, 0), (-1, -1), 0.4, P.Line),
                                     ("VALIGN", (0, 0), (-1, 0), "MIDDLE"), ("VALIGN", (0, 1), (-1, 1), "TOP"),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 3.5 * mm), ("TOPPADDING", (0, 1), (-1, 1), 2.2 * mm)]))
        Out += [Paragraph("Outcome", PS("oh", F_HEAD, 11, P.Ink)), Spacer(1, 1.5 * mm), Outcome, Spacer(1, 5 * mm),
                Paragraph("Mentor comments", PS("mh", F_HEAD, 11, P.Ink)), Spacer(1, 1.5 * mm), Ruled(CONTENT_W, 34 * mm, P, 4), Spacer(1, 7 * mm)]
        Sign = Table([[Paragraph("", PS("s", F_SEMI, 9, P.Ink)), "", Paragraph("", PS("s", F_SEMI, 9, P.Ink))],
                      [Paragraph("Mentor signature", PS("s1", F_SEMI, 8.6, P.Muted)), "", Paragraph("Parent signature", PS("s2", F_SEMI, 8.6, P.Muted, TA_RIGHT))]],
                     colWidths=[CONTENT_W * 0.4, CONTENT_W * 0.2, CONTENT_W * 0.4], rowHeights=[10 * mm, 6 * mm])
        Sign.setStyle(TableStyle([("LINEBELOW", (0, 0), (0, 0), 0.8, P.Frame), ("LINEBELOW", (2, 0), (2, 0), 0.8, P.Frame)]))
        Out += [Sign]
        return Out

    # ---- assembly
    def Story(self) -> list:
        Story = self.Masthead()
        for Section in self.Sections:
            Story.extend(self.SectionFlowables(Section))
        Story.extend(self.EndOfPaper())
        if not self.Key:
            Story += [PageBreak()] + self.ReportPage()
        return Story

    def Render(self) -> bytes:
        Buffer = io.BytesIO()
        Paper = self

        class NumberedCanvas(pdfcanvas.Canvas):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self._Pages = []

            def showPage(self):
                self._Pages.append(dict(self.__dict__))
                self._startPage()

            def save(self):
                Total = len(self._Pages)
                for State in self._Pages:
                    self.__dict__.update(State)
                    Paper.Furniture(self, Total)
                    super().showPage()
                super().save()

        Doc = BaseDocTemplate(
            Buffer, pagesize=A4, leftMargin=MARGIN_X, rightMargin=MARGIN_X, topMargin=17 * mm, bottomMargin=15 * mm,
            title=f"{self.Title} – {'Answer Key' if self.Key else 'Question Paper'}", author="MathPath", subject=self.Level,
        )
        Body = Frame(MARGIN_X, 15 * mm, CONTENT_W, FRAME_H, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="body")
        Doc.addPageTemplates([PageTemplate(id="paper", frames=[Body])])
        Doc.build(self.Story(), canvasmaker=NumberedCanvas)
        return Buffer.getvalue()

    def Furniture(self, Canvas, Total: int) -> None:
        from reportlab.lib.utils import ImageReader

        P = self.P
        Page = Canvas.getPageNumber()
        Canvas.saveState()
        if Page > 1:
            Logo = _LogoBytes(P.Colour)
            if Logo:
                Canvas.drawImage(ImageReader(io.BytesIO(Logo)), MARGIN_X, PAGE_H - 13.6 * mm, width=20 * mm, height=20 * mm * LOGO_RATIO, mask="auto")
            Canvas.setFillColor(P.Muted)
            Right = f"{self.Level}  ·  {'Answer Key' if self.Key else 'Final Assessment'}"
            DrawText(Canvas, PAGE_W - MARGIN_X, PAGE_H - 10.4 * mm, Right, F_SEMI, 8.4, "right")
            Canvas.setStrokeColor(P.Line)
            Canvas.setLineWidth(0.6)
            Canvas.line(MARGIN_X, PAGE_H - 14.4 * mm, PAGE_W - MARGIN_X, PAGE_H - 14.4 * mm)
        Canvas.setStrokeColor(P.Line)
        Canvas.setLineWidth(0.6)
        Canvas.line(MARGIN_X, 10.5 * mm, PAGE_W - MARGIN_X, 10.5 * mm)
        Version = self.Payload.get("versionNumber")
        Left = self.Title + (f"  ·  Version {Version}" if Version else "") + ("  ·  Answer Key" if self.Key else "")
        Canvas.setFillColor(P.Faint)
        DrawText(Canvas, MARGIN_X, 6.6 * mm, Left, F_SEMI, 7.4, "left")
        Canvas.setFillColor(P.Muted)
        DrawText(Canvas, PAGE_W - MARGIN_X, 6.6 * mm, f"Page {Page} of {Total}", F_BOLD, 7.6, "right")
        Canvas.restoreState()


def RenderAssessmentPaper(Payload: dict[str, Any], Copy: str = "paper", Colour: bool = True) -> bytes:
    """Payload: VersionPayload(..., IncludeQuestions=True, IncludeAnswerKey=True)
    plus moduleCode / levelCode / levelName. Copy: "paper" or "answers"."""
    Questions = Payload.get("questions") or []
    if not Questions:
        raise ValueError("ASSESSMENT_HAS_NO_QUESTIONS")
    if Copy == "answers":
        CheckAllAnswers(Questions)
    return _Paper(Payload, Copy, Colour).Render()


# ---------------------------------------------------------------- the download

def PublishedPaperPdf(Db, BlueprintId: str, Copy: str = "paper", Colour: bool = True) -> tuple[bytes, str]:
    """The hard copy of an assessment's published paper: the question paper
    or the answer key, in colour (the default) or black and white. Only a
    published (locked) version is printed, so the paper in the classroom is
    exactly the paper every online student gets. Read only: nothing changes."""
    import logging

    from app.core.errors import api_error
    from app.models import AssessmentBlueprint, AssessmentVersion, Level, Module
    from app.services.assessment_engine_service import VersionPayload

    if Copy not in ("paper", "answers"):
        api_error(400, "INVALID_PAPER_COPY", "Choose the question paper or the answer key.")
    Blueprint = Db.get(AssessmentBlueprint, BlueprintId)
    if not Blueprint or not Blueprint.is_active:
        api_error(404, "ASSESSMENT_BLUEPRINT_NOT_FOUND", "Assessment not found.")
    Version = (
        Db.query(AssessmentVersion)
        .filter(AssessmentVersion.blueprint_id == Blueprint.id, AssessmentVersion.status == "PUBLISHED")
        .order_by(AssessmentVersion.published_at.desc().nullslast(), AssessmentVersion.version_number.desc())
        .first()
    )
    if not Version:
        api_error(409, "ASSESSMENT_NOT_PUBLISHED", "Publish this assessment first. Only a published paper can be printed.")
    Payload = VersionPayload(Db, Version, IncludeQuestions=True, IncludeAnswerKey=True)
    LevelRow = Db.get(Level, Blueprint.level_id) if Blueprint.level_id else None
    ModuleRow = Db.get(Module, Blueprint.module_id) if Blueprint.module_id else None
    Payload["moduleCode"] = ModuleRow.module_code if ModuleRow else ""
    Payload["levelCode"] = LevelRow.level_code if LevelRow else ""
    Payload["levelName"] = LevelRow.level_name if LevelRow else ""
    Payload["blueprintTitle"] = Payload.get("blueprintTitle") or Blueprint.title
    try:
        Content = RenderAssessmentPaper(Payload, Copy, Colour)
    except AnswerCheckError as Error:
        logging.getLogger(__name__).error("Answer key not printed for blueprint %s version %s: %s", Blueprint.id, Version.id, Error)
        api_error(409, "ANSWER_KEY_CHECK_FAILED", "The answer key could not be printed because an answer did not pass its check. Nothing was printed; please tell the developer.")
    Name = re.sub(r"\s+", " ", str(Payload["blueprintTitle"] or "Assessment")).strip()
    Kind = "Answer Key" if Copy == "answers" else "Question Paper"
    Tone = "" if Colour else " (Black and White)"
    return Content, f"{Name} - {Kind}{Tone}.pdf"
