"""Brain Smart on/off per portal level and centre, and extra time per level.

Everything starts OFF: nothing reaches students until admin switches a level
on (the client's B9, E4, G5: review first, a pilot at one centre, then all).
A centre's own row wins over the level's everywhere row (centre_id null).
Switching off stops new activities; past results always stay.

Only sheets from the switch-on (Shailesh, 15 Dec 2026): a DPS gets its
activity only when it is first submitted at or after the moment its switch
was turned on (`enabled_at`); sheets done before are left as they are.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.brain_smart import BrainSmartSetting


def _Rows(Db: Session, LevelId: str) -> list[BrainSmartSetting]:
    return Db.query(BrainSmartSetting).filter(BrainSmartSetting.level_id == LevelId).all()


class Switches:
    """Every switch read once, for pages that ask about many students
    (the teacher list): Switches(Db).IsEnabled(level, centre)."""

    def __init__(self, Db: Session):
        self.Rows: dict[str, list[BrainSmartSetting]] = {}
        for Row in Db.query(BrainSmartSetting).all():
            self.Rows.setdefault(Row.level_id, []).append(Row)

    def IsEnabled(self, LevelId: str | None, CentreId: str | None) -> bool:
        Row = _Effective(self.Rows.get(LevelId or "", []), CentreId) if LevelId else None
        return bool(Row is not None and Row.enabled)

    def EnabledSince(self, LevelId: str | None, CentreId: str | None, Band: str | None = None) -> datetime | None:
        Rows = self.Rows.get(LevelId or "", []) if LevelId else []
        return _WithBand(_Since(_Effective(Rows, CentreId)), Rows, Band)


def _Effective(Rows: list[BrainSmartSetting], CentreId: str | None) -> BrainSmartSetting | None:
    """The switch that decides: the centre's own row, else the level's."""
    if CentreId:
        Own = next((Row for Row in Rows if Row.centre_id == CentreId), None)
        if Own is not None:
            return Own
    return next((Row for Row in Rows if Row.centre_id is None), None)


def _Since(Row: BrainSmartSetting | None) -> datetime | None:
    """When the deciding switch was turned on, or None when it is off. A
    switch on with no time recorded counts from the start of time."""
    if Row is None or not Row.enabled:
        return None
    At = Row.enabled_at
    if At is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return At if At.tzinfo else At.replace(tzinfo=timezone.utc)


def BandSwitches(Row: BrainSmartSetting | None) -> dict[str, dict]:
    """The level's band switches ({} when none)."""
    try:
        Data = json.loads(Row.band_switches_json or "{}") if Row is not None else {}
    except ValueError:
        return {}
    return Data if isinstance(Data, dict) else {}


def _WithBand(Since: datetime | None, Rows: list[BrainSmartSetting], Band: str | None) -> datetime | None:
    """A band switched off on the level's everywhere row closes it at every
    centre; switched back on, it counts from that moment."""
    if Since is None or not Band:
        return Since
    Everywhere = next((Row for Row in Rows if Row.centre_id is None), None)
    Entry = BandSwitches(Everywhere).get(Band)
    if not isinstance(Entry, dict):
        return Since
    if not Entry.get("on"):
        return None
    try:
        At = datetime.fromisoformat(str(Entry.get("at"))) if Entry.get("at") else None
    except ValueError:
        At = None
    if At is None:
        return Since
    At = At if At.tzinfo else At.replace(tzinfo=timezone.utc)
    return max(Since, At)


def IsEnabled(Db: Session, LevelId: str | None, CentreId: str | None, Band: str | None = None) -> bool:
    if not LevelId:
        return False
    if Band:
        return EnabledSince(Db, LevelId, CentreId, Band) is not None
    Row = _Effective(_Rows(Db, LevelId), CentreId)
    return bool(Row is not None and Row.enabled)


def EnabledSince(Db: Session, LevelId: str | None, CentreId: str | None, Band: str | None = None) -> datetime | None:
    """When Brain Smart was switched on for this level at this centre (and,
    for Master, this content band), or None when it is off."""
    if not LevelId:
        return None
    Rows = _Rows(Db, LevelId)
    return _WithBand(_Since(_Effective(Rows, CentreId)), Rows, Band)


def ExtraTime(Db: Session, LevelId: str | None) -> tuple[int, int]:
    """(extra watch ms, extra answer ms) for new assignments at this level."""
    if not LevelId:
        return 0, 0
    Row = (
        Db.query(BrainSmartSetting)
        .filter(BrainSmartSetting.level_id == LevelId, BrainSmartSetting.centre_id.is_(None))
        .first()
    )
    if Row is None:
        return 0, 0
    return max(0, int(Row.extra_watch_ms or 0)), max(0, int(Row.extra_answer_ms or 0))
