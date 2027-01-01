"""Festivals and special days (2026-12-25): the day is India's, each role gets
its own wish, and the scene plays once per person for the whole festival."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import AssessmentAssignment, BirthdayGreeting, Student, User
from app.models.occasions import OccasionView
from app.services import birthday_service
from app.services import occasion_calendar as C
from app.services import occasion_schedule as S
from app.services import occasion_service as O

XMAS = date(2026, 12, 25)


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", future=True, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()
    for Id, Role in (("admin", "ADMIN"), ("super", "SUPER_ADMIN"), ("teacher", "TEACHER"), ("student", "STUDENT")):
        session.add(User(id=Id, full_name=f"{Id.title()} Person", email=f"{Id}@x.test", password_hash="x", role=Role, is_active=True))
    session.commit()
    yield session
    session.close()


def _on(monkeypatch, Day, Hour=12, Minute=0):
    Moment = datetime(Day.year, Day.month, Day.day, Hour, Minute, tzinfo=birthday_service.INDIA)
    monkeypatch.setattr(S, "Now", lambda: Moment)


def _user(db, Id):
    return db.get(User, Id)


@pytest.fixture(autouse=True)
def nothing_switched_off(monkeypatch, tmp_path):
    monkeypatch.setattr(C, "OFF_FILE", str(tmp_path / "occasions-off"))


def _looks(monkeypatch, *Years):
    """As if every festival had a look of its own in those years."""
    monkeypatch.setattr(C, "CALENDAR", tuple(replace(Each, main=Each.main.replace(year=Year)) for Year in Years for Each in C.CALENDAR))


def _at(db, Day):
    """What is on at midday: its key, its phase and the days to go."""
    Moment = datetime(Day.year, Day.month, Day.day, 12, tzinfo=birthday_service.INDIA)
    Run = S.RunAt(db, Moment)
    return (Run.key, Run.PhaseOn(Day), max(0, (Run.main_from - Day).days)) if Run else (None, None, None)


@pytest.mark.parametrize(
    "Day,Key,Phase,ToGo",
    [
        (date(2026, 12, 24), None, None, None),
        (XMAS, "christmas", "day", 0),
        (date(2026, 12, 26), "christmas", "belated", 0),
        (date(2026, 12, 29), "christmas", "belated", 0),
        (date(2026, 12, 30), "new-year", "soon", 2),
        (date(2026, 12, 31), "new-year", "soon", 1),
        (date(2027, 1, 1), "new-year", "day", 0),
        (date(2027, 1, 7), "new-year", "day", 0),
        (date(2027, 1, 8), None, None, None),
        # the January days: the day before each has the look, and no scene
        (date(2027, 1, 10), None, None, None),
        (date(2027, 1, 11), "youth-day", "soon", 1),
        (date(2027, 1, 12), "youth-day", "day", 0),
        (date(2027, 1, 13), "makar-sankranti", "soon", 1),
        (date(2027, 1, 14), "makar-sankranti", "day", 0),
        (date(2027, 1, 15), "guru-gobind-singh", "day", 0),
        (date(2027, 1, 16), None, None, None),
        (date(2027, 1, 22), "netaji-jayanti", "soon", 1),
        (date(2027, 1, 23), "netaji-jayanti", "day", 0),
        (date(2027, 1, 24), "republic-day", "soon", 2),
        (date(2027, 1, 25), "republic-day", "soon", 1),
        (date(2027, 1, 26), "republic-day", "day", 0),
        (date(2027, 1, 27), None, None, None),
        (date(2028, 1, 12), None, None, None),
        # every year gets new visuals: last year's never come back by themselves
        (date(2027, 12, 25), None, None, None),
        (date(2027, 12, 31), None, None, None),
        (date(2028, 1, 1), None, None, None),
    ],
)
def test_the_calendar(db, Day, Key, Phase, ToGo):
    assert _at(db, Day) == (Key, Phase, ToGo)


def test_no_two_occasions_share_a_day():
    Days = [Each.main + timedelta(days=Offset) for Each in C.CALENDAR for Offset in range(-Each.before, Each.days + Each.after)]
    assert len(Days) == len(set(Days))
    assert [Each.main for Each in C.CALENDAR] == sorted(Each.main for Each in C.CALENDAR)
    assert len({(Each.item.key, Each.year) for Each in C.CALENDAR}) == len(C.CALENDAR)


def test_no_scene_opens_on_two_days_running():
    Opens = [Each.main for Each in C.CALENDAR if Each.opens]
    assert all((Next - One).days > 1 for One, Next in zip(Opens, Opens[1:]))


def test_a_calm_festival_never_opens_its_scene_by_itself(db, monkeypatch):
    """Guru Gobind Singh Jayanti: the wish and the scene are there to be
    played from the dashboard, and nobody is stopped at sign-in."""
    _on(monkeypatch, date(2027, 1, 15))
    Wish = O.ForUser(db, _user(db, "student"))
    assert (Wish["title"], Wish["phase"], Wish["scene"], Wish["seen"], Wish["hold"]) == ("Happy Gurpurab", "day", True, True, None)
    assert "Guru Gobind Singh Jayanti" in Wish["line"] and db.query(OccasionView).count() == 0
    _on(monkeypatch, date(2027, 1, 14))
    assert O.ForUser(db, _user(db, "student"))["seen"] is False


def test_the_day_is_indias(db, monkeypatch):
    # late on the 24th in London is already Christmas in India; late on the 29th there is already the 30th here, and New Year's turn
    for Hour, Expected in ((datetime(2026, 12, 24, 18, 29, tzinfo=timezone.utc), None), (datetime(2026, 12, 24, 18, 31, tzinfo=timezone.utc), "christmas"), (datetime(2026, 12, 29, 18, 29, tzinfo=timezone.utc), "christmas"), (datetime(2026, 12, 29, 18, 31, tzinfo=timezone.utc), "new-year")):
        monkeypatch.setattr(birthday_service, "NowIndia", lambda Hour=Hour: Hour.astimezone(birthday_service.INDIA))
        assert _at(db, S.Now().date())[0] == Expected


def test_every_role_gets_its_own_wish(db, monkeypatch):
    _on(monkeypatch, XMAS)
    Got = {Id: O.ForUser(db, _user(db, Id)) for Id in ("student", "teacher", "admin", "super")}
    assert Got["student"]["title"] == "Merry Christmas" and Got["student"]["firstName"] == "Student" and Got["student"]["day"] == "2026-12-25"
    assert Got["admin"]["line"] == Got["super"]["line"]
    assert len({Got[Id]["line"] for Id in ("student", "teacher", "admin")}) == 3
    _on(monkeypatch, date(2027, 1, 8))
    assert O.ForUser(db, _user(db, "student")) is None


def test_seen_once_for_the_whole_festival(db, monkeypatch):
    _on(monkeypatch, XMAS)
    Student = _user(db, "student")
    assert O.ForUser(db, Student)["seen"] is False
    assert O.MarkSeen(db, Student, "christmas") and O.MarkSeen(db, Student, "christmas")
    assert db.query(OccasionView).count() == 1
    assert O.ForUser(db, Student)["seen"] is True
    assert O.ForUser(db, _user(db, "teacher"))["seen"] is False
    _on(monkeypatch, date(2026, 12, 28))  # still Christmas: not again
    assert O.ForUser(db, Student)["seen"] is True and O.MarkSeen(db, Student, "christmas") and db.query(OccasionView).count() == 1
    _looks(monkeypatch, 2026, 2027)
    _on(monkeypatch, date(2027, 12, 25))
    assert O.ForUser(db, Student)["seen"] is False  # next year it plays again


def test_only_todays_occasion_can_be_marked(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 30))
    assert O.MarkSeen(db, _user(db, "student"), "christmas") is False
    _on(monkeypatch, XMAS)
    assert O.MarkSeen(db, _user(db, "student"), "new-year") is False
    assert db.query(OccasionView).count() == 0


def test_two_devices_at_the_same_moment(db, monkeypatch):
    _on(monkeypatch, XMAS)
    Student = _user(db, "student")
    db.add(OccasionView(user_id="student", occasion_key="christmas", day=XMAS))
    db.commit()
    monkeypatch.setattr(O, "_View", lambda *_: None)  # the other device wrote it after we looked
    assert O.MarkSeen(db, Student, "christmas") is True
    monkeypatch.undo()
    assert db.query(OccasionView).count() == 1


def test_the_api(db, monkeypatch):
    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    _on(monkeypatch, XMAS)
    app.dependency_overrides[get_db] = lambda: db
    try:
        Client = TestClient(app)
        assert Client.get("/api/occasions/today").status_code == 401  # signed-in people only
        app.dependency_overrides[get_current_user] = lambda: _user(db, "teacher")
        Body = Client.get("/api/occasions/today").json()["occasion"]
        assert Body["key"] == "christmas" and Body["seen"] is False
        assert Client.post("/api/occasions/christmas/seen", headers={"X-MP-Client": "1"}).json() == {"ok": True}
        assert Client.get("/api/occasions/today").json()["occasion"]["seen"] is True
    finally:
        app.dependency_overrides.clear()


def test_the_sign_in_page_keeps_the_same_calendar():
    """The sign-in page works the day out in the browser (lib/occasions.ts);
    its dates must match the server's."""
    import re
    from pathlib import Path

    Source = (Path(__file__).resolve().parents[2] / "frontend" / "lib" / "occasions.ts").read_text(encoding="utf-8")
    Theirs = [(Key, date.fromisoformat(Main), int(Days), int(Before), int(After)) for Key, Main, Days, Before, After in re.findall(r'\{ key: "([a-z-]+)", main: "([\d-]+)", days: (\d+), before: (\d+), after: (\d+) \}', Source)]
    assert Theirs == [(Each.item.key, Each.main, Each.days, Each.before, Each.after) for Each in C.CALENDAR]
    assert {Each.item.key: Each.item.title for Each in C.CALENDAR} == dict(re.findall(r'key: "([a-z-]+)",\n    Title: "([^"]+)"', Source))
    # and it knows which of them don't open by themselves
    assert {Each.item.key for Each in C.CALENDAR if not Each.opens} == set(re.findall(r'key: "([a-z-]+)",\n    Title: "[^"]+",\n    Quiet: true', Source))


def test_every_look_has_its_files():
    """The pictures, the scene, its music and its film, for each festival and year."""
    import re
    from pathlib import Path

    Public = Path(__file__).resolve().parents[2] / "frontend" / "public"
    Looks = (Public / "cutscenes" / "occasion" / "looks.js").read_text(encoding="utf-8")
    for Each in C.CALENDAR:
        Look = Each.item.key if Each.item.key in ("christmas", "new-year") else f"{Each.item.key}-{Each.year}"
        Scene = Public / "cutscenes" / "occasion"
        for File in (Scene / f"{Look}.js", Scene / "audio" / f"{Look}.mp3", Scene / "film" / f"{Look}-wide.mp4", Scene / "film" / f"{Look}-tall.mp4", *(Public / "occasions" / Look / f"opening-{Size}.webp" for Size in ("wide", "tall"))):
            assert File.stat().st_size > 5000, File
        # what the engine is told of the look, and the extra films it says there are
        Entry = re.search(rf'"{Look}": \(\(\) => \{{(.*?)\n  \}}\)\(\)', Looks, re.S)
        assert Entry, Look
        for Flag, Suffix in (("fine", "-60"), ("easy", "-easy")):
            Films = [Scene / "film" / f"{Look}-{Shape}{Suffix}.mp4" for Shape in ("wide", "tall")]
            assert [File.exists() for File in Films] == [f"{Flag}: true" in Entry[1]] * 2, Films


@pytest.fixture()
def learner(db):
    db.add(Student(id="s1", user_id="student", student_code="MP-ST-9001", dob="2015-03-04"))
    db.commit()
    return db.get(Student, "s1")


def _paper(db, **Fields):
    db.add(AssessmentAssignment(id="a1", assessment_version_id="v", blueprint_id="b", student_id="s1", **Fields))
    db.commit()


@pytest.mark.parametrize("Minutes,Hold", [(14, "assessment"), (0, "assessment"), (-110, "assessment"), (20, None), (-130, None)])
def test_an_assessment_about_to_start_goes_first(db, monkeypatch, learner, Minutes, Hold):
    _on(monkeypatch, XMAS)
    assert O.ForUser(db, _user(db, "student"))["hold"] is None
    _paper(db, status="ASSIGNED", scheduled_start_at=datetime.now(timezone.utc) + timedelta(minutes=Minutes))
    assert O.ForUser(db, _user(db, "student"))["hold"] == Hold


@pytest.mark.parametrize("Status,Active,Hold", [("IN_PROGRESS", True, "assessment"), ("IN_PROGRESS", False, None), ("COMPLETED", True, None), ("ASSIGNED", True, None)])
def test_an_assessment_being_written_goes_first(db, monkeypatch, learner, Status, Active, Hold):
    _on(monkeypatch, XMAS)
    _paper(db, status=Status, is_active=Active)
    assert O.ForUser(db, _user(db, "student"))["hold"] == Hold
    assert O.ForUser(db, _user(db, "teacher"))["hold"] is None


def test_a_birthday_goes_first_until_its_card_is_closed(db, monkeypatch, learner):
    _on(monkeypatch, XMAS)
    learner.dob = "2015-12-25"
    db.commit()
    assert O.ForUser(db, _user(db, "student"))["hold"] == "birthday"
    db.add(BirthdayGreeting(student_id="s1", year=2026, birthday_date=XMAS, rendered_text="x", dismissed_at=datetime.now(timezone.utc)))
    db.commit()
    assert O.ForUser(db, _user(db, "student"))["hold"] is None


def test_after_the_day_the_wishes_are_belated(db, monkeypatch):
    """Shailesh, 25 Dec: "after today the wishes must say that we hope you had
    a great christmas"."""
    _on(monkeypatch, XMAS)
    Before = {Id: O.ForUser(db, _user(db, Id)) for Id in ("student", "teacher", "admin")}
    assert not any(Wish["belated"] or "We hope" in Wish["line"] for Wish in Before.values())
    for Day in range(26, 30):
        _on(monkeypatch, date(2026, 12, Day))
        for Id in Before:
            Wish = O.ForUser(db, _user(db, Id))
            assert Wish["belated"] is True and Wish["line"].startswith("We hope") and Wish["key"] == "christmas"


def test_belated_begins_at_midnight_in_india(db, monkeypatch):
    """18:30 UTC on the 25th is the 26th in India."""
    from app.services import birthday_service

    for Minute, Expected in ((29, False), (30, True)):

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 25, 18, Minute, tzinfo=timezone.utc).astimezone(tz)

            @classmethod
            def utcnow(cls):
                return datetime(2026, 12, 25, 18, Minute)

        monkeypatch.setattr(birthday_service, "datetime", Clock)
        assert (S.RunAt(db, S.Now()).PhaseOn(S.Now().date()) == "belated") is Expected


def test_the_days_before_only_greet(db, monkeypatch):
    """Shailesh, 25 Dec: "from 30th we shift to the new year feel". The look
    grows for two days; the scene is kept for the day itself."""
    Student = _user(db, "student")
    for Day, ToGo in ((date(2026, 12, 30), 2), (date(2026, 12, 31), 1)):
        _on(monkeypatch, Day)
        Wish = O.ForUser(db, Student)
        assert (Wish["key"], Wish["phase"], Wish["toGo"], Wish["year"], Wish["line"], Wish["hold"]) == ("new-year", "soon", ToGo, 2027, "", None)
        assert Wish["seen"] is True and O.MarkSeen(db, Student, "new-year") is False
    assert db.query(OccasionView).count() == 0
    _on(monkeypatch, date(2027, 1, 1))
    Wish = O.ForUser(db, Student)
    assert Wish["phase"] == "day" and Wish["seen"] is False and Wish["line"].startswith("One bead moved, and a whole new year began")
    assert O.MarkSeen(db, Student, "new-year") and O.ForUser(db, Student)["seen"] is True
    # the week goes on: once each, whichever day they first come
    _on(monkeypatch, date(2027, 1, 7))
    assert O.ForUser(db, Student)["seen"] is True
    Late = O.ForUser(db, _user(db, "teacher"))
    assert (Late["phase"], Late["seen"], Late["belated"]) == ("day", False, False)


def test_no_wish_shows_its_working(db, monkeypatch):
    for Each in C.CALENDAR:
        for Offset in range(-Each.before, Each.days + Each.after):
            _on(monkeypatch, Each.main + timedelta(days=Offset))
            for Id in ("student", "teacher", "admin", "super"):
                assert "{" not in O.ForUser(db, _user(db, Id))["line"]


def test_one_file_switches_everything_off(db, monkeypatch, tmp_path):
    _on(monkeypatch, XMAS)
    Off = tmp_path / "off"
    monkeypatch.setattr(C, "OFF_FILE", str(Off))
    assert O.ForUser(db, _user(db, "student")) is not None
    Off.touch()
    assert O.ForUser(db, _user(db, "student")) is None
    Off.unlink()
    assert O.ForUser(db, _user(db, "student")) is not None
