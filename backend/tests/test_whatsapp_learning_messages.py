"""WhatsApp Release 2 (2026-12-02): the 8 learning messages to parents.

Practice sheets not cleared (a re-attempt opened, or every try used),
assessments assigned / re-attempt assigned / cleared / not cleared, mocks
below the benchmark set in Settings, and level promotions. Meta is the
FakeWhatsApp of Release 1: no test reaches the internet."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.models import Student
from app.models.models import (
    DPS,
    AssessmentAssignment,
    AssessmentAttempt,
    AssessmentBlueprint,
    AssessmentVersion,
    Attempt,
    CompetitionMockAssignment,
    CompetitionMockAttempt,
    CompetitionMockExam,
    Lesson,
    Level,
    StudentLevelPromotion,
)
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import learning_events as learn
from app.services.whatsapp import outbox
from app.services.whatsapp import templates as wa_templates
from tests.test_payments_phase2_invoices import _code
from tests.test_payments_phase5_online import _razorpay  # noqa: F401 -- autouse: Razorpay faked
from tests.test_whatsapp_release1 import _messages, _wa, _world_on  # noqa: F401 -- autouse fixture

SUBMITTED = datetime(2026, 11, 20, 6, 0, tzinfo=timezone.utc)  # 11:30 India time
APP = Path(__file__).resolve().parent.parent / "app"


def _params(row):
    return json.loads(row.params_json)


def _sheet(db, *, number=3, title="2D X 1D (Abacus/Visual)"):
    lesson = Lesson(level_id="lvl-im3", lesson_number=10, lesson_title="Lesson 10")
    db.add(lesson)
    db.flush()
    dps = DPS(lesson_id=lesson.id, dps_number=number, dps_title=title)
    db.add(dps)
    db.commit()
    return dps


def _practice(db, dps, *, status, number=0, correct=12, wrong=6, blank=2, accuracy=60.0, group="grp-1"):
    row = Attempt(dps_id=dps.id, student_id="s1", mode="PRACTICE", status="SUBMITTED", started_at=SUBMITTED - timedelta(minutes=10),
                  expires_at=SUBMITTED, submitted_at=SUBMITTED, duration_seconds=600, attempt_number=number, attempt_group_id=group,
                  benchmark_status=status, correct_count=correct, wrong_count=wrong, unanswered_count=blank, accuracy_percentage=accuracy)
    db.add(row)
    db.commit()
    return row


def _assessment(db, *, kind="ORIGINAL", source=None, start=SUBMITTED + timedelta(days=2)):
    blueprint = AssessmentBlueprint(title="IM-L3 Final", module_id="mod-im", level_id="lvl-im3", total_questions=60, marks_per_question=1, duration_seconds=3600, status="PUBLISHED")
    db.add(blueprint)
    db.flush()
    version = AssessmentVersion(blueprint_id=blueprint.id, version_number=1, status="PUBLISHED", total_questions=60, marks_per_question=1, duration_seconds=3600)
    db.add(version)
    db.flush()
    assignment = AssessmentAssignment(assessment_version_id=version.id, blueprint_id=blueprint.id, student_id="s1", status="ASSIGNED",
                                      assessment_assignment_type=kind, source_assignment_id=source, scheduled_start_at=start, is_active=True)
    db.add(assignment)
    db.commit()
    return assignment


def _graded(db, assignment, *, result, percent, score, band=None):
    row = AssessmentAttempt(assessment_assignment_id=assignment.id, assessment_version_id=assignment.assessment_version_id, student_id="s1",
                            attempt_number=1, status=result, result_status=result, started_at=SUBMITTED - timedelta(hours=1), expires_at=SUBMITTED,
                            submitted_at=SUBMITTED, duration_seconds=3600, total_score=score, max_score=100, percentage=percent, performance_band=band)
    db.add(row)
    db.commit()
    return row


def _mock(db, *, percent, correct=40, total=100, score=40.0, max_score=100.0):
    code = f"IM-L3-MOCK-{db.query(CompetitionMockExam).count() + 2}"
    exam = CompetitionMockExam(title="Intermediate Level 3 Mock 2", mock_code=code, module_id="mod-im", level_id="lvl-im3", total_questions=total, duration_seconds=3600)
    db.add(exam)
    db.flush()
    assignment = CompetitionMockAssignment(mock_exam_id=exam.id, student_id="s1", status="ASSIGNED", is_active=True)
    db.add(assignment)
    db.flush()
    row = CompetitionMockAttempt(mock_assignment_id=assignment.id, mock_exam_id=exam.id, student_id="s1", attempt_number=1, status="SUBMITTED",
                                 started_at=SUBMITTED - timedelta(hours=1), expires_at=SUBMITTED, submitted_at=SUBMITTED, duration_seconds=3600,
                                 total_questions=total, correct_count=correct, total_score=score, max_score=max_score, percentage=percent)
    db.add(row)
    db.commit()
    return row


# --- the templates ---------------------------------------------------------------


def test_the_nine_learning_templates_are_valid_for_meta():
    assert wa_templates.CheckDefinitions() == []
    names = [template.name for template in wa_templates.LEARNING]
    assert names == ["practice_sheet_not_cleared", "practice_sheet_not_submitted", "practice_sheet_tries_used", "assessment_assigned", "assessment_cleared",
                     "assessment_not_cleared", "assessment_reattempt_assigned", "mock_below_benchmark", "level_promoted", "level_promoted_invoice"]
    assert len(wa_templates.ALL) == 20
    for template in wa_templates.LEARNING:
        definition = wa_templates.MetaDefinition(template)
        assert definition["category"] == "UTILITY"
        # Only the promotion + book invoice message (2026-12-15) has the Pay Online button.
        assert (not template.button or template.name == "level_promoted_invoice") and {"student_name", "student_id"} <= set(template.Fields())


# --- practice sheets --------------------------------------------------------------


def test_a_sheet_not_cleared_with_a_reattempt_opened_tells_the_parent_once():
    db, _ = _world_on(generate=False)
    attempt = _practice(db, _sheet(db), status="NEEDS_REATTEMPT")
    learn.PracticeSubmitted(db, attempt, RetryAssignment=object())
    learn.PracticeSubmitted(db, attempt, RetryAssignment=object())
    db.commit()
    rows = _messages(db, "practice_sheet_not_cleared")
    assert len(rows) == 2  # both parent numbers with consent, once each
    params = _params(rows[0])
    assert params == {**params, "student_name": "Aarav Sen", "student_id": "MP-S1", "sheet_name": "Lesson 10, DPS 3: 2D X 1D (Abacus/Visual)",
                      "level": "Intermediate Level 3", "attempt_label": "Original", "correct": "12", "total": "20", "accuracy": "60"}
    assert params["date"]


def test_no_message_without_a_reattempt_or_for_a_cleared_sheet():
    db, _ = _world_on(generate=False)
    dps = _sheet(db)
    learn.PracticeSubmitted(db, _practice(db, dps, status="NEEDS_REATTEMPT"), RetryAssignment=None)
    learn.PracticeSubmitted(db, _practice(db, dps, status="CLEARED", accuracy=95.0, group="grp-2"), RetryAssignment=None)
    db.commit()
    assert _messages(db) == []


def test_every_try_used_sends_the_best_score_once_per_sheet():
    db, _ = _world_on(generate=False)
    dps = _sheet(db)
    _practice(db, dps, status="NEEDS_REATTEMPT", number=0, accuracy=55.0)
    _practice(db, dps, status="NEEDS_REATTEMPT", number=1, accuracy=65.4)
    last = _practice(db, dps, status="MANUAL_INTERVENTION_REQUIRED", number=2, accuracy=61.0)
    learn.PracticeSubmitted(db, last, RetryAssignment=None)
    learn.PracticeSubmitted(db, last, RetryAssignment=None)
    db.commit()
    rows = _messages(db, "practice_sheet_tries_used")
    assert len(rows) == 2
    assert _params(rows[0])["attempt_count"] == "3" and _params(rows[0])["best_accuracy"] == "65"


# --- assessments ------------------------------------------------------------------


def test_an_assigned_assessment_is_sent_again_only_when_its_time_changes():
    db, _ = _world_on(generate=False)
    assignment = _assessment(db)
    learn.AssessmentScheduled(db, [assignment.id])
    learn.AssessmentScheduled(db, [assignment.id])
    db.commit()
    assert len(_messages(db, "assessment_assigned")) == 2
    params = _params(_messages(db, "assessment_assigned")[0])
    assert params["level"] == "Intermediate Level 3" and "22" in params["schedule"]
    assignment.scheduled_start_at = SUBMITTED + timedelta(days=3)
    db.commit()
    learn.AssessmentScheduled(db, [assignment.id])
    db.commit()
    assert len(_messages(db, "assessment_assigned")) == 4


def test_a_reattempt_says_which_attempt_it_is():
    db, _ = _world_on(generate=False)
    first = _assessment(db)
    second = _assessment(db, kind="RE_ATTEMPT", source=first.id)
    learn.AssessmentScheduled(db, [second.id])
    db.commit()
    rows = _messages(db, "assessment_reattempt_assigned")
    assert rows and _params(rows[0])["attempt_no"] == "2"
    assert _messages(db, "assessment_assigned") == []


def test_unscheduled_assessments_send_nothing():
    db, _ = _world_on(generate=False)
    assignment = _assessment(db, start=None)
    learn.AssessmentScheduled(db, [assignment.id])
    db.commit()
    assert _messages(db) == []


def test_assessment_results_cleared_and_not_cleared():
    db, _ = _world_on(generate=False)
    cleared = _graded(db, _assessment(db), result="CLEARED", percent=86.0, score=86.0, band="Excellent")
    learn.AssessmentResult(db, cleared)
    missed = _graded(db, _assessment(db), result="NEEDS_RE_ATTEMPT", percent=58.5, score=58.5)
    learn.AssessmentResult(db, missed)
    learn.AssessmentResult(db, missed)
    db.commit()
    good = _params(_messages(db, "assessment_cleared")[0])
    assert good["score"] == "86" and good["max_score"] == "100" and good["percent"] == "86" and good["result_band"] == "Excellent"
    bad = _messages(db, "assessment_not_cleared")
    assert len(bad) == 2 and _params(bad[0])["score"] == "58.5" and _params(bad[0])["percent"] == "58"


# --- mocks and promotions ---------------------------------------------------------


def test_a_mock_below_the_benchmark_is_sent_and_one_at_or_above_is_not():
    db, admin = _world_on(generate=False)
    assert outbox.GetSettings(db).mock_benchmark_percent == 70
    learn.MockSubmitted(db, _mock(db, percent=70.0, correct=70, score=70.0))
    low = _mock(db, percent=45.0, correct=40, score=45.0)
    learn.MockSubmitted(db, low)
    learn.MockSubmitted(db, low)
    db.commit()
    rows = _messages(db, "mock_below_benchmark")
    assert len(rows) == 2
    assert _params(rows[0]) == {**_params(rows[0]), "benchmark": "70", "mock_name": "Intermediate Level 3 Mock 2", "score": "45",
                                "max_score": "100", "percent": "45", "accuracy": "40"}


def test_the_benchmark_is_set_in_settings():
    db, admin = _world_on(generate=False)
    with pytest.raises(HTTPException) as caught:
        wa_admin.UpdateSettings(db, Fields={"mockBenchmarkPercent": 0}, Actor=admin)
    assert _code(caught) == "BENCHMARK_INVALID"
    assert wa_admin.UpdateSettings(db, Fields={"mockBenchmarkPercent": 50}, Actor=admin)["mockBenchmarkPercent"] == 50
    learn.MockSubmitted(db, _mock(db, percent=55.0))
    db.commit()
    assert _messages(db, "mock_below_benchmark") == []


def test_a_promotion_names_both_levels():
    db, _ = _world_on(generate=False)
    db.add(Level(id="lvl-im4", module_id="mod-im", level_code="IM-L4", level_name="Intermediate Level 4"))
    promotion = StudentLevelPromotion(student_id="s1", student_code="MP-S1", from_level_id="lvl-im3", from_level_code="IM-L3",
                                      to_level_id="lvl-im4", to_level_code="IM-L4", promoted_at=SUBMITTED,
                                      assessment_assignment_id=_assessment(db).id)
    db.add(promotion)
    db.commit()
    learn.LevelPromoted(db, promotion)
    db.commit()
    params = _params(_messages(db, "level_promoted")[0])
    assert params["old_level"] == "Intermediate Level 3" and params["new_level"] == "Intermediate Level 4" and params["date"]


# --- who never gets them -------------------------------------------------------------


def test_switched_off_templates_and_the_open_access_test_account_get_nothing():
    db, _ = _world_on(generate=False)
    row = outbox.GetSettings(db)
    switches = json.loads(row.template_switches_json)
    switches["mock_below_benchmark"] = False
    row.template_switches_json = json.dumps(switches)
    db.commit()
    learn.MockSubmitted(db, _mock(db, percent=20.0))
    db.commit()
    assert _messages(db) == []
    db.get(Student, "s1").student_code = "MP-ST-001"
    db.commit()
    learn.AssessmentResult(db, _graded(db, _assessment(db), result="CLEARED", percent=90.0, score=90.0))
    db.commit()
    assert _messages(db) == []


def test_a_whatsapp_problem_never_stops_the_learning_event(monkeypatch):
    db, _ = _world_on(generate=False)

    def boom(*args, **kwargs):
        raise RuntimeError("outbox down")

    monkeypatch.setattr(outbox, "Enqueue", boom)
    attempt = _graded(db, _assessment(db), result="CLEARED", percent=90.0, score=90.0)
    learn.AssessmentResult(db, attempt)  # no exception
    db.commit()
    assert db.get(AssessmentAttempt, attempt.id) is not None


def test_each_event_is_hooked_where_it_is_recorded():
    hooks = {
        "services/attempt_service.py": "WhatsAppPracticeSubmitted(",
        "services/assessment_notification_service.py": "WhatsAppAssessmentScheduled(",
        "services/assessment_engine_service.py": "WhatsAppAssessmentResult(",
        "services/competition_mock_attempt_service.py": "WhatsAppMockSubmitted(",
    }
    for path, call in hooks.items():
        assert call in (APP / path).read_text(encoding="utf-8"), path
    assert "WhatsAppLevelPromoted(" in (APP / "services/assessment_engine_service.py").read_text(encoding="utf-8")
