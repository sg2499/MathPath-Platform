"""Announcements on the dashboards (2026-12-16, Shailesh). See
app/models/announcements.py.

Who sees one: its audiences (STUDENT, TEACHER, ADMIN; SUPER_ADMIN counts as
ADMIN), while it is switched on, from its start day to its end day (India
days), and before the start too when it is shown as a teaser. After the end
day it disappears by itself.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.models.announcements import Announcement, AnnouncementDismissal
from app.services.birthday_service import INDIA

AUDIENCES = ("STUDENT", "TEACHER", "ADMIN")
MAX_POINTS = 3
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass
class AnnouncementError(Exception):
    status: int
    code: str
    message: str


def Today() -> date:
    return datetime.now(INDIA).date()


def UtcNow() -> datetime:
    return datetime.now(timezone.utc)


def _IndiaDay(Moment: datetime | None) -> date | None:
    if Moment is None:
        return None
    if Moment.tzinfo is None:  # SQLite hands back UTC without its zone
        Moment = Moment.replace(tzinfo=timezone.utc)
    return Moment.astimezone(INDIA).date()


def _StillDismissed(Item: Announcement, On: date, DismissedAt: datetime | None) -> bool:
    """A "Don't show again" ticked during the teaser holds until the start day
    only: on the start day everyone sees the launch spotlight once more, and a
    tick from then on holds to the end (Shailesh, 16 Dec)."""
    if Phase(Item, On) == "UPCOMING":
        return True
    Day = _IndiaDay(DismissedAt)
    return Day is None or Day >= Item.starts_on


def AudienceFor(Role: str | None) -> str | None:
    Role = (Role or "").upper()
    if Role in ("ADMIN", "SUPER_ADMIN"):
        return "ADMIN"
    return Role if Role in ("STUDENT", "TEACHER") else None


def DayText(Day: date) -> str:
    return f"{Day.day} {MONTHS[Day.month - 1]} {Day.year}"


def _ShortDay(Day: date) -> str:
    return f"{Day.day} {MONTHS[Day.month - 1]}"


def Phase(Item: Announcement, On: date) -> str | None:
    """UPCOMING (shown as a teaser), LIVE, or None (not shown)."""
    if not Item.is_active:
        return None
    if On < Item.starts_on:
        return "UPCOMING" if Item.show_before_start else None
    if On <= Item.ends_on:
        return "LIVE"
    return None


def Status(Item: Announcement, On: date) -> str:
    """For the admin list: OFF, SCHEDULED, TEASER, LIVE or ENDED."""
    if not Item.is_active:
        return "OFF"
    if On > Item.ends_on:
        return "ENDED"
    if On >= Item.starts_on:
        return "LIVE"
    return "TEASER" if Item.show_before_start else "SCHEDULED"


def Countdown(Item: Announcement, On: date) -> str:
    if On < Item.starts_on:
        Days = (Item.starts_on - On).days
        return "Starts tomorrow" if Days == 1 else f"Starts {_ShortDay(Item.starts_on)}"
    Left = (Item.ends_on - On).days
    if Left <= 0:
        return "Last day today"
    if Left == 1:
        return "Ends tomorrow"
    return f"Ends in {Left} days"


def _List(Text: str | None) -> list[str]:
    try:
        Value = json.loads(Text or "[]")
    except ValueError:
        return []
    return [str(Entry) for Entry in Value if str(Entry).strip()] if isinstance(Value, list) else []


def Payload(Item: Announcement, On: date | None = None, Dismissed: bool = False) -> dict[str, Any]:
    On = On or Today()
    return {
        "id": Item.id,
        "title": Item.title,
        "tagline": Item.tagline or "",
        "points": _List(Item.points_json),
        "imageUrl": Item.image_url,
        "thumbUrl": Item.thumb_url or Item.image_url,
        "imageWidth": Item.image_width,
        "imageHeight": Item.image_height,
        "startsOn": Item.starts_on.isoformat(),
        "endsOn": Item.ends_on.isoformat(),
        "startsOnText": DayText(Item.starts_on),
        "endsOnText": DayText(Item.ends_on),
        "showBeforeStart": bool(Item.show_before_start),
        "audiences": [Entry for Entry in _List(Item.audiences_json) if Entry in AUDIENCES],
        "isActive": bool(Item.is_active),
        "sortOrder": Item.sort_order,
        "phase": Phase(Item, On),
        "status": Status(Item, On),
        "countdown": Countdown(Item, On),
        "dismissed": Dismissed,
    }


def Current(Db: Session, UserItem: User) -> list[dict[str, Any]]:
    """The announcements the signed-in user sees now, first first."""
    Audience = AudienceFor(UserItem.role)
    if not Audience:
        return []
    On = Today()
    Rows = (
        Db.query(Announcement)
        .filter(Announcement.is_active.is_(True), Announcement.ends_on >= On, Announcement.image_url.isnot(None))
        .order_by(Announcement.sort_order.asc(), Announcement.starts_on.asc(), Announcement.created_at.asc())
        .all()
    )
    Shown = [Row for Row in Rows if Audience in _List(Row.audiences_json) and Phase(Row, On)]
    DismissedAt = {
        Id: At for (Id, At) in Db.query(AnnouncementDismissal.announcement_id, AnnouncementDismissal.created_at).filter(
            AnnouncementDismissal.user_id == UserItem.id, AnnouncementDismissal.announcement_id.in_([Row.id for Row in Shown] or [""])
        ).all()
    }
    return [Payload(Row, On, Row.id in DismissedAt and _StillDismissed(Row, On, DismissedAt[Row.id])) for Row in Shown]


def Dismiss(Db: Session, UserItem: User, AnnouncementId: str) -> None:
    """'Don't show again' for the student spotlight. Safe to repeat."""
    if Db.get(Announcement, AnnouncementId) is None:
        raise AnnouncementError(404, "NOT_FOUND", "That announcement no longer exists.")
    Filter = (AnnouncementDismissal.announcement_id == AnnouncementId, AnnouncementDismissal.user_id == UserItem.id)
    Existing = Db.query(AnnouncementDismissal).filter(*Filter).first()
    if Existing is None:
        try:
            with Db.begin_nested():
                Db.add(AnnouncementDismissal(announcement_id=AnnouncementId, user_id=UserItem.id, created_at=UtcNow()))
                Db.flush()
        except IntegrityError:  # ticked twice at once
            Existing = Db.query(AnnouncementDismissal).filter(*Filter).first()
    if Existing is not None:
        Existing.created_at = UtcNow()  # a fresh tick, so it counts for the current phase
    Db.commit()


# ---------- admin ---------------------------------------------------------------


def AdminList(Db: Session) -> dict[str, Any]:
    On = Today()
    Rows = Db.query(Announcement).order_by(Announcement.ends_on.desc(), Announcement.created_at.desc()).all()
    Order = {"LIVE": 0, "TEASER": 1, "SCHEDULED": 2, "OFF": 3, "ENDED": 4}
    Items = sorted((Payload(Row, On) for Row in Rows), key=lambda Item: (Order[Item["status"]], Item["startsOn"]))
    return {"announcements": Items, "today": On.isoformat()}


def _Text(Value: Any, Name: str, Low: int, High: int, Required: bool) -> str | None:
    Text = " ".join(str(Value or "").split())
    if not Text:
        if Required:
            raise AnnouncementError(400, "VALIDATION_ERROR", f"{Name} is required.")
        return None
    if len(Text) < Low or len(Text) > High:
        raise AnnouncementError(400, "VALIDATION_ERROR", f"{Name} must be {Low} to {High} characters.")
    return Text


def _Day(Value: Any, Name: str) -> date:
    try:
        return date.fromisoformat(str(Value))
    except (TypeError, ValueError):
        raise AnnouncementError(400, "VALIDATION_ERROR", f"Choose the {Name.lower()}.")


def _Apply(Item: Announcement, Fields: dict[str, Any]) -> None:
    if "title" in Fields:
        Item.title = _Text(Fields["title"], "Title", 3, 80, True)
    if "tagline" in Fields:
        Item.tagline = _Text(Fields["tagline"], "The short line", 3, 160, False)
    if "points" in Fields:
        Points = [_Text(Point, "Each key point", 2, 40, False) for Point in (Fields["points"] or [])]
        Points = [Point for Point in Points if Point]
        if len(Points) > MAX_POINTS:
            raise AnnouncementError(400, "VALIDATION_ERROR", f"Keep it to {MAX_POINTS} key points.")
        Item.points_json = json.dumps(Points, ensure_ascii=False)
    if "startsOn" in Fields:
        Item.starts_on = _Day(Fields["startsOn"], "Start date")
    if "endsOn" in Fields:
        Item.ends_on = _Day(Fields["endsOn"], "End date")
    if "audiences" in Fields:
        Audiences = [str(Entry).upper() for Entry in (Fields["audiences"] or [])]
        Audiences = [Entry for Entry in AUDIENCES if Entry in Audiences]
        if not Audiences:
            raise AnnouncementError(400, "VALIDATION_ERROR", "Choose who sees it: students, teachers or admin.")
        Item.audiences_json = json.dumps(Audiences)
    if "showBeforeStart" in Fields:
        Item.show_before_start = bool(Fields["showBeforeStart"])
    if "isActive" in Fields:
        Item.is_active = bool(Fields["isActive"])
    if "sortOrder" in Fields:
        Item.sort_order = int(Fields["sortOrder"] or 0)
    if Item.starts_on and Item.ends_on and Item.ends_on < Item.starts_on:
        raise AnnouncementError(400, "VALIDATION_ERROR", "The end date must be on or after the start date.")


def _Audit(Db: Session, Actor: User | None, Event: str, Item: Announcement, Extra: dict[str, Any] | None = None) -> None:
    Data = {"announcementId": Item.id, "title": Item.title, "startsOn": str(Item.starts_on), "endsOn": str(Item.ends_on), **(Extra or {})}
    Db.add(AuditLog(user_id=Actor.id if Actor else None, event_type=Event, event_data_json=json.dumps(Data, ensure_ascii=False, default=str)))


def Create(Db: Session, Fields: dict[str, Any], Actor: User | None) -> Announcement:
    for Required in ("title", "startsOn", "endsOn"):
        if Required not in Fields:
            raise AnnouncementError(400, "VALIDATION_ERROR", "Give it a title, a start date and an end date.")
    Item = Announcement(created_by_user_id=Actor.id if Actor else None, updated_by_user_id=Actor.id if Actor else None)
    Fields = {"audiences": list(AUDIENCES), "showBeforeStart": True, **Fields}
    _Apply(Item, Fields)
    Item.is_active = False  # it goes up once its poster is in (Update)
    Db.add(Item)
    Db.flush()
    _Audit(Db, Actor, "ANNOUNCEMENT_CREATED", Item)
    Db.commit()
    Db.refresh(Item)
    return Item


def Update(Db: Session, AnnouncementId: str, Fields: dict[str, Any], Actor: User | None) -> Announcement:
    Item = Db.get(Announcement, AnnouncementId)
    if Item is None:
        raise AnnouncementError(404, "NOT_FOUND", "That announcement no longer exists.")
    Before = Payload(Item)
    _Apply(Item, Fields)
    if Fields.get("isActive") and not Item.image_url:
        raise AnnouncementError(400, "POSTER_MISSING", "Upload the poster before switching it on.")
    Item.updated_by_user_id = Actor.id if Actor else None
    _Audit(Db, Actor, "ANNOUNCEMENT_UPDATED", Item, {"changed": sorted(Fields), "wasActive": Before["isActive"], "isActive": bool(Item.is_active)})
    Db.commit()
    Db.refresh(Item)
    return Item


def SetImage(Db: Session, AnnouncementId: str, Image: dict[str, Any], Actor: User | None) -> Announcement:
    Item = Db.get(Announcement, AnnouncementId)
    if Item is None:
        raise AnnouncementError(404, "NOT_FOUND", "That announcement no longer exists.")
    Item.image_url, Item.thumb_url = Image["imageUrl"], Image["thumbUrl"]
    Item.image_width, Item.image_height = Image["width"], Image["height"]
    Item.updated_by_user_id = Actor.id if Actor else None
    _Audit(Db, Actor, "ANNOUNCEMENT_POSTER", Item, {"imageUrl": Item.image_url})
    Db.commit()
    Db.refresh(Item)
    return Item


def Delete(Db: Session, AnnouncementId: str, Actor: User | None) -> None:
    Item = Db.get(Announcement, AnnouncementId)
    if Item is None:
        raise AnnouncementError(404, "NOT_FOUND", "That announcement no longer exists.")
    _Audit(Db, Actor, "ANNOUNCEMENT_DELETED", Item)
    Db.query(AnnouncementDismissal).filter(AnnouncementDismissal.announcement_id == Item.id).delete(synchronize_session=False)
    Db.delete(Item)
    Db.commit()
