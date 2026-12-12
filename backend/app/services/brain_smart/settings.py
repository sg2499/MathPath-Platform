"""Brain Smart on/off per portal level and centre, and extra time per level.

Everything starts OFF: nothing reaches students until admin switches a level
on (the client's B9, E4, G5: review first, a pilot at one centre, then all).
A centre's own row wins over the level's everywhere row (centre_id null).
Switching off stops new activities; past results always stay.
"""
from __future__ import annotations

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
        if not LevelId:
            return False
        Rows = self.Rows.get(LevelId, [])
        if CentreId:
            Own = next((Row for Row in Rows if Row.centre_id == CentreId), None)
            if Own is not None:
                return bool(Own.enabled)
        Everywhere = next((Row for Row in Rows if Row.centre_id is None), None)
        return bool(Everywhere.enabled) if Everywhere is not None else False


def IsEnabled(Db: Session, LevelId: str | None, CentreId: str | None) -> bool:
    if not LevelId:
        return False
    Rows = _Rows(Db, LevelId)
    if CentreId:
        Own = next((Row for Row in Rows if Row.centre_id == CentreId), None)
        if Own is not None:
            return bool(Own.enabled)
    Everywhere = next((Row for Row in Rows if Row.centre_id is None), None)
    return bool(Everywhere.enabled) if Everywhere is not None else False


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
