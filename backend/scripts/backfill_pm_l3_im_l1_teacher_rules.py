#!/usr/bin/env python3
"""
One-time backfill for the teachers' feedback of 1 Dec 2026 (shipped in #659):

  - PM Level 3: no division sums ("3D / 1D Division", concept family
    PM_L3_DIVISION). Mock Section 4 is "BODMAS" only.
  - IM Level 1: Skill Stacker adds a 2- or 3-digit number 5 to 10 times.

Practice sheets need nothing here: a sheet's questions are made when the
student presses Start, from the sheet's live setup, which the startup seed
already updated. This script only REPORTS any practice attempt still in
progress with old questions (there were none on 2 Dec).

Mocks and assessments store their questions when the paper is made, so the
ones made before #659 still hold old questions. Shailesh's decisions (2 Dec):

  1. A paper nobody has opened -> fixed in place. Only the old questions are
     swapped (same row ids, same position, section and marks); everything
     else about the paper -- title, code, waiting students, schedule --
     stays exactly as it was.
  2. A paper some students finished while others are still waiting -> the
     waiting students get a corrected copy (a new mock, or a new published
     version of the assessment), and their assignments move to it. Finished
     students keep the original, untouched.
  3. A paper everyone has finished -> closed to new assignments. A mock gets
     status CLOSED (it stays on every page with its results; it just can't
     be assigned again). An assessment version is paused, the platform's own
     "available / paused" switch. Nothing a student submitted is changed.

Never touched: submitted attempts, answers, results, marks; a paper with an
attempt still in progress (reported instead); papers without old questions.

Usage (from backend/, with the live backend's DATABASE_URL):
    python scripts/backfill_pm_l3_im_l1_teacher_rules.py --dry-run
    python scripts/backfill_pm_l3_im_l1_teacher_rules.py --apply

--dry-run is the default. Each paper is committed on its own; a failure rolls
back that one paper and the run carries on. Running it again finds nothing
left to do: fixed papers and copies follow the rules, and closed or paused
papers are skipped.
"""
from __future__ import annotations

import argparse
import json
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
    CompetitionEventAttempt,
    CompetitionEventLevelPaper,
    CompetitionMockAssignment,
    CompetitionMockAttempt,
    CompetitionMockExam,
    CompetitionMockQuestion,
    CompetitionMockQuestionOption,
    DPS,
    DPSSection,
    GeneratedQuestion,
    Lesson,
    Level,
    Module,
    Student,
)
from app.question_engine.number_format import PlainNumberString  # noqa: E402
from app.services.assessment_engine_service import (  # noqa: E402
    ImSectionRegistryConfig,
    NextVersionNumber,
    QuestionText,
    SectionWiseLevelConfig,
    _GenerateImAssessmentBatch,
)
from app.services.competition_mock_generation_service import (  # noqa: E402
    _BuildMockCode,
    _DecorateCompetitionSectionQuestion,
    _GenerateImCompetitionConceptBatch,
    _ImCompetitionLevelConfig,
    _QuestionConceptKey,
    _StoreQuestionOptions,
)
from app.services.mock_paper_scope import MOCK_CLOSED_STATUS, IsAnnualCompetitionPaper  # noqa: E402
from app.services.pm_competition_mock_generation_service import (  # noqa: E402
    PmCompetitionLevelConfig,
    _pm_l3_fill_concept,
    _pm_l3_question_signature,
)

LEVEL_CODES = ("PM-L3", "IM-L1")
SKILL_STACKER = "SKILL_STACKER"
ADD_MIN, ADD_MAX = 10, 999
TIMES_MIN, TIMES_MAX = 5, 10
_PM_L3_DIVISION = re.compile(r"PM_L3_DIVISION(?!_BODMAS)")
OLD_SECTION_4 = "Division & BODMAS"
NEW_SECTION_4 = "BODMAS"
FINISHED_MOCK = {"SUBMITTED", "AUTO_SUBMITTED", "COMPLETED", "EXPIRED", "LOCKED"}
COPY_NOTE = "Corrected copy (2026-12-02): old questions replaced under the 1 Dec teacher rules."

# Metadata keys that place a question in its paper. They are kept from the old
# row so a replacement sits exactly where the old question was.
_MOCK_PLACEMENT_KEYS = {
    "competitionSectionKey", "competitionSectionNumber", "competitionSectionTitle",
    "competitionSectionDisplayTitle", "competitionSectionLocked", "competitionDifficultyProfile",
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


def SkillStackerFollowsRule(Operands: Any, CorrectAnswer: Any = None) -> bool:
    """True when a Skill Stacker sum adds a whole 2- or 3-digit number 5 to
    10 times (and, when given, the answer is that number times the times)."""
    try:
        AddValue = Decimal(str(Operands[0]))
        Times = Decimal(str(Operands[1]))
    except (InvalidOperation, IndexError, TypeError, KeyError):
        return False
    if AddValue != AddValue.to_integral_value() or Times != Times.to_integral_value():
        return False
    if not (ADD_MIN <= AddValue <= ADD_MAX and TIMES_MIN <= Times <= TIMES_MAX):
        return False
    if CorrectAnswer is not None:
        try:
            return Decimal(str(CorrectAnswer)) == AddValue * Times
        except InvalidOperation:
            return False
    return True


def OldQuestionKind(LevelCode: str, ConceptText: str, OperandsJson: str | None) -> str | None:
    """'DIVISION' for a PM-L3 division sum, 'SKILL_STACKER' for an IM-L1
    Skill Stacker sum outside the new rule, else None."""
    ConceptText = ConceptText or ""
    if LevelCode == "PM-L3":
        return "DIVISION" if _PM_L3_DIVISION.search(ConceptText) else None
    if LevelCode == "IM-L1" and SKILL_STACKER in ConceptText:
        return None if SkillStackerFollowsRule(_Loads(OperandsJson, [])) else "SKILL_STACKER"
    return None


def _MockConceptText(Row: CompetitionMockQuestion) -> str:
    return " ".join(str(Part or "") for Part in (Row.concept_family, Row.concept_tag, Row.metadata_json))


def _AssessmentConceptText(Row: AssessmentQuestion) -> str:
    return " ".join(str(Part or "") for Part in (Row.concept_tag, Row.metadata_json))


# ---------------------------------------------------------------------------
# New questions, from the platform's own generators
# ---------------------------------------------------------------------------


def _SkillStackerSpec(Pools: dict[str, list[dict[str, Any]]], PreferredKey: str | None) -> tuple[str, dict[str, Any]]:
    Keys = ([PreferredKey] if PreferredKey in Pools else []) + [Key for Key in Pools if Key != PreferredKey]
    for Key in Keys:
        for Spec in Pools.get(Key) or []:
            if Spec.get("conceptFamily") == SKILL_STACKER:
                return Key, Spec
    raise RuntimeError("No Skill Stacker entry in the IM-L1 section registry.")


def _CheckedSkillStacker(Question: dict[str, Any], Taken: set[tuple[str, str]]) -> bool:
    Operands = Question.get("operands") or []
    if not SkillStackerFollowsRule(Operands, Question.get("correct_answer")):
        return False
    Signature = (str(Operands[0]), str(Operands[1]))
    if Signature in Taken:
        return False
    Taken.add(Signature)
    return True


def NewMockSkillStacker(ModuleRecord: Module, LevelRecord: Level, OldMetadata: dict[str, Any], Taken: set[tuple[str, str]]) -> dict[str, Any]:
    LevelConfig = _ImCompetitionLevelConfig(LevelRecord)
    SectionKey, Spec = _SkillStackerSpec(LevelConfig["sectionConceptPools"], OldMetadata.get("competitionSectionKey"))
    SectionDefinition = next(Row for Row in LevelConfig["sectionDefinitions"] if Row["key"] == SectionKey)
    DisplayNumber = int(OldMetadata.get("competitionSectionNumber") or SectionDefinition["number"])
    for Retry in range(40):
        Batch = _GenerateImCompetitionConceptBatch(
            ModuleRecord=ModuleRecord, LevelRecord=LevelRecord, LessonRecord=None,
            SectionDefinition=SectionDefinition, ConceptSpec=Spec, RequiredCount=1,
            Seed=f"BACKFILL-2026-12-02-IM-L1-SS-{uuid4().hex}-{Retry}",
        )
        if Batch and _CheckedSkillStacker(Batch[0], Taken):
            Question = dict(Batch[0])
            Metadata = dict(Question.get("metadata") or {})
            Metadata.update({
                "competitionConceptKey": Spec["title"], "competitionConceptName": Spec["title"],
                "competitionAllowedConceptFamily": Spec["conceptFamily"], "conceptName": Spec["title"],
            })
            Question["metadata"] = Metadata
            return _DecorateCompetitionSectionQuestion(Question, SectionKey, SectionDefinition, DisplayNumber)
    raise RuntimeError("Could not generate a Skill Stacker question that follows the rule.")


def NewAssessmentSkillStacker(LevelRecord: Level, OldMetadata: dict[str, Any], Taken: set[tuple[str, str]]) -> dict[str, Any]:
    Registry = SectionWiseLevelConfig("IM", LevelRecord)
    SectionKey, Spec = _SkillStackerSpec(Registry["sectionConceptPools"], OldMetadata.get("assessmentSectionKey"))
    SectionDefinition = next(Row for Row in Registry["sectionDefinitions"] if Row["key"] == SectionKey)
    for Retry in range(40):
        Config = ImSectionRegistryConfig(LevelRecord, SectionDefinition, Spec, 1, f"BACKFILL-2026-12-02-IM-L1-ASSESS-SS-{uuid4().hex}-{Retry}")
        Batch = _GenerateImAssessmentBatch(Config, 1)
        if Batch and _CheckedSkillStacker(Batch[0], Taken):
            return dict(Batch[0])
    raise RuntimeError("Could not generate a Skill Stacker assessment question that follows the rule.")


def NewPmL3Bodmas(LevelRecord: Level, OldMetadata: dict[str, Any], SectionTitle: str, Taken: set[tuple]) -> dict[str, Any]:
    LevelConfig = PmCompetitionLevelConfig(LevelRecord)
    SectionKey = "PM_L3_DIVISION_BODMAS"
    Spec = next(Entry for Entry in LevelConfig["sectionConceptPools"][SectionKey] if Entry.get("conceptFamily") == "BODMAS")
    DisplayNumber = int(OldMetadata.get("competitionSectionNumber") or OldMetadata.get("section_number") or 4)
    Accepted = _pm_l3_fill_concept(Spec, 1, Taken, SectionKey, SectionTitle, DisplayNumber)
    if not Accepted or (Accepted[0].get("metadata") or {}).get("concept_family") != "BODMAS":
        raise RuntimeError("Could not generate a PM-L3 BODMAS question.")
    return Accepted[0]


# ---------------------------------------------------------------------------
# Writing a replacement into an existing row
# ---------------------------------------------------------------------------


def _NewSectionTitle(Title: str | None) -> str | None:
    return Title.replace(OLD_SECTION_4, NEW_SECTION_4) if Title and OLD_SECTION_4 in Title else Title


def _MergedMetadata(Old: dict[str, Any], New: dict[str, Any], PlacementKeys: set[str]) -> dict[str, Any]:
    Merged = dict(New)
    for Key, Value in Old.items():
        if Key in PlacementKeys or Key not in Merged:
            Merged[Key] = Value
    return Merged


def ReplaceMockQuestion(Db, Row: CompetitionMockQuestion, New: dict[str, Any], Kind: str) -> None:
    OldMetadata = _Loads(Row.metadata_json, {})
    Metadata = _MergedMetadata(OldMetadata, New.get("metadata") or {}, _MOCK_PLACEMENT_KEYS)
    if Kind == "DIVISION":
        # The question is now BODMAS: its concept labels come from the new
        # question, its place in the paper stays.
        for Key in ("competitionConceptKey", "competitionConceptName", "competitionAllowedConceptFamily", "conceptName", "concept_family"):
            if Key in (New.get("metadata") or {}):
                Metadata[Key] = New["metadata"][Key]
    Metadata["backfill20261202"] = f"replaced old {Kind.lower().replace('_', ' ')} question"
    Row.display_type = str(New.get("display_type") or Row.display_type or "VERTICAL")
    Row.question_text = New.get("question_text")
    Row.operands_json = json.dumps(New.get("operands") or [])
    Row.operators_json = json.dumps(New.get("operators") or [])
    Row.correct_answer = PlainNumberString(New.get("correct_answer"))
    Row.explanation = New.get("explanation") or Row.explanation
    Row.seed = str(New.get("seed") or Row.seed or "")
    if Kind == "DIVISION":
        Row.concept_family = str((New.get("metadata") or {}).get("concept_family") or "BODMAS")[:100]
        Row.concept_tag = _QuestionConceptKey(New, "BODMAS")[:100]
    Row.metadata_json = json.dumps(Metadata)
    Db.query(CompetitionMockQuestionOption).filter(CompetitionMockQuestionOption.mock_question_id == Row.id).delete(synchronize_session=False)
    Db.flush()
    _StoreQuestionOptions(Db, Row, New.get("options") or [])


def ReplaceAssessmentQuestion(Db, Row: AssessmentQuestion, New: dict[str, Any]) -> None:
    OldMetadata = _Loads(Row.metadata_json, {})
    Metadata = _MergedMetadata(OldMetadata, New.get("metadata") or {}, _ASSESSMENT_PLACEMENT_KEYS)
    Metadata["backfill20261202"] = "replaced old skill stacker question"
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
    Row.metadata_json = json.dumps(Metadata)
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


def _RenameSection4(Row: CompetitionMockQuestion) -> bool:
    Changed = False
    if Row.section_title and OLD_SECTION_4 in Row.section_title:
        Row.section_title = _NewSectionTitle(Row.section_title)
        Changed = True
    Metadata = _Loads(Row.metadata_json, None)
    if isinstance(Metadata, dict):
        for Key in ("competitionSectionTitle", "competitionSectionDisplayTitle", "section_title", "sectionTitle"):
            if isinstance(Metadata.get(Key), str) and OLD_SECTION_4 in Metadata[Key]:
                Metadata[Key] = _NewSectionTitle(Metadata[Key])
                Changed = True
        if Changed:
            Row.metadata_json = json.dumps(Metadata)
    return Changed


def _FixCoverageJson(Raw: str | None) -> str | None:
    """Section 4's title in a PM-L3 mock's stored coverage, and its division
    count folded into BODMAS, so the Coverage Check matches the questions."""
    Data = _Loads(Raw, None)
    if Data is None:
        return Raw

    def Walk(Node: Any) -> Any:
        if isinstance(Node, dict):
            Node = {Key: Walk(Value) for Key, Value in Node.items()}
            Concepts = Node.get("concepts")
            if isinstance(Concepts, list) and any(isinstance(C, dict) and "Division" in str(C.get("conceptName") or "") for C in Concepts):
                Kept: list[dict[str, Any]] = []
                Moved = Counter()
                for Concept in Concepts:
                    if isinstance(Concept, dict) and "Division" in str(Concept.get("conceptName") or ""):
                        for Field in ("selectedQuestionCount", "availableQuestionCount"):
                            Moved[Field] += int(Concept.get(Field) or 0)
                    else:
                        Kept.append(Concept)
                Bodmas = next((C for C in Kept if isinstance(C, dict) and str(C.get("conceptName") or "") == "BODMAS"), None)
                if Bodmas is None:
                    Bodmas = {"conceptName": "BODMAS", "selectedQuestionCount": 0, "availableQuestionCount": 0}
                    Kept.append(Bodmas)
                for Field, Count in Moved.items():
                    Bodmas[Field] = int(Bodmas.get(Field) or 0) + Count
                Node["concepts"] = Kept
            return Node
        if isinstance(Node, list):
            return [Walk(Item) for Item in Node]
        if isinstance(Node, str) and OLD_SECTION_4 in Node:
            return Node.replace(OLD_SECTION_4, NEW_SECTION_4)
        return Node

    return json.dumps(Walk(Data))


# ---------------------------------------------------------------------------
# Mocks
# ---------------------------------------------------------------------------


def _FixMockQuestions(Db, Exam: CompetitionMockExam, Rows: list[CompetitionMockQuestion], LevelRecord: Level, ModuleRecord: Module) -> Counter:
    Done = Counter()
    TakenSs = {(str(O[0]), str(O[1])) for O in (_Loads(R.operands_json, []) for R in Rows) if len(O) >= 2}
    TakenPm: set[tuple] = set()
    for Row in Rows:
        Kind = OldQuestionKind(LevelRecord.level_code, _MockConceptText(Row), Row.operands_json)
        if Kind is None:
            continue
        OldMetadata = _Loads(Row.metadata_json, {})
        if Kind == "SKILL_STACKER":
            New = NewMockSkillStacker(ModuleRecord, LevelRecord, OldMetadata, TakenSs)
        else:
            New = NewPmL3Bodmas(LevelRecord, OldMetadata, _NewSectionTitle(Row.section_title) or "Section 4 - BODMAS", TakenPm)
        ReplaceMockQuestion(Db, Row, New, Kind)
        Done[Kind] += 1
    if LevelRecord.level_code == "PM-L3":
        Done["section titles renamed"] += sum(1 for Row in Rows if _RenameSection4(Row))
        for Field in ("syllabus_coverage_json", "generation_config_json"):
            Before = getattr(Exam, Field)
            After = _FixCoverageJson(Before)
            if After != Before:
                setattr(Exam, Field, After)
                Done["coverage updated"] += 1
    return Done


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
    if IsAnnualCompetitionPaper(Exam):
        PaperIds = [Row.id for Row in Db.query(CompetitionEventLevelPaper.id).filter(CompetitionEventLevelPaper.mock_exam_id == Exam.id)]
        Opened = Db.query(CompetitionEventAttempt).filter(CompetitionEventAttempt.level_paper_id.in_(PaperIds)).count() if PaperIds else 0
        return {"annual": True, "linkedPapers": len(PaperIds), "attempts": Opened, "inProgress": 0, "waiting": [], "finished": 0}
    Assignments = Db.query(CompetitionMockAssignment).filter(CompetitionMockAssignment.mock_exam_id == Exam.id).all()
    Attempts = Db.query(CompetitionMockAttempt).filter(CompetitionMockAttempt.mock_exam_id == Exam.id).all()
    ByAssignment: dict[str, list[CompetitionMockAttempt]] = {}
    for Item in Attempts:
        ByAssignment.setdefault(Item.mock_assignment_id, []).append(Item)
    Waiting = [A for A in Assignments if A.is_active and not ByAssignment.get(A.id)]
    return {
        "annual": False,
        "attempts": len(Attempts),
        "inProgress": sum(1 for Item in Attempts if Item.status not in FINISHED_MOCK),
        "waiting": Waiting,
        "finished": sum(1 for A in Assignments if ByAssignment.get(A.id)),
    }


def PhaseMocks(Db, Apply: bool, Out: list[str]) -> Counter:
    Totals = Counter()
    Levels = {L.level_code: L for L in Db.query(Level).filter(Level.level_code.in_(LEVEL_CODES))}
    for LevelCode in LEVEL_CODES:
        LevelRecord = Levels.get(LevelCode)
        if not LevelRecord:
            continue
        ModuleRecord = Db.get(Module, LevelRecord.module_id)
        Exams = (
            Db.query(CompetitionMockExam)
            .filter(CompetitionMockExam.level_id == LevelRecord.id, CompetitionMockExam.is_active == True)  # noqa: E712
            .order_by(CompetitionMockExam.created_at)
            .all()
        )
        for Exam in Exams:
            Rows = Db.query(CompetitionMockQuestion).filter(CompetitionMockQuestion.mock_exam_id == Exam.id).order_by(CompetitionMockQuestion.question_number).all()
            Old = Counter(K for K in (OldQuestionKind(LevelCode, _MockConceptText(R), R.operands_json) for R in Rows) if K)
            OldTitles = sum(1 for R in Rows if R.section_title and OLD_SECTION_4 in R.section_title)
            if not Old and not OldTitles:
                continue
            Label = f"{LevelCode} mock '{Exam.title}' [{Exam.mock_code or Exam.id[:8]}]"
            Status = str(Exam.status or "").upper()
            if Status in {"ARCHIVED", MOCK_CLOSED_STATUS}:
                Out.append(f"  {Label}: already {Status.lower()}, left alone ({dict(Old)})")
                Totals["mocks already closed or archived"] += 1
                continue
            State = _MockState(Db, Exam)
            if State["annual"] and State["attempts"]:
                Out.append(f"  {Label}: Annual Competition paper already opened by students -- left alone ({dict(Old)})")
                Totals["annual papers left alone"] += 1
                continue
            if State["inProgress"]:
                Out.append(f"  {Label}: {State['inProgress']} attempt(s) in progress -- left alone, run again later ({dict(Old)})")
                Totals["mocks with attempts in progress"] += 1
                continue
            try:
                if State["attempts"] == 0:
                    Done = _FixMockQuestions(Db, Exam, Rows, LevelRecord, ModuleRecord)
                    Out.append(f"  {Label}: nobody has opened it -> FIX IN PLACE: {dict(Done)}" + (f"; {len(State['waiting'])} waiting student(s) keep it" if State["waiting"] else ""))
                    Totals["mocks fixed in place"] += 1
                elif State["waiting"]:
                    Copy = _CopyMock(Db, Exam, ModuleRecord, LevelRecord)
                    CopyRows = Db.query(CompetitionMockQuestion).filter(CompetitionMockQuestion.mock_exam_id == Copy.id).order_by(CompetitionMockQuestion.question_number).all()
                    Done = _FixMockQuestions(Db, Copy, CopyRows, LevelRecord, ModuleRecord)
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


def _FixAssessmentQuestions(Db, Version: AssessmentVersion, LevelRecord: Level) -> Counter:
    Done = Counter()
    Rows = Db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_version_id == Version.id).order_by(AssessmentQuestion.question_number).all()
    Taken = {(str(O[0]), str(O[1])) for O in (_Loads(R.operands_json, []) for R in Rows) if len(O) >= 2}
    for Row in Rows:
        Kind = OldQuestionKind(LevelRecord.level_code, _AssessmentConceptText(Row), Row.operands_json)
        if Kind is None:
            continue
        if Kind != "SKILL_STACKER":
            raise RuntimeError(f"No automatic replacement for an old {Kind} assessment question (question {Row.question_number}).")
        ReplaceAssessmentQuestion(Db, Row, NewAssessmentSkillStacker(LevelRecord, _Loads(Row.metadata_json, {}), Taken))
        Done[Kind] += 1
    return Done


def _CopyAssessmentVersion(Db, Version: AssessmentVersion) -> AssessmentVersion:
    Now = datetime.now(timezone.utc)
    Copy = AssessmentVersion(
        blueprint_id=Version.blueprint_id, version_number=NextVersionNumber(Db, Version.blueprint_id),
        status="PUBLISHED", generation_mode=Version.generation_mode,
        seed=f"{Version.seed or ''}-CORRECTED-20261202",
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


def PhaseAssessments(Db, Apply: bool, Out: list[str]) -> Counter:
    Totals = Counter()
    Levels = {L.level_code: L for L in Db.query(Level).filter(Level.level_code.in_(LEVEL_CODES))}
    for LevelCode in LEVEL_CODES:
        LevelRecord = Levels.get(LevelCode)
        if not LevelRecord:
            continue
        Versions = (
            Db.query(AssessmentVersion, AssessmentBlueprint)
            .join(AssessmentBlueprint, AssessmentVersion.blueprint_id == AssessmentBlueprint.id)
            .filter(AssessmentBlueprint.level_id == LevelRecord.id, AssessmentVersion.status.in_(["PUBLISHED", "PREVIEW"]))
            .order_by(AssessmentBlueprint.title, AssessmentVersion.version_number)
            .all()
        )
        for Version, Blueprint in Versions:
            Rows = Db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_version_id == Version.id).all()
            Old = Counter(K for K in (OldQuestionKind(LevelCode, _AssessmentConceptText(R), R.operands_json) for R in Rows) if K)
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
            try:
                if not Attempts:
                    Done = _FixAssessmentQuestions(Db, Version, LevelRecord)
                    Out.append(f"  {Label}: nobody has opened it -> FIX IN PLACE: {dict(Done)}" + (f"; {len(Waiting)} waiting student(s) keep it" if Waiting else ""))
                    Totals["assessment versions fixed in place"] += 1
                elif Waiting:
                    Copy = _CopyAssessmentVersion(Db, Version)
                    Done = _FixAssessmentQuestions(Db, Copy, LevelRecord)
                    Codes = []
                    for Assignment in Waiting:
                        Assignment.assessment_version_id = Copy.id
                        StudentRecord = Db.get(Student, Assignment.student_id)
                        Codes.append(StudentRecord.student_code if StudentRecord else Assignment.student_id)
                    Version.is_active = False
                    Out.append(
                        f"  {Label}: {len(Started)} finished, {len(Waiting)} waiting -> CORRECTED COPY v{Copy.version_number} {dict(Done)} "
                        f"for {', '.join(Codes)}; v{Version.version_number} PAUSED for new assignments"
                    )
                    Totals["assessment copies made"] += 1
                    Totals["students moved to an assessment copy"] += len(Codes)
                    Totals["assessment versions paused"] += 1
                else:
                    Version.is_active = False
                    Out.append(f"  {Label}: everyone finished ({len(Started)}) -> PAUSED for new assignments ({dict(Old)} old questions kept as history)")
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
# Practice sheets (report only)
# ---------------------------------------------------------------------------


def PhasePracticeReport(Db, Out: list[str]) -> Counter:
    Totals = Counter()
    Levels = {L.level_code: L for L in Db.query(Level).filter(Level.level_code.in_(LEVEL_CODES))}
    for LevelCode, LevelRecord in Levels.items():
        LessonIds = [Row.id for Row in Db.query(Lesson.id).filter(Lesson.level_id == LevelRecord.id)]
        DpsIds = [Row.id for Row in Db.query(DPS.id).filter(DPS.lesson_id.in_(LessonIds))] if LessonIds else []
        if not DpsIds:
            continue
        for AttemptRow in Db.query(Attempt).filter(Attempt.dps_id.in_(DpsIds), Attempt.status == "IN_PROGRESS"):
            Rows = Db.query(GeneratedQuestion).filter(GeneratedQuestion.question_set_id == AttemptRow.question_set_id).all()
            OldCount = 0
            for Row in Rows:
                Section = Db.get(DPSSection, Row.dps_section_id) if Row.dps_section_id else None
                Concept = f"{Row.metadata_json or ''} {getattr(Section, 'concept_family', '') or ''}"
                if OldQuestionKind(LevelCode, Concept, Row.operands_json):
                    OldCount += 1
            if OldCount:
                StudentRecord = Db.get(Student, AttemptRow.student_id)
                Out.append(f"  {LevelCode} practice attempt in progress with {OldCount} old question(s): {StudentRecord.student_code if StudentRecord else AttemptRow.student_id} (left alone)")
                Totals["practice attempts in progress with old questions"] += 1
    if not Totals:
        Out.append("  No practice sheet is in progress with old questions. Unstarted sheets get the new questions when the student presses Start.")
    return Totals


def Run(Db, Apply: bool) -> tuple[list[str], Counter]:
    Out: list[str] = []
    Totals = Counter()
    Out.append("PRACTICE SHEETS")
    Totals.update(PhasePracticeReport(Db, Out))
    Out.append("MOCKS")
    Totals.update(PhaseMocks(Db, Apply, Out))
    Out.append("ASSESSMENTS")
    Totals.update(PhaseAssessments(Db, Apply, Out))
    return Out, Totals


def main() -> int:
    Parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Group = Parser.add_mutually_exclusive_group()
    Group.add_argument("--dry-run", action="store_true", help="show what would change (default)")
    Group.add_argument("--apply", action="store_true", help="make the changes")
    Args = Parser.parse_args()

    from app.database import SessionLocal

    Db = SessionLocal()
    try:
        Lines, Totals = Run(Db, Apply=bool(Args.apply))
    finally:
        Db.close()
    print("MODE:", "APPLY" if Args.apply else "DRY RUN (nothing written)")
    print("\n".join(Lines))
    print("SUMMARY:", dict(Totals) if Totals else "nothing to do")
    return 1 if Totals.get("failures") else 0


if __name__ == "__main__":
    raise SystemExit(main())
