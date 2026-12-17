"""Unlocking and freezing a student's Brain Smart activities.

The client's rules (A2, A3, A5, A7, A8, B6, B7):
- A DPS's activity unlocks when the student first submits that DPS on the
  portal (any mode, any score). Re-attempts never unlock it again.
- Only sheets from the switch-on (Shailesh, 15 Dec 2026, replacing the
  back-fill of A7): a DPS gets its activity only if it was first submitted at
  or after the moment Brain Smart was switched on for its level (at the
  student's centre). Sheets done before are left as they are.
- Sheet n follows DPS n; a DPS numbered above 5 has no activity.
- Future lessons stay locked (nothing unlocks without a submitted DPS);
  unlocked activities stay open after promotion.

An assignment is made the first time it is needed (the DPS result page or the
Practice page) and frozen from then on: its content version, public data,
answer key, timings and maximum points never change afterwards, so reopening
or replaying can never give a different scored question.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Iterable

from sqlalchemy import and_, exists, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import DPS, Attempt, Lesson, Level, Student
from app.models.brain_smart import BrainSmartAssignment, BrainSmartSetting
from app.services.brain_smart import content, levels, settings

SUBMITTED_STATUSES = ("SUBMITTED", "AUTO_SUBMITTED")


def _Aware(Value: datetime | None) -> datetime | None:
    if Value is None:
        return None
    return Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)


def ApplyExtraTime(Public: dict[str, Any], ExtraWatchMs: int, ExtraAnswerMs: int) -> dict[str, Any]:
    """Lengthen the watch (or read-the-clues) phase and the answer phase,
    moving the later phases along. Phases are relative to the round's start
    and the renderer draws each phase from its own start, so nothing else
    moves."""
    if not ExtraWatchMs and not ExtraAnswerMs:
        return Public
    Data = json.loads(json.dumps(Public))
    Shift = 0
    for Phase in Data.get("phases") or []:
        Phase["start_ms"] = int(Phase["start_ms"]) + Shift
        Extra = ExtraWatchMs if Phase.get("name") == "watch" else ExtraAnswerMs if Phase.get("name") == "answer" else 0
        Shift += Extra
        Phase["end_ms"] = int(Phase["end_ms"]) + Shift
    if Shift:
        Data["duration_ms"] = int(Data.get("duration_ms") or 0) + Shift
        Answer = next((Phase for Phase in Data.get("phases") or [] if Phase.get("name") == "answer"), None)
        if Answer is not None:
            Data["response_window"] = {"start_ms": Answer["start_ms"], "end_ms": Answer["end_ms"]}
    return Data


def FirstSubmissions(Db: Session, StudentId: str, DpsIds: Iterable[str] | None = None) -> dict[str, tuple[str, datetime]]:
    """dps_id -> (attempt id, submitted_at) of the student's first submitted
    attempt of each DPS."""
    Query = (
        Db.query(Attempt.dps_id, Attempt.id, Attempt.submitted_at)
        .filter(
            Attempt.student_id == StudentId,
            Attempt.status.in_(SUBMITTED_STATUSES),
            Attempt.submitted_at.isnot(None),
        )
    )
    if DpsIds is not None:
        Ids = list(DpsIds)
        if not Ids:
            return {}
        Query = Query.filter(Attempt.dps_id.in_(Ids))
    First: dict[str, tuple[str, datetime]] = {}
    for DpsId, AttemptId, SubmittedAt in Query.all():
        At = _Aware(SubmittedAt)
        if DpsId not in First or At < First[DpsId][1]:
            First[DpsId] = (AttemptId, At)
    return First


def _Freeze(Db: Session, StudentItem: Student, LevelItem: Level, LessonItem: Lesson, DpsItem: DPS, Band: str, Sheet: int, AttemptId: str, UnlockedAt: datetime) -> BrainSmartAssignment | None:
    Item = content.ApprovedItem(Db, Band, int(LessonItem.lesson_number), Sheet)
    if Item is None:
        return None
    ExtraWatch, ExtraAnswer = settings.ExtraTime(Db, LevelItem.id)
    Public = ApplyExtraTime(content.PublicData(Item), ExtraWatch, ExtraAnswer)
    # The challenge's header names the student's own level ("BM-L1 / LESSON 3"),
    # not the content band it was drawn from (B3, B4). Display only.
    Public["level"] = LevelItem.level_code
    Window = Public.get("response_window") or {"start_ms": Item.window_start_ms, "end_ms": Item.window_end_ms}
    Row = BrainSmartAssignment(
        student_id=StudentItem.id,
        level_id=LevelItem.id,
        lesson_id=LessonItem.id,
        dps_id=DpsItem.id,
        level_code=LevelItem.level_code,
        lesson_number=int(LessonItem.lesson_number),
        dps_number=int(DpsItem.dps_number),
        band=Band,
        item_id=Item.id,
        version=Item.version,
        challenge_id=Item.challenge_id,
        title=Item.title,
        skill=Item.skill,
        max_points=int(Item.max_points or 1),
        duration_ms=int(Public.get("duration_ms") or Item.duration_ms),
        window_start_ms=int(Window["start_ms"]),
        window_end_ms=int(Window["end_ms"]),
        extra_watch_ms=ExtraWatch,
        extra_answer_ms=ExtraAnswer,
        public_json=json.dumps(Public, separators=(",", ":"), ensure_ascii=False),
        key_json=Item.key_json,
        unlocked_by_attempt_id=AttemptId,
        unlocked_at=UnlockedAt,
    )
    Db.add(Row)
    try:
        Db.commit()
    except IntegrityError:
        # Made at the same moment by another request: use that one.
        Db.rollback()
        return (
            Db.query(BrainSmartAssignment)
            .filter(BrainSmartAssignment.student_id == StudentItem.id, BrainSmartAssignment.dps_id == DpsItem.id)
            .first()
        )
    return Row


def EnsureAssignments(Db: Session, StudentItem: Student, LessonIds: Iterable[str] | None = None) -> list[BrainSmartAssignment]:
    """Make (and freeze) every activity this student has unlocked in these
    lessons (all lessons when None) that does not exist yet, where Brain
    Smart is on for the lesson's level at the student's centre and its
    content is approved. Returns the student's assignments in those lessons,
    old and new."""
    Existing = Db.query(BrainSmartAssignment).filter(BrainSmartAssignment.student_id == StudentItem.id)
    LessonFilter = list(LessonIds) if LessonIds is not None else None
    if LessonFilter is not None:
        if not LessonFilter:
            return []
        Existing = Existing.filter(BrainSmartAssignment.lesson_id.in_(LessonFilter))
    Have = {Row.dps_id: Row for Row in Existing.all()}

    DpsQuery = (
        Db.query(DPS, Lesson, Level)
        .join(Lesson, Lesson.id == DPS.lesson_id)
        .join(Level, Level.id == Lesson.level_id)
    )
    if LessonFilter is not None:
        DpsQuery = DpsQuery.filter(DPS.lesson_id.in_(LessonFilter))
    First = FirstSubmissions(Db, StudentItem.id)
    Wanted = [DpsId for DpsId in First if DpsId not in Have]
    if Wanted:
        SinceCache: dict[tuple[str, str], datetime | None] = {}
        for DpsItem, LessonItem, LevelItem in DpsQuery.filter(DPS.id.in_(Wanted)).all():
            Band = levels.BandFor(LevelItem.level_code, int(LessonItem.lesson_number or 0))
            Sheet = levels.SheetFor(int(DpsItem.dps_number or 0))
            if not Band or not Sheet:
                continue
            if (LevelItem.id, Band) not in SinceCache:
                SinceCache[(LevelItem.id, Band)] = settings.EnabledSince(Db, LevelItem.id, StudentItem.centre_id, Band)
            Since = SinceCache[(LevelItem.id, Band)]
            AttemptId, UnlockedAt = First[DpsItem.id]
            if Since is None or UnlockedAt < Since:
                continue  # off, or a sheet first done before the switch-on
            Row = _Freeze(Db, StudentItem, LevelItem, LessonItem, DpsItem, Band, Sheet, AttemptId, UnlockedAt)
            if Row is not None:
                Have[DpsItem.id] = Row
    return sorted(Have.values(), key=lambda Row: (Row.level_code, Row.lesson_number, Row.dps_number))


def EnsureForStudents(Db: Session, Students: Iterable[Student]) -> int:
    """EnsureAssignments for many students at once (teacher and admin lists,
    reports): one query finds the submitted DPS that have no activity yet, at
    levels switched on somewhere; only those are frozen. Returns how many
    were made."""
    ById = {Row.id: Row for Row in Students}
    if not ById:
        return 0
    OnLevels = [Row[0] for Row in Db.query(BrainSmartSetting.level_id).filter(BrainSmartSetting.enabled.is_(True)).distinct().all()]
    if not OnLevels:
        return 0
    Have = exists().where(and_(BrainSmartAssignment.student_id == Attempt.student_id, BrainSmartAssignment.dps_id == Attempt.dps_id))
    First: dict[tuple[str, str], tuple[str, datetime]] = {}
    Ids = list(ById)
    for Start in range(0, len(Ids), 400):
        for StudentId, DpsId, AttemptId, SubmittedAt in (
            Db.query(Attempt.student_id, Attempt.dps_id, Attempt.id, Attempt.submitted_at)
            .join(DPS, DPS.id == Attempt.dps_id)
            .join(Lesson, Lesson.id == DPS.lesson_id)
            .filter(
                Attempt.student_id.in_(Ids[Start:Start + 400]),
                Attempt.status.in_(SUBMITTED_STATUSES),
                Attempt.submitted_at.isnot(None),
                Lesson.level_id.in_(OnLevels),
                DPS.dps_number <= 5,
                ~Have,
            )
            .all()
        ):
            At = _Aware(SubmittedAt)
            Key = (StudentId, DpsId)
            if Key not in First or At < First[Key][1]:
                First[Key] = (AttemptId, At)
    if not First:
        return 0
    Rows = {
        DpsItem.id: (DpsItem, LessonItem, LevelItem)
        for DpsItem, LessonItem, LevelItem in (
            Db.query(DPS, Lesson, Level)
            .join(Lesson, Lesson.id == DPS.lesson_id)
            .join(Level, Level.id == Lesson.level_id)
            .filter(DPS.id.in_({DpsId for _, DpsId in First}))
            .all()
        )
    }
    Since: dict[tuple[str, str | None, str], datetime | None] = {}
    Made = 0
    for (StudentId, DpsId), (AttemptId, UnlockedAt) in sorted(First.items(), key=lambda Pair: Pair[1][1]):
        if DpsId not in Rows:
            continue
        DpsItem, LessonItem, LevelItem = Rows[DpsId]
        StudentItem = ById[StudentId]
        Band = levels.BandFor(LevelItem.level_code, int(LessonItem.lesson_number or 0))
        Sheet = levels.SheetFor(int(DpsItem.dps_number or 0))
        if not Band or not Sheet:
            continue
        Switch = (LevelItem.id, StudentItem.centre_id, Band)
        if Switch not in Since:
            Since[Switch] = settings.EnabledSince(Db, LevelItem.id, StudentItem.centre_id, Band)
        if Since[Switch] is None or UnlockedAt < Since[Switch]:
            continue  # off, or a sheet first done before the switch-on
        if _Freeze(Db, StudentItem, LevelItem, LessonItem, DpsItem, Band, Sheet, AttemptId, UnlockedAt) is not None:
            Made += 1
    return Made


def AssignmentForDps(Db: Session, StudentItem: Student, DpsId: str) -> BrainSmartAssignment | None:
    DpsItem = Db.get(DPS, DpsId)
    if DpsItem is None:
        return None
    for Row in EnsureAssignments(Db, StudentItem, [DpsItem.lesson_id]):
        if Row.dps_id == DpsId:
            return Row
    return None


def CountAssignments(Db: Session, StudentId: str) -> int:
    return int(Db.query(func.count(BrainSmartAssignment.id)).filter(BrainSmartAssignment.student_id == StudentId).scalar() or 0)


# The one-off clean-up of 15 Dec 2026: activities made on 14 Dec night for
# sheets done before the switch-on (the old back-fill). Only those never
# played; nothing made after this date is ever touched.
CLEAN_UP_MADE_BEFORE = datetime(2026, 12, 16, 18, 30, tzinfo=timezone.utc)


def remove_back_filled(Db: Session) -> int:
    """Startup, idempotent: delete activities with no rounds at all whose
    sheet was first submitted before their switch was turned on, made before
    CLEAN_UP_MADE_BEFORE. Returns how many were removed."""
    from app.models.brain_smart import BrainSmartAttempt

    Switches = settings.Switches(Db)
    Played = exists().where(BrainSmartAttempt.assignment_id == BrainSmartAssignment.id)
    Rows = (
        Db.query(BrainSmartAssignment, Student.centre_id)
        .join(Student, Student.id == BrainSmartAssignment.student_id)
        .filter(~Played)
        .all()
    )
    Gone = []
    for Row, CentreId in Rows:
        Made = _Aware(Row.created_at)
        if Made is not None and Made >= CLEAN_UP_MADE_BEFORE:
            continue
        Since = Switches.EnabledSince(Row.level_id, CentreId)
        if Since is not None and _Aware(Row.unlocked_at) < Since:
            Gone.append(Row.id)
    for Start in range(0, len(Gone), 500):
        Db.query(BrainSmartAssignment).filter(BrainSmartAssignment.id.in_(Gone[Start:Start + 500])).delete(synchronize_session=False)
    Db.commit()
    return len(Gone)
