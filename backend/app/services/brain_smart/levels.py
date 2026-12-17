"""Which Brain Smart content serves which portal level and lesson.

The client's responses (26 Nov 2026, B1-B5):
- YLM-L1 -> YLP; PM-L1..L4 -> PL-1..PL-4; IM-L1..L4 -> IM-1..IM-4.
- MM-L1 lessons 1-15 -> MM-1 and lessons 16-30 -> MM-2 (a content band inside
  the Master Module; the portal lesson number is kept, so Master lesson 16 is
  generated as lesson 16 of MM-2).
- BM-L1 (Bridge) uses PL-1 as its starting content, under its own BM-L1
  identity, and is switched on only after it has been checked.
- Bloomers (YLM-L0) gets the updated pack's adapted, easier profile, BLM
  (2026-12-11, phase 8). The platform has no YLM-L0 level yet; when one is
  made it maps here, and it stays off until it has been checked (B2).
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
    "YLM-L0": "BLM",
}

# Levels that must be checked before they are switched on (B2, B3). Shown in
# admin so the switch is never flipped by accident.
CHECK_BEFORE_ENABLING: dict[str, str] = {
    "BM-L1": "Bridge uses the PL-1 content. Check the Bridge lessons and the children's readiness first.",
    "YLM-L0": "Bloomers uses the pack's easier BLM profile. Check it with the Bloomers teachers first.",
}

# Bridge (BM-L1) uses the PL-1 content under its own name (the guide's B3):
# shown as BRG wherever a band is shown; the content itself stays PL-1.
BRIDGE_LEVEL = "BM-L1"
BRIDGE_LABEL = "BRG"

BANDS = ("BLM", "YLP", "PL-1", "PL-2", "PL-3", "PL-4", "IM-1", "IM-2", "IM-3", "IM-4", "MM-1", "MM-2")


def BandsWithContent(Db) -> list[str]:
    """The content levels some imported version has, in BANDS order (BLM only
    once a pack with the Bloomers profile is imported)."""
    from app.models.brain_smart import BrainSmartItem

    Have = {Row[0] for Row in Db.query(BrainSmartItem.band).distinct().all()}
    return [Band for Band in BANDS if Band in Have]


def BandFor(LevelCode: str | None, LessonNumber: int | None) -> str | None:
    """The pack's content band for a portal level and lesson, or None."""
    Code = str(LevelCode or "").strip().upper()
    if not Code or not LessonNumber or LessonNumber < 1:
        return None
    if Code == "MM-L1":
        return "MM-2" if LessonNumber >= MM_TWO_FROM_LESSON else "MM-1"
    return _FIXED.get(Code)


def BandLabel(LevelCode: str | None, Band: str | None) -> str | None:
    """The band as shown: BRG for Bridge's PL-1 content, else the band."""
    if str(LevelCode or "").strip().upper() == BRIDGE_LEVEL and Band == _FIXED[BRIDGE_LEVEL]:
        return BRIDGE_LABEL
    return Band


def SwitchableBands(LevelCode: str | None) -> tuple[str, ...]:
    """Content bands that can be switched on their own: Master's two."""
    return ("MM-1", "MM-2") if str(LevelCode or "").strip().upper() == "MM-L1" else ()


def SheetFor(DpsNumber: int | None) -> int | None:
    if not DpsNumber or DpsNumber < 1 or DpsNumber > SHEETS_PER_LESSON:
        return None
    return int(DpsNumber)


def IsMapped(LevelCode: str | None) -> bool:
    Code = str(LevelCode or "").strip().upper()
    return Code == "MM-L1" or Code in _FIXED
