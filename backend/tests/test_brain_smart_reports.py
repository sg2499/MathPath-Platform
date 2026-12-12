"""Brain Smart, Phase 5: reports (2026-12-11)."""
from __future__ import annotations

import json
from datetime import timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.models import Teacher, User
from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt
from app.services.brain_smart import assignments, play, reports
from app.services.report_export_service import BuildParentProgressPdfBytes
from tests.test_brain_smart_engine import NOW, _Approve, _Dps, _Submit, _SwitchOn, _World, db  # noqa: F401  (fixture)
from tests.test_brain_smart_play import Clock, _Code, _Wrong


@pytest.fixture()
def world(db, monkeypatch):
    W = _World(db)
    _Approve(db, "PL-2")
    W["clock"] = Clock(monkeypatch)
    for Number in (1, 2, 3):
        _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 7, Number), NOW)
    _Submit(db, W["ravi"], _Dps(db, W, "PM-L2", 8, 1), NOW)
    TeacherUser = User(full_name="Meera Sen", email="meera@t.local", password_hash="x", role="TEACHER")
    db.add(TeacherUser)
    db.flush()
    W["teacher"] = Teacher(user_id=TeacherUser.id, teacher_code="T-1")
    db.add(W["teacher"])
    db.flush()
    W["asha"].teacher_id = W["teacher"].id
    db.commit()
    return W


def _Play(db, W, Assignment, Right=True):
    Round = play.Start(db, W["asha"] if Assignment.student_id == W["asha"].id else W["ravi"], Assignment.id)
    Attempt = db.get(BrainSmartAttempt, Round["attemptId"])
    W["clock"].To(Attempt, Assignment.window_start_ms + 200)
    Key = json.loads(Assignment.key_json)["fields"]
    play.Finish(db, W["asha"] if Assignment.student_id == W["asha"].id else W["ravi"], Attempt.id, Key if Right else _Wrong(Key))


def test_bulk_unlock_makes_only_whats_missing_where_on(db, world):
    W = world
    assert assignments.EnsureForStudents(db, [W["asha"], W["ravi"]]) == 0  # off everywhere
    _SwitchOn(db, W["pm2"])
    _SwitchOn(db, W["pm2"], W["other"], On=False)  # Ravi's centre is off
    assert assignments.EnsureForStudents(db, [W["asha"], W["ravi"]]) == 3
    assert assignments.EnsureForStudents(db, [W["asha"], W["ravi"]]) == 0
    assert db.query(BrainSmartAssignment).filter_by(student_id=W["ravi"].id).count() == 0
    # The same frozen rows the student's own page uses.
    assert len(assignments.EnsureAssignments(db, W["asha"])) == 3


def test_report_filters_totals_and_status(db, world):
    W = world
    _SwitchOn(db, W["pm2"])
    Data = reports.Report(db)
    assert (Data["totals"]["students"], Data["totals"]["rounds"], Data["totals"]["done"]) == (2, 4, 0)
    Rows = {(Row["studentCode"], Row["lessonNumber"], Row["dpsNumber"]): Row for Row in Data["rounds"]}
    A1 = db.get(BrainSmartAssignment, Rows[("MP-ST-0201", 7, 1)]["assignmentId"])
    A2 = db.get(BrainSmartAssignment, Rows[("MP-ST-0201", 7, 2)]["assignmentId"])
    _Play(db, W, A1, Right=True)
    _Play(db, W, A2, Right=False)
    Data = reports.Report(db)
    assert (Data["totals"]["done"], Data["totals"]["points"], Data["totals"]["maxPoints"]) == (2, 1.0, 2)
    Asha = next(Row for Row in Data["students"] if Row["studentCode"] == "MP-ST-0201")
    assert (Asha["rounds"], Asha["done"], Asha["points"], Asha["teacher"], Asha["centre"]) == (3, 2, 1.0, "Meera Sen", "Rajarhat")
    Row = next(Row for Row in Data["rounds"] if Row["assignmentId"] == A1.id)
    assert (Row["status"], Row["points"], Row["version"], Row["band"]) == ("DONE", 1.0, "v2", "PL-2") and Row["challengeId"]
    assert '"correct"' not in json.dumps(Data)
    assert reports.Report(db, Status="DONE")["totals"]["rounds"] == 2
    assert reports.Report(db, Status="NOT_PLAYED")["totals"]["rounds"] == 2
    assert reports.Report(db, Status="STOPPED_EARLY")["totals"]["rounds"] == 0
    assert reports.Report(db, CentreId=W["other"].id)["totals"]["students"] == 1
    assert reports.Report(db, TeacherId=W["teacher"].id)["totals"]["rounds"] == 3
    assert reports.Report(db, Search="ravi")["totals"]["rounds"] == 1
    assert reports.Report(db, Lesson=8)["totals"]["rounds"] == 1
    assert reports.Report(db, Band="PL-3")["totals"]["rounds"] == 0
    assert reports.Report(db, LevelId=W["pm2"].id)["totals"]["rounds"] == 4
    Day = reports._India(db.query(BrainSmartAttempt).first().finished_at).date().isoformat()
    assert reports.Report(db, Start=Day, End=Day)["totals"]["rounds"] == 2
    Later = (reports._India(db.query(BrainSmartAttempt).first().finished_at) + timedelta(days=1)).date().isoformat()
    assert reports.Report(db, Start=Later)["totals"]["rounds"] == 0
    assert _Code(lambda: reports.Report(db, Status="nope")) == "BRAIN_SMART_REPORT_STATUS"
    assert reports.Report(db, Limit=1)["truncated"] is True


def test_demo_students_stay_out(db, world):
    W = world
    _SwitchOn(db, W["pm2"])
    W["ravi"].is_demo = True
    db.commit()
    assert {Row["studentCode"] for Row in reports.Report(db)["students"]} == {"MP-ST-0201"}


def test_excel_has_students_and_rounds_with_activity_id_and_version(db, world):
    W = world
    _SwitchOn(db, W["pm2"])
    Data = reports.Report(db, Limit=reports.EXCEL_LIMIT)
    _Play(db, W, db.get(BrainSmartAssignment, Data["rounds"][0]["assignmentId"]))
    Book = load_workbook(BytesIO(reports.BuildWorkbook(reports.Report(db, Limit=reports.EXCEL_LIMIT))))
    assert Book.sheetnames == ["Students", "Rounds"]
    Rounds = list(Book["Rounds"].iter_rows(values_only=True))
    Header = Rounds[0]
    assert "Activity ID" in Header and "Version" in Header and len(Rounds) == 5
    Done = next(Row for Row in Rounds[1:] if Row[Header.index("Status")] == "Done")
    assert Done[Header.index("Version")] == "v2" and Done[Header.index("First Score")] == 1


def test_parent_summary_only_when_there_is_something(db, world):
    W = world
    assert reports.ParentSummary(db, W["asha"].id, "PM-L2") is None  # off: nothing unlocked
    _SwitchOn(db, W["pm2"])
    Summary = reports.ParentSummary(db, W["asha"].id, "PM-L2")
    assert (Summary["available"], Summary["done"], Summary["maxPoints"], Summary["skills"]) == (3, 0, 0, [])
    _Play(db, W, db.query(BrainSmartAssignment).filter_by(student_id=W["asha"].id, dps_number=1).one())
    Summary = reports.ParentSummary(db, W["asha"].id, "PM-L2")
    assert (Summary["done"], Summary["points"], Summary["maxPoints"], len(Summary["skills"])) == (1, 1.0, 1, 1)
    assert reports.ParentSummary(db, W["asha"].id, "MM-L1") is None
    # The PDF draws with and without the strip.
    Base = {"student": {"name": "Asha", "code": "MP-ST-0201"}, "report": {"reportLevelCode": "PM-L2"}, "performance": {}, "summary": {}, "movements": [], "levels": [], "journey": {}}
    assert BuildParentProgressPdfBytes("x", Base)[:4] == b"%PDF"
    assert BuildParentProgressPdfBytes("x", {**Base, "brainSmart": Summary})[:4] == b"%PDF"
