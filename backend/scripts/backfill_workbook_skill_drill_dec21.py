#!/usr/bin/env python3
"""
One-time backfill for Shailesh's instruction of 21 Dec 2026: Skill Stacker and
Concept Drill follow the client workbooks ("we need to follow the data that
you have from the workbooks ... the workbooks have exactly the way how
difficulty increases for each level each lesson and each sheet across IM and
MM"). The generators follow app.question_engine.workbook_skill_drill from the
same release; this script brings the papers already made into line.

A stored Skill Stacker (Add x Times) or Concept Drill (From/Less) question of
an IM or MM level is "old" when it does not keep the shape of any of its
level's workbook sums (same digits and decimal places, workbook Times or the
visual 5-digit cap, the same number of take-aways, numbers within about 10%).

Papers are handled exactly as on 18 Dec (Shailesh, 21 Dec: "Same as 18 Dec"),
reusing backfill_skill_stacker_percent_dec18.py's paper logic:

  1. Nobody has opened it -> fixed in place (only the old questions change).
  2. At least one student finished it -> a corrected copy (mock: a new DRAFT
     with the same title; assessment: a new published version), waiting
     students move to it, the original is closed (mock CLOSED, now hidden in
     Mock Studio unless "Closed" is picked; assessment version paused).
     Finished attempts and results are never touched.
  3. Attempts in progress, paper sittings, closed/archived papers and Annual
     Competition papers are left alone and reported.

Practice sheets need nothing: their questions are made when the student
presses Start. In-progress sheets with old questions are only reported.

Usage (from backend/, with the live backend's DATABASE_URL):
    python scripts/backfill_workbook_skill_drill_dec21.py --dry-run
    python scripts/backfill_workbook_skill_drill_dec21.py --apply
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.question_engine import workbook_skill_drill as Workbook  # noqa: E402
from app.question_engine.im.config import IMConfig  # noqa: E402
from app.question_engine.im.generator import GenerateImQuestionSet  # noqa: E402
from app.question_engine.mm.config import MMConfig  # noqa: E402
from app.question_engine.mm.generator import GenerateMmQuestionSet  # noqa: E402

_BASE_PATH = Path(__file__).resolve().parent / "backfill_skill_stacker_percent_dec18.py"
_Spec = importlib.util.spec_from_file_location("backfill_dec18_base_for_dec21", _BASE_PATH)
Base = importlib.util.module_from_spec(_Spec)
_Spec.loader.exec_module(Base)  # type: ignore[union-attr]

TAG = "backfill20261221"
COPY_NOTE = "Corrected copy (2026-12-21): Skill Stacker and Concept Drill sums brought into line with the workbooks."
_LEVEL_POOL = {"forceSingleSection": True, "source": "BACKFILL_WORKBOOK_20261221", "competitionSectionKey": "BACKFILL_WORKBOOK_20261221"}


def _Decimal(Value: Any) -> Decimal | None:
    try:
        return Decimal(str(Value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def Family(ConceptFamily: str | None, ConceptTag: str | None, Metadata: dict[str, Any], Operators: Any = None) -> str:
    Text = " ".join(str(Part or "") for Part in (Metadata.get("concept_family"), Metadata.get("conceptFamily"), ConceptFamily, ConceptTag, Metadata.get("competitionAllowedConceptFamily"))).upper()
    Ops = [str(Item) for Item in (Operators or [])]
    if "SKILL_STACKER" in Text or Ops == ["Add", "Times"]:
        return "SKILL_STACKER"
    if "CONCEPT_DRILL" in Text and Ops in ([], ["From", "Less"]) or Ops == ["From", "Less"]:
        return "CONCEPT_DRILL"
    return ""


def _AllAddShapes(LevelCode: str) -> list[Workbook.AddTimesShape]:
    if Workbook.WorkbookLevelKey(LevelCode) == "MM":
        return Workbook._MM_ADD_VISUAL + Workbook._MM_ADD_ABACUS
    return Workbook.AddTimesSequence(LevelCode)


def _AllFromShapes(LevelCode: str) -> list[Workbook.FromLessShape]:
    if Workbook.WorkbookLevelKey(LevelCode) in {"MM", "IM-L1"}:
        return Workbook.FromLessSequence(LevelCode)
    return Workbook.FromLessSequence(LevelCode, False) + Workbook.FromLessSequence(LevelCode, True)


def OldReason(LevelCode: str, FamilyName: str, Operands: Any, CorrectAnswer: Any, QuestionText: str | None = None) -> str | None:
    """Why a question is off the workbook shapes, or None when it keeps one."""
    if Workbook.WorkbookLevelKey(LevelCode) is None or FamilyName not in {"SKILL_STACKER", "CONCEPT_DRILL"}:
        return None
    try:
        First, Second = Decimal(str(Operands[0])), Decimal(str(Operands[1]))
    except (InvalidOperation, ValueError, TypeError, IndexError, KeyError):
        return None
    Answer = _Decimal(CorrectAnswer)
    if Answer is None:
        return None
    if FamilyName == "SKILL_STACKER":
        if Second != Second.to_integral_value():
            return "add x times not a workbook sum"
        if any(Workbook.AddTimesFitsShape(First, int(Second), Answer, Shape) for Shape in _AllAddShapes(LevelCode)):
            return None
        return "add x times not a workbook sum"
    if any(Workbook.FromLessFitsShape(First, Second, Answer, Shape) for Shape in _AllFromShapes(LevelCode)):
        return None
    return "concept drill not a workbook sum"


def _Int(Value: Any, Default: int) -> int:
    try:
        return int(Value)
    except (TypeError, ValueError):
        return Default


def _UsesSheet(Metadata: dict[str, Any]) -> bool:
    """A question made from a real practice-sheet section (DB-section
    assessments) keeps its sheet's own workbook sums; mock and registry
    assessment questions (they carry competition*/assessmentSection* keys)
    draw from the whole level."""
    if any(str(Key).startswith(("competition", "assessmentSection")) for Key in Metadata):
        return False
    return bool(Metadata.get("lesson_number") and Metadata.get("dps_number"))


def _Generate(LevelCode: str, FamilyName: str, Metadata: dict[str, Any], WantDecimal: bool, Position: int, Seed: str) -> dict[str, Any] | None:
    Sheet = _UsesSheet(Metadata)
    Lesson = _Int(Metadata.get("lesson_number"), 1) if Sheet else 1
    Dps = _Int(Metadata.get("dps_number"), 1) if Sheet else 1
    Flags = {"forceSingleSection": True} if Sheet else dict(_LEVEL_POOL)
    if LevelCode.startswith("IM"):
        Config = IMConfig(ModuleCode="IM", LevelCode=LevelCode, LessonNumber=Lesson, DpsNumber=Dps,
                          DpsTitle="Concept Drill", LessonTitle="", QuestionCount=2, Seed=Seed, ConceptFamily=FamilyName,
                          DigitPattern="INTERMEDIATE_MODULE", Difficulty="INTERMEDIATE", GeneratorConfig=Flags)
        Questions = GenerateImQuestionSet(Config)
        if FamilyName == "CONCEPT_DRILL" and Workbook.WorkbookLevelKey(LevelCode) != "IM-L1":
            return Questions[1 if WantDecimal else 0] if len(Questions) == 2 else None
        return Questions[(Position - 1) % len(Questions)] if Questions else None
    Config = MMConfig(ModuleCode="MM", LevelCode=LevelCode, LessonNumber=Lesson, DpsNumber=Dps,
                      DpsTitle="Concept Drill", LessonTitle="", QuestionCount=5, Seed=Seed, ConceptFamily=FamilyName,
                      DigitPattern="MASTER_MODULE", Difficulty="MASTER", GeneratorConfig=Flags)
    Questions = GenerateMmQuestionSet(Config)
    return Questions[(Position - 1) % len(Questions)] if Questions else None


def NewQuestion(LevelCode: str, FamilyName: str, Operands: Any, Operators: Any, CorrectAnswer: Any, Metadata: dict[str, Any], Taken: set[tuple[str, ...]]) -> dict[str, Any]:
    WantDecimal = "." in str((Operands or [""])[0])
    Position = _Int(Metadata.get("section_question_number"), 1)
    for Retry in range(40):
        Seed = f"BACKFILL-2026-12-21-{LevelCode}-{FamilyName}-{uuid4().hex}-{Retry}"
        New = _Generate(LevelCode, FamilyName, Metadata, WantDecimal, Position + Retry, Seed)
        if not New:
            continue
        NewMetadata = New.get("metadata") or {}
        if Family(NewMetadata.get("concept_family"), None, NewMetadata, New.get("operators")) != FamilyName:
            continue
        if OldReason(LevelCode, FamilyName, New.get("operands"), New.get("correct_answer")) is not None:
            continue
        Signature = Base._Signature(New.get("operands"))
        if Signature in Taken:
            continue
        Taken.add(Signature)
        return New
    raise RuntimeError(f"Could not generate a {FamilyName} question that follows the workbook.")


def _RowReason(LevelCode: str, Row: Any) -> tuple[str, str] | None:
    Metadata = Base._Loads(Row.metadata_json, {})
    Metadata = Metadata if isinstance(Metadata, dict) else {}
    Operators = Base._Loads(getattr(Row, "operators_json", None), [])
    FamilyName = Family(getattr(Row, "concept_family", None), getattr(Row, "concept_tag", None), Metadata, Operators)
    if not FamilyName:
        return None
    Reason = OldReason(LevelCode, FamilyName, Base._Loads(Row.operands_json, []), Row.correct_answer)
    return (FamilyName, Reason) if Reason else None


_OLD_SECTION_LABEL = "Skill Stacker and Concept Drill"
_LABEL_KEYS = ("competitionSectionTitle", "competitionSectionDisplayTitle", "assessmentSectionTitle", "section_title")
_CONCEPT_KEYS = ("competitionConceptName", "conceptName")


def _Relabel(Row: Any, LevelCode: str) -> bool:
    """IM-L1/L2: the Add x Times sums are now the workbook's "Concept Drill
    (Abacus)", so the paper's section and concept labels follow (the 18 Dec
    placement keys would otherwise keep "Skill Stacker")."""
    if Workbook.WorkbookLevelKey(LevelCode) not in Workbook.IM_ABACUS_ADD_LEVELS:
        return False
    Changed = False
    if isinstance(getattr(Row, "section_title", None), str) and _OLD_SECTION_LABEL in Row.section_title:
        Row.section_title = Row.section_title.replace(_OLD_SECTION_LABEL, "Concept Drill")
        Changed = True
    Metadata = Base._Loads(Row.metadata_json, {})
    if isinstance(Metadata, dict):
        for Key in _LABEL_KEYS:
            if isinstance(Metadata.get(Key), str) and _OLD_SECTION_LABEL in Metadata[Key]:
                Metadata[Key] = Metadata[Key].replace(_OLD_SECTION_LABEL, "Concept Drill")
                Changed = True
        Operators = Base._Loads(getattr(Row, "operators_json", None), [])
        if Operators == ["Add", "Times"]:
            for Key in _CONCEPT_KEYS:
                if isinstance(Metadata.get(Key), str) and "Skill Stacker" in Metadata[Key]:
                    Metadata[Key] = Workbook.ABACUS_ADD_SECTION_TITLE
                    Changed = True
        if Changed:
            Row.metadata_json = json.dumps(Metadata)
    return Changed


def _FixRows(Db, Rows: list[Any], LevelCode: str, Replace):
    Done = _OriginalFixRows(Db, Rows, LevelCode, Replace)
    for Row in Rows:
        _Relabel(Row, LevelCode)
    return Done


def _CopyAssessmentVersion(Db, Version):
    Copy = _OriginalCopyAssessmentVersion(Db, Version)
    Copy.seed = str(Copy.seed or "").replace("-CORRECTED-20261218", "-CORRECTED-20261221")
    return Copy


# The 18 Dec paper logic, with this release's rule, replacement and labels.
_OriginalCopyAssessmentVersion = Base._CopyAssessmentVersion
_OriginalFixRows = Base._FixRows
Base._FixRows = _FixRows
Base.TAG = TAG
Base.COPY_NOTE = COPY_NOTE
Base.OldReason = OldReason
Base.NewQuestion = NewQuestion
Base._RowReason = _RowReason
Base._CopyAssessmentVersion = _CopyAssessmentVersion


def Run(Db, Apply: bool):
    Out, Totals = Base.Run(Db, Apply)
    if Out:
        Out[0] = Out[0].replace("Backfill 18 Dec 2026", "Backfill 21 Dec 2026 (workbook Skill Stacker and Concept Drill)")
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
