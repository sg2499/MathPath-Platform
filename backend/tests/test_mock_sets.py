"""Ten sets from one mock (2026-12-29, Shailesh).

"once a new mock gets created by the admin it generates 10 different sets of
that mock with sequential naming ... along with all the rules, section wise
questions, marks per question and everything followed to a tee."
"""
from __future__ import annotations

from collections import Counter

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import models
from app.models.models import CompetitionMockAssignment, CompetitionMockExam, CompetitionMockQuestion, CompetitionMockQuestionOption, Level, User
from app.seed import (
    seed_bridge_module_l1,
    seed_intermediate_module,
    seed_master_module,
    seed_preparatory_module,
    seed_preparatory_module_l2,
    seed_preparatory_module_l3,
    seed_preparatory_module_l4,
    seed_ylm_phase1,
)
from app.services import competition_mock_generation_service as generation
from app.services import competition_mock_set_service as sets_service
from app.services.competition_mock_set_service import GenerateCompetitionMockSets, MockSetNames
from app.services.mock_set_freshness import ConceptFreshness, MockSetBatch
from app.services.mock_set_names import NumberedNames, SplitEndingNumber

LEVELS = ["YLM-L1", "PM-L1", "PM-L2", "PM-L3", "PM-L4", "BM-L1", "IM-L1", "IM-L2", "IM-L3", "IM-L4", "MM-L1"]
SEEDS = [seed_ylm_phase1, seed_preparatory_module, seed_preparatory_module_l2, seed_preparatory_module_l3, seed_preparatory_module_l4, seed_bridge_module_l1, seed_intermediate_module, seed_master_module]


@pytest.fixture(scope="module")
def shared():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    models.Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()
    for module in SEEDS:
        module.seed(session)
    if not session.query(User).filter(User.role == "SUPER_ADMIN").first():
        session.add(User(full_name="Admin", role="SUPER_ADMIN", email="admin@test.local", password_hash="x"))
    session.commit()
    yield session
    session.close()


@pytest.fixture()
def db(shared):
    for table in (CompetitionMockQuestionOption, CompetitionMockQuestion, CompetitionMockAssignment, CompetitionMockExam):
        shared.query(table).delete()
    shared.commit()
    return shared


def _level(db, code):
    return db.query(Level).filter(Level.level_code == code).one()


def _admin(db):
    return db.query(User).filter(User.role.in_(["ADMIN", "SUPER_ADMIN"])).first()


def _plan(db, code):
    marks = 60 if code in ("YLM-L1", "PM-L1") else 100
    plan = generation.CompetitionMockSectionPlan(db, LevelId=_level(db, code).id, TotalMarks=marks)
    return {"TotalMarks": marks, "DurationSeconds": 1500, "SectionPlan": [{"sectionKey": s["sectionKey"], "questionCount": s["questionCount"], "marksPerQuestion": s["defaultMarksPerQuestion"]} for s in plan["sections"]]}


def _make(db, code, title="Practice Mock - 1", count=10, mock_code=None, plan=None):
    level = _level(db, code)
    names = MockSetNames(db, LevelId=level.id, Title=title, MockCode=mock_code, Count=count)["sets"]
    return GenerateCompetitionMockSets(db, LevelId=level.id, CreatedBy=_admin(db), Sets=names, **(plan or _plan(db, code)))


def _paper(db, exam_id):
    return db.query(CompetitionMockQuestion).filter(CompetitionMockQuestion.mock_exam_id == exam_id).order_by(CompetitionMockQuestion.question_number).all()


def _signature(question):
    return generation._QuestionSignature(generation._StoredMockQuestionDict(question))


def _error(call):
    with pytest.raises(HTTPException) as caught:
        call()
    return caught.value


# ---------- names ----------

@pytest.mark.parametrize("typed, first, second, last", [
    ("Practice Mock - 1", "Practice Mock - 1", "Practice Mock - 2", "Practice Mock - 10"),
    ("Rapid Mock - 4", "Rapid Mock - 4", "Rapid Mock - 5", "Rapid Mock - 13"),
    ("Rapid Mock", "Rapid Mock 1", "Rapid Mock 2", "Rapid Mock 10"),
    ("MM_27", "MM_27", "MM_28", "MM_36"),
    ("MM Set1", "MM Set1", "MM Set2", "MM Set10"),
    ("PM-L4 Full Mock -001", "PM-L4 Full Mock -001", "PM-L4 Full Mock -002", "PM-L4 Full Mock -010"),
    ("Mock 009", "Mock 009", "Mock 010", "Mock 018"),
    ("IM4-ASSESSMENT MOCK2", "IM4-ASSESSMENT MOCK2", "IM4-ASSESSMENT MOCK3", "IM4-ASSESSMENT MOCK11"),
    ("YLM-REVISION-SB", "YLM-REVISION-SB 1", "YLM-REVISION-SB 2", "YLM-REVISION-SB 10"),
    ("Revision PM-L4", "Revision PM-L4 1", "Revision PM-L4 2", "Revision PM-L4 10"),
    ("Revision PM4", "Revision PM4 1", "Revision PM4 2", "Revision PM4 10"),
    ("PM4", "PM4", "PM5", "PM13"),
    ("PM 4", "PM 4", "PM 5", "PM 13"),
    ("Mock 27 Dec 2026", "Mock 27 Dec 2026 1", "Mock 27 Dec 2026 2", "Mock 27 Dec 2026 10"),
    ("PM-L4 Mock Practice 29 Dec 2026 08:06", "PM-L4 Mock Practice 29 Dec 2026 08:06 1", "PM-L4 Mock Practice 29 Dec 2026 08:06 2", "PM-L4 Mock Practice 29 Dec 2026 08:06 10"),
])
def test_names_carry_on_from_the_typed_number(typed, first, second, last):
    names, skipped = NumberedNames(typed, 10, [], LevelCode="PM-L4")
    assert (names[0], names[1], names[-1], skipped) == (first, second, last, [])


def test_a_used_number_is_stepped_over_however_it_was_typed():
    names, skipped = NumberedNames("Rapid Mock - 4", 4, ["RAPID MOCK 5", "Rapid Mock-07", "Rapid Mocks - 6", "Other - 4"])
    assert names == ["Rapid Mock - 4", "Rapid Mock - 6", "Rapid Mock - 8", "Rapid Mock - 9"]
    assert skipped == ["Rapid Mock - 5", "Rapid Mock - 7"]


def test_codes_are_numbered_the_same_way():
    assert NumberedNames("MM-JUN26-01", 3, ["MM-JUN26-02"], IsCode=True)[0] == ["MM-JUN26-01", "MM-JUN26-03", "MM-JUN26-04"]
    assert NumberedNames("RAPID", 2, [], IsCode=True)[0] == ["RAPID-1", "RAPID-2"]
    assert SplitEndingNumber("") == ("", "")


# ---------- the sets ----------

@pytest.mark.parametrize("code", LEVELS)
def test_ten_sets_follow_the_first_to_a_tee(db, code):
    made = _make(db, code)
    assert [m["title"] for m in made["mockExams"]] == [f"Practice Mock - {n}" for n in range(1, 11)]
    exams = db.query(CompetitionMockExam).all()
    assert len(exams) == 10 and len({e.mock_code for e in exams}) == 10
    assert {(e.status, e.duration_seconds, e.level_id, e.competition_scope, e.difficulty_band) for e in exams} == {("DRAFT", 1500, _level(db, code).id, "GENERAL", "COMPETITION")}
    layouts, used = set(), Counter()
    for mock in made["mockExams"]:
        questions = _paper(db, mock["mockExamId"])
        layouts.add(tuple((q.question_number, q.section_number, q.section_title, q.marks) for q in questions))
        signatures = {_signature(q) for q in questions}
        assert len(signatures) == len(questions)
        assert sum(q.marks for q in questions) == mock["totalMarks"] == _plan(db, code)["TotalMarks"]
        used.update(signatures)
        assert mock["generationConfig"]["mockSet"]["batchId"] == made["batchId"]
    assert len(layouts) == 1
    # PM-L2 has the smallest pool of sums; every other level does far better.
    # Before this, one PM-L1 sum stood in nine of ten sets and PM-L2 gave 420.
    different = len(used) / sum(used.values())
    assert different > (0.7 if code == "PM-L2" else 0.85), different


def test_a_failure_part_way_saves_nothing(db, monkeypatch):
    real, calls = sets_service._BuildCompetitionMockDraft, []

    def breaks_on_the_sixth(*args, **kwargs):
        calls.append(1)
        if len(calls) == 6:
            raise RuntimeError("boom")
        return real(*args, **kwargs)

    monkeypatch.setattr(sets_service, "_BuildCompetitionMockDraft", breaks_on_the_sixth)
    with pytest.raises(RuntimeError):
        _make(db, "PM-L1")
    assert db.query(CompetitionMockExam).count() == db.query(CompetitionMockQuestion).count() == db.query(CompetitionMockQuestionOption).count() == 0


def test_a_set_that_comes_out_short_is_made_again(db, monkeypatch):
    real, calls = sets_service._BuildCompetitionMockDraft, []

    def short_once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 3:
            raise HTTPException(status_code=400, detail={"code": "PM_COMPETITION_SECTION_GENERATION_INCOMPLETE", "message": "short"})
        return real(*args, **kwargs)

    monkeypatch.setattr(sets_service, "_BuildCompetitionMockDraft", short_once)
    assert _make(db, "PM-L1", count=4)["count"] == 4 and len(calls) == 5


def test_a_wrong_plan_is_refused_at_once(db):
    plan = _plan(db, "PM-L1")
    plan["SectionPlan"][0]["questionCount"] += 1
    assert _error(lambda: _make(db, "PM-L1", plan=plan)).status_code == 400
    assert db.query(CompetitionMockExam).count() == 0


def test_the_next_run_carries_on_and_taken_names_are_refused(db):
    _make(db, "PM-L1", "Rapid Mock - 1", 3)
    level = _level(db, "PM-L1")
    preview = MockSetNames(db, LevelId=level.id, Title="Rapid Mock - 2", MockCode=None, Count=2)
    assert [s["title"] for s in preview["sets"]] == ["Rapid Mock - 4", "Rapid Mock - 5"]
    assert preview["skippedTitles"] == ["Rapid Mock - 2", "Rapid Mock - 3"]
    # another level has its own chain
    assert MockSetNames(db, LevelId=_level(db, "PM-L2").id, Title="Rapid Mock - 2", MockCode=None, Count=1)["skippedTitles"] == []

    def make(*names):
        return GenerateCompetitionMockSets(db, LevelId=level.id, CreatedBy=_admin(db), Sets=[{"title": n, "mockCode": None} for n in names], **_plan(db, "PM-L1"))

    taken = _error(lambda: make("Fresh 1", "rapid mock 3"))
    assert taken.detail["code"] == "MOCK_SET_NAME_TAKEN" and "rapid mock 3" in taken.detail["message"]
    assert "here twice" in _error(lambda: make("Same", "same")).detail["message"]
    assert _error(lambda: make("Fresh 1", " ")).detail["code"] == "MOCK_SET_NAME_MISSING"
    assert _error(lambda: make("x" * 256, "y")).detail["code"] == "MOCK_SET_NAME_TOO_LONG"
    assert _error(lambda: make(*[f"N{n}" for n in range(11)])).detail["code"] == "INVALID_MOCK_SET_COUNT"
    assert db.query(CompetitionMockExam).count() == 3


def test_codes_typed_blank_and_already_used(db):
    made = _make(db, "PM-L1", "Rapid Mock", 3, "rapid-07")
    assert [m["mockCode"] for m in made["mockExams"]] == ["RAPID-07", "RAPID-08", "RAPID-09"]
    level = _level(db, "PM-L1")
    clash = _error(lambda: GenerateCompetitionMockSets(db, LevelId=level.id, CreatedBy=_admin(db), Sets=[{"title": "A", "mockCode": "RAPID-08"}], **_plan(db, "PM-L1")))
    assert clash.status_code == 409 and "RAPID-08" in clash.detail["message"]
    blank = MockSetNames(db, LevelId=level.id, Title="", MockCode="", Count=2)["sets"]
    assert blank == [{"title": "PM-L1 Mock Practice 1", "mockCode": None}, {"title": "PM-L1 Mock Practice 2", "mockCode": None}]


def test_one_mock_on_its_own_is_made_as_before(db):
    made = generation.GenerateCompetitionMockDraft(db, LevelId=_level(db, "PM-L1").id, CreatedBy=_admin(db), Title=None, **_plan(db, "PM-L1"))
    assert made["title"].startswith("PM-L1 Mock Practice ") and made["questions"]
    assert "mockSet" not in made["generationConfig"]


# ---------- different questions ----------

def test_outside_a_run_nothing_is_held_back():
    freshness = ConceptFreshness(20)
    freshness.Take("a")
    assert not freshness.Hold("a", {}, 0) and freshness.Ask(1, 7) == 1 and freshness.HeldBatch(10) == []


def test_a_question_from_an_earlier_set_is_only_a_last_resort():
    with MockSetBatch() as used:
        used.update({"a": 3, "b": 1})
        freshness = ConceptFreshness(20)
        assert freshness.Hold("a", {"q": "a"}, 0) and freshness.Hold("b", {"q": "b"}, 9) and not freshness.Hold("c", {}, 0)
        assert [freshness.Ask(1, attempt) for attempt in (0, 4, 5, 9, 10)] == [1, 1, 2, 6, 1]
        assert freshness.Ask(8, 9) == 8
        assert freshness.HeldBatch(9) == [] and freshness.HeldBatch(10) == [{"q": "b"}, {"q": "a"}]
        assert not freshness.Hold("a", {"q": "a"}, 10)
    assert not ConceptFreshness(20).Hold("a", {}, 0)


def test_ten_sets_from_one_small_section_are_never_short(db):
    level = _level(db, "YLM-L1")
    plan = _plan(db, "YLM-L1")
    for index, row in enumerate(plan["SectionPlan"]):
        row["questionCount"] = 60 if index == 1 else 0
        row["marksPerQuestion"] = 1
    made = _make(db, "YLM-L1", plan=plan)
    assert [len(_paper(db, m["mockExamId"])) for m in made["mockExams"]] == [60] * 10
    assert level.level_code == "YLM-L1"
