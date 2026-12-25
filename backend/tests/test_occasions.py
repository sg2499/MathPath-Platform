"""Festivals and special days (2026-12-25): the day is India's, each role gets
its own wish, and the scene plays once per person per day."""
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import User
from app.models.occasions import OccasionView
from app.services import birthday_service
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


def _on(monkeypatch, Day):
    monkeypatch.setattr(O, "Today", lambda: Day)


def _user(db, Id):
    return db.get(User, Id)


@pytest.mark.parametrize("Day,Key", [(date(2026, 12, 24), None), (XMAS, "christmas"), (date(2026, 12, 26), None), (date(2027, 12, 25), "christmas")])
def test_the_calendar(Day, Key):
    Item = O.OccasionOn(Day)
    assert (Item.key if Item else None) == Key


def test_the_day_is_indias(monkeypatch):
    # 19:00 UTC on the 24th is already Christmas in India; 19:00 on the 25th is Boxing Day
    for Hour, Expected in ((datetime(2026, 12, 24, 18, 29, tzinfo=timezone.utc), None), (datetime(2026, 12, 24, 18, 31, tzinfo=timezone.utc), "christmas"), (datetime(2026, 12, 25, 18, 31, tzinfo=timezone.utc), None)):
        monkeypatch.setattr(birthday_service, "NowIndia", lambda Hour=Hour: Hour.astimezone(birthday_service.INDIA))
        Item = O.OccasionOn(O.Today())
        assert (Item.key if Item else None) == Expected


def test_every_role_gets_its_own_wish(db, monkeypatch):
    _on(monkeypatch, XMAS)
    Got = {Id: O.ForUser(db, _user(db, Id)) for Id in ("student", "teacher", "admin", "super")}
    assert Got["student"]["title"] == "Merry Christmas" and Got["student"]["firstName"] == "Student" and Got["student"]["day"] == "2026-12-25"
    assert Got["admin"]["line"] == Got["super"]["line"]
    assert len({Got[Id]["line"] for Id in ("student", "teacher", "admin")}) == 3
    _on(monkeypatch, date(2026, 12, 26))
    assert O.ForUser(db, _user(db, "student")) is None


def test_seen_is_kept_per_person_per_day(db, monkeypatch):
    _on(monkeypatch, XMAS)
    Student = _user(db, "student")
    assert O.ForUser(db, Student)["seen"] is False
    assert O.MarkSeen(db, Student, "christmas") and O.MarkSeen(db, Student, "christmas")
    assert db.query(OccasionView).count() == 1
    assert O.ForUser(db, Student)["seen"] is True
    assert O.ForUser(db, _user(db, "teacher"))["seen"] is False
    _on(monkeypatch, date(2027, 12, 25))
    assert O.ForUser(db, Student)["seen"] is False  # next year it plays again


def test_only_todays_occasion_can_be_marked(db, monkeypatch):
    _on(monkeypatch, date(2026, 12, 26))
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
    Block = Source[Source.index("FIXED_DAYS") : Source.index("};", Source.index("FIXED_DAYS"))]
    Theirs = {(int(M), int(D)): Key for M, D, Key in re.findall(r'"(\d\d)-(\d\d)":\s*"([a-z-]+)"', Block)}
    assert Theirs == {Day: Item.key for Day, Item in O.FIXED_DAYS.items()}
