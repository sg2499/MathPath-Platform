#!/usr/bin/env python3
"""
One-time backfill for the teachers' and students' complaints of 18 Dec 2026
(Shailesh). The new rules (in the generators since the same release):

  - Skill Stacker, every IM level: the number given has 1-3 digits (decimal
    digits counted); where the total doubles (IM-L3, IM-L4) the answer never
    has more than 5 digits.
  - Skill Stacker, MM: the number given has 2-4 digits (decimal digits
    counted); bigger numbers are doubled fewer times so the answer never has
    more than 5 digits.
  - MM percentage ("Add/Less Percentage" and the % part of BODMAS): a base of
    at most 4 digits (decimal digits counted) times a one-digit percent, 1% to
    9% or a round ten (10% to 90%).
  - The Annual Competition is left exactly as it is (Shailesh: "leaave the
    annual competition"): its papers are never read or changed here.

Shailesh (18 Dec): "once all the fixes are in place we gotta backfill every
sheet where it is applicable and has not been started yet including
re-attempts assigned or the ones that are gonna be assigned. also for the
mocks and assessments everything would need to be backfilled wherever
applicable".

Practice sheets need nothing here: a sheet's questions -- re-attempts too --
are made when the student presses Start, from the sheet's live setup, which
the startup seed updates. This script only REPORTS a practice attempt still in
progress with old questions.

Mocks and assessments store their questions when the paper is made, so the
2 Dec 2026 rules (backfill_pm_l3_im_l1_teacher_rules.py) apply:

  1. A paper nobody has opened -> fixed in place. Only the old questions are
     swapped (same row ids, position, section and marks); everything else --
     title, code, waiting students, schedule -- stays exactly as it was.
  2. A paper some students finished while others are still waiting -> the
     waiting students get a corrected copy (a new mock, or a new published
     version of the assessment), and their assignments move to it. Finished
     students keep the original, untouched.
  3. A paper everyone has finished -> closed to new assignments (mock status
     CLOSED; assessment version paused). Nothing a student submitted changes.

Never touched: submitted attempts, answers, results, marks; a paper with an
attempt in progress (reported instead); an assessment a student is down to
sit on paper (the printed paper and key must still match; reported instead);
papers without old questions; Annual Competition papers (official and
practice).

Usage (from backend/, with the live backend's DATABASE_URL):
    python scripts/backfill_skill_stacker_percent_dec18.py --dry-run
    python scripts/backfill_skill_stacker_percent_dec18.py --apply

--dry-run is the default. Each paper is committed on its own; a failure rolls
back that one paper and the run carries on. Running it again finds nothing
left to do.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.models import (  # noqa: E402
    AssessmentAssignment,
    AssessmentAttempt,
    AssessmentBlueprint,
    AssessmentQuestion,
    AssessmentQuestionOption,
    AssessmentVersion,
    Attempt,
    CompetitionMockAssignment,
    CompetitionMockAttempt,
    CompetitionMockExam,
    CompetitionMockQuestion,
    CompetitionMockQuestionOption,
    GeneratedQuestion,
    Level,
    Module,
    Student,
)
from app.question_engine.im.config import IMConfig  # noqa: E402
from app.question_engine.im.generator import GenerateImQuestionSet  # noqa: E402
from app.question_engine.mm.config import MMConfig  # noqa: E402
from app.question_engine.mm.generator import GenerateMmQuestionSet  # noqa: E402
from app.question_engine.mm.operands import PERCENT_ONE_DIGIT_CHOICES  # noqa: E402
from app.question_engine.number_format import PlainNumberString  # noqa: E402
from app.services.assessment_engine_service import NextVersionNumber, QuestionText  # noqa: E402
from app.services.competition_mock_generation_service import _BuildMmCompetitionBodmasChallengeQuestion, _BuildMockCode, _StoreQuestionOptions  # noqa: E402
from app.services.mock_paper_scope import MOCK_CLOSED_STATUS, MockPaperCondition  # noqa: E402

TAG = "backfill20261218"
COPY_NOTE = "Corrected copy (2026-12-18): Skill Stacker and percentage sums brought under the 18 Dec rules."
FINISHED_MOCK = {"SUBMITTED", "AUTO_SUBMITTED", "COMPLETED", "EXPIRED", "LOCKED"}
# "1930 × 70%" (practice and assessment BODMAS) and "6300 - 12%" (the mock
# BODMAS challenge, which keeps its sum in question_text).
_PERCENT_TERM = re.compile(r"(\d+(?:\.\d+)?)\s*[×\-]\s*(\d+(?:\.\d+)?)%")
_ONE_DIGIT_PERCENTS = {Decimal(Value) for Value in PERCENT_ONE_DIGIT_CHOICES}

_MOCK_PLACEMENT_KEYS = {
    "competitionSectionKey", "competitionSectionNumber", "competitionSectionTitle",
    "competitionSectionDisplayTitle", "competitionSectionLocked", "competitionDifficultyProfile",
    "competitionConceptKey", "competitionConceptName", "competitionAllowedConceptFamily", "conceptName",
    "section_number", "section_title", "sourceQuestionNumber",
}
_ASSESSMENT_PLACEMENT_KEYS = {
    "questionMarks", "marksMode", "assessmentSectionKey", "assessmentSectionNumber",
    "assessmentSectionTitle", "levelWideAssessment", "randomizedAssessment",
}


# ---------------------------------------------------------------------------
# What counts as an old question
# ---------------------------------------------------------------------------


def _Loads(Raw: str | None, Default: Any) -> Any:
    try:
        Value = json.loads(Raw or "")
        return Value if Value is not None else Default
    except Exception:
        return Default


def Digits(Value: Any) -> int:
    """Digits as the student sees the number: whole and decimal digits,
    trailing decimal zeros dropped (40.50 -> 3)."""
    Number = Decimal(str(Value))
    Number = Number.to_integral_value() if Number == Number.to_integral_value() else Number.normalize()
    return len("".join(Character for Character in format(abs(Number), "f") if Character.isdigit()))


def _Decimal(Value: Any) -> Decimal | None:
    try:
        return Decimal(str(Value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def Family(ConceptFamily: str | None, ConceptTag: str | None, Metadata: dict[str, Any]) -> str:
    Text = " ".join(str(Part or "") for Part in (Metadata.get("concept_family"), Metadata.get("conceptFamily"), ConceptFamily, ConceptTag, Metadata.get("competitionAllowedConceptFamily"))).upper()
    for Name in ("SKILL_STACKER", "PERCENTAGE_ADD_LESS", "BODMAS"):
        if Name in Text:
            return Name
    return ""


def OldReason(LevelCode: str, FamilyName: str, Operands: Any, CorrectAnswer: Any, QuestionText: str | None = None) -> str | None:
    """Why a question breaks the 18 Dec rules, or None when it follows them."""
    Module_ = (LevelCode or "")[:2]
    if FamilyName == "SKILL_STACKER" and Module_ in {"IM", "MM"}:
        try:
            Given, Times = Decimal(str(Operands[0])), int(Decimal(str(Operands[1])))
        except (InvalidOperation, ValueError, TypeError, IndexError, KeyError):
            return None
        Answer = _Decimal(CorrectAnswer)
        if Module_ == "IM":
            if Digits(Given) > 3:
                return "skill stacker number over 3 digits"
            Doubling = Answer is not None and Answer != Given * Times
            if Doubling and Digits(Answer) > 5:
                return "skill stacker answer over 5 digits"
            return None
        if not 2 <= Digits(Given) <= 4:
            return "skill stacker number not 2-4 digits"
        if not 3 <= Times <= 12:
            return "skill stacker times outside 3-12"
        if Answer is not None and Digits(Answer) > 5:
            return "skill stacker answer over 5 digits"
        return None
    if Module_ != "MM":
        return None
    if FamilyName == "PERCENTAGE_ADD_LESS":
        try:
            Base, Percent = Decimal(str(Operands[0])), Decimal(str(Operands[1]))
        except (InvalidOperation, ValueError, TypeError, IndexError, KeyError):
            return None
        if Digits(Base) > 4:
            return "percentage base over 4 digits"
        if Percent not in _ONE_DIGIT_PERCENTS:
            return "percent not one digit"
        return None
    if FamilyName == "BODMAS":
        for Base, Percent in _PERCENT_TERM.findall(" ".join(str(Part) for Part in [*(Operands or []), QuestionText or ""])):
            if Digits(Base) > 4 or Decimal(Percent) not in _ONE_DIGIT_PERCENTS:
                return "BODMAS percent not one digit"
    return None


def _Signature(Operands: Any) -> tuple[str, ...]:
    return tuple(str(Part) for Part in (Operands or []))


# ---------------------------------------------------------------------------
# New questions, from the platform's own generators
# ---------------------------------------------------------------------------


def _Int(Value: Any, Default: int, Low: int, High: int) -> int:
    try:
        return max(Low, min(High, int(Value)))
    except (TypeError, ValueError):
        return Default


def _ImSkillStacker(LevelCode: str, Operands: Any, CorrectAnswer: Any, Metadata: dict[str, Any], Seed: str) -> dict[str, Any] | None:
    Given, Times = Decimal(str(Operands[0])), int(Decimal(str(Operands[1])))
    Answer = _Decimal(CorrectAnswer)
    Flags: dict[str, Any] = {"forceSingleSection": True}
    if Answer is not None and Answer == Given * Times:
        # The same add-it-N-times sum (IM-L1, IM-L2), now with a 1-3 digit number.
        Flags.update({"skillStackerLinear": True, "fixedTimes": Times, "addDigits": (1, 3)})
    elif LevelCode == "IM-L3":
        Flags.update({"fixedTimes": 10, "addRange": (1, 14)})
    Config = IMConfig(
        ModuleCode="IM", LevelCode=LevelCode,
        LessonNumber=_Int(Metadata.get("lesson_number"), 1, 1, 30), DpsNumber=_Int(Metadata.get("dps_number"), 1, 1, 5),
        DpsTitle="Skill Stacker (Visual)", LessonTitle=str(Metadata.get("lesson_title") or ""),
        QuestionCount=1, Seed=Seed, ConceptFamily="SKILL_STACKER", OperationFocus="REPEATED_DOUBLING",
        GeneratorConfig=Flags,
    )
    Questions = GenerateImQuestionSet(Config)
    return Questions[0] if Questions else None


def _MmQuestion(ConceptFamily: str, Lesson: int, DpsTitle: str, Position: int, Seed: str, Rng: random.Random) -> dict[str, Any] | None:
    Config = MMConfig(
        ModuleCode="MM", LevelCode="MM-L1", LessonNumber=Lesson, DpsNumber=Rng.randint(1, 5),
        DpsTitle=DpsTitle, LessonTitle=DpsTitle, QuestionCount=Position, Seed=Seed, ConceptFamily=ConceptFamily,
        GeneratorConfig={"forceSingleSection": True},
    )
    Questions = GenerateMmQuestionSet(Config)
    if not Questions:
        return None
    # The question at that position (some sections always make five).
    return Questions[Position - 1] if len(Questions) >= Position else Questions[-1]


def _MmSkillStacker(Operands: Any, Seed: str, Rng: random.Random) -> dict[str, Any] | None:
    # The old 10-50 pool climbed 10-22 / 23-38 / 39-50 by position; the new
    # pool climbs 2 / 3 / 4 digits the same way.
    Given = Decimal(str(Operands[0]))
    Position = 1 if Given <= 22 else 3 if Given <= 38 else 5
    return _MmQuestion("SKILL_STACKER", Rng.randint(1, 30), "Skill Stacker (Visual)", Position, Seed, Rng)


def _MmPercentage(Operators: Any, Metadata: dict[str, Any], Seed: str, Rng: random.Random) -> dict[str, Any] | None:
    Band = _Int(Metadata.get("lesson_band"), 0, 0, 6)
    Lesson = (Band - 1) * 5 + 1 if Band else _Int(Metadata.get("lesson_number"), 16, 1, 30)
    Less = len(Operators or []) > 1 and Operators[1] == "-%"
    Title = "Less Percentage (Visual)" if Less else "Add Percentage (Visual)"
    Position = _Int(Metadata.get("section_question_number"), 5, 1, 10)
    return _MmQuestion("PERCENTAGE_ADD_LESS", Lesson, Title, Position, Seed, Rng)


def _MmBodmas(Metadata: dict[str, Any], Seed: str, Rng: random.Random) -> dict[str, Any] | None:
    Lesson = _Int(Metadata.get("lesson_number"), 20, 1, 30)
    Position = _Int(Metadata.get("section_question_number"), 5, 1, 10)
    return _MmQuestion("BODMAS", Lesson, "BODMAS (Visual)", Position, Seed, Rng)


def NewQuestion(LevelCode: str, FamilyName: str, Operands: Any, Operators: Any, CorrectAnswer: Any, Metadata: dict[str, Any], Taken: set[tuple[str, ...]]) -> dict[str, Any]:
    for Retry in range(40):
        Seed = f"BACKFILL-2026-12-18-{LevelCode}-{FamilyName}-{uuid4().hex}-{Retry}"
        Rng = random.Random(Seed)
        if FamilyName == "SKILL_STACKER" and LevelCode.startswith("IM"):
            New = _ImSkillStacker(LevelCode, Operands, CorrectAnswer, Metadata, Seed)
        elif FamilyName == "SKILL_STACKER":
            New = _MmSkillStacker(Operands, Seed, Rng)
        elif FamilyName == "PERCENTAGE_ADD_LESS":
            New = _MmPercentage(Operators, Metadata, Seed, Rng)
        elif Metadata.get("competitionBodmasProfile"):
            # The mock's own BODMAS challenge, made again by the same builder.
            New = _BuildMmCompetitionBodmasChallengeQuestion(Seed=Seed, VariantIndex=Rng.randrange(6))
        else:
            New = _MmBodmas(Metadata, Seed, Rng)
        if not New:
            continue
        NewFamily = Family((New.get("metadata") or {}).get("concept_family"), None, New.get("metadata") or {})
        if NewFamily != FamilyName:
            continue
        if OldReason(LevelCode, FamilyName, New.get("operands"), New.get("correct_answer"), New.get("question_text")) is not None:
            continue
        Signature = _Signature(New.get("operands") or [New.get("question_text")])
        if Signature in Taken:
            continue
        Taken.add(Signature)
        return New
    raise RuntimeError(f"Could not generate a {FamilyName} question that follows the 18 Dec rules.")


# ---------------------------------------------------------------------------
# Writing a replacement into an existing row
# ---------------------------------------------------------------------------


def _MergedMetadata(Old: dict[str, Any], New: dict[str, Any], PlacementKeys: set[str], Reason: str) -> dict[str, Any]:
    Merged = dict(New)
    for Key, Value in Old.items():
        if Key in PlacementKeys or Key not in Merged:
            Merged[Key] = Value
    Merged[TAG] = f"replaced: {Reason}"
    return Merged


def ReplaceMockQuestion(Db, Row: CompetitionMockQuestion, New: dict[str, Any], Reason: str) -> None:
    Row.display_type = str(New.get("display_type") or Row.display_type or "VERTICAL")
    Row.question_text = New.get("question_text") if New.get("question_text") is not None else Row.question_text
    Row.operands_json = json.dumps(New.get("operands") or [])
    Row.operators_json = json.dumps(New.get("operators") or [])
    Row.correct_answer = PlainNumberString(New.get("correct_answer"))
    Row.explanation = New.get("explanation") or Row.explanation
    Row.seed = str(New.get("seed") or Row.seed or "")
    Row.metadata_json = json.dumps(_MergedMetadata(_Loads(Row.metadata_json, {}), New.get("metadata") or {}, _MOCK_PLACEMENT_KEYS, Reason))
    Db.query(CompetitionMockQuestionOption).filter(CompetitionMockQuestionOption.mock_question_id == Row.id).delete(synchronize_session=False)
    Db.flush()
    _StoreQuestionOptions(Db, Row, New.get("options") or [])


def ReplaceAssessmentQuestion(Db, Row: AssessmentQuestion, New: dict[str, Any], Reason: str) -> None:
    Operands = New.get("operands") or []
    # Same caption rule as GenerateAssessmentVersion.
    Text = New.get("question_text") if New.get("drill_operands") else (New.get("question_text") or QuestionText(Operands, New.get("operators")))
    Row.display_type = New.get("display_type") or Row.display_type or "VERTICAL"
    Row.question_text = Text
    Row.operands_json = json.dumps(Operands)
    Row.operators_json = json.dumps(New.get("operators") or [])
    Row.correct_answer = PlainNumberString(New.get("correct_answer"))
    Row.explanation = New.get("explanation") or Row.explanation
    Row.seed = str(New.get("seed") or Row.seed)
    Row.metadata_json = json.dumps(_MergedMetadata(_Loads(Row.metadata_json, {}), New.get("metadata") or {}, _ASSESSMENT_PLACEMENT_KEYS, Reason))
    Db.query(AssessmentQuestionOption).filter(AssessmentQuestionOption.assessment_question_id == Row.id).delete(synchronize_session=False)
    Db.flush()
    for Option in New.get("options") or []:
        Db.add(AssessmentQuestionOption(
            assessment_question_id=Row.id,
            option_label=Option.get("label"),
            option_value=PlainNumberString(Option.get("value")),
            is_correct=bool(Option.get("is_correct")),
            display_order=int(Option.get("display_order") or 0),
        ))


def _RowReason(LevelCode: str, Row: Any) -> tuple[str, str] | None:
    Metadata = _Loads(Row.metadata_json, {})
    Metadata = Metadata if isinstance(Metadata, dict) else {}
    FamilyName = Family(getattr(Row, "concept_family", None), getattr(Row, "concept_tag", None), Metadata)
    if not FamilyName:
        return None
    Reason = OldReason(LevelCode, FamilyName, _Loads(Row.operands_json, []), Row.correct_answer, Row.question_text)
    return (FamilyName, Reason) if Reason else None


def _FixRows(Db, Rows: list[Any], LevelCode: str, Replace) -> Counter:
    Done = Counter()
    Taken = {_Signature(_Loads(Row.operands_json, []) or [Row.question_text]) for Row in Rows}
    for Row in Rows:
        Found = _RowReason(LevelCode, Row)
        if not Found:
            continue
        FamilyName, Reason = Found
        Metadata = _Loads(Row.metadata_json, {})
        New = NewQuestion(LevelCode, FamilyName, _Loads(Row.operands_json, []), _Loads(Row.operators_json, []), Row.correct_answer, Metadata if isinstance(Metadata, dict) else {}, Taken)
        Replace(Db, Row, New, Reason)
        Done[Reason] += 1
    return Done


def _AffectedLevels(Db) -> list[Level]:
    Rows = Db.query(Level).all()
    return sorted((Row for Row in Rows if str(Row.level_code or "").startswith(("IM-", "MM-"))), key=lambda Row: Row.level_code)


# ---------------------------------------------------------------------------
# Mocks (regular mocks only; Annual Competition papers are never touched)
# ---------------------------------------------------------------------------


def _CopyMock(Db, Exam: CompetitionMockExam, ModuleRecord: Module, LevelRecord: Level) -> CompetitionMockExam:
    Config = _Loads(Exam.generation_config_json, {})
    if isinstance(Config, dict):
        Config = {**Config, "correctedCopyOf": Exam.id, "correctedCopyNote": COPY_NOTE}
    Copy = CompetitionMockExam(
        title=Exam.title,
        mock_code=_BuildMockCode(ModuleRecord.module_code, LevelRecord.level_code),
        module_id=Exam.module_id, level_id=Exam.level_id,
        competition_scope=Exam.competition_scope, difficulty_band=Exam.difficulty_band,
        total_questions=Exam.total_questions, total_marks=Exam.total_marks,
        marks_per_question=Exam.marks_per_question, duration_seconds=Exam.duration_seconds,
        status="DRAFT", instructions=Exam.instructions,
        syllabus_coverage_json=Exam.syllabus_coverage_json,
        generation_config_json=json.dumps(Config) if isinstance(Config, dict) else Exam.generation_config_json,
        created_by_user_id=Exam.created_by_user_id,
        published_by_user_id=Exam.published_by_user_id, published_at=Exam.published_at,
        is_active=True,
    )
    Db.add(Copy)
    Db.flush()
    for Row in Db.query(CompetitionMockQuestion).filter(CompetitionMockQuestion.mock_exam_id == Exam.id).order_by(CompetitionMockQuestion.question_number):
        NewRow = CompetitionMockQuestion(
            mock_exam_id=Copy.id, section_number=Row.section_number, section_title=Row.section_title,
            question_number=Row.question_number, display_type=Row.display_type, question_text=Row.question_text,
            operands_json=Row.operands_json, operators_json=Row.operators_json, correct_answer=Row.correct_answer,
            explanation=Row.explanation, difficulty=Row.difficulty, concept_family=Row.concept_family,
            concept_tag=Row.concept_tag, source_type=Row.source_type, source_reference_id=Row.source_reference_id,
            seed=Row.seed, marks=Row.marks, metadata_json=Row.metadata_json,
        )
        Db.add(NewRow)
        Db.flush()
        for Option in Db.query(CompetitionMockQuestionOption).filter(CompetitionMockQuestionOption.mock_question_id == Row.id).order_by(CompetitionMockQuestionOption.display_order):
            Db.add(CompetitionMockQuestionOption(
                mock_question_id=NewRow.id, option_label=Option.option_label, option_value=Option.option_value,
                is_correct=Option.is_correct, display_order=Option.display_order,
            ))
    Db.flush()
    return Copy


def _MockState(Db, Exam: CompetitionMockExam) -> dict[str, Any]:
    Assignments = Db.query(CompetitionMockAssignment).filter(CompetitionMockAssignment.mock_exam_id == Exam.id).all()
    Attempts = Db.query(CompetitionMockAttempt).filter(CompetitionMockAttempt.mock_exam_id == Exam.id).all()
    ByAssignment: dict[str, list[CompetitionMockAttempt]] = {}
    for Item in Attempts:
        ByAssignment.setdefault(Item.mock_assignment_id, []).append(Item)
    return {
        "attempts": len(Attempts),
        "inProgress": sum(1 for Item in Attempts if Item.status not in FINISHED_MOCK),
        "waiting": [A for A in Assignments if A.is_active and not ByAssignment.get(A.id)],
        "finished": sum(1 for A in Assignments if ByAssignment.get(A.id)),
    }


def _MockRows(Db, ExamId: str) -> list[CompetitionMockQuestion]:
    return Db.query(CompetitionMockQuestion).filter(CompetitionMockQuestion.mock_exam_id == ExamId).order_by(CompetitionMockQuestion.question_number).all()


def PhaseMocks(Db, Apply: bool, Out: list[str]) -> Counter:
    Totals = Counter()
    for LevelRecord in _AffectedLevels(Db):
        LevelCode = LevelRecord.level_code
        ModuleRecord = Db.get(Module, LevelRecord.module_id)
        Exams = (
            Db.query(CompetitionMockExam)
            .filter(CompetitionMockExam.level_id == LevelRecord.id, CompetitionMockExam.is_active == True)  # noqa: E712
            .filter(MockPaperCondition())
            .order_by(CompetitionMockExam.created_at)
            .all()
        )
        for Exam in Exams:
            Rows = _MockRows(Db, Exam.id)
            Old = Counter(Found[1] for Found in (_RowReason(LevelCode, Row) for Row in Rows) if Found)
            if not Old:
                continue
            Label = f"{LevelCode} mock '{Exam.title}' [{Exam.mock_code or Exam.id[:8]}]"
            Status = str(Exam.status or "").upper()
            if Status in {"ARCHIVED", MOCK_CLOSED_STATUS}:
                Out.append(f"  {Label}: already {Status.lower()}, left alone ({dict(Old)})")
                Totals["mocks already closed or archived"] += 1
                continue
            State = _MockState(Db, Exam)
            if State["inProgress"]:
                Out.append(f"  {Label}: {State['inProgress']} attempt(s) in progress -- left alone, run again later ({dict(Old)})")
                Totals["mocks with attempts in progress"] += 1
                continue
            try:
                if State["attempts"] == 0:
                    Done = _FixRows(Db, Rows, LevelCode, ReplaceMockQuestion)
                    Out.append(f"  {Label}: nobody has opened it -> FIX IN PLACE: {dict(Done)}" + (f"; {len(State['waiting'])} waiting student(s) keep it" if State["waiting"] else ""))
                    Totals["mocks fixed in place"] += 1
                    Totals["mock questions replaced"] += sum(Done.values())
                elif State["waiting"]:
                    Copy = _CopyMock(Db, Exam, ModuleRecord, LevelRecord)
                    Done = _FixRows(Db, _MockRows(Db, Copy.id), LevelCode, ReplaceMockQuestion)
                    Codes = []
                    for Assignment in State["waiting"]:
                        Assignment.mock_exam_id = Copy.id
                        StudentRecord = Db.get(Student, Assignment.student_id)
                        Codes.append(StudentRecord.student_code if StudentRecord else Assignment.student_id)
                    Exam.status = MOCK_CLOSED_STATUS
                    Out.append(
                        f"  {Label}: {State['finished']} finished, {len(State['waiting'])} waiting -> CORRECTED COPY [{Copy.mock_code}] {dict(Done)} "
                        f"for {', '.join(Codes)}; original CLOSED to new assignments"
                    )
                    Totals["mock copies made"] += 1
                    Totals["students moved to a mock copy"] += len(Codes)
                    Totals["mock questions replaced"] += sum(Done.values())
                    Totals["mocks closed"] += 1
                else:
                    Exam.status = MOCK_CLOSED_STATUS
                    Out.append(f"  {Label}: everyone finished ({State['finished']}) -> CLOSED to new assignments ({dict(Old)} old questions kept as history)")
                    Totals["mocks closed"] += 1
                if Apply:
                    Db.commit()
                else:
                    Db.rollback()
            except Exception as Exc:  # one paper failing never stops the rest
                Db.rollback()
                Out.append(f"  {Label}: FAILED, nothing changed for this paper: {Exc}")
                Totals["failures"] += 1
    return Totals


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------


def _CopyAssessmentVersion(Db, Version: AssessmentVersion) -> AssessmentVersion:
    Now = datetime.now(timezone.utc)
    Copy = AssessmentVersion(
        blueprint_id=Version.blueprint_id, version_number=NextVersionNumber(Db, Version.blueprint_id),
        status="PUBLISHED", generation_mode=Version.generation_mode,
        seed=f"{Version.seed or ''}-CORRECTED-20261218",
        total_questions=Version.total_questions, total_marks=Version.total_marks,
        marks_per_question=Version.marks_per_question, duration_seconds=Version.duration_seconds,
        generated_by_user_id=Version.generated_by_user_id, published_by_user_id=Version.published_by_user_id,
        generated_at=Now, published_at=Now, is_active=True,
    )
    Db.add(Copy)
    Db.flush()
    for Row in Db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_version_id == Version.id).order_by(AssessmentQuestion.question_number):
        NewRow = AssessmentQuestion(
            assessment_version_id=Copy.id, lesson_id=Row.lesson_id, question_number=Row.question_number,
            lesson_question_number=Row.lesson_question_number, display_type=Row.display_type,
            question_text=Row.question_text, operands_json=Row.operands_json, operators_json=Row.operators_json,
            correct_answer=Row.correct_answer, explanation=Row.explanation, difficulty=Row.difficulty,
            concept_tag=Row.concept_tag, marks=Row.marks, source_type=Row.source_type,
            source_reference_id=Row.source_reference_id, seed=Row.seed, metadata_json=Row.metadata_json,
        )
        Db.add(NewRow)
        Db.flush()
        for Option in Db.query(AssessmentQuestionOption).filter(AssessmentQuestionOption.assessment_question_id == Row.id).order_by(AssessmentQuestionOption.display_order):
            Db.add(AssessmentQuestionOption(
                assessment_question_id=NewRow.id, option_label=Option.option_label, option_value=Option.option_value,
                is_correct=Option.is_correct, display_order=Option.display_order,
            ))
    Db.flush()
    return Copy


def _AssessmentRows(Db, VersionId: str) -> list[AssessmentQuestion]:
    return Db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_version_id == VersionId).order_by(AssessmentQuestion.question_number).all()


def PhaseAssessments(Db, Apply: bool, Out: list[str]) -> Counter:
    Totals = Counter()
    for LevelRecord in _AffectedLevels(Db):
        LevelCode = LevelRecord.level_code
        Versions = (
            Db.query(AssessmentVersion, AssessmentBlueprint)
            .join(AssessmentBlueprint, AssessmentVersion.blueprint_id == AssessmentBlueprint.id)
            .filter(AssessmentBlueprint.level_id == LevelRecord.id, AssessmentVersion.status.in_(["PUBLISHED", "PREVIEW"]))
            .order_by(AssessmentBlueprint.title, AssessmentVersion.version_number)
            .all()
        )
        for Version, Blueprint in Versions:
            Rows = _AssessmentRows(Db, Version.id)
            Old = Counter(Found[1] for Found in (_RowReason(LevelCode, Row) for Row in Rows) if Found)
            if not Old:
                continue
            Label = f"{LevelCode} assessment '{Blueprint.title}' v{Version.version_number} ({Version.status.lower()})"
            Attempts = Db.query(AssessmentAttempt).filter(AssessmentAttempt.assessment_version_id == Version.id).all()
            InProgress = sum(1 for Item in Attempts if Item.status == "IN_PROGRESS")
            Assignments = Db.query(AssessmentAssignment).filter(AssessmentAssignment.assessment_version_id == Version.id).all()
            Started = {Item.assessment_assignment_id for Item in Attempts}
            Waiting = [A for A in Assignments if A.is_active and A.id not in Started]
            if Version.status == "PUBLISHED" and not Version.is_active and not Waiting:
                Out.append(f"  {Label}: already paused, left alone ({dict(Old)})")
                Totals["versions already paused"] += 1
                continue
            if InProgress:
                Out.append(f"  {Label}: {InProgress} attempt(s) in progress -- left alone, run again later ({dict(Old)})")
                Totals["versions with attempts in progress"] += 1
                continue
            OnPaper = [A for A in Waiting if str(getattr(A, "sitting_mode", "") or "").upper() == "PAPER"]
            if OnPaper:
                # A printed paper may already be in class (or written, marks
                # not yet entered): its questions and key must stay as printed.
                Out.append(f"  {Label}: {len(OnPaper)} student(s) sitting it on paper -- left alone so the printed paper and its key still match ({dict(Old)})")
                Totals["versions left for paper sittings"] += 1
                continue
            try:
                if not Attempts:
                    Done = _FixRows(Db, Rows, LevelCode, ReplaceAssessmentQuestion)
                    Out.append(f"  {Label}: nobody has opened it -> FIX IN PLACE: {dict(Done)}" + (f"; {len(Waiting)} waiting student(s) keep it" if Waiting else ""))
                    Totals["assessment versions fixed in place"] += 1
                    Totals["assessment questions replaced"] += sum(Done.values())
                elif Waiting:
                    Copy = _CopyAssessmentVersion(Db, Version)
                    Done = _FixRows(Db, _AssessmentRows(Db, Copy.id), LevelCode, ReplaceAssessmentQuestion)
                    Codes = []
                    for Assignment in Waiting:
                        Assignment.assessment_version_id = Copy.id
                        StudentRecord = Db.get(Student, Assignment.student_id)
                        Codes.append(StudentRecord.student_code if StudentRecord else Assignment.student_id)
                    Version.is_active = False
                    Out.append(
                        f"  {Label}: {len(Started)} finished, {len(Waiting)} waiting -> CORRECTED COPY v{Copy.version_number} {dict(Done)} "
                        f"for {', '.join(Codes)}; old version paused"
                    )
                    Totals["assessment copies made"] += 1
                    Totals["students moved to an assessment copy"] += len(Codes)
                    Totals["assessment questions replaced"] += sum(Done.values())
                    Totals["assessment versions paused"] += 1
                else:
                    Version.is_active = False
                    Out.append(f"  {Label}: everyone finished -> PAUSED ({dict(Old)} old questions kept as history)")
                    Totals["assessment versions paused"] += 1
                if Apply:
                    Db.commit()
                else:
                    Db.rollback()
            except Exception as Exc:
                Db.rollback()
                Out.append(f"  {Label}: FAILED, nothing changed for this paper: {Exc}")
                Totals["failures"] += 1
    return Totals


# ---------------------------------------------------------------------------
# Practice sheets: report only
# ---------------------------------------------------------------------------


def PhaseSheets(Db, Out: list[str]) -> Counter:
    Totals = Counter()
    Levels = {Row.id: Row.level_code for Row in _AffectedLevels(Db)}
    if not Levels:
        return Totals
    from app.models.models import DPS, Lesson

    Running = Db.query(Attempt).filter(Attempt.status == "IN_PROGRESS").all()
    for Item in Running:
        DpsRecord = Db.get(DPS, Item.dps_id)
        LessonRecord = Db.get(Lesson, DpsRecord.lesson_id) if DpsRecord else None
        LevelCode = Levels.get(LessonRecord.level_id) if LessonRecord else None
        if not LevelCode or not Item.question_set_id:
            continue
        Rows = Db.query(GeneratedQuestion).filter(GeneratedQuestion.question_set_id == Item.question_set_id).all()
        Old = Counter(Found[1] for Found in (_RowReason(LevelCode, Row) for Row in Rows) if Found)
        if Old:
            StudentRecord = Db.get(Student, Item.student_id)
            Out.append(f"  {LevelCode} sheet '{getattr(DpsRecord, 'dps_title', '')}' in progress for {StudentRecord.student_code if StudentRecord else Item.student_id}: {dict(Old)} -- left alone (it finishes with the questions it started with)")
            Totals["sheets in progress with old questions"] += 1
    return Totals


def Run(Db, Apply: bool) -> tuple[list[str], Counter]:
    Out = [f"Backfill 18 Dec 2026 ({'APPLY' if Apply else 'DRY RUN: nothing is saved'})", "", "Practice sheets (questions are made at Start; nothing to change):"]
    Sheets = PhaseSheets(Db, Out)
    if not Sheets:
        Out.append("  none in progress with old questions")
    Out += ["", "Mocks (Annual Competition papers are never touched):"]
    Mocks = PhaseMocks(Db, Apply, Out)
    if not Mocks:
        Out.append("  none with old questions")
    Out += ["", "Assessments:"]
    Assessments = PhaseAssessments(Db, Apply, Out)
    if not Assessments:
        Out.append("  none with old questions")
    Totals = Sheets + Mocks + Assessments
    Out += ["", "Totals:"] + ([f"  {Key}: {Value}" for Key, Value in Totals.items()] or ["  nothing to do"])
    if not Apply:
        Out.append("Dry run: nothing was saved. Run again with --apply.")
    return Out, Totals


def main() -> None:
    Parser = argparse.ArgumentParser()
    Group = Parser.add_mutually_exclusive_group()
    Group.add_argument("--dry-run", action="store_true")
    Group.add_argument("--apply", action="store_true")
    Args = Parser.parse_args()
    from app.database import SessionLocal

    Db = SessionLocal()
    try:
        for Line in Run(Db, Apply=bool(Args.apply))[0]:
            print(Line, flush=True)
    finally:
        Db.close()


if __name__ == "__main__":
    main()
