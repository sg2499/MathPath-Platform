"""Tell every student how MathCoins work now (2026-12-09, coins by progress).

One in-app notification per real, active student, under Achievements, that
opens the Reward Store. Each has a fixed id, so running this again never
sends it twice. Read-only unless --apply.

    PYTHONPATH=. .venv/bin/python scripts/announce_coin_rules.py
    PYTHONPATH=. .venv/bin/python scripts/announce_coin_rules.py --apply
"""
from __future__ import annotations

import argparse

from app.database import SessionLocal
from app.models import Notification, Student
from app.services.coin_rules import Rules

TITLE = "MathCoins Now Grow With Your Progress"


def Message(R: dict) -> str:
    return (
        f"Each sheet now earns up to {int(round(R['sheetBase'] * R['sheetTopTimes'])) + int(R['sheetOnTime']) + int(R['sheetSpeedCoins'])} coins, "
        f"and the big coins come from progress: +{int(R['lessonCoins'])} for every lesson mastered, "
        f"+{int(R['steadyCoins'])} for {int(R['steadyWeeks'])} steady weeks, +{int(R['levelCoins'])} (or +{int(R['levelHighCoins'])}) for every level passed "
        f"and +{int(R['mockTopCoins'])} for the top {int(R['mockTopPlaces'])} in a mock. "
        "The bigger rewards open as you move up the levels. Your coins are all still yours."
    )


def Announce(Db, *, Apply: bool) -> list[str]:
    from app.services.notification_service import CreateNotification

    R = Rules(Db)
    Students = Db.query(Student).filter(Student.is_active == True, Student.is_demo == False).all()  # noqa: E712
    Sent = Skipped = 0
    for StudentRow in Students:
        Id = f"coins-rules-dec2026-{StudentRow.user_id}"
        if Db.query(Notification.id).filter(Notification.id == Id).first():
            Skipped += 1
            continue
        if Apply:
            CreateNotification(
                Db,
                notification_id=Id,
                recipient_user_id=StudentRow.user_id,
                recipient_role="STUDENT",
                type="COINS_RULES_CHANGED",
                category="REWARD",
                title=TITLE,
                message=Message(R),
                student_id=StudentRow.id,
                target_route="/student/rewards",
                color_variant="AMBER",
            )
        Sent += 1
    if Apply:
        Db.commit()
    Lines = [f"Title: {TITLE}", f"Message: {Message(R)}", f"{'Sent' if Apply else 'Would send'}: {Sent}  Already sent: {Skipped}"]
    return Lines + ([] if Apply else ["Dry run: nothing sent. Add --apply."])


def main() -> None:
    Parser = argparse.ArgumentParser()
    Parser.add_argument("--apply", action="store_true")
    Args = Parser.parse_args()
    Db = SessionLocal()
    try:
        for Line in Announce(Db, Apply=Args.apply):
            print(Line)
    except Exception:
        Db.rollback()
        raise
    finally:
        Db.close()


if __name__ == "__main__":
    main()
