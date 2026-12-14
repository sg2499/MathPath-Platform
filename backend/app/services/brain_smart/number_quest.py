"""Number Quest: the optional bonus game (the client's G2, G3).

Find 1 to 50 in order on a slowly turning board in two minutes (the
pack's one minute, lengthened by the client on 14 Dec 2026). Rebuilt from
the pack's Play_Number_Quest.html: the same board (50 places on five rings
around one centre), turning speed, hit size and timings
(app/assets/brain_smart/number_quest.json). The pack plays one fixed video;
here the server shuffles which number sits where for every run, so a board
can't be learnt by heart.

For PL-2 and above (portal levels whose content is PL-2 to MM-2), where
Brain Smart is on for the student's level at their centre, once the student
has submitted a DPS of that level. Optional and unlimited.

The server keeps the clock and the board and checks the taps it is sent:
each number in order, inside the two minutes, at a time when that number was
under the finger, not faster than a person can tap, and never later than
the server's own clock allows. The score is the highest number reached in
order out of 50; the time is kept only when all 50 are found. First and
personal-best results are kept per level and shown to the student and their
teacher. No ranking.
"""
from __future__ import annotations

import json
import math
import secrets
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import DPS, Attempt, Lesson, Level, Student
from app.models.brain_smart import BrainSmartBonusRun
from app.services.brain_smart import levels, play, settings

GAME = "NUMBER_QUEST"
BANDS = ("PL-2", "PL-3", "PL-4", "IM-1", "IM-2", "IM-3", "IM-4", "MM-1", "MM-2")
LEAD_MS = 1500
GRACE_MS = 3000
MIN_GAP_MS = 120  # quicker than this between two finds is not a person tapping
HIT_SLACK = 1.6  # taps are checked a little more generously than the page does
IN_PROGRESS = "IN_PROGRESS"
FINISHED = "FINISHED"
ABANDONED = "ABANDONED"
ASSET = Path(__file__).resolve().parents[2] / "assets" / "brain_smart" / "number_quest.json"


@lru_cache(maxsize=1)
def Spec() -> dict[str, Any]:
    return json.loads(ASSET.read_text(encoding="utf-8"))


_MASK = 0xFFFFFFFF


def _Imul(A: int, B: int) -> int:
    return (A * B) & _MASK


def _Hash(Value: str) -> int:
    """FNV-1a over code points, as the pack's hash()."""
    N = 2166136261
    for Char in Value:
        N = _Imul(N ^ ord(Char), 16777619)
    return N


class _PackRandom:
    """The pack's random() (worksheet-bank.js, number-quest.js), step for step,
    so the server builds exactly the board createBoard(seed) builds."""

    def __init__(self, Seed: str) -> None:
        self.State = _Hash(Seed)

    def Next(self) -> float:
        self.State = (self.State + 0x6D2B79F5) & _MASK
        S = self.State
        X = _Imul(S ^ (S >> 15), S | 1)
        X = (X ^ ((X + _Imul(X ^ (X >> 7), X | 61)) & _MASK)) & _MASK
        return ((X ^ (X >> 14)) & _MASK) / 4294967296

    def Int(self, Low: int, High: int) -> int:
        return Low + math.floor(self.Next() * (High - Low + 1))


def Board(Seed: str) -> dict[str, Any]:
    """The numbers' places for a run: the pack's 50 places, numbers shuffled
    and the board's starting turn chosen from the seed, exactly as the pack's
    number-quest.js createBoard(seed) does."""
    Data = Spec()
    Rng = _PackRandom("number-quest|" + str(Seed))
    Numbers = list(range(int(Data["first_number"]), int(Data["last_number"]) + 1))
    for I in range(len(Numbers) - 1, 0, -1):
        J = Rng.Int(0, I)
        Numbers[I], Numbers[J] = Numbers[J], Numbers[I]
    Turn = Rng.Int(0, 359)
    return {
        "width": Data["width"],
        "height": Data["height"],
        "centerX": Data["center_x"],
        "centerY": Data["center_y"],
        "hitRadius": Data["hit_radius_px"],
        "degreesPerSecond": Data["angular_velocity_deg_per_second"],
        "readyMs": Data["ready_ms"],
        "huntMs": Data["hunt_ms"],
        "lastNumber": Data["last_number"],
        "cells": [
            {"number": Number, "radius": Place["radius_px"], "angle": round(float(Place["angle_deg"]) + Turn, 8)}
            for Number, Place in zip(Numbers, Data["places"])
        ],
    }


def Position(BoardData: dict[str, Any], Number: int, AtMs: float) -> tuple[float, float]:
    """Where a number is AtMs after the hunt started (clockwise from the
    right, screen y down, as the pack's page works it out)."""
    Cell = next(Cell for Cell in BoardData["cells"] if Cell["number"] == Number)
    Angle = math.radians(Cell["angle"] + (AtMs / 1000.0) * BoardData["degreesPerSecond"])
    return BoardData["centerX"] + Cell["radius"] * math.cos(Angle), BoardData["centerY"] + Cell["radius"] * math.sin(Angle)


def CheckTaps(BoardData: dict[str, Any], Taps: Any, ServerElapsedMs: float) -> tuple[int, int | None, list[dict[str, Any]]]:
    """(highest number reached in order, time for all 50 or None, the taps
    kept). Stops at the first tap that doesn't hold up."""
    Kept: list[dict[str, Any]] = []
    if not isinstance(Taps, list):
        return 0, None, Kept
    Limit = min(float(BoardData["huntMs"]), ServerElapsedMs + GRACE_MS)
    Reach = float(BoardData["hitRadius"]) * HIT_SLACK
    Last = -math.inf
    for Expected, Tap in enumerate(Taps, start=1):
        if Expected > BoardData["lastNumber"] or not isinstance(Tap, dict):
            break
        try:
            Number, At, X, Y = int(Tap.get("n")), float(Tap.get("t")), float(Tap.get("x")), float(Tap.get("y"))
        except (TypeError, ValueError):
            break
        if Number != Expected or not (0 <= At <= Limit) or At - Last < MIN_GAP_MS:
            break
        PX, PY = Position(BoardData, Number, At)
        if math.hypot(X - PX, Y - PY) > Reach:
            break
        Kept.append({"n": Number, "t": round(At), "x": round(X, 1), "y": round(Y, 1)})
        Last = At
    Highest = len(Kept)
    Done = Kept[-1]["t"] if Highest == BoardData["lastNumber"] else None
    return Highest, Done, Kept


# ---------------------------------------------------------------- who can play

def _LevelFor(Db: Session, StudentItem: Student) -> Level | None:
    return Db.get(Level, StudentItem.current_level_id) if StudentItem.current_level_id else None


def Access(Db: Session, StudentItem: Student) -> dict[str, Any]:
    LevelItem = _LevelFor(Db, StudentItem)
    if LevelItem is None:
        return {"available": False, "reason": "NO_LEVEL"}
    Band = levels.BandFor(LevelItem.level_code, 1)
    if Band not in BANDS:
        return {"available": False, "reason": "LEVEL", "levelCode": LevelItem.level_code}
    if not settings.IsEnabled(Db, LevelItem.id, StudentItem.centre_id):
        return {"available": False, "reason": "OFF", "levelCode": LevelItem.level_code}
    Submitted = (
        Db.query(Attempt.id)
        .join(DPS, DPS.id == Attempt.dps_id)
        .join(Lesson, Lesson.id == DPS.lesson_id)
        .filter(
            Attempt.student_id == StudentItem.id,
            Attempt.status.in_(("SUBMITTED", "AUTO_SUBMITTED")),
            Attempt.submitted_at.isnot(None),
            Lesson.level_id == LevelItem.id,
        )
        .first()
    )
    if Submitted is None:
        return {"available": False, "reason": "LOCKED", "levelCode": LevelItem.level_code, "levelId": LevelItem.id}
    return {"available": True, "levelCode": LevelItem.level_code, "levelId": LevelItem.id}


def _Run(Row: BrainSmartBonusRun) -> dict[str, Any]:
    return {
        "runId": Row.id,
        "highest": Row.highest_in_order or 0,
        "completionMs": Row.completion_ms,
        "finishedAt": play._Iso(Row.finished_at),
    }


def Records(Db: Session, StudentId: str, LevelId: str | None = None) -> list[dict[str, Any]]:
    """Per level: the first finished run, the personal best (highest
    reached, then the quicker full board) and how many runs."""
    Query = Db.query(BrainSmartBonusRun).filter(BrainSmartBonusRun.student_id == StudentId, BrainSmartBonusRun.game == GAME, BrainSmartBonusRun.status == FINISHED)
    if LevelId:
        Query = Query.filter(BrainSmartBonusRun.level_id == LevelId)
    ByLevel: dict[str, list[BrainSmartBonusRun]] = {}
    for Row in Query.order_by(BrainSmartBonusRun.finished_at.asc()).all():
        ByLevel.setdefault(Row.level_id or "", []).append(Row)
    Codes = {Row.id: Row.level_code for Row in Db.query(Level).filter(Level.id.in_([Id for Id in ByLevel if Id])).all()} if ByLevel else {}
    Out = []
    for Id, Rows in ByLevel.items():
        Best = max(Rows, key=lambda Row: (Row.highest_in_order or 0, -(Row.completion_ms or 10**9)))
        Out.append({
            "levelId": Id or None,
            "levelCode": Codes.get(Id),
            "first": _Run(Rows[0]),
            "best": _Run(Best),
            "runs": len(Rows),
            "lastPlayedAt": play._Iso(Rows[-1].finished_at),
        })
    Out.sort(key=lambda Row: Row["lastPlayedAt"] or "", reverse=True)
    return Out


def Overview(Db: Session, StudentItem: Student) -> dict[str, Any]:
    Data = Access(Db, StudentItem)
    Spec_ = Spec()
    Mine = Records(Db, StudentItem.id, Data.get("levelId"))
    return {
        **Data,
        "title": Spec_["title"],
        "instruction": Spec_["instruction"],
        "seconds": round(Spec_["hunt_ms"] / 1000),
        "lastNumber": Spec_["last_number"],
        "record": Mine[0] if Mine and Data.get("levelId") else None,
    }


# ---------------------------------------------------------------- playing

def Start(Db: Session, StudentItem: Student) -> dict[str, Any]:
    Data = Access(Db, StudentItem)
    if not Data["available"]:
        api_error(409, "NUMBER_QUEST_LOCKED", "Number Quest isn't open for you yet.")
    At = play.Now()
    for Row in Db.query(BrainSmartBonusRun).filter(BrainSmartBonusRun.student_id == StudentItem.id, BrainSmartBonusRun.status == IN_PROGRESS).all():
        Row.status = ABANDONED
        Row.finished_at = At
    Seed = secrets.token_hex(12)
    BoardData = Board(Seed)
    Starts = At + timedelta(milliseconds=LEAD_MS)
    Row = BrainSmartBonusRun(
        student_id=StudentItem.id,
        level_id=Data["levelId"],
        game=GAME,
        seed=Seed,
        board_json=json.dumps(BoardData),
        started_at=Starts,
        status=IN_PROGRESS,
    )
    Db.add(Row)
    Db.commit()
    return {
        "runId": Row.id,
        "serverNow": play._Iso(At),
        "startsAt": play._Iso(Starts),
        "huntStartsAt": play._Iso(Starts + timedelta(milliseconds=BoardData["readyMs"])),
        "huntEndsAt": play._Iso(Starts + timedelta(milliseconds=BoardData["readyMs"] + BoardData["huntMs"])),
        "board": BoardData,
    }


def Finish(Db: Session, StudentItem: Student, RunId: str, Taps: Any) -> dict[str, Any]:
    Row = (
        Db.query(BrainSmartBonusRun)
        .filter(BrainSmartBonusRun.id == RunId, BrainSmartBonusRun.student_id == StudentItem.id)
        .with_for_update()
        .first()
    )
    if Row is None:
        api_error(404, "NUMBER_QUEST_NOT_FOUND", "This Number Quest run was not found.")
    if Row.status == IN_PROGRESS:
        BoardData = json.loads(Row.board_json or "null") or Board(Row.seed)
        At = play.Now()
        HuntStart = play._Aware(Row.started_at) + timedelta(milliseconds=BoardData["readyMs"])
        Elapsed = (At - HuntStart).total_seconds() * 1000
        Highest, Done, Kept = CheckTaps(BoardData, Taps, Elapsed)
        Row.taps_json = json.dumps(Kept)
        Row.highest_in_order = Highest
        Row.completion_ms = Done
        Row.status = FINISHED
        Row.finished_at = min(At, HuntStart + timedelta(milliseconds=BoardData["huntMs"]))
        Db.commit()
    if Row.status != FINISHED:
        api_error(409, "NUMBER_QUEST_NOT_FINISHED", "This run was replaced by a newer one.")
    Mine = Records(Db, StudentItem.id, Row.level_id)
    Record = Mine[0] if Mine else None
    return {
        **_Run(Row),
        "lastNumber": Spec()["last_number"],
        "isFirst": bool(Record and Record["first"]["runId"] == Row.id),
        "isBest": bool(Record and Record["best"]["runId"] == Row.id and Record["runs"] > 1),
        "record": Record,
    }
