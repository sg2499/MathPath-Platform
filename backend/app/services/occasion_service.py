"""Festivals and special days (2026-12-25, Shailesh): which one it is today in
India, the wish for the person asking, and whether they have seen it.

The look of each occasion (its cut scene, its
greeting) lives in the frontend: lib/occasions.ts, which also carries the same
dates for the sign-in page."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AssessmentAssignment, BirthdayGreeting, Student, User
from app.models.occasions import OccasionView
from app.services import birthday_service


@dataclass(frozen=True)
class Occasion:
    key: str
    title: str
    wishes: dict[str, str]  # STUDENT / TEACHER / ADMIN
    belated: dict[str, str]  # the days after the main day


CHRISTMAS = Occasion(
    key="christmas",
    title="Merry Christmas",
    wishes={
        "STUDENT": "May your days be full of light, laughter and little wonders. Thank you for making MathPath brighter this year.",
        "TEACHER": "Thank you for the patience and care you bring to every class. Wishing you and your family a joyful Christmas.",
        "ADMIN": "Wishing you and everyone at MathPath warmth, joy and a season full of good things.",
    },
    belated={
        "STUDENT": "We hope you had a great Christmas, full of light, laughter and little wonders. Thank you for making MathPath brighter this year.",
        "TEACHER": "We hope you had a joyful Christmas with your family. Thank you for the patience and care you bring to every class.",
        "ADMIN": "We hope you had a wonderful Christmas, full of warmth and joy. Wishing you and everyone at MathPath a lovely end to the year.",
    },
)

NEW_YEAR = Occasion(
    key="new-year",
    title="Happy New Year",
    wishes={
        "STUDENT": "{year} is a fresh page. Fill it with brave tries and big smiles.",
        "TEACHER": "Thank you for every child you moved forward this year. Wishing you and your family a bright {year}.",
        "ADMIN": "Here's to a year of growth for every learner at MathPath. Wishing you a bright and happy {year}.",
    },
    belated={},
)


@dataclass(frozen=True)
class Slot:
    """When an occasion is on the platform. before: the days that lead up to it
    (the look grows, no cut scene yet). after: the days its wishes are belated."""

    main: tuple[int, int]  # month, day
    days: int
    before: int
    after: int
    item: Occasion


# Shailesh, 25 and 26 Dec: Christmas stays until the 29th, belated from the
# 26th; the New Year look takes over from the 30th and stays until 7 January. The same dates are in
# frontend/lib/occasions.ts for the sign-in page; a test keeps them equal.
CALENDAR: tuple[Slot, ...] = (
    Slot((12, 25), 1, 0, 4, CHRISTMAS),
    Slot((1, 1), 7, 2, 0, NEW_YEAR),
)

# One file on the server turns every occasion off at once, on the sign-in pages
# too, without a release or a restart; deleting it brings them back.
OFF_FILE = os.environ.get("OCCASIONS_OFF_FILE", "/home/ubuntu/occasions-off")

FINISHED_ASSESSMENT = ("COMPLETED", "CLEARED", "NEEDS_RE_ATTEMPT", "REATTEMPT_AVAILABLE")


def Today() -> date:
    return birthday_service.TodayIndia()


@dataclass(frozen=True)
class Spell:
    """One occasion on one day: the dates it runs, and where in it the day is."""

    item: Occasion
    start: date
    main: date
    end: date
    phase: str  # "soon", "day" or "belated"
    to_go: int  # days until the main day, 0 from then on


def SpellOn(Day: date) -> Spell | None:
    for Each in CALENDAR:
        for Year in (Day.year, Day.year + 1, Day.year - 1):  # the days before 1 January are in the old year
            Main = date(Year, *Each.main)
            Last = Main + timedelta(days=Each.days - 1)
            Start, End = Main - timedelta(days=Each.before), Last + timedelta(days=Each.after)
            if Start <= Day <= End:
                Phase = "soon" if Day < Main else "day" if Day <= Last else "belated"
                return Spell(Each.item, Start, Main, End, Phase, max(0, (Main - Day).days))
    return None


def SwitchedOff() -> bool:
    return os.path.exists(OFF_FILE)


def _Audience(UserRow: User) -> str:
    Role = getattr(UserRow.role, "value", UserRow.role)
    return "ADMIN" if Role == "SUPER_ADMIN" else str(Role)


def _View(Db: Session, UserRow: User, Key: str, From: date, To: date) -> OccasionView | None:
    """Once per person for the whole festival, not once a day."""
    return Db.query(OccasionView).filter(OccasionView.user_id == UserRow.id, OccasionView.occasion_key == Key, OccasionView.day >= From, OccasionView.day <= To).first()


def _Hold(Db: Session, UserRow: User) -> str | None:
    """What matters more than the scene right now for a student: their own
    birthday card, or an assessment that is on or about to start (within a
    quarter of an hour, or started in the last two)."""
    StudentRow = Db.query(Student).filter(Student.user_id == UserRow.id).first()
    if StudentRow is None:
        return None
    Now = datetime.now(timezone.utc)
    Open = Db.query(AssessmentAssignment.status, AssessmentAssignment.scheduled_start_at).filter(
        AssessmentAssignment.student_id == StudentRow.id,
        AssessmentAssignment.is_active.is_(True),
        AssessmentAssignment.status.notin_(FINISHED_ASSESSMENT),
    )
    for Status, StartAt in Open:
        if Status == "IN_PROGRESS":
            return "assessment"
        if StartAt is not None:
            StartAt = StartAt if StartAt.tzinfo else StartAt.replace(tzinfo=timezone.utc)  # SQLite drops the zone
            if StartAt - timedelta(minutes=15) <= Now <= StartAt + timedelta(hours=2):
                return "assessment"
    if birthday_service.IsBirthdayToday(StudentRow, Today()):
        Shown = Db.query(BirthdayGreeting.dismissed_at).filter(BirthdayGreeting.student_id == StudentRow.id, BirthdayGreeting.birthday_date == Today()).first()
        if Shown is None or Shown[0] is None:
            return "birthday"
    return None


def ForUser(Db: Session, UserRow: User) -> dict | None:
    Day = Today()
    Found = None if SwitchedOff() else SpellOn(Day)
    if Found is None:
        return None
    Item = Found.item
    Audience = _Audience(UserRow)
    if Audience not in Item.wishes:
        return None
    Soon = Found.phase == "soon"
    Line = "" if Soon else (Item.belated if Found.phase == "belated" else Item.wishes)[Audience]
    return {
        "key": Item.key,
        "day": Day.isoformat(),
        "title": Item.title,
        "phase": Found.phase,
        "toGo": Found.to_go,
        "year": Found.main.year,
        "belated": Found.phase == "belated",
        "personId": str(UserRow.id),
        "firstName": birthday_service.FirstName(UserRow.full_name),
        "line": Line.replace("{year}", str(Found.main.year)),
        # the scene is kept for the day itself: before it there is nothing to play
        "seen": Soon or _View(Db, UserRow, Item.key, Found.main, Found.end) is not None,
        "hold": _Hold(Db, UserRow) if Audience == "STUDENT" and not Soon else None,
    }


def MarkSeen(Db: Session, UserRow: User, Key: str) -> bool:
    """True when it is (now) seen; False when that is not today's occasion."""
    Day = Today()
    Found = SpellOn(Day)
    if Found is None or Found.item.key != Key or Found.phase == "soon":
        return False
    if _View(Db, UserRow, Key, Found.main, Found.end) is None:
        Db.add(OccasionView(user_id=UserRow.id, occasion_key=Key, day=Day))
        try:
            Db.commit()
        except IntegrityError:  # two devices at the same moment
            Db.rollback()
    return True
