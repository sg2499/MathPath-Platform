"""Announcements on the dashboards (2026-12-16): who sees a poster and when,
the countdown wording, the teaser, "Don't show again", the admin checks and
the poster upload."""
import io
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import AuditLog, User
from app.models.announcements import Announcement, AnnouncementDismissal
from app.services import announcement_service as A
from app.services.announcement_images import PosterError, SavePoster


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # posters land in a scratch uploads/ folder
    engine = create_engine("sqlite://", future=True, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()
    for Id, Role in (("admin", "ADMIN"), ("super", "SUPER_ADMIN"), ("teacher", "TEACHER"), ("student", "STUDENT")):
        session.add(User(id=Id, full_name=Id.title(), email=f"{Id}@x.test", password_hash="x", role=Role, is_active=True))
    session.commit()
    yield session
    session.close()


def _today(monkeypatch, Day):
    monkeypatch.setattr(A, "Today", lambda: Day)


def _poster(Width=1216, Height=1294, Format="JPEG", Mode="RGB"):
    Out = io.BytesIO()
    Image.new(Mode, (Width, Height), (20, 60, 140) if Mode == "RGB" else (20, 60, 140, 128)).save(Out, Format)
    return Out.getvalue()


def _referral(db, admin, **Extra):
    Fields = {
        "title": "Parent Referral Program",
        "tagline": "Welcome 2027 in style with MathPath",
        "points": ["₹500 per admission", "Adjusted against tuition", "No maximum limit"],
        "startsOn": "2026-12-20",
        "endsOn": "2027-01-15",
        **Extra,
    }
    Item = A.Create(db, Fields, admin)
    A.SetImage(db, Item.id, SavePoster(_poster(), Item.id[:8]), admin)
    return A.Update(db, Item.id, {"isActive": True}, admin)


# ---------- when it shows, and the countdown ----------------------------------------------


@pytest.mark.parametrize(
    "Day, Phase, Countdown",
    [
        (date(2026, 12, 16), "UPCOMING", "Starts 20 Dec"),
        (date(2026, 12, 19), "UPCOMING", "Starts tomorrow"),
        (date(2026, 12, 20), "LIVE", "Ends in 26 days"),
        (date(2027, 1, 13), "LIVE", "Ends in 2 days"),
        (date(2027, 1, 14), "LIVE", "Ends tomorrow"),
        (date(2027, 1, 15), "LIVE", "Last day today"),
        (date(2027, 1, 16), None, None),
    ],
)
def test_the_teaser_the_countdown_and_the_end(db, monkeypatch, Day, Phase, Countdown):
    admin = db.get(User, "admin")
    _today(monkeypatch, date(2026, 12, 16))
    _referral(db, admin)
    _today(monkeypatch, Day)
    Shown = A.Current(db, db.get(User, "student"))
    if Phase is None:
        assert Shown == []
        assert A.AdminList(db)["announcements"][0]["status"] == "ENDED"
    else:
        assert len(Shown) == 1 and Shown[0]["phase"] == Phase and Shown[0]["countdown"] == Countdown
        assert Shown[0]["startsOnText"] == "20 Dec 2026" and Shown[0]["endsOnText"] == "15 Jan 2027"


def test_no_teaser_means_hidden_until_the_start(db, monkeypatch):
    admin = db.get(User, "admin")
    _today(monkeypatch, date(2026, 12, 16))
    _referral(db, admin, showBeforeStart=False)
    assert A.Current(db, db.get(User, "teacher")) == []
    assert A.AdminList(db)["announcements"][0]["status"] == "SCHEDULED"
    _today(monkeypatch, date(2026, 12, 20))
    assert A.Current(db, db.get(User, "teacher"))[0]["phase"] == "LIVE"


def test_each_role_sees_it_only_when_it_is_for_them(db, monkeypatch):
    admin = db.get(User, "admin")
    _today(monkeypatch, date(2026, 12, 21))
    Item = _referral(db, admin, audiences=["student", "TEACHER"])
    assert [len(A.Current(db, db.get(User, Id))) for Id in ("student", "teacher", "admin", "super")] == [1, 1, 0, 0]
    A.Update(db, Item.id, {"audiences": ["ADMIN"]}, admin)
    # SUPER_ADMIN counts as admin
    assert [len(A.Current(db, db.get(User, Id))) for Id in ("student", "teacher", "admin", "super")] == [0, 0, 1, 1]


def test_switched_off_or_without_a_poster_it_never_shows(db, monkeypatch):
    admin = db.get(User, "admin")
    _today(monkeypatch, date(2026, 12, 21))
    Draft = A.Create(db, {"title": "Winter Camp", "startsOn": "2026-12-20", "endsOn": "2026-12-31", "isActive": True}, admin)
    assert Draft.is_active is False  # a new one waits for its poster
    with pytest.raises(A.AnnouncementError) as Raised:
        A.Update(db, Draft.id, {"isActive": True}, admin)
    assert Raised.value.code == "POSTER_MISSING"
    db.rollback()
    Item = _referral(db, admin)
    assert len(A.Current(db, db.get(User, "student"))) == 1
    A.Update(db, Item.id, {"isActive": False}, admin)
    assert A.Current(db, db.get(User, "student")) == []
    assert {Row["status"] for Row in A.AdminList(db)["announcements"]} == {"OFF"}


def test_the_payload_carries_everything_the_dashboards_draw(db, monkeypatch):
    admin = db.get(User, "admin")
    _today(monkeypatch, date(2026, 12, 16))
    _referral(db, admin)
    Shown = A.Current(db, db.get(User, "student"))[0]
    assert Shown["title"] == "Parent Referral Program" and Shown["tagline"] == "Welcome 2027 in style with MathPath"
    assert Shown["points"] == ["₹500 per admission", "Adjusted against tuition", "No maximum limit"]
    assert Shown["imageUrl"].startswith("/uploads/announcements/") and Shown["thumbUrl"].endswith("-thumb.webp")
    assert (Shown["imageWidth"], Shown["imageHeight"]) == (1216, 1294)
    assert Shown["dismissed"] is False


# ---------- Don't show again ---------------------------------------------------------------


def test_dont_show_again_is_per_user_and_safe_to_repeat(db, monkeypatch):
    admin = db.get(User, "admin")
    _today(monkeypatch, date(2026, 12, 16))
    Item = _referral(db, admin)
    student, teacher = db.get(User, "student"), db.get(User, "teacher")
    A.Dismiss(db, student, Item.id)
    A.Dismiss(db, student, Item.id)
    assert db.query(AnnouncementDismissal).count() == 1
    assert A.Current(db, student)[0]["dismissed"] is True
    assert A.Current(db, teacher)[0]["dismissed"] is False
    with pytest.raises(A.AnnouncementError):
        A.Dismiss(db, student, "gone")


def test_a_teaser_dismissal_comes_back_once_on_the_start_day(db, monkeypatch):
    """Ticked during the teaser: hidden until 19 Dec, shown again on 20 Dec
    (launch day), and a fresh tick then holds to the end."""
    from datetime import datetime, timezone

    admin, student = db.get(User, "admin"), db.get(User, "student")
    _today(monkeypatch, date(2026, 12, 16))
    Item = _referral(db, admin)
    monkeypatch.setattr(A, "UtcNow", lambda: datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc))
    A.Dismiss(db, student, Item.id)
    assert A.Current(db, student)[0]["dismissed"] is True
    _today(monkeypatch, date(2026, 12, 19))
    assert A.Current(db, student)[0]["dismissed"] is True
    _today(monkeypatch, date(2026, 12, 20))
    assert A.Current(db, student)[0]["dismissed"] is False
    # ticked again on launch day (late evening, India time, still 20 Dec)
    monkeypatch.setattr(A, "UtcNow", lambda: datetime(2026, 12, 20, 17, 0, tzinfo=timezone.utc))
    A.Dismiss(db, student, Item.id)
    assert db.query(AnnouncementDismissal).count() == 1
    for Day in (date(2026, 12, 20), date(2026, 12, 31), date(2027, 1, 15)):
        _today(monkeypatch, Day)
        assert A.Current(db, student)[0]["dismissed"] is True


def test_a_tick_just_before_midnight_india_time_is_still_the_teaser(db, monkeypatch):
    from datetime import datetime, timezone

    admin, student = db.get(User, "admin"), db.get(User, "student")
    _today(monkeypatch, date(2026, 12, 19))
    Item = _referral(db, admin)
    # 23:50 on 19 Dec in India is 18:20 UTC
    monkeypatch.setattr(A, "UtcNow", lambda: datetime(2026, 12, 19, 18, 20, tzinfo=timezone.utc))
    A.Dismiss(db, student, Item.id)
    _today(monkeypatch, date(2026, 12, 20))
    assert A.Current(db, student)[0]["dismissed"] is False


def test_a_dismissal_after_the_start_holds_to_the_end(db, monkeypatch):
    from datetime import datetime, timezone

    admin, student = db.get(User, "admin"), db.get(User, "student")
    _today(monkeypatch, date(2026, 12, 21))
    monkeypatch.setattr(A, "UtcNow", lambda: datetime(2026, 12, 21, 4, 0, tzinfo=timezone.utc))
    Item = _referral(db, admin)
    A.Dismiss(db, student, Item.id)
    _today(monkeypatch, date(2027, 1, 2))
    assert A.Current(db, student)[0]["dismissed"] is True


def test_deleting_one_removes_its_dismissals_and_is_audited(db, monkeypatch):
    admin = db.get(User, "admin")
    _today(monkeypatch, date(2026, 12, 16))
    Item = _referral(db, admin)
    A.Dismiss(db, db.get(User, "student"), Item.id)
    A.Delete(db, Item.id, admin)
    assert db.query(Announcement).count() == 0 and db.query(AnnouncementDismissal).count() == 0
    Events = [Row.event_type for Row in db.query(AuditLog).order_by(AuditLog.id).all()]
    assert {"ANNOUNCEMENT_CREATED", "ANNOUNCEMENT_POSTER", "ANNOUNCEMENT_UPDATED", "ANNOUNCEMENT_DELETED"} <= set(Events)


# ---------- admin checks -----------------------------------------------------------------


@pytest.mark.parametrize(
    "Fields, Message",
    [
        ({"title": "Hi"}, "Title must be 3 to 80 characters."),
        ({"title": "x" * 81}, "Title must be 3 to 80 characters."),
        ({"tagline": "y" * 161}, "The short line must be 3 to 160 characters."),
        ({"points": ["One", "Two", "Three", "Four"]}, "Keep it to 3 key points."),
        ({"points": ["z" * 41]}, "Each key point must be 2 to 40 characters."),
        ({"endsOn": "2026-12-01"}, "The end date must be on or after the start date."),
        ({"audiences": ["PARENT"]}, "Choose who sees it: students, teachers or admin."),
        ({"startsOn": "not a day"}, "Choose the start date."),
    ],
)
def test_the_admin_checks(db, Fields, Message):
    Base = {"title": "Parent Referral Program", "startsOn": "2026-12-20", "endsOn": "2027-01-15"}
    with pytest.raises(A.AnnouncementError) as Raised:
        A.Create(db, {**Base, **Fields}, db.get(User, "admin"))
    assert Raised.value.message == Message


def test_text_is_tidied_and_empty_points_dropped(db):
    Item = A.Create(db, {"title": "  Parent   Referral Program ", "points": ["  ₹500 per admission ", "", "  "], "startsOn": "2026-12-20", "endsOn": "2027-01-15"}, db.get(User, "admin"))
    assert Item.title == "Parent Referral Program" and json.loads(Item.points_json) == ["₹500 per admission"]


# ---------- the poster ---------------------------------------------------------------------


def test_a_poster_is_saved_sharp_and_small(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Saved = SavePoster(_poster(3000, 3200), "abc")
    Full = Image.open(tmp_path / Saved["imageUrl"].lstrip("/"))
    Thumb = Image.open(tmp_path / Saved["thumbUrl"].lstrip("/"))
    assert Full.format == "WEBP" and max(Full.size) == 2000 and (Saved["width"], Saved["height"]) == Full.size
    assert max(Thumb.size) == 640


def test_a_transparent_png_is_put_on_white(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Saved = SavePoster(_poster(800, 800, "PNG", "RGBA"), "png")
    assert Image.open(tmp_path / Saved["imageUrl"].lstrip("/")).mode == "RGB"


@pytest.mark.parametrize(
    "Data, Message",
    [
        (b"", "Choose a poster to upload."),
        (b"not an image", "That file isn't an image we can read. Use a JPG, PNG or WebP."),
        ("small", "The poster is too small. Use one at least 400 × 400 pixels."),
        ("gif", "Use a JPG, PNG or WebP image."),
    ],
)
def test_bad_posters_are_refused(Data, Message, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    if Data == "small":
        Data = _poster(300, 300)
    elif Data == "gif":
        Data = _poster(500, 500, "GIF", "RGB")
    with pytest.raises(PosterError) as Raised:
        SavePoster(Data, "bad")
    assert str(Raised.value) == Message


# ---------- the routes ---------------------------------------------------------------------


@pytest.fixture()
def http(db, monkeypatch):
    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    As = {"user": "admin"}
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: db.get(User, As["user"])
    _today(monkeypatch, date(2026, 12, 16))
    yield TestClient(app), As
    app.dependency_overrides.clear()


def test_admin_puts_the_poster_up_and_every_dashboard_gets_it(http):
    client, As = http
    Made = client.post("/api/admin/announcements", json={"title": "Parent Referral Program", "tagline": "Welcome 2027 in style with MathPath", "points": ["₹500 per admission"], "startsOn": "2026-12-20", "endsOn": "2027-01-15"})
    assert Made.status_code == 200
    Id = Made.json()["announcement"]["id"]
    Up = client.post(f"/api/admin/announcements/{Id}/poster", files={"file": ("poster.jpg", _poster(), "image/jpeg")})
    assert Up.status_code == 200 and Up.json()["announcement"]["imageUrl"]
    On = client.patch(f"/api/admin/announcements/{Id}", json={"isActive": True})
    assert On.status_code == 200 and On.json()["announcement"]["status"] == "TEASER"
    for Who in ("admin", "teacher", "student"):
        As["user"] = Who
        Got = client.get("/api/announcements/current").json()["announcements"]
        assert len(Got) == 1 and Got[0]["countdown"] == "Starts 20 Dec"
    assert client.post(f"/api/announcements/{Id}/dismiss").json() == {"ok": True}
    assert client.get("/api/announcements/current").json()["announcements"][0]["dismissed"] is True


def test_only_admin_can_manage(http):
    client, As = http
    for Who in ("teacher", "student"):
        As["user"] = Who
        assert client.get("/api/admin/announcements").status_code == 403
        assert client.post("/api/admin/announcements", json={"title": "Nope", "startsOn": "2026-12-20", "endsOn": "2026-12-21"}).status_code == 403


def test_route_errors_are_friendly(http):
    client, _ = http
    Bad = client.post("/api/admin/announcements", json={"title": "Hi", "startsOn": "2026-12-20", "endsOn": "2027-01-15"})
    assert Bad.status_code == 400 and "3 to 80" in Bad.text
    Id = client.post("/api/admin/announcements", json={"title": "Parent Referral Program", "startsOn": "2026-12-20", "endsOn": "2027-01-15"}).json()["announcement"]["id"]
    assert client.patch(f"/api/admin/announcements/{Id}", json={"isActive": True}).status_code == 400
    Image400 = client.post(f"/api/admin/announcements/{Id}/poster", files={"file": ("x.txt", b"hello", "text/plain")})
    assert Image400.status_code == 400 and "INVALID_FILE" in Image400.text
    assert client.patch("/api/admin/announcements/missing", json={"title": "Whatever"}).status_code == 404
