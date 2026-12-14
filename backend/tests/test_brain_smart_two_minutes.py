"""Every Brain Smart activity runs two minutes (the client, 14 Dec 2026)."""
from __future__ import annotations

import json
from datetime import timedelta

from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt, BrainSmartItem
from app.services.brain_smart import assignments, content, number_quest, play, timing
from tests.test_brain_smart_engine import NOW, _Approve, _Dps, _Submit, _SwitchOn, _World, db  # noqa: F401  (fixture)

PACK = {"duration_ms": 24450, "phases": [
    {"name": "ready", "start_ms": 0, "end_ms": 4300},
    {"name": "watch", "start_ms": 4300, "end_ms": 10000},
    {"name": "mask", "start_ms": 10000, "end_ms": 11100},
    {"name": "answer", "start_ms": 11100, "end_ms": 23100},
    {"name": "done", "start_ms": 23100, "end_ms": 24450},
], "response_window": {"start_ms": 11100, "end_ms": 23100}}


def _Spans(Data):
    return [(Phase["name"], Phase["start_ms"], Phase["end_ms"]) for Phase in Data["phases"]]


def test_all_the_extra_time_goes_to_answering():
    Long = timing.Lengthen(PACK)
    assert _Spans(Long) == [("ready", 0, 4300), ("watch", 4300, 10000), ("mask", 10000, 11100), ("answer", 11100, 118650), ("done", 118650, 120000)]
    assert Long["duration_ms"] == 120000 and Long["response_window"] == {"start_ms": 11100, "end_ms": 118650}
    assert PACK["phases"][3]["end_ms"] == 23100  # the original is untouched
    assert timing.Lengthen(Long) is None  # already two minutes: nothing to do
    assert timing.Lengthen({"duration_ms": 5000, "phases": [{"name": "watch", "start_ms": 0, "end_ms": 5000}]}) is None


def test_every_imported_activity_is_two_minutes_with_the_packs_watch(db):
    content.ensure_brain_smart_content(db)
    Items = db.query(BrainSmartItem).all()
    assert len(Items) == 2400
    for Item in Items:
        Data = json.loads(Item.public_json)
        assert Item.duration_ms == Data["duration_ms"] == Data["phases"][-1]["end_ms"] == 120000
        Answer = next(Phase for Phase in Data["phases"] if Phase["name"] == "answer")
        assert (Item.window_start_ms, Item.window_end_ms) == (Answer["start_ms"], Answer["end_ms"]) == (Data["response_window"]["start_ms"], Data["response_window"]["end_ms"])
        assert Data["phases"][-1]["name"] == "done" and Data["phases"][-1]["end_ms"] - Data["phases"][-1]["start_ms"] < 2000
    # Watching is exactly as the pack has it.
    Pack = json.loads((content.ASSETS / "v2" / "public" / "PL-2.json").read_text())["lessons"][0]["challenges"][0]
    Item = next(Row for Row in Items if Row.challenge_id == Pack["id"])
    Watch = lambda Data: [Span for Span in _Spans(Data) if Span[0] != "answer" and Span[0] != "done"]  # noqa: E731
    assert Watch(json.loads(Item.public_json)) == Watch(Pack["data"])


def _Shorten(Row, Public):
    """Put a row back to the pack's length, as items and activities made
    before 14 Dec 2026 are on the live database."""
    Row.public_json = json.dumps(Public)
    Row.duration_ms = Public["duration_ms"]
    Row.window_start_ms = Public["response_window"]["start_ms"]
    Row.window_end_ms = Public["response_window"]["end_ms"]


def _AsLiveToday(db, monkeypatch):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"], extra_watch_ms=2000, extra_answer_ms=4000)
    Done, Open, Fresh = (_Dps(db, W, "PM-L2", 9, Number) for Number in (1, 2, 3))
    Clock = {"At": NOW + timedelta(days=1)}
    monkeypatch.setattr(play, "Now", lambda: Clock["At"])
    for Dps_ in (Done, Open, Fresh):
        _Submit(db, W["asha"], Dps_, NOW)
    Rows = [assignments.AssignmentForDps(db, W["asha"], Dps_.id) for Dps_ in (Done, Open, Fresh)]
    for Row in Rows:
        assert Row.duration_ms == 120000 + 6000  # two minutes plus the centre's extra seconds
    # One was played and marked; one has a round open right now.
    Played = play.Start(db, W["asha"], Rows[0].id)
    Clock["At"] += timedelta(minutes=5)
    play.Finish(db, W["asha"], Played["attemptId"], {})
    OldDeadline = db.get(BrainSmartAttempt, Played["attemptId"]).deadline_at
    Running = play.Start(db, W["asha"], Rows[1].id)

    # As live is today: every item and activity at the pack's length.
    for Item in db.query(BrainSmartItem).all():
        Public = json.loads(Item.public_json)
        Pack = json.loads(json.dumps(Public))
        Answer = next(Phase for Phase in Pack["phases"] if Phase["name"] == "answer")
        Cut = Public["duration_ms"] - 24450
        Answer["end_ms"] -= Cut
        Pack["phases"][-1]["start_ms"] -= Cut
        Pack["phases"][-1]["end_ms"] -= Cut
        Pack["duration_ms"] = 24450
        Pack["response_window"] = {"start_ms": Answer["start_ms"], "end_ms": Answer["end_ms"]}
        _Shorten(Item, Pack)
    for Row in Rows:
        _Shorten(Row, assignments.ApplyExtraTime(json.loads(db.get(BrainSmartItem, Row.item_id).public_json), 2000, 4000))
    db.commit()
    assert Rows[0].duration_ms == 30450
    return W, Rows, Clock, Played, Running, OldDeadline


def test_items_and_activities_made_before_are_lengthened_once(db, monkeypatch):
    W, Rows, Clock, Played, Running, OldDeadline = _AsLiveToday(db, monkeypatch)
    Done_ = timing.ensure_two_minute_rounds(db, At=Clock["At"])
    assert Done_["items"] == 2400 and Done_["assignments"] == 2 and Done_["skipped"] == 1
    assert timing.ensure_two_minute_rounds(db, At=Clock["At"]) == {"items": 0, "assignments": 0, "skipped": 1}
    assert {Item.duration_ms for Item in db.query(BrainSmartItem).all()} == {120000}
    db.refresh(Rows[0])
    assert Rows[0].duration_ms == 126000 and Rows[0].window_end_ms == json.loads(Rows[0].public_json)["response_window"]["end_ms"]
    # The round already played keeps its deadline and its result.
    Marked = db.get(BrainSmartAttempt, Played["attemptId"])
    assert Marked.deadline_at == OldDeadline and Marked.status == "MARKED"
    # The open round keeps its own timings; the next Start gets two minutes.
    assert db.get(BrainSmartAssignment, Rows[1].id).duration_ms == 30450
    Clock["At"] += timedelta(seconds=5)
    Again = play.Start(db, W["asha"], Rows[1].id)
    Row = db.get(BrainSmartAssignment, Rows[1].id)
    assert Again["attemptId"] != Running["attemptId"] and Row.duration_ms == 126000
    assert Again["challenge"]["duration_ms"] == 126000
    Attempt = db.get(BrainSmartAttempt, Again["attemptId"])
    assert (Attempt.deadline_at - Attempt.started_at) == timedelta(milliseconds=Row.window_end_ms)
    assert timing.ensure_two_minute_rounds(db, At=Clock["At"]) == {"items": 0, "assignments": 0, "skipped": 0}


def test_a_round_left_open_long_ago_holds_nothing_back(db, monkeypatch):
    W, Rows, Clock, Played, Running, OldDeadline = _AsLiveToday(db, monkeypatch)
    Done_ = timing.ensure_two_minute_rounds(db, At=Clock["At"] + timedelta(hours=1))
    assert (Done_["assignments"], Done_["skipped"]) == (3, 0)
    assert {Row.duration_ms for Row in db.query(BrainSmartAssignment).all()} == {126000}
    # The old round is still settled by its own deadline.
    Clock["At"] += timedelta(hours=1)
    Again = play.Start(db, W["asha"], Rows[1].id)
    assert Again["attemptId"] != Running["attemptId"] and Again["challenge"]["duration_ms"] == 126000


def test_number_quest_is_two_minutes():
    Board = number_quest.Board("x")
    assert Board["huntMs"] == 120000
    assert "two full minutes" in number_quest.Spec()["instruction"]
