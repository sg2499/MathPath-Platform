"""Names for several sets of one mock, numbered in order (2026-12-29).

Shailesh: a new chain, "Practice Mock - 1", goes on to 2, 3, 4; an existing
one, "Rapid Mock - 4", goes on to 5, 6. So the number at the very end of the
typed name is where the run starts, and it is written the same way each time
("MM_27" then "MM_28", "-001" then "-002"). A name without one starts at 1.
A number the level already uses in that chain is stepped over.

A few endings are not set numbers: the level's own code ("Revision PM-L4", "Revision PM4"), a
time ("08:06"), a year ("Dec 2026"). Anything else that only looks like one
("COMPLEMENTS OF 5") is why the Studio shows every name before it is made.
"""

from __future__ import annotations

import re
from typing import Iterable

MAX_MOCK_SETS = 10
MAX_TITLE_LENGTH = 255

_EndingNumber = re.compile(r"^(.*?)([0-9]{1,4})$", re.S)


def SplitEndingNumber(Name: str, LevelCode: str | None = None) -> tuple[str, str]:
    """("Rapid Mock - ", "4"). The second part is empty when the name does
    not end in a set number."""
    Text = str(Name or "").strip()
    Found = _EndingNumber.match(Text)
    if not Found:
        return Text, ""
    Stem, Digits = Found.group(1), Found.group(2)
    if Stem[-1:].isdigit() or Stem.endswith((":", ".")):
        return Text, ""  # a longer number, a time, or a decimal
    if len(Digits) == 4 and Digits.startswith("20"):
        return Text, ""  # a year
    if LevelCode and _EndsWithLevel(Text, LevelCode):
        return Text, ""
    return Stem, Digits


def _EndsWithLevel(Text: str, LevelCode: str) -> bool:
    """"Revision PM-L4", and "Revision PM4" as the admins shorten it. A bare
    "MM1" stays a name with a number."""
    Short = re.escape(re.sub(r"-L(?=[0-9]+$)", "", LevelCode))
    return bool(re.search(rf"(^|[^A-Za-z0-9]){re.escape(LevelCode)}$|[^A-Za-z0-9]{Short}$", Text, re.I))


def _WithNumber(Stem: str, Digits: str, Number: int, IsCode: bool) -> str:
    if Digits:
        return f"{Stem}{Number:0{len(Digits)}d}"
    if not Stem:
        return str(Number)
    if IsCode:
        return f"{Stem}{'' if Stem.endswith(('-', '_')) else '-'}{Number}"
    return f"{Stem}{'' if Stem.endswith('_') else ' '}{Number}"


def NameKey(Name: str) -> tuple[str, int | None]:
    """Two names are the same when only capitals, spaces, dashes or leading
    zeros differ: "Rapid Mock - 4" and "RAPID MOCK 04"."""
    Stem, Digits = SplitEndingNumber(Name)
    return re.sub(r"[\s\-_]+", "", Stem).casefold(), int(Digits) if Digits else None


def NumberedNames(Name: str, Count: int, Taken: Iterable[str], *, LevelCode: str | None = None, IsCode: bool = False) -> tuple[list[str], list[str]]:
    """(the names for this run, the names stepped over because they exist)."""
    Stem, Digits = SplitEndingNumber(Name, LevelCode)
    Used = {NameKey(Item) for Item in Taken if Item}
    Names: list[str] = []
    Skipped: list[str] = []
    Number = int(Digits) if Digits else 1
    while len(Names) < Count:
        Candidate = _WithNumber(Stem, Digits, Number, IsCode)
        (Skipped if NameKey(Candidate) in Used else Names).append(Candidate)
        Number += 1
    return Names, Skipped
