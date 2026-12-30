"""Festivals and special days (2026-12-25, Shailesh): the wish for the person
asking, and whether they have seen its cut scene.

What each festival is: occasion_calendar.py. When it is on, and what an admin
has changed: occasion_schedule.py."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AssessmentAssignment, BirthdayGreeting, Student, User
from app.models.occasions import OccasionView
from app.services import birthday_service
from app.services import occasion_schedule as S

FINISHED_ASSESSMENT = ("COMPLETED", "CLEARED", "NEEDS_RE_ATTEMPT", "REATTEMPT_AVAILABLE")
# far enough for any move of a festival's dates, well short of its next year
SAME_FESTIVAL = timedelta(days=150)


def _Audience(UserRow: User) -> str:
    Role = getattr(UserRow.role, "value", UserRow.role)
    return "ADMIN" if Role == "SUPER_ADMIN" else str(Role)


def _View(Db: Session, UserRow: User, Run: S.Run) -> OccasionView | None:
    """Once per person for the whole festival, not once a day; and moving its
    dates while it is on never plays it again for everyone."""
    return (
        Db.query(OccasionView)
        .filter(OccasionView.user_id == UserRow.id, OccasionView.occasion_key == Run.key, OccasionView.day >= Run.main_from - SAME_FESTIVAL, OccasionView.day <= Run.main_from + SAME_FESTIVAL)
        .first()
    )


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
    if birthday_service.IsBirthdayToday(StudentRow, S.Now().date()):
        Shown = Db.query(BirthdayGreeting.dismissed_at).filter(BirthdayGreeting.student_id == StudentRow.id, BirthdayGreeting.birthday_date == S.Now().date()).first()
        if Shown is None or Shown[0] is None:
            return "birthday"
    return None


def ForUser(Db: Session, UserRow: User) -> dict | None:
    Moment = S.Now()
    Run = S.RunAt(Db, Moment)
    if Run is None:
        return None
    Audience = _Audience(UserRow)
    if Audience not in S.AUDIENCES:
        return None
    Phase = Run.PhaseOn(Moment.date())
    Plays = Run.scene_on and Phase != "soon"  # before the day there is nothing to play yet
    return {
        "key": Run.key,
        "day": Moment.date().isoformat(),
        "title": Run.item.title,
        "phase": Phase,
        "toGo": max(0, (Run.main_from - Moment.date()).days),
        "year": Run.year,
        "belated": Phase == "belated" and bool(Run.item.belated),
        "scene": Run.scene_on,
        "personId": str(UserRow.id),
        "firstName": birthday_service.FirstName(UserRow.full_name),
        "line": "" if Phase == "soon" else Run.Wish(Phase, Audience),
        "seen": not Plays or not Run.opens or _View(Db, UserRow, Run) is not None,  # one that waits to be asked for never opens by itself
        "hold": _Hold(Db, UserRow) if Audience == "STUDENT" and Plays and Run.opens else None,
    }


def MarkSeen(Db: Session, UserRow: User, Key: str) -> bool:
    """True when it is (now) seen; False when that is not today's occasion."""
    Moment = S.Now()
    Run = S.RunAt(Db, Moment)
    if Run is None or Run.key != Key or Run.PhaseOn(Moment.date()) == "soon":
        return False
    if _View(Db, UserRow, Run) is None:
        Db.add(OccasionView(user_id=UserRow.id, occasion_key=Key, day=Moment.date()))
        try:
            Db.commit()
        except IntegrityError:  # two devices at the same moment
            Db.rollback()
    return True
