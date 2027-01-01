"""Users > Festivals (2026-12-26, Shailesh: "a tab in the admin login where we
can set the start and end time for wishes for every festival")."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.models import AuditLog
from app.models.occasions import OccasionSetting
from app.services import occasion_calendar as C
from app.services import occasion_schedule as S
from app.services import occasion_service as O
from tests.test_occasions import XMAS, _looks, _on, _user, db, nothing_switched_off  # noqa: F401


def _save(db, Key="new-year", Year=2027, **Fields):
    S.Update(db, Key, Year, Fields, _user(db, "admin"))


def _row(db, Key):
    return next(Each for Each in S.AdminList(db)["festivals"] if Each["key"] == Key)


def test_the_list_shows_what_is_ready_and_what_is_planned(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 26))
    List = S.AdminList(db)
    assert [(Each["key"], Each["year"], Each["status"], Each["changed"]) for Each in List["festivals"]] == [
        ("christmas", 2026, "LIVE", False), ("new-year", 2027, "NEXT", False), ("youth-day", 2027, "NEXT", False),
        ("makar-sankranti", 2027, "NEXT", False), ("guru-gobind-singh", 2027, "NEXT", False), ("netaji-jayanti", 2027, "NEXT", False),
        ("republic-day", 2027, "NEXT", False)]
    assert [Each["key"] for Each in List["festivals"] if not Each["opens"]] == ["guru-gobind-singh"]
    New = _row(db, "new-year")
    assert (New["startsAt"], New["mainFrom"], New["mainTo"], New["endsAt"]) == ("2026-12-30T00:00", "2027-01-01", "2027-01-07", "2027-01-07T23:59")
    assert List["years"] == [2026, 2027, 2028] and List["isOn"] is True
    assert List["coming"][0] == {"name": "Martyrs' Day", "year": 2027, "from": "2027-01-30", "to": "2027-01-30", "moon": False, "again": False}
    assert [(Each["name"], Each["year"], Each["from"], Each["to"]) for Each in List["coming"] if Each["again"]] == [
        ("Christmas", 2027, "2027-12-25", "2027-12-25"), ("New Year", 2028, "2028-01-01", "2028-01-07"), ("Youth Day", 2028, "2028-01-12", "2028-01-12"),
        ("Netaji Jayanti", 2028, "2028-01-23", "2028-01-23"), ("Republic Day", 2028, "2028-01-26", "2028-01-26"), ("Christmas", 2028, "2028-12-25", "2028-12-25"),
        ("Makar Sankranti", 2028, None, None), ("Guru Gobind Singh Jayanti", 2028, None, None)]
    _on(monkeypatch, date(2027, 1, 20))  # what is over stays on the list
    assert [(Each["key"], Each["status"]) for Each in S.AdminList(db)["festivals"]] == [
        ("christmas", "ENDED"), ("new-year", "ENDED"), ("youth-day", "ENDED"), ("makar-sankranti", "ENDED"), ("guru-gobind-singh", "ENDED"), ("netaji-jayanti", "NEXT"),
        ("republic-day", "NEXT")]


def test_last_years_look_never_comes_back(db, monkeypatch):
    for Day in (date(2027, 12, 25), date(2027, 12, 31), date(2028, 1, 1)):
        _on(monkeypatch, Day)
        assert O.ForUser(db, _user(db, "student")) is None and S.PublicSchedule(db)["runs"] == []
    with pytest.raises(S.ScheduleError) as Error:
        _save(db, "christmas", 2027, isOn=True)
    assert Error.value.status == 404


def test_the_look_starts_and_ends_at_the_minute(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 26))
    _save(db, startsAt=datetime(2026, 12, 31, 18, 30), endsAt=datetime(2027, 1, 7, 20, 0))
    Student = _user(db, "student")
    for Day, Hour, Minute, On in ((date(2026, 12, 31), 18, 29, False), (date(2026, 12, 31), 18, 30, True), (date(2027, 1, 7), 20, 0, True), (date(2027, 1, 7), 20, 1, False)):
        _on(monkeypatch, Day, Hour, Minute)
        assert (O.ForUser(db, Student) is not None) is On, (Day, Hour, Minute)


def test_every_minute_of_the_last_planned_day(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 29), 23, 59)
    assert O.ForUser(db, _user(db, "student"))["key"] == "christmas"
    _on(monkeypatch, date(2026, 12, 30), 0, 0)
    assert O.ForUser(db, _user(db, "student"))["key"] == "new-year"


def test_moving_the_dates_never_plays_it_again(db, monkeypatch):
    _on(monkeypatch, date(2027, 1, 1))
    Student = _user(db, "student")
    assert O.MarkSeen(db, Student, "new-year")
    _save(db, mainFrom=date(2027, 1, 2), mainTo=date(2027, 1, 9), endsAt=datetime(2027, 1, 10, 23, 59))
    _on(monkeypatch, date(2027, 1, 3))
    assert O.ForUser(db, Student)["seen"] is True
    _looks(monkeypatch, 2027, 2028)
    _on(monkeypatch, date(2028, 1, 1))
    assert O.ForUser(db, Student)["seen"] is False  # another year


def test_two_festivals_cannot_be_on_together(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 26))
    with pytest.raises(S.ScheduleError) as Error:
        _save(db, startsAt=datetime(2026, 12, 29, 23, 0))
    assert Error.value.status == 409 and "Christmas is on from 25 Dec 2026 to 29 Dec 2026" in Error.value.message
    with pytest.raises(S.ScheduleError):
        _save(db, "christmas", 2026, endsAt=datetime(2026, 12, 30, 0, 0))
    _save(db, "christmas", 2026, endsAt=datetime(2026, 12, 28, 23, 59))
    _save(db, startsAt=datetime(2026, 12, 29, 0, 0))  # now there is room
    assert _row(db, "new-year")["startsAt"] == "2026-12-29T00:00"
    with pytest.raises(S.ScheduleError):  # the planned dates are taken now
        S.Reset(db, "christmas", 2026, None)
    _save(db, isOn=False)
    S.Reset(db, "new-year", 2027, None)
    assert (_row(db, "new-year")["isOn"], _row(db, "new-year")["startsAt"], _row(db, "new-year")["changed"]) == (False, "2026-12-30T00:00", False)  # off stays off
    S.Reset(db, "christmas", 2026, None)  # a festival that is off is in nobody's way
    _save(db, isOn=True)
    assert _row(db, "new-year")["status"] == "NEXT"


@pytest.mark.parametrize(
    "Fields,Says",
    [
        ({"endsAt": datetime(2026, 12, 29, 0, 0)}, "after the start"),
        ({"startsAt": datetime(2027, 1, 2, 0, 0)}, "on or before the first main day"),
        ({"endsAt": datetime(2027, 1, 6, 23, 59)}, "on or after the last main day"),
        ({"mainTo": date(2026, 12, 31)}, "on or after the first"),
        ({"mainFrom": date(2026, 12, 31)}, "must be in 2027"),
        ({"mainFrom": date(2027, 1, 7), "startsAt": datetime(2026, 12, 20)}, "at most 14 days"),
        ({"endsAt": datetime(2027, 3, 20)}, "at most 45 days"),
        ({"wishes": {"day": {"STUDENT": "x" * 161}}}, "too long"),
        ({"wishes": {"after": {"TEACHER": "Happy {name}"}}}, "can't be shown"),
    ],
)
def test_what_cannot_be_saved(db, monkeypatch, Fields, Says):
    _on(monkeypatch, date(2026, 12, 26))
    with pytest.raises(S.ScheduleError) as Error:
        _save(db, **Fields)
    assert Says in Error.value.message and db.query(OccasionSetting).count() == 0


def test_the_wishes(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 26))
    _save(db, endsAt=datetime(2027, 1, 9, 23, 59), wishes={"day": {"STUDENT": "  Shine   in 2027! ", "TEACHER": ""}, "after": {}})
    _on(monkeypatch, date(2027, 1, 3))
    assert O.ForUser(db, _user(db, "student"))["line"] == "Shine in 2027!"
    assert O.ForUser(db, _user(db, "teacher"))["line"].startswith("Behind every child")  # left empty: as planned
    _on(monkeypatch, date(2027, 1, 9))  # New Year has no belated words of its own: the same wish goes on
    After = O.ForUser(db, _user(db, "student"))
    assert (After["phase"], After["belated"], After["line"]) == ("belated", False, "Shine in 2027!")
    _on(monkeypatch, date(2026, 12, 26))
    _save(db, "christmas", 2026, wishes={"after": {"STUDENT": "Hope it was a merry one."}})
    assert O.ForUser(db, _user(db, "student"))["line"] == "Hope it was a merry one."


def test_the_cut_scene_can_be_left_out(db, monkeypatch):
    _on(monkeypatch, XMAS)
    Student = _user(db, "student")
    assert (O.ForUser(db, Student)["scene"], O.ForUser(db, Student)["seen"]) == (True, False)
    _save(db, "christmas", 2026, sceneOn=False)
    Wish = O.ForUser(db, Student)
    assert (Wish["scene"], Wish["seen"], Wish["key"]) == (False, True, "christmas")


def test_the_switches(db, monkeypatch):
    _on(monkeypatch, XMAS)
    Student = _user(db, "student")
    _save(db, "christmas", 2026, isOn=False)
    assert O.ForUser(db, Student) is None and "christmas" not in {Each["key"] for Each in S.PublicSchedule(db)["runs"]}
    _save(db, "christmas", 2026, isOn=True)
    S.Switch(db, False, _user(db, "admin"))
    assert O.ForUser(db, Student) is None and S.PublicSchedule(db)["runs"] == []
    assert {Each["status"] for Each in S.AdminList(db)["festivals"]} == {"OFF"}
    S.Switch(db, True, _user(db, "admin"))
    assert O.ForUser(db, Student)["key"] == "christmas"


def test_who_changed_what_is_kept(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 26))
    _save(db, endsAt=datetime(2027, 1, 10, 21, 0), sceneOn=False)
    _save(db, endsAt=datetime(2027, 1, 10, 21, 0))  # nothing new: nothing written
    S.Reset(db, "new-year", 2027, _user(db, "super"))
    History = S.AdminList(db)["history"]
    assert db.query(AuditLog).count() == 2 and {Each["who"] for Each in History} == {"Admin Person", "Super Person"}
    assert "New Year 2027: cut scene off; ends 10 Jan 2027, 9:00 PM" in {Each["what"] for Each in History}
    assert _row(db, "new-year")["changed"] is False


def test_each_change_says_what_it_was_about(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 26))
    _save(db, endsAt=datetime(2027, 1, 10, 21, 0), sceneOn=False)
    _save(db, isOn=False)
    S.Switch(db, False, _user(db, "admin"))
    S.Reset(db, "new-year", 2027, _user(db, "super"))
    Found = {tuple(Each["kinds"]): Each for Each in S.AdminList(db)["history"]}
    assert set(Found) == {("SCENE", "DATES"), ("SWITCH",), ("RESET",)} and len(S.AdminList(db)["history"]) == 4
    One = Found[("SCENE", "DATES")]
    assert (One["key"], One["year"], One["name"]) == ("new-year", 2027, "New Year")
    assert One["lines"] == ["cut scene off", "ends 10 Jan 2027, 9:00 PM"]
    Every = next(Each for Each in S.AdminList(db)["history"] if Each["key"] is None)
    assert Every["lines"] == ["All festivals switched off"] and Every["name"] is None


def test_the_sign_in_page_reads_the_same_runs(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 26))
    _save(db, endsAt=datetime(2027, 1, 7, 20, 0))
    Runs = {Each["key"]: Each for Each in S.PublicSchedule(db)["runs"]}
    assert Runs["new-year"] == {"key": "new-year", "year": 2027, "startsAt": "2026-12-30T00:00:00+05:30", "mainFrom": "2027-01-01", "mainTo": "2027-01-07", "endsAt": "2027-01-07T20:01:00+05:30", "scene": True}


def test_the_admin_api(db, monkeypatch):
    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    _on(monkeypatch, date(2026, 12, 26))
    app.dependency_overrides[get_db] = lambda: db
    Head = {"X-MP-Client": "1"}
    try:
        Client = TestClient(app)
        assert Client.get("/api/occasions/schedule").status_code == 200  # before anyone signs in
        assert Client.get("/api/admin/occasions").status_code == 401
        for Id in ("teacher", "student"):
            app.dependency_overrides[get_current_user] = lambda Id=Id: _user(db, Id)
            assert Client.get("/api/admin/occasions").status_code == 403
            assert Client.patch("/api/admin/occasions/new-year/2027", json={"isOn": False}, headers=Head).status_code == 403
            assert Client.put("/api/admin/occasions/switch", json={"isOn": False}, headers=Head).status_code == 403
        app.dependency_overrides[get_current_user] = lambda: _user(db, "admin")
        Body = Client.patch("/api/admin/occasions/new-year/2027", json={"endsAt": "2027-01-08T21:15", "wishes": {"day": {"ADMIN": "Onward."}}}, headers=Head).json()
        New = next(Each for Each in Body["festivals"] if Each["key"] == "new-year")
        assert New["endsAt"] == "2027-01-08T21:15" and New["wishes"]["day"]["ADMIN"] == "Onward." and New["wishes"]["day"]["STUDENT"].startswith("One bead moved, and a whole new year began")
        assert New["wishes"]["after"] == {"STUDENT": "", "TEACHER": "", "ADMIN": ""} and Body["you"] == "Admin"
        Clash = Client.patch("/api/admin/occasions/new-year/2027", json={"startsAt": "2026-12-28T00:00"}, headers=Head)
        assert Clash.status_code == 409 and "Christmas is on" in Clash.text
        assert Client.patch("/api/admin/occasions/holi/2027", json={"isOn": True}, headers=Head).status_code == 404
        assert Client.delete("/api/admin/occasions/new-year/2027", headers=Head).json()["festivals"][1]["changed"] is False
        assert Client.put("/api/admin/occasions/switch", json={"isOn": False}, headers=Head).json()["isOn"] is False
    finally:
        app.dependency_overrides.clear()


def test_the_plan_for_the_years_ahead():
    for Year in (2027, 2028):
        Dated = [Each for Each in C.COMING if Each.year == Year and Each.first]
        assert [Each.first for Each in Dated] == sorted(Each.first for Each in Dated) and all(Each.first.year == Year and Each.first <= Each.last for Each in Dated)
        Names = [Each.name for Each in C.COMING if Each.year == Year]
        assert len(Names) == len(set(Names)) and not set(Names) & {Each.item.name for Each in C.CALENDAR if Each.year == Year}
    # what is planned for one year is planned for the next, the two that only met on 14 Nov 2027 apart
    All = lambda Year: {Each.name for Each in C.COMING if Each.year == Year} | {Each.item.name for Each in C.CALENDAR if Each.year == Year}  # noqa: E731
    assert All(2027) - {"Guru Nanak Jayanti And Children's Day"} == All(2028) - {"Guru Nanak Jayanti", "Children's Day"}
    assert max(Each.year for Each in C.COMING) == C.LAST_YEAR and timedelta(days=S.MAX_LONG) < O.SAME_FESTIVAL



def test_two_admins_saving_at_the_same_moment(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 26))
    Find = S._Find
    _save(db, sceneOn=False)

    def Before(*Args):  # as the other admin's page saw it: nothing saved yet
        Slot, Run = Find(*Args)
        return Slot, S._Planned(Slot)

    monkeypatch.setattr(S, "_Find", Before)
    with pytest.raises(S.ScheduleError) as Error:
        _save(db, isOn=False)
    assert Error.value.status == 409 and "just changed" in Error.value.message
