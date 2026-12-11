"""Brain Smart, Phase 8: the practice library and readiness for the updated
pack (2026-12-11).

A practice version folder is built here the way export_content.cjs writes
one, so these tests do not wait for the pack. One test runs the export
itself on a copy of the lesson bank with an A-Z data file added (skipped
where Node is not installed).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.dependencies import get_current_user
from app.main import app
from app.models import Level, Module, Student, User
from app.models.brain_smart import BrainSmartPracticeAnswer, BrainSmartPracticeItem
from app.services.brain_smart import cleanup, content, grading, levels, practice
from tests.test_brain_smart_engine import _World, db  # noqa: F401  (fixture)

BACKEND = Path(__file__).resolve().parents[1]


def _Question(Id, Letter, Prompt, Type, Accepted, Options=None):
    Field = {"id": "answer", "type": Type, "prompt": Prompt}
    if Options:
        Field["options"] = [{"id": Key, "label": Label} for Key, Label in Options]
    if Type == "short_text":
        Field["max_length"] = 30
    Public = {"id": Id, "letter": Letter, "prompt": Prompt, "fields": [Field]}
    Key = {"fields": {"answer": Accepted}, "hint": f"Hint for {Id}", "explanation": f"Why {Id}", "max_points": 1}
    return Public, Key


def _Folder(Root: Path, Version: str, Band: str = "PL-2") -> Path:
    Folder = Root / Version
    (Folder / "practice").mkdir(parents=True)
    (Folder / "practice_keys").mkdir()
    Sets = {
        "AZ": ("A to Z", [
            _Question("az:A", "A", "A is for an animal that says moo", "single_choice", "a", [("a", "Cow"), ("b", "Cat")]),
            _Question("az:B", "B", "Name a fruit starting with B", "short_text", ["banana", "blueberry"]),
        ]),
        "SCIENCE": ("Science", [
            _Question("sci:1", None, "What do plants need to make food?", "single_choice", "a", [("a", "Sunlight"), ("b", "Sand")]),
        ]),
    }
    Public = {"band": Band, "sets": [
        {"code": Code, "title": Title, "items": [
            {"id": Q[0]["id"], "position": N, "label": Q[0]["letter"], "topic": Title, "skill": "recall", "data": Q[0]}
            for N, Q in enumerate(Items)
        ]} for Code, (Title, Items) in Sets.items()
    ]}
    Keys = {"band": Band, "items": {Q[0]["id"]: Q[1] for _, Items in Sets.values() for Q in Items}}
    (Folder / "practice" / f"{Band}.json").write_text(json.dumps(Public))
    (Folder / "practice_keys" / f"{Band}.json").write_text(json.dumps(Keys))
    (Folder / "version.json").write_text(json.dumps({"version": Version, "schema_version": 3, "bands": [], "practice_bands": [Band], "files": {}}))
    return Folder


@pytest.fixture()
def world(db, tmp_path):
    W = _World(db)
    content.ImportVersion(db, _Folder(tmp_path, "v8"))
    W["admin"] = User(full_name="Admin", email="admin@t.local", password_hash="x", role="ADMIN")
    db.add(W["admin"])
    db.commit()
    return W


def _ApproveAll(db, W, Version="v8"):
    return practice.Review(db, W["admin"], "APPROVED", Version=Version, Band="PL-2")


def test_import_is_pending_and_keys_stay_out_of_what_students_see(db, world):
    Rows = db.query(BrainSmartPracticeItem).filter_by(version="v8").all()
    assert len(Rows) == 3 and {Row.review_status for Row in Rows} == {"PENDING"}
    for Row in Rows:
        Public = json.loads(Row.public_json)
        for Word in ("answer", "accepted_answers", "hint", "explanation", "key"):
            assert Word not in Public
    # Nothing approved: the student sees no library at all.
    assert practice.Library(db, world["asha"]) == {"available": False, "band": "PL-2", "sets": []}


def test_a_band_the_portal_does_not_know_is_refused(db, tmp_path):
    with pytest.raises(ValueError):
        content.ImportVersion(db, _Folder(tmp_path, "v3", Band="XX-9"))


def test_library_question_hint_and_check(db, world):
    W = world
    assert _ApproveAll(db, W) == {"changed": 3}
    Library = practice.Library(db, W["asha"])
    assert [Set["code"] for Set in Library["sets"]] == ["AZ", "SCIENCE"]
    assert [Item["label"] for Item in Library["sets"][0]["items"]] == ["A", "B"]
    Question = practice.Question(db, W["asha"], "az:B")
    assert Question["hasHint"] is True and "hint" not in json.dumps(Question["question"])
    assert practice.Hint(db, W["asha"], "az:B") == {"hint": "Hint for az:B"}
    Wrong = practice.Check(db, W["asha"], "az:B", {"answer": "apple"})
    assert Wrong["right"] is False and Wrong["fields"][0]["correct"] == "banana"
    Right = practice.Check(db, W["asha"], "az:B", {"answer": " Blueberry "})
    assert Right["right"] is True and Right["explanation"] == "Why az:B"
    practice.Check(db, W["asha"], "az:B", {"answer": "no"})  # a later miss keeps the tick
    Answer = db.query(BrainSmartPracticeAnswer).one()
    assert Answer.tries == 3 and Answer.right_at is not None
    Library = practice.Library(db, W["asha"])
    assert Library["sets"][0]["right"] == 1
    assert [(Item["right"], Item["tried"]) for Item in Library["sets"][0]["items"]] == [(False, False), (True, True)]
    # Only this activity's own field is kept.
    assert practice.Check(db, W["asha"], "az:A", {"answer": "a", "other": "x"})["right"] is True


def test_another_level_sees_nothing_and_cannot_open_a_question(db, world):
    _ApproveAll(db, world)
    Mm1 = db.query(Level).filter_by(level_code="MM-L1").one()
    world["ravi"].current_level_id = Mm1.id
    db.commit()
    assert practice.Library(db, world["ravi"])["available"] is False
    with pytest.raises(Exception) as Error:
        practice.Question(db, world["ravi"], "az:A")
    assert getattr(Error.value, "status_code", None) == 404


def test_void_needs_a_reason_and_approve_all_skips_void(db, world, tmp_path):
    W = world
    Item = db.query(BrainSmartPracticeItem).filter_by(item_code="sci:1").one()
    with pytest.raises(Exception):
        practice.Review(db, W["admin"], "VOID", Note="no", ItemIds=[Item.id])
    assert practice.Review(db, W["admin"], "VOID", Note="Wrong picture", ItemIds=[Item.id]) == {"changed": 1}
    assert _ApproveAll(db, W) == {"changed": 2}
    assert [Set["code"] for Set in practice.Library(db, W["asha"])["sets"]] == ["AZ"]
    Listing = practice.ReviewList(db, "v8", "PL-2")
    assert Listing["version"] == "v8" and len(Listing["items"]) == 3
    assert {Row["code"]: Row["reviewStatus"] for Row in Listing["items"]}["sci:1"] == "VOID"
    assert Listing["items"][0]["answers"] and Listing["items"][0]["hint"]
    # A newer version: the student keeps seeing v2 until v3 is approved.
    content.ImportVersion(db, _Folder(tmp_path / "next", "v9"))
    assert practice.ReviewList(db, None, "PL-2")["version"] == "v9"
    assert len(practice.Library(db, W["asha"])["sets"][0]["items"]) == 2
    _ApproveAll(db, W, "v9")
    Row = practice._Item(db, W["asha"], "sci:1")
    assert Row.version == "v9"


def test_deleting_a_student_or_user_clears_practice(db, world):
    _ApproveAll(db, world)
    practice.Check(db, world["asha"], "az:A", {"answer": "a"})
    cleanup.DeleteStudent(db, world["asha"].id)
    cleanup.ForgetUser(db, world["admin"].id)
    db.commit()
    assert db.query(BrainSmartPracticeAnswer).count() == 0
    assert {Row.reviewed_by_user_id for Row in db.query(BrainSmartPracticeItem).filter_by(version="v8").all()} == {None}


def test_routes(db, world):
    _ApproveAll(db, world)
    app.dependency_overrides[get_db] = lambda: db
    try:
        app.dependency_overrides[get_current_user] = lambda: db.get(User, world["asha"].user_id)
        Student_ = TestClient(app)
        assert Student_.get("/api/student/brain-smart/practice").json()["available"] is True
        assert Student_.get("/api/student/brain-smart/practice/az%3AA").json()["id"] == "az:A"
        assert Student_.post("/api/student/brain-smart/practice/az%3AA/check", json={"responses": {"answer": "a"}}).json()["right"] is True
        assert Student_.get("/api/admin/brain-smart/practice", params={"band": "PL-2"}).status_code == 403
        app.dependency_overrides[get_current_user] = lambda: world["admin"]
        Admin = TestClient(app)
        assert len(Admin.get("/api/admin/brain-smart/practice", params={"band": "PL-2", "version": "v8"}).json()["items"]) == 3
        assert Admin.post("/api/admin/brain-smart/practice/review", json={"status": "PENDING", "version": "v8", "band": "PL-2"}).json() == {"changed": 3}
        assert Admin.get("/api/student/brain-smart/practice").status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_bloomers_is_its_own_band(db):
    assert levels.BandFor("YLM-L0", 1) == "BLM"
    assert levels.BANDS[0] == "BLM"
    Mod = Module(module_code="YLM", module_name="Young Learners")
    db.add(Mod)
    db.flush()
    L0 = Level(module_id=Mod.id, level_code="YLM-L0", level_name="Bloomers")
    db.add(L0)
    db.flush()
    UserItem = User(full_name="Tia", email="tia@t.local", password_hash="x", role="STUDENT")
    db.add(UserItem)
    db.flush()
    Tia = Student(user_id=UserItem.id, student_code="MP-ST-0301", current_level_id=L0.id)
    db.add(Tia)
    db.commit()
    assert practice.Library(db, Tia)["band"] == "BLM"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_the_export_writes_the_packs_practice_library(db, tmp_path):
    """The pack's own practiceLibrary(): all 26 A-Z questions of every level
    and the science sets, with nothing but the questions in what students
    get, and the answers, hints and explanations in the key files."""
    Out = tmp_path / "out"
    subprocess.run(["node", str(BACKEND / "brain_smart" / "export_content.cjs"), "--out", str(Out), "--version", "v7", "--lessons", "1:1"],
                   check=True, capture_output=True, cwd=BACKEND)
    Meta = json.loads((Out / "v7" / "version.json").read_text())
    assert set(Meta["practice_bands"]) == set(levels.BANDS) and Meta["pack_version"] == "bs4-2026-12-11"
    for Band in Meta["practice_bands"]:
        Public = (Out / "v7" / "practice" / f"{Band}.json").read_text()
        for Word in ('"accepted_answers"', '"hint"', '"explanation"', '"text_fields"'):
            assert Word not in Public, (Band, Word)
        Sets = {Set["code"]: len(Set["items"]) for Set in json.loads(Public)["sets"]}
        assert Sets["AZ"] == 26 and Sets.get("SCIENCE", 20) == 20
    content.ImportVersion(db, Out / "v7")
    Rows = {Row.item_code: Row for Row in db.query(BrainSmartPracticeItem).filter_by(version="v7").all()}
    assert len(Rows) == 12 * 26 + 7 * 20
    Key = json.loads(Rows["az1:PL-2:B"].key_json)
    assert Key["fields"] == {"answer": ["banana", "bananas"]} and Key["text_fields"] == ["answer"] and Key["hint"]
    assert json.loads(Rows["az1:PL-2:B"].public_json)["fields"][0]["starts_with"] == "B"

def _Vectors():
    """The pack's short-answer test vectors, once we have them: either the
    file named in BRAIN_SMART_SHORT_TEXT_VECTORS or the copy kept in
    tests/fixtures. Each vector is {accepted, given, right}."""
    Named = os.environ.get("BRAIN_SMART_SHORT_TEXT_VECTORS")
    Path_ = Path(Named) if Named else BACKEND / "tests" / "fixtures" / "brain_smart_short_text_vectors.json"
    if not Path_.is_file():
        return []
    Data = json.loads(Path_.read_text())
    return Data.get("vectors", []) if isinstance(Data, dict) else Data


@pytest.mark.skipif(not _Vectors(), reason="The pack's short-answer vectors are not here")
def test_short_answers_match_the_packs_vectors():
    """The pack's reference/short-text-vectors.json (kept in tests/fixtures):
    our marking gives exactly the pack's expected points on every vector."""
    Wrong = []
    for Vector in _Vectors():
        Accepted = Vector["accepted"] if isinstance(Vector["accepted"], list) else [Vector["accepted"]]
        Given = Vector.get("response", Vector.get("given"))
        Expected = Vector["expected_points"] if "expected_points" in Vector else int(bool(Vector["right"]))
        Got = grading.Score({"fields": {"answer": Accepted}, "text_fields": ["answer"]}, {"answer": Given})
        if Got != Expected:
            Wrong.append((Accepted, Given, Expected))
    assert len(_Vectors()) > 2000 and not Wrong, Wrong[:10]


def test_review_register_lists_every_item_with_its_review(db, world):
    from io import BytesIO
    from openpyxl import load_workbook
    from app.models.brain_smart import BrainSmartItem
    from app.services.brain_smart import admin, reports
    Item = db.query(BrainSmartItem).filter_by(version="v2", band="PL-2", lesson_number=2).filter(BrainSmartItem.challenge_id.like("%az1-B")).one()
    admin.Review(db, world["admin"], "APPROVED", None, [Item.id])
    _ApproveAll(db, world)
    Book = load_workbook(BytesIO(reports.BuildRegister(db, "v2")), read_only=True)
    Activities = list(Book["Activities"].iter_rows(values_only=True))
    assert len(Activities) == 1 + 12 * 40 * 5
    Row = next(Row for Row in Activities if Row[4] == Item.challenge_id)
    assert Row[8] == "banana / bananas" and Row[9] == "Approved" and Row[10] == "Admin" and Row[11] is not None
    Practice = list(Book["Practice"].iter_rows(values_only=True))
    assert len(Practice) == 1 + 12 * 26 + 7 * 20 and all(Row[9] == "Waiting" for Row in Practice[1:])
    Synthetic = list(load_workbook(BytesIO(reports.BuildRegister(db, "v8")), read_only=True)["Practice"].iter_rows(values_only=True))
    assert len(Synthetic) == 4 and {Row[9] for Row in Synthetic[1:]} == {"Approved"} and {Row[10] for Row in Synthetic[1:]} == {"Admin"}
