'use client';

import React from 'react';
import { createPortal } from 'react-dom';
import { motion } from 'framer-motion';
import { X, Check, Sparkles, Coins, ArrowRight, BookCheck } from 'lucide-react';

// Mirrors EconomyService.evaluate_activity_performance()'s "reward_breakdown"
// dict (backend/app/services/economy_service.py) -- every number here is an
// ADDITION (base + accuracyBonus + speedBonus + punctualityBonus = total),
// never a multiplier, so this modal can show a student or parent "why" in
// plain arithmetic. See that function's module-level comment for the full
// design and why speedBonus/punctualityBonus are each a remainder rather
// than an independently-rounded figure (the four lines always sum to
// exactly `total`).
export interface RewardBreakdownLine {
  base: number;
  accuracyBonus: number;
  speedBonus: number;
  // DPS-only (see punctualityStatus below) -- always 0 for ASSESSMENT/MOCK
  // and for a DPS sheet with no schedule to be "on time" against.
  punctualityBonus: number;
  // 2026-12-09 (coins by progress), coins only: what an earlier attempt at
  // the same sheet already earned (or this mock/assessment's coins, already
  // paid when it was passed before). Subtracted: base + bonuses - earlier = total.
  earlierCoins?: number;
  total: number;
}

/** 2026-12-09: a milestone this activity completed, paid on top. */
export interface RewardCoinMilestone {
  kind: string;
  coins: number;
  label: string;
}

/** 2026-12-09: where the student is on mastering this sheet's lesson. */
export interface RewardLessonProgress {
  number: number | null;
  level: string | null;
  mastered: number;
  total: number;
  coins: number;
  minPercent: number;
}

export type RewardAccuracyTier = 'PERFECT' | 'EXCELLENT' | 'GREAT' | 'FAIR' | 'NEEDS_PRACTICE';
export type RewardSpeedTier = 'LIGHTNING' | 'FAST' | 'STEADY';
export type RewardActivityType = 'DPS' | 'ASSESSMENT' | 'MOCK';
// ON_TIME = completed the same IST calendar day the sheet unlocked (earns
// punctualityBonus above). LATE = completed a later day. NOT_SCHEDULED =
// not a scheduled DPS sheet at all (a one-off assignment, a reattempt, or
// this isn't a DPS activity) -- the punctuality row is hidden entirely in
// that case, since "on time" isn't a meaningful question for it.
export type RewardPunctualityStatus = 'ON_TIME' | 'LATE' | 'NOT_SCHEDULED';

export interface RewardBreakdown {
  xp: RewardBreakdownLine;
  coins: RewardBreakdownLine;
  accuracyTier: RewardAccuracyTier;
  accuracyPercent: number;
  speedTier: RewardSpeedTier;
  punctualityStatus: RewardPunctualityStatus;
  timeTakenSeconds: number | null;
  allottedSeconds: number | null;
  activityType: RewardActivityType;
  coinMilestones?: RewardCoinMilestone[];
  lessonProgress?: RewardLessonProgress | null;
}

export interface RewardEarnedModalProps {
  breakdown: RewardBreakdown;
  onContinue: () => void;
}

const ACCURACY_TIER_LABEL: Record<string, string> = {
  PERFECT: 'Perfect',
  EXCELLENT: 'Excellent',
  GREAT: 'Great',
  FAIR: 'Fair',
  NEEDS_PRACTICE: 'Needs Practice',
};

const SPEED_TIER_LABEL: Record<string, string> = {
  LIGHTNING: 'Lightning',
  FAST: 'Fast',
  STEADY: 'Steady',
};

// "Practice Sheet" (not "DPS") on purpose -- the eyebrow is student-facing
// copy, and DPS is an internal/admin name for the practice sheet activity
// type everywhere else on the platform.
const ACTIVITY_EYEBROW: Record<RewardActivityType, string> = {
  DPS: 'Practice Sheet',
  ASSESSMENT: 'Assessment',
  MOCK: 'Mock Exam',
};

const ACTIVITY_BASE_LABEL: Record<RewardActivityType, string> = {
  DPS: 'Base For This Sheet',
  ASSESSMENT: 'Base For This Assessment',
  MOCK: 'Base For This Mock Exam',
};

const EARLIER_LABEL: Record<RewardActivityType, string> = {
  DPS: 'Already Earned On This Sheet',
  ASSESSMENT: 'Already Earned For This Assessment',
  MOCK: 'Already Earned For This Mock Exam',
};

function toWholeMinutes(seconds: number | null): number {
  if (!seconds || seconds <= 0) return 0;
  return Math.round(seconds / 60);
}

/**
 * The reward-earned modal shown right after an activity's completion
 * celebration (confetti) and before any badge reveals / rank-up cinematic --
 * see docs/project-memory for the full DPS/Assessment/Mock celebration
 * sequencing. Purely presentational: the parent owns when this mounts
 * (conditionally rendered, matching EpicCelebration / BadgeInspectionModal's
 * own convention) and what happens on Continue.
 */
export function RewardEarnedModal({ breakdown, onContinue }: RewardEarnedModalProps) {
  const [mounted, setMounted] = React.useState(false);
  React.useEffect(() => setMounted(true), []);

  const { xp, coins, accuracyTier, accuracyPercent, speedTier, punctualityStatus, timeTakenSeconds, allottedSeconds, activityType } = breakdown;

  const accuracyLabel = ACCURACY_TIER_LABEL[accuracyTier] ?? accuracyTier;
  const speedLabel = SPEED_TIER_LABEL[speedTier] ?? speedTier;
  // Hidden entirely for ASSESSMENT/MOCK and for a DPS sheet with no
  // schedule to be on time against -- shown (as a hit or a miss) only when
  // punctuality was actually a live question for this attempt.
  const showPunctualityRow = activityType === 'DPS' && punctualityStatus !== 'NOT_SCHEDULED';
  const isPunctualityHit = punctualityStatus === 'ON_TIME';
  const eyebrow = ACTIVITY_EYEBROW[activityType] ?? 'Activity';
  const baseLabel = ACTIVITY_BASE_LABEL[activityType] ?? 'Base For This Activity';

  // STEADY never gets a "X of Y min" qualifier -- it's the "no bonus, no
  // penalty" tier and can also mean timing data was missing entirely, so a
  // fabricated-looking time range would be misleading rather than helpful.
  // 2026-12-09 (coins by progress): an earlier attempt's coins, milestones
  // reached with this one, and the lesson it belongs to
  const earlier = coins.earlierCoins ?? 0;
  const milestones = breakdown.coinMilestones ?? [];
  const milestoneCoins = milestones.reduce((Sum, Each) => Sum + Each.coins, 0);
  const coinsTotal = coins.total + milestoneCoins;
  const lesson = breakdown.lessonProgress ?? null;
  const lessonJustMastered = milestones.some((Each) => Each.kind === 'LESSON_MASTERED');
  const showLessonHint = activityType === 'DPS' && !!lesson && lesson.total > 0 && !lessonJustMastered && lesson.mastered < lesson.total;

  const takenMin = toWholeMinutes(timeTakenSeconds);
  const allottedMin = toWholeMinutes(allottedSeconds);
  const showSpeedTime = speedTier !== 'STEADY' && !!timeTakenSeconds && !!allottedSeconds;

  if (!mounted) return null;

  return createPortal(
    <motion.div
      className="fixed inset-0 z-[9999] flex items-center justify-center p-4"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.25 }}
    >
      {/* ambient cinematic backdrop -- deliberately a fixed dark world (not
          theme-adaptive), matching EpicCelebration / RankCinematicOverlay's
          full-screen celebration overlays elsewhere on the platform */}
      <div
        className="absolute inset-0"
        style={{
          background:
            'radial-gradient(circle at 4% 0%, rgba(6,182,212,0.20), transparent 26%), ' +
            'radial-gradient(circle at 96% 12%, rgba(124,58,237,0.17), transparent 28%), ' +
            'radial-gradient(circle at 60% 110%, rgba(37,99,235,0.15), transparent 26%), ' +
            'linear-gradient(135deg, #040915 0%, #081224 46%, #090f1d 100%)',
        }}
      />
      <div className="absolute inset-0 bg-slate-950/60 backdrop-blur-[7px]" />

      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        <span className="absolute top-24 left-44 h-1.5 w-1.5 rounded-full bg-cyan-300/60 shadow-[0_0_12px_3px_rgba(103,232,249,0.5)]" />
        <span className="absolute top-40 right-56 h-1 w-1 rounded-full bg-violet-300/60 shadow-[0_0_10px_3px_rgba(196,181,253,0.5)]" />
        <span className="absolute bottom-32 left-36 h-1.5 w-1.5 rounded-full bg-amber-400/50 shadow-[0_0_12px_3px_rgba(251,191,36,0.45)]" />
        <span className="absolute bottom-20 right-24 h-1.5 w-1.5 rounded-full bg-indigo-400/50 shadow-[0_0_12px_3px_rgba(129,140,248,0.45)]" />
      </div>

      <motion.div
        initial={{ opacity: 0, scale: 0.94, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.35, ease: 'easeOut' }}
        // 2026-10 (phones): the panel can be taller than a phone screen. It used
        // to be centred with no way to scroll, so the heading and the Continue
        // button were both cut off. It now scrolls inside the screen and the
        // Continue button stays pinned to its bottom edge.
        className="se-reward-panel relative w-full max-w-[640px] max-h-[calc(100vh-2rem)] overflow-y-auto overscroll-contain rounded-[2rem] border border-indigo-500/20 p-5 pb-0 sm:p-11 sm:pb-0"
        style={{
          maxHeight: 'calc(100dvh - 2rem)',
          background: 'linear-gradient(180deg, rgba(17,24,45,0.98) 0%, rgba(9,14,28,0.99) 100%)',
          boxShadow: '0 0 0 1px rgba(99,102,241,0.06), 0 40px 120px rgba(0,0,0,0.55), 0 0 90px rgba(79,70,229,0.16)',
        }}
      >
        <button
          type="button"
          onClick={onContinue}
          aria-label="Close"
          className="absolute top-6 right-6 flex h-10 w-10 items-center justify-center rounded-full border border-slate-700/50 bg-slate-900/55 backdrop-blur-md transition-colors hover:bg-slate-800"
        >
          <X className="h-4 w-4 text-slate-400" strokeWidth={2.4} />
        </button>

        <div className="mb-5 flex items-center gap-2.5 pr-12">
          <div className="flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full border border-emerald-400/40 bg-emerald-400/10">
            <Check className="h-3 w-3 text-emerald-400" strokeWidth={3} />
          </div>
          <span className="text-[11px] font-black uppercase tracking-[0.16em] text-indigo-400">
            {eyebrow} &middot; Complete
          </span>
        </div>

        <h1 className="mb-7 pr-12 text-xl font-extrabold leading-tight text-slate-50 sm:text-[23px]">
          Nice work &mdash; here&apos;s what you earned
        </h1>

        {/* hero: XP + coins totals */}
        <div className="mb-8 grid grid-cols-[1fr_auto_1fr] items-center">
          <div className="px-2 py-1.5 text-center">
            <div className="bg-gradient-to-r from-indigo-400 via-purple-500 to-indigo-500 bg-clip-text text-5xl font-black leading-none tracking-tight tabular-nums text-transparent sm:text-6xl">
              {xp.total}
            </div>
            <div className="mt-2.5 flex items-center justify-center gap-1.5">
              <Sparkles className="h-[13px] w-[13px] text-indigo-300" />
              <span className="text-[11px] font-black uppercase tracking-[0.14em] text-indigo-300">XP Earned</span>
            </div>
          </div>

          <div className="h-16 w-px bg-slate-600/50" />

          <div className="px-2 py-1.5 text-center">
            <div className="bg-gradient-to-r from-amber-400 via-orange-400 to-orange-600 bg-clip-text text-5xl font-black leading-none tracking-tight tabular-nums text-transparent sm:text-6xl">
              {coinsTotal}
            </div>
            <div className="mt-2.5 flex items-center justify-center gap-1.5">
              <Coins className="h-[13px] w-[13px] text-orange-300" />
              <span className="text-[11px] font-black uppercase tracking-[0.14em] text-orange-300">Coins Earned</span>
            </div>
          </div>
        </div>

        {/* addition-only breakdown -- base + accuracyBonus + speedBonus
            (+ punctualityBonus when shown) always sums to total, guaranteed
            by economy_service.py's remainder-based rounding, so there's
            never an off-by-one here */}
        <div className="mb-1.5 text-[10.5px] font-black uppercase tracking-[0.14em] text-slate-500">
          How This Was Calculated
        </div>

        <div className="flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 py-3.5">
            <span className="text-[14.5px] font-semibold text-slate-300">{baseLabel}</span>
            <span className="ml-auto whitespace-nowrap text-[14.5px] font-extrabold tabular-nums text-slate-200">
              {xp.base} XP &middot; {coins.base} Coins
            </span>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 border-t border-dashed border-slate-700/70 py-3.5">
            <span className="flex items-center gap-2.5">
              <span className="text-[14.5px] font-semibold text-slate-300">Accuracy Bonus</span>
              <span className="rounded-full border border-amber-400/30 bg-amber-400/10 whitespace-nowrap px-2.5 py-[3px] text-[10.5px] font-extrabold uppercase tracking-[0.04em] text-amber-300">
                {accuracyLabel} &middot; {Math.round(accuracyPercent)}%
              </span>
            </span>
            <span className="ml-auto whitespace-nowrap text-[14.5px] font-extrabold tabular-nums text-slate-200">
              + {xp.accuracyBonus} XP &middot; + {coins.accuracyBonus} Coins
            </span>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 border-t border-dashed border-slate-700/70 py-3.5">
            <span className="flex items-center gap-2.5">
              <span className="text-[14.5px] font-semibold text-slate-300">Speed Bonus</span>
              <span className="rounded-full border border-cyan-300/30 bg-cyan-300/10 whitespace-nowrap px-2.5 py-[3px] text-[10.5px] font-extrabold uppercase tracking-[0.04em] text-cyan-300">
                {speedLabel}
                {showSpeedTime ? ` · ${takenMin} Of ${allottedMin} Min` : ''}
              </span>
            </span>
            <span className="ml-auto whitespace-nowrap text-[14.5px] font-extrabold tabular-nums text-slate-200">
              + {xp.speedBonus} XP &middot; + {coins.speedBonus} Coins
            </span>
          </div>

          {showPunctualityRow ? (
            <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 border-t border-dashed border-slate-700/70 py-3.5">
              <span className="flex items-center gap-2.5">
                <span className="text-[14.5px] font-semibold text-slate-300">Punctuality Bonus</span>
                <span
                  className={`rounded-full border whitespace-nowrap px-2.5 py-[3px] text-[10.5px] font-extrabold uppercase tracking-[0.04em] ${
                    isPunctualityHit
                      ? 'border-emerald-400/30 bg-emerald-400/10 text-emerald-300'
                      : 'border-slate-500/30 bg-slate-500/10 text-slate-400'
                  }`}
                >
                  {isPunctualityHit ? 'On Time' : 'Missed'}
                </span>
              </span>
              <span className="ml-auto whitespace-nowrap text-[14.5px] font-extrabold tabular-nums text-slate-200">
                + {xp.punctualityBonus} XP &middot; + {coins.punctualityBonus} Coins
              </span>
            </div>
          ) : null}

          {earlier > 0 ? (
            <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 border-t border-dashed border-slate-700/70 py-3.5">
              <span className="text-[14.5px] font-semibold text-slate-300">{EARLIER_LABEL[activityType] ?? 'Already Earned'}</span>
              <span className="ml-auto whitespace-nowrap text-[14.5px] font-extrabold tabular-nums text-slate-200">
                &minus; {earlier} Coins
              </span>
            </div>
          ) : null}

          {milestones.map((Milestone) => (
            <div key={`${Milestone.kind}-${Milestone.label}`} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 border-t border-dashed border-slate-700/70 py-3.5">
              <span className="flex items-center gap-2.5">
                <BookCheck className="h-4 w-4 shrink-0 text-amber-300" />
                <span className="text-[14.5px] font-semibold text-slate-100">{Milestone.label}</span>
              </span>
              <span className="ml-auto whitespace-nowrap text-[14.5px] font-extrabold tabular-nums text-amber-300">
                + {Milestone.coins} Coins
              </span>
            </div>
          ))}

          <div className="mt-1.5 flex items-center justify-between border-t-2 border-slate-500/45 pb-1 pt-5">
            <span className="text-base font-black text-slate-50">Total</span>
            <span className="text-[19px] font-black tabular-nums">
              <span className="text-indigo-300">{xp.total} XP</span>
              <span className="mx-1 font-bold text-slate-600">&middot;</span>
              <span className="text-orange-300">{coinsTotal} Coins</span>
            </span>
          </div>
        </div>

        {showLessonHint && lesson ? (
          <div className="mt-5 flex items-center gap-3 rounded-2xl border border-amber-400/25 bg-amber-400/[0.07] px-4 py-3.5">
            <BookCheck className="h-5 w-5 shrink-0 text-amber-300" />
            <p className="text-[13.5px] font-semibold leading-snug text-slate-200">
              {lesson.level ? `${lesson.level} · ` : ''}Lesson {lesson.number}: <span className="tabular-nums text-amber-200">{lesson.mastered} of {lesson.total}</span> sheets at {lesson.minPercent}% or more.
              {' '}Get {lesson.total - lesson.mastered === 1 ? 'the last one' : `the other ${lesson.total - lesson.mastered}`} there to master it for <span className="text-amber-200">+{lesson.coins} coins</span>.
            </p>
          </div>
        ) : null}

        <p className="mb-2 mt-5 text-[12.5px] leading-relaxed text-slate-500">
          Accuracy is the bigger reward. Speed adds a little XP, and adds coins only with a top score; taking your time is
          never a penalty. The big coins come from mastering lessons, steady weeks and passing levels.
          {showPunctualityRow
            ? isPunctualityHit
              ? ' Finishing this sheet the same day it unlocked also earned you the punctuality bonus.'
              : ' This sheet unlocked on an earlier day — finish next week\'s sheets the day they unlock to earn the punctuality bonus.'
            : ''}
        </p>

        <div className="sticky bottom-0 z-10 -mx-5 px-5 pb-5 pt-4 sm:-mx-11 sm:px-11 sm:pb-10" style={{ background: 'linear-gradient(180deg, rgba(9,14,28,0) 0%, rgba(9,14,28,0.98) 34%)' }}>
        <button
          type="button"
          onClick={onContinue}
          className="flex h-[54px] w-full items-center justify-center gap-2.5 rounded-2xl bg-gradient-to-r from-indigo-600 to-violet-600 text-[14.5px] font-black uppercase tracking-[0.04em] text-slate-50 shadow-[0_14px_34px_rgba(79,70,229,0.38),inset_0_1px_0_rgba(255,255,255,0.16)] transition-transform hover:scale-[1.01] active:scale-[0.99]"
        >
          Continue
          <ArrowRight className="h-4 w-4" strokeWidth={2.4} />
        </button>
        </div>
      </motion.div>
    </motion.div>,
    document.body
  );
}
