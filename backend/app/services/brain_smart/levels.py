"""Which Brain Smart content serves which portal level and lesson.

The client's responses (26 Nov 2026, B1-B5):
- YLM-L1 -> YLP; PM-L1..L4 -> PL-1..PL-4; IM-L1..L4 -> IM-1..IM-4.
- MM-L1 lessons 1-15 -> MM-1 and lessons 16-30 -> MM-2 (a content band inside
  the Master Module; the portal lesson number is kept, so Master lesson 16 is
  generated as lesson 16 of MM-2).
- BM-L1 (Bridge) uses PL-1 as its starting content, under its own BM-L1
  identity, and is switched on only after it has been checked.
- Bloomers (YLM-L0) needs an adapted, easier profile that the pack does not
  have yet. It has no curriculum level of its own on the platform either, so
  it is not mapped.
Sheet n follows DPS n of the same lesson; a DPS numbered above 5 has none.
"""
from __future__ import annotations

SHEETS_PER_LESSON = 5
MM_TWO_FROM_LESSON = 16

_FIXED: dict[str, str] = {
    "YLM-L1": "YLP",
    "PM-L1": "PL-1",
    "PM-L2": "PL-2",
    "PM-L3": "PL-3",
    "PM-L4": "PL-4",
    "IM-L1": "IM-1",
    "IM-L2": "IM-2",
    "IM-L3": "IM-3",
    "IM-L4": "IM-4",
    "BM-L1": "PL-1",
    "MM-L2": "MM-2",
}

# Levels that must be checked before they are switched on (B2, B3). Shown in
# admin so the switch is never flipped by accident.
CHECK_BEFORE_ENABLING: dict[str, str] = {
    "BM-L1": "Bridge uses the PL-1 content. Check the Bridge lessons and the children's readiness first.",
}

BANDS = ("YLP", "PL-1", "PL-2", "PL-3", "PL-4", "IM-1", "IM-2", "IM-3", "IM-4", "MM-1", "MM-2")


def BandFor(LevelCode: str | None, LessonNumber: int | None) -> str | None:
    """The pack's content band for a portal level and lesson, or None."""
    Code = str(LevelCode or "").strip().upper()
    if not Code or not LessonNumber or LessonNumber < 1:
        return None
    if Code == "MM-L1":
        return "MM-2" if LessonNumber >= MM_TWO_FROM_LESSON else "MM-1"
    return _FIXED.get(Code)


def SheetFor(DpsNumber: int | None) -> int | None:
    if not DpsNumber or DpsNumber < 1 or DpsNumber > SHEETS_PER_LESSON:
        return None
    return int(DpsNumber)


def IsMapped(LevelCode: str | None) -> bool:
    Code = str(LevelCode or "").strip().upper()
    return Code == "MM-L1" or Code in _FIXED
