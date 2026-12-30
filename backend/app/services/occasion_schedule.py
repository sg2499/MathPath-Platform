"""When each festival is on, and what an admin has changed (2026-12-26,
Shailesh: "a tab in the admin login where we can set the start and end time
for wishes for every festival so in that way we can control everything end to
end").

A run is one festival in one year. It starts from the planned dates
(occasion_calendar.py); a row in occasion_settings, written the first time an
admin saves it, replaces them. The look starts and ends at a clock time; the
days between are whole India days.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.models.occasions import OccasionSetting, OccasionSwitch
from app.services import birthday_service
from app.services import occasion_calendar as C
from app.services.birthday_service import INDIA

AUDIENCES = ("STUDENT", "TEACHER", "ADMIN")
WHO = {"STUDENT": "students", "TEACHER": "teachers", "ADMIN": "admins"}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MAX_BEFORE, MAX_LONG, MAX_WISH = 14, 45, 160
MINUTE = timedelta(minutes=1)


@dataclass
class ScheduleError(Exception):
    status: int
    code: str
    message: str


def Now() -> datetime:
    return birthday_service.NowIndia()


def _India(Moment: datetime) -> datetime:
    if Moment.tzinfo is None:  # SQLite hands back UTC without its zone
        Moment = Moment.replace(tzinfo=timezone.utc)
    return Moment.astimezone(INDIA)


def DayText(Day: date) -> str:
    return f"{Day.day} {MONTHS[Day.month - 1]} {Day.year}"


@dataclass
class Run:
    item: C.Occasion
    year: int  # of its main day
    starts_at: datetime
    main_from: date
    main_to: date
    ends_at: datetime  # its last minute
    is_on: bool = True
    scene_on: bool = True
    wishes: dict[str, dict[str, str]] = field(default_factory=dict)  # "day" / "after": what an admin has written
    row: OccasionSetting | None = None
    opens: bool = True  # its scene opens by itself; otherwise only when it is asked for

    @property
    def key(self) -> str:
        return self.item.key

    def Covers(self, Moment: datetime) -> bool:
        return self.starts_at <= Moment < self.ends_at + MINUTE

    def PhaseOn(self, Day: date) -> str:
        return "soon" if Day < self.main_from else "day" if Day <= self.main_to else "belated"

    def Words(self, Part: str, Audience: str) -> str:
        """What an admin wrote for the day, or for the days after; else what
        was planned. Empty: the days after have no words of their own."""
        Plan = self.item.wishes if Part == "day" else self.item.belated
        return self.wishes.get(Part, {}).get(Audience) or Plan.get(Audience, "").replace("{year}", str(self.year))

    def Wish(self, Phase: str, Audience: str) -> str:
        return (Phase == "belated" and self.Words("after", Audience)) or self.Words("day", Audience)

    def AllWords(self) -> dict[str, dict[str, str]]:
        return {Part: {Audience: self.Words(Part, Audience) for Audience in AUDIENCES} for Part in ("day", "after")}


def _Planned(Slot: C.Slot) -> Run:
    Main = Slot.main
    Last = Main + timedelta(days=Slot.days - 1)
    return Run(
        item=Slot.item,
        year=Slot.year,
        opens=Slot.opens,
        starts_at=datetime.combine(Main - timedelta(days=Slot.before), time(0, 0), INDIA),
        main_from=Main,
        main_to=Last,
        ends_at=datetime.combine(Last + timedelta(days=Slot.after), time(23, 59), INDIA),
    )


def _Apply(Plan: Run, Row: OccasionSetting | None) -> Run:
    if Row is None:
        return Plan
    try:
        Wishes = json.loads(Row.wishes_json or "{}")
    except ValueError:
        Wishes = {}
    return Run(
        item=Plan.item,
        year=Plan.year,
        opens=Plan.opens,
        starts_at=_India(Row.starts_at),
        main_from=Row.main_from,
        main_to=Row.main_to,
        ends_at=_India(Row.ends_at),
        is_on=bool(Row.is_on),
        scene_on=bool(Row.scene_on),
        wishes={Part: dict(Wishes.get(Part) or {}) for Part in ("day", "after")},
        row=Row,
    )


def Runs(Db: Session, Years: tuple[int, ...]) -> list[Run]:
    """Every festival's run in those years, where that year has a look of its own."""
    Rows = {(Row.occasion_key, Row.year): Row for Row in Db.query(OccasionSetting).filter(OccasionSetting.year.in_(Years))}
    return [_Apply(_Planned(Slot), Rows.get((Slot.item.key, Slot.year))) for Slot in C.CALENDAR if Slot.year in Years]


def _Around(Day: date) -> tuple[int, ...]:
    return (Day.year - 1, Day.year, Day.year + 1)


def SwitchedOff(Db: Session) -> bool:
    """The admin's switch, or the file on the server that works without them."""
    if os.path.exists(C.OFF_FILE):
        return True
    Row = Db.get(OccasionSwitch, "all")
    return Row is not None and not Row.is_on


def RunAt(Db: Session, Moment: datetime) -> Run | None:
    if SwitchedOff(Db):
        return None
    return next((Each for Each in Runs(Db, _Around(Moment.date())) if Each.is_on and Each.Covers(Moment)), None)


def PublicSchedule(Db: Session) -> dict[str, Any]:
    """For the sign-in page: the runs near today, and nothing about anyone."""
    Moment = Now()
    if SwitchedOff(Db):
        return {"now": Moment.isoformat(), "runs": []}
    return {
        "now": Moment.isoformat(),  # the page goes by this clock, not the device's
        "runs": [
            {
                "key": Each.key,
                "year": Each.year,
                "startsAt": Each.starts_at.isoformat(),
                "mainFrom": Each.main_from.isoformat(),
                "mainTo": Each.main_to.isoformat(),
                "endsAt": (Each.ends_at + MINUTE).isoformat(),
                "scene": Each.scene_on,
            }
            for Each in Runs(Db, _Around(Moment.date()))
            if Each.is_on and Each.ends_at > Moment - timedelta(days=2) and Each.starts_at < Moment + timedelta(days=45)
        ]
    }


# ---------- the admin page -------------------------------------------------------------------


def _Status(Each: Run, Moment: datetime, Off: bool) -> str:
    if Moment >= Each.ends_at + MINUTE:
        return "ENDED"
    if not Each.is_on or Off:
        return "OFF"
    return "LIVE" if Each.Covers(Moment) else "NEXT"


def _Same(Each: Run) -> tuple:
    """Its dates and its words: what "Reset To Planned" puts back."""
    return (Each.starts_at, Each.main_from, Each.main_to, Each.ends_at, Each.AllWords())


def _Local(Moment: datetime) -> str:
    return Moment.strftime("%Y-%m-%dT%H:%M")


def Payload(Each: Run, Moment: datetime, Off: bool = False) -> dict[str, Any]:
    Plan = _Planned(next(One for One in C.CALENDAR if (One.item.key, One.year) == (Each.key, Each.year)))
    return {
        "key": Each.key,
        "name": Each.item.name,
        "title": Each.item.title,
        "year": Each.year,
        "startsAt": _Local(Each.starts_at),
        "mainFrom": Each.main_from.isoformat(),
        "mainTo": Each.main_to.isoformat(),
        "endsAt": _Local(Each.ends_at),
        "isOn": Each.is_on,
        "sceneOn": Each.scene_on,
        "opens": Each.opens,
        "status": _Status(Each, Moment, Off),
        "wishes": Each.AllWords(),
        "planned": {"wishes": Plan.AllWords(), "startsAt": _Local(Plan.starts_at), "mainFrom": Plan.main_from.isoformat(), "mainTo": Plan.main_to.isoformat(), "endsAt": _Local(Plan.ends_at)},
        "changed": _Same(Each) != _Same(Plan),
    }


MAX_HISTORY = 500
# how each line _Changes writes begins, and what kind of change it is
_KINDS = (("starts ", "DATES"), ("main day ", "DATES"), ("ends ", "DATES"), ("wishes ", "WISHES"), ("cut scene ", "SCENE"), ("switched ", "SWITCH"), ("back to ", "RESET"))


def _History(Db: Session) -> list[dict[str, Any]]:
    """Newest first. Each one says which festival it was about (None: all of
    them), what changed line by line, and the kinds of change to filter by."""
    Rows = (
        Db.query(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.user_id)
        .filter(AuditLog.event_type.in_(("OCCASION_UPDATED", "OCCASION_RESET", "OCCASIONS_SWITCHED")))
        .order_by(AuditLog.created_at.desc())
        .limit(MAX_HISTORY)
    )
    Names = {Slot.item.key: Slot.item.name for Slot in C.CALENDAR}
    Out = []
    for Log, Name in Rows:
        try:
            Data = json.loads(Log.event_data_json or "{}")
        except ValueError:
            Data = {}
        What, Key, Year = str(Data.get("what") or ""), Data.get("key"), Data.get("year")
        Lines = [Each for Each in What.split(": ", 1)[-1].split("; ") if Each] if Key else [What] if What else []
        Kinds = ["SWITCH"] if not Key else list(dict.fromkeys(Kind for Each in Lines for Start, Kind in _KINDS if Each.startswith(Start)))
        Out.append(
            {
                "id": Log.id,
                "who": Name or "An admin",
                "at": _India(Log.created_at).isoformat() if Log.created_at else None,
                "what": What,
                "key": Key,
                "year": Year,
                "name": Names.get(Key, What.split(": ", 1)[0]) if Key else None,
                "lines": Lines,
                "kinds": Kinds,
            }
        )
    return Out


def _Coming() -> list[C.Planned]:
    """What is planned and has no look yet."""
    return sorted(C.COMING, key=lambda Each: (Each.year, Each.first or date(Each.year, 12, 31), Each.first is None))


def AdminList(Db: Session, Actor: User | None = None) -> dict[str, Any]:
    Moment = Now()
    Off = SwitchedOff(Db)
    Made = sorted(Runs(Db, tuple({Slot.year for Slot in C.CALENDAR})), key=lambda One: One.starts_at)
    Before = {(Each.item.name, Each.year) for Each in Made}
    Coming = _Coming()
    return {
        "now": _Local(Moment),
        "you": birthday_service.FirstName(Actor.full_name) if Actor else "",
        "isOn": not Off,
        "offByServer": os.path.exists(C.OFF_FILE),
        "festivals": [Payload(Each, Moment, Off) for Each in Made],
        "coming": [
            {
                "name": Each.name,
                "year": Each.year,
                "from": Each.first.isoformat() if Each.first else None,
                "to": Each.last.isoformat() if Each.last else None,
                "moon": Each.moon,
                "again": any(Name == Each.name and Year < Each.year for Name, Year in Before),  # it had a look in a year before
            }
            for Each in Coming
        ],
        "years": sorted({Each.year for Each in Made} | {Each.year for Each in Coming}),
        "history": _History(Db),
    }


def _Audit(Db: Session, Actor: User | None, Event: str, What: str, Extra: dict[str, Any]) -> None:
    Db.add(AuditLog(user_id=Actor.id if Actor else None, event_type=Event, event_data_json=json.dumps({"what": What, **Extra}, ensure_ascii=False, default=str)))


def _Find(Db: Session, Key: str, Year: int) -> tuple[C.Slot, Run]:
    Slot = next((Each for Each in C.CALENDAR if (Each.item.key, Each.year) == (Key, Year)), None)
    if Slot is None:
        raise ScheduleError(404, "NOT_FOUND", "That festival isn't on the list.")
    Row = Db.query(OccasionSetting).filter(OccasionSetting.occasion_key == Key, OccasionSetting.year == Year).first()
    return Slot, _Apply(_Planned(Slot), Row)


def _Moment(Value: datetime) -> datetime:
    """The page sends India's clock time without a zone."""
    Value = Value.replace(second=0, microsecond=0)
    return Value.replace(tzinfo=INDIA) if Value.tzinfo is None else Value.astimezone(INDIA)


def _CleanWishes(Plan: Run, Given: dict[str, Any]) -> dict[str, dict[str, str]]:
    Out: dict[str, dict[str, str]] = {"day": {}, "after": {}}
    for Part in Out:
        for Audience in AUDIENCES:
            Text = " ".join(str((Given.get(Part) or {}).get(Audience) or "").split())
            if not Text or Text == Plan.Words(Part, Audience):
                continue  # empty: the planned wish
            if len(Text) > MAX_WISH:
                raise ScheduleError(400, "VALIDATION_ERROR", f"The wish for {WHO[Audience]} is too long. Keep it to {MAX_WISH} characters.")
            if set(Text) & set("{}<>"):
                raise ScheduleError(400, "VALIDATION_ERROR", f"The wish for {WHO[Audience]} has a sign that can't be shown. Leave out {{ }} < and >.")
            Out[Part][Audience] = Text
    return Out


def _Check(Db: Session, New: Run) -> None:
    def Bad(Message: str) -> None:
        raise ScheduleError(400, "VALIDATION_ERROR", Message)

    if New.main_to < New.main_from:
        Bad("The last main day must be on or after the first.")
    if New.main_from.year != New.year:
        Bad(f"The main day must be in {New.year}.")
    if New.ends_at <= New.starts_at:
        Bad("The end must be after the start.")
    if New.starts_at.date() > New.main_from:
        Bad("The look must start on or before the first main day.")
    if New.ends_at.date() < New.main_to:
        Bad("The look must end on or after the last main day.")
    if (New.main_from - New.starts_at.date()).days > MAX_BEFORE:
        Bad(f"The look can start at most {MAX_BEFORE} days before the main day.")
    if (New.ends_at.date() - New.starts_at.date()).days > MAX_LONG:
        Bad(f"A festival can run for at most {MAX_LONG} days.")
    if not New.is_on:
        return
    for Other in Runs(Db, _Around(New.main_from)):
        if (Other.key, Other.year) == (New.key, New.year) or not Other.is_on:
            continue
        if New.starts_at < Other.ends_at + MINUTE and Other.starts_at < New.ends_at + MINUTE:
            raise ScheduleError(409, "CLASH", f"{Other.item.name} is on from {DayText(Other.starts_at.date())} to {DayText(Other.ends_at.date())}. Only one festival can be on at a time: change these dates, or switch that one off first.")


def _When(Moment: datetime) -> str:
    return f"{DayText(Moment.date())}, {Moment.hour % 12 or 12}:{Moment:%M} {'AM' if Moment.hour < 12 else 'PM'}"


def _Changes(Old: Run, New: Run) -> str:
    """One plain line for the history."""
    Out = []
    if Old.is_on != New.is_on:
        Out.append("switched on" if New.is_on else "switched off")
    if Old.scene_on != New.scene_on:
        Out.append("cut scene on" if New.scene_on else "cut scene off")
    if Old.starts_at != New.starts_at:
        Out.append(f"starts {_When(New.starts_at)}")
    if (Old.main_from, Old.main_to) != (New.main_from, New.main_to):
        Out.append(f"main day {DayText(New.main_from)}" + (f" to {DayText(New.main_to)}" if New.main_to != New.main_from else ""))
    if Old.ends_at != New.ends_at:
        Out.append(f"ends {_When(New.ends_at)}")
    if {Part: Old.wishes.get(Part) or {} for Part in ("day", "after")} != New.wishes:
        Out.append("wishes changed")
    return "; ".join(Out)


def Update(Db: Session, Key: str, Year: int, Fields: dict[str, Any], Actor: User | None) -> None:
    Slot, Old = _Find(Db, Key, Year)
    New = Run(
        item=Old.item,
        year=Year,
        starts_at=_Moment(Fields["startsAt"]) if Fields.get("startsAt") else Old.starts_at,
        main_from=Fields.get("mainFrom") or Old.main_from,
        main_to=Fields.get("mainTo") or Old.main_to,
        ends_at=_Moment(Fields["endsAt"]) if Fields.get("endsAt") else Old.ends_at,
        is_on=Old.is_on if Fields.get("isOn") is None else bool(Fields["isOn"]),
        scene_on=Old.scene_on if Fields.get("sceneOn") is None else bool(Fields["sceneOn"]),
        wishes=_CleanWishes(_Planned(Slot), Fields["wishes"]) if Fields.get("wishes") is not None else {Part: Old.wishes.get(Part) or {} for Part in ("day", "after")},
    )
    _Check(Db, New)
    What = _Changes(Old, New)
    if not What:
        return
    _Write(Db, Old, New, Actor, "OCCASION_UPDATED", What)


def _Write(Db: Session, Old: Run, New: Run, Actor: User | None, Event: str, What: str) -> None:
    Row = Old.row or OccasionSetting(occasion_key=New.key, year=New.year)
    Row.starts_at, Row.ends_at = New.starts_at.astimezone(timezone.utc), New.ends_at.astimezone(timezone.utc)
    Row.main_from, Row.main_to = New.main_from, New.main_to
    Row.is_on, Row.scene_on = New.is_on, New.scene_on
    Row.wishes_json = json.dumps(New.wishes, ensure_ascii=False)
    Row.updated_by_user_id = Actor.id if Actor else None
    Db.add(Row)
    _Audit(Db, Actor, Event, f"{New.item.name} {New.year}: {What}", {"key": New.key, "year": New.year})
    try:
        Db.commit()
    except IntegrityError as Problem:  # two admins saving it for the first time at the same moment
        Db.rollback()
        raise ScheduleError(409, "CONFLICT", "Someone else has just changed this festival. Close this, look at it again and save.") from Problem


def Reset(Db: Session, Key: str, Year: int, Actor: User | None) -> None:
    """Back to the planned dates and wishes. What was switched off stays off."""
    Slot, Old = _Find(Db, Key, Year)
    New = _Planned(Slot)
    if Old.row is None or _Same(Old) == _Same(New):
        return
    New.is_on, New.scene_on, New.wishes = Old.is_on, Old.scene_on, {"day": {}, "after": {}}
    _Check(Db, New)
    _Write(Db, Old, New, Actor, "OCCASION_RESET", "back to the planned dates and wishes")


def Switch(Db: Session, On: bool, Actor: User | None) -> None:
    Row = Db.get(OccasionSwitch, "all")
    if (Row is None or Row.is_on) == On:
        return
    if Row is None:
        Row = OccasionSwitch(id="all")
    Row.is_on = On
    Row.updated_by_user_id = Actor.id if Actor else None
    Db.add(Row)
    _Audit(Db, Actor, "OCCASIONS_SWITCHED", f"All festivals switched {'on' if On else 'off'}", {"on": On})
    Db.commit()
