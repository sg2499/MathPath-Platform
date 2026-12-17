"""Brain Smart against the client's consolidated guide (17 Dec 2026): Master's
two bands switched on their own (E4) and Bridge shown as BRG (B3). The other
fixes of that day (every Number Quest tap, whole numbers in bounds, the
apostrophe rule) are tested with their own code."""
from __future__ import annotations

import json
from datetime import timedelta

from app.models import DPS, Lesson
from app.models.brain_smart import BrainSmartSetting
from app.services.brain_smart import admin, assignments, levels, reports, settings
from tests.test_brain_smart_engine import NOW, _Approve, _Dps, _Submit, _SwitchOn, _World, db  # noqa: F401  (fixture)


def _MasterLesson(db, W, Number):
    Row = Lesson(level_id=W["mm1"].id, lesson_number=Number, lesson_title=f"Lesson {Number}")
    db.add(Row)
    db.flush()
    for D in range(1, 6):
        db.add(DPS(lesson_id=Row.id, dps_number=D, dps_title=f"DPS {D}"))
    db.commit()
    W["lessons"][("MM-L1", Number)] = Row
    return Row


def _Bands(db, W):
    Everywhere = db.query(BrainSmartSetting).filter_by(level_id=W["mm1"].id, centre_id=None).one()
    return settings.BandSwitches(Everywhere)


def test_master_bands_switch_on_their_own(db):
    W = _World(db)
    _MasterLesson(db, W, 3)
    _Approve(db, "MM-1")
    _Approve(db, "MM-2")
    _SwitchOn(db, W["mm1"])
    Overview = admin.SaveSetting(db, W["mm1"].id, None, None, None, None, None, Band="MM-2", BandEnabled=False)
    Master = next(Level for Level in Overview["levels"] if Level["levelCode"] == "MM-L1")
    assert [(B["band"], B["switchable"], B["enabled"]) for B in Master["bands"]] == [("MM-1", True, True), ("MM-2", True, False)]
    _Submit(db, W["asha"], _Dps(db, W, "MM-L1", 3, 1), NOW)
    _Submit(db, W["asha"], _Dps(db, W, "MM-L1", 16, 1), NOW)
    Rows = assignments.EnsureAssignments(db, W["asha"])
    assert [(Row.band, Row.lesson_number) for Row in Rows] == [("MM-1", 3)]  # MM-2 is off
    assert settings.IsEnabled(db, W["mm1"].id, W["centre"].id, "MM-2") is False
    assert settings.IsEnabled(db, W["mm1"].id, W["centre"].id, "MM-1") is True
    assert settings.IsEnabled(db, W["mm1"].id, W["centre"].id) is True  # the level itself stays on
    # Back on: only sheets first done from then on (as for a level).
    Row = db.query(BrainSmartSetting).filter_by(level_id=W["mm1"].id, centre_id=None).one()
    Row.band_switches_json = json.dumps({"MM-2": {"on": True, "at": (NOW + timedelta(hours=1)).isoformat()}})
    db.commit()
    assert [(R.band, R.lesson_number) for R in assignments.EnsureAssignments(db, W["asha"])] == [("MM-1", 3)]
    _Submit(db, W["asha"], _Dps(db, W, "MM-L1", 16, 2), NOW + timedelta(hours=2))
    assert [(R.band, R.lesson_number, R.dps_number) for R in assignments.EnsureAssignments(db, W["asha"])] == [("MM-1", 3, 1), ("MM-2", 16, 2)]
    # The many-students path agrees.
    _Submit(db, W["ravi"], _Dps(db, W, "MM-L1", 16, 3), NOW)
    assert assignments.EnsureForStudents(db, [W["ravi"]]) == 0


def test_band_switch_rules(db):
    W = _World(db)
    _SwitchOn(db, W["pm2"])
    import pytest
    from fastapi import HTTPException

    for Args in (
        (W["pm2"].id, None, "PL-2", False),  # only Master's bands switch on their own
        (W["mm1"].id, W["centre"].id, "MM-2", False),  # never per centre
        (W["mm1"].id, None, "MM-2", None),  # on or off must be said
    ):
        with pytest.raises(HTTPException):
            admin.SaveSetting(db, Args[0], Args[1], None, None, None, None, Band=Args[2], BandEnabled=Args[3])
    # Switching a band before the level has a row makes the row (level still off).
    admin.SaveSetting(db, W["mm1"].id, None, None, None, None, None, Band="MM-1", BandEnabled=False)
    Row = db.query(BrainSmartSetting).filter_by(level_id=W["mm1"].id, centre_id=None).one()
    assert Row.enabled is False and _Bands(db, W) == {"MM-1": {"on": False, "at": None}}
    admin.SaveSetting(db, W["mm1"].id, None, None, None, None, None, Band="MM-1", BandEnabled=True)
    assert _Bands(db, W)["MM-1"]["on"] is True and _Bands(db, W)["MM-1"]["at"]


def test_bridge_is_shown_as_brg(db):
    assert levels.BandLabel("BM-L1", "PL-1") == "BRG"
    assert levels.BandLabel("PM-L1", "PL-1") == "PL-1"
    assert levels.BandLabel("MM-L1", "MM-2") == "MM-2"
    assert admin.BandsForLevel("BM-L1")[0]["label"] == "BRG" and admin.BandsForLevel("BM-L1")[0]["band"] == "PL-1"
    W = _World(db)
    Options = reports.Options(db)
    assert "BRG" in Options["bands"] and Options["bands"].index("BRG") == Options["bands"].index("PL-1") + 1
    assert reports.Report(db, Band="BRG")["totals"]["rounds"] == 0  # a valid filter
