"""Playing a Brain Smart activity: the student's side.

The client's rules (26 Nov 2026):
- One valid scored attempt per activity; the first marked one counts (C1, C2).
  Replays afterwards are PRACTICE: marked, shown, never counted.
- No pause. The round starts on the server clock, a moment after Start so the
  page can get ready (C5); the deadline and the marking live on the server (C8).
- Answers are saved as the student gives them. When time runs out the last
  answers received inside the answer window are marked, Submit or not (C4).
- Interrupted (the page closed or the connection dropped before marking): one
  automatic fresh restart; the interrupted record is kept (C3). After that a
  teacher reset is needed; a further interruption is marked as it stands.
- After marking: the score, the child's answer, the correct answer and the
  explanation (C6).
Practice replays are possible only once the scored try is marked, so the
question is never seen before the attempt that counts.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import DPS, Lesson, Level, Student
from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt, BrainSmartItem
from app.services.brain_smart import assignments, content, grading, levels, settings, timing

SCORED = "SCORED"
PRACTICE = "PRACTICE"
IN_PROGRESS = "IN_PROGRESS"
MARKED = "MARKED"
INTERRUPTED = "INTERRUPTED"
VOID = "VOID"

LEAD_MS = 1500  # the round starts this long after Start, so the page is ready
GRACE_MS = 3000  # network allowance for answers sent at the last moment
EARLY_MS = 1000  # answers sent just before the answer phase (clock drift)


def Now() -> datetime:
    return datetime.now(timezone.utc)


def _Aware(Value: datetime | None) -> datetime | None:
    if Value is None:
        return None
    return Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)


def _Iso(Value: datetime | None) -> str | None:
    Value = _Aware(Value)
    return Value.isoformat() if Value else None


# ---------------------------------------------------------------- reading state

def _Attempts(Db: Session, AssignmentIds: list[str]) -> dict[str, list[BrainSmartAttempt]]:
    ByAssignment: dict[str, list[BrainSmartAttempt]] = {Id: [] for Id in AssignmentIds}
    if not AssignmentIds:
        return ByAssignment
    # In chunks: a report can ask about tens of thousands of activities.
    for Start in range(0, len(AssignmentIds), 500):
        for Row in (
            Db.query(BrainSmartAttempt)
            .filter(BrainSmartAttempt.assignment_id.in_(AssignmentIds[Start:Start + 500]))
            .order_by(BrainSmartAttempt.started_at.asc())
            .all()
        ):
            ByAssignment[Row.assignment_id].append(Row)
    return ByAssignment


def _Scored(Rows: list[BrainSmartAttempt]) -> list[BrainSmartAttempt]:
    return [Row for Row in Rows if Row.kind == SCORED and Row.status != VOID]


def FirstMarked(Rows: list[BrainSmartAttempt]) -> BrainSmartAttempt | None:
    return next((Row for Row in _Scored(Rows) if Row.status == MARKED), None)


def _LastReset(Rows: list[BrainSmartAttempt]) -> str | None:
    """The latest scored attempt set aside by a reset, if any."""
    Reset = [Row for Row in Rows if Row.kind == SCORED and Row.status == VOID and str(Row.void_reason or "").startswith("Reset:")]
    return Reset[-1].id if Reset else None


def _Open(Rows: list[BrainSmartAttempt], Kind: str) -> BrainSmartAttempt | None:
    return next((Row for Row in reversed(Rows) if Row.kind == Kind and Row.status == IN_PROGRESS), None)


def _Mark(Db: Session, Assignment: BrainSmartAssignment, Attempt: BrainSmartAttempt, Reason: str, At: datetime) -> None:
    Public = json.loads(Assignment.public_json)
    Key = json.loads(Assignment.key_json)
    Responses = json.loads(Attempt.responses_json or "{}")
    Attempt.points = float(grading.Score(Key, Responses, grading.FieldTypes(Public)))
    Attempt.status = MARKED
    Attempt.finish_reason = Reason
    Attempt.finished_at = At


def _Settle(Db: Session, Assignment: BrainSmartAssignment, Rows: list[BrainSmartAttempt], At: datetime) -> bool:
    """Finish any round whose time is over: a round with saved answers is
    marked from them (C4). A scored round with nothing saved was interrupted:
    it stays open for Start to deal with (C3). Returns True if anything changed."""
    Changed = False
    for Row in Rows:
        if Row.status != IN_PROGRESS:
            continue
        if At <= _Aware(Row.deadline_at) + timedelta(milliseconds=GRACE_MS):
            continue
        if Row.responses_json or Row.kind == PRACTICE:
            _Mark(Db, Assignment, Row, "TIME_UP", _Aware(Row.deadline_at))
            Changed = True
        elif Assignment.auto_restart_used:
            # Interrupted again after the automatic restart: marked as it
            # stands; a teacher reset gives another try (C3).
            _Mark(Db, Assignment, Row, "INTERRUPTED", _Aware(Row.deadline_at))
            Changed = True
    return Changed


def RoundState(Assignment: BrainSmartAssignment, Rows: list[BrainSmartAttempt], Enabled: bool, At: datetime) -> dict[str, Any]:
    First = FirstMarked(Rows)
    Open = _Open(Rows, SCORED)
    if Assignment.withdrawn_at is not None:
        # Withdrawn by an admin (corrections.Withdraw): shown, never counted.
        Status = "WITHDRAWN"
    elif First is not None:
        Status = "DONE"
    elif Open is not None and At <= _Aware(Open.deadline_at) + timedelta(milliseconds=GRACE_MS):
        Status = "IN_PROGRESS"
    elif Open is not None or any(Row.status == INTERRUPTED for Row in _Scored(Rows)):
        Status = "INTERRUPTED"
    else:
        Status = "READY"
    if Status in ("READY", "INTERRUPTED") and not Enabled:
        Status = "PAUSED"
    return {
        "assignmentId": Assignment.id,
        "status": Status,
        "points": First.points if First else None,
        "maxPoints": Assignment.max_points,
        "scoredAttemptId": First.id if First else None,
        "completedAt": _Iso(First.finished_at) if First else None,
        "practiceCount": sum(1 for Row in Rows if Row.kind == PRACTICE and Row.status == MARKED),
        "restartAvailable": not Assignment.auto_restart_used,
    }


def _Round(Assignment: BrainSmartAssignment, Rows: list[BrainSmartAttempt], Enabled: bool, At: datetime) -> dict[str, Any]:
    return {
        "sheet": Assignment.dps_number,
        "dpsId": Assignment.dps_id,
        "dpsNumber": Assignment.dps_number,
        "title": Assignment.title,
        "skill": Assignment.skill,
        "durationSeconds": round(Assignment.duration_ms / 1000),
        "unlockedAt": _Iso(Assignment.unlocked_at),
        **RoundState(Assignment, Rows, Enabled, At),
    }


# A DPS submitted before Brain Smart was switched on: no activity, ever.
BEFORE_START = "BEFORE_START"

def LessonRounds(Db: Session, StudentItem: Student, LessonIds: list[str] | None = None) -> list[dict[str, Any]]:
    """Every lesson the student has Brain Smart in, with its rounds (locked
    ones too, where the content is approved) and the lesson's totals and
    star. Lessons are those with an unlocked round, in level and lesson
    order."""
    At = Now()
    Rows = assignments.EnsureAssignments(Db, StudentItem, LessonIds)
    if not Rows:
        return []
    ByAssignment = _Attempts(Db, [Row.id for Row in Rows])
    Changed = False
    for Row in Rows:
        Changed = _Settle(Db, Row, ByAssignment[Row.id], At) or Changed
    if Changed:
        Db.commit()
    LessonIdsSeen = sorted({Row.lesson_id for Row in Rows})
    LessonRows = {Item.id: Item for Item in Db.query(Lesson).filter(Lesson.id.in_(LessonIdsSeen)).all()}
    LevelRows = {Item.id: Item for Item in Db.query(Level).filter(Level.id.in_({Item.level_id for Item in LessonRows.values()})).all()}
    DpsRows = Db.query(DPS).filter(DPS.lesson_id.in_(LessonIdsSeen), DPS.is_active.is_(True)).all()
    Enabled: dict[tuple[str, str | None], bool] = {}
    # Which locked slots have approved content to show: one query per band.
    ByBand: dict[str, set[int]] = {}
    for Id in LessonIdsSeen:
        Band = levels.BandFor(LevelRows[LessonRows[Id].level_id].level_code, LessonRows[Id].lesson_number)
        if Band:
            ByBand.setdefault(Band, set()).add(int(LessonRows[Id].lesson_number))
    Approved: set[tuple[str, int, int]] = set()
    for Band, Numbers in ByBand.items():
        for Number, Sheet in Db.query(BrainSmartItem.lesson_number, BrainSmartItem.sheet).filter(
            BrainSmartItem.band == Band, BrainSmartItem.lesson_number.in_(sorted(Numbers)), BrainSmartItem.review_status == content.APPROVED
        ).all():
            Approved.add((Band, int(Number), int(Sheet)))
    # A sheet submitted before Brain Smart was switched on never gets an
    # activity (15 Dec 2026): its row says so instead of "locked".
    Submitted = set(assignments.FirstSubmissions(Db, StudentItem.id, [Item.id for Item in DpsRows]))
    ByLesson: dict[str, list[BrainSmartAssignment]] = {}
    for Row in Rows:
        ByLesson.setdefault(Row.lesson_id, []).append(Row)
    Out = []
    for LessonId, Assigned in ByLesson.items():
        LessonItem = LessonRows[LessonId]
        LevelItem = LevelRows[LessonItem.level_id]
        Band = levels.BandFor(LevelItem.level_code, LessonItem.lesson_number)
        if (LevelItem.id, Band) not in Enabled:
            Enabled[(LevelItem.id, Band)] = settings.IsEnabled(Db, LevelItem.id, StudentItem.centre_id, Band)
        On = Enabled[(LevelItem.id, Band)]
        ByDps = {Row.dps_id: Row for Row in Assigned}
        Rounds = []
        for DpsItem in sorted((Item for Item in DpsRows if Item.lesson_id == LessonId), key=lambda Item: Item.dps_number):
            Sheet = levels.SheetFor(DpsItem.dps_number)
            if not Sheet:
                continue
            if DpsItem.id in ByDps:
                Rounds.append(_Round(ByDps[DpsItem.id], ByAssignment[ByDps[DpsItem.id].id], On, At))
            elif On and Band and (Band, LessonItem.lesson_number, Sheet) in Approved:
                Status = BEFORE_START if DpsItem.id in Submitted else "LOCKED"
                Rounds.append({"sheet": Sheet, "dpsId": DpsItem.id, "dpsNumber": DpsItem.dps_number, "status": Status, "dpsTitle": DpsItem.dps_title})
        Done = [Round for Round in Rounds if Round["status"] == "DONE"]
        Counted = [Round for Round in Rounds if Round["status"] not in ("WITHDRAWN", BEFORE_START)]
        Out.append({
            "lessonId": LessonId,
            "lessonNumber": LessonItem.lesson_number,
            "lessonTitle": LessonItem.lesson_title,
            "levelId": LevelItem.id,
            "levelCode": LevelItem.level_code,
            "enabled": On,
            "rounds": Rounds,
            "available": len(Counted),
            "done": len(Done),
            "points": sum(Round["points"] or 0 for Round in Done),
            "maxPoints": sum(Round["maxPoints"] for Round in Done),
            "star": bool(Counted) and len(Done) == len(Counted),
        })
    Out.sort(key=lambda Row: (Row["levelCode"], Row["lessonNumber"]))
    return Out


def CardForDps(Db: Session, StudentItem: Student, DpsId: str) -> dict[str, Any]:
    """The Brain Smart card on a DPS result page."""
    Assignment = assignments.AssignmentForDps(Db, StudentItem, DpsId)
    if Assignment is None:
        return {"available": False}
    At = Now()
    Rows = _Attempts(Db, [Assignment.id])[Assignment.id]
    if _Settle(Db, Assignment, Rows, At):
        Db.commit()
    Enabled = settings.IsEnabled(Db, Assignment.level_id, StudentItem.centre_id, Assignment.band)
    return {"available": True, "levelCode": Assignment.level_code, "lessonNumber": Assignment.lesson_number, **_Round(Assignment, Rows, Enabled, At)}


def CardForAttempt(Db: Session, StudentItem: Student, AttemptId: str) -> dict[str, Any]:
    """The card for the DPS result page, found from the DPS attempt shown."""
    from app.models import Attempt

    Row = Db.query(Attempt.dps_id).filter(Attempt.id == AttemptId, Attempt.student_id == StudentItem.id).first()
    if Row is None:
        return {"available": False}
    return CardForDps(Db, StudentItem, Row[0])


# ---------------------------------------------------------------- one activity

def _OwnAssignment(Db: Session, StudentItem: Student, AssignmentId: str, Lock: bool = False) -> BrainSmartAssignment:
    Query = Db.query(BrainSmartAssignment).filter(BrainSmartAssignment.id == AssignmentId, BrainSmartAssignment.student_id == StudentItem.id)
    if Lock:
        Query = Query.with_for_update()
    Row = Query.first()
    if Row is None:
        api_error(404, "BRAIN_SMART_NOT_FOUND", "This Brain Smart activity was not found.")
    return Row


def _OwnAttempt(Db: Session, StudentItem: Student, AttemptId: str, Lock: bool = False) -> BrainSmartAttempt:
    Query = Db.query(BrainSmartAttempt).filter(BrainSmartAttempt.id == AttemptId, BrainSmartAttempt.student_id == StudentItem.id)
    if Lock:
        Query = Query.with_for_update()
    Row = Query.first()
    if Row is None:
        api_error(404, "BRAIN_SMART_NOT_FOUND", "This Brain Smart round was not found.")
    return Row


def Intro(Assignment: BrainSmartAssignment) -> dict[str, Any]:
    """What the page shows before Start: nothing of the challenge itself."""
    Public = json.loads(Assignment.public_json)
    return {
        "title": Assignment.title,
        "skill": Assignment.skill,
        "intro": Public.get("intro"),
        "theme": Public.get("theme"),
        "durationSeconds": round(Assignment.duration_ms / 1000),
        "answerTypes": sorted({str(Field.get("type")) for Field in Public.get("fields") or []}),
    }


READ_ALOUD_BANDS = ("BLM", "YLP", "PL-1")


def SpokenIntro(Band: str | None, Public: dict[str, Any]) -> str | None:
    if Band not in READ_ALOUD_BANDS:
        return None
    Text = Public.get("spoken_intro")
    return " ".join(str(Text).split()) if isinstance(Text, str) and Text.strip() else None


def ActivityPayload(Db: Session, StudentItem: Student, AssignmentId: str) -> dict[str, Any]:
    Assignment = _OwnAssignment(Db, StudentItem, AssignmentId)
    At = Now()
    Rows = _Attempts(Db, [Assignment.id])[Assignment.id]
    if _Settle(Db, Assignment, Rows, At):
        Db.commit()
    Enabled = settings.IsEnabled(Db, Assignment.level_id, StudentItem.centre_id, Assignment.band)
    return {
        "levelCode": Assignment.level_code,
        "lessonNumber": Assignment.lesson_number,
        "dpsId": Assignment.dps_id,
        "dpsNumber": Assignment.dps_number,
        **Intro(Assignment),
        **RoundState(Assignment, Rows, Enabled, At),
        # Tap-to-hear for the youngest (F5), muted until tapped; only when the
        # pack gives a spoken intro (the updated pack's `spoken_intro`).
        "spokenIntro": SpokenIntro(Assignment.band, json.loads(Assignment.public_json)),
        # Reset by the teacher and not played again yet: the page says so.
        "resetByTeacher": not _Scored(Rows) and _LastReset(Rows) is not None,
        "practice": [
            {"attemptId": Row.id, "points": Row.points, "finishedAt": _Iso(Row.finished_at)}
            for Row in Rows if Row.kind == PRACTICE and Row.status == MARKED
        ],
    }


def _RoundPayload(Assignment: BrainSmartAssignment, Attempt: BrainSmartAttempt, At: datetime) -> dict[str, Any]:
    return {
        "attemptId": Attempt.id,
        "kind": Attempt.kind,
        "challenge": json.loads(Assignment.public_json),
        "serverNow": _Iso(At),
        "startsAt": _Iso(Attempt.started_at),
        "answerOpensAt": _Iso(Attempt.answer_opens_at),
        "deadlineAt": _Iso(Attempt.deadline_at),
        "responses": json.loads(Attempt.responses_json or "{}"),
        "restarted": bool(Attempt.replaces_attempt_id),
    }


def _NewAttempt(Assignment: BrainSmartAssignment, StudentItem: Student, Kind: str, At: datetime, Replaces: str | None = None) -> BrainSmartAttempt:
    # A frozen activity left short because a round was open at startup gets
    # its two minutes now, before the new round's times are set.
    timing.FitAssignment(Assignment)
    Starts = At + timedelta(milliseconds=LEAD_MS)
    return BrainSmartAttempt(
        assignment_id=Assignment.id,
        student_id=StudentItem.id,
        kind=Kind,
        status=IN_PROGRESS,
        started_at=Starts,
        answer_opens_at=Starts + timedelta(milliseconds=Assignment.window_start_ms),
        deadline_at=Starts + timedelta(milliseconds=Assignment.window_end_ms),
        max_points=Assignment.max_points,
        replaces_attempt_id=Replaces,
    )


def Start(Db: Session, StudentItem: Student, AssignmentId: str, Kind: str = SCORED) -> dict[str, Any]:
    Kind = PRACTICE if str(Kind or "").upper() == PRACTICE else SCORED
    Assignment = _OwnAssignment(Db, StudentItem, AssignmentId, Lock=True)
    if Assignment.withdrawn_at is not None:
        api_error(409, "BRAIN_SMART_WITHDRAWN", "This activity was taken out by MathPath, so it can't be played.")
    At = Now()
    Rows = _Attempts(Db, [Assignment.id])[Assignment.id]
    _Settle(Db, Assignment, Rows, At)
    First = FirstMarked(Rows)
    # Start sent twice (a double tap, two tabs) before the round has even
    # begun: the same round, so the second Start never costs the child
    # their one automatic restart.
    Same = _Open(Rows, Kind)
    if Same is not None and At < _Aware(Same.started_at):
        Db.commit()
        return _RoundPayload(Assignment, Same, At)
    if Kind == PRACTICE:
        if First is None:
            api_error(409, "BRAIN_SMART_PLAY_FIRST", "Play the Brain Smart round first. Practice opens after it.")
        Open = _Open(Rows, PRACTICE)
        if Open is not None:
            Open.status = VOID
            Open.void_reason = "A new practice round was started."
        Attempt = _NewAttempt(Assignment, StudentItem, PRACTICE, At)
        Db.add(Attempt)
        Db.commit()
        return _RoundPayload(Assignment, Attempt, At)

    if First is not None:
        Db.commit()
        api_error(409, "BRAIN_SMART_ALREADY_DONE", "This Brain Smart round is done. You can play it again as practice.")
    if not settings.IsEnabled(Db, Assignment.level_id, StudentItem.centre_id, Assignment.band):
        Db.commit()
        api_error(409, "BRAIN_SMART_PAUSED", "Brain Smart is paused for this level.")
    Open = _Open(Rows, SCORED)
    # After a teacher reset, the new try is linked to the attempt it replaces.
    Replaces = None if _Scored(Rows) else _LastReset(Rows)
    if Open is not None:
        # Start again while a round is open: the page was closed or the
        # connection dropped before marking (C3).
        if Assignment.auto_restart_used:
            _Mark(Db, Assignment, Open, "INTERRUPTED", At)
            Db.commit()
            api_error(409, "BRAIN_SMART_ALREADY_DONE", "This round was interrupted again, so it has been marked as it stood. Your teacher can reset it.")
        Open.status = INTERRUPTED
        Open.finished_at = At
        Assignment.auto_restart_used = True
        Replaces = Open.id
    Attempt = _NewAttempt(Assignment, StudentItem, SCORED, At, Replaces)
    Db.add(Attempt)
    Db.commit()
    return _RoundPayload(Assignment, Attempt, At)


def SaveResponses(Db: Session, StudentItem: Student, AttemptId: str, Responses: Any) -> dict[str, Any]:
    Attempt = _OwnAttempt(Db, StudentItem, AttemptId, Lock=True)
    At = Now()
    if Attempt.status != IN_PROGRESS:
        return {"saved": False, "status": Attempt.status}
    if At < _Aware(Attempt.answer_opens_at) - timedelta(milliseconds=EARLY_MS):
        api_error(409, "BRAIN_SMART_NOT_ANSWER_TIME", "Answers open in the Answer phase.")
    if At > _Aware(Attempt.deadline_at) + timedelta(milliseconds=GRACE_MS):
        return {"saved": False, "status": Attempt.status, "timeUp": True}
    Assignment = Db.get(BrainSmartAssignment, Attempt.assignment_id)
    Clean = grading.CleanResponses(json.loads(Assignment.public_json), Responses)
    Attempt.responses_json = json.dumps(Clean, ensure_ascii=False)
    Attempt.responses_saved_at = At
    Db.commit()
    return {"saved": True, "savedAt": _Iso(At)}


def Finish(Db: Session, StudentItem: Student, AttemptId: str, Responses: Any = None) -> dict[str, Any]:
    """Submit (or the time ran out on the page). Answers sent with it count
    only inside the answer window; otherwise the last saved ones do."""
    Attempt = _OwnAttempt(Db, StudentItem, AttemptId, Lock=True)
    At = Now()
    Assignment = Db.get(BrainSmartAssignment, Attempt.assignment_id)
    if Attempt.status == IN_PROGRESS:
        InWindow = _Aware(Attempt.answer_opens_at) - timedelta(milliseconds=EARLY_MS) <= At <= _Aware(Attempt.deadline_at) + timedelta(milliseconds=GRACE_MS)
        if Responses is not None and InWindow:
            Attempt.responses_json = json.dumps(grading.CleanResponses(json.loads(Assignment.public_json), Responses), ensure_ascii=False)
            Attempt.responses_saved_at = At
        if At < _Aware(Attempt.answer_opens_at) - timedelta(milliseconds=EARLY_MS):
            api_error(409, "BRAIN_SMART_NOT_ANSWER_TIME", "Answers open in the Answer phase.")
        # Sent before the answer window closed: the student submitted. At or
        # after it: the time ran out (the page sends what it had).
        Reason = "SUBMITTED" if At < _Aware(Attempt.deadline_at) else "TIME_UP"
        _Mark(Db, Assignment, Attempt, Reason, min(At, _Aware(Attempt.deadline_at)))
        Db.commit()
    if Attempt.status == VOID:
        # Set aside while it was being played: a teacher reset, or MathPath
        # withdrew the activity.
        if str(Attempt.void_reason or "").startswith("Reset:"):
            api_error(409, "BRAIN_SMART_ROUND_RESET", "Your teacher reset this round while you were playing. Start it again from Brain Smart.")
        api_error(409, "BRAIN_SMART_WITHDRAWN", "This activity was taken out by MathPath, so this round doesn't count.")
    if Attempt.status != MARKED:
        api_error(409, "BRAIN_SMART_NOT_MARKED", "This round has no result.")
    return Result(Db, StudentItem, Attempt.id)


def Result(Db: Session, StudentItem: Student, AttemptId: str) -> dict[str, Any]:
    Attempt = _OwnAttempt(Db, StudentItem, AttemptId)
    if Attempt.status != MARKED:
        api_error(409, "BRAIN_SMART_NOT_MARKED", "This round has no result yet.")
    Assignment = Db.get(BrainSmartAssignment, Attempt.assignment_id)
    return ResultPayload(Assignment, Attempt)


def ResultPayload(Assignment: BrainSmartAssignment, Attempt: BrainSmartAttempt) -> dict[str, Any]:
    """The marked round: score, each answer next to the right one, and the
    explanation. Only ever built for a MARKED attempt."""
    Public = json.loads(Assignment.public_json)
    Key = json.loads(Assignment.key_json)
    Responses = json.loads(Attempt.responses_json or "{}")
    Types = grading.FieldTypes(Public)
    Fields = []
    for Field in Public.get("fields") or []:
        Name = str(Field.get("id"))
        Expected = (Key.get("fields") or {}).get(Name)
        Given = Responses.get(Name)
        Fields.append({
            "field": Field,
            "given": Given,
            "correct": Expected,
            "right": bool(grading.Score({"fields": {Name: Expected}}, {Name: Given}, {Name: Types.get(Name, "")})),
        })
    return {
        "attemptId": Attempt.id,
        "assignmentId": Assignment.id,
        "kind": Attempt.kind,
        "title": Assignment.title,
        "skill": Assignment.skill,
        "points": Attempt.points,
        "maxPoints": Attempt.max_points,
        "finishReason": Attempt.finish_reason,
        "finishedAt": _Iso(Attempt.finished_at),
        "feedback": Key.get("feedback"),
        "fields": Fields,
        "challenge": Public,
    }
