"""Coins by progress (2026-12-09, Shailesh): smaller coins per sheet, the
real coins from milestones, rewards in tiers that open along each path.
Plan: `claude/mathpath-coins-rewards-scan-dec9.md`."""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import (
    Assignment,
    Attempt,
    CoinSettings,
    CompetitionMockAssignment,
    CompetitionMockAttempt,
    CompetitionMockExam,
    CompetitionMockResultSummary,
    DPS,
    EconomyTransaction,
    Lesson,
    Level,
    Module,
    Notification,
    RewardGoal,
    RewardItem,
    Student,
    StudentLevelPromotion,
    User,
    UserEconomy,
)
from app.services import coin_rules as C
from app.services import reward_service as R
from app.services.attempt_service import _process_attempt_gamification_side_effects
from app.services.economy_service import EconomyService

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)  # a Wednesday
IST = C.INDIA


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", future=True, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()
    # the three paths: YLM-L1 -> PM-L2 ...; PM-L1 -> PM-L2 -> PM-L3 -> PM-L4 -> IM-L1;
    # BM-L1 -> IM-L1; IM-L1 -> IM-L2 -> IM-L3 -> IM-L4 -> MM-L1
    for Code, Order in (("YLM", 1), ("PM", 2), ("BM", 3), ("IM", 4), ("MM", 5)):
        session.add(Module(id=f"mod-{Code}", module_code=Code, module_name=f"{Code} Module", display_order=Order))
    Chain = {
        "YLM-L1": "PM-L2", "PM-L1": "PM-L2", "PM-L2": "PM-L3", "PM-L3": "PM-L4", "PM-L4": "IM-L1",
        "BM-L1": "IM-L1", "IM-L1": "IM-L2", "IM-L2": "IM-L3", "IM-L3": "IM-L4", "IM-L4": "MM-L1", "MM-L1": None,
    }
    for Index, Code in enumerate(Chain):
        session.add(Level(id=f"lv-{Code}", module_id=f"mod-{Code.split('-')[0]}", level_code=Code, level_name=Code, display_order=Index,
                          next_level_id=f"lv-{Chain[Code]}" if Chain[Code] else None))
    session.add(User(id="admin", full_name="Office Admin", email="admin@x.test", password_hash="x", role="ADMIN", is_active=True))
    session.commit()
    yield session
    session.close()


def _since(db, when: datetime):
    """The rules began at `when` (milestones count from then)."""
    Row = C.SettingsRow(db)
    Row.milestones_from = when
    db.commit()


def _student(db, n: int, level: str = "IM-L2", *, demo=False, active=True, coins=0):
    db.add(User(id=f"u{n}", full_name=f"Student {n}", email=f"s{n}@x.test", password_hash="x", role="STUDENT", is_active=active))
    db.add(Student(id=f"s{n}", user_id=f"u{n}", student_code=f"MP-ST-{n:04d}", is_active=active, is_demo=demo, current_level_id=f"lv-{level}"))
    db.commit()
    if coins:
        EconomyService.award_xp_and_coins(db, f"u{n}", 0, coins, "DPS_COMPLETION", f"seed-{n}")
    return db.get(Student, f"s{n}")


def _coins(db, user_id):
    db.expire_all()
    Row = db.query(UserEconomy).filter(UserEconomy.user_id == user_id).first()
    return int(Row.coin_balance) if Row else 0


def _lesson(db, level="IM-L2", number=1, sheets=5, published=True):
    LessonRow = Lesson(id=str(uuid.uuid4()), level_id=f"lv-{level}", lesson_number=number, lesson_title=f"Lesson {number}")
    db.add(LessonRow)
    db.commit()
    Sheets = []
    for Number in range(1, sheets + 1):
        Sheet = DPS(id=str(uuid.uuid4()), lesson_id=LessonRow.id, dps_number=Number, dps_title=f"Sheet {Number}", default_duration_seconds=1200,
                    publication_status="PUBLISHED" if published else "DRAFT")
        db.add(Sheet)
        Sheets.append(Sheet)
    db.commit()
    return LessonRow, Sheets


def _attempt(db, student, sheet, accuracy, *, when=None, taken=900, punctuality="NOT_SCHEDULED", source="ORIGINAL", assignment_id=None, process=True):
    when = when or datetime.now(timezone.utc)
    Row = Attempt(
        id=str(uuid.uuid4()), dps_id=sheet.id, student_id=student.id, mode="PRACTICE", status="SUBMITTED",
        attempt_number=0, attempt_source=source, assignment_id=assignment_id,
        started_at=when - timedelta(seconds=taken), expires_at=when + timedelta(seconds=1), submitted_at=when,
        duration_seconds=1200, time_taken_seconds=taken, total_questions=10, attempted_count=10, unanswered_count=0,
        accuracy_percentage=accuracy, punctuality_status=punctuality,
    )
    db.add(Row)
    db.commit()
    return _process_attempt_gamification_side_effects(db, Row) if process else Row


# ---------- the sheet formula ----------------------------------------------------------

@pytest.mark.parametrize("accuracy, total", [(0, 0), (59.9, 0), (60, 10), (79, 10), (80, 15), (94.9, 15), (95, 20), (100, 20)])
def test_a_sheet_pays_ten_and_more_for_accuracy(accuracy, total):
    assert C.SheetCoins(accuracy, OnTime=False, TimeTakenSeconds=1200, DurationSeconds=1200)["total"] == total


def test_speed_pays_only_with_top_accuracy_and_on_time_adds_two():
    Fast = dict(TimeTakenSeconds=500, DurationSeconds=1200)
    assert C.SheetCoins(95, OnTime=False, **Fast) == {"base": 10, "accuracyBonus": 10, "speedBonus": 3, "punctualityBonus": 0, "total": 23}
    assert C.SheetCoins(94, OnTime=False, **Fast)["speedBonus"] == 0  # fast but not accurate enough: nothing for speed
    assert C.SheetCoins(100, OnTime=False, TimeTakenSeconds=601, DurationSeconds=1200)["speedBonus"] == 0  # over half the time
    assert C.SheetCoins(100, OnTime=True, **Fast)["total"] == 25  # the most a sheet can pay
    assert C.SheetCoins(70, OnTime=True, **Fast)["total"] == 12
    assert C.SheetCoins(50, OnTime=True, **Fast)["total"] == 0  # below 60%: nothing, not even on time


def test_xp_is_unchanged_and_coins_follow_the_new_rules():
    Reward = EconomyService.compute_activity_reward(accuracy_percent=100, activity_type="DPS", duration_seconds=1200, time_taken_seconds=500, punctuality_status="ON_TIME")
    # XP as before: 5/min x 20 min x 2.5 (perfect) x (1 + 0.15 speed + 0.20 on time)
    assert Reward["awarded_xp"] == round(100 * 2.5 * 1.35)
    assert Reward["awarded_coins"] == 25
    Coins = Reward["reward_breakdown"]["coins"]
    assert Coins["base"] + Coins["accuracyBonus"] + Coins["speedBonus"] + Coins["punctualityBonus"] - Coins["earlierCoins"] == Coins["total"]
    Mock = EconomyService.compute_activity_reward(accuracy_percent=88, activity_type="MOCK", duration_seconds=3600, time_taken_seconds=1000)
    assert Mock["awarded_coins"] == 30 and Mock["awarded_xp"] > 0
    assert EconomyService.compute_activity_reward(accuracy_percent=49, activity_type="ASSESSMENT", duration_seconds=3600)["awarded_coins"] == 0
    assert EconomyService.compute_activity_reward(accuracy_percent=90, activity_type="MOCK", duration_seconds=3600, passed_before=True)["awarded_coins"] == 0


def test_a_reattempt_only_pays_what_it_adds(db):
    _since(db, NOW - timedelta(days=30))
    Student_ = _student(db, 1)
    _, Sheets = _lesson(db)
    First = _attempt(db, Student_, Sheets[0], 70)
    assert First["awardedCoins"] == 10
    Second = _attempt(db, Student_, Sheets[0], 100, source="RETRY")
    assert Second["awardedCoins"] == 10  # worth 20, 10 already earned
    assert Second["rewardBreakdown"]["coins"]["earlierCoins"] == 10
    Third = _attempt(db, Student_, Sheets[0], 100, source="RETRY")
    assert Third["awardedCoins"] == 0  # nothing new: never paid twice
    assert Third["awardedXP"] > 0  # XP as before
    assert _coins(db, "u1") == 20


# ---------- lesson mastered ------------------------------------------------------------

def test_a_lesson_is_mastered_once_when_every_sheet_reaches_80(db):
    _since(db, NOW - timedelta(days=30))
    Student_ = _student(db, 1)
    _, Sheets = _lesson(db, sheets=3)
    _lesson(db, number=2)  # another lesson doesn't count
    R1 = _attempt(db, Student_, Sheets[0], 90)
    assert R1["rewardBreakdown"]["lessonProgress"] == {"number": 1, "level": "IM-L2", "mastered": 1, "total": 3, "coins": 25, "minPercent": 80}
    assert R1["rewardBreakdown"]["coinMilestones"] == []
    _attempt(db, Student_, Sheets[1], 75)  # below the mark
    _attempt(db, Student_, Sheets[2], 100)
    assert _coins(db, "u1") == 15 + 10 + 20
    Done = _attempt(db, Student_, Sheets[1], 85, source="RETRY")  # the last sheet reaches 80
    assert Done["rewardBreakdown"]["coinMilestones"] == [{"kind": "LESSON_MASTERED", "coins": 25, "label": "Lesson Mastered · IM-L2 · Lesson 1"}]
    assert _coins(db, "u1") == 45 + 5 + 25
    Again = _attempt(db, Student_, Sheets[0], 100, source="RETRY")
    assert Again["rewardBreakdown"]["coinMilestones"] == []
    assert db.query(EconomyTransaction).filter_by(user_id="u1", source_action="LESSON_MASTERED").count() == 1
    assert db.query(Notification).filter_by(recipient_user_id="u1", type="COINS_MILESTONE").count() == 1


def test_a_lesson_mastered_before_the_rules_began_is_not_paid(db):
    _since(db, NOW)
    Student_ = _student(db, 1)
    _, Sheets = _lesson(db, sheets=2)
    Before = NOW - timedelta(days=3)
    _attempt(db, Student_, Sheets[0], 90, when=Before)
    _attempt(db, Student_, Sheets[1], 90, when=Before)
    assert db.query(EconomyTransaction).filter_by(user_id="u1", source_action="LESSON_MASTERED").count() == 0
    # mastered already, so a sheet done again now doesn't pay it either
    Now_ = _attempt(db, Student_, Sheets[0], 100, when=NOW + timedelta(hours=1))
    assert Now_["rewardBreakdown"]["coinMilestones"] == []


def test_unpublished_sheets_dont_block_mastery(db):
    _since(db, NOW - timedelta(days=30))
    Student_ = _student(db, 1)
    LessonRow, Sheets = _lesson(db, sheets=2)
    db.add(DPS(id="draft", lesson_id=LessonRow.id, dps_number=3, dps_title="Draft", publication_status="DRAFT"))
    db.commit()
    _attempt(db, Student_, Sheets[0], 90)
    Done = _attempt(db, Student_, Sheets[1], 90)
    assert [M["kind"] for M in Done["rewardBreakdown"]["coinMilestones"]] == ["LESSON_MASTERED"]


# ---------- level passed --------------------------------------------------------------

def _promotion(db, student, percent, when=None):
    Row = StudentLevelPromotion(
        id=str(uuid.uuid4()), student_id=student.id, from_level_id="lv-PM-L3", from_level_code="PM-L3", to_level_id="lv-PM-L4", to_level_code="PM-L4",
        assessment_assignment_id="aa", percentage=percent, status="PROMOTED", promoted_at=when or datetime.now(timezone.utc),
    )
    db.add(Row)
    db.commit()
    return Row


def test_a_level_passed_pays_400_or_600_once(db):
    _since(db, NOW - timedelta(days=30))
    One, Two = _student(db, 1, "PM-L4"), _student(db, 2, "PM-L4")
    First = _promotion(db, One, 75)
    assert C.LevelPassed(db, First) == 400
    assert C.LevelPassed(db, First) == 0  # never twice
    assert C.LevelPassed(db, _promotion(db, Two, 92)) == 600
    assert _coins(db, "u1") == 400 and _coins(db, "u2") == 600
    Titles = [N.title for N in db.query(Notification).filter_by(type="COINS_MILESTONE").order_by(Notification.recipient_user_id)]
    assert Titles == ["Level Passed! +400 MathCoins", "Level Passed! +600 MathCoins"]


def test_a_promotion_opening_the_goals_tier_tells_the_student(db):
    _since(db, NOW - timedelta(days=30))
    Student_ = _student(db, 1, "PM-L2", coins=5000)
    Item = R.CreateItem(db, Name="Brush Pens", Price=5200, UserId="admin")  # tier 2, opens at PM-L3 (18 Dec ladder)
    assert Item.tier == 2
    R.SetGoal(db, Student_, Item.id)
    Student_.current_level_id = "lv-PM-L3"
    db.commit()
    Promotion = _promotion(db, Student_, 80)
    assert C.LevelPassed(db, Promotion) == 400
    Note = db.query(Notification).filter_by(recipient_user_id="u1", type="REWARD_GOAL_REACHED").all()
    assert [N.title for N in Note] == ["You Can Unlock Your Goal!"]  # the level coins crossed the price: one message, not two
    # a student who already had the coins hears that the goal is open now
    Rich = _student(db, 2, "PM-L2", coins=6000)
    R.SetGoal(db, Rich, Item.id)
    Rich.current_level_id = "lv-PM-L3"
    db.commit()
    assert C.LevelPassed(db, _promotion(db, Rich, 80)) == 400
    assert [N.title for N in db.query(Notification).filter_by(recipient_user_id="u2", type="REWARD_GOAL_REACHED")] == ["Your Goal Is Open Now!"]


# ---------- steady weeks ---------------------------------------------------------------

def _scheduled(db, student, sheet, opens: datetime, *, on_time=True, done=True):
    Row = Assignment(id=str(uuid.uuid4()), assignment_type="PRACTICE", dps_id=sheet.id, assigned_to_type="STUDENT", assigned_to_id=student.id,
                     title="Sheet", start_time=opens, assignment_source="ORIGINAL", is_active=True)
    db.add(Row)
    db.commit()
    if done:
        _attempt(db, student, sheet, 90, when=opens + timedelta(hours=1 if on_time else 30), punctuality="ON_TIME" if on_time else "LATE",
                 assignment_id=Row.id, process=False)
    return Row


def _monday(weeks_back: int) -> datetime:
    Today = NOW.astimezone(IST).date()
    Monday = Today - timedelta(days=Today.weekday()) - timedelta(weeks=weeks_back)
    return datetime(Monday.year, Monday.month, Monday.day, 10, 0, tzinfo=IST)


def test_four_steady_weeks_pay_once_and_a_late_sheet_starts_again(db):
    _since(db, _monday(9) - timedelta(days=1))
    One, Two = _student(db, 1), _student(db, 2)
    _, Sheets = _lesson(db)
    for Back in (8, 7, 6, 5):  # four steady weeks
        _scheduled(db, One, Sheets[0], _monday(Back))
        _scheduled(db, One, Sheets[1], _monday(Back) + timedelta(days=2))
    # a week with nothing scheduled (week 4 back) is skipped, not a break
    for Back in (3, 2):
        _scheduled(db, One, Sheets[2], _monday(Back))
    # student 2: three steady weeks, one late, three more
    for Back in (8, 7, 6):
        _scheduled(db, Two, Sheets[0], _monday(Back))
    _scheduled(db, Two, Sheets[0], _monday(5), on_time=False)
    for Back in (4, 3, 2):
        _scheduled(db, Two, Sheets[0], _monday(Back))
    assert C.RunSteadyWeeks(db, NOW) == 1
    assert C.RunSteadyWeeks(db, NOW) == 0  # safe to run again
    assert _coins(db, "u1") == 60 and _coins(db, "u2") == 0
    Runs = C.SteadyWeeksFor(db, ["s1", "s2"], C.Rules(db), NOW)
    assert Runs["s1"]["run"] == 2 and Runs["s2"]["run"] == 3
    Paid = db.query(EconomyTransaction).filter_by(user_id="u1", source_action="STEADY_WEEKS").one()
    assert Paid.reference_id == _monday(5).date().isoformat()


def test_this_weeks_sheets_show_on_time_and_missed(db):
    _since(db, _monday(2))
    Student_ = _student(db, 1)
    _, Sheets = _lesson(db)
    _scheduled(db, Student_, Sheets[0], _monday(0))  # Monday, done on time
    _scheduled(db, Student_, Sheets[1], _monday(0) + timedelta(days=1), done=False)  # Tuesday, not done: missed
    _scheduled(db, Student_, Sheets[2], NOW.astimezone(IST).replace(hour=9), done=False)  # today: still open
    Week = C.SteadyWeeksFor(db, ["s1"], C.Rules(db), NOW)["s1"]["thisWeek"]
    assert Week == {"scheduled": 3, "onTime": 1, "missed": 1}


# ---------- top places in a mock ----------------------------------------------------------

def _mock(db, takers: list[tuple[int, float, int]], *, due: datetime, level="IM-L2"):
    Exam = CompetitionMockExam(id=str(uuid.uuid4()), title="IM-L2 Mock 3", module_id="mod-IM", level_id=f"lv-{level}", total_questions=10, duration_seconds=3600, status="PUBLISHED")
    db.add(Exam)
    for N, Percent, Seconds in takers:
        if not db.get(Student, f"s{N}"):
            _student(db, N, level)
        Assign = CompetitionMockAssignment(id=str(uuid.uuid4()), mock_exam_id=Exam.id, student_id=f"s{N}", due_at=due, assigned_at=due - timedelta(days=7))
        Try = CompetitionMockAttempt(id=str(uuid.uuid4()), mock_assignment_id=Assign.id, mock_exam_id=Exam.id, student_id=f"s{N}", attempt_number=1, status="SUBMITTED",
                                     started_at=due - timedelta(days=1), expires_at=due, duration_seconds=3600, percentage=Percent, time_taken_seconds=Seconds)
        db.add_all([Assign, Try])
        db.flush()
        db.add(CompetitionMockResultSummary(id=str(uuid.uuid4()), mock_attempt_id=Try.id, mock_assignment_id=Assign.id, mock_exam_id=Exam.id, student_id=f"s{N}",
                                            percentage=Percent, accuracy_percentage=Percent, time_taken_seconds=Seconds, performance_band="GOOD"))
    db.commit()
    return Exam


def test_the_top_three_of_a_closed_mock_are_paid_once(db):
    _since(db, NOW - timedelta(days=30))
    Exam = _mock(db, [(1, 96, 900), (2, 96, 800), (3, 88, 700), (4, 70, 600), (5, 40, 500), (6, 20, 400)], due=NOW - timedelta(days=1))
    _student(db, 7, demo=True)
    db.add(CompetitionMockResultSummary(id="demo-r", mock_attempt_id="demo-a", mock_assignment_id="x", mock_exam_id=Exam.id, student_id="s7",
                                        percentage=100, accuracy_percentage=100, time_taken_seconds=10, performance_band="GOOD"))
    db.commit()
    assert [Id for Id, _ in C.MockTopPlaces(db, Exam.id, C.Rules(db))] == ["s2", "s1", "s3"]  # a demo account never takes a place; ties go to the quicker
    assert C.RunMockTops(db, NOW) == 3
    assert C.RunMockTops(db, NOW) == 0
    assert [_coins(db, f"u{N}") for N in (1, 2, 3, 4, 7)] == [50, 50, 50, 0, 0]
    Second = db.query(Notification).filter_by(recipient_user_id="u1", type="COINS_MILESTONE").one()
    assert "came 2nd in IM-L2 Mock 3 with 96%" in Second.message


def test_a_mock_pays_no_places_while_open_with_few_takers_or_before_the_rules(db):
    _since(db, NOW - timedelta(days=30))
    _mock(db, [(1, 90, 900), (2, 80, 900), (3, 70, 900), (4, 60, 900), (5, 55, 900)], due=NOW + timedelta(days=1))  # still open
    _mock(db, [(6, 90, 900), (7, 80, 900), (8, 70, 900), (9, 60, 900)], due=NOW - timedelta(days=1))  # only 4 took it
    _mock(db, [(10, 90, 900), (11, 80, 900), (12, 70, 900), (13, 60, 900), (14, 55, 900)], due=NOW - timedelta(days=40))  # closed before the rules
    assert C.RunMockTops(db, NOW) == 0


def test_a_mock_pays_its_flat_coins_only_the_first_time_it_is_passed(db):
    Student_ = _student(db, 1)
    Exam = _mock(db, [(1, 45, 900)], due=NOW)
    First = db.query(CompetitionMockAttempt).filter_by(student_id="s1").one()
    assert C.PassedBefore(db, "MOCK", First) is False
    Again = CompetitionMockAttempt(id="again", mock_assignment_id=First.mock_assignment_id, mock_exam_id=Exam.id, student_id="s1", attempt_number=2, status="SUBMITTED",
                                   started_at=NOW, expires_at=NOW, duration_seconds=3600, percentage=80)
    db.add(Again)
    db.commit()
    assert C.PassedBefore(db, "MOCK", Again) is False  # the first try was below 50%
    Third = CompetitionMockAttempt(id="third", mock_assignment_id=First.mock_assignment_id, mock_exam_id=Exam.id, student_id="s1", attempt_number=3, status="SUBMITTED",
                                   started_at=NOW, expires_at=NOW, duration_seconds=3600, percentage=95)
    db.add(Third)
    db.commit()
    assert C.PassedBefore(db, "MOCK", Third) is True


# ---------- reward tiers along each path --------------------------------------------------

@pytest.mark.parametrize("level, tier, next_at", [
    ("YLM-L1", 1, "PM-L3"), ("PM-L1", 1, "PM-L3"), ("PM-L2", 1, "PM-L3"), ("PM-L3", 2, "IM-L2"), ("PM-L4", 2, "IM-L2"),
    ("BM-L1", 1, "IM-L1"), ("IM-L1", 2, "IM-L2"), ("IM-L2", 3, "IM-L4"), ("IM-L3", 3, "IM-L4"), ("IM-L4", 4, None), ("MM-L1", 4, None),
])
def test_tiers_open_along_every_path(db, level, tier, next_at):
    Student_ = _student(db, 1, level)
    assert C.TierFor(db, Student_) == tier
    assert C.UnlocksAt(db, Student_, tier + 1) == next_at if tier < 4 else True


def test_a_student_with_no_level_sees_tier_one_and_every_opening_level(db):
    Student_ = _student(db, 1)
    Student_.current_level_id = None
    db.commit()
    assert C.TierFor(db, Student_) == 1
    assert C.UnlocksAt(db, Student_, 2) == "PM-L3 or IM-L1"


def test_prices_take_their_tier_and_the_store_locks_higher_tiers(db):
    # 18 Dec 2026 ladder: 3,000-4,000 / 4,800-6,000 / 7,000-8,800 / 10,000-12,500.
    assert [C.TierForPrice(P) for P in (3000, 4000, 4800, 6000, 7000, 8800, 10000, 12500)] == [1, 1, 2, 2, 3, 3, 4, 4]
    Student_ = _student(db, 1, "BM-L1", coins=8000)
    Cheap = R.CreateItem(db, Name="Writing Kit", Price=3000, UserId="admin")
    Top = R.CreateItem(db, Name="Backpack", Price=12500, UserId="admin")
    Mid = R.CreateItem(db, Name="Bottle", Price=7600, Tier=1, UserId="admin")  # an admin can put any reward in any tier
    Store = R.StorePayload(db, Student_)
    ByName = {Item["name"]: Item for Item in Store["items"]}
    assert ByName["Writing Kit"]["locked"] is False and ByName["Writing Kit"]["canUnlock"] is True
    assert ByName["Backpack"]["locked"] is True and ByName["Backpack"]["unlocksAt"] == "IM-L4" and ByName["Backpack"]["canUnlock"] is False
    assert ByName["Bottle"]["tier"] == 1 and ByName["Bottle"]["canUnlock"] is True
    assert Store["progress"]["tier"] == 1 and Store["progress"]["nextTier"] == {"tier": 2, "unlocksAt": "IM-L1"}
    with pytest.raises(R.RewardError) as Problem:
        R.UnlockReward(db, Student_, Top.id, "k1")
    assert Problem.value.code == "TIER_LOCKED" and "IM-L4" in Problem.value.message
    assert _coins(db, "u1") == 8000  # nothing spent
    Order, Created = R.UnlockReward(db, Student_, Cheap.id, "k2")
    assert Created and _coins(db, "u1") == 5000
    R.SetGoal(db, Student_, Top.id)  # a locked reward can still be the goal
    with pytest.raises(R.RewardError):
        R.UpdateItem(db, Mid.id, Tier=5)
    assert R.UpdateItem(db, Mid.id, Tier=3).tier == 3


def test_no_you_can_unlock_your_goal_while_its_tier_is_locked(db):
    Student_ = _student(db, 1, "PM-L1")
    Top = R.CreateItem(db, Name="Backpack", Price=500, Tier=4, UserId="admin")
    R.SetGoal(db, Student_, Top.id)
    EconomyService.award_xp_and_coins(db, "u1", 0, 600, "DPS_COMPLETION", "a")
    assert db.query(Notification).filter_by(type="REWARD_GOAL_REACHED").count() == 0
    Top.tier = 1
    db.commit()
    EconomyService.award_xp_and_coins(db, "u1", 0, 0, "DPS_COMPLETION", "b")
    Spent = R.UnlockReward(db, Student_, Top.id, "k")[0]
    R.CancelOrder(db, Student_, Spent.id)  # the refund crosses the price again, now the tier is open
    assert db.query(Notification).filter_by(type="REWARD_GOAL_REACHED").count() == 1


# ---------- the rules an admin can change -------------------------------------------------

def test_rules_are_validated_saved_and_used(db):
    with pytest.raises(C.CoinRulesError):
        C.SaveRules(db, {"sheetBase": -1}, "admin")
    with pytest.raises(C.CoinRulesError):
        C.SaveRules(db, {"sheetGoodPercent": 99}, "admin")  # steps must go up (top is 95)
    with pytest.raises(C.CoinRulesError):
        C.SaveRules(db, {"tier3From": ["IM-L9"]}, "admin")
    with pytest.raises(C.CoinRulesError):
        C.SaveRules(db, {"tier3From": []}, "admin")
    with pytest.raises(C.CoinRulesError):
        C.SaveRules(db, {"levelHighCoins": 100}, "admin")
    with pytest.raises(C.CoinRulesError):
        C.SaveRules(db, {"somethingElse": 1}, "admin")
    Saved = C.SaveRules(db, {"sheetBase": 12, "tier3From": ["im-l3", "IM-L3"], "rupeesPerCoin": 0.25}, "admin")
    assert Saved["sheetBase"] == 12 and Saved["tier3From"] == ["IM-L3"] and Saved["lessonCoins"] == 25
    assert json.loads(db.get(CoinSettings, "default").settings_json)["sheetBase"] == 12
    assert C.SheetCoins(100, OnTime=False, TimeTakenSeconds=1200, DurationSeconds=1200, R=C.Rules(db))["total"] == 24
    Student_ = _student(db, 1, "IM-L2")
    assert C.TierFor(db, Student_) == 2  # tier 3 now opens at IM-L3


def test_the_milestones_start_is_set_once(db):
    First = C.Rules(db)["milestonesFrom"]
    C.SaveRules(db, {"sheetBase": 11}, "admin")
    assert C.Rules(db)["milestonesFrom"] == First


def test_award_coins_once_never_pays_twice(db):
    _student(db, 1)
    assert EconomyService.award_coins_once(db, "u1", 25, "LESSON_MASTERED", "lesson-1") is True
    assert EconomyService.award_coins_once(db, "u1", 25, "LESSON_MASTERED", "lesson-1") is False
    assert EconomyService.award_coins_once(db, "u1", 0, "LESSON_MASTERED", "lesson-2") is False
    Wallet = db.query(UserEconomy).filter_by(user_id="u1").one()
    assert Wallet.coin_balance == 25 and Wallet.lifetime_coins_earned == 25 and Wallet.current_xp == 0


def test_the_budget_counts_coins_and_who_can_unlock_by_tier(db):
    _student(db, 1, "PM-L1", coins=3500)
    _student(db, 2, "IM-L2", coins=8000)
    _student(db, 3, "MM-L1", coins=100)
    _student(db, 4, "MM-L1", coins=9000, demo=True)  # never counted
    for Name, Price in (("Kit", 3000), ("Pens", 4800), ("Bottle", 7600), ("Backpack", 12500)):
        R.CreateItem(db, Name=Name, Price=Price, UserId="admin")
    Budget = R.AdminBudget(db)
    assert Budget["students"] == 3 and Budget["held"] == {"coins": 11600, "rupees": 3480}
    Tiers = {Row["tier"]: Row for Row in Budget["tiers"]}
    assert Tiers[1]["canUnlockNow"] == 2 and Tiers[2]["canUnlockNow"] == 1 and Tiers[3]["canUnlockNow"] == 1 and Tiers[4]["canUnlockNow"] == 0
    assert Tiers[4]["studentsOpen"] == 1 and Tiers[3]["opensAt"] == ["IM-L2"]
    assert Budget["thisMonth"]["sheets"] + Budget["lastMonth"]["sheets"] == 11600


def test_coin_history_names_the_milestones(db):
    _since(db, NOW - timedelta(days=30))
    Student_ = _student(db, 1, "PM-L4")
    LessonRow, _ = _lesson(db, level="PM-L3", number=7)
    EconomyService.award_coins_once(db, "u1", 25, "LESSON_MASTERED", LessonRow.id)
    C.LevelPassed(db, _promotion(db, Student_, 50))
    EconomyService.award_coins_once(db, "u1", 60, "STEADY_WEEKS", "2026-11-30")
    Labels = sorted(Entry["label"] for Entry in R.CoinHistory(db, "u1")["entries"])
    assert Labels == ["Lesson Mastered · PM-L3 · Lesson 7", "Level Passed · PM-L3 to PM-L4", "Steady Weeks · week to 6 Dec 2026"]


# ---------- the admin and student API ------------------------------------------------------

@pytest.fixture()
def client(db):
    from app.database import get_db
    from app.dependencies import get_current_student, get_current_user
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: db.get(User, "admin")
    yield app
    app.dependency_overrides.clear()


def test_admin_can_read_and_change_the_rules_and_see_the_budget(client, db):
    Http = TestClient(client)
    Got = Http.get("/api/admin/rewards/coin-rules").json()
    assert Got["rules"]["sheetBase"] == 10 and Got["rules"]["tier2From"] == ["PM-L3", "IM-L1"]
    assert [Row["code"] for Row in Got["levels"]][:3] == ["YLM-L1", "PM-L1", "PM-L2"]
    assert Got["paths"] == [
        ["YLM-L1", "PM-L2", "PM-L3", "PM-L4", "IM-L1", "IM-L2", "IM-L3", "IM-L4", "MM-L1"],
        ["PM-L1", "PM-L2", "PM-L3", "PM-L4", "IM-L1", "IM-L2", "IM-L3", "IM-L4", "MM-L1"],
        ["BM-L1", "IM-L1", "IM-L2", "IM-L3", "IM-L4", "MM-L1"],
    ]
    Bad = Http.put("/api/admin/rewards/coin-rules", json={"rules": {"sheetBase": "lots"}})
    assert Bad.status_code == 400
    Saved = Http.put("/api/admin/rewards/coin-rules", json={"rules": {"lessonCoins": 30}}).json()
    assert Saved["rules"]["lessonCoins"] == 30 and Saved["updatedBy"] == "Office Admin"
    assert Http.get("/api/admin/rewards/budget").status_code == 200
    Item = Http.post("/api/admin/rewards/items", json={"name": "Football", "price": 8800}).json()["item"]
    assert Item["tier"] == 3
    assert Http.patch(f"/api/admin/rewards/items/{Item['id']}", json={"tier": 4}).json()["item"]["tier"] == 4


def test_announcement_goes_once_to_real_active_students(db):
    import importlib.util
    from pathlib import Path

    Spec = importlib.util.spec_from_file_location("announce", Path(__file__).resolve().parent.parent / "scripts" / "announce_coin_rules.py")
    Module_ = importlib.util.module_from_spec(Spec)
    Spec.loader.exec_module(Module_)
    _student(db, 1), _student(db, 2), _student(db, 3, demo=True), _student(db, 4, active=False)
    Dry = Module_.Announce(db, Apply=False)
    assert "Would send: 2" in Dry[2] and db.query(Notification).count() == 0
    assert "up to 25 coins" in Dry[1] and "+400 (or +600)" in Dry[1]
    Module_.Announce(db, Apply=True)
    assert "Sent: 0  Already sent: 2" in Module_.Announce(db, Apply=True)[2]
    assert db.query(Notification).filter_by(type="COINS_RULES_CHANGED").count() == 2
