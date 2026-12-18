"""The opening catalogue (2026-10-18): the 16 gifts from the old portal's
Reward Charts, with tidied names, their photos (bundled in
app/assets/rewards) and prices re-tuned to the coin system.

Prices are weeks of steady work: a student doing 3 DPS sheets a week earns
about 200 coins (live data, 18 Oct: median 58 a week, top quarter 113,
regular students 216-361). 19 Oct (Shailesh): rewards start at 2,000 coins
and climb gradually to 6,800, so the cheapest gift is about 10 weeks of
steady work and the backpack about 34; they must be earned. Seeding adds
missing items only and never overwrites an admin's edits (seed_key).

18 Dec 2026 (Shailesh): "we need to increase the starting points of rewards
and the differences between each tier also needs to be increased which would
make it challenging and force the students to be regular, and complete their
tasks religiously". The ladder is now 3,000-4,000 / 4,800-6,000 /
7,000-8,800 / 10,000-12,500 (tiers 1-4), applied once at start-up to items
still at their 19 Oct price, from the moment it goes live (no notice
period). Rewards already unlocked keep the price they were unlocked at."""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AuditLog, RewardItem
from app.services.coin_rules import TierForPrice
from app.services.reward_images import REWARD_UPLOAD_DIR

log = logging.getLogger(__name__)

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "rewards"

# (seed key, name, description, coins)
OPENING_ITEMS = [
    ("writing-kit", "Hauser XO Writing Kit", "A complete writing set: pens, pencil, ruler, sharpener and eraser in one pack.", 3000),
    ("mandala-book", "Mandala Colouring Book", "Page after page of mandala patterns to colour in, slowly and calmly.", 3250),
    ("gel-pens-12", "Luxor Gelaxy Gel Pens, 12 Colours", "Refillable gel pens in 12 bright colours.", 3500),
    ("flying-disc", "Skydisc Flying Disc", "An aerodynamic flying disc for the park, the beach or the playground.", 3750),
    ("tic-tac-toe-3d", "3D Tic-Tac-Toe", "The classic game played in three dimensions. Think two moves ahead to win.", 4000),
    ("gel-pen-jar", "Cello Aqua Gel Pen Jar, 25 Pens", "A jar of 25 smooth, waterproof blue gel pens.", 4800),
    ("india-map-jigsaw", "India Map Jigsaw, 104 Pieces", "Piece together every state of India in this 104-piece puzzle.", 5200),
    ("sliding-puzzle", "Drift Number Sliding Puzzle", "The classic 15 puzzle with magnetic tiles: slide them back into order.", 5600),
    ("dual-tip-markers", "Dual-Tip Art Markers, 12 Colours", "A marker on one end and a highlighter on the other, in 12 colours.", 6000),
    ("brush-pens-24", "Dual-Tip Brush Pens, 24 Shades", "A brush tip and a fine liner in 24 shades, for drawing and lettering.", 7000),
    ("steel-bottle", "PEXPO Steel Water Bottle, 1 Litre", "A stainless steel sports bottle with a sipper cap.", 7600),
    ("parker-pen", "Parker Vector Ball Pen", "The classic Parker Vector with a chrome trim.", 8200),
    ("football", "Vector X Football, Size 5", "A durable match ball for turf, grass and hard ground.", 8800),
    ("science-kit", "Electricity & Magnetism Science Kit", "More than 100 experiments with a motor, magnets and circuits.", 10000),
    ("dartboard", "Magnetic Dartboard, 15 Inch", "Magnetic darts that stick without a point, with 4 darts, for indoors and out.", 11250),
    ("backpack", "Lightweight School Backpack", "A roomy, light backpack for school and days out.", 12500),
]


def _SeedImage(Key: str) -> str | None:
    Source = ASSETS / f"{Key}.webp"
    if not Source.exists():
        return None
    REWARD_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    Target = REWARD_UPLOAD_DIR / f"starter-{Key}.webp"
    if not Target.exists():
        shutil.copyfile(Source, Target)
    return f"/uploads/rewards/{Target.name}"


# 19 Oct re-price: the opening prices (18 Oct) -> the new ladder. Applied once
# at start-up to items still at their opening price, so a price an admin has
# already changed in the Catalogue is left alone. Rewards already unlocked keep
# the price they were unlocked at (stored on the order).
OPENING_PRICES_18_OCT = {
    "writing-kit": 800, "mandala-book": 1000, "gel-pens-12": 1200, "flying-disc": 1400,
    "tic-tac-toe-3d": 1600, "gel-pen-jar": 1800, "india-map-jigsaw": 2000, "sliding-puzzle": 2200,
    "dual-tip-markers": 2400, "brush-pens-24": 2800, "steel-bottle": 3200, "parker-pen": 3600,
    "football": 4000, "science-kit": 4400, "dartboard": 4800, "backpack": 5200,
}


# The 19 Oct ladder (the prices until 18 Dec 2026), frozen here so the two
# one-time re-prices below never depend on today's OPENING_ITEMS.
PRICES_19_OCT = {
    "writing-kit": 2000, "mandala-book": 2200, "gel-pens-12": 2400, "flying-disc": 2600,
    "tic-tac-toe-3d": 2800, "gel-pen-jar": 3000, "india-map-jigsaw": 3300, "sliding-puzzle": 3600,
    "dual-tip-markers": 3900, "brush-pens-24": 4200, "steel-bottle": 4500, "parker-pen": 4900,
    "football": 5300, "science-kit": 5700, "dartboard": 6200, "backpack": 6800,
}
# 18 Dec ladder, applied exactly once: the marker is an audit_logs row with a
# fixed id, looked up by primary key.
REPRICE_DEC18_MARKER_ID = "reward-ladder-2026-12-18"


def ApplyRepriceOct19(Db: Session) -> int:
    New = PRICES_19_OCT
    Changed = 0
    for Item in Db.query(RewardItem).filter(RewardItem.seed_key.in_(list(OPENING_PRICES_18_OCT))).all():
        if Item.price_coins == OPENING_PRICES_18_OCT[Item.seed_key] and Item.price_coins != New[Item.seed_key]:
            Item.price_coins = New[Item.seed_key]
            Changed += 1
    if Changed:
        Db.commit()
    return Changed


def SeedRewardItems(Db: Session) -> int:
    Known = {Key for (Key,) in Db.query(RewardItem.seed_key).filter(RewardItem.seed_key.isnot(None)).all()}
    Added = 0
    for Index, (Key, Name, Description, Price) in enumerate(OPENING_ITEMS):
        if Key in Known:
            _SeedImage(Key)  # a fresh server still gets the photo file
            continue
        Db.add(RewardItem(seed_key=Key, name=Name, description=Description, price_coins=Price, image_url=_SeedImage(Key), sort_order=(Index + 1) * 10, is_active=True, tier=TierForPrice(Price)))
        Added += 1
    if Added:
        Db.commit()
    ApplyRepriceOct19(Db)
    try:
        ApplyRepriceDec18(Db)
    except IntegrityError:
        # Normally another worker starting at the same moment did it first;
        # logged in full in case it was anything else.
        Db.rollback()
        log.warning("Reward ladder 18 Dec: not applied by this worker (IntegrityError)", exc_info=True)
    return Added


def ApplyRepriceDec18(Db: Session) -> dict:
    """Once: every opening item still at its 19 Oct price moves to the
    18 Dec ladder (OPENING_ITEMS). An item an admin re-priced is left alone
    and listed. Tiers are kept (the ladder keeps every item in its tier).
    Returns {"changed": [...], "kept": [...]}, or {} when already done."""
    import json

    if Db.get(AuditLog, REPRICE_DEC18_MARKER_ID) is not None:
        return {}
    New = {Key: Price for Key, _, _, Price in OPENING_ITEMS}
    Changed: list[dict] = []
    Kept: list[dict] = []
    for Item in Db.query(RewardItem).filter(RewardItem.seed_key.in_(list(PRICES_19_OCT))).order_by(RewardItem.sort_order).all():
        if Item.price_coins == PRICES_19_OCT[Item.seed_key]:
            Changed.append({"item": Item.name, "from": Item.price_coins, "to": New[Item.seed_key]})
            Item.price_coins = New[Item.seed_key]
        else:
            Kept.append({"item": Item.name, "price": Item.price_coins})
    Result = {"changed": Changed, "kept": Kept, "studentsTold": _TellStudentsDec18(Db)}
    Db.add(AuditLog(id=REPRICE_DEC18_MARKER_ID, event_type="REWARD_LADDER_REPRICED", event_data_json=json.dumps(Result)))
    Db.commit()
    return Result


# Shailesh, 18 Dec: "a gentle, motivational and inspirational note so that
# they take it in a positive way instead of snapping out". One in-app note per
# active student (demo accounts too, in-app only), under Achievements, opening
# the Reward Store. A fixed id per student, so it is never sent twice.
REPRICE_DEC18_NOTE_TITLE = "Your Reward Store Just Levelled Up"
REPRICE_DEC18_NOTE = (
    "Great things are worth working for. From today, every reward in your Reward Store "
    "asks for a little more effort, so each one you unlock will feel like a real win. "
    "Every coin you have already earned is still yours. Keep doing your sheets on time, "
    "day after day, and watch your MathCoins grow. Small steps every day lead to big "
    "rewards. We believe in you, keep going!"
)


def _TellStudentsDec18(Db: Session) -> int:
    from app.models import Notification, Student
    from app.services.notification_service import CreateNotification

    Told = 0
    for StudentRow in Db.query(Student).filter(Student.is_active == True).all():  # noqa: E712
        Id = f"reward-ladder-dec2026-{StudentRow.user_id}"
        if Db.get(Notification, Id) is not None:
            continue
        CreateNotification(
            Db,
            notification_id=Id,
            recipient_user_id=StudentRow.user_id,
            recipient_role="STUDENT",
            type="REWARD_PRICES_CHANGED",
            category="REWARD",
            title=REPRICE_DEC18_NOTE_TITLE,
            message=REPRICE_DEC18_NOTE,
            student_id=StudentRow.id,
            target_route="/student/rewards",
            color_variant="AMBER",
        )
        Told += 1
    return Told
