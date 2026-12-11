"""Brain Smart, Phase 7: hardening (2026-12-11).

Who may call what, double Start, query counts on the busy pages, answer
keys never reaching a student before marking, and big inputs.
"""
from __future__ import annotations

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.database import get_db
from app.dependencies import get_current_user
from app.main import app
from app.models import Student, Teacher, User
from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt
from app.services.brain_smart import number_quest, play, teaching
from tests.test_brain_smart_engine import NOW, _Approve, _Dps, _Submit, _SwitchOn, _World, db  # noqa: F401  (fixture)
from tests.test_brain_smart_play import Clock, _Code


@pytest.fixture()
def world(db, monkeypatch):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])
    W["clock"] = Clock(monkeypatch)
    for Lesson_ in (7, 8, 9):
        for Number in range(1, 6):
            _Submit(db, W["asha"], _Dps(db, W, "PM-L2", Lesson_, Number), NOW)
    _Submit(db, W["ravi"], _Dps(db, W, "PM-L2", 7, 1), NOW)
    Users = {}
    for Role, Name in [("TEACHER", "Meera"), ("ADMIN", "Admin")]:
        Users[Role] = User(full_name=Name, email=f"{Name}@t.local", password_hash="x", role=Role)
        db.add(Users[Role])
    db.flush()
    W["teacher"] = Teacher(user_id=Users["TEACHER"].id, teacher_code="T-1")
    db.add(W["teacher"])
    db.flush()
    W["asha"].teacher_id = W["teacher"].id
    db.commit()
    W["users"] = Users
    W["asha_user"] = db.get(User, W["asha"].user_id)
    W["ravi_user"] = db.get(User, W["ravi"].user_id)
    return W


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield app
    app.dependency_overrides.clear()


def _As(App, UserItem):
    App.dependency_overrides[get_current_user] = lambda: UserItem
    return TestClient(App)


def test_each_role_reaches_only_its_own_routes(db, world, client):
    W = world
    Asha = play.LessonRounds(db, W["asha"])[0]["rounds"][0]["assignmentId"]
    Ravi = play.LessonRounds(db, W["ravi"])[0]["rounds"][0]["assignmentId"]
    Student = _As(client, W["asha_user"])
    assert Student.get("/api/student/brain-smart/lessons").status_code == 200
    assert Student.get(f"/api/student/brain-smart/activities/{Ravi}").status_code == 404  # another child's
    for Path in ("/api/teacher/brain-smart", "/api/admin/brain-smart", "/api/admin/brain-smart/report", "/api/staff/brain-smart/videos"):
        assert Student.get(Path).status_code == 403, Path
    Teacher_ = _As(client, W["users"]["TEACHER"])
    assert Teacher_.get("/api/teacher/brain-smart").status_code == 200
    assert Teacher_.get(f"/api/teacher/brain-smart/rounds/{Asha}").status_code == 200
    assert Teacher_.get(f"/api/teacher/brain-smart/rounds/{Ravi}").status_code == 404  # not their student
    assert Teacher_.get("/api/staff/brain-smart/videos").status_code == 200
    for Path in ("/api/admin/brain-smart", "/api/student/brain-smart/lessons"):
        assert Teacher_.get(Path).status_code == 403, Path
    Admin = _As(client, W["users"]["ADMIN"])
    for Path in ("/api/admin/brain-smart", "/api/admin/brain-smart/report", f"/api/admin/brain-smart/rounds/{Ravi}", "/api/staff/brain-smart/videos"):
        assert Admin.get(Path).status_code == 200, Path
    assert Admin.get("/api/teacher/brain-smart").status_code == 403
    # Number Quest: too many taps is refused before it reaches the check.
    Run = _As(client, W["asha_user"]).post("/api/student/brain-smart/number-quest/start").json()
    assert _As(client, W["asha_user"]).post(f"/api/student/brain-smart/number-quest/{Run['runId']}/finish", json={"taps": [{}] * 500}).status_code == 422


def test_a_second_start_before_the_round_begins_is_the_same_round(db, world):
    W = world
    Assignment = db.get(BrainSmartAssignment, play.LessonRounds(db, W["asha"])[0]["rounds"][0]["assignmentId"])
    One = play.Start(db, W["asha"], Assignment.id)
    Two = play.Start(db, W["asha"], Assignment.id)  # the same moment: still in the lead-in
    assert One["attemptId"] == Two["attemptId"] and not Two["restarted"]
    db.refresh(Assignment)
    assert Assignment.auto_restart_used is False
    # Once the round is running, Start again is the one automatic restart.
    W["clock"].At += timedelta(seconds=3)
    Three = play.Start(db, W["asha"], Assignment.id)
    assert Three["attemptId"] != One["attemptId"] and Three["restarted"]
    assert db.get(BrainSmartAttempt, One["attemptId"]).status == "INTERRUPTED"


def test_no_answer_reaches_a_student_before_marking(db, world):
    W = world
    Lessons = play.LessonRounds(db, W["asha"])
    Id = Lessons[0]["rounds"][0]["assignmentId"]
    Round = play.Start(db, W["asha"], Id)
    Key = json.loads(db.get(BrainSmartAssignment, Id).key_json)
    Text = json.dumps([Lessons, play.ActivityPayload(db, W["asha"], Id), Round, play.CardForDps(db, W["asha"], db.get(BrainSmartAssignment, Id).dps_id)])
    assert '"key"' not in Text and '"correct"' not in Text and '"feedback"' not in Text
    if Key.get("feedback"):
        assert Key["feedback"] not in Text
    assert _Code(lambda: play.Result(db, W["asha"], Round["attemptId"])) == "BRAIN_SMART_NOT_MARKED"


def _Counting(db):
    Engine = db.get_bind()
    Seen = {"n": 0}

    def Count(*_args, **_kwargs):
        Seen["n"] += 1

    event.listen(Engine, "before_cursor_execute", Count)
    return Seen, lambda: event.remove(Engine, "before_cursor_execute", Count)


def test_the_busy_pages_stay_a_few_queries(db, world):
    W = world
    Students = db.query(Student).all()
    teaching.StudentList(db, Students)  # make every activity first
    Seen, Stop = _Counting(db)
    try:
        Lessons = play.LessonRounds(db, W["asha"])
        assert len(Lessons) == 3 and Seen["n"] <= 10, Seen["n"]
        Seen["n"] = 0
        teaching.StudentList(db, Students)
        assert Seen["n"] <= 12, Seen["n"]
        Seen["n"] = 0
        teaching.StudentDetail(db, W["asha"])
        assert Seen["n"] <= 16, Seen["n"]
        Seen["n"] = 0
        number_quest.Overview(db, W["asha"])
        assert Seen["n"] <= 6, Seen["n"]
    finally:
        Stop()


def test_deleting_a_student_or_a_teacher_leaves_nothing_dangling(db, world):
    from app.models.brain_smart import BrainSmartAudit, BrainSmartBonusRun
    from app.services.brain_smart import cleanup

    W = world
    Id = play.LessonRounds(db, W["asha"])[0]["rounds"][0]["assignmentId"]
    Round = play.Start(db, W["asha"], Id)
    W["clock"].To(db.get(BrainSmartAttempt, Round["attemptId"]), db.get(BrainSmartAssignment, Id).window_start_ms + 200)
    play.Finish(db, W["asha"], Round["attemptId"], {})
    teaching.Reset(db, W["users"]["TEACHER"], W["asha"], Id, "Walk check reset")
    number_quest.Start(db, W["asha"])
    cleanup.ForgetUser(db, W["users"]["TEACHER"].id)
    assert db.query(BrainSmartAudit).one().actor_user_id is None
    cleanup.DeleteStudent(db, W["asha"].id)
    db.commit()
    assert db.query(BrainSmartAssignment).filter_by(student_id=W["asha"].id).count() == 0
    assert db.query(BrainSmartAttempt).filter_by(student_id=W["asha"].id).count() == 0
    assert db.query(BrainSmartBonusRun).count() == 0
    assert db.query(BrainSmartAudit).one().assignment_id is None


def test_a_round_set_aside_while_playing_says_why(db, world):
    from app.services.brain_smart import corrections

    W = world
    Rounds = play.LessonRounds(db, W["asha"])[0]["rounds"]
    One = play.Start(db, W["asha"], Rounds[0]["assignmentId"])
    W["clock"].At += timedelta(seconds=3)
    teaching.Reset(db, W["users"]["TEACHER"], W["asha"], Rounds[0]["assignmentId"], "Wrong child at the tablet")
    assert _Code(lambda: play.Finish(db, W["asha"], One["attemptId"], {})) == "BRAIN_SMART_ROUND_RESET"
    Two = play.Start(db, W["asha"], Rounds[1]["assignmentId"])
    corrections.Withdraw(db, W["users"]["ADMIN"], db.get(BrainSmartAssignment, Rounds[1]["assignmentId"]).item_id, "Withdrawn in a check")
    assert _Code(lambda: play.Finish(db, W["asha"], Two["attemptId"], {})) == "BRAIN_SMART_WITHDRAWN"
