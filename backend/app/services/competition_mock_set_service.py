"""Several sets of one mock in one go (2026-12-29, Shailesh: "once a new mock
gets created by the admin it generates 10 different sets of that mock with
sequential naming ... along with all the rules, section wise questions, marks
per question and everything followed to a tee").

Every set goes through the one mock generator with the same section table,
marks, minutes and rules; only the questions and the name differ. All the
sets are saved together or none is.
"""

from __future__ import annotations

import zlib
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import CompetitionMockExam, Level, User
from app.services.competition_mock_generation_service import (
    CompetitionMockExamPayload,
    _BuildCompetitionMockDraft,
    _NormalizeMockCodeInput,
)
from app.services.mock_paper_scope import MockPaperCondition
from app.services.mock_set_freshness import MockSetBatch
from app.services.mock_set_names import MAX_MOCK_SETS, MAX_TITLE_LENGTH, NameKey, NumberedNames

# Generation is random, so a set that comes out short is simply made again.
_TRIES_PER_SET = 3


def _Level(db: Session, LevelId: str) -> Level:
    LevelRecord = db.get(Level, LevelId)
    if not LevelRecord or not LevelRecord.is_active:
        api_error(404, "LEVEL_NOT_FOUND", "The selected level was not found or is inactive.")
    return LevelRecord


def _NamesInLevel(db: Session, LevelId: str) -> tuple[list[str], list[str]]:
    """Every title among this level's mocks, closed and archived ones too,
    and every code in the level (codes are unique across all its papers)."""
    Titles = [Row[0] for Row in db.query(CompetitionMockExam.title).filter(CompetitionMockExam.level_id == LevelId, MockPaperCondition()).all()]
    Codes = [Row[0] for Row in db.query(CompetitionMockExam.mock_code).filter(CompetitionMockExam.level_id == LevelId).all() if Row[0]]
    return Titles, Codes


def _CheckedCount(Count: int) -> int:
    if not 1 <= int(Count) <= MAX_MOCK_SETS:
        api_error(400, "INVALID_MOCK_SET_COUNT", f"Number Of Sets must be from 1 to {MAX_MOCK_SETS}.")
    return int(Count)


def MockSetNames(db: Session, *, LevelId: str, Title: str | None, MockCode: str | None, Count: int) -> dict[str, Any]:
    """The names a run of sets would get. The Studio shows these first."""
    LevelRecord = _Level(db, LevelId)
    Count = _CheckedCount(Count)
    Titles, Codes = _NamesInLevel(db, LevelId)
    Base = str(Title or "").strip() or f"{LevelRecord.level_code} Mock Practice"
    Names, Skipped = NumberedNames(Base, Count, Titles, LevelCode=LevelRecord.level_code)
    CodeText = str(MockCode or "").strip()
    SetCodes = NumberedNames(CodeText.upper().replace(" ", "-"), Count, Codes, LevelCode=LevelRecord.level_code, IsCode=True)[0] if CodeText else []
    return {
        "sets": [{"title": Name, "mockCode": SetCodes[Index] if SetCodes else None} for Index, Name in enumerate(Names)],
        "skippedTitles": Skipped,
    }


def _CheckedNames(db: Session, LevelRecord: Level, Sets: list[dict[str, Any]]) -> list[tuple[str, str | None]]:
    Titles, Codes = _NamesInLevel(db, LevelRecord.id)
    TakenTitles, TakenCodes = {NameKey(Item) for Item in Titles}, set(Codes)
    Checked: list[tuple[str, str | None]] = []
    for Number, Item in enumerate(Sets, start=1):
        Title = str(Item.get("title") or "").strip()
        if not Title:
            api_error(400, "MOCK_SET_NAME_MISSING", f"Set {Number} needs a name.")
        if len(Title) > MAX_TITLE_LENGTH:
            api_error(400, "MOCK_SET_NAME_TOO_LONG", f"The name of set {Number} is too long. Use up to {MAX_TITLE_LENGTH} characters.")
        if NameKey(Title) in {NameKey(Name) for Name, _ in Checked}:
            api_error(409, "MOCK_SET_NAME_TAKEN", f"\"{Title}\" is here twice. Please give each set its own name.", {"setNumber": Number, "title": Title})
        if NameKey(Title) in TakenTitles:
            api_error(409, "MOCK_SET_NAME_TAKEN", f"\"{Title}\" is already used in {LevelRecord.level_code}. Please change that name.", {"setNumber": Number, "title": Title})
        Code = _NormalizeMockCodeInput(Item.get("mockCode"))
        if Code and Code in TakenCodes:
            api_error(409, "DUPLICATE_MOCK_CODE", f"The code {Code} is already used in {LevelRecord.level_code}. Please use a different code.", {"setNumber": Number})
        if Code:
            TakenCodes.add(Code)
        Checked.append((Title, Code))
    return Checked


def _OneSet(db: Session, Values: dict[str, Any]) -> CompetitionMockExam:
    """The generator writes nothing until all of a paper's questions are
    ready, so trying again after a short section leaves nothing behind."""
    for Try in range(1, _TRIES_PER_SET + 1):
        try:
            return _BuildCompetitionMockDraft(db, **Values)
        except HTTPException as Error:
            Code = Error.detail.get("code") if isinstance(Error.detail, dict) else ""
            if Try == _TRIES_PER_SET or not str(Code).endswith(("GENERATION_INCOMPLETE", "SECTION_SHORT")):
                raise
    raise AssertionError("unreachable")


def GenerateCompetitionMockSets(db: Session, *, LevelId: str, CreatedBy: User, Sets: list[dict[str, Any]], **Plan: Any) -> dict[str, Any]:
    LevelRecord = _Level(db, LevelId)
    Count = _CheckedCount(len(Sets))
    BatchId = uuid4().hex
    try:
        # One run at a time per level, so two admins can't take the same names.
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(CAST(:space AS integer), CAST(:level AS integer))"), {"space": 29122026, "level": zlib.crc32(LevelId.encode()) - 2**31})
        Names = _CheckedNames(db, LevelRecord, Sets)
        Exams: list[CompetitionMockExam] = []
        with MockSetBatch():
            for Number, (Title, Code) in enumerate(Names, start=1):
                Exams.append(_OneSet(db, {
                    **Plan, "LevelId": LevelId, "CreatedBy": CreatedBy, "Title": Title, "MockCode": Code,
                    "SetDetails": {"batchId": BatchId, "number": Number, "count": Count},
                }))
        db.commit()
    except IntegrityError:
        db.rollback()
        api_error(409, "DUPLICATE_MOCK_CODE", "One of these mock codes was just used. Please check the names and try again.")
    except Exception:
        db.rollback()
        raise
    return {"batchId": BatchId, "count": Count, "mockExams": [CompetitionMockExamPayload(db, Exam, IncludeQuestions=False) for Exam in Exams]}
