"""Brain Smart, Phase 6: corrections, withdrawals, Number Quest, videos and
read-aloud (2026-12-11)."""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest

from app.models import Level, User
from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt, BrainSmartAudit, BrainSmartBonusRun, BrainSmartItem
from app.services.brain_smart import corrections, number_quest, play, reports, teaching, videos
from tests.test_brain_smart_engine import NOW, _Approve, _Dps, _Submit, _SwitchOn, _World, db  # noqa: F401  (fixture)
from tests.test_brain_smart_play import Clock, _Code, _Wrong


@pytest.fixture()
def world(db, monkeypatch):
    W = _World(db)
    _Approve(db, "PL-2")
    _SwitchOn(db, W["pm2"])
    W["clock"] = Clock(monkeypatch)
    monkeypatch.setattr(number_quest.play, "Now", lambda: W["clock"].At)
    W["admin"] = User(full_name="Admin One", email="admin@t.local", password_hash="x", role="ADMIN")
    db.add(W["admin"])
    db.commit()
    return W


def _Assignment(db, W, Student_, Lesson_, Number):
    DpsItem = _Dps(db, W, "PM-L2", Lesson_, Number)
    _Submit(db, Student_, DpsItem, NOW)
    Card = play.CardForDps(db, Student_, DpsItem.id)
    return db.get(BrainSmartAssignment, Card["assignmentId"])


def _Play(db, W, Student_, Assignment, Responses, Kind="SCORED"):
    Round = play.Start(db, Student_, Assignment.id, Kind)
    Attempt = db.get(BrainSmartAttempt, Round["attemptId"])
    W["clock"].To(Attempt, Assignment.window_start_ms + 200)
    play.Finish(db, Student_, Attempt.id, Responses)
    W["clock"].At += timedelta(minutes=2)
    return db.get(BrainSmartAttempt, Attempt.id)


# ---------------------------------------------------------------- corrections

def test_correcting_an_answer_remarks_everyone_and_is_recorded(db, world):
    W = world
    A = _Assignment(db, W, W["asha"], 7, 2)
    B = _Assignment(db, W, W["ravi"], 7, 2)
    assert A.item_id == B.item_id
    Key = json.loads(A.key_json)["fields"]
    Given = _Wrong(Key)
    Asha = _Play(db, W, W["asha"], A, Given)
    Ravi = _Play(db, W, W["ravi"], B, Key)
    Practice = _Play(db, W, W["asha"], A, Key, "PRACTICE")
    assert (Asha.points, Ravi.points, Practice.points) == (0, 1, 1)
    Impact = corrections.Impact(db, A.item_id)
    assert (Impact["students"], Impact["scored"], Impact["practice"]) == (2, 2, 1)
    assert _Code(lambda: corrections.Correct(db, W["admin"], A.item_id, Key, None, "Fix")) == "BRAIN_SMART_REASON"
    assert _Code(lambda: corrections.Correct(db, W["admin"], A.item_id, Key, None, "The key was right")) == "BRAIN_SMART_NO_CHANGE"
    # "Correct" the key to what Asha answered: she goes up, Ravi goes down.
    Result = corrections.Correct(db, W["admin"], A.item_id, Given, "A clearer explanation.", "The pack's key was wrong")
    assert Result == {"assignments": 2, "remarked": 3, "scoresChanged": 2, "scoresUp": 1, "scoresDown": 1}
    for Row in (Asha, Ravi, Practice):
        db.refresh(Row)
    assert (Asha.points, Ravi.points, Practice.points) == (1, 0, 0)
    db.refresh(A)
    assert json.loads(A.key_json)["feedback"] == "A clearer explanation."
    assert json.loads(db.get(BrainSmartItem, A.item_id).key_json)["fields"] == Given
    assert play.Result(db, W["asha"], Asha.id)["feedback"] == "A clearer explanation."
    Audit = db.query(BrainSmartAudit).filter_by(action="ITEM_CORRECTED").one()
    assert json.loads(Audit.before_json)["fields"] == Key and Audit.reason == "The pack's key was wrong"
    assert corrections.History(db, A.item_id)[0]["by"] == "Admin One"


def test_answers_are_checked_against_the_field():
    Number = {"id": "count", "type": "integer", "min": 0, "max": 9, "prompt": "How many?"}
    assert corrections.CheckAnswer(Number, "4") == 4
    Choice = {"id": "answer", "type": "single_choice", "options": [{"id": "A"}, {"id": "B"}]}
    assert corrections.CheckAnswer(Choice, "B") == "B"
    Order = {"id": "order", "type": "ordered_tokens", "length": 2, "tokens": [{"id": "x"}, {"id": "y"}]}
    assert corrections.CheckAnswer(Order, ["y", "x"]) == ["y", "x"]
    Text = {"id": "word", "type": "short_text"}
    assert corrections.CheckAnswer(Text, ["  Mount   Everest ", ""]) == ["Mount Everest"]
    for Field, Value in [(Number, 12), (Number, True), (Choice, "E"), (Order, ["x"]), (Order, ["x", "z"]), (Text, [])]:
        assert _Code(lambda: corrections.CheckAnswer(Field, Value)) == "BRAIN_SMART_ANSWER"


def test_withdrawing_takes_it_out_everywhere(db, world):
    W = world
    A = _Assignment(db, W, W["asha"], 7, 2)
    Key = json.loads(A.key_json)["fields"]
    _Play(db, W, W["asha"], A, Key)
    B = _Assignment(db, W, W["ravi"], 7, 2)
    Open = play.Start(db, W["ravi"], B.id)
    assert reports.ParentSummary(db, W["asha"].id, "PM-L2")["done"] == 1
    Result = corrections.Withdraw(db, W["admin"], A.item_id, "The picture gives the answer away")
    assert Result == {"withdrawn": 2, "students": 2, "openRoundsClosed": 1}
    assert db.get(BrainSmartItem, A.item_id).review_status == "VOID"
    assert db.get(BrainSmartAttempt, Open["attemptId"]).status == "VOID"
    Lesson = play.LessonRounds(db, W["asha"])[0]
    Two = next(Round for Round in Lesson["rounds"] if Round["sheet"] == 2)
    # Left out of the lesson's count (the other four are locked rounds).
    assert Two["status"] == "WITHDRAWN" and Lesson["available"] == 4 and Lesson["done"] == 0 and Lesson["star"] is False
    assert _Code(lambda: play.Start(db, W["asha"], A.id, "PRACTICE")) == "BRAIN_SMART_WITHDRAWN"
    assert _Code(lambda: teaching.Reset(db, W["admin"], W["asha"], A.id, "Try again please")) == "BRAIN_SMART_WITHDRAWN"
    assert teaching.RoundDetail(db, W["asha"], A.id)["withdrawnReason"] == "The picture gives the answer away"
    assert teaching.StudentList(db, [W["asha"]])[0]["unlocked"] == 0
    assert reports.Report(db)["totals"]["rounds"] == 0
    assert reports.ParentSummary(db, W["asha"].id, "PM-L2") is None
    # A new student never gets it (the item is void).
    Other = _Dps(db, W, "PM-L2", 8, 2)
    _Submit(db, W["asha"], Other, NOW)
    assert play.CardForDps(db, W["asha"], Other.id)["status"] == "READY"


# ---------------------------------------------------------------- Number Quest

def test_number_quest_opens_for_pl2_and_up_when_on_and_a_dps_is_done(db, world):
    W = world
    assert number_quest.Access(db, W["asha"]) == {"available": False, "reason": "LOCKED", "levelCode": "PM-L2", "levelId": W["pm2"].id}
    assert _Code(lambda: number_quest.Start(db, W["asha"])) == "NUMBER_QUEST_LOCKED"
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 9, 1), NOW)
    assert number_quest.Access(db, W["asha"])["available"] is True
    # Off at Ravi's centre.
    _SwitchOn(db, W["pm2"], W["other"], On=False)
    _Submit(db, W["ravi"], _Dps(db, W, "PM-L2", 9, 1), NOW)
    assert number_quest.Access(db, W["ravi"])["reason"] == "OFF"
    # PM-L1 (PL-1) is below PL-2.
    Pm1 = Level(module_id=W["pm2"].module_id, level_code="PM-L1", level_name="PM Level 1")
    db.add(Pm1)
    db.commit()
    W["ravi"].current_level_id = Pm1.id
    db.commit()
    assert number_quest.Access(db, W["ravi"])["reason"] == "LEVEL"


def _Taps(Board, Upto, Start=300, Gap=400):
    Taps = []
    for Number in range(1, Upto + 1):
        T = Start + (Number - 1) * Gap
        X, Y = number_quest.Position(Board, Number, T)
        Taps.append({"n": Number, "t": T, "x": X + 4, "y": Y - 3})
    return Taps


def test_board_is_the_packs_board_shuffled_per_seed():
    One, Two = number_quest.Board("a"), number_quest.Board("b")
    assert One == number_quest.Board("a") and One["cells"] != Two["cells"]
    assert sorted(Cell["number"] for Cell in One["cells"]) == list(range(1, 51))
    Spec = number_quest.Spec()
    assert sorted((Cell["radius"]) for Cell in One["cells"]) == sorted(Place["radius_px"] for Place in Spec["places"])
    assert (One["huntMs"], One["readyMs"], One["hitRadius"], One["degreesPerSecond"]) == (120000, 4000, 23, 2.25)  # two minutes (14 Dec 2026)


def test_taps_are_checked_on_the_server():
    Board = number_quest.Board("seed")
    assert number_quest.CheckTaps(Board, _Taps(Board, 12), 60000)[:2] == (12, None)
    Highest, Done, Kept = number_quest.CheckTaps(Board, _Taps(Board, 50, Gap=1000), 60000)
    assert (Highest, Done, len(Kept)) == (50, 49300, 50)
    Skipped = _Taps(Board, 10)
    del Skipped[4]
    assert number_quest.CheckTaps(Board, Skipped, 60000)[0] == 4  # 6 after 4
    Far = _Taps(Board, 10)
    Far[6]["x"] += 80
    assert number_quest.CheckTaps(Board, Far, 60000)[0] == 6  # 7 was not there
    assert number_quest.CheckTaps(Board, _Taps(Board, 10, Gap=50), 60000)[0] == 1  # too quick to be a person
    assert number_quest.CheckTaps(Board, _Taps(Board, 10), 2000)[0] == 10
    assert number_quest.CheckTaps(Board, _Taps(Board, 20), 1000)[0] < 20  # later than the server's clock allows
    assert number_quest.CheckTaps(Board, _Taps(Board, 3, Start=61000), 90000)[0] == 3  # inside the two minutes
    assert number_quest.CheckTaps(Board, _Taps(Board, 3, Start=121000), 150000)[0] == 0  # after the two minutes
    assert number_quest.CheckTaps(Board, "nope", 60000)[0] == 0


def test_every_tap_is_logged_and_misses_never_count():
    """The guide's p10 (17 Dec 2026): the page sends every tap with "hit";
    misses and wrong numbers are logged; a claimed find that isn't there
    ends the run; taps count only while 0 <= t < the hunt."""
    Board = number_quest.Board("seed")
    Taps = []
    for Number in range(1, 6):
        T = 300 + (Number - 1) * 400
        X, Y = number_quest.Position(Board, Number, T)
        Taps.append({"t": T, "x": X, "y": Y, "hit": True, "n": Number})
        Taps.append({"t": T + 150, "x": 5, "y": 5, "hit": False})  # a miss after each find
    Other = next(Cell["number"] for Cell in Board["cells"] if Cell["number"] == 9)
    OX, OY = number_quest.Position(Board, Other, 2500)
    Taps.append({"t": 2500, "x": OX, "y": OY, "hit": False})  # the wrong number
    Highest, Done, Log = number_quest.CheckTaps(Board, Taps, 60000)
    assert (Highest, Done) == (5, None)
    assert [Entry["result"] for Entry in Log] == ["hit", "miss"] * 5 + ["wrong"]
    assert Log[-1]["n"] == 9
    Liar = Taps[:2] + [{"t": 900, "x": 5, "y": 5, "hit": True}] + Taps[2:]
    assert number_quest.CheckTaps(Board, Liar, 60000)[0] == 1  # a claimed find that wasn't there stops the count
    X, Y = number_quest.Position(Board, 1, 120000)
    assert number_quest.CheckTaps(Board, [{"t": 120000, "x": X, "y": Y, "hit": True}], 130000)[0] == 0  # exactly at the end
    X, Y = number_quest.Position(Board, 1, 119999)
    assert number_quest.CheckTaps(Board, [{"t": 119999, "x": X, "y": Y, "hit": True}], 130000)[0] == 1  # just before
    Back = [Taps[0], {**Taps[2], "t": 100}]
    assert number_quest.CheckTaps(Board, Back, 60000)[0] == 1  # out of time order: nothing more counts


def test_runs_keep_first_and_best_and_a_new_start_abandons_the_old(db, world):
    W = world
    _Submit(db, W["asha"], _Dps(db, W, "PM-L2", 9, 1), NOW)
    One = number_quest.Start(db, W["asha"])
    Two = number_quest.Start(db, W["asha"])
    assert db.get(BrainSmartBonusRun, One["runId"]).status == "ABANDONED"
    W["clock"].At += timedelta(seconds=30)
    First = number_quest.Finish(db, W["asha"], Two["runId"], _Taps(Two["board"], 9))
    assert (First["highest"], First["isFirst"], First["isBest"]) == (9, True, False)
    assert _Code(lambda: number_quest.Finish(db, W["asha"], One["runId"], [])) == "NUMBER_QUEST_NOT_FINISHED"
    Three = number_quest.Start(db, W["asha"])
    W["clock"].At += timedelta(seconds=70)
    Better = number_quest.Finish(db, W["asha"], Three["runId"], _Taps(Three["board"], 50, Gap=1000))
    assert (Better["highest"], Better["completionMs"], Better["isBest"]) == (50, 49300, True)
    # Finishing twice changes nothing.
    assert number_quest.Finish(db, W["asha"], Three["runId"], [])["highest"] == 50
    Record = number_quest.Overview(db, W["asha"])["record"]
    assert (Record["first"]["highest"], Record["best"]["highest"], Record["runs"]) == (9, 50, 2)
    assert teaching.StudentDetail(db, W["asha"])["numberQuest"][0]["best"]["completionMs"] == 49300


# ---------------------------------------------------------------- videos, read-aloud

def test_video_index_finds_only_the_packs_files(tmp_path, monkeypatch):
    Clip = tmp_path / "lesson_videos" / "PL-2" / "lesson_2"
    Clip.mkdir(parents=True)
    (Clip / "Sheet_1_number_machine.mp4").write_bytes(b"x" * 10)
    (Clip / "notes.txt").write_text("x")
    (tmp_path / "lesson_videos" / "XX-9" / "lesson_1").mkdir(parents=True)
    (tmp_path / "lesson_videos" / "XX-9" / "lesson_1" / "Sheet_1_a.mp4").write_bytes(b"x")
    (tmp_path / "videos").mkdir()
    (tmp_path / "videos" / "18_MM-2_number_quest.mp4").write_bytes(b"x")
    monkeypatch.setenv("BRAIN_SMART_VIDEO_DIR", str(tmp_path))
    Library = videos.Library()
    assert Library["count"] == 1 and Library["numberQuest"] and Library["bands"]["PL-2"][0] == {"lesson": 2, "sheet": 1, "format": "number-machine", "bytes": 10}
    assert videos.Clip("PL-2", 2, 1).name == "Sheet_1_number_machine.mp4"
    assert videos.Clip("PL-2", 2, 2) is None and videos.Clip("../../etc", 1, 1) is None
    assert videos.Quest().name == "18_MM-2_number_quest.mp4"


def test_video_library_names_each_clip_by_its_activity(db, tmp_path, monkeypatch):
    """Staff see the activity's own title ("Number Machine"), from the newest
    content version whose activity in that slot has the clip's format; a slot
    that now holds another activity gives the clip no title."""
    for Sheet, Format in ((1, "number_machine"), (2, "backpack")):
        Clip = tmp_path / "lesson_videos" / "PL-2" / "lesson_2"
        Clip.mkdir(parents=True, exist_ok=True)
        (Clip / f"Sheet_{Sheet}_{Format}.mp4").write_bytes(b"x")
    monkeypatch.setenv("BRAIN_SMART_VIDEO_DIR", str(tmp_path))

    def Item(Version, Sheet, Format, Title):
        db.add(BrainSmartItem(version=Version, band="PL-2", lesson_number=2, sheet=Sheet, challenge_id=f"{Version}:{Sheet}", format=Format, title=Title, skill="Rules",
                              duration_ms=20000, window_start_ms=10000, window_end_ms=20000, max_points=1, public_json="{}", key_json="{}"))

    Item("v1", 1, "number-machine", "Old Machine")
    Item("v2", 1, "number-machine", "Number Machine")
    Item("v2", 2, "spot-swap", "Spot the Swap")
    db.commit()
    Clips = {Row["sheet"]: Row for Row in videos.Titled(db, videos.Library())["bands"]["PL-2"]}
    assert (Clips[1]["title"], Clips[1]["skill"]) == ("Number Machine", "Rules")
    assert Clips[2]["title"] is None


def test_spoken_intro_only_for_the_youngest_and_only_when_given():
    assert play.SpokenIntro("YLP", {"spoken_intro": "  Watch   the bus. "}) == "Watch the bus."
    assert play.SpokenIntro("PL-1", {"spoken_intro": "Count."}) == "Count."
    assert play.SpokenIntro("PL-2", {"spoken_intro": "Count."}) is None
    assert play.SpokenIntro("YLP", {"intro": "No spoken intro yet."}) is None


def test_number_quest_boards_and_taps_match_the_packs_module():
    """The pack's reference/number-quest-samples.json (kept in tests/fixtures):
    the server builds the same board from each seed as number-quest.js and,
    replaying the tap log, gets the same highest number and time."""
    Samples = json.loads((Path(__file__).parent / "fixtures" / "brain_smart_number_quest_samples.json").read_text())["samples"]
    assert len(Samples) == 3
    for Sample in Samples:
        Board = number_quest.Board(Sample["seed"])
        assert Board["cells"] == Sample["board"]["cells"], Sample["seed"]
        Board["huntMs"] = Sample["board"]["huntMs"]  # the pack's samples are on its 60 s board
        Highest, Done, Log = number_quest.CheckTaps(Board, Sample["tap_log"], 60_000)
        assert (Highest, Done) == (Sample["expected"]["highest"], Sample["expected"]["completion_ms"]), Sample["seed"]
        # every tap is kept in the log, found or not, with the same outcome as the pack
        assert len(Log) == len(Sample["tap_log"]), Sample["seed"]
        Outcome = {"hit": "hit", "wrong": "wrong", "miss": "miss", "late": "not_counted"}
        assert [Entry["result"] for Entry in Log] == [Outcome[Tap["result"]] for Tap in Sample["tap_log"]], Sample["seed"]
