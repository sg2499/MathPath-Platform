"""Only sheets from the switch-on get a Brain Smart activity (Shailesh, 15 Dec 2026)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt, BrainSmartSetting
from app.services.brain_smart import admin, assignments, settings
from tests.test_brain_smart_engine import NOW, _Approve, _Dps, _Submit, _SwitchOn, _World, db  # noqa: F401  (fixture)


def _Since(db, LevelItem, At, Centre=None):
    db.query(BrainSmartSetting).filter_by(level_id=LevelItem.id, centre_id=Centre.id if Centre else None).update({"enabled_at": At})
    db.commit()


def test_switching_on_records_the_moment_and_off_clears_it(db):
    W = _World(db)
    from app.models.models import User

    Admin = User(full_name="Admin", email="a@example.test", password_hash="x", role="ADMIN")
    db.add(Admin)
    db.commit()
    Before = datetime.now(timezone.utc)
    admin.SaveSetting(db, W["pm2"].id, None, True, None, None, Admin)
    Row = db.query(BrainSmartSetting).filter_by(level_id=W["pm2"].id).one()
    On = Row.enabled_at if Row.enabled_at.tzinfo else Row.enabled_at.replace(tzinfo=timezone.utc)
    assert On >= Before
    # Changing extra time, or switching on again, keeps the moment.
    admin.SaveSetting(db, W["pm2"].id, None, None, 5, 5, Admin)
    admin.SaveSetting(db, W["pm2"].id, None, True, None, None, Admin)
    db.refresh(Row)
    assert (Row.enabled_at if Row.enabled_at.tzinfo else Row.enabled_at.replace(tzinfo=timezone.utc)) == On
    admin.SaveSetting(db, W["pm2"].id, None, False, None, None, Admin)
    db.refresh(Row)
    assert Row.enabled_at is None and settings.EnabledSince(db, W["pm2"].id, None) is None


def test_only_sheets_first_submitted_after_the_switch_on_get_an_activity(db):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])
    _Since(db, W["pm2"], NOW)
    Old, OldRedone, New = (_Dps(db, W, "PM-L2", 7, Number) for Number in (1, 2, 3))
    _Submit(db, W["asha"], Old, NOW - timedelta(days=3))
    _Submit(db, W["asha"], OldRedone, NOW - timedelta(days=2))
    _Submit(db, W["asha"], OldRedone, NOW + timedelta(hours=1))  # a re-attempt today: still an old sheet
    _Submit(db, W["asha"], New, NOW + timedelta(hours=2))
    assert [Row.dps_number for Row in assignments.EnsureAssignments(db, W["asha"])] == [3]
    # The teacher and admin lists make the same choice.
    _Submit(db, W["ravi"], Old, NOW - timedelta(days=1))
    _Submit(db, W["ravi"], New, NOW + timedelta(minutes=5))
    assert assignments.EnsureForStudents(db, [W["asha"], W["ravi"]]) == 1
    assert sorted((Row.student_id == W["ravi"].id, Row.dps_number) for Row in db.query(BrainSmartAssignment).all()) == [(False, 3), (True, 3)]


def test_a_centre_switched_on_later_counts_from_its_own_moment(db):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])
    _Since(db, W["pm2"], NOW - timedelta(days=10))
    _SwitchOn(db, W["pm2"], Centre=W["other"])
    _Since(db, W["pm2"], NOW, Centre=W["other"])
    Dps1 = _Dps(db, W, "PM-L2", 7, 1)
    _Submit(db, W["asha"], Dps1, NOW - timedelta(days=1))  # Rajarhat follows the level: on 10 days ago
    _Submit(db, W["ravi"], Dps1, NOW - timedelta(days=1))  # Laketown: on only from NOW
    assert len(assignments.EnsureAssignments(db, W["asha"])) == 1
    assert assignments.EnsureAssignments(db, W["ravi"]) == []


def test_the_one_off_clean_up_removes_unplayed_back_filled_activities_only(db, monkeypatch):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])  # as live on 14 Dec night: on, back-fill made by the old rule
    Sheets = [_Dps(db, W, "PM-L2", 7, Number) for Number in (1, 2, 3, 4)]
    for Number, Sheet in enumerate(Sheets):
        _Submit(db, W["asha"], Sheet, NOW - timedelta(days=4 - Number) if Number < 3 else NOW + timedelta(hours=1))
    Rows = {Row.dps_number: Row for Row in assignments.EnsureAssignments(db, W["asha"])}
    assert sorted(Rows) == [1, 2, 3, 4]
    Made = datetime(2026, 12, 14, 18, 25, tzinfo=timezone.utc)
    for Row in Rows.values():
        Row.created_at = Made
    db.add(BrainSmartAttempt(assignment_id=Rows[2].id, student_id=W["asha"].id, kind="SCORED", status="MARKED",
                             started_at=NOW, answer_opens_at=NOW, deadline_at=NOW + timedelta(minutes=2), points=1, max_points=1))
    db.commit()
    _Since(db, W["pm2"], NOW)  # the switch-on moment the startup step gives it
    assert assignments.remove_back_filled(db) == 2  # sheets 1 and 3: before the switch-on, never played
    Left = sorted(Row.dps_number for Row in db.query(BrainSmartAssignment).all())
    assert Left == [2, 4]  # 2 was played (kept with its score); 4 is a sheet from after the switch-on
    assert assignments.remove_back_filled(db) == 0
    # Nothing made after the one-off date is ever touched.
    Late = db.query(BrainSmartAssignment).filter_by(dps_number=4).one()
    Late.unlocked_at = NOW - timedelta(days=9)
    Late.created_at = assignments.CLEAN_UP_MADE_BEFORE + timedelta(days=1)
    db.commit()
    assert assignments.remove_back_filled(db) == 0
    # And no new activity is made for the removed sheets.
    assert sorted(Row.dps_number for Row in assignments.EnsureAssignments(db, W["asha"])) == [2, 4]


def test_a_sheet_done_before_the_switch_on_shows_as_done_before_not_locked(db):
    from app.services.brain_smart import play

    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])
    _Since(db, W["pm2"], NOW)
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, 1), NOW - timedelta(days=2))  # before
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, 2), NOW + timedelta(hours=1))  # after
    _Dps(db, W, "PM-L2", 7, 3)  # not done yet
    Lesson = next(Item for Item in play.LessonRounds(db, W["asha"]) if Item["lessonNumber"] == 7)
    Status = {Round["sheet"]: Round["status"] for Round in Lesson["rounds"]}
    assert Status[1] == "BEFORE_START" and Status[2] == "READY" and Status[3] == "LOCKED"
    assert "assignmentId" not in next(Round for Round in Lesson["rounds"] if Round["sheet"] == 1)
    # It never counts towards the lesson's rounds.
    assert Lesson["available"] == len(Lesson["rounds"]) - 1
