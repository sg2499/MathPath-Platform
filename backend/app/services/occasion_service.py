"""Festivals and special days (2026-12-25, Shailesh): which one it is today in
India, the wish for the person asking, and whether they have seen it.

Christmas is the first. The look of each occasion (its cut scene, its
greeting) lives in the frontend: lib/occasions.ts, which also carries the same
dates for the sign-in page."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User
from app.models.occasions import OccasionView
from app.services import birthday_service


@dataclass(frozen=True)
class Occasion:
    key: str
    title: str
    wishes: dict[str, str]  # STUDENT / TEACHER / ADMIN


CHRISTMAS = Occasion(
    key="christmas",
    title="Merry Christmas",
    wishes={
        "STUDENT": "May your day be full of light, laughter and little wonders. Thank you for making MathPath brighter this year.",
        "TEACHER": "Thank you for the patience and care you bring to every class. Wishing you and your family a joyful Christmas.",
        "ADMIN": "Wishing you and everyone at MathPath warmth, joy and a season full of good things.",
    },
)

FIXED_DAYS: dict[tuple[int, int], Occasion] = {(12, 25): CHRISTMAS}


def Today() -> date:
    return birthday_service.TodayIndia()


def OccasionOn(Day: date) -> Occasion | None:
    return FIXED_DAYS.get((Day.month, Day.day))


def _Audience(UserRow: User) -> str:
    Role = getattr(UserRow.role, "value", UserRow.role)
    return "ADMIN" if Role == "SUPER_ADMIN" else str(Role)


def _View(Db: Session, UserRow: User, Key: str, Day: date) -> OccasionView | None:
    return Db.query(OccasionView).filter(OccasionView.user_id == UserRow.id, OccasionView.occasion_key == Key, OccasionView.day == Day).first()


def ForUser(Db: Session, UserRow: User) -> dict | None:
    Day = Today()
    Item = OccasionOn(Day)
    if Item is None:
        return None
    Audience = _Audience(UserRow)
    Line = Item.wishes.get(Audience)
    if Line is None:
        return None
    return {
        "key": Item.key,
        "day": Day.isoformat(),
        "title": Item.title,
        "firstName": birthday_service.FirstName(UserRow.full_name),
        "line": Line,
        "seen": _View(Db, UserRow, Item.key, Day) is not None,
    }


def MarkSeen(Db: Session, UserRow: User, Key: str) -> bool:
    """True when it is (now) seen; False when that is not today's occasion."""
    Day = Today()
    Item = OccasionOn(Day)
    if Item is None or Item.key != Key:
        return False
    if _View(Db, UserRow, Key, Day) is None:
        Db.add(OccasionView(user_id=UserRow.id, occasion_key=Key, day=Day))
        try:
            Db.commit()
        except IntegrityError:  # two devices at the same moment
            Db.rollback()
    return True
