"""Coins by progress (2026-12-09, Shailesh). Scan and plan:
`claude/mathpath-coins-rewards-scan-dec9.md` in the project.

Students were earning about six times what the rewards were priced for: a
20-minute sheet paid 40 coins before bonuses (up to 135), whatever the
student's actual time, and every re-attempt paid in full again. Coins now
come mostly from progress, and the best rewards open at the senior levels:

  * A practice sheet pays 10, x1.5 from 80% and x2 from 95% (nothing below
    60%), +2 when it is done the day it opens, +3 for finishing within half
    the time, only with 95% or more. A re-attempt of a sheet pays only what
    it adds over the best earlier attempt at that sheet.
  * A mock or an assessment pays 30 the first time it is passed with 50%+.
  * Milestones: a lesson mastered (every sheet at 80%+) +25; 4 steady weeks
    in a row (every scheduled sheet done the day it opened) +60; a level
    passed +400 (+600 with 90%+); top 3 in a mock +50.
  * Rewards come in 4 tiers. Tier 1 is open from the start; the others open
    at levels on the student's path (the YLM, PM and BM paths all meet at
    IM-L1): tier 2 at PM-L3 or IM-L1, tier 3 at IM-L2, tier 4 at IM-L4.

XP is untouched (economy_service still works it out as before), so ranks
and leaderboards don't move. Coins already earned are kept. Every number
here is an admin setting (Rewards > Coin Rules), applied from then on.
Milestones only count from `milestones_from` (when the rules went live), so
nothing earlier is ever paid out again."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)
INDIA = ZoneInfo("Asia/Kolkata")
DONE = ("SUBMITTED", "AUTO_SUBMITTED", "COMPLETED")
# finished mocks and assessments (as each of those services counts them)
MOCK_DONE = ("SUBMITTED", "AUTO_SUBMITTED", "COMPLETED", "EXPIRED", "LOCKED")
ASSESSMENT_DONE = ("SUBMITTED", "AUTO_SUBMITTED", "COMPLETED", "CLEARED", "NEEDS_RE_ATTEMPT")

# ---------- the rules --------------------------------------------------------------

DEFAULTS: dict = {
    # a practice sheet
    "sheetBase": 10,
    "sheetMinPercent": 60,
    "sheetGoodPercent": 80,
    "sheetGoodTimes": 1.5,
    "sheetTopPercent": 95,
    "sheetTopTimes": 2.0,
    "sheetOnTime": 2,
    "sheetSpeedCoins": 3,
    "sheetSpeedMinPercent": 95,
    "sheetSpeedTimeShare": 50,
    # a mock or an assessment, the first time it is passed
    "mockCoins": 30,
    "mockMinPercent": 50,
    "assessmentCoins": 30,
    "assessmentMinPercent": 50,
    # milestones
    "lessonCoins": 25,
    "lessonMinPercent": 80,
    "steadyCoins": 60,
    "steadyWeeks": 4,
    "levelCoins": 400,
    "levelHighCoins": 600,
    "levelHighPercent": 90,
    "mockTopCoins": 50,
    "mockTopPlaces": 3,
    "mockTopMinStudents": 5,
    "mockTopMinPercent": 50,
    # reward tiers: the levels each tier opens at
    "tier2From": ["PM-L3", "IM-L1"],
    "tier3From": ["IM-L2"],
    "tier4From": ["IM-L4"],
    # for the budget view only
    "rupeesPerCoin": 0.30,
}

# (key, kind, lowest, highest)
FIELDS: list[tuple[str, str, float, float]] = [
    ("sheetBase", "int", 0, 1000),
    ("sheetMinPercent", "int", 0, 100),
    ("sheetGoodPercent", "int", 0, 100),
    ("sheetGoodTimes", "float", 1, 10),
    ("sheetTopPercent", "int", 0, 100),
    ("sheetTopTimes", "float", 1, 10),
    ("sheetOnTime", "int", 0, 1000),
    ("sheetSpeedCoins", "int", 0, 1000),
    ("sheetSpeedMinPercent", "int", 0, 100),
    ("sheetSpeedTimeShare", "int", 1, 100),
    ("mockCoins", "int", 0, 10000),
    ("mockMinPercent", "int", 0, 100),
    ("assessmentCoins", "int", 0, 10000),
    ("assessmentMinPercent", "int", 0, 100),
    ("lessonCoins", "int", 0, 10000),
    ("lessonMinPercent", "int", 0, 100),
    ("steadyCoins", "int", 0, 10000),
    ("steadyWeeks", "int", 1, 52),
    ("levelCoins", "int", 0, 100000),
    ("levelHighCoins", "int", 0, 100000),
    ("levelHighPercent", "int", 0, 100),
    ("mockTopCoins", "int", 0, 10000),
    ("mockTopPlaces", "int", 1, 20),
    ("mockTopMinStudents", "int", 1, 1000),
    ("mockTopMinPercent", "int", 0, 100),
    ("rupeesPerCoin", "float", 0, 100),
]
TIER_KEYS = {2: "tier2From", 3: "tier3From", 4: "tier4From"}
TIERS = (1, 2, 3, 4)
SETTINGS_ID = "default"
MOCK_CLOSE_DAYS = 14  # a mock with no due date closes this long after it was assigned


class CoinRulesError(Exception):
    def __init__(self, Code: str, Message: str):
        super().__init__(Message)
        self.code, self.message = Code, Message


def _Now() -> datetime:
    return datetime.now(timezone.utc)


def _Aware(Value: datetime | None) -> datetime | None:
    if Value is None:
        return None
    return Value if Value.tzinfo else Value.replace(tzinfo=timezone.utc)


def SettingsRow(Db: Session):
    """The one coin_settings row, made the first time it is asked for. That
    moment is when milestones start counting."""
    from app.models import CoinSettings

    Row = Db.get(CoinSettings, SETTINGS_ID)
    if Row is not None:
        return Row
    try:
        Row = CoinSettings(id=SETTINGS_ID, settings_json="{}", milestones_from=_Now())
        Db.add(Row)
        Db.commit()
    except IntegrityError:  # another worker made it at the same moment
        Db.rollback()
    return Db.get(CoinSettings, SETTINGS_ID)


def Rules(Db: Session) -> dict:
    """The rules in force: the defaults, with whatever an admin changed."""
    Row = SettingsRow(Db)
    Saved: dict = {}
    try:
        Saved = json.loads(Row.settings_json or "{}") or {}
    except ValueError:
        log.error("Coin rules: settings_json is not valid JSON; using the defaults")
    Out = {Key: Saved.get(Key, Value) for Key, Value in DEFAULTS.items()}
    Out["milestonesFrom"] = _Aware(Row.milestones_from)
    return Out


def _Number(Key: str, Kind: str, Low: float, High: float, Value):
    if isinstance(Value, bool) or Value is None or Value == "":
        raise CoinRulesError("VALIDATION_ERROR", f"{Key} needs a number.")
    try:
        Number = float(Value)
    except (TypeError, ValueError):
        raise CoinRulesError("VALIDATION_ERROR", f"{Key} needs a number.") from None
    if Kind == "int":
        if Number != int(Number):
            raise CoinRulesError("VALIDATION_ERROR", f"{Key} must be a whole number.")
        Number = int(Number)
    if not (Low <= Number <= High):
        raise CoinRulesError("VALIDATION_ERROR", f"{Key} must be between {Low:g} and {High:g}.")
    return Number


def _LevelCodes(Db: Session) -> set[str]:
    from app.models import Level

    return {Code for (Code,) in Db.query(Level.level_code).filter(Level.is_active == True).all() if Code}  # noqa: E712


def CheckedRules(Db: Session, Changes: dict) -> dict:
    """The full rules after Changes, or CoinRulesError saying what is wrong."""
    Current = Rules(Db)
    Current.pop("milestonesFrom", None)
    Unknown = sorted(set(Changes) - set(DEFAULTS))
    if Unknown:
        raise CoinRulesError("VALIDATION_ERROR", f"Unknown setting: {', '.join(Unknown)}.")
    New = dict(Current)
    for Key, Kind, Low, High in FIELDS:
        if Key in Changes:
            New[Key] = _Number(Key, Kind, Low, High, Changes[Key])
    Known = _LevelCodes(Db)
    for Tier, Key in TIER_KEYS.items():
        if Key not in Changes:
            continue
        Value = Changes[Key]
        if not isinstance(Value, list) or not Value:
            raise CoinRulesError("VALIDATION_ERROR", f"Tier {Tier} needs at least one level it opens at.")
        Codes = []
        for Code in Value:
            Code = str(Code or "").strip().upper()
            if Code not in Known:
                raise CoinRulesError("VALIDATION_ERROR", f"Tier {Tier}: there is no level {Code or '(blank)'}.")
            if Code not in Codes:
                Codes.append(Code)
        New[Key] = Codes
    if not New["sheetMinPercent"] <= New["sheetGoodPercent"] <= New["sheetTopPercent"]:
        raise CoinRulesError("VALIDATION_ERROR", "Sheet accuracy steps must go up: pays from, then the 1st bonus step, then the top step.")
    if New["sheetTopTimes"] < New["sheetGoodTimes"]:
        raise CoinRulesError("VALIDATION_ERROR", "The top accuracy step can't pay less than the one below it.")
    if New["levelHighCoins"] < New["levelCoins"]:
        raise CoinRulesError("VALIDATION_ERROR", "A level passed with a high score can't pay less than a level passed.")
    return New


def SaveRules(Db: Session, Changes: dict, UserId: str | None) -> dict:
    New = CheckedRules(Db, Changes or {})
    Row = SettingsRow(Db)
    Row.settings_json = json.dumps(New, sort_keys=True)
    Row.updated_by_user_id = UserId
    Row.updated_at = _Now()
    Db.commit()
    return Rules(Db)


def RulesPayload(Db: Session) -> dict:
    from app.models import CoinSettings, User

    Current = Rules(Db)
    Row = Db.get(CoinSettings, SETTINGS_ID)
    By = Db.get(User, Row.updated_by_user_id) if Row and Row.updated_by_user_id else None
    return {
        "rules": {Key: Current[Key] for Key in DEFAULTS},
        "defaults": DEFAULTS,
        "milestonesFrom": Current["milestonesFrom"].isoformat() if Current["milestonesFrom"] else None,
        "updatedAt": _Aware(Row.updated_at).isoformat() if Row and Row.updated_at and Row.settings_json not in (None, "{}") else None,
        "updatedBy": By.full_name if By else None,
        "levels": _PathLevels(Db),
        "paths": Paths(Db),
    }


# ---------- a practice sheet, a mock, an assessment --------------------------------------

def SheetCoins(AccuracyPercent: float, *, OnTime: bool, TimeTakenSeconds, DurationSeconds, R: dict | None = None) -> dict:
    """What one practice sheet attempt is worth, as additions that sum to the
    total: base, accuracy bonus, speed bonus, on-time bonus."""
    R = R or DEFAULTS
    Accuracy = float(AccuracyPercent or 0)
    Zero = {"base": 0, "accuracyBonus": 0, "speedBonus": 0, "punctualityBonus": 0, "total": 0}
    if Accuracy < R["sheetMinPercent"]:
        return Zero
    Base = int(R["sheetBase"])
    Times = R["sheetTopTimes"] if Accuracy >= R["sheetTopPercent"] else R["sheetGoodTimes"] if Accuracy >= R["sheetGoodPercent"] else 1.0
    AccuracyBonus = int(round(Base * Times)) - Base
    Speed = 0
    if Accuracy >= R["sheetSpeedMinPercent"] and TimeTakenSeconds and DurationSeconds and float(DurationSeconds) > 0:
        if 0 < float(TimeTakenSeconds) <= float(DurationSeconds) * R["sheetSpeedTimeShare"] / 100.0:
            Speed = int(R["sheetSpeedCoins"])
    OnTimeBonus = int(R["sheetOnTime"]) if OnTime else 0
    return {"base": Base, "accuracyBonus": AccuracyBonus, "speedBonus": Speed, "punctualityBonus": OnTimeBonus, "total": Base + AccuracyBonus + Speed + OnTimeBonus}


def FlatCoins(Kind: str, Percent: float, R: dict | None = None) -> int:
    """A mock or an assessment: a flat amount for passing it."""
    R = R or DEFAULTS
    Prefix = "mock" if Kind == "MOCK" else "assessment"
    return int(R[f"{Prefix}Coins"]) if float(Percent or 0) >= R[f"{Prefix}MinPercent"] else 0


def EarlierSheetCoins(Db: Session, AttemptRow, R: dict | None = None) -> int:
    """The most any other finished attempt at the same sheet by the same
    student is worth under today's rules. A re-attempt only pays what it adds
    over this, so doing a sheet again never pays twice."""
    from app.models import Attempt

    Rows = (
        Db.query(Attempt.accuracy_percentage, Attempt.punctuality_status, Attempt.time_taken_seconds, Attempt.duration_seconds)
        .filter(
            Attempt.student_id == AttemptRow.student_id,
            Attempt.dps_id == AttemptRow.dps_id,
            Attempt.id != AttemptRow.id,
            Attempt.status.in_(DONE),
        )
        .all()
    )
    Best = 0
    for Accuracy, Punctuality, Taken, Duration in Rows:
        Best = max(Best, SheetCoins(Accuracy or 0, OnTime=Punctuality == "ON_TIME", TimeTakenSeconds=Taken, DurationSeconds=Duration, R=R)["total"])
    return Best


def PassedBefore(Db: Session, Kind: str, AttemptRow, R: dict | None = None) -> bool:
    """Whether the student already passed this mock (any attempt at the same
    mock exam) or this assessment (any attempt on the same blueprint), so
    the flat coins are paid once."""
    R = R or DEFAULTS
    if Kind == "MOCK":
        from app.models import CompetitionMockAttempt

        return (
            Db.query(CompetitionMockAttempt.id)
            .filter(
                CompetitionMockAttempt.student_id == AttemptRow.student_id,
                CompetitionMockAttempt.mock_exam_id == AttemptRow.mock_exam_id,
                CompetitionMockAttempt.id != AttemptRow.id,
                CompetitionMockAttempt.status.in_(MOCK_DONE),
                CompetitionMockAttempt.percentage >= R["mockMinPercent"],
            )
            .first()
            is not None
        )
    from app.models import AssessmentAssignment, AssessmentAttempt

    Assignment = Db.get(AssessmentAssignment, AttemptRow.assessment_assignment_id)
    if Assignment is None:
        return False
    return (
        Db.query(AssessmentAttempt.id)
        .join(AssessmentAssignment, AssessmentAssignment.id == AssessmentAttempt.assessment_assignment_id)
        .filter(
            AssessmentAttempt.student_id == AttemptRow.student_id,
            AssessmentAssignment.blueprint_id == Assignment.blueprint_id,
            AssessmentAttempt.id != AttemptRow.id,
            AssessmentAttempt.status.in_(ASSESSMENT_DONE),
            AssessmentAttempt.percentage >= R["assessmentMinPercent"],
        )
        .first()
        is not None
    )


# ---------- reward tiers along the student's path ---------------------------------------

def TierForPrice(Price: int) -> int:
    """The tier a reward starts in, from its price (an admin can change it).
    18 Dec 2026 ladder: up to 4,000 tier 1, up to 6,000 tier 2, up to 8,800
    tier 3, above that tier 4."""
    Price = int(Price or 0)
    return 1 if Price <= 4000 else 2 if Price <= 6000 else 3 if Price <= 8800 else 4


def _Chain(Db: Session) -> tuple[dict[str, str | None], dict[str, str], dict[str, str]]:
    """(next level id by level id, level code by id, level id by code) for
    active levels. levels.next_level_id is the platform's one answer to
    "what comes after this level" (YLM-L1 -> PM-L2, PM-L4 -> IM-L1,
    BM-L1 -> IM-L1, IM-L4 -> MM-L1)."""
    from app.models import Level

    Rows = Db.query(Level.id, Level.level_code, Level.next_level_id).filter(Level.is_active == True).all()  # noqa: E712
    return ({Id: Next for Id, _, Next in Rows}, {Id: Code for Id, Code, _ in Rows}, {Code: Id for Id, Code, _ in Rows if Code})


def _Forward(Next: dict[str, str | None], Start: str | None) -> list[str]:
    """Start and every level after it, in order (stops at a loop)."""
    Out: list[str] = []
    Current = Start
    while Current and Current not in Out and Current in Next:
        Out.append(Current)
        Current = Next.get(Current)
    return Out


def TierFor(Db: Session, StudentRow, R: dict | None = None, Chain=None) -> int:
    """The highest reward tier open to the student: a tier is open once the
    student's level is one of its levels or comes after one of them."""
    R = R or Rules(Db)
    Next, _, IdByCode = Chain or _Chain(Db)
    LevelId = getattr(StudentRow, "current_level_id", None)
    if not LevelId:
        return 1
    Open = 1
    for Tier in (2, 3, 4):
        for Code in R[TIER_KEYS[Tier]]:
            if LevelId in _Forward(Next, IdByCode.get(Code)):
                Open = Tier
                break
    return Open


def UnlocksAt(Db: Session, StudentRow, Tier: int, R: dict | None = None, Chain=None) -> str | None:
    """Where on this student's own path a tier opens: the first of its
    levels ahead of them ("IM-L2"). Without a level, or when none of the
    tier's levels is ahead, all of them ("PM-L3 or IM-L1")."""
    if Tier <= 1:
        return None
    R = R or Rules(Db)
    Next, CodeById, _ = Chain or _Chain(Db)
    Gates = R[TIER_KEYS[Tier]]
    for LevelId in _Forward(Next, getattr(StudentRow, "current_level_id", None)):
        if CodeById.get(LevelId) in Gates:
            return CodeById[LevelId]
    return " or ".join(Gates) if Gates else None


def Paths(Db: Session) -> list[list[str]]:
    """Every learning path as level codes in order, from each level nothing
    leads to (YLM-L1, PM-L1, BM-L1) along next_level_id: so the tier screen
    can show where each tier opens on each path."""
    Next, CodeById, _ = _Chain(Db)
    Targets = {Value for Value in Next.values() if Value}
    Starts = [Id for Id in Next if Id not in Targets]
    Order = {Row["code"]: Index for Index, Row in enumerate(_PathLevels(Db))}
    Out = [[CodeById[Id] for Id in _Forward(Next, Start) if CodeById.get(Id)] for Start in Starts]
    Out = [Path for Path in Out if len(Path) > 1]
    return sorted(Out, key=lambda Path: Order.get(Path[0], 999))


def _PathLevels(Db: Session) -> list[dict]:
    """Every active level in path order, for the tier pickers."""
    from app.models import Level, Module

    Rows = (
        Db.query(Level.level_code, Level.level_name, Module.display_order, Level.display_order)
        .join(Module, Module.id == Level.module_id)
        .filter(Level.is_active == True, Module.is_active == True)  # noqa: E712
        .order_by(Module.display_order.asc(), Level.display_order.asc(), Level.level_code.asc())
        .all()
    )
    return [{"code": Code, "name": Name} for Code, Name, _, _ in Rows if Code]


# ---------- milestones ------------------------------------------------------------------

SOURCES = {
    "LESSON_MASTERED": "Lesson Mastered",
    "STEADY_WEEKS": "Steady Weeks",
    "LEVEL_PASSED": "Level Passed",
    "MOCK_TOP": "Top In A Mock",
}


def _Notify(Db: Session, *, UserId: str, StudentId: str | None, Source: str, Reference: str, Title: str, Message: str) -> None:
    """The student hears about each milestone once (fixed id)."""
    from app.models import Notification
    from app.services.notification_service import CreateNotification

    Id = f"coins-{Source.lower()}-{UserId}-{Reference}"[:200]
    try:
        if Db.query(Notification.id).filter(Notification.id == Id).first():
            return
        CreateNotification(
            Db,
            notification_id=Id,
            recipient_user_id=UserId,
            recipient_role="STUDENT",
            type="COINS_MILESTONE",
            category="REWARD",
            title=Title,
            message=Message,
            student_id=StudentId,
            target_route="/student/rewards?tab=history",
            color_variant="AMBER",
            metadata={"source": Source, "reference": Reference},
        )
        Db.commit()
    except Exception:  # noqa: BLE001 -- the coins are already saved
        Db.rollback()
        log.exception("Coins: could not send the %s notification", Source)


def _Award(Db: Session, StudentRow, Coins: int, Source: str, Reference: str, Title: str, Message: str) -> bool:
    from app.services.economy_service import EconomyService

    if Coins <= 0 or StudentRow is None:
        return False
    if not EconomyService.award_coins_once(Db, StudentRow.user_id, int(Coins), Source, Reference):
        return False
    _Notify(Db, UserId=StudentRow.user_id, StudentId=StudentRow.id, Source=Source, Reference=Reference, Title=Title, Message=Message)
    return True


def _Mastery(Db: Session, StudentId: str, LessonId: str, R: dict, ExcludeAttemptId: str | None = None) -> tuple[int, int]:
    """(sheets at the mastery mark, sheets in the lesson) for one student.
    Counts the lesson's published sheets, the ones a student can be given."""
    from app.models import DPS, Attempt

    SheetIds = [Id for (Id,) in Db.query(DPS.id).filter(DPS.lesson_id == LessonId, DPS.is_active == True, DPS.publication_status == "PUBLISHED").all()]  # noqa: E712
    if not SheetIds:
        return 0, 0
    Query = (
        Db.query(Attempt.dps_id, func.max(Attempt.accuracy_percentage))
        .filter(Attempt.student_id == StudentId, Attempt.dps_id.in_(SheetIds), Attempt.status.in_(DONE))
        .group_by(Attempt.dps_id)
    )
    if ExcludeAttemptId:
        Query = Query.filter(Attempt.id != ExcludeAttemptId)
    Mastered = sum(1 for _, Best in Query.all() if (Best or 0) >= R["lessonMinPercent"])
    return Mastered, len(SheetIds)


def LessonMastered(Db: Session, AttemptRow, R: dict | None = None) -> dict:
    """After a sheet: +lessonCoins the moment every sheet of its lesson is at
    the mastery mark for the first time. Returns what to show on the result:
    {"milestones": [...], "lesson": {"number", "level", "mastered", "total", "coins"}}."""
    from app.models import DPS, Lesson, Level, Student

    R = R or Rules(Db)
    Out: dict = {"milestones": [], "lesson": None}
    SheetRow = Db.get(DPS, AttemptRow.dps_id)
    StudentRow = Db.get(Student, AttemptRow.student_id)
    if SheetRow is None or StudentRow is None:
        return Out
    LessonRow = Db.get(Lesson, SheetRow.lesson_id)
    LevelRow = Db.get(Level, LessonRow.level_id) if LessonRow else None
    Mastered, Total = _Mastery(Db, StudentRow.id, SheetRow.lesson_id, R)
    if not Total:
        return Out
    Out["lesson"] = {
        "number": LessonRow.lesson_number if LessonRow else None,
        "level": LevelRow.level_code if LevelRow else None,
        "mastered": Mastered,
        "total": Total,
        "coins": int(R["lessonCoins"]),
        "minPercent": R["lessonMinPercent"],
    }
    Submitted = _Aware(AttemptRow.submitted_at) or _Now()
    if Mastered < Total or Submitted < R["milestonesFrom"]:
        return Out
    Before, _ = _Mastery(Db, StudentRow.id, SheetRow.lesson_id, R, ExcludeAttemptId=AttemptRow.id)
    if Before >= Total:
        return Out  # mastered before this sheet; paid then (or before the rules began)
    Name = " · ".join(Part for Part in ((LevelRow.level_code if LevelRow else None), f"Lesson {LessonRow.lesson_number}" if LessonRow else None) if Part)
    if _Award(
        Db, StudentRow, int(R["lessonCoins"]), "LESSON_MASTERED", SheetRow.lesson_id,
        f"Lesson Mastered! +{int(R['lessonCoins'])} MathCoins",
        f"Every sheet of {Name} is at {R['lessonMinPercent']}% or more.",
    ):
        Out["milestones"].append({"kind": "LESSON_MASTERED", "coins": int(R["lessonCoins"]), "label": f"Lesson Mastered · {Name}"})
    return Out


def LevelPassed(Db: Session, Promotion, R: dict | None = None) -> int:
    """+levelCoins (+levelHighCoins with a high score) when a student is
    promoted after passing their level assessment. Once per promotion."""
    from app.models import Student

    R = R or Rules(Db)
    StudentRow = Db.get(Student, Promotion.student_id)
    if StudentRow is None or (_Aware(Promotion.promoted_at) or _Now()) < R["milestonesFrom"]:
        return 0
    High = Promotion.percentage is not None and float(Promotion.percentage) >= R["levelHighPercent"]
    Coins = int(R["levelHighCoins"] if High else R["levelCoins"])
    Path = f"{Promotion.from_level_code} to {Promotion.to_level_code}"
    from app.services.reward_notifications import BalanceOf

    Before = BalanceOf(Db, StudentRow.user_id)
    if not _Award(
        Db, StudentRow, Coins, "LEVEL_PASSED", Promotion.id,
        f"Level Passed! +{Coins:,} MathCoins",
        f"You moved up from {Path}" + (f" with {R['levelHighPercent']}% or more" if High else "") + ". Well done!",
    ):
        return 0
    _NotifyGoalOpened(Db, StudentRow, R, Before)
    return Coins


def _NotifyGoalOpened(Db: Session, StudentRow, R: dict, BalanceBefore: int) -> None:
    """After a promotion: if the student's goal sits in a tier that is open
    now and they already had the coins before the level coins, tell them it
    can be unlocked. (When the level coins themselves cross the price, the
    usual "you can unlock your goal" is sent instead, never both.)"""
    from app.models import RewardGoal, RewardItem
    from app.services.reward_notifications import NotifyGoalOpened

    try:
        Goal = Db.query(RewardGoal).filter(RewardGoal.student_id == StudentRow.id).first()
        Item = Db.get(RewardItem, Goal.item_id) if Goal else None
        if Item is None or not Item.is_active or (Item.stock is not None and Item.stock <= 0):
            return
        if int(Item.tier or 1) > TierFor(Db, StudentRow, R) or BalanceBefore < Item.price_coins:
            return
        NotifyGoalOpened(Db, StudentRow, Item)
    except Exception:  # noqa: BLE001
        Db.rollback()
        log.exception("Coins: could not check the goal after a promotion")


def _WeekStart(Day: date) -> date:
    return Day - timedelta(days=Day.weekday())


def SteadyWeeksFor(Db: Session, StudentIds: list[str], R: dict, Now: datetime | None = None) -> dict[str, dict]:
    """Each student's steady weeks since the rules began. A week (Monday to
    Sunday, India time) counts when it had scheduled sheets and every one was
    done the day it opened; a week with a sheet missed or late starts again;
    a week with no scheduled sheets is skipped. Returns, per student:
    {"awards": [week starts that completed a run], "run": weeks in the
    current run, "thisWeek": {"scheduled", "onTime", "missed"}}."""
    from app.models import Assignment, Attempt

    Now = Now or _Now()
    From = R["milestonesFrom"]
    ThisWeek = _WeekStart(Now.astimezone(INDIA).date())
    Out = {Id: {"awards": [], "run": 0, "thisWeek": {"scheduled": 0, "onTime": 0, "missed": 0}} for Id in StudentIds}
    if not StudentIds:
        return Out
    Rows = (
        Db.query(Assignment.id, Assignment.assigned_to_id, Assignment.start_time)
        .filter(
            Assignment.assignment_type == "PRACTICE",
            Assignment.assigned_to_type == "STUDENT",
            Assignment.assigned_to_id.in_(StudentIds),
            Assignment.assignment_source == "ORIGINAL",
            Assignment.is_active == True,  # noqa: E712
            Assignment.start_time.isnot(None),
            Assignment.start_time >= From,
            Assignment.start_time <= Now,
        )
        .all()
    )
    OnTime = {
        Id for (Id,) in Db.query(Attempt.assignment_id)
        .filter(
            Attempt.assignment_id.in_([Row[0] for Row in Rows] or [""]),
            Attempt.attempt_source == "ORIGINAL",
            Attempt.status.in_(DONE),
            Attempt.punctuality_status == "ON_TIME",
        )
        .all()
    }
    Weeks: dict[str, dict[date, list[bool]]] = {}
    for AssignmentId, StudentId, Start in Rows:
        Week = _WeekStart(_Aware(Start).astimezone(INDIA).date())
        Weeks.setdefault(StudentId, {}).setdefault(Week, []).append(AssignmentId in OnTime)
    Today = Now.astimezone(INDIA).date()
    for StudentId, ByWeek in Weeks.items():
        Run = 0
        for Week in sorted(ByWeek):
            Done = ByWeek[Week]
            if Week >= ThisWeek:
                # this week isn't over: a sheet still open today can be done on time
                Out[StudentId]["thisWeek"] = {"scheduled": len(Done), "onTime": sum(Done), "missed": 0}
                continue
            if all(Done):
                Run += 1
                if Run >= R["steadyWeeks"]:
                    Out[StudentId]["awards"].append(Week)
                    Run = 0
            else:
                Run = 0
        Out[StudentId]["run"] = Run
        # this week: a sheet that opened on an earlier day and wasn't done on time is already missed
        Missed = 0
        for AssignmentId, Owner, Start in Rows:
            if Owner != StudentId:
                continue
            Opened = _Aware(Start).astimezone(INDIA).date()
            if _WeekStart(Opened) == ThisWeek and Opened < Today and AssignmentId not in OnTime:
                Missed += 1
        Out[StudentId]["thisWeek"]["missed"] = Missed
    return Out


def RunSteadyWeeks(Db: Session, Now: datetime | None = None) -> int:
    """Pay every steady run completed so far (each once). Safe to run as
    often as needed."""
    from app.models import Student

    R = Rules(Db)
    Students = Db.query(Student).filter(Student.is_active == True, Student.is_demo == False).all()  # noqa: E712
    Runs = SteadyWeeksFor(Db, [Row.id for Row in Students], R, Now)
    Paid = 0
    for StudentRow in Students:
        for Week in Runs[StudentRow.id]["awards"]:
            Last = Week + timedelta(days=6)
            Ends = f"{Last.day} {Last:%b}"
            if _Award(
                Db, StudentRow, int(R["steadyCoins"]), "STEADY_WEEKS", Week.isoformat(),
                f"{int(R['steadyWeeks'])} Steady Weeks! +{int(R['steadyCoins'])} MathCoins",
                f"Every scheduled sheet done the day it opened, {int(R['steadyWeeks'])} weeks in a row (to {Ends}). Keep it going!",
            ):
                Paid += 1
    return Paid


def _MockClosesAt(Db: Session, ExamId: str) -> datetime | None:
    """When a mock is over: the latest due date among its assignments (one
    without a due date closes MOCK_CLOSE_DAYS after it was assigned)."""
    from app.models import CompetitionMockAssignment

    Rows = Db.query(CompetitionMockAssignment.due_at, CompetitionMockAssignment.assigned_at).filter(
        CompetitionMockAssignment.mock_exam_id == ExamId, CompetitionMockAssignment.is_active == True  # noqa: E712
    ).all()
    Ends = [(_Aware(Due) if Due else (_Aware(Assigned) or _Now()) + timedelta(days=MOCK_CLOSE_DAYS)) for Due, Assigned in Rows]
    return max(Ends) if Ends else None


def MockTopPlaces(Db: Session, ExamId: str, R: dict) -> list[tuple[str, float]]:
    """The top places of a mock among real, active students: each student's
    best result (highest score, then quickest), only if enough students took
    it. [(student id, percentage)], best first."""
    from app.models import CompetitionMockResultSummary, Student

    Rows = (
        Db.query(CompetitionMockResultSummary.student_id, CompetitionMockResultSummary.percentage, CompetitionMockResultSummary.time_taken_seconds)
        .join(Student, Student.id == CompetitionMockResultSummary.student_id)
        .filter(CompetitionMockResultSummary.mock_exam_id == ExamId, Student.is_demo == False, Student.is_active == True)  # noqa: E712
        .order_by(CompetitionMockResultSummary.percentage.desc(), func.coalesce(CompetitionMockResultSummary.time_taken_seconds, 10**9).asc())
        .all()
    )
    Best: list[tuple[str, float]] = []
    Seen: set[str] = set()
    for StudentId, Percent, _ in Rows:
        if StudentId not in Seen:
            Seen.add(StudentId)
            Best.append((StudentId, float(Percent or 0)))
    if len(Best) < R["mockTopMinStudents"]:
        return []
    return [(Id, Percent) for Id, Percent in Best[: R["mockTopPlaces"]] if Percent >= R["mockTopMinPercent"]]


def RunMockTops(Db: Session, Now: datetime | None = None) -> int:
    """Pay the top places of every mock that closed since the rules began."""
    from app.models import CompetitionMockAssignment, CompetitionMockExam, Student

    Now = Now or _Now()
    R = Rules(Db)
    ExamIds = [Id for (Id,) in Db.query(CompetitionMockAssignment.mock_exam_id).filter(CompetitionMockAssignment.is_active == True).distinct().all()]  # noqa: E712
    Paid = 0
    Places = {1: "1st", 2: "2nd", 3: "3rd"}
    for ExamId in ExamIds:
        Closes = _MockClosesAt(Db, ExamId)
        if Closes is None or Closes > Now or Closes < R["milestonesFrom"]:
            continue
        Exam = Db.get(CompetitionMockExam, ExamId)
        Title = Exam.title if Exam else "a mock"
        for Place, (StudentId, Percent) in enumerate(MockTopPlaces(Db, ExamId, R), start=1):
            if _Award(
                Db, Db.get(Student, StudentId), int(R["mockTopCoins"]), "MOCK_TOP", ExamId,
                f"Top {int(R['mockTopPlaces'])} In A Mock! +{int(R['mockTopCoins'])} MathCoins",
                f"You came {Places.get(Place, f'{Place}th')} in {Title} with {Percent:.0f}%.",
            ):
                Paid += 1
    return Paid


def RunMilestones(Db: Session, Now: datetime | None = None) -> dict:
    """The background check: steady weeks and mock top places."""
    Result = {"steady": 0, "mockTop": 0}
    try:
        Result["steady"] = RunSteadyWeeks(Db, Now)
    except Exception:  # noqa: BLE001 -- one failing never stops the other
        Db.rollback()
        log.exception("Coins: steady weeks check failed")
    try:
        Result["mockTop"] = RunMockTops(Db, Now)
    except Exception:  # noqa: BLE001
        Db.rollback()
        log.exception("Coins: mock top places check failed")
    return Result


# ---------- what the student sees ----------------------------------------------------------

def StudentProgress(Db: Session, StudentRow, R: dict | None = None) -> dict:
    """The Reward Store's "ways to earn": the rules in the student's words,
    with where they are on each."""
    from app.models import Level

    R = R or Rules(Db)
    Chain = _Chain(Db)
    Tier = TierFor(Db, StudentRow, R, Chain)
    NextTier = Tier + 1 if Tier < 4 else None
    Steady = SteadyWeeksFor(Db, [StudentRow.id], R).get(StudentRow.id, {"run": 0, "thisWeek": {"scheduled": 0, "onTime": 0, "missed": 0}})
    LevelRow = Db.get(Level, StudentRow.current_level_id) if StudentRow.current_level_id else None
    return {
        "tier": Tier,
        "levelCode": LevelRow.level_code if LevelRow else None,
        "nextTier": {"tier": NextTier, "unlocksAt": UnlocksAt(Db, StudentRow, NextTier, R, Chain)} if NextTier else None,
        "steady": {"run": Steady["run"], "target": int(R["steadyWeeks"]), "coins": int(R["steadyCoins"]), "thisWeek": Steady["thisWeek"]},
        "rules": {
            "sheetBase": int(R["sheetBase"]),
            "sheetMinPercent": R["sheetMinPercent"],
            "sheetTop": int(round(R["sheetBase"] * R["sheetTopTimes"])),
            "sheetTopPercent": R["sheetTopPercent"],
            "sheetOnTime": int(R["sheetOnTime"]),
            "sheetSpeedCoins": int(R["sheetSpeedCoins"]),
            "sheetSpeedMinPercent": R["sheetSpeedMinPercent"],
            "lessonCoins": int(R["lessonCoins"]),
            "lessonMinPercent": R["lessonMinPercent"],
            "levelCoins": int(R["levelCoins"]),
            "levelHighCoins": int(R["levelHighCoins"]),
            "levelHighPercent": R["levelHighPercent"],
            "mockCoins": int(R["mockCoins"]),
            "mockTopCoins": int(R["mockTopCoins"]),
            "mockTopPlaces": int(R["mockTopPlaces"]),
        },
    }
