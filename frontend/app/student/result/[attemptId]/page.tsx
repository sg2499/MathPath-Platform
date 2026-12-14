"use client";

import { ResultReviewTabs, ToPracticeReviewQuestions } from "@/components/common/ResultReviewTabs";
import { AppShell } from "@/components/common/AppShell";
import { BackButton } from "@/components/student/BackButton";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { ResultSummary } from "@/components/student/ResultSummary";
import { BrainSmartCard } from "@/components/brainSmart/BrainSmartCard";
import { RewardEarnedModal, type RewardBreakdown } from "@/components/gamification/RewardEarnedModal";
import { getBadgeVisualConfig } from "@/lib/gamification/badgeVisuals";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { apiErrorMessage } from "@/lib/api";
import { getAttemptResult } from "@/lib/api/student";
import { getBrainSmartCardAfterAttempt } from "@/lib/api/brainSmart";
import { useQuery } from "@tanstack/react-query";
import { AnimatePresence } from "framer-motion";
import { CheckCircle2 } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";

// 2026-10-11 (performance): the 3D / celebration scenes load only when shown.
const EpicCelebration = dynamic(() => import("@/components/gamification/EpicCelebration").then((Module) => Module.EpicCelebration), { ssr: false });
const BadgeInspectionModal = dynamic(() => import("@/components/gamification/BadgeInspectionModal").then((Module) => Module.BadgeInspectionModal), { ssr: false });
const RankCinematicOverlay = dynamic(() => import("@/components/gamification/RankCinematicOverlay").then((Module) => Module.RankCinematicOverlay), { ssr: false });

// Rarity order used purely to sequence the post-submission badge reveal --
// legendary badges are always shown last so the moment escalates rather than
// peaking early. Mirrors BADGE_REVEAL_TIER_ORDER in the mock-result page
// exactly (2026-09-03 DPS celebration parity fix).
const BADGE_REVEAL_TIER_ORDER: Record<string, number> = {
  BASE: 0,
  SUPER: 1,
  LEGENDARY: 2,
};

export default function ResultPage() {
  const ready = useProtectedPage(["STUDENT"]);
  const params = useParams<{ attemptId: string }>();
  const router = useRouter();
  const query = useQuery({
    queryKey: ["result", params.attemptId],
    queryFn: () => getAttemptResult(params.attemptId),
    enabled: ready,
  });

  // Full celebration sequence (2026-09-03 DPS celebration parity fix):
  // EpicCelebration (confetti, if accuracy >= 80) -> RewardEarnedModal
  // (XP/coins) -> BadgeInspectionModal (one per unlocked badge) ->
  // RankCinematicOverlay (rank-up, if this attempt actually changed the
  // student's tier). This is the exact same four-step sequence the Mock
  // result page runs, using the exact same one-time sessionStorage handoff
  // pattern (stashed by the DPS attempt page right before navigating here)
  // -- see mock-result/[attemptId]/page.tsx for the reference
  // implementation this mirrors. Before this, DPS only ever ran the reward
  // modal, shown immediately with no sequencing in front of it.
  const [showCelebration, setShowCelebration] = useState(false);
  const [allowSkip, setAllowSkip] = useState(false);
  const hasExploded = useRef(false);

  const [unlockedBadges, setUnlockedBadges] = useState<any[]>([]);
  const [badgesLoaded, setBadgesLoaded] = useState(false);
  const [badgeRevealIndex, setBadgeRevealIndex] = useState<number | null>(null);
  const badgesConsumed = useRef(false);

  const [rankUpTier, setRankUpTier] = useState<string | null>(null);
  const [showRankUp, setShowRankUp] = useState(false);

  const [rewardBreakdown, setRewardBreakdown] = useState<RewardBreakdown | null>(null);
  const [showRewardModal, setShowRewardModal] = useState(false);

  // 2026-12-14 (Shailesh): every DPS sheet comes with its Brain Smart
  // activity. Right after a submission, once the XP and coins (and any
  // badges or rank-up) have been shown, this sheet's activity opens; the
  // student starts it from there. It never blocks the next DPS.
  const [justSubmitted, setJustSubmitted] = useState(false);
  const [sequenceDone, setSequenceDone] = useState(false);
  const brainSmartOpened = useRef(false);

  // One-time sessionStorage handoff read: badges, rank-up, and reward
  // breakdown all consumed-and-cleared here together, same as the mock
  // result page's single combined effect.
  useEffect(() => {
    const attemptId = params.attemptId;
    if (!attemptId || badgesConsumed.current) return;
    badgesConsumed.current = true;
    try {
      const badgeKey = `mp_unlocked_badges_${attemptId}`;
      const badgeRaw = sessionStorage.getItem(badgeKey);
      if (badgeRaw) {
        sessionStorage.removeItem(badgeKey);
        const parsed = JSON.parse(badgeRaw);
        if (Array.isArray(parsed) && parsed.length > 0) {
          const sorted = [...parsed].sort(
            (a, b) => (BADGE_REVEAL_TIER_ORDER[a?.tier] ?? 0) - (BADGE_REVEAL_TIER_ORDER[b?.tier] ?? 0),
          );
          setUnlockedBadges(sorted);
        }
      }
      const rankKey = `mp_rank_up_${attemptId}`;
      const rankRaw = sessionStorage.getItem(rankKey);
      if (rankRaw) {
        sessionStorage.removeItem(rankKey);
        setRankUpTier(rankRaw);
      }
      const afterKey = `mp_bs_after_${attemptId}`;
      if (sessionStorage.getItem(afterKey)) {
        sessionStorage.removeItem(afterKey);
        setJustSubmitted(true);
      }
      const rewardKey = `mp_reward_breakdown_${attemptId}`;
      const rewardRaw = sessionStorage.getItem(rewardKey);
      if (rewardRaw) {
        sessionStorage.removeItem(rewardKey);
        setRewardBreakdown(JSON.parse(rewardRaw));
      }
    } catch (e) {
      console.error("Failed to read celebration handoff from sessionStorage", e);
    } finally {
      setBadgesLoaded(true);
    }
  }, [params.attemptId]);

  // Sequencing: EpicCelebration (if accuracy >= 80) plays first; the reward
  // modal starts either right after it completes, or immediately if there
  // was no celebration to play. Waits on both the result query and the
  // handoff read so the two async sources never race each other. Mirrors
  // the mock-result page's sequencing effect exactly.
  useEffect(() => {
    if (query.data && badgesLoaded && !hasExploded.current) {
      hasExploded.current = true;
      const accuracy = query.data.summary?.accuracyPercentage || 0;
      if (accuracy >= 80) {
        try {
          const viewed = JSON.parse(localStorage.getItem("viewed_celebrations") || "[]");
          if (viewed.includes(params.attemptId)) {
            setAllowSkip(true);
          }
        } catch (e) {
          console.error("Failed to parse viewed_celebrations from localStorage", e);
        }
        setShowCelebration(true);
      } else if (rewardBreakdown) {
        setShowRewardModal(true);
      } else if (unlockedBadges.length > 0) {
        setBadgeRevealIndex(0);
      } else if (rankUpTier) {
        setShowRankUp(true);
      } else {
        setSequenceDone(true);
      }
    }
  }, [query.data, badgesLoaded, unlockedBadges, rankUpTier, params.attemptId, rewardBreakdown]);

  // The sequence is over: open this sheet's Brain Smart activity when it is
  // ready to play (or to start again after an interruption).
  useEffect(() => {
    if (!sequenceDone || !justSubmitted || brainSmartOpened.current || !params.attemptId) return;
    brainSmartOpened.current = true;
    getBrainSmartCardAfterAttempt(String(params.attemptId)).then(
      (Card) => {
        const Playable = Card?.available && Card.assignmentId && ["READY", "INTERRUPTED", "IN_PROGRESS"].includes(String(Card.status));
        if (Playable) router.push(`/student/brain-smart/${Card.assignmentId}?after=${encodeURIComponent(String(params.attemptId))}`);
      },
      () => undefined,
    );
  }, [sequenceDone, justSubmitted, params.attemptId, router]);

  const handleCelebrationComplete = () => {
    setShowCelebration(false);
    try {
      const viewed = JSON.parse(localStorage.getItem("viewed_celebrations") || "[]");
      if (!viewed.includes(params.attemptId)) {
        localStorage.setItem("viewed_celebrations", JSON.stringify([...viewed, params.attemptId]));
      }
    } catch (e) {
      console.error("Failed to save viewed_celebrations to localStorage", e);
    }
    if (rewardBreakdown) {
      setShowRewardModal(true);
    } else if (unlockedBadges.length > 0) {
      setBadgeRevealIndex(0);
    } else if (rankUpTier) {
      setShowRankUp(true);
    } else {
      setSequenceDone(true);
    }
  };

  const handleRewardModalContinue = () => {
    setShowRewardModal(false);
    if (unlockedBadges.length > 0) {
      setBadgeRevealIndex(0);
    } else if (rankUpTier) {
      setShowRankUp(true);
    } else {
      setSequenceDone(true);
    }
  };

  const handleBadgeRevealClose = () => {
    setBadgeRevealIndex((prev) => {
      if (prev === null) return null;
      const next = prev + 1;
      if (next < unlockedBadges.length) return next;
      // Badge sequence finished -- hand off to the rank-up cinematic finale.
      if (rankUpTier) setShowRankUp(true);
      else setSequenceDone(true);
      return null;
    });
  };

  if (!ready) return null;

  return (
    <>
      <AnimatePresence>
        {showCelebration && (
          <EpicCelebration
            accuracy={query.data?.summary?.accuracyPercentage || 0}
            onComplete={handleCelebrationComplete}
            allowSkip={allowSkip}
          />
        )}
      </AnimatePresence>
      {!showCelebration && showRewardModal && rewardBreakdown && (
        <RewardEarnedModal breakdown={rewardBreakdown} onContinue={handleRewardModalContinue} />
      )}
      {!showCelebration && !showRewardModal && badgeRevealIndex !== null && unlockedBadges[badgeRevealIndex] && (
        <BadgeInspectionModal
          badge={unlockedBadges[badgeRevealIndex]}
          config={getBadgeVisualConfig(
            unlockedBadges[badgeRevealIndex].code,
            unlockedBadges[badgeRevealIndex].tier,
          )}
          onClose={handleBadgeRevealClose}
        />
      )}
      {!showCelebration && !showRewardModal && badgeRevealIndex === null && showRankUp && rankUpTier && (
        <RankCinematicOverlay tier={rankUpTier} onComplete={() => { setShowRankUp(false); setSequenceDone(true); }} />
      )}
      <AppShell title="Result Review">
      {query.isLoading ? <LoadingState label="Loading result..." /> : null}
      {query.error ? <ErrorState message={apiErrorMessage(query.error)} /> : null}

      {query.data ? (
        <div className="space-y-6">
          <BackButton href="/student/dashboard" label="Back To Dashboard" className="!mb-0" />
          <ResultSummary result={query.data} showStudentActions />

          {/* 2026-12-11: this DPS's Brain Smart round, when it has one. */}
          <BrainSmartCard AttemptId={String(query.data.attemptId)} />

          <div className="flex flex-wrap items-center gap-3 px-2 sm:px-0">
            <div className="math-badge border-emerald-200 bg-emerald-50 text-emerald-700">
              <CheckCircle2 size={14} />
              Review Ready
            </div>
          </div>

          <ResultReviewTabs Questions={ToPracticeReviewQuestions(query.data.questionReview as any)} Viewer="STUDENT" />
        </div>
      ) : null}
      </AppShell>
    </>
  );
}
