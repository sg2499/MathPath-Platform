"""The printed assessment paper and answer key, and section methods (2026-12-09, Shailesh).

"we need to have the option of downloading those assessment sheets from there
for the admin login ... the creation and everything else remains as it is only
the hard copy version gets created through the pdf"; "the answer keys are very
important ... make sure the answers are accurate and never wrong in the keys";
"one section is cleanly available in place only, without breaking over to the
next page"; "all the sections throughout the question paper must mention the
method whether abacus or visual".
"""
from __future__ import annotations

import contextlib
import io
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import AssessmentQuestion, AssessmentVersion, Level, Module, User
from app.services import assessment_blueprint_service as bp
from app.services import assessment_paper_pdf as paper
from app.services import assessment_section_methods as methods
from app.services.assessment_engine_service import AssessmentVersionSections, GenerateAssessmentVersion, VersionPayload

LEVELS = [
    ("YLM", "YLM-L1"), ("PM", "PM-L1"), ("PM", "PM-L2"), ("PM", "PM-L3"), ("PM", "PM-L4"), ("BM", "BM-L1"),
    ("IM", "IM-L1"), ("IM", "IM-L2"), ("IM", "IM-L3"), ("IM", "IM-L4"), ("MM", "MM-L1"),
]


def _rows(module_code, level):
    """Every section, default marks (1 each, 5 for Skill Stacker / Concept
    Drill), counts filled so the paper totals 100."""
    defs = bp.level_section_registry_config(module_code, level)["sectionDefinitions"]
    marks = [5 if any(k in d["key"] for k in ("SKILL", "DRILL")) else 1 for d in defs]
    counts = [2 if m == 5 else 0 for m in marks]
    ones = [i for i, m in enumerate(marks) if m == 1]
    for j in range(100 - sum(c * m for c, m in zip(counts, marks))):
        counts[ones[j % len(ones)]] += 1
    return [{"sectionKey": d["key"], "questionCount": c, "marksPerQuestion": m} for d, c, m in zip(defs, counts, marks)]


@pytest.fixture(scope="module")
def world():
    """Every module seeded, and one published paper for every level, built by
    the platform's own generator with the default marks (1 each, 5 for Skill
    Stacker / Concept Drill) totalling 100."""
    from app.seed import (
        seed_bridge_module_l1, seed_intermediate_module, seed_master_module, seed_preparatory_module,
        seed_preparatory_module_l2, seed_preparatory_module_l3, seed_preparatory_module_l4, seed_ylm_phase1,
    )

    engine = create_engine("sqlite://", future=True, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()
    with contextlib.redirect_stdout(io.StringIO()):
        for seed in (seed_intermediate_module, seed_preparatory_module, seed_preparatory_module_l2, seed_preparatory_module_l3,
                     seed_preparatory_module_l4, seed_ylm_phase1, seed_master_module, seed_bridge_module_l1):
            seed.seed(db)
            db.commit()
    db.add_all([
        User(id="admin", full_name="Office Admin", role="SUPER_ADMIN", email="admin@t.local", password_hash="x"),
        User(id="teacher", full_name="A Teacher", role="TEACHER", email="teacher@t.local", password_hash="x"),
    ])
    db.commit()
    blueprints = {}
    for module_code, level_code in LEVELS:
        module = db.query(Module).filter(Module.module_code == module_code).one()
        level = db.query(Level).filter(Level.module_id == module.id, Level.level_code == level_code).one()
        rows = _rows(module_code, level)
        with contextlib.redirect_stdout(io.StringIO()):
            blueprint = bp.create_blueprint(
                db, title=f"{level_code} Final Assessment Set 1", module_id=module.id, level_id=level.id,
                total_questions=sum(r["questionCount"] for r in rows), duration_seconds=3600, lesson_distribution=rows, instructions=None,
                created_by_user_id="admin", status="PUBLISHED",
            )
            if not db.query(AssessmentVersion).filter_by(blueprint_id=blueprint.id, status="PUBLISHED").first():
                GenerateAssessmentVersion(db, blueprint, "admin", "PUBLISHED")
            db.commit()
        blueprints[level_code] = blueprint
    yield db, blueprints
    db.close()


def _payload(db, blueprint):
    version = db.query(AssessmentVersion).filter_by(blueprint_id=blueprint.id, status="PUBLISHED").one()
    payload = VersionPayload(db, version, IncludeQuestions=True, IncludeAnswerKey=True)
    level = db.get(Level, blueprint.level_id)
    payload.update(moduleCode=db.get(Module, blueprint.module_id).module_code, levelCode=level.level_code, levelName=level.level_name)
    return version, payload


# ---------- the paper ---------------------------------------------------------------------

@pytest.mark.parametrize("level_code", [code for _, code in LEVELS])
def test_every_level_prints_its_paper_in_colour_and_black_and_white_and_its_key(world, level_code, monkeypatch):
    db, blueprints = world
    _, payload = _payload(db, blueprints[level_code])
    splits = []
    original = paper.SectionBlock.split

    def watch(self, avail_width, avail_height):
        result = original(self, avail_width, avail_height)
        if result:
            splits.append(avail_height)
        return result

    monkeypatch.setattr(paper.SectionBlock, "split", watch)
    for copy, colour in (("paper", True), ("paper", False), ("answers", True), ("answers", False)):
        content = paper.RenderAssessmentPaper(payload, copy, colour)
        assert content.startswith(b"%PDF") and len(content) > 20_000
    # every section stayed whole on one page: the block-by-block fallback was never needed
    assert splits == []


@pytest.mark.parametrize("level_code", [code for _, code in LEVELS])
def test_every_answer_in_the_key_is_worked_out_again_and_agrees(world, level_code):
    db, blueprints = world
    _, payload = _payload(db, blueprints[level_code])
    summary = paper.CheckAllAnswers(payload["questions"])
    assert sum(summary.values()) == len(payload["questions"])
    assert "unchecked" not in summary  # every question type has its own check


def test_a_wrong_stored_answer_stops_the_key_and_nothing_is_printed(world):
    db, blueprints = world
    _, payload = _payload(db, blueprints["IM-L3"])
    tampered = json.loads(json.dumps(payload))
    tampered["questions"][0]["correctAnswer"] = "123456789"
    with pytest.raises(paper.AnswerCheckError):
        paper.RenderAssessmentPaper(tampered, "answers", True)


def test_the_question_paper_carries_no_answers(world):
    db, blueprints = world
    _, payload = _payload(db, blueprints["IM-L2"])
    sheet = paper._Paper(payload, "paper", True)
    assert all(sheet.Answer(q) == "" for q in payload["questions"])
    key = paper._Paper(payload, "answers", True)
    assert all(key.Answer(q) != "" for q in payload["questions"])


def test_answer_checks_cover_every_rule():
    check = paper.CheckAnswer
    assert check({"displayType": "VERTICAL", "operands": [12, 30, -5], "operators": ["", "+", "-"], "correctAnswer": "37"}) == "column-sum"
    assert check({"displayType": "EXPRESSION_WORKSHEET", "operands": [738, 8], "operators": ["", "÷"], "correctAnswer": "92.25"}) == "expression"
    # a sum that does not come out exactly is kept to 2 decimal places
    assert check({"displayType": "EXPRESSION_WORKSHEET", "operands": [], "operators": [], "questionText": "792 ÷ 77 + 17632 + 1212 - 5738", "correctAnswer": "13116.29"}) == "expression"
    assert check({"displayType": "COMPACT_EXPRESSION", "operands": [], "operators": [], "questionText": "∛830584", "correctAnswer": "94"}) == "expression"
    assert check({"displayType": "ANSWER_POSITION", "operands": [-1, 2.6884], "operators": ["Position", "Number"], "correctAnswer": "0.026884"}) == "write-from-position"
    assert check({"displayType": "ANSWER_POSITION", "operands": ["0.0080043"], "operators": ["Number"], "correctAnswer": "-2"}) == "position"
    assert check({"displayType": "SKILL_STACKER_TABLE", "operands": [57, 9], "operators": ["Add", "Times"], "correctAnswer": "513"}) == "skill-stacker"
    assert check({"displayType": "SKILL_STACKER_TABLE", "operands": [17, 11], "operators": ["Add", "Times"], "correctAnswer": "17408"}) == "skill-stacker"
    assert check({"displayType": "CONCEPT_DRILL_TABLE", "operands": [3430, 127], "operators": ["From", "Less"], "correctAnswer": "1"}) == "concept-drill"
    assert check({"displayType": "EXPRESSION_WORKSHEET", "operands": [689, 25], "operators": ["", "-%"], "questionText": "689 -% 25", "correctAnswer": "516.75"}) == "percentage"
    assert check({"displayType": "EXPRESSION_WORKSHEET", "operands": [47, 5], "operators": ["", "÷"], "correctAnswer": "9, 2"}) == "quotient-remainder"
    with pytest.raises(paper.AnswerCheckError):
        check({"displayType": "VERTICAL", "operands": [12, 30], "operators": ["", "+"], "correctAnswer": "41"})
    with pytest.raises(paper.AnswerCheckError):
        check({"displayType": "CONCEPT_DRILL_TABLE", "operands": [3430, 127], "operators": ["From", "Less"], "correctAnswer": "2"})


def test_column_sums_line_up_their_signs_and_decimal_places():
    rows = paper.StackParts(["6.1", "-48.7", "201.87"], ["", "+", "+"])
    assert rows == [("", "6.10"), ("−", "48.70"), ("+", "201.87")]
    assert paper.StackParts([79, 10, -55], ["", "+", "-"]) == [("", "79"), ("+", "10"), ("−", "55")]
    assert paper.StackAnswerParts({"displayType": "VERTICAL", "correctAnswer": "-4.4", "metadata": {"decimal_places": 2}}, rows) == ("−", "4.40")


# ---------- section methods ---------------------------------------------------------------

def test_every_section_of_every_level_has_a_method():
    from app.services.assessment_blueprint_service import _SECTION_WISE_REGISTRIES, ApplyAssessmentSectionOverrides

    missing = []
    for module_code, registry in _SECTION_WISE_REGISTRIES.items():
        for level_code, config in registry.items():
            for definition in ApplyAssessmentSectionOverrides(module_code, level_code, config)["sectionDefinitions"]:
                if not methods.SectionMethods(level_code, definition["key"], definition.get("title")):
                    missing.append((level_code, definition["key"]))
    assert missing == []


def test_a_section_whose_parts_differ_shows_both_methods_and_each_part_its_own():
    skill = {"metadata": {"concept_family": "SKILL_STACKER"}}
    drill = {"metadata": {"concept_family": "CONCEPT_DRILL"}}
    assert methods.SectionMethods("IM-L4", "IM_SKILL_DRILL", "Section 8 - Skill Stacker and Concept Drill", [skill, drill]) == ["VISUAL", "ABACUS"]
    assert methods.QuestionMethod("IM-L4", "IM_SKILL_DRILL", None, skill) == "VISUAL"
    assert methods.QuestionMethod("IM-L4", "IM_SKILL_DRILL", None, drill) == "ABACUS"
    # a title that says its method keeps it
    assert methods.SectionMethods("IM-L1", "IM_L1_ADD_LESS_VISUAL", "Section 2 - Add/Less (Visual)") == ["VISUAL"]
    assert methods.MethodLabel(["VISUAL", "ABACUS"]) == "Visual + Abacus"


@pytest.mark.parametrize("level_code", [code for _, code in LEVELS])
def test_the_online_paper_shows_every_sections_method(world, level_code):
    db, blueprints = world
    version, _ = _payload(db, blueprints[level_code])
    sections = AssessmentVersionSections(db, version)
    assert sections and all(section["methods"] and section["method"] for section in sections)


def test_a_paper_published_before_methods_existed_shows_them_too(world):
    # nothing about methods is stored on the questions: they are looked up
    db, blueprints = world
    version, _ = _payload(db, blueprints["IM-L3"])
    for question in db.query(AssessmentQuestion).filter_by(assessment_version_id=version.id):
        assert "method" not in json.loads(question.metadata_json)
    by_number = {section["sectionNumber"]: section["method"] for section in AssessmentVersionSections(db, version)}
    assert by_number[1] == "Abacus" and by_number[2] == "Visual" and by_number[3] == "Abacus" and by_number[6] == "Visual"


# ---------- the download ------------------------------------------------------------------

@pytest.fixture()
def client(world):
    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    db, _ = world
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: db.get(User, "admin")
    yield app, db
    app.dependency_overrides.clear()


def test_admin_downloads_the_published_paper_and_key(client, world):
    app, db = client
    _, blueprints = world
    http = TestClient(app)
    blueprint = blueprints["PM-L3"]
    got = http.get(f"/api/admin/assessment-blueprints/{blueprint.id}/paper.pdf")
    assert got.status_code == 200 and got.headers["content-type"] == "application/pdf"
    assert got.content.startswith(b"%PDF") and "Question-Paper.pdf" in got.headers["content-disposition"]
    key = http.get(f"/api/admin/assessment-blueprints/{blueprint.id}/paper.pdf", params={"copy": "answers", "colour": "false"})
    assert key.status_code == 200 and "Answer-Key-Black-and-White-.pdf" in key.headers["content-disposition"]
    assert http.get(f"/api/admin/assessment-blueprints/{blueprint.id}/paper.pdf", params={"copy": "everything"}).status_code == 400
    assert http.get("/api/admin/assessment-blueprints/nope/paper.pdf").status_code == 404


def test_only_a_published_paper_can_be_printed(client, world):
    app, db = client
    level = db.query(Level).filter(Level.level_code == "PM-L3").one()
    rows = _rows("PM", level)
    with contextlib.redirect_stdout(io.StringIO()):
        draft = bp.create_blueprint(
            db, title="PM-L3 Draft", module_id=level.module_id, level_id=level.id, total_questions=sum(r["questionCount"] for r in rows),
            duration_seconds=3600, lesson_distribution=rows, instructions=None, created_by_user_id="admin", status="DRAFT",
        )
    got = TestClient(app).get(f"/api/admin/assessment-blueprints/{draft.id}/paper.pdf")
    assert got.status_code == 409 and got.json()["detail"]["code"] == "ASSESSMENT_NOT_PUBLISHED"


def test_a_teacher_cannot_download_the_paper(client, world):
    from app.dependencies import get_current_user

    app, db = client
    _, blueprints = world
    app.dependency_overrides[get_current_user] = lambda: db.get(User, "teacher")
    got = TestClient(app).get(f"/api/admin/assessment-blueprints/{blueprints['IM-L1'].id}/paper.pdf")
    assert got.status_code == 403


def test_the_studio_shows_every_sections_method(client, world):
    app, db = client
    _, blueprints = world
    http = TestClient(app)
    level = db.query(Level).filter(Level.level_code == "IM-L4").one()
    sections = http.get(f"/api/admin/levels/{level.id}/assessment-sections").json()["sections"]
    assert sections and all(section["methods"] for section in sections)
    assert {section["sectionKey"]: section["methods"] for section in sections}["IM_SKILL_DRILL"] == ["VISUAL", "ABACUS"]
    from app.services.assessment_blueprint_service import blueprint_payload

    saved = blueprint_payload(db, blueprints["IM-L3"])["sectionDistribution"]
    assert [row["methods"] for row in saved][:4] == [["ABACUS"], ["VISUAL"], ["ABACUS"], ["ABACUS"]]
