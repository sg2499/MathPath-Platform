"""Brain Smart, Phase 4: teachers (2026-12-11)."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest
from fastapi import HTTPException

from app.api.routes_brain_smart import _OwnAssignmentStudent, _OwnStudent
from app.models import Teacher, User
from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt, BrainSmartAudit
from app.services.brain_smart import play, teaching
from tests.test_brain_smart_engine import NOW, _Approve, _Dps, _Submit, _SwitchOn, _World, db  # noqa: F401  (fixture)
from tests.test_brain_smart_play import Clock, _Code, _Wrong


@pytest.fixture()
def world(db, monkeypatch):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])
    W["clock"] = Clock(monkeypatch)
    W["d2"] = _Dps(db, W, "PM-L2", 7, 2)
    W["d3"] = _Dps(db, W, "PM-L2", 7, 3)
    _Submit(db, W["asha"], W["d2"], NOW)
    _Submit(db, W["asha"], W["d3"], NOW)
    TeacherUser = User(full_name="Meera Sen", email="meera@t.local", password_hash="x", role="TEACHER")
    OtherUser = User(full_name="Other Teacher", email="other@t.local", password_hash="x", role="TEACHER")
    db.add_all([TeacherUser, OtherUser])
    db.flush()
    W["teacher"] = Teacher(user_id=TeacherUser.id, teacher_code="T-1")
    W["other_teacher"] = Teacher(user_id=OtherUser.id, teacher_code="T-2")
    db.add_all([W["teacher"], W["other_teacher"]])
    db.flush()
    W["asha"].teacher_id = W["teacher"].id
    W["ravi"].teacher_id = W["other_teacher"].id
    db.commit()
    W["teacher_user"] = TeacherUser
    return W


def _Play(db, W, DpsItem, Right=True, Submit=True):
    """Play the scored round of a DPS; returns its assignment."""
    Card = play.CardForDps(db, W["asha"], DpsItem.id)
    Assignment = db.get(BrainSmartAssignment, Card["assignmentId"])
    Key = json.loads(Assignment.key_json)["fields"]
    Round = play.Start(db, W["asha"], Assignment.id)
    Attempt = db.get(BrainSmartAttempt, Round["attemptId"])
    W["clock"].To(Attempt, Assignment.window_start_ms + 200)
    if Submit:
        play.Finish(db, W["asha"], Attempt.id, Key if Right else _Wrong(Key))
    return Assignment


def test_list_counts_unlocked_done_points_and_stars(db, world):
    W = world
    _Play(db, W, W["d2"])
    Rows = teaching.StudentList(db, [W["asha"], W["ravi"]])
    Asha, Ravi = Rows
    assert (Asha["unlocked"], Asha["done"], Asha["points"], Asha["maxPoints"], Asha["stars"]) == (2, 1, 1.0, 1, 0)
    assert Asha["enabled"] and Asha["levelCode"] == "PM-L2" and Asha["name"] == "Asha" and Asha["lastPlayedAt"]
    assert (Ravi["unlocked"], Ravi["done"], Ravi["lastPlayedAt"]) == (0, 0, None)
    # Nothing in the teacher list reveals an answer.
    assert '"correct"' not in json.dumps(Rows)


def test_detail_shows_every_dps_and_the_round_answers(db, world):
    W = world
    Assignment = _Play(db, W, W["d2"], Right=False)
    Detail = teaching.StudentDetail(db, W["asha"])
    assert Detail["student"]["studentCode"] == "MP-ST-0201"
    Rounds = Detail["lessons"][0]["rounds"]
    assert [(R["sheet"], R["status"]) for R in Rounds] == [(1, "LOCKED"), (2, "DONE"), (3, "READY"), (4, "LOCKED"), (5, "LOCKED")]
    Two = Rounds[1]
    assert (Two["points"], Two["finishReason"], Two["resets"], Two["canReset"], Two["needsLook"]) == (0, "SUBMITTED", 0, True, False)
    assert Rounds[2]["canReset"] is False
    Round = teaching.RoundDetail(db, W["asha"], Assignment.id)
    assert Round["counted"]["points"] == 0 and Round["counted"]["feedback"]
    assert all(not Field["right"] and Field["correct"] is not None for Field in Round["counted"]["fields"])
    assert "challenge" not in Round["counted"]
    assert (Round["version"], Round["band"], Round["dpsNumber"]) == ("v1", "PL-2", 2)
    assert [A["kind"] for A in Round["attempts"]] == ["SCORED"]


def test_reset_voids_keeps_audits_and_links_the_new_try(db, world):
    W = world
    Assignment = _Play(db, W, W["d2"], Right=False)
    Old = db.query(BrainSmartAttempt).filter_by(assignment_id=Assignment.id, kind="SCORED").one()
    # Practice after the counted round; it stays.
    Practice = play.Start(db, W["asha"], Assignment.id, "PRACTICE")
    W["clock"].To(db.get(BrainSmartAttempt, Practice["attemptId"]), Assignment.window_start_ms + 200)
    play.Finish(db, W["asha"], Practice["attemptId"], {})
    assert _Code(lambda: teaching.Reset(db, W["teacher_user"], W["asha"], Assignment.id, "no")) == "BRAIN_SMART_RESET_REASON"
    Round = teaching.Reset(db, W["teacher_user"], W["asha"], Assignment.id, "  Phone   rang mid-round ")
    db.refresh(Old)
    assert (Old.status, Old.void_reason, Old.points) == ("VOID", "Reset: Phone rang mid-round", 0)
    assert Round["status"] == "READY" and Round["counted"] is None and not Round["canReset"]
    assert Round["resets"] == [{"at": Round["resets"][0]["at"], "by": "Meera Sen", "reason": "Phone rang mid-round"}]
    db.refresh(Assignment)
    assert (Assignment.tries_granted, Assignment.auto_restart_used) == (2, False)
    Audit = db.query(BrainSmartAudit).filter_by(action="RESET").one()
    assert Audit.attempt_id == Old.id and json.loads(Audit.before_json)["points"] == 0
    # The student is told, practice waits for the new scored try, the
    # practice record stays.
    Activity = play.ActivityPayload(db, W["asha"], Assignment.id)
    assert Activity["status"] == "READY" and Activity["resetByTeacher"] and len(Activity["practice"]) == 1
    assert _Code(lambda: play.Start(db, W["asha"], Assignment.id, "PRACTICE")) == "BRAIN_SMART_PLAY_FIRST"
    W["clock"].At += timedelta(minutes=5)
    New = play.Start(db, W["asha"], Assignment.id)
    assert db.get(BrainSmartAttempt, New["attemptId"]).replaces_attempt_id == Old.id
    W["clock"].To(db.get(BrainSmartAttempt, New["attemptId"]), Assignment.window_start_ms + 200)
    Result = play.Finish(db, W["asha"], New["attemptId"], json.loads(Assignment.key_json)["fields"])
    assert Result["points"] == 1 and play.ActivityPayload(db, W["asha"], Assignment.id)["resetByTeacher"] is False
    Detail = teaching.StudentDetail(db, W["asha"])
    assert Detail["lessons"][0]["rounds"][1]["resets"] == 1 and Detail["lessons"][0]["rounds"][1]["points"] == 1


def test_reset_needs_a_played_round_and_clears_an_interrupted_one(db, world):
    W = world
    Card = play.CardForDps(db, W["asha"], W["d3"].id)
    assert _Code(lambda: teaching.Reset(db, W["teacher_user"], W["asha"], Card["assignmentId"], "Wrong child played")) == "BRAIN_SMART_NOTHING_TO_RESET"
    # Interrupted twice: marked as it stood, flagged for the teacher.
    First = play.Start(db, W["asha"], Card["assignmentId"])
    W["clock"].At += timedelta(seconds=5)
    play.Start(db, W["asha"], Card["assignmentId"])
    W["clock"].At += timedelta(seconds=5)
    assert _Code(lambda: play.Start(db, W["asha"], Card["assignmentId"])) == "BRAIN_SMART_ALREADY_DONE"
    Rows = teaching.StudentList(db, [W["asha"]])
    assert Rows[0]["needsLook"] == 1
    assert teaching.StudentDetail(db, W["asha"])["lessons"][0]["rounds"][2]["needsLook"] is True
    teaching.Reset(db, W["teacher_user"], W["asha"], Card["assignmentId"], "The tablet kept freezing")
    assert db.get(BrainSmartAttempt, First["attemptId"]).status == "VOID"
    assert play.ActivityPayload(db, W["asha"], Card["assignmentId"])["status"] == "READY"
    assert teaching.StudentList(db, [W["asha"]])[0]["needsLook"] == 0


def test_a_teacher_only_reaches_their_own_students(db, world):
    W = world
    Assignment = _Play(db, W, W["d2"])
    assert _OwnStudent(db, W["teacher"], W["asha"].id).id == W["asha"].id
    assert _OwnAssignmentStudent(db, W["teacher"], Assignment.id).id == W["asha"].id
    with pytest.raises(HTTPException) as Error:
        _OwnAssignmentStudent(db, W["other_teacher"], Assignment.id)
    assert Error.value.status_code == 404
    with pytest.raises(HTTPException):
        _OwnStudent(db, W["teacher"], W["ravi"].id)
