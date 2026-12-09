import random
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from app.models.models import UserEconomy, EconomyTransaction, CollectiblesDictionary, UserCollectibles

# ---------------------------------------------------------
# AAA GAMIFICATION PROGRESSION CURVE
# ---------------------------------------------------------
# 34 Tier system based on R6 Siege.
# The curve gets exponentially steeper in Emerald and Diamond.
RANK_TIERS = [
    {"tier": "COPPER_V", "xp": 0},
    {"tier": "COPPER_IV", "xp": 500},
    {"tier": "COPPER_III", "xp": 1100},
    {"tier": "COPPER_II", "xp": 1800},
    {"tier": "COPPER_I", "xp": 2600},

    {"tier": "BRONZE_V", "xp": 3500},
    {"tier": "BRONZE_IV", "xp": 4500},
    {"tier": "BRONZE_III", "xp": 5600},
    {"tier": "BRONZE_II", "xp": 6800},
    {"tier": "BRONZE_I", "xp": 8100},

    {"tier": "SILVER_V", "xp": 9500},
    {"tier": "SILVER_IV", "xp": 11000},
    {"tier": "SILVER_III", "xp": 12600},
    {"tier": "SILVER_II", "xp": 14300},
    {"tier": "SILVER_I", "xp": 16100},

    {"tier": "GOLD_V", "xp": 18000},
    {"tier": "GOLD_IV", "xp": 20000},
    {"tier": "GOLD_III", "xp": 22100},
    {"tier": "GOLD_II", "xp": 24300},
    {"tier": "GOLD_I", "xp": 26600},

    {"tier": "PLATINUM_V", "xp": 29000},
    {"tier": "PLATINUM_IV", "xp": 31500},
    {"tier": "PLATINUM_III", "xp": 34100},
    {"tier": "PLATINUM_II", "xp": 36800},
    {"tier": "PLATINUM_I", "xp": 39600},

    {"tier": "EMERALD_V", "xp": 43000},
    {"tier": "EMERALD_IV", "xp": 46600},
    {"tier": "EMERALD_III", "xp": 50400},
    {"tier": "EMERALD_II", "xp": 54400},
    {"tier": "EMERALD_I", "xp": 58600},

    {"tier": "DIAMOND_III", "xp": 65000},
    {"tier": "DIAMOND_II", "xp": 72000},
    {"tier": "DIAMOND_I", "xp": 80000},

    {"tier": "CHAMPION", "xp": 100000}, # Infinite Cap
]

def calculate_rank_from_xp(xp: int) -> str:
    """Evaluates absolute XP and returns the precise Rank Tier string."""
    current_tier = "COPPER_V"
    for r in RANK_TIERS:
        if xp >= r["xp"]:
            current_tier = r["tier"]
        else:
            break
    return current_tier

# ---------------------------------------------------------
# RNG LOOT DROP ENGINE
# ---------------------------------------------------------
RARITY_WEIGHTS = {
    "COMMON": 60.0,
    "UNCOMMON": 25.0,
    "RARE": 10.0,
    "EPIC": 4.0,
    "LEGENDARY": 1.0
}

def roll_loot_drop(base_chance_percent: float, multiplier: float = 1.0) -> bool:
    """
    Rolls a dice to see if a loot pack drops based on performance.
    E.g., completing a Mock might have a 20% base chance. A perfect score applies a 2.5x multiplier (50%).
    """
    final_chance = min(base_chance_percent * multiplier, 100.0)
    roll = random.uniform(0.0, 100.0)
    return roll <= final_chance

def roll_rarity(boost_luck: bool = False) -> str:
    """
    Rolls the RNG wheel for the rarity of an item.
    If 'boost_luck' is True (e.g. from an Elite Chest), Common is eliminated.
    """
    weights = RARITY_WEIGHTS.copy()
    if boost_luck:
        weights["COMMON"] = 0.0
        weights["UNCOMMON"] = 50.0
        weights["RARE"] = 30.0
        weights["EPIC"] = 15.0
        weights["LEGENDARY"] = 5.0

    total_weight = sum(weights.values())
    roll = random.uniform(0, total_weight)
    
    current = 0.0
    for rarity, weight in weights.items():
        if weight == 0:
            continue
        current += weight
        if roll <= current:
            return rarity
    return "COMMON"

# ---------------------------------------------------------
# LEDGER & TRANSACTION SERVICE
# ---------------------------------------------------------

class EconomyService:
    @staticmethod
    def get_user_economy(db: Session, user_id: str) -> UserEconomy:
        econ = db.query(UserEconomy).filter(UserEconomy.user_id == user_id).first()
        if not econ:
            econ = UserEconomy(user_id=user_id, current_xp=0, coin_balance=0, lifetime_coins_earned=0, quantum_fragments=0)
            db.add(econ)
            db.commit()
            db.refresh(econ)
        return econ

    @staticmethod
    def lock_wallet(db: Session, user_id: str) -> UserEconomy:
        """The student's wallet row, locked until this transaction commits.

        2026-10-18 (Rewards): coins can now be spent as well as earned, so
        every change to a balance takes this lock first. Without it an award
        and a reward unlock landing at the same moment would each read the
        old balance and the second write would wipe out the first (a spend
        that vanishes, or coins paid twice). On SQLite (tests) the lock is a
        no-op."""
        econ = EconomyService.get_user_economy(db, user_id)
        return (
            db.query(UserEconomy)
            .filter(UserEconomy.id == econ.id)
            .with_for_update()
            .populate_existing()
            .one()
        )

    @staticmethod
    def spend_coins(db: Session, econ: UserEconomy, amount: int, source_action: str, reference_id: str) -> EconomyTransaction:
        """Take coins from a wallet already locked with lock_wallet(). Never
        goes below zero. Does not commit: the caller commits together with
        whatever the coins paid for, so the two can never get out of step.
        Only coin_balance changes; XP, rank and lifetime coins earned do not."""
        amount = int(amount)
        if amount <= 0:
            raise ValueError("Spend amount must be positive.")
        if econ.coin_balance < amount:
            raise ValueError("Not enough coins.")
        econ.coin_balance -= amount
        tx = EconomyTransaction(
            user_id=econ.user_id,
            transaction_type="SPEND",
            amount_xp=0,
            amount_coins=-amount,
            source_action=source_action,
            reference_id=reference_id,
        )
        db.add(tx)
        db.flush()
        return tx

    @staticmethod
    def refund_coins(db: Session, econ: UserEconomy, amount: int, source_action: str, reference_id: str) -> EconomyTransaction:
        """Give back coins that were spent (wallet locked with lock_wallet()).
        Does not commit, and does not count towards lifetime coins earned."""
        amount = int(amount)
        if amount <= 0:
            raise ValueError("Refund amount must be positive.")
        econ.coin_balance += amount
        tx = EconomyTransaction(
            user_id=econ.user_id,
            transaction_type="REFUND",
            amount_xp=0,
            amount_coins=amount,
            source_action=source_action,
            reference_id=reference_id,
        )
        db.add(tx)
        db.flush()
        return tx

    @staticmethod
    def award_coins_once(db: Session, user_id: str, coin_amount: int, source_action: str, reference_id: str) -> bool:
        """2026-12-09 (coins by progress): a milestone's coins, paid once.
        The wallet is locked first and the ledger checked under the lock, so
        two workers (or a retry) can never pay the same milestone twice.
        Coins only: XP and rank don't change. Returns whether it paid."""
        coin_amount = int(coin_amount)
        if coin_amount <= 0:
            return False
        econ = EconomyService.lock_wallet(db, user_id)
        already = (
            db.query(EconomyTransaction.id)
            .filter(
                EconomyTransaction.user_id == user_id,
                EconomyTransaction.source_action == source_action,
                EconomyTransaction.reference_id == reference_id,
            )
            .first()
        )
        if already is not None:
            db.rollback()
            return False
        balance_before = int(econ.coin_balance or 0)
        econ.coin_balance += coin_amount
        econ.lifetime_coins_earned += coin_amount
        db.add(EconomyTransaction(
            user_id=user_id,
            transaction_type="EARN",
            amount_xp=0,
            amount_coins=coin_amount,
            source_action=source_action,
            reference_id=reference_id,
        ))
        db.commit()
        try:
            from app.services.reward_notifications import NotifyGoalIfReached

            NotifyGoalIfReached(db, user_id, balance_before, balance_before + coin_amount)
        except Exception as e:
            import logging
            logging.error(f"Failed to check the reward goal for user {user_id}: {e}")
        return True

    @staticmethod
    def award_xp_and_coins(
        db: Session, 
        user_id: str, 
        xp_amount: int, 
        coin_amount: int, 
        source_action: str, 
        reference_id: Optional[str] = None
    ) -> Tuple[UserEconomy, bool]:
        """
        The absolute immutable ledger transaction. 
        Safely awards XP and Coins, logs the transaction, and checks for Rank Ups.
        """
        econ = EconomyService.lock_wallet(db, user_id)
        balance_before = int(econ.coin_balance or 0)

        # 1. Update Balances
        econ.current_xp += xp_amount
        if coin_amount > 0:
            econ.coin_balance += coin_amount
            econ.lifetime_coins_earned += coin_amount
        
        # 2. Evaluate Rank Jump
        old_rank = econ.current_rank_tier
        new_rank = calculate_rank_from_xp(econ.current_xp)
        ranked_up = old_rank != new_rank
        if ranked_up:
            econ.current_rank_tier = new_rank
            
        # 3. Log the Transaction Immutably
        if xp_amount > 0 or coin_amount > 0:
            tx = EconomyTransaction(
                user_id=user_id,
                transaction_type="EARN",
                amount_xp=xp_amount,
                amount_coins=coin_amount,
                source_action=source_action,
                reference_id=reference_id
            )
            db.add(tx)
            
        db.commit()
        db.refresh(econ)

        # Persisted-notification companion to the existing RankCinematicOverlay
        # live animation (2026-09-01, Shailesh's explicit instruction) --
        # additive, not a replacement. This is the single shared insertion
        # point for DPS/mock/assessment XP awards alike, so every activity
        # type that ranks a student up gets this notification for free.
        # Wrapped in its own try/except so a bug here can never break XP/coin
        # awarding, the one thing this function absolutely cannot fail at.
        # 2026-10-18 (Rewards): tell the student when these coins mean they can
        # now afford their goal. Wrapped like the rank notification below, so
        # it can never break awarding.
        if coin_amount > 0:
            try:
                from app.services.reward_notifications import NotifyGoalIfReached

                NotifyGoalIfReached(db, user_id, balance_before, int(econ.coin_balance or 0))
            except Exception as e:
                import logging
                logging.error(f"Failed to check the reward goal for user {user_id}: {e}")

        if ranked_up:
            try:
                from app.services.rank_notification_service import NotifyXpRankTierUp

                NotifyXpRankTierUp(db, user_id, old_rank, new_rank)
            except Exception as e:
                import logging
                logging.error(f"Failed to send XP rank-tier-up notification for user {user_id}: {e}")

        return econ, ranked_up

    @staticmethod
    def _accuracy_multiplier(accuracy_percent: float) -> float:
        """The one performance-to-reward curve used everywhere in the economy.

        Shared by every activity type (DPS, assessment, mock) so "how much
        better performance pays" is decided in exactly one place. <50% = 0.5x,
        50-75% = 1.0x, 75-90% = 1.5x, 90-100% (not perfect) = 2.0x, a perfect
        100% = 2.5x.
        """
        if accuracy_percent == 100.0:
            return 2.5
        if accuracy_percent >= 90.0:
            return 2.0
        if accuracy_percent >= 75.0:
            return 1.5
        if accuracy_percent < 50.0:
            return 0.5
        return 1.0

    @staticmethod
    def _accuracy_tier_label(accuracy_percent: float) -> str:
        """Display-facing tier name for _accuracy_multiplier's bands, so the
        reward modal can show a plain-language tier chip ("Excellent") next
        to the bonus it produced, instead of a raw percentage or multiplier.
        """
        if accuracy_percent == 100.0:
            return "PERFECT"
        if accuracy_percent >= 90.0:
            return "EXCELLENT"
        if accuracy_percent >= 75.0:
            return "GREAT"
        if accuracy_percent < 50.0:
            return "NEEDS_PRACTICE"
        return "FAIR"

    @staticmethod
    def evaluate_assignment_performance(
        db: Session,
        user_id: str,
        accuracy_percent: float,
        base_xp: int = 200,
        assignment_id: str = "N/A"
    ) -> Dict[str, Any]:
        """
        Legacy flat-base-XP engine. Superseded by evaluate_activity_performance()
        below for all live completion paths (DPS, assessments, mocks) as of the
        student-portal economy unification -- kept only because
        backend/scripts/backfill_mock_gamification.py (already run to
        completion for the round-9 backfill) references it and shouldn't be
        rewritten retroactively. Do not wire this into any new call site.
        """
        multiplier = EconomyService._accuracy_multiplier(accuracy_percent)

        final_xp = int(base_xp * multiplier)
        final_coins = int(25 * multiplier) if accuracy_percent >= 50.0 else 0

        # RNG Drop chance for an Alpha Pack (Base 10% * Multiplier)
        dropped_pack = roll_loot_drop(base_chance_percent=10.0, multiplier=multiplier)
        pack_type = None
        if dropped_pack:
            # If accuracy is perfect, drop an Elite Chest instead
            pack_type = "ELITE_CHEST" if accuracy_percent == 100.0 else "ALPHA_PACK"

        # Update Ledger
        econ, ranked_up = EconomyService.award_xp_and_coins(
            db, user_id, final_xp, final_coins,
            source_action="ASSIGNMENT_COMPLETION", reference_id=assignment_id
        )

        return {
            "awarded_xp": final_xp,
            "awarded_coins": final_coins,
            "new_rank": econ.current_rank_tier,
            "ranked_up": ranked_up,
            "dropped_pack": pack_type
        }

    # ---------------------------------------------------------
    # UNIFIED ACTIVITY ECONOMY (DPS / ASSESSMENT / MOCK)
    # ---------------------------------------------------------
    # One formula for every activity type a student can complete, so XP and
    # coins are fair and consistent regardless of which module or level an
    # activity belongs to, and regardless of how long any individual DPS
    # sheet, assessment, or mock exam happens to be configured for.
    #
    # Reward has two layers, both driven by real performance data:
    #   1. Base pay is proportional to the activity's own admin-configured
    #      allotted duration_seconds (never the student's actual time taken).
    #      This means the size of the reward reflects the size of the
    #      activity -- a 30-minute mock always pays a bigger base than a
    #      20-minute DPS sheet -- and a slower (but still accurate) student
    #      is never punished for the sheet being long.
    #   2. On top of that base, TWO multipliers stack: an accuracy multiplier
    #      (see _accuracy_multiplier, unchanged) and a speed multiplier (see
    #      _speed_bonus, new as of 2026-08-26) based on how much of the
    #      allotted time the student actually used. This is what makes two
    #      students who both score 90% on the same 20-minute sheet earn
    #      different rewards if one finished in 10 minutes and the other used
    #      the full 20 -- speed now matters, on top of accuracy, exactly as
    #      requested. The speed bonus is deliberately the smaller of the two
    #      multipliers (a "nudge", not a second accuracy-sized swing), and it
    #      never goes negative -- a student who uses the full allotted time,
    #      or whose timing data is missing/invalid, simply gets no bonus,
    #      never a penalty.
    #
    # Every number returned to the frontend under "reward_breakdown" is
    # expressed as three additions (base, then an accuracy bonus, then a
    # speed bonus) that sum to EXACTLY the awarded total -- never as a
    # multiplier -- so the reward modal can show a parent or student "why" in
    # plain addition instead of math they'd have to be a developer to follow.
    # The speed bonus figure is deliberately computed as a REMAINDER (total
    # minus the other two rounded pieces) rather than independently rounded,
    # so the three displayed numbers always sum to the displayed total with
    # no possibility of an off-by-one mismatch.
    #
    # Because every module/level can configure its own duration per DPS,
    # assessment, and mock, this formula never needs manual re-tuning as new
    # content is added -- it reads directly from each attempt's own stored
    # duration_seconds every time. (DPS sheets are now a flat 1200 seconds --
    # 20 minutes -- across every module/level/lesson as of the 2026-08-26
    # timer standardization, so their base pay is effectively a constant; the
    # formula doesn't special-case this, it just falls out of every DPS
    # attempt sharing the same duration_seconds.)
    GAMIFICATION_XP_RATE_PER_MINUTE = 5.0    # weight-1.0 (DPS) baseline: a flat 20-min DPS sheet = 100 base XP
    # 2026-12-09: coins no longer come from minutes; see coin_rules.py. Kept
    # for anything that still reads it (the July-October rate).
    GAMIFICATION_COIN_RATE_PER_MINUTE = 2.0
    ACTIVITY_WEIGHTS = {
        "DPS": 1.0,          # routine, frequent, lowest stakes
        "ASSESSMENT": 1.3,   # gates level progression
        "MOCK": 1.5,         # competitive, leaderboard-visible, highest stakes
    }
    MIN_DURATION_MINUTES = 1.0
    MAX_DURATION_MINUTES = 180.0  # guards against a misconfigured (0, negative, or absurd) duration ever producing a buggy payout

    # Speed bonus bands, keyed off how much of the allotted time the student
    # actually used (time_taken_seconds / duration_seconds). Deliberately
    # "subtle" per product decision -- these are nudges on top of the
    # accuracy multiplier, never a second accuracy-sized swing, and never a
    # penalty for using the full time. Ordered fastest-first; the first band
    # whose ratio ceiling isn't exceeded wins.
    SPEED_TIERS = [
        {"tier": "LIGHTNING", "max_ratio": 0.50, "bonus": 0.15},
        {"tier": "FAST", "max_ratio": 0.75, "bonus": 0.08},
    ]
    SPEED_TIER_STEADY = "STEADY"  # slower than the last band above, or missing/invalid timing data

    # DPS punctuality bonus (Shailesh, 2026-09-02): DPS sheets can now be
    # scheduled across a whole week, so a student could leave every sheet
    # for the last day and defeat the point of spreading practice out. This
    # bonus rewards finishing a sheet on the exact calendar day it unlocked
    # (IST) -- DPS only, since scheduling is a DPS-only concept; assessments
    # and mocks never pass ON_TIME here. It stacks with the speed bonus
    # (both are fractions of the same accuracy-scaled base) rather than
    # replacing it, and -- critically -- it is proportional to the same
    # accuracy-scaled base as every other bonus, so a low-accuracy on-time
    # completion earns a small punctuality bonus and a high-accuracy on-time
    # completion earns a large one. On-time completion is the gate; accuracy
    # decides the size, exactly like every other bonus in this formula.
    DPS_PUNCTUALITY_BONUS_FRACTION = 0.20
    # Recognized values for the punctuality_status argument to
    # evaluate_activity_performance(). NOT_SCHEDULED covers both non-DPS
    # activities and one-off (non-scheduled) DPS assignments -- there's no
    # unlock day to be on time against, so it never earns or loses anything.
    PUNCTUALITY_STATUS_ON_TIME = "ON_TIME"
    PUNCTUALITY_STATUS_LATE = "LATE"
    PUNCTUALITY_STATUS_NOT_SCHEDULED = "NOT_SCHEDULED"

    @staticmethod
    def _speed_bonus(time_taken_seconds: int | float | None, duration_seconds: int | float | None) -> Tuple[str, float]:
        """Returns (tier_label, bonus_fraction), e.g. ("FAST", 0.08).

        Missing or invalid timing data (None, zero/negative allotted
        duration) always resolves to STEADY / 0.0 -- never guesses, and
        never turns into a penalty.
        """
        if not time_taken_seconds or not duration_seconds or duration_seconds <= 0:
            return EconomyService.SPEED_TIER_STEADY, 0.0
        ratio = max(0.0, float(time_taken_seconds)) / float(duration_seconds)
        for band in EconomyService.SPEED_TIERS:
            if ratio <= band["max_ratio"]:
                return band["tier"], band["bonus"]
        return EconomyService.SPEED_TIER_STEADY, 0.0

    @staticmethod
    def compute_activity_reward(
        accuracy_percent: float,
        activity_type: str,
        duration_seconds: int | float | None,
        time_taken_seconds: int | float | None = None,
        punctuality_status: str = "NOT_SCHEDULED",
        coin_rules: Dict[str, Any] | None = None,
        earlier_coins: int = 0,
        passed_before: bool = False,
    ) -> Dict[str, Any]:
        """Pure computation half of the XP/coin formula -- no DB access, no
        writes, safe to call as many times as needed for the same inputs.

        2026-12-09 (coins by progress): coins no longer follow XP. XP is
        worked out exactly as before (ranks and leaderboards don't move);
        coins come from coin_rules (app/services/coin_rules.py; the defaults
        when coin_rules is None): a practice sheet pays 10 with accuracy,
        on-time and (only at 95%+) speed bonuses, less `earlier_coins` (what
        the student's best earlier attempt at the same sheet is worth), and a
        mock or an assessment pays a flat amount unless `passed_before`.

        Extracted out of evaluate_activity_performance() on 2026-09-04 so
        this exact math has exactly one implementation, callable from
        backend/scripts/backfill_dps_attempt_regrade.py to work out what a
        historical DPS attempt's XP/coins award SHOULD have been under its
        corrected (post-race-fix) accuracy, without re-running
        evaluate_activity_performance() itself -- which calls
        award_xp_and_coins() unconditionally and would double-award a
        student who was already paid once for that same attempt at its
        original (wrong) accuracy. The backfill instead diffs this
        function's output against the original award (read back from
        EconomyTransaction's immutable ledger by reference_id) and tops up
        only the difference through award_xp_and_coins() itself -- so the
        real ledger-writing function is still the only thing that ever
        touches a wallet, this just lets its math be reused read-only.

        Returns the same awarded_xp/awarded_coins/reward_breakdown/
        dropped_pack/pack_type shape evaluate_activity_performance() builds,
        minus the two fields (new_rank, ranked_up) that only exist after
        award_xp_and_coins() has actually run.
        """
        weight = EconomyService.ACTIVITY_WEIGHTS.get(activity_type, 1.0)
        raw_minutes = float(duration_seconds or 0) / 60.0
        duration_minutes = max(
            EconomyService.MIN_DURATION_MINUTES,
            min(raw_minutes, EconomyService.MAX_DURATION_MINUTES),
        )

        accuracy_multiplier = EconomyService._accuracy_multiplier(accuracy_percent)
        accuracy_tier = EconomyService._accuracy_tier_label(accuracy_percent)
        speed_tier, speed_bonus_fraction = EconomyService._speed_bonus(time_taken_seconds, duration_seconds)
        punctuality_bonus_fraction = (
            EconomyService.DPS_PUNCTUALITY_BONUS_FRACTION
            if activity_type == "DPS" and punctuality_status == EconomyService.PUNCTUALITY_STATUS_ON_TIME
            else 0.0
        )
        total_bonus_fraction = speed_bonus_fraction + punctuality_bonus_fraction

        base_xp = EconomyService.GAMIFICATION_XP_RATE_PER_MINUTE * duration_minutes * weight

        xp_after_accuracy = base_xp * accuracy_multiplier
        xp_after_speed = xp_after_accuracy * (1.0 + speed_bonus_fraction)
        final_xp = max(0, round(xp_after_accuracy * (1.0 + total_bonus_fraction)))

        # Coins (2026-12-09): their own rules, see the docstring above.
        from app.services import coin_rules as _coin_rules

        rules = coin_rules or _coin_rules.DEFAULTS
        if activity_type == "DPS":
            coin_parts = _coin_rules.SheetCoins(
                accuracy_percent,
                OnTime=punctuality_status == EconomyService.PUNCTUALITY_STATUS_ON_TIME,
                TimeTakenSeconds=time_taken_seconds,
                DurationSeconds=duration_seconds,
                R=rules,
            )
            earlier = max(0, min(int(earlier_coins or 0), coin_parts["total"]))
        else:
            flat = _coin_rules.FlatCoins(activity_type, accuracy_percent, rules)
            coin_parts = {"base": flat, "accuracyBonus": 0, "speedBonus": 0, "punctualityBonus": 0, "total": flat}
            earlier = flat if passed_before else 0
        final_coins = coin_parts["total"] - earlier

        # Addition-only breakdown for the reward modal. speedBonus and
        # punctualityBonus are each REMAINDERS (cumulative-total-so-far minus
        # the pieces already accounted for), not independently-rounded
        # figures, so base + accuracyBonus + speedBonus + punctualityBonus
        # always sums to exactly the awarded total shown above it -- see the
        # module comment for why this matters.
        xp_base_display = round(base_xp)
        xp_accuracy_bonus_display = round(xp_after_accuracy) - xp_base_display
        xp_speed_bonus_display = round(xp_after_speed) - xp_base_display - xp_accuracy_bonus_display
        xp_punctuality_bonus_display = final_xp - xp_base_display - xp_accuracy_bonus_display - xp_speed_bonus_display


        # Loot-pack drops stay mock-exclusive for now -- Collector's Vault,
        # where a dropped pack would actually be seen and opened, isn't built
        # out yet for DPS/assessment content.
        dropped_pack = None
        pack_type = None
        if activity_type == "MOCK":
            dropped_pack = roll_loot_drop(base_chance_percent=10.0, multiplier=accuracy_multiplier)
            if dropped_pack:
                pack_type = "ELITE_CHEST" if accuracy_percent == 100.0 else "ALPHA_PACK"

        return {
            "awarded_xp": final_xp,
            "awarded_coins": final_coins,
            "dropped_pack": pack_type,
            "reward_breakdown": {
                "xp": {
                    "base": xp_base_display,
                    "accuracyBonus": xp_accuracy_bonus_display,
                    "speedBonus": xp_speed_bonus_display,
                    "punctualityBonus": xp_punctuality_bonus_display,
                    "total": final_xp,
                },
                # base + accuracyBonus + speedBonus + punctualityBonus -
                # earlierCoins == total (earlierCoins: already earned on this
                # sheet by an earlier attempt, or this mock/assessment's coins
                # already paid when it was passed before)
                "coins": {
                    "base": coin_parts["base"],
                    "accuracyBonus": coin_parts["accuracyBonus"],
                    "speedBonus": coin_parts["speedBonus"],
                    "punctualityBonus": coin_parts["punctualityBonus"],
                    "earlierCoins": earlier,
                    "total": final_coins,
                },
                "accuracyTier": accuracy_tier,
                "accuracyPercent": round(accuracy_percent, 1),
                "speedTier": speed_tier,
                # DPS-only (see DPS_PUNCTUALITY_BONUS_FRACTION above). Always
                # "NOT_SCHEDULED" for assessments/mocks and for one-off,
                # non-scheduled DPS assignments -- only "ON_TIME" pays a bonus.
                "punctualityStatus": punctuality_status,
                "timeTakenSeconds": int(time_taken_seconds) if time_taken_seconds else None,
                "allottedSeconds": int(duration_seconds) if duration_seconds else None,
                "activityType": activity_type,
            },
        }

    @staticmethod
    def evaluate_activity_performance(
        db: Session,
        user_id: str,
        accuracy_percent: float,
        activity_type: str,
        duration_seconds: int | float | None,
        time_taken_seconds: int | float | None = None,
        reference_id: str = "N/A",
        punctuality_status: str = "NOT_SCHEDULED",
        earlier_coins: int = 0,
        passed_before: bool = False,
    ) -> Dict[str, Any]:
        """
        The single XP/coin formula for DPS sheets, assessments, and mock
        exams alike. See the module-level comment above for the two-layer
        (allotted-duration base, then accuracy + speed multipliers) design.

        Thin wrapper (2026-09-04) around compute_activity_reward() -- the
        math itself lives there now, pulled out so it can be reused
        read-only by the DPS regrade backfill script. This function is still
        the only thing production code should call for a live completion:
        it's the one that actually awards the computed amount via
        award_xp_and_coins(), same as always.
        """
        from app.services.coin_rules import Rules as _CoinRules

        reward = EconomyService.compute_activity_reward(
            accuracy_percent=accuracy_percent,
            activity_type=activity_type,
            duration_seconds=duration_seconds,
            time_taken_seconds=time_taken_seconds,
            punctuality_status=punctuality_status,
            coin_rules=_CoinRules(db),
            earlier_coins=earlier_coins,
            passed_before=passed_before,
        )
        econ, ranked_up = EconomyService.award_xp_and_coins(
            db, user_id, reward["awarded_xp"], reward["awarded_coins"],
            source_action=f"{activity_type}_COMPLETION", reference_id=reference_id,
        )
        return {
            **reward,
            "new_rank": econ.current_rank_tier,
            "ranked_up": ranked_up,
        }
