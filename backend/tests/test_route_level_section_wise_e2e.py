"""Route-level (HTTP) end-to-end check for the section-wise assessment rework.

The existing test_section_wise_assessment_generation.py suite calls the
service-layer functions directly. This file instead goes through the actual
FastAPI routes (POST /api/admin/assessment-blueprints, the
generate-preview/generated-assessment endpoints, and the new
GET /api/admin/levels/{level_id}/assessment-sections endpoint) using
AssessmentBlueprintCreateRequest exactly as the real admin frontend would
send it, to catch any Pydantic/route-wiring bug the service-layer tests can't
see (e.g. the AssessmentLessonDistributionRequest optional-field shape).

Startup DB seeding is intentionally skipped (no `with TestClient(app)`) so
this never touches the real configured DATABASE_URL -- get_db and admin_dep
are both overridden to point at an isolated in-memory sqlite session and a
fake admin user.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import get_db
from app.models import models
from app.models.models import Module, Level, User
from app.api.routes_admin import admin_dep
from app.services.competition_mock_generation_service import (
    MM_COMPETITION_LEVEL_REGISTRY,
    IM_COMPETITION_LEVEL_REGISTRY,
)
# 2026-12-01: YLM assessments keep their own 3-section registry; YLM mock
# exams moved to 5 technique sections.
from app.services.ylm_competition_mock_generation_service import (
    YLM_ASSESSMENT_LEVEL_REGISTRY,
)


@pytest.fixture()
def client():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    models.Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = SessionLocal()

    admin = User(full_name="Route Test Admin", role="SUPER_ADMIN", email="routeadmin@test.local", password_hash="x")
    session.add(admin)
    session.commit()

    def _override_get_db():
        try:
            yield session
        finally:
            pass

    def _override_admin_dep():
        return admin

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[admin_dep] = _override_admin_dep

    test_client = TestClient(app)
    try:
        yield test_client, session, admin
    finally:
        app.dependency_overrides.clear()
        session.close()


def _distribute_evenly(section_defs, total):
    """Same base+remainder split the Assessment Blueprint Studio frontend
    uses (distributeEvenlyFromSections in page.tsx) -- sum always lands
    exactly on `total`.
    """
    count = len(section_defs)
    base = total // count
    remainder = total % count
    rows = []
    for index, section_def in enumerate(section_defs):
        extra = 1 if index < remainder else 0
        rows.append({"sectionKey": section_def["sectionKey"], "questionCount": base + extra})
    return rows


def _valid_weighted_distribution(section_defs, weighted_question_count=2):
    """Builds a section distribution satisfying the 2026-07-23 100-marks-
    always invariant for a concept-weighted module (IM), using the
    isWeighted/marksPerQuestion metadata the route itself now returns (see
    section_marks_metadata() in assessment_blueprint_service.py) -- exactly
    what the real admin frontend reads to build the same UI.
    """
    weighted_defs = [row for row in section_defs if row.get("isWeighted")]
    normal_defs = [row for row in section_defs if not row.get("isWeighted")]
    marks_per_weighted = weighted_defs[0]["marksPerQuestion"] if weighted_defs else 5
    normal_total = 100 - weighted_question_count * marks_per_weighted
    assert normal_total >= len(normal_defs), "test fixture: weighted_question_count too high for this level's section count"
    return _distribute_evenly(weighted_defs, weighted_question_count) + _distribute_evenly(normal_defs, int(normal_total))


def _seed_level(session, module_code, module_name, level_code, level_name):
    module = Module(module_code=module_code, module_name=module_name, is_active=True)
    session.add(module)
    session.flush()
    level = Level(module_id=module.id, level_code=level_code, level_name=level_name, is_active=True)
    session.add(level)
    session.commit()
    return module, level


def test_mm_full_http_round_trip(client):
    test_client, session, admin = client
    module, level = _seed_level(session, "MM", "Master Module", "MM-L1", "MM Level 1")

    sections_resp = test_client.get(f"/api/admin/levels/{level.id}/assessment-sections")
    assert sections_resp.status_code == 200, sections_resp.text
    sections_payload = sections_resp.json()
    assert sections_payload["isSectionWise"] is True
    section_defs = sections_payload["sections"]
    assert len(section_defs) == len(MM_COMPETITION_LEVEL_REGISTRY["MM-L1"]["sectionDefinitions"])

    # 2026-08-31: MM's Section 10 (Skill Stacker/Concept Drill, key
    # MM_SKILL_DRILL) is now weighted 5 marks/question, same as IM's own
    # Skill Stacker/Concept Drill section -- MM assessments must always
    # total exactly 100 marks, not 100 questions, so build a distribution
    # that satisfies that invariant instead of a uniform per-section count
    # (this replaces the old flat "10 sections x 10 questions = 100
    # questions = 100 marks" fixture, which stopped being valid the moment
    # MM stopped being flat-1-mark-everywhere; see test_im_full_http_round_trip
    # above, which already used this exact pattern for IM).
    distribution = _valid_weighted_distribution(section_defs, weighted_question_count=2)
    total_questions = sum(row["questionCount"] for row in distribution)

    create_resp = test_client.post(
        "/api/admin/assessment-blueprints",
        json={
            "title": "MM-L1 Route Assessment",
            "moduleId": module.id,
            "levelId": level.id,
            "totalQuestions": total_questions,
            "durationSeconds": 1800,
            "lessonDistribution": distribution,
            "instructions": None,
            "status": "PUBLISHED",
        },
    )
    assert create_resp.status_code == 200, create_resp.text
    blueprint_payload = create_resp.json()
    assert blueprint_payload["distributionMode"] == "SECTION_WISE"
    blueprint_id = blueprint_payload["id"]

    get_resp = test_client.get(f"/api/admin/assessment-blueprints/{blueprint_id}")
    assert get_resp.status_code == 200, get_resp.text
    assert get_resp.json()["distributionMode"] == "SECTION_WISE"

    preview_resp = test_client.post(f"/api/admin/assessment-blueprints/{blueprint_id}/generate-preview")
    assert preview_resp.status_code == 200, preview_resp.text

    generated_resp = test_client.get(f"/api/admin/assessment-blueprints/{blueprint_id}/generated-assessment")
    assert generated_resp.status_code == 200, generated_resp.text
    generated = generated_resp.json()
    assert generated["available"] is True
    assessment = generated["assessment"]
    assert assessment["questionCount"] == total_questions
    weighted_families = {"SKILL_STACKER", "CONCEPT_DRILL"}
    expected_total = sum(
        5.0 if q.get("conceptTag") in weighted_families else 1.0
        for q in assessment["questions"]
    )
    assert assessment["totalMarks"] == expected_total
    assert assessment["totalMarks"] == 100.0
    groups = assessment["lessonGroups"]
    assert len(groups) == len(section_defs)
    assert all(g["groupKind"] == "SECTION" for g in groups)


def test_im_full_http_round_trip(client):
    test_client, session, admin = client
    module, level = _seed_level(session, "IM", "Intermediate Module", "IM-L4", "IM Level 4")

    sections_resp = test_client.get(f"/api/admin/levels/{level.id}/assessment-sections")
    assert sections_resp.status_code == 200, sections_resp.text
    section_defs = sections_resp.json()["sections"]

    # 2026-07-23: IM assessments must always total exactly 100 marks (5
    # marks x each Skill Stacker/Concept Drill question, 1 mark x every
    # other question) -- build a distribution that satisfies that invariant
    # instead of a uniform per-section count.
    distribution = _valid_weighted_distribution(section_defs, weighted_question_count=2)
    total_questions = sum(row["questionCount"] for row in distribution)

    create_resp = test_client.post(
        "/api/admin/assessment-blueprints",
        json={
            "title": "IM-L4 Route Assessment",
            "moduleId": module.id,
            "levelId": level.id,
            "totalQuestions": total_questions,
            "durationSeconds": 1800,
            "lessonDistribution": distribution,
            "instructions": None,
            "status": "PUBLISHED",
        },
    )
    assert create_resp.status_code == 200, create_resp.text
    blueprint_id = create_resp.json()["id"]

    preview_resp = test_client.post(f"/api/admin/assessment-blueprints/{blueprint_id}/generate-preview")
    assert preview_resp.status_code == 200, preview_resp.text

    generated = test_client.get(f"/api/admin/assessment-blueprints/{blueprint_id}/generated-assessment").json()
    assessment = generated["assessment"]
    assert assessment["questionCount"] == total_questions
    weighted_families = {"SKILL_STACKER", "CONCEPT_DRILL"}
    expected_total = sum(
        5.0 if q.get("conceptTag") in weighted_families else 1.0
        for q in assessment["questions"]
    )
    assert assessment["totalMarks"] == expected_total
    assert assessment["totalMarks"] == 100.0
    groups = assessment["lessonGroups"]
    assert all(g["groupKind"] == "SECTION" for g in groups)
    assert sum(g["questionCount"] for g in groups) == total_questions


def test_ylm_full_http_round_trip(client):
    """2026-08-11: YLM joined the section-wise assessment pipeline (all 3
    levels) -- this supersedes the old
    test_ylm_level_reports_lesson_wise_not_section_wise, which locked in the
    pre-rework behavior (YLM used to be lesson-wise, reporting
    isSectionWise=False with an empty section list). YLM-L1 has 3 sections
    (Addition/Subtraction/Add-Less), mirrors MM's flat 1-mark/question
    scheme, and always totals exactly 100 questions -- same invariant as
    test_mm_full_http_round_trip above.
    """
    test_client, session, admin = client
    module, level = _seed_level(session, "YLM", "Young Learners Module", "YLM-L1", "YLM Level 1")

    sections_resp = test_client.get(f"/api/admin/levels/{level.id}/assessment-sections")
    assert sections_resp.status_code == 200, sections_resp.text
    sections_payload = sections_resp.json()
    assert sections_payload["isSectionWise"] is True
    section_defs = sections_payload["sections"]
    assert len(section_defs) == len(YLM_ASSESSMENT_LEVEL_REGISTRY["YLM-L1"]["sectionDefinitions"])
    assert len(section_defs) == 3

    distribution = _distribute_evenly(section_defs, 100)
    total_questions = sum(row["questionCount"] for row in distribution)
    assert total_questions == 100

    create_resp = test_client.post(
        "/api/admin/assessment-blueprints",
        json={
            "title": "YLM-L1 Route Assessment",
            "moduleId": module.id,
            "levelId": level.id,
            "totalQuestions": total_questions,
            "durationSeconds": 1800,
            "lessonDistribution": distribution,
            "instructions": None,
            "status": "PUBLISHED",
        },
    )
    assert create_resp.status_code == 200, create_resp.text
    blueprint_payload = create_resp.json()
    assert blueprint_payload["distributionMode"] == "SECTION_WISE"
    blueprint_id = blueprint_payload["id"]

    preview_resp = test_client.post(f"/api/admin/assessment-blueprints/{blueprint_id}/generate-preview")
    assert preview_resp.status_code == 200, preview_resp.text

    generated_resp = test_client.get(f"/api/admin/assessment-blueprints/{blueprint_id}/generated-assessment")
    assert generated_resp.status_code == 200, generated_resp.text
    generated = generated_resp.json()
    assert generated["available"] is True
    assessment = generated["assessment"]
    assert assessment["questionCount"] == total_questions
    assert assessment["totalMarks"] == total_questions  # YLM: flat 1 mark/question, same as MM
    groups = assessment["lessonGroups"]
    assert len(groups) == len(section_defs)
    assert all(g["groupKind"] == "SECTION" for g in groups)
