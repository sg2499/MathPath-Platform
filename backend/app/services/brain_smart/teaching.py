"""Brain Smart for teachers (the client's E1, E2).

A teacher sees, for each of their students: the level, lesson and DPS of
every activity, the activity and its skill, its status, the first valid
score out of its maximum, the date (India time), and the child's answers next
to the right ones with the explanation.

A teacher can reset a round, with a reason. The original attempt is kept and
marked void, the reset is recorded in the audit with who, when and why, and
the student's next scored try is linked to the attempt it replaces. Practice
replays are kept as they are. There are no notifications (E3).
"""
from __future__ import annotations

import json
from typing import Any, Iterable

from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import Level, Student, User
from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt, BrainSmartAudit
from app.services.brain_smart import assignments, levels, number_quest, play, settings

RESET = "RESET"
MIN_REASON = 5


def _Counted(Rows: list[BrainSmartAttempt]) -> BrainSmartAttempt | None:
    return play.FirstMarked(Rows)


def _NeedsLook(Rows: list[BrainSmartAttempt]) -> bool:
    """The counted round stopped before the child could finish it: it was
    interrupted again after the one automatic restart and marked as it
    stood (C3). The teacher may want to reset it."""
    Counted = _Counted(Rows)
    return bool(Counted is not None and Counted.finish_reason == "INTERRUPTED")


def StudentList(Db: Session, Students: Iterable[Student]) -> list[dict[str, Any]]:
    """One row per student: activities unlocked and done, points, lessons
    with a star, the last round played, and rounds that may need a reset."""
    Students = list(Students)
    if not Students:
        return []
    assignments.EnsureForStudents(Db, Students)
    Ids = [Row.id for Row in Students]
    Assigned: dict[str, list[BrainSmartAssignment]] = {Id: [] for Id in Ids}
    for Row in Db.query(BrainSmartAssignment).filter(BrainSmartAssignment.student_id.in_(Ids)).all():
        Assigned[Row.student_id].append(Row)
    AllAssignmentIds = [Row.id for Rows in Assigned.values() for Row in Rows]
    Attempts = play._Attempts(Db, AllAssignmentIds)
    Users = {Row.id: Row for Row in Db.query(User).filter(User.id.in_([Item.user_id for Item in Students])).all()}
    LevelIds = {Item.current_level_id for Item in Students if Item.current_level_id}
    LevelRows = {Row.id: Row for Row in Db.query(Level).filter(Level.id.in_(LevelIds)).all()} if LevelIds else {}
    Switch = settings.Switches(Db)
    Out = []
    for StudentItem in Students:
        UserItem = Users.get(StudentItem.user_id)
        LevelItem = LevelRows.get(StudentItem.current_level_id or "")
        Rows = [Row for Row in Assigned[StudentItem.id] if Row.withdrawn_at is None]
        Done = 0
        Points = 0.0
        MaxPoints = 0
        Last = None
        Look = 0
        Lessons: dict[str, list[bool]] = {}
        for Assignment in Rows:
            Tries = Attempts.get(Assignment.id, [])
            Counted = _Counted(Tries)
            Lessons.setdefault(Assignment.lesson_id, []).append(Counted is not None)
            if Counted is not None:
                Done += 1
                Points += float(Counted.points or 0)
                MaxPoints += int(Counted.max_points or Assignment.max_points)
            for Try in Tries:
                Finished = play._Aware(Try.finished_at)
                if Try.status == play.MARKED and Finished and (Last is None or Finished > Last):
                    Last = Finished
            if _NeedsLook(Tries):
                Look += 1
        Out.append({
            "studentId": StudentItem.id,
            "studentCode": StudentItem.student_code,
            "name": UserItem.full_name if UserItem else StudentItem.student_code,
            "photoUrl": getattr(UserItem, "photo_url", None) if UserItem else None,
            "levelId": LevelItem.id if LevelItem else None,
            "levelCode": LevelItem.level_code if LevelItem else None,
            "enabled": Switch.IsEnabled(StudentItem.current_level_id, StudentItem.centre_id),
            "unlocked": len(Rows),
            "done": Done,
            "points": Points,
            "maxPoints": MaxPoints,
            "stars": sum(1 for Flags in Lessons.values() if Flags and all(Flags)),
            "lastPlayedAt": play._Iso(Last),
            "needsLook": Look,
        })
    return Out


def _AttemptRow(Row: BrainSmartAttempt) -> dict[str, Any]:
    return {
        "attemptId": Row.id,
        "kind": Row.kind,
        "status": Row.status,
        "startedAt": play._Iso(Row.started_at),
        "finishedAt": play._Iso(Row.finished_at),
        "finishReason": Row.finish_reason,
        "points": Row.points,
        "maxPoints": Row.max_points,
        "voidReason": Row.void_reason,
        "replacesAttemptId": Row.replaces_attempt_id,
    }


def StudentDetail(Db: Session, StudentItem: Student) -> dict[str, Any]:
    """The student's lessons with each DPS's round (locked ones too), with
    how the counted round finished and how often it was reset."""
    Lessons = play.LessonRounds(Db, StudentItem)
    AssignmentIds = [Round["assignmentId"] for Lesson in Lessons for Round in Lesson["rounds"] if Round.get("assignmentId")]
    Attempts = play._Attempts(Db, AssignmentIds)
    Resets: dict[str, int] = {}
    if AssignmentIds:
        for (AssignmentId,) in Db.query(BrainSmartAudit.assignment_id).filter(BrainSmartAudit.action == RESET, BrainSmartAudit.assignment_id.in_(AssignmentIds)).all():
            Resets[AssignmentId] = Resets.get(AssignmentId, 0) + 1
    for Lesson in Lessons:
        for Round in Lesson["rounds"]:
            Id = Round.get("assignmentId")
            if not Id:
                continue
            Tries = Attempts.get(Id, [])
            Counted = _Counted(Tries)
            Round["finishReason"] = Counted.finish_reason if Counted else None
            Round["resets"] = Resets.get(Id, 0)
            Round["canReset"] = Round["status"] != "WITHDRAWN" and any(Try.kind == play.SCORED and Try.status != play.VOID for Try in Tries)
            Round["needsLook"] = _NeedsLook(Tries)
    UserItem = Db.get(User, StudentItem.user_id)
    LevelItem = Db.get(Level, StudentItem.current_level_id) if StudentItem.current_level_id else None
    return {
        "student": {
            "studentId": StudentItem.id,
            "studentCode": StudentItem.student_code,
            "name": UserItem.full_name if UserItem else StudentItem.student_code,
            "photoUrl": getattr(UserItem, "photo_url", None) if UserItem else None,
            "levelCode": LevelItem.level_code if LevelItem else None,
            "enabled": settings.IsEnabled(Db, StudentItem.current_level_id, StudentItem.centre_id),
        },
        "lessons": Lessons,
        "numberQuest": number_quest.Records(Db, StudentItem.id),
    }


def _Answers(Assignment: BrainSmartAssignment, Attempt: BrainSmartAttempt) -> dict[str, Any]:
    """A marked round's answers for the teacher: no drawing data."""
    Payload = play.ResultPayload(Assignment, Attempt)
    Payload.pop("challenge", None)
    return Payload


def RoundDetail(Db: Session, StudentItem: Student, AssignmentId: str) -> dict[str, Any]:
    Assignment = (
        Db.query(BrainSmartAssignment)
        .filter(BrainSmartAssignment.id == AssignmentId, BrainSmartAssignment.student_id == StudentItem.id)
        .first()
    )
    if Assignment is None:
        api_error(404, "BRAIN_SMART_NOT_FOUND", "This Brain Smart activity was not found.")
    At = play.Now()
    Tries = play._Attempts(Db, [Assignment.id])[Assignment.id]
    if play._Settle(Db, Assignment, Tries, At):
        Db.commit()
    Counted = _Counted(Tries)
    Public = json.loads(Assignment.public_json)
    Audit = (
        Db.query(BrainSmartAudit)
        .filter(BrainSmartAudit.assignment_id == Assignment.id, BrainSmartAudit.action == RESET)
        .order_by(BrainSmartAudit.created_at.asc())
        .all()
    )
    Actors = {Row.id: Row.full_name for Row in Db.query(User).filter(User.id.in_({Row.actor_user_id for Row in Audit if Row.actor_user_id})).all()} if Audit else {}
    Enabled = settings.IsEnabled(Db, Assignment.level_id, StudentItem.centre_id, Assignment.band)
    return {
        "assignmentId": Assignment.id,
        "levelCode": Assignment.level_code,
        "lessonNumber": Assignment.lesson_number,
        "dpsNumber": Assignment.dps_number,
        "title": Assignment.title,
        "skill": Assignment.skill,
        "intro": Public.get("intro"),
        "version": Assignment.version,
        "challengeId": Assignment.challenge_id,
        "format": Public.get("format"),
        "band": Assignment.band,
        "bandLabel": levels.BandLabel(Assignment.level_code, Assignment.band),
        "maxPoints": Assignment.max_points,
        "durationSeconds": round(Assignment.duration_ms / 1000),
        "unlockedAt": play._Iso(Assignment.unlocked_at),
        **play.RoundState(Assignment, Tries, Enabled, At),
        "counted": _Answers(Assignment, Counted) if Counted is not None else None,
        "attempts": [_AttemptRow(Row) for Row in reversed(Tries)],
        "practice": [_Answers(Assignment, Row) for Row in Tries if Row.kind == play.PRACTICE and Row.status == play.MARKED][-5:],
        "resets": [
            {"at": play._Iso(Row.created_at), "by": Actors.get(Row.actor_user_id or "", "Staff"), "reason": Row.reason}
            for Row in Audit
        ],
        "canReset": Assignment.withdrawn_at is None and any(Row.kind == play.SCORED and Row.status != play.VOID for Row in Tries),
        "withdrawnReason": Assignment.withdrawn_reason if Assignment.withdrawn_at is not None else None,
    }


def Reset(Db: Session, Actor: User, StudentItem: Student, AssignmentId: str, Reason: str | None) -> dict[str, Any]:
    """Set the counted round (and any open or interrupted scored round) aside
    so the student can play it again for a score. Nothing is deleted."""
    Reason = " ".join(str(Reason or "").split())
    if len(Reason) < MIN_REASON:
        api_error(422, "BRAIN_SMART_RESET_REASON", "Say why this round is being reset.")
    if len(Reason) > 300:
        api_error(422, "BRAIN_SMART_RESET_REASON", "Keep the reason under 300 characters.")
    Assignment = (
        Db.query(BrainSmartAssignment)
        .filter(BrainSmartAssignment.id == AssignmentId, BrainSmartAssignment.student_id == StudentItem.id)
        .with_for_update()
        .first()
    )
    if Assignment is None:
        api_error(404, "BRAIN_SMART_NOT_FOUND", "This Brain Smart activity was not found.")
    if Assignment.withdrawn_at is not None:
        api_error(409, "BRAIN_SMART_WITHDRAWN", "This activity was withdrawn, so it can't be reset.")
    At = play.Now()
    Tries = play._Attempts(Db, [Assignment.id])[Assignment.id]
    play._Settle(Db, Assignment, Tries, At)
    Scored = [Row for Row in Tries if Row.kind == play.SCORED and Row.status != play.VOID]
    if not Scored:
        Db.commit()
        api_error(409, "BRAIN_SMART_NOTHING_TO_RESET", "This round has not been played yet, so there is nothing to reset.")
    Counted = _Counted(Tries)
    Before = {
        "status": play.RoundState(Assignment, Tries, True, At)["status"],
        "points": Counted.points if Counted else None,
        "finishReason": Counted.finish_reason if Counted else None,
        "attempts": [Row.id for Row in Scored],
        "triesGranted": Assignment.tries_granted,
        "autoRestartUsed": Assignment.auto_restart_used,
    }
    for Row in Scored:
        Row.status = play.VOID
        Row.void_reason = f"Reset: {Reason}"
        if Row.finished_at is None:
            Row.finished_at = At
    for Row in Tries:
        if Row.kind == play.PRACTICE and Row.status == play.IN_PROGRESS:
            Row.status = play.VOID
            Row.void_reason = "Closed by a reset."
    Assignment.tries_granted = int(Assignment.tries_granted or 1) + 1
    # The new try gets its own automatic restart, as the first one did (C3).
    Assignment.auto_restart_used = False
    Db.add(BrainSmartAudit(
        action=RESET,
        assignment_id=Assignment.id,
        attempt_id=(Counted or Scored[-1]).id,
        actor_user_id=Actor.id if Actor else None,
        reason=Reason,
        before_json=json.dumps(Before),
        after_json=json.dumps({"status": "READY", "triesGranted": Assignment.tries_granted}),
    ))
    Db.commit()
    return RoundDetail(Db, StudentItem, Assignment.id)
