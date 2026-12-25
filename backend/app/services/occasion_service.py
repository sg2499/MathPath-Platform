"""Festivals and special days (2026-12-25, Shailesh): which one it is today in
India, the wish for the person asking, and whether they have seen it.

Christmas is the first. The look of each occasion (its cut scene, its
greeting) lives in the frontend: lib/occasions.ts, which also carries the same
dates for the sign-in page."""
from __future__ import annotations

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

# From, last main day, to (month, day; all included). After the main day the
# wishes are belated. Shailesh, 25 Dec: Christmas stays until the 29th, belated
# from the 26th, and the New Year look takes over from the 30th.
MonthDay = tuple[int, int]
FIXED_DAYS: tuple[tuple[MonthDay, MonthDay, MonthDay, Occasion], ...] = (((12, 25), (12, 25), (12, 29), CHRISTMAS),)

FINISHED_ASSESSMENT = ("COMPLETED", "CLEARED", "NEEDS_RE_ATTEMPT", "REATTEMPT_AVAILABLE")


def Today() -> date:
    return birthday_service.TodayIndia()


def _Spell(Day: date) -> tuple[Occasion, date, date] | None:
    for From, _Main, To, Item in FIXED_DAYS:
        if From <= (Day.month, Day.day) <= To:
            return Item, date(Day.year, *From), date(Day.year, *To)
    return None


def OccasionOn(Day: date) -> Occasion | None:
    Found = _Spell(Day)
    return Found[0] if Found else None


def IsBelated(Day: date) -> bool:
    return any(From <= (Day.month, Day.day) <= To and (Day.month, Day.day) > Main for From, Main, To, _Item in FIXED_DAYS)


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
    Found = _Spell(Day)
    if Found is None:
        return None
    Item, From, To = Found
    Audience = _Audience(UserRow)
    Belated = IsBelated(Day)
    Line = (Item.belated if Belated else Item.wishes).get(Audience)
    if Line is None:
        return None
    return {
        "key": Item.key,
        "day": Day.isoformat(),
        "title": Item.title,
        "belated": Belated,
        "personId": str(UserRow.id),
        "firstName": birthday_service.FirstName(UserRow.full_name),
        "line": Line,
        "seen": _View(Db, UserRow, Item.key, From, To) is not None,
        "hold": _Hold(Db, UserRow) if Audience == "STUDENT" else None,
    }


def MarkSeen(Db: Session, UserRow: User, Key: str) -> bool:
    """True when it is (now) seen; False when that is not today's occasion."""
    Day = Today()
    Found = _Spell(Day)
    if Found is None or Found[0].key != Key:
        return False
    if _View(Db, UserRow, Key, *Found[1:]) is None:
        Db.add(OccasionView(user_id=UserRow.id, occasion_key=Key, day=Day))
        try:
            Db.commit()
        except IntegrityError:  # two devices at the same moment
            Db.rollback()
    return True
