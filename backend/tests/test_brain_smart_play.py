"""Brain Smart, Phase 2: playing a round (2026-12-11)."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest
from fastapi import HTTPException

from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt
from app.services.brain_smart import play
from tests.test_brain_smart_engine import NOW, _Approve, _Dps, _Submit, _SwitchOn, _World, db  # noqa: F401  (fixture)

KEY_WORDS = ('"key"', "feedback", '"correct"')


class Clock:
    def __init__(self, monkeypatch):
        self.At = NOW + timedelta(days=1)
        monkeypatch.setattr(play, "Now", lambda: self.At)

    def To(self, Attempt, Offset_ms):
        """Move to a moment relative to the round's start."""
        self.At = play._Aware(Attempt.started_at) + timedelta(milliseconds=Offset_ms)


@pytest.fixture()
def world(db, monkeypatch):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])
    W["clock"] = Clock(monkeypatch)
    W["dps"] = _Dps(db, W, "PM-L2", 7, 2)
    _Submit(db, W["asha"], W["dps"], NOW)
    W["card"] = play.CardForDps(db, W["asha"], W["dps"].id)
    W["assignment"] = db.get(BrainSmartAssignment, W["card"]["assignmentId"])
    W["key"] = json.loads(W["assignment"].key_json)["fields"]
    return W


def _Code(Call):
    with pytest.raises(HTTPException) as Error:
        Call()
    return Error.value.detail["code"]


def _Wrong(Key):
    Out = {}
    for Name, Value in Key.items():
        Out[Name] = list(reversed(Value)) if isinstance(Value, list) else (Value + 1 if isinstance(Value, int) else ("A" if Value != "A" else "B"))
    return Out


def test_card_and_lesson_list(db, world):
    Card = world["card"]
    assert Card["available"] and Card["status"] == "READY" and Card["sheet"] == 2
    assert Card["title"] and Card["skill"] and Card["durationSeconds"] == 120  # every activity runs two minutes
    Lessons = play.LessonRounds(db, world["asha"])
    assert len(Lessons) == 1
    Lesson = Lessons[0]
    assert [(R["sheet"], R["status"]) for R in Lesson["rounds"]] == [(1, "LOCKED"), (2, "READY"), (3, "LOCKED"), (4, "LOCKED"), (5, "LOCKED")]
    assert (Lesson["available"], Lesson["done"], Lesson["star"]) == (5, 0, False)
    # No DPS submitted: no card.
    assert play.CardForDps(db, world["asha"], _Dps(db, world, "PM-L2", 7, 3).id) == {"available": False}
    # Nothing in any student payload reveals an answer.
    Text = json.dumps([Card, Lessons, play.ActivityPayload(db, world["asha"], Card["assignmentId"])])
    assert not any(Word in Text for Word in KEY_WORDS)


def test_a_scored_round_start_to_result(db, world):
    W = world
    Round = play.Start(db, W["asha"], W["assignment"].id)
    assert not any(Word in json.dumps(Round) for Word in KEY_WORDS)
    assert Round["challenge"]["level"] == "PM-L2"  # the student's level on screen, not the band
    Attempt = db.get(BrainSmartAttempt, Round["attemptId"])
    assert play._Aware(Attempt.started_at) == W["clock"].At + timedelta(milliseconds=play.LEAD_MS)
    # Before the answer phase: refused.
    W["clock"].To(Attempt, 1000)
    assert _Code(lambda: play.SaveResponses(db, W["asha"], Attempt.id, W["key"])) == "BRAIN_SMART_NOT_ANSWER_TIME"
    # In the answer phase: saved, then submitted.
    W["clock"].To(Attempt, W["assignment"].window_start_ms + 500)
    assert play.SaveResponses(db, W["asha"], Attempt.id, _Wrong(W["key"]))["saved"] is True
    Result = play.Finish(db, W["asha"], Attempt.id, W["key"])
    assert Result["points"] == W["assignment"].max_points and Result["finishReason"] == "SUBMITTED"
    assert Result["feedback"] and all(Field["right"] for Field in Result["fields"])
    assert [Field["correct"] for Field in Result["fields"]] == list(W["key"].values())
    # Done: the scored try cannot be started again, the card says so.
    assert _Code(lambda: play.Start(db, W["asha"], W["assignment"].id)) == "BRAIN_SMART_ALREADY_DONE"
    Card = play.CardForDps(db, W["asha"], W["dps"].id)
    assert (Card["status"], Card["points"]) == ("DONE", W["assignment"].max_points)
    # Finishing again changes nothing.
    assert play.Finish(db, W["asha"], Attempt.id, _Wrong(W["key"]))["points"] == W["assignment"].max_points


def test_time_up_marks_the_last_saved_answers(db, world):
    W = world
    Attempt = db.get(BrainSmartAttempt, play.Start(db, W["asha"], W["assignment"].id)["attemptId"])
    W["clock"].To(Attempt, W["assignment"].window_start_ms + 100)
    play.SaveResponses(db, W["asha"], Attempt.id, W["key"])
    # Answers sent after the deadline (plus grace) are ignored.
    W["clock"].To(Attempt, W["assignment"].window_end_ms + play.GRACE_MS + 50)
    assert play.SaveResponses(db, W["asha"], Attempt.id, _Wrong(W["key"]))["saved"] is False
    Result = play.Finish(db, W["asha"], Attempt.id, _Wrong(W["key"]))
    assert Result["points"] == W["assignment"].max_points and Result["finishReason"] == "TIME_UP"


def test_closing_the_page_after_answering_is_marked_by_itself(db, world):
    W = world
    Attempt = db.get(BrainSmartAttempt, play.Start(db, W["asha"], W["assignment"].id)["attemptId"])
    W["clock"].To(Attempt, W["assignment"].window_start_ms + 100)
    play.SaveResponses(db, W["asha"], Attempt.id, W["key"])
    W["clock"].To(Attempt, W["assignment"].window_end_ms + 60_000)
    Card = play.CardForDps(db, W["asha"], W["dps"].id)
    assert (Card["status"], Card["points"]) == ("DONE", W["assignment"].max_points)


def test_one_automatic_restart_then_marked_as_it_stands(db, world):
    W = world
    First = play.Start(db, W["asha"], W["assignment"].id)
    # The page is reloaded mid-round: a fresh restart, the first kept.
    W["clock"].At += timedelta(seconds=5)
    Second = play.Start(db, W["asha"], W["assignment"].id)
    assert Second["attemptId"] != First["attemptId"] and Second["restarted"] is True
    assert db.get(BrainSmartAttempt, First["attemptId"]).status == "INTERRUPTED"
    # Interrupted again: marked as it stands, no more tries.
    W["clock"].At += timedelta(seconds=5)
    assert _Code(lambda: play.Start(db, W["asha"], W["assignment"].id)) == "BRAIN_SMART_ALREADY_DONE"
    Marked = db.get(BrainSmartAttempt, Second["attemptId"])
    assert (Marked.status, Marked.finish_reason, Marked.points) == ("MARKED", "INTERRUPTED", 0)
    assert play.CardForDps(db, W["asha"], W["dps"].id)["status"] == "DONE"


def test_abandoned_before_answering_offers_the_restart(db, world):
    W = world
    Attempt = db.get(BrainSmartAttempt, play.Start(db, W["asha"], W["assignment"].id)["attemptId"])
    W["clock"].To(Attempt, W["assignment"].window_end_ms + 60_000)
    Card = play.CardForDps(db, W["asha"], W["dps"].id)
    assert (Card["status"], Card["restartAvailable"]) == ("INTERRUPTED", True)
    play.Start(db, W["asha"], W["assignment"].id)
    assert play.CardForDps(db, W["asha"], W["dps"].id)["status"] == "IN_PROGRESS"


def test_practice_only_after_the_scored_round_and_never_counted(db, world):
    W = world
    assert _Code(lambda: play.Start(db, W["asha"], W["assignment"].id, "PRACTICE")) == "BRAIN_SMART_PLAY_FIRST"
    Scored = db.get(BrainSmartAttempt, play.Start(db, W["asha"], W["assignment"].id)["attemptId"])
    W["clock"].To(Scored, W["assignment"].window_start_ms + 100)
    play.Finish(db, W["asha"], Scored.id, _Wrong(W["key"]))
    Practice = db.get(BrainSmartAttempt, play.Start(db, W["asha"], W["assignment"].id, "PRACTICE")["attemptId"])
    W["clock"].To(Practice, W["assignment"].window_start_ms + 100)
    assert play.Finish(db, W["asha"], Practice.id, W["key"])["points"] == W["assignment"].max_points
    Card = play.CardForDps(db, W["asha"], W["dps"].id)
    assert (Card["points"], Card["practiceCount"]) == (0, 1)  # the first scored try counts
    assert play.LessonRounds(db, W["asha"])[0]["points"] == 0


def test_paused_level_keeps_results_but_no_new_scored_round(db, world):
    W = world
    from app.models.brain_smart import BrainSmartSetting

    db.query(BrainSmartSetting).update({"enabled": False})
    db.commit()
    assert play.CardForDps(db, W["asha"], W["dps"].id)["status"] == "PAUSED"
    assert _Code(lambda: play.Start(db, W["asha"], W["assignment"].id)) == "BRAIN_SMART_PAUSED"
    # Locked rounds of a paused level are not offered.
    assert [R["status"] for R in play.LessonRounds(db, W["asha"])[0]["rounds"]] == ["PAUSED"]


def test_another_students_activity_is_not_found(db, world):
    W = world
    assert _Code(lambda: play.ActivityPayload(db, W["ravi"], W["assignment"].id)) == "BRAIN_SMART_NOT_FOUND"
    Round = play.Start(db, W["asha"], W["assignment"].id)
    assert _Code(lambda: play.Result(db, W["ravi"], Round["attemptId"])) == "BRAIN_SMART_NOT_FOUND"
    assert _Code(lambda: play.Result(db, W["asha"], Round["attemptId"])) == "BRAIN_SMART_NOT_MARKED"


def test_star_when_every_round_of_the_lesson_is_done(db, world):
    W = world
    for Number in (1, 3, 4, 5):
        _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, Number), NOW)
    for Lesson in play.LessonRounds(db, W["asha"]):
        for Round in Lesson["rounds"]:
            Attempt = db.get(BrainSmartAttempt, play.Start(db, W["asha"], Round["assignmentId"])["attemptId"])
            Assignment = db.get(BrainSmartAssignment, Round["assignmentId"])
            W["clock"].To(Attempt, Assignment.window_start_ms + 100)
            play.Finish(db, W["asha"], Attempt.id, json.loads(Assignment.key_json)["fields"])
    Lesson = play.LessonRounds(db, W["asha"])[0]
    assert (Lesson["done"], Lesson["available"], Lesson["star"]) == (5, 5, True)
    assert Lesson["points"] == Lesson["maxPoints"] >= 5
