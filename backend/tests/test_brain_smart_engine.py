"""Brain Smart, Phase 1: content, marking, unlocking and freezing (2026-12-11)."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.models import models
from app.models.models import DPS, Attempt, Lesson, Level, Module, Student, User
from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt, BrainSmartContentVersion, BrainSmartItem, BrainSmartSetting
from app.models.payments import PaymentCentre
from app.services.brain_smart import assignments, content, grading, levels, settings

FIXTURE = Path(__file__).parent / "fixtures" / "brain_smart_score_parity.json"
NOW = datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc)


# ------------------------------------------------------------------ marking

def test_marking_matches_the_pack_on_every_activity():
    """The pack's own score() produced these points for every activity of
    Lessons 1-40 at every level: the right answer, wrong ones, partial
    two-part answers, empty, answers of the wrong type, and for typed answers
    every variant, case and punctuation, the letter alone and near misses."""
    Cases = json.loads(FIXTURE.read_text())["cases"]
    assert len(Cases) > 9000
    Disagree = [Case["id"] for Case in Cases if grading.Score({"fields": Case["key"], "text_fields": Case.get("text_fields") or []}, Case["responses"]) != Case["points"]]
    assert Disagree == []
    assert {Case["points"] for Case in Cases} == {0, 1, 2}
    assert any(Case.get("text_fields") for Case in Cases)  # typed answers are covered too


@pytest.mark.parametrize("Key,Response,Points", [
    ({"a": 3}, {"a": 3}, 1),
    ({"a": 3}, {"a": "3"}, 0),
    ({"a": 1}, {"a": True}, 0),
    ({"a": ["X", "Y"]}, {"a": ["X", "Y"]}, 1),
    ({"a": ["X", "Y"]}, {"a": ["Y", "X"]}, 0),
    ({"a": "B", "b": 4}, {"a": "B", "b": 5}, 1),
    ({"a": "B"}, None, 0),
])
def test_marking_rules(Key, Response, Points):
    assert grading.Score({"fields": Key}, Response) == Points


@pytest.mark.parametrize("Accepted,Given,Right", [
    (["Ahmedabad"], "ahmedabad", True),
    (["Ahmedabad"], "  Ahmedabad. ", True),
    (["the Ganga", "Ganges"], "Ganga", True),
    (["Ganges"], "the  ganges!", True),
    (["Ahmedabad"], "A", False),  # the starting letter alone
    (["A"], "a", True),  # unless the answer is that letter
    (["Elephant"], "", False),
    (["Café"], "cafe", True),
    (["Ahmedabad"], "Ahmedabd", False),
])
def test_short_text(Accepted, Given, Right):
    assert grading.Score({"fields": {"answer": Accepted}}, {"answer": Given}, {"answer": "short_text"}) == int(Right)


def test_clean_responses_keeps_only_this_activitys_fields():
    Public = {"fields": [
        {"id": "count", "type": "integer", "min": 0, "max": 10},
        {"id": "answer", "type": "single_choice"},
        {"id": "order", "type": "ordered_tokens"},
        {"id": "word", "type": "short_text", "max_length": 5},
    ]}
    Clean = grading.CleanResponses(Public, {"count": 4, "answer": "B", "order": ["a", "b"], "word": "abcdefgh", "extra": "x"})
    assert Clean == {"count": 4, "answer": "B", "order": ["a", "b"], "word": "abcde"}
    assert grading.CleanResponses(Public, {"count": True, "answer": 3, "order": "ab"}) == {}
    # whole numbers inside the field's own inclusive bounds only; nothing coerced (guide p8, 17 Dec 2026)
    for Bad in (4.0, 4.5, "4", -1, 11, None):
        assert "count" not in grading.CleanResponses(Public, {"count": Bad}), Bad
    for Good in (0, 10):
        assert grading.CleanResponses(Public, {"count": Good}) == {"count": Good}
    assert grading.CleanResponses(Public, "nonsense") == {}


# ------------------------------------------------------------------ levels

@pytest.mark.parametrize("Level_,Lesson_,Band", [
    ("YLM-L1", 1, "YLP"), ("PM-L1", 3, "PL-1"), ("PM-L4", 12, "PL-4"), ("IM-L3", 7, "IM-3"),
    ("MM-L1", 15, "MM-1"), ("MM-L1", 16, "MM-2"), ("MM-L1", 30, "MM-2"), ("BM-L1", 40, "PL-1"),
    ("YLM-L0", 1, "BLM"), ("XX-L9", 1, None), ("IM-L1", 0, None),
])
def test_level_map(Level_, Lesson_, Band):
    assert levels.BandFor(Level_, Lesson_) == Band


def test_sheets_follow_dps_one_to_five():
    assert [levels.SheetFor(Number) for Number in range(0, 8)] == [None, 1, 2, 3, 4, 5, None, None]


# ------------------------------------------------------------------ content

@pytest.fixture()
def db():
    # BRAIN_SMART_TEST_DB=postgresql://... runs these tests on a throwaway
    # PostgreSQL database (as production); the default is a SQLite file.
    Url = os.environ.get("BRAIN_SMART_TEST_DB")
    PathName = None
    if not Url:
        Fd, PathName = tempfile.mkstemp(suffix=".sqlite3")
        os.close(Fd)
        Url = f"sqlite:///{PathName}"
    Engine = create_engine(Url, poolclass=NullPool)
    if PathName is None:
        models.Base.metadata.drop_all(Engine)
    models.Base.metadata.create_all(Engine)
    Session = sessionmaker(bind=Engine, autoflush=False, autocommit=False, future=True)()
    try:
        yield Session
    finally:
        Session.close()
        if PathName is None:
            models.Base.metadata.drop_all(Engine)
        Engine.dispose()
        if PathName:
            os.remove(PathName)


def test_v2_imports_once_all_pending_and_keys_stay_out_of_public(db):
    content.ensure_brain_smart_content(db)
    content.ensure_brain_smart_content(db)
    assert db.query(BrainSmartContentVersion).count() == 1
    Version = db.query(BrainSmartContentVersion).one()
    assert Version.version == "v2" and Version.schema_version == 4
    Items = db.query(BrainSmartItem).all()
    assert len(Items) == 12 * 40 * 5  # 11 levels and Bloomers, Lessons 1-40
    assert {Item.review_status for Item in Items} == {"PENDING"}
    assert {Item.band for Item in Items} == set(levels.BANDS)
    assert levels.BandsWithContent(db) == list(levels.BANDS)
    Typed = 0
    for Item in Items:
        Public = json.loads(Item.public_json)
        assert "key" not in Public and "text_fields" not in Public and "accepted_answers" not in Public
        Key = json.loads(Item.key_json)
        assert Key["fields"] and Key["max_points"] == Item.max_points
        assert Item.window_start_ms < Item.window_end_ms <= Item.duration_ms
        if Key.get("text_fields"):
            Typed += 1
            assert all(isinstance(Answer, str) for Answer in Key["fields"]["answer"])
    assert Typed > 100
    # Lessons 1-4: the 240 activities of the pack's ready-made set.
    assert db.query(BrainSmartItem).filter(BrainSmartItem.lesson_number <= 4).count() == 240
    # The A-Z quiz is in each lesson's knowledge slot, and MM-2 starts again
    # at A in Master lesson 16.
    Mm2 = db.query(BrainSmartItem).filter_by(band="MM-2", lesson_number=16).all()
    assert any(Row.challenge_id.endswith(":az1-A") for Row in Mm2)
    Pl2 = db.query(BrainSmartItem).filter_by(band="PL-2", lesson_number=2).all()
    assert any(Row.challenge_id.endswith(":az1-B") for Row in Pl2)


def test_newest_approved_version_wins_and_pending_never_shows(db, tmp_path, monkeypatch):
    content.ensure_brain_smart_content(db)
    assert content.ApprovedItem(db, "PL-2", 7, 3) is None
    V1 = db.query(BrainSmartItem).filter_by(band="PL-2", lesson_number=7, sheet=3).one()
    V1.review_status = "APPROVED"
    db.commit()
    assert content.ApprovedItem(db, "PL-2", 7, 3).id == V1.id
    # A second version of the same slot, approved, wins for new assignments.
    V2 = BrainSmartItem(version="v3", band="PL-2", lesson_number=7, sheet=3, challenge_id="bs4:PL-2:7:sheet3:x", title="New",
                        duration_ms=20000, window_start_ms=9000, window_end_ms=19000, max_points=1,
                        public_json="{}", key_json='{"fields":{"answer":"A"}}', review_status="APPROVED")
    db.add(V2)
    db.commit()
    assert content.ApprovedItem(db, "PL-2", 7, 3).id == V2.id
    V2.review_status = "VOID"
    db.commit()
    assert content.ApprovedItem(db, "PL-2", 7, 3).id == V1.id


def test_extra_time_lengthens_watch_and_answer_and_moves_the_rest():
    Public = {"duration_ms": 25450, "phases": [
        {"name": "ready", "start_ms": 0, "end_ms": 3200},
        {"name": "watch", "start_ms": 3200, "end_ms": 10200},
        {"name": "answer", "start_ms": 10200, "end_ms": 24100},
        {"name": "done", "start_ms": 24100, "end_ms": 25450},
    ], "response_window": {"start_ms": 10200, "end_ms": 24100}}
    Longer = assignments.ApplyExtraTime(Public, 2000, 5000)
    assert [(P["start_ms"], P["end_ms"]) for P in Longer["phases"]] == [(0, 3200), (3200, 12200), (12200, 31100), (31100, 32450)]
    assert Longer["response_window"] == {"start_ms": 12200, "end_ms": 31100}
    assert Longer["duration_ms"] == 32450
    assert Public["phases"][1]["end_ms"] == 10200  # the original is untouched
    assert assignments.ApplyExtraTime(Public, 0, 0) is Public


# ------------------------------------------------------------------ unlocking

def _World(db):
    content.ensure_brain_smart_content(db)
    Users = [User(full_name=Name, email=f"{Code}@t.local", password_hash="x", role="STUDENT") for Name, Code in [("Asha", "a"), ("Ravi", "r")]]
    db.add_all(Users)
    Mod = Module(module_code="PM", module_name="Preparatory Module")
    MMod = Module(module_code="MM", module_name="Master Module")
    db.add_all([Mod, MMod])
    db.flush()
    Pm2 = Level(module_id=Mod.id, level_code="PM-L2", level_name="PM Level 2")
    Mm1 = Level(module_id=MMod.id, level_code="MM-L1", level_name="MM Level 1")
    db.add_all([Pm2, Mm1])
    db.flush()
    Centre = PaymentCentre(code="RAJ", name="Rajarhat")
    Other = PaymentCentre(code="LAK", name="Laketown")
    db.add_all([Centre, Other])
    db.flush()
    Lessons = {}
    for LevelItem, Numbers in [(Pm2, [7, 8, 9]), (Mm1, [16])]:
        for Number in Numbers:
            L = Lesson(level_id=LevelItem.id, lesson_number=Number, lesson_title=f"Lesson {Number}")
            db.add(L)
            db.flush()
            Lessons[(LevelItem.level_code, Number)] = L
            for D in range(1, 7 if (LevelItem.level_code, Number) == ("PM-L2", 8) else 6):
                db.add(DPS(lesson_id=L.id, dps_number=D, dps_title=f"DPS {D}"))
    Asha = Student(user_id=Users[0].id, student_code="MP-ST-0201", current_level_id=Pm2.id, centre_id=Centre.id)
    Ravi = Student(user_id=Users[1].id, student_code="MP-ST-0202", current_level_id=Pm2.id, centre_id=Other.id)
    db.add_all([Asha, Ravi])
    db.commit()
    return {"pm2": Pm2, "mm1": Mm1, "centre": Centre, "other": Other, "lessons": Lessons, "asha": Asha, "ravi": Ravi}


def _Dps(db, W, Level_, Lesson_, Number):
    return db.query(DPS).filter_by(lesson_id=W["lessons"][(Level_, Lesson_)].id, dps_number=Number).one()


def _Submit(db, Student_, Dps_, At, Status="SUBMITTED", Mode="PRACTICE"):
    Row = Attempt(dps_id=Dps_.id, student_id=Student_.id, mode=Mode, status=Status, started_at=At - timedelta(minutes=10),
                  expires_at=At, submitted_at=At if Status != "IN_PROGRESS" else None, duration_seconds=600)
    db.add(Row)
    db.commit()
    return Row


def _Approve(db, Band=None, Lesson_=None):
    Query = db.query(BrainSmartItem)
    if Band:
        Query = Query.filter_by(band=Band)
    if Lesson_:
        Query = Query.filter_by(lesson_number=Lesson_)
    Query.update({"review_status": "APPROVED"})
    db.commit()


def _SwitchOn(db, LevelItem, Centre=None, On=True, **Extra):
    db.add(BrainSmartSetting(level_id=LevelItem.id, centre_id=Centre.id if Centre else None, enabled=On, **Extra))
    db.commit()


def test_unlocks_on_first_submission_only_frozen_and_nothing_scored(db):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])
    Dps3 = _Dps(db, W, "PM-L2", 7, 3)
    First = _Submit(db, W["asha"], Dps3, NOW)
    _Submit(db, W["asha"], Dps3, NOW + timedelta(days=1))  # a re-attempt
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, 4), NOW, Status="IN_PROGRESS")  # not submitted
    Rows = assignments.EnsureAssignments(db, W["asha"])
    assert [(Row.lesson_number, Row.dps_number) for Row in Rows] == [(7, 3)]
    Row = Rows[0]
    assert Row.band == "PL-2" and Row.unlocked_by_attempt_id == First.id
    assert assignments._Aware(Row.unlocked_at) == NOW
    Item = db.query(BrainSmartItem).filter_by(band="PL-2", lesson_number=7, sheet=3).one()
    assert Row.challenge_id == Item.challenge_id and Row.key_json == Item.key_json and Row.version == "v2"
    assert db.query(BrainSmartAttempt).count() == 0  # availability only
    # Asking again makes nothing new.
    assert [R.id for R in assignments.EnsureAssignments(db, W["asha"])] == [Row.id]
    assert db.query(BrainSmartAssignment).count() == 1


def test_auto_submitted_and_assigned_dps_unlock_too(db):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, 1), NOW, Status="AUTO_SUBMITTED", Mode="ASSIGNMENT")
    assert [Row.dps_number for Row in assignments.EnsureAssignments(db, W["asha"])] == [1]


def test_nothing_when_off_pending_or_no_sheet(db):
    W = _World(db)
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, 1), NOW)
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 8, 6), NOW)  # DPS 6: no sheet
    assert assignments.EnsureAssignments(db, W["asha"]) == []  # level off
    _SwitchOn(db, W["pm2"])
    assert assignments.EnsureAssignments(db, W["asha"]) == []  # content pending
    _Approve(db, "PL-2")
    assert [(Row.lesson_number, Row.dps_number) for Row in assignments.EnsureAssignments(db, W["asha"])] == [(7, 1)]


def test_centre_switch_wins_over_everywhere(db):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"], W["centre"])  # pilot at Rajarhat only
    for Student_ in (W["asha"], W["ravi"]):
        _Submit(db, Student_, _Dps(db, W, "PM-L2", 7, 2), NOW)
    assert len(assignments.EnsureAssignments(db, W["asha"])) == 1
    assert assignments.EnsureAssignments(db, W["ravi"]) == []
    assert settings.IsEnabled(db, W["pm2"].id, W["other"].id) is False
    _SwitchOn(db, W["pm2"])  # everywhere on
    _SwitchOn(db, W["pm2"], W["other"], On=False)  # but Laketown kept off
    assert settings.IsEnabled(db, W["pm2"].id, W["centre"].id) is True
    assert settings.IsEnabled(db, W["pm2"].id, W["other"].id) is False
    assert settings.IsEnabled(db, W["pm2"].id, None) is True


def test_master_lesson_16_uses_mm2_and_lesson_filter(db):
    W = _World(db)
    _Approve(db, "MM-2")
    _SwitchOn(db, W["mm1"])
    _Submit(db, W["asha"], _Dps(db, W, "MM-L1", 16, 5), NOW)
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, 5), NOW)
    Rows = assignments.EnsureAssignments(db, W["asha"], [W["lessons"][("MM-L1", 16)].id])
    assert [(Row.band, Row.lesson_number, Row.dps_number) for Row in Rows] == [("MM-2", 16, 5)]
    Item = db.query(BrainSmartItem).filter_by(band="MM-2", lesson_number=16, sheet=5).one()
    assert Rows[0].challenge_id == Item.challenge_id
    assert assignments.EnsureAssignments(db, W["asha"], []) == []


def test_a_frozen_activity_never_changes(db):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"], extra_watch_ms=2000, extra_answer_ms=4000)
    Dps1 = _Dps(db, W, "PM-L2", 9, 1)
    _Submit(db, W["asha"], Dps1, NOW)
    Row = assignments.AssignmentForDps(db, W["asha"], Dps1.id)
    Frozen = (Row.public_json, Row.key_json, Row.window_start_ms, Row.window_end_ms, Row.duration_ms)
    Item = db.get(BrainSmartItem, Row.item_id)
    assert (Row.window_start_ms, Row.window_end_ms) == (Item.window_start_ms + 2000, Item.window_end_ms + 6000)
    assert (Row.extra_watch_ms, Row.extra_answer_ms) == (2000, 4000)
    # The setting changes, the item is voided and a new version approved:
    # the student's activity stays exactly as it was.
    db.query(BrainSmartSetting).update({"extra_watch_ms": 0, "extra_answer_ms": 0})
    Item.review_status = "VOID"
    Item.key_json = '{"fields":{"answer":"Z"}}'
    db.commit()
    Again = assignments.AssignmentForDps(db, W["asha"], Dps1.id)
    assert Again.id == Row.id
    assert (Again.public_json, Again.key_json, Again.window_start_ms, Again.window_end_ms, Again.duration_ms) == Frozen


def test_first_submission_picks_the_earliest(db):
    W = _World(db)
    Dps1 = _Dps(db, W, "PM-L2", 7, 1)
    Later = _Submit(db, W["asha"], Dps1, NOW + timedelta(hours=2))
    Earlier = _Submit(db, W["asha"], Dps1, NOW)
    assert assignments.FirstSubmissions(db, W["asha"].id)[Dps1.id][0] == Earlier.id
    assert Later.id != Earlier.id
    assert assignments.FirstSubmissions(db, W["asha"].id, []) == {}


def test_the_browser_copy_of_the_drawing_code_is_the_pack_unchanged():
    """frontend/public/brain-smart holds the pack's drawing code for the
    browser; it must stay byte for byte the pack's own."""
    Pack = Path(__file__).resolve().parents[1] / "brain_smart" / "lesson_bank"
    Public = Path(__file__).resolve().parents[2] / "frontend" / "public" / "brain-smart"
    if not Public.is_dir():
        pytest.skip("frontend not checked out")
    for Name in ("challenges.js", "draw.js", "worksheet-draw.js", "mathpath-logo.png"):
        assert (Public / Name).read_bytes() == (Pack / Name).read_bytes(), Name
