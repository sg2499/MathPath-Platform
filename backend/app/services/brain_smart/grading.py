"""Marking, exactly as the pack's own score() (lesson_bank/challenges.js):

    one point for each answer field that matches its key exactly; an ordered
    answer (a list) matches only with the same items in the same order.

JavaScript's === never treats true as 1 or "3" as 3, so neither does this.
Checked against the pack on every activity (tests/test_brain_smart_grading.py).

Short-text answers (the A-Z quiz, schema 4) follow the pack's rule in
challenges.js normaliseText/textMatches exactly: accents removed (every
combining mark dropped after NFKD), lower case, typographic apostrophes and
dashes made plain, an apostrophe inside a word removed, anything else that
is not a letter or digit becomes a space, spaces collapsed and trimmed,
one leading "the "/"a "/"an " dropped if anything follows. Plurals match only
when listed. A single-character response never scores unless an accepted
answer is a single character. A field is short text when the key lists it in
"text_fields" (the pack's way) or the public field says so.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

_ARTICLES = ("the ", "a ", "an ")


def _Same(Expected: Any, Actual: Any) -> bool:
    if isinstance(Expected, list):
        return isinstance(Actual, list) and len(Actual) == len(Expected) and all(_Same(E, A) for E, A in zip(Expected, Actual))
    if isinstance(Expected, bool) or isinstance(Actual, bool):
        return type(Expected) is type(Actual) and Expected == Actual
    if isinstance(Expected, (int, float)):
        return isinstance(Actual, (int, float)) and not isinstance(Actual, bool) and float(Expected) == float(Actual)
    if isinstance(Expected, str):
        return isinstance(Actual, str) and Expected == Actual
    return Expected == Actual


def NormaliseShortText(Value: Any) -> str:
    if not isinstance(Value, str):
        return ""
    Text = unicodedata.normalize("NFKD", Value)
    Text = "".join(Char for Char in Text if not unicodedata.category(Char).startswith("M")).lower()
    # Typographic apostrophes and dashes to plain ones; an apostrophe inside
    # a word is removed (don't = dont); every other mark, the underscore
    # too, becomes a space (the guide's p8, 17 Dec 2026).
    Text = re.sub(r"[\u2018\u2019\u201B\u02BC\u2032`\u00B4]", "'", Text)
    Text = re.sub(r"[\u2010-\u2015\u2212]", "-", Text)
    Text = re.sub(r"(?<=[^\W_])'(?=[^\W_])", "", Text)
    Text = re.sub(r"[^\w\s]|_", " ", Text)
    Text = re.sub(r"\s+", " ", Text).strip()
    for Article in _ARTICLES:
        if Text.startswith(Article) and len(Text) > len(Article):
            Text = Text[len(Article):]
            break
    return Text


def _ShortTextRight(Accepted: Any, Actual: Any) -> bool:
    Answers = Accepted if isinstance(Accepted, list) else [Accepted]
    Given = NormaliseShortText(Actual)
    if not Given:
        return False
    Normalised = [NormaliseShortText(Answer) for Answer in Answers if isinstance(Answer, str)]
    if len(Given) == 1 and all(len(Answer) > 1 for Answer in Normalised):
        return False  # the starting letter alone never scores
    return Given in Normalised


def Score(Key: dict[str, Any], Responses: dict[str, Any] | None, FieldTypes: dict[str, str] | None = None) -> int:
    """Points for one activity. Key = {"fields": {...}, ...} (the answer key);
    FieldTypes maps a field to its type where a field is short text."""
    Responses = Responses if isinstance(Responses, dict) else {}
    Types = FieldTypes or {}
    TextFields = set(Key.get("text_fields") or [])
    Points = 0
    for Field, Expected in (Key.get("fields") or {}).items():
        Actual = Responses.get(Field)
        if Field in TextFields or Types.get(Field) == "short_text":
            Points += int(_ShortTextRight(Expected, Actual))
        else:
            Points += int(_Same(Expected, Actual))
    return Points


def FieldTypes(PublicData: dict[str, Any]) -> dict[str, str]:
    return {str(Field.get("id")): str(Field.get("type")) for Field in (PublicData.get("fields") or []) if isinstance(Field, dict)}


def CleanResponses(PublicData: dict[str, Any], Responses: Any) -> dict[str, Any]:
    """Keep only answers to this activity's own fields, in a sane shape, so a
    stored response can never carry anything else."""
    if not isinstance(Responses, dict):
        return {}
    Clean: dict[str, Any] = {}
    for Field in PublicData.get("fields") or []:
        Name = str(Field.get("id"))
        if Name not in Responses:
            continue
        Value = Responses[Name]
        Type = Field.get("type")
        if Type == "integer":
            # A whole number inside the field's own inclusive bounds (the
            # guide's p8, 17 Dec 2026); anything else is not an answer and
            # scores zero. Nothing is coerced: 3.5, "3" or true are dropped.
            if isinstance(Value, bool) or not isinstance(Value, int) or abs(Value) > 10**9:
                continue
            Low, High = Field.get("min"), Field.get("max")
            if isinstance(Low, int) and not isinstance(Low, bool) and Value < Low:
                continue
            if isinstance(High, int) and not isinstance(High, bool) and Value > High:
                continue
            Clean[Name] = Value
        elif Type == "single_choice":
            if isinstance(Value, str) and len(Value) <= 8:
                Clean[Name] = Value
        elif Type == "ordered_tokens":
            if isinstance(Value, list) and len(Value) <= 40 and all(isinstance(Token, str) and len(Token) <= 60 for Token in Value):
                Clean[Name] = Value
        elif Type == "short_text":
            if isinstance(Value, str):
                Clean[Name] = Value[: int(Field.get("max_length") or 60)]
    return Clean
