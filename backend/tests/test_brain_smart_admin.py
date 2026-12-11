"""Brain Smart, Phase 3: admin switches, extra time, content review and preview (2026-12-11)."""
from __future__ import annotations

import json

import pytest
from fastapi import HTTPException

from app.models.models import User
from app.models.brain_smart import BrainSmartAudit, BrainSmartItem, BrainSmartSetting
from app.services.brain_smart import admin, assignments, settings
from tests.test_brain_smart_engine import NOW, _Dps, _Submit, _World, db  # noqa: F401  (fixture)


@pytest.fixture()
def world(db):
    W = _World(db)
    W["admin"] = User(full_name="Office Admin", email="office@t.local", password_hash="x", role="ADMIN")
    db.add(W["admin"])
    db.commit()
    return W


def _Code(Call):
    with pytest.raises(HTTPException) as Error:
        Call()
    return Error.value.detail["code"]


def test_overview_lists_mapped_levels_all_off(db, world):
    Data = admin.Overview(db)
    Codes = {Row["levelCode"]: Row for Row in Data["levels"]}
    assert set(Codes) == {"PM-L2", "MM-L1"}
    assert all(not Row["enabled"] for Row in Data["levels"])
    assert [Band["band"] for Band in Codes["MM-L1"]["bands"]] == ["MM-1", "MM-2"]
    assert Codes["PM-L2"]["bands"][0]["approvedSlots"] == 0
    assert Data["versions"][0]["version"] == "v2" and Data["versions"][0]["pending"] == 2400
    assert {Row["code"] for Row in Data["centres"]} == {"RAJ", "LAK"}


def test_switches_everywhere_and_per_centre(db, world):
    W = world
    admin.SaveSetting(db, W["pm2"].id, None, True, None, None, W["admin"])
    admin.SaveSetting(db, W["pm2"].id, W["other"].id, False, None, None, W["admin"])
    assert settings.IsEnabled(db, W["pm2"].id, W["centre"].id) is True
    assert settings.IsEnabled(db, W["pm2"].id, W["other"].id) is False
    Data = admin.SaveSetting(db, W["pm2"].id, W["other"].id, None, None, None, W["admin"])  # follow the level again
    assert settings.IsEnabled(db, W["pm2"].id, W["other"].id) is True
    Row = next(Row for Row in Data["levels"] if Row["levelId"] == W["pm2"].id)
    assert Row["enabled"] is True and Row["centres"] == {}
    assert db.query(BrainSmartSetting).filter_by(level_id=W["pm2"].id).one().updated_by_user_id == W["admin"].id


def test_extra_time_is_per_level_and_bounded(db, world):
    W = world
    admin.SaveSetting(db, W["pm2"].id, None, None, 4, 10, W["admin"])
    assert settings.ExtraTime(db, W["pm2"].id) == (4000, 10000)
    assert _Code(lambda: admin.SaveSetting(db, W["pm2"].id, None, None, 31, None, W["admin"])) == "BRAIN_SMART_EXTRA_TIME_RANGE"
    assert _Code(lambda: admin.SaveSetting(db, W["pm2"].id, W["centre"].id, True, 4, None, W["admin"])) == "BRAIN_SMART_EXTRA_TIME_PER_LEVEL"


def test_review_by_lesson_and_level_with_audit(db, world):
    W = world
    Grid = admin.ReviewGrid(db, None, "PL-2")
    assert Grid["version"] == "v2" and len(Grid["lessons"]) == 40 and Grid["lessons"][0]["pending"] == 5
    Lesson = admin.ReviewLesson(db, None, "PL-2", 7)
    assert [Item["sheet"] for Item in Lesson["items"]] == [1, 2, 3, 4, 5]
    Item = Lesson["items"][0]
    assert Item["answers"] and Item["fields"] and Item["feedback"]  # admin sees the answers
    # Void one, approve the lesson: the void one stays void.
    assert _Code(lambda: admin.Review(db, W["admin"], "VOID", "", [Item["itemId"]])) == "BRAIN_SMART_VOID_REASON"
    admin.Review(db, W["admin"], "VOID", "Wrong picture on Sheet 1", [Item["itemId"]])
    Done = admin.Review(db, W["admin"], "APPROVED", None, None, "v2", "PL-2", [7])
    assert Done == {"changed": 4, "matched": 4}
    Statuses = {Row["sheet"]: Row["reviewStatus"] for Row in admin.ReviewLesson(db, None, "PL-2", 7)["items"]}
    assert Statuses == {1: "VOID", 2: "APPROVED", 3: "APPROVED", 4: "APPROVED", 5: "APPROVED"}
    Approved = admin.ReviewLesson(db, None, "PL-2", 7)["items"][1]
    assert Approved["reviewedBy"] == "Office Admin" and Approved["reviewedAt"]
    # The whole level.
    admin.Review(db, W["admin"], "APPROVED", None, None, "v2", "PL-2")
    assert db.query(BrainSmartItem).filter_by(band="PL-2", review_status="APPROVED").count() == 199
    assert db.query(BrainSmartAudit).filter_by(action="ITEM_VOIDED").count() == 1
    assert db.query(BrainSmartAudit).filter_by(action="ITEM_APPROVED").count() == 199
    # Approving again changes nothing.
    assert admin.Review(db, W["admin"], "APPROVED", None, None, "v2", "PL-2")["changed"] == 0
    assert _Code(lambda: admin.Review(db, W["admin"], "MAYBE", None, [Item["itemId"]])) == "BRAIN_SMART_REVIEW_STATUS"
    assert _Code(lambda: admin.Review(db, W["admin"], "APPROVED")) == "BRAIN_SMART_REVIEW_WHAT"


def test_a_voided_item_reaches_no_new_student(db, world):
    W = world
    admin.SaveSetting(db, W["pm2"].id, None, True, None, None, W["admin"])
    admin.Review(db, W["admin"], "APPROVED", None, None, "v2", "PL-2")
    Sheet1 = db.query(BrainSmartItem).filter_by(band="PL-2", lesson_number=7, sheet=1).one()
    admin.Review(db, W["admin"], "VOID", "Wrong picture", [Sheet1.id])
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, 1), NOW)
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, 2), NOW)
    assert [Row.dps_number for Row in assignments.EnsureAssignments(db, W["asha"])] == [2]


def test_preview_by_level_lesson_dps_with_extra_time_and_nothing_saved(db, world):
    W = world
    admin.SaveSetting(db, W["mm1"].id, None, None, 3, 6, W["admin"])
    Data = admin.Preview(db, W["mm1"].id, 16, 2)  # pending content previews too
    Item = db.get(BrainSmartItem, Data["itemId"])
    assert (Item.band, Item.lesson_number, Item.sheet) == ("MM-2", 16, 2)
    assert Data["challenge"]["level"] == "MM-L1"
    assert Data["challenge"]["response_window"] == {"start_ms": Item.window_start_ms + 3000, "end_ms": Item.window_end_ms + 9000}
    Key = json.loads(Item.key_json)["fields"]
    Checked = admin.PreviewCheck(db, Item.id, Key)
    assert Checked["points"] == Item.max_points and Checked["kind"] == "PREVIEW"
    assert admin.PreviewCheck(db, Item.id, {})["points"] == 0
    from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt

    assert db.query(BrainSmartAssignment).count() == 0 and db.query(BrainSmartAttempt).count() == 0
    assert _Code(lambda: admin.Preview(db, W["pm2"].id, 7, 6)) == "BRAIN_SMART_NOT_FOUND"
    assert _Code(lambda: admin.Preview(db)) == "BRAIN_SMART_PREVIEW_WHAT"
