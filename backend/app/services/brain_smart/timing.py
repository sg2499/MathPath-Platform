"""Every Brain Smart activity runs two minutes (the client, 14 Dec 2026).

The pack's activities run 20 to 30 seconds. Each one is lengthened to
ROUND_MS start to finish by giving all the extra time to the answer phase:
get ready, watch, cover-up and work-it-out keep the pack's timings, so no
animation is slowed down, and "Time's up" simply moves along. The renderer
draws each phase from its own start, so nothing else changes.

Applied to:
- every content item (each version, every band, lesson and sheet), at
  import and once at startup for items already imported;
- every student's frozen activity, at startup and again just before a new
  round starts (so a round that was open during the deploy keeps its own
  timings and the next one is two minutes; a round left open long ago
  doesn't hold anything back). A centre's extra watch and
  answer seconds still come on top of the two minutes.

Rounds already played keep their own deadline and result; nothing about a
score, XP or coins changes.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

LOG = logging.getLogger(__name__)
ROUND_MS = 120_000


def Lengthen(Public: dict[str, Any], TargetMs: int = ROUND_MS) -> dict[str, Any] | None:
    """A copy of the activity's public data lengthened to TargetMs, or None
    when it is already that long (or longer) or has no answer phase."""
    Phases = Public.get("phases") or []
    Answer = next((Phase for Phase in Phases if Phase.get("name") == "answer"), None)
    Duration = int(Public.get("duration_ms") or (int(Phases[-1]["end_ms"]) if Phases else 0))
    Extra = int(TargetMs) - Duration
    if Answer is None or Extra <= 0:
        return None
    Data = json.loads(json.dumps(Public))
    AnswerEnd = int(Answer["end_ms"])
    for Phase in Data["phases"]:
        if Phase.get("name") == "answer":
            Phase["end_ms"] = int(Phase["end_ms"]) + Extra
        elif int(Phase["start_ms"]) >= AnswerEnd:
            Phase["start_ms"] = int(Phase["start_ms"]) + Extra
            Phase["end_ms"] = int(Phase["end_ms"]) + Extra
    New = next(Phase for Phase in Data["phases"] if Phase.get("name") == "answer")
    Data["duration_ms"] = Duration + Extra
    Data["response_window"] = {"start_ms": int(New["start_ms"]), "end_ms": int(New["end_ms"])}
    return Data


def _Fit(Row: Any, TargetMs: int) -> bool:
    """Lengthen one item or frozen activity row in place. True if changed."""
    if int(Row.duration_ms or 0) >= TargetMs:
        return False
    Data = Lengthen(json.loads(Row.public_json), TargetMs)
    if Data is None:
        return False
    Row.public_json = json.dumps(Data, separators=(",", ":"), ensure_ascii=False)
    Row.duration_ms = int(Data["duration_ms"])
    Row.window_start_ms = int(Data["response_window"]["start_ms"])
    Row.window_end_ms = int(Data["response_window"]["end_ms"])
    return True


def AssignmentTarget(Assignment: Any) -> int:
    return ROUND_MS + int(Assignment.extra_watch_ms or 0) + int(Assignment.extra_answer_ms or 0)


def FitItem(Item: Any) -> bool:
    return _Fit(Item, ROUND_MS)


def FitAssignment(Assignment: Any) -> bool:
    return _Fit(Assignment, AssignmentTarget(Assignment))


def ensure_two_minute_rounds(Db: Session, At: datetime | None = None) -> dict[str, int]:
    """Startup: lengthen every item and every frozen activity that is still
    shorter than two minutes. Safe to run on every start: once done, the
    queries find nothing. A frozen activity with a round open right now is
    left for its next Start."""
    from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt, BrainSmartItem

    Items = 0
    for Item in Db.query(BrainSmartItem).filter(BrainSmartItem.duration_ms < ROUND_MS).all():
        Items += FitItem(Item)
    # Only a round still running now (its deadline not yet passed) holds its
    # activity back; a round left open long ago is settled by its own
    # deadline, which is kept on the round itself.
    Cutoff = (At or datetime.now(timezone.utc)) - timedelta(minutes=10)
    Open = {
        Id
        for (Id, Deadline) in Db.query(BrainSmartAttempt.assignment_id, BrainSmartAttempt.deadline_at).filter(BrainSmartAttempt.status == "IN_PROGRESS").all()
        if Deadline is not None and (Deadline if Deadline.tzinfo else Deadline.replace(tzinfo=timezone.utc)) > Cutoff
    }
    Assignments = 0
    Skipped = 0
    Short = Db.query(BrainSmartAssignment).filter(
        BrainSmartAssignment.duration_ms < ROUND_MS + BrainSmartAssignment.extra_watch_ms + BrainSmartAssignment.extra_answer_ms
    )
    for Assignment in Short.all():
        if Assignment.id in Open:
            Skipped += 1
            continue
        Assignments += FitAssignment(Assignment)
    Db.commit()
    if Items or Assignments or Skipped:
        LOG.info("Brain Smart: two-minute rounds: %s items, %s student activities (%s left for their next start)", Items, Assignments, Skipped)
    return {"items": Items, "assignments": Assignments, "skipped": Skipped}
