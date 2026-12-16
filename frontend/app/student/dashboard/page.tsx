"use client";

import { AppShell } from "@/components/common/AppShell";
import { CountdownPill, PosterSlideArt, PosterViewer, StudentSpotlight, useCurrentAnnouncements } from "@/components/announcements/Announcements";
import type { Announcement } from "@/lib/api/announcements";
import { StudentFeesCard } from "@/components/fees/StudentFeesCard";
import { StudentAssessmentPill, assessmentIsForToday, assessmentLink, assessmentWhenText, unfinishedAssessments } from "@/components/student/StudentAssessmentPill";
import { StudentBirthdayGreeting } from "@/components/student/BirthdayGreeting";
import { RewardGoalPill } from "@/components/rewards/RewardStore";
import { ErrorState } from "@/components/common/ErrorState";
import { StudentWallet } from "@/components/gamification/StudentWallet";
import { LoadingState } from "@/components/common/LoadingState";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { api, apiErrorMessage } from "@/lib/api";
import { getStudentAssignments, getStudentAssessments, getStudentResults, getStudentCompetitionMockAssignments, getStudentActivityRange } from "@/lib/api/student";
import { useQuery } from "@tanstack/react-query";
import { getMe } from "@/lib/api/auth";
import { getStoredUserForRole, updateStoredUser } from "@/lib/auth";
import {
  BarChart3, BookOpenCheck, GraduationCap, ShieldCheck, Trophy, Laptop, Award,
  Coins, Cpu, RadioTower, Lock, ChevronLeft, ChevronRight, CheckCircle, Target, Focus, Scan, Zap,
  FastForward, Rocket, Medal, Flag, Crown, Flame, Activity, Infinity as InfinityIcon, Clock, Sun,
  AlarmClock, TrendingUp, ArrowUpRight, ChevronsUp, Star, Sparkles, Crosshair,
  Aperture, Radar, Shield, Anchor, Mountain, Brain, Lightbulb, Library, Swords, ArrowRight, Info, X,
  Calendar, Loader2
} from "lucide-react";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";
import React, { useRef, useState, useEffect, useMemo } from "react";
import { createPortal } from "react-dom";
import { motion, useMotionValue, useSpring, useTransform, useMotionTemplate, AnimatePresence } from "framer-motion";
import type { MotivationQuote } from "./quotes";

const IconMap: Record<string, any> = {
  Target, Focus, Scan, Zap, FastForward, Rocket, Medal, Flag, Crown, Flame,
  Activity, Infinity: InfinityIcon, Clock, Sun, AlarmClock, TrendingUp, ArrowUpRight, ChevronsUp,
  Trophy, Star, Sparkles, Crosshair, Aperture, Radar, Shield, Anchor, Mountain,
  Brain, Lightbulb, Library, Award
};

// Distinct bar color per grind-heatmap tier, so the tier is visible at a
// glance without needing to hover every bar. Every shade below was picked
// for its relative luminance (~0.13-0.28), the band that clears the 3:1
// minimum contrast for graphical UI elements against BOTH the light-mode
// card (bg-white/95) and the dark-mode card (bg-black/85) at once -- no
// dark: variant needed for the base color itself. The previous palette
// (amber-500->yellow-300 gradient, emerald-500, sky-500, slate-300/white-10
// rest) looked fine in dark mode but several fell to ~1.3-2.8:1 contrast in
// light mode, and the REST bar was ~1:1 (invisible) in dark mode -- bars
// were reported as "meshing into the background" on both themes.
const TIER_BAR_CLASSES: Record<string, string> = {
  "S-TIER": "bg-gradient-to-t from-yellow-700 to-amber-600 shadow-[0_0_10px_rgba(217,119,6,0.6)] dark:shadow-[0_0_14px_rgba(217,119,6,0.55)]",
  "A-TIER": "bg-emerald-600 shadow-[0_0_8px_rgba(5,150,105,0.55)] dark:shadow-[0_0_12px_rgba(5,150,105,0.5)]",
  "B-TIER": "bg-sky-600 shadow-[0_0_8px_rgba(2,132,199,0.55)] dark:shadow-[0_0_12px_rgba(2,132,199,0.5)]",
  "C-TIER": "bg-violet-600 shadow-[0_0_8px_rgba(124,58,237,0.55)] dark:shadow-[0_0_12px_rgba(124,58,237,0.5)]",
  "D-TIER": "bg-rose-600 shadow-[0_0_8px_rgba(225,29,72,0.55)] dark:shadow-[0_0_12px_rgba(225,29,72,0.5)]",
};
// slate-500 sits in the same safe-contrast band as the tier colors above,
// so REST days are now clearly visible (not just "not invisible") on both
// themes, while staying obviously muted/neutral next to the vibrant tiers.
const REST_BAR_CLASSES = "bg-slate-500 shadow-[0_0_4px_rgba(100,116,139,0.35)]";

const MONTH_NAMES = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

// Full three-letter weekday labels for the month-browse calendar header.
// Single letters (S/M/T/W/T/F/S) were ambiguous -- Sunday and Saturday both
// read as "S", Tuesday and Thursday both read as "T" -- and were styled too
// close to the bold date-number cells below them, making the header row and
// the date grid hard to tell apart at a glance. These are unambiguous and
// are styled distinctly from the date cells in the calendar JSX below.
const WEEKDAY_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

// Local-timezone YYYY-MM-DD key. Using toISOString() here would convert to
// UTC first, which silently shifts late-night activity into the wrong day
// for any student west of UTC (and early-morning activity for students
// east of it). Every "which day does this belong to" decision in the
// heatmap below must go through this one function so the day columns and
// the activity events being bucketed into them use the same definition of
// "today".
function toLocalDateKey(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

// Converts a backend ISO timestamp (timezone-aware, e.g. "...+00:00") into
// the student's local calendar-day key. Returns null for missing/invalid
// input so callers can filter it out same as before.
function toActivityDateKey(value: string | null | undefined): string | null {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  return toLocalDateKey(parsed);
}

// Re-parses one of our own "YYYY-MM-DD" date keys back into a Date. Doing
// this with `new Date("YYYY-MM-DD")` directly would be a second timezone
// trap: JS treats bare date strings (no time component) as UTC midnight,
// so `.getMonth()`/`.getFullYear()` on the result can read one calendar
// day off at a month/year boundary for students behind UTC. The
// Date(year, monthIndex, day) constructor is always local time, so this
// is the safe way to turn a date-only key back into local month/year.
function parseLocalDateKey(key: string): Date {
  const [year, month, day] = key.split("-").map(Number);
  return new Date(year, (month || 1) - 1, day || 1);
}

// Human-friendly "Sep 4" label for the month-browse calendar's hover/tap
// detail panel (see monthCalendarData below) -- reuses parseLocalDateKey so
// it inherits the same local-timezone-safe parsing as the rest of the
// calendar.
function formatCalendarDetailDate(dateKey: string): string {
  return parseLocalDateKey(dateKey).toLocaleDateString("en-IN", { day: "numeric", month: "short" }); // "14 Oct", the platform style
}

// The Grind Heatmap's per-day scoring formula (pace ratio, Flow State,
// tier, insight copy) -- extracted verbatim out of the old inline weekly
// loop (2026-09-03, Grind Heatmap month-browse feature) so the exact same
// scoring runs for a browsed calendar month as already runs for "This
// Week," with zero risk of the two ever drifting apart. dayResults is the
// same normalized event shape combinedActivityEvents below already
// produces (and the new /student/activity/range endpoint also returns):
// {timeTakenSeconds, expectedDurationSeconds, accuracyPercentage}.
function computeDayStats(dayResults: Array<{ timeTakenSeconds?: number; expectedDurationSeconds?: number | null; accuracyPercentage?: number }>) {
  const count = dayResults.length;
  const totalSeconds = dayResults.reduce((acc: number, r) => acc + (r.timeTakenSeconds || 0), 0);
  const rawTimeSpent = Math.round(totalSeconds / 60);
  const timeSpent = count > 0 ? Math.max(rawTimeSpent, 2) : 0; // minimum 2 mins credit if completed

  const avgAccuracy = count > 0
    ? Math.round(dayResults.reduce((acc: number, r) => acc + (r.accuracyPercentage || 0), 0) / count)
    : 0;

  // Pace, judged per task rather than one flat questions/minute bar: each
  // practice sheet, assessment, and mock exam has its own admin-defined
  // expected duration (expectedDurationSeconds). Pace ratio = expected time
  // ÷ actual time taken for that specific attempt, so a 60-minute mock exam
  // that used its full 60 minutes scores as "on pace" (ratio 1.0) rather
  // than being penalized against a flat speed threshold that doesn't know
  // the difference between a 5-minute drill and an hour-long exam. Capped
  // at 1.5 so an implausibly fast attempt can't run away with the bonus.
  // When expected duration is unknown, that attempt is treated as neutral
  // (ratio 1.0) rather than skewing the day's score.
  const paceRatios = dayResults.map((r) => {
    const actual = r.timeTakenSeconds && r.timeTakenSeconds > 0 ? r.timeTakenSeconds : null;
    const expected = r.expectedDurationSeconds && r.expectedDurationSeconds > 0 ? r.expectedDurationSeconds : actual;
    if (!actual || !expected) return 1;
    return Math.min(expected / actual, 1.5);
  });
  const avgPaceRatio = count > 0
    ? paceRatios.reduce((acc: number, r: number) => acc + r, 0) / count
    : 0;

  // Speed keeps the same ~30-point ceiling it always had (speed remains a
  // major factor, matching how central pace is to abacus training) -- only
  // how pace is measured has changed, from a flat threshold to a
  // per-task-relative one.
  const speed = avgPaceRatio; // exposed as "pace ratio": 1.0 = exactly on pace
  const speedBonus = count > 0 ? Math.min(avgPaceRatio, 1.5) / 1.5 * 30 : 0;

  // Flow State: 0 to 100%
  const flowState = count > 0
    ? Math.min(Math.round(avgAccuracy * 0.7 + speedBonus), 100)
    : 0;

  let tier = "REST";
  let insight = "Rest Day. No conquests attempted.";
  if (count > 0) {
    if (flowState >= 90) {
      tier = "S-TIER";
      insight = "Peak Focus! Absolute flow state.";
    } else if (flowState >= 80) {
      tier = "A-TIER";
      insight = "Exceptional speed and precision.";
    } else if (flowState >= 70) {
      tier = "B-TIER";
      insight = "Solid execution. Steady progress.";
    } else if (flowState >= 50) {
      tier = "C-TIER";
      insight = "Keep grinding. Focus is building.";
    } else {
      tier = "D-TIER";
      insight = "Analyze mistakes & try again.";
    }
  }

  return { count, timeSpent, accuracy: avgAccuracy, speed, flowState, tier, insight };
}

// Display-only label for a tier key ("S-TIER" -> "S-Tier", "REST" -> "Rest").
// The keys themselves are never changed: they drive the bar colours and scoring.
function tierLabel(tier: string): string {
  return tier
    .toLowerCase()
    .split("-")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join("-");
}

function useDarkMode() {
  const [isDark, setIsDark] = useState(false);
  useEffect(() => {
    const checkDark = () => document.documentElement.classList.contains('dark');
    setIsDark(checkDark());
    const observer = new MutationObserver(() => setIsDark(checkDark()));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    return () => observer.disconnect();
  }, []);
  return isDark;
}



// --- PROCEDURAL GOD-TIER TEMPLATES ---
function generateGodTierStyle(index: number, isDark: boolean) {
  // Golden ratio hue shifting ensures every index gets a unique, pleasant color pair
  const hue1 = Math.floor((index * 137.5) % 360);
  const hue2 = Math.floor((hue1 + 45 + (index * 15) % 90) % 360);
  
  // One display typeface for every quote; the colour pairing still changes per quote.
  const fontFamily = "se-display";

  return {
    bg: isDark ? `linear-gradient(135deg, hsla(${hue1}, 40%, 20%, 0.85), hsla(${hue2}, 40%, 14%, 0.9))`
               : `linear-gradient(135deg, hsla(${hue1}, 70%, 98%, 0.8), hsla(${hue2}, 70%, 94%, 0.9))`,
    orb1: `hsla(${hue1}, 80%, 50%, ${isDark ? 0.3 : 0.25})`,
    orb2: `hsla(${hue2}, 80%, 50%, ${isDark ? 0.3 : 0.25})`,
    fontFamily
  };
}

// --- 3D FRAMER MOTION TILT CARD ---
function TiltCard({ children, className, onClick, isFlipped = false }: { children: ReactNode, className?: string, onClick?: () => void, isFlipped?: boolean }) {
  const cardRef = useRef<HTMLDivElement>(null);
  const x = useMotionValue(0);
  const y = useMotionValue(0);

  const springConfig = { damping: 25, stiffness: 120, mass: 1 };
  const mouseXSpring = useSpring(x, springConfig);
  const mouseYSpring = useSpring(y, springConfig);

  const rotateX = useTransform(mouseYSpring, [-0.5, 0.5], [4, -4]);
  const rotateY = useTransform(mouseXSpring, [-0.5, 0.5], [-4, 4]);

  const glareX = useTransform(mouseXSpring, [-0.5, 0.5], [0, 100]);
  const glareY = useTransform(mouseYSpring, [-0.5, 0.5], [0, 100]);
  const glareBackground = useMotionTemplate`radial-gradient(circle at ${glareX}% ${glareY}%, rgba(255,255,255,0.1) 0%, transparent 60%)`;

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (isFlipped) return;
    if (!cardRef.current) return;
    const rect = cardRef.current.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;
    x.set(mouseX / rect.width - 0.5);
    y.set(mouseY / rect.height - 0.5);
  };

  const handleMouseLeave = () => {
    x.set(0);
    y.set(0);
  };

  useEffect(() => {
    if (isFlipped) {
      x.set(0);
      y.set(0);
    }
  }, [isFlipped, x, y]);

  return (
    <motion.div
      ref={cardRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      onClick={onClick}
      style={{ rotateX, rotateY, transformStyle: "preserve-3d" }}
      className={`relative transition-all duration-300 transform-gpu z-10 hover:z-20 ${className}`}
    >
      <motion.div 
        className="absolute inset-0 z-50 pointer-events-none rounded-[inherit] mix-blend-overlay transition-opacity duration-300 opacity-0 group-hover:opacity-100"
        style={{ background: glareBackground }}
      />
      <div style={{ transform: "translateZ(10px)", transformStyle: "preserve-3d" }} className="h-full w-full">
         {children}
      </div>
    </motion.div>
  );
}

const QuickLinks = [
  { id: "practice", Label: "Practice", Route: "/student/practice" },
  { id: "assessments", Label: "Assessments", Route: "/student/assessments" },
  { id: "mock-exams", Label: "Mock Exams", Route: "/student/competition/mock-exams" },
  { id: "progress", Label: "Progress", Route: "/student/results" },
  { id: "leaderboard", Label: "Leaderboard", Route: "/student/competition/leaderboard" },
  { id: "achievements", Label: "Trophy Room", Route: "/student/achievements" },
];

export default function StudentDashboardPage() {
  const Ready = useProtectedPage(["STUDENT"]);
  const Router = useRouter();
  const isDark = useDarkMode();
  const [quoteIndex, setQuoteIndex] = useState(0);
  // 2026-10-11 (performance): the quote list (~180 KB) loads after the page
  // has shown, instead of with it.
  const [GAMER_MOTIVATIONS, SetMotivations] = useState<MotivationQuote[]>([]);
  useEffect(() => {
    let Alive = true;
    import("./quotes").then((Module) => {
      if (Alive) SetMotivations(Module.GAMER_MOTIVATIONS);
    });
    return () => {
      Alive = false;
    };
  }, []);
  const [quoteIsFlipped, setQuoteIsFlipped] = useState(false);
  const [intelIndex, setIntelIndex] = useState(0);
  // 2026-12-16: the campaign poster (Admin › Announcements): a spotlight once a
  // day, and the first slide of the Live Intel Feed.
  const AnnouncementsQuery = useCurrentAnnouncements(Ready);
  const Campaign = AnnouncementsQuery.data?.find((Item) => Item.imageUrl) ?? null;
  const [PosterOpen, SetPosterOpen] = useState<Announcement | null>(null);
  const IntelCount = useRef(4);
  const [conquestIndex, setConquestIndex] = useState(0);
  const [heatmapInfoOpen, setHeatmapInfoOpen] = useState(false);

  // Grind Heatmap month-browse view (2026-09-03) -- lets a student (or a
  // parent looking over their shoulder) look back at any past calendar
  // month, not just the current week, going all the way back across
  // however many years they've been on the platform. monthCursor is the
  // first-of-month Date currently being browsed; null means the overlay
  // hasn't been opened yet (it's initialized to the current month on open).
  const [monthViewOpen, setMonthViewOpen] = useState(false);
  const [monthCursor, setMonthCursor] = useState<Date | null>(null);
  // Which day's stats are currently shown in the month-browse calendar's
  // detail panel (hovered with a mouse, or tapped/focused on touch and
  // keyboard) -- replaces the old plain-native-title-attribute tooltip.
  const [hoveredMonthDay, setHoveredMonthDay] = useState<string | null>(null);

  // Both Grind Heatmap overlays (the info explainer and the month-browse
  // calendar) are portal-mounted straight to document.body (see the
  // createPortal calls below) so `fixed inset-0` actually means "the whole
  // viewport" instead of being trapped inside this card's own 3D flip
  // transform. Any CSS `transform` on an ancestor (the flip card's own
  // rotateY(180deg), TiltCard's rotateX/rotateY tilt) creates a new
  // containing block for fixed/absolute descendants per spec -- that's
  // exactly why the calendar used to render squeezed inside the small card
  // and need scrolling instead of opening as a proper full view. Portals
  // need a "mounted" gate because document.body doesn't exist during SSR.
  const [modalPortalReady, setModalPortalReady] = useState(false);
  useEffect(() => {
    setModalPortalReady(true);
  }, []);

  // 2026-10-11 (Shailesh): the student's current level ("PM-L3") in the
  // header. Read fresh each visit so it changes right after a promotion; the
  // stored profile shows it instantly meanwhile.
  const MeQuery = useQuery({
    queryKey: ["student-me-level"],
    queryFn: async () => {
      const Me = await getMe();
      // Only refresh a profile that is still there: if the student signed out
      // while this was on its way, it must not be written back.
      if (getStoredUserForRole("STUDENT")) updateStoredUser(Me);
      return Me;
    },
    enabled: Ready,
    staleTime: 0,
  });
  const CurrentLevelCode = MeQuery.data?.student?.currentLevelCode ?? (Ready ? getStoredUserForRole("STUDENT")?.student?.currentLevelCode : null) ?? null;

  const AssignmentQuery = useQuery({
    queryKey: ["student-assignments"],
    queryFn: getStudentAssignments,
    enabled: Ready,
  });

  const AssessmentQuery = useQuery({
    queryKey: ["student-assessments", "progression-dashboard"],
    queryFn: getStudentAssessments,
    enabled: Ready,
  });

  const AchievementQuery = useQuery({
    queryKey: ["student-achievements"],
    queryFn: async () => {
      const res = await api.get(`/student/achievements`);
      return res.data.achievements || [];
    },
    enabled: Ready,
  });

  // Real wallet state (XP / coins / rank tier) from the actual economy
  // ledger -- see backend routes_student.py's /student/economy for context
  // on why this replaced a locally-fabricated XP formula that never moved
  // when a student completed a mock exam.
  const EconomyQuery = useQuery({
    queryKey: ["student-economy"],
    queryFn: async () => {
      const res = await api.get(`/student/economy`);
      return res.data;
    },
    enabled: Ready,
  });

  const MockAssignmentsQuery = useQuery({
    queryKey: ["student-mock-assignments"],
    queryFn: getStudentCompetitionMockAssignments,
    enabled: Ready,
  });

  const ResultsQuery = useQuery({
    queryKey: ["student-results"],
    queryFn: getStudentResults,
    enabled: Ready,
  });

  // the poster slide goes first as soon as it arrives
  const CampaignId = Campaign?.id ?? null;
  useEffect(() => {
    if (CampaignId) setIntelIndex(0);
  }, [CampaignId]);

  // Timers
  useEffect(() => {
    const intelTimer = setInterval(() => {
      setIntelIndex((prev) => (prev + 1) % Math.max(1, IntelCount.current));
    }, 6000);
    return () => clearInterval(intelTimer);
  }, []);

  useEffect(() => {
    if (quoteIsFlipped) return;
    const quoteTimer = setInterval(() => {
      setQuoteIndex((prev) => (prev + 1) % Math.max(1, GAMER_MOTIVATIONS.length));
    }, 8000);
    return () => clearInterval(quoteTimer);
  }, [quoteIsFlipped, GAMER_MOTIVATIONS.length]);

  const Assignments = AssignmentQuery.data ?? [];
  const Assessments = AssessmentQuery.data ?? [];
  const Badges = AchievementQuery.data ?? [];
  const Economy = EconomyQuery.data ?? null;
  const MockAssignments = MockAssignmentsQuery.data ?? [];
  const Results = ResultsQuery.data ?? [];

  const pendingPractice = useMemo(() => {
    return Assignments.find(
      (a: any) => a && (a.status === "NOT_STARTED" || a.status === "IN_PROGRESS" || a.status === "REATTEMPT_AVAILABLE")
    );
  }, [Assignments]);

  const pendingMock = useMemo(() => {
    return MockAssignments.find(
      (a: any) => a && (a.status === "ASSIGNED" || a.status === "NOT_STARTED" || a.status === "IN_PROGRESS")
    );
  }, [MockAssignments]);

  // 2026-12-14 (Shailesh): an assigned assessment is next-task work too.
  const pendingAssessment = useMemo(() => unfinishedAssessments(Assessments)[0] || null, [Assessments]);

  const conquests = useMemo(() => {
    const list = [];
    if (pendingPractice) {
      list.push({
        type: "PRACTICE",
        title: `DPS ${pendingPractice.dpsNumber || pendingPractice.lessonNumber || ''}: ${pendingPractice.dpsTitle || pendingPractice.title}`,
        detail: `Level ${pendingPractice.levelCode} • Lesson ${pendingPractice.lessonNumber}`,
        buttonText: "Engage Practice",
        route: `/student/practice?assignmentId=${pendingPractice.assignmentId}&dpsId=${pendingPractice.dpsId}`
      });
    }
    if (pendingMock) {
      list.push({
        type: "MOCK_EXAM",
        title: pendingMock.mockExam?.title || "Assigned Mock Exam",
        detail: `Level ${pendingMock.mockExam?.levelCode || ''} Mock Exam • ${pendingMock.mockExam?.totalQuestions || 0} Questions`,
        buttonText: "Launch Mock Exam",
        route: "/student/competition/mock-exams"
      });
    }
    if (pendingAssessment) {
      const AssessmentConquest = {
        type: "ASSESSMENT",
        title: String(pendingAssessment.title || pendingAssessment.assessmentTitle || "Assessment"),
        detail: `Level ${pendingAssessment.levelCode || ""} Assessment • ${assessmentWhenText(pendingAssessment)}`,
        buttonText: "Open Assessment",
        route: assessmentLink(pendingAssessment),
      };
      // First in line on its day (or once it is open); after practice before that.
      if (assessmentIsForToday(pendingAssessment)) list.unshift(AssessmentConquest);
      else list.push(AssessmentConquest);
    }
    if (list.length === 0) {
      list.push({
        type: "COMPLETED",
        title: "No Assigned Conquests",
        detail: "You haven't had any Practice Sheets, Assessments or Mock Exams assigned to you yet.",
        buttonText: "Explore Practice",
        route: "/student/practice"
      });
    }
    return list;
  }, [pendingPractice, pendingMock, pendingAssessment]);

  const activeConquest = useMemo(() => {
    return conquests[conquestIndex] || conquests[0];
  }, [conquests, conquestIndex]);

  // Every completed activity this week, normalized to one shape, regardless
  // of source (practice/DPS sheets, assessments, or competition mock exams)
  // or how many attempts happened on a given day. The heatmap below pools
  // all of these per calendar day rather than reading Results alone.
  const combinedActivityEvents = useMemo(() => {
    const practiceEvents = Results
      .filter((r: any) => r && (r.completedDate || r.submittedAt))
      .map((r: any) => ({
        date: toActivityDateKey(r.completedDate || r.submittedAt),
        timeTakenSeconds: r.timeTakenSeconds || 0,
        expectedDurationSeconds: r.expectedDurationSeconds || null,
        accuracyPercentage: r.accuracyPercentage || 0,
        totalQuestions: r.totalQuestions || 5,
      }));

    const mockEvents = MockAssignments
      .filter((a: any) => a)
      .flatMap((a: any) =>
        (a.attemptHistory || []).map((h: any) => ({
          date: toActivityDateKey(h.completedAt),
          timeTakenSeconds: h.timeTakenSeconds || 0,
          expectedDurationSeconds: h.expectedDurationSeconds || a.mockExam?.durationSeconds || null,
          accuracyPercentage: h.accuracyPercentage || 0,
          totalQuestions: h.totalQuestions || a.mockExam?.totalQuestions || 5,
        }))
      );

    const assessmentEvents = Assessments
      .filter((a: any) => a)
      .flatMap((a: any) =>
        (a.attemptHistory || []).map((h: any) => ({
          date: toActivityDateKey(h.completedAt),
          timeTakenSeconds: h.timeTakenSeconds || 0,
          expectedDurationSeconds: h.expectedDurationSeconds || a.durationSeconds || null,
          accuracyPercentage: h.accuracyPercentage || 0,
          totalQuestions: h.totalQuestions || a.questionCount || 5,
        }))
      );

    return [...practiceEvents, ...mockEvents, ...assessmentEvents].filter((e) => e.date);
  }, [Results, MockAssignments, Assessments]);

  const grindData = useMemo(() => {
    const data = [];
    const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

    // Get current week (Sunday to Saturday)
    const today = new Date();
    const currentDayOfWeek = today.getDay(); // 0 is Sunday, 6 is Saturday
    const startOfWeek = new Date(today);
    startOfWeek.setDate(today.getDate() - currentDayOfWeek);

    for (let i = 0; i < 7; i++) {
      const d = new Date(startOfWeek);
      d.setDate(startOfWeek.getDate() + i);
      const dayName = days[d.getDay()];
      const dateStr = toLocalDateKey(d); // YYYY-MM-DD, in the student's own local timezone

      // Pooled across every activity type completed this day (practice
      // sheets, assessments, mock exams) and every attempt within it.
      const dayResults = combinedActivityEvents.filter((r) => r.date === dateStr);
      const stats = computeDayStats(dayResults);

      data.push({ day: dayName, date: dateStr, ...stats });
    }
    return data;
  }, [combinedActivityEvents]);

  // Honest, data-driven summary line under the heatmap. This used to be a
  // hardcoded "Consistency: Top 5% this week." string that showed even for
  // students with zero activity that week -- MathPath has no real
  // cross-student weekly percentile computation, so that line was always a
  // fabricated stat, not just wrong when idle. Replaced with the one number
  // we can actually stand behind: how many of the last 7 days had a real
  // completed activity, straight from grindData above.
  const weeklyConsistencyLabel = useMemo(() => {
    const activeDays = grindData.filter((d) => d.count > 0).length;
    if (activeDays === 0) return "No conquests yet this week — start your streak.";
    if (activeDays === 7) return "Consistency: active all 7 days this week.";
    return `Consistency: active ${activeDays}/7 days this week.`;
  }, [grindData]);

  const heatmapMonthYearLabel = useMemo(() => {
    if (grindData.length === 0) return "";
    const firstDate = parseLocalDateKey(grindData[0].date);
    const lastDate = parseLocalDateKey(grindData[grindData.length - 1].date);
    const firstMonth = MONTH_NAMES[firstDate.getMonth()];
    const lastMonth = MONTH_NAMES[lastDate.getMonth()];
    const firstYear = firstDate.getFullYear();
    const lastYear = lastDate.getFullYear();

    if (firstYear !== lastYear) {
      return `${firstMonth} ${firstYear} - ${lastMonth} ${lastYear}`;
    }
    if (firstMonth !== lastMonth) {
      return `${firstMonth} - ${lastMonth} ${lastYear}`;
    }
    return `${lastMonth} ${lastYear}`;
  }, [grindData]);

  // Grind Heatmap month-browse view (2026-09-03) -- backed by the new
  // date-range-filtered /student/activity/range endpoint (Option 2 from the
  // implementation plan) rather than the "fetch everything" pattern the
  // weekly view above uses, since a student could have years of history by
  // the time they go looking for a specific past month.
  const monthRangeQuery = useQuery({
    queryKey: [
      "student-activity-range",
      monthCursor ? monthCursor.getFullYear() : null,
      monthCursor ? monthCursor.getMonth() : null,
    ],
    queryFn: () => {
      // Local-calendar-month boundaries, same local-timezone-safe
      // construction as toLocalDateKey/toActivityDateKey above -- built as
      // real local Date objects, then .toISOString()'d (which correctly
      // converts an already-local instant to UTC), never a bare
      // "YYYY-MM-DD" string. The backend does no month/year math of its
      // own; it only filters between these two instants.
      const start = new Date(monthCursor!.getFullYear(), monthCursor!.getMonth(), 1);
      const end = new Date(monthCursor!.getFullYear(), monthCursor!.getMonth() + 1, 1);
      return getStudentActivityRange(start.toISOString(), end.toISOString());
    },
    enabled: monthViewOpen && Boolean(monthCursor),
  });

  // One entry per calendar day of the browsed month, scored by the exact
  // same computeDayStats() the current-week view above uses, plus how many
  // blank cells precede day 1 so the grid lines up under the right weekday
  // column.
  const monthCalendarData = useMemo(() => {
    if (!monthCursor) return { leadingBlanks: 0, days: [] as Array<ReturnType<typeof computeDayStats> & { day: number; date: string }> };

    const monthEvents = (monthRangeQuery.data || [])
      .map((e) => ({ ...e, date: toActivityDateKey(e.completedAt) }))
      .filter((e) => e.date);

    const year = monthCursor.getFullYear();
    const month = monthCursor.getMonth();
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const firstWeekday = new Date(year, month, 1).getDay(); // 0 = Sunday

    const days: Array<ReturnType<typeof computeDayStats> & { day: number; date: string }> = [];
    for (let day = 1; day <= daysInMonth; day++) {
      const dateStr = toLocalDateKey(new Date(year, month, day));
      const dayResults = monthEvents.filter((e) => e.date === dateStr);
      days.push({ day, date: dateStr, ...computeDayStats(dayResults) });
    }

    return { leadingBlanks: firstWeekday, days };
  }, [monthCursor, monthRangeQuery.data]);

  // The day currently shown in the calendar's detail panel below the grid.
  const activeMonthDay = useMemo(
    () => monthCalendarData.days.find((d) => d.date === hoveredMonthDay) || null,
    [monthCalendarData, hoveredMonthDay]
  );

  const monthConsistencyLabel = useMemo(() => {
    const totalDays = monthCalendarData.days.length;
    if (totalDays === 0) return "";
    const activeDays = monthCalendarData.days.filter((d) => d.count > 0).length;
    if (activeDays === 0) return "No conquests this month.";
    return `Active ${activeDays}/${totalDays} days this month.`;
  }, [monthCalendarData]);

  const isCurrentBrowsedMonth = useMemo(() => {
    if (!monthCursor) return true;
    const now = new Date();
    return monthCursor.getFullYear() === now.getFullYear() && monthCursor.getMonth() === now.getMonth();
  }, [monthCursor]);

  const openMonthView = () => {
    setMonthCursor((prev) => prev || new Date(new Date().getFullYear(), new Date().getMonth(), 1));
    setHoveredMonthDay(null);
    setMonthViewOpen(true);
  };

  const closeMonthView = () => {
    setMonthViewOpen(false);
    setHoveredMonthDay(null);
  };

  const goToPreviousMonth = () => {
    setHoveredMonthDay(null);
    setMonthCursor((prev) => {
      const base = prev || new Date();
      return new Date(base.getFullYear(), base.getMonth() - 1, 1);
    });
  };

  const goToNextMonth = () => {
    setHoveredMonthDay(null);
    setMonthCursor((prev) => {
      const base = prev || new Date();
      const now = new Date();
      const currentMonthStart = new Date(now.getFullYear(), now.getMonth(), 1);
      const next = new Date(base.getFullYear(), base.getMonth() + 1, 1);
      return next > currentMonthStart ? base : next; // never browse into the future
    });
  };

  const completedAssignments = Assignments.filter((a: any) => a && a.status === 'COMPLETED').length;
  const completedAssessments = Assessments.filter((a: any) => a && (a.status === 'COMPLETED' || a.status === 'PASSED')).length;
  
  const earnedBadges = Badges.filter((b: any) => b && b.isUnlocked).sort((a: any, b: any) => {
    return new Date(b.unlockedAt).getTime() - new Date(a.unlockedAt).getTime();
  });

  // Real XP/coins/rank from the backend economy ledger (EconomyService).
  // This used to be a locally-fabricated approximation
  // (completedAssignments*50 + completedAssessments*150 + badges*200) that
  // never read real data and didn't even factor in mock exams -- so it
  // never moved when a student actually completed one. See
  // routes_student.py's /student/economy for the real source of truth.
  const realCurrentXp = Economy?.currentXp ?? 0;
  const realCoinBalance = Economy?.coinBalance ?? 0;
  const realRankTier = Economy?.currentRankTier ?? "COPPER_V";

  const recentBadge = earnedBadges.length > 0 ? earnedBadges[0] : null;
  const RecentBadgeIcon = recentBadge && IconMap[recentBadge.iconName] ? IconMap[recentBadge.iconName] : Medal;

  const isLoadingStats = AssignmentQuery.isLoading || AssessmentQuery.isLoading || AchievementQuery.isLoading || EconomyQuery.isLoading;

  // Auto-slideshow for multiple conquests
  useEffect(() => {
    if (!quoteIsFlipped || conquests.length <= 1) return;
    const conquestTimer = setInterval(() => {
      setConquestIndex((prev) => (prev + 1) % conquests.length);
    }, 5000);
    return () => clearInterval(conquestTimer);
  }, [quoteIsFlipped, conquests.length]);

  // The four Live Intel Feed slides, same content and destinations as before,
  // described as data so every slide shares one layout.
  const recentBadgeName = recentBadge ? String(recentBadge.name || "").replace(/^the\s+/i, "") : "";
  const intelSlides: Array<{ tone: string; icon: any; title: string; text: ReactNode; cta: string; route: string; poster?: Announcement }> = [
    ...(Campaign
      ? [
          {
            tone: "poster",
            icon: null,
            title: Campaign.title,
            text: (
              <span className="mp-annc-slide-line">
                <CountdownPill item={Campaign} />
                {Campaign.tagline ? <span>{Campaign.tagline}</span> : null}
              </span>
            ),
            cta: "View Poster",
            route: "",
            poster: Campaign,
          },
        ]
      : []),
    {
      tone: "indigo",
      icon: RecentBadgeIcon,
      title: recentBadge ? "Latest Unlock" : "No Recent Unlocks",
      text: recentBadge
        ? `You acquired the ${recentBadgeName} badge. View Trophy Room.`
        : "Keep grinding practice sheets to unlock your first achievement.",
      cta: "View Achievements",
      route: "/student/achievements",
    },
    {
      tone: "amber",
      icon: Crosshair,
      title: "Daily Objective",
      text: (
        <>
          Complete your assigned <strong>DPS Sheets</strong> to build speed, accuracy, and earn MathCoins.
        </>
      ),
      cta: "Go To Practice",
      route: "/student/practice",
    },
    {
      tone: "emerald",
      icon: Swords,
      title: "Mock Readiness",
      text: "Challenge yourself with the next Mock Exam to test your readiness and secure your rank.",
      cta: "View Mock Exams",
      route: "/student/competition/mock-exams",
    },
    {
      tone: "rose",
      icon: Medal,
      title: "Leaderboard Ranking",
      text: "Check the live competitive standings and see how you match up against the top scholars.",
      cta: "View Leaderboard",
      route: "/student/competition/leaderboard",
    },
  ];
  IntelCount.current = intelSlides.length;
  const activeIntel = intelSlides[intelIndex] || intelSlides[0];
  const ActiveIntelIcon = activeIntel.icon;

  if (!Ready) return null;

  return (
    <AppShell>
      <main className="math-dashboard-page math-dashboard-student se-dash w-full flex flex-col gap-4 relative z-10">
        
        {/* ROW 1: HERO & HUD - Premium Glassmorphism */}
        <section className="math-dashboard-hero math-dashboard-hero-student se-hero shrink-0 relative overflow-hidden">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between w-full">
            
            <div className="se-hero-copy flex flex-col gap-2.5">
              <div className="math-block-header">
                <Laptop size={14} />
                MathPath Lobby
              </div>
              <h1 className="se-hero-title">
                My Learning Workspace
              </h1>
              {CurrentLevelCode ? (
                <p className="se-level-badge" aria-label={`Current level ${CurrentLevelCode}`}>
                  <span className="se-level-badge-label">Current Level</span>
                  <span className="se-level-badge-code">{CurrentLevelCode}</span>
                </p>
              ) : null}
              <StudentBirthdayGreeting />
              <RewardGoalPill />
              <StudentAssessmentPill Rows={Assessments} />
              <StudentFeesCard />
            </div>

            {/* RIGHT SIDE: Gamification Wallet */}
            <div className="flex flex-wrap gap-4 items-center shrink-0 relative z-20">
              <StudentWallet currentXp={realCurrentXp} coinBalance={realCoinBalance} currentRankTier={realRankTier} isLoading={isLoadingStats} className="scale-100 sm:scale-100 origin-right" />
            </div>
          </div>
        </section>

        {AssignmentQuery.isLoading || AssessmentQuery.isLoading ? <LoadingState label="Syncing Lobby Data..." /> : null}
        {AssignmentQuery.error ? <ErrorState message={apiErrorMessage(AssignmentQuery.error)} /> : null}
        {AssessmentQuery.error ? <ErrorState message={apiErrorMessage(AssessmentQuery.error)} /> : null}

        {!AssignmentQuery.isLoading && !AssessmentQuery.isLoading && !AssignmentQuery.error && !AssessmentQuery.error ? (
          
          <div className="se-dash-grid grid grid-cols-1 lg:grid-cols-12 gap-4 flex-1 min-h-0 items-stretch">
            
            {/* LEFT COLUMN: Intel Slider & Transmission Block */}
            <div className="lg:col-span-8 flex flex-col gap-4 h-full min-h-0">
               
               {/* 1. The Intel Carousel */}
               <TiltCard className="group w-full se-intel shrink-0">
                 <div className="se-card se-intel-card relative overflow-hidden h-full flex flex-col">
                   {/* Holographic Grid */}
                   <div className="se-intel-grid absolute inset-0 pointer-events-none" />

                   {/* Sweeping HUD Scanline */}
                   <div className="absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-700 pointer-events-none overflow-hidden">
                     <motion.div
                       animate={{ y: [-100, 300] }}
                       transition={{ repeat: Number.POSITIVE_INFINITY, duration: 3, ease: "linear" }}
                       className="w-full h-[2px] bg-gradient-to-r from-transparent via-orange-400/50 to-transparent shadow-[0_0_10px_rgba(251,146,60,0.5)]"
                     />
                   </div>

                   <div className="se-intel-head z-20 shrink-0">
                     <span className="se-live-dot" />
                     <span className="se-eyebrow">Live Intel Feed</span>
                   </div>

                   <AnimatePresence mode="wait">
                     <motion.button
                       key={`slide-${intelIndex}`}
                       type="button"
                       onClick={() => (activeIntel.poster ? SetPosterOpen(activeIntel.poster) : Router.push(activeIntel.route))}
                       initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }} transition={{ duration: 0.5 }}
                       className="se-intel-slide relative z-10"
                       data-tone={activeIntel.tone}
                     >
                       {activeIntel.poster ? (
                         <PosterSlideArt item={activeIntel.poster} />
                       ) : (
                         <span className="se-intel-icon">
                           <ActiveIntelIcon size={28} />
                         </span>
                       )}
                       <span className="se-intel-copy">
                         <span className="se-intel-title">{activeIntel.title}</span>
                         <span className="se-intel-text">{activeIntel.text}</span>
                       </span>
                       <span className="se-btn se-btn-sm se-intel-cta">
                         {activeIntel.cta} <ChevronRight size={15} />
                       </span>
                     </motion.button>
                   </AnimatePresence>

                   {/* Carousel Indicators (Clickable) */}
                   <div className="se-intel-dots z-20">
                      {intelSlides.map((slide, i) => (
                         <button
                           key={slide.title}
                           type="button"
                           onClick={(e) => { e.stopPropagation(); setIntelIndex(i); }}
                           className={`se-dot ${i === intelIndex ? "se-dot-active" : ""}`}
                           aria-label={`Go to slide ${i+1}`}
                           aria-current={i === intelIndex ? "true" : undefined}
                         />
                      ))}
                   </div>
                 </div>
               </TiltCard>

               {/* 2. Massive Wisdom Prism Canvas (Dynamic Height) */}
               <TiltCard className="group w-full flex-1 min-h-0 perspective-1000" isFlipped={quoteIsFlipped}>
                 <motion.div
                   className="se-flip grid w-full h-full"
                   style={{ transformStyle: "preserve-3d" }}
                   animate={{ rotateY: quoteIsFlipped ? 180 : 0 }}
                   transition={{ duration: 0.8, ease: [0.23, 1, 0.32, 1] }}
                   onClick={() => setQuoteIsFlipped(!quoteIsFlipped)}
                 >
                   {/* FRONT FACE (Inspiration) */}
                   <div
                     data-face-active={quoteIsFlipped ? "false" : "true"}
                     className="col-start-1 row-start-1 w-full h-full min-h-0"
                     style={{ backfaceVisibility: "hidden", WebkitBackfaceVisibility: "hidden" }}
                   >
                     <div className="se-quote relative overflow-hidden h-full flex flex-col justify-center cursor-pointer">
                       <AnimatePresence mode="wait">
                          <motion.div
                            key={quoteIndex}
                            initial={{ opacity: 0, scale: 0.97 }}
                            animate={{ opacity: 1, scale: 1 }}
                            exit={{ opacity: 0, scale: 1.03 }}
                            transition={{ duration: 1.2, ease: [0.22, 1, 0.36, 1] }}
                            className="absolute inset-0 flex items-stretch justify-stretch"
                          >
                             {(() => {
                               const activeQuote = GAMER_MOTIVATIONS[quoteIndex % Math.max(1, GAMER_MOTIVATIONS.length)];
                               if (!activeQuote) return null;
                               const style = generateGodTierStyle(quoteIndex, isDark);
                               return (
                                 <div className="w-full h-full flex flex-col justify-center items-center relative px-8 sm:px-12 pt-8 pb-16 transition-all duration-700" style={{ background: style.bg }}>
                                    {/* Ambient Glow Orbs */}
                                    <div className="absolute -top-32 -left-32 w-80 h-80 rounded-full mp-soft-glow scale-[1.5] pointer-events-none transition-colors duration-1000" style={{ background: style.orb1 }} />
                                    <div className="absolute -bottom-32 -right-32 w-80 h-80 rounded-full mp-soft-glow scale-[1.5] pointer-events-none transition-colors duration-1000" style={{ background: style.orb2 }} />

                                    <div className="z-20 text-center w-full max-w-5xl flex flex-col items-center">
                                      <h3
                                        className={`se-quote-text ${style.fontFamily}
                                          ${activeQuote.text.length < 60 ? "se-quote-lg" :
                                            activeQuote.text.length < 120 ? "se-quote-md" :
                                            "se-quote-sm"}
                                        `}
                                      >
                                         "{activeQuote.text}"
                                      </h3>
                                      {activeQuote.author && (
                                         <motion.div
                                          initial={{ opacity: 0, y: 15 }}
                                          animate={{ opacity: 1, y: 0 }}
                                          transition={{ delay: 0.4, duration: 0.8, ease: "easeOut" }}
                                          className="mt-5 shrink-0"
                                         >
                                           <span className="se-quote-author">
                                              — {activeQuote.author}
                                           </span>
                                         </motion.div>
                                      )}
                                    </div>
                                 </div>
                               );
                             })()}
                          </motion.div>
                       </AnimatePresence>

                       <span className="se-btn se-btn-sm se-btn-glass se-flip-cta absolute bottom-4 right-4 z-30">
                         Reveal Conquest <Sparkles size={15} />
                       </span>
                       <div className="se-quote-edge" />
                     </div>
                   </div>

                   {/* BACK FACE (Conquest Matrix) */}
                   <div
                     data-face-active={quoteIsFlipped ? "true" : "false"}
                     className="col-start-1 row-start-1 w-full h-full min-h-0"
                     style={{ backfaceVisibility: "hidden", WebkitBackfaceVisibility: "hidden", transform: "rotateY(180deg)" }}
                   >
                     <div className="se-card se-matrix relative overflow-visible h-full cursor-pointer">
                       <div className="se-matrix-grid z-20 h-full relative">
                          {/* LEFT: Grind Heatmap */}
                          <div className="se-heat flex flex-col min-w-0 min-h-0">
                             <div className="se-heat-head">
                               <h4 className="se-matrix-title">
                                  <Activity size={18} /> Grind Heatmap (This Week)
                               </h4>
                               <div className="flex items-center gap-2 shrink-0">
                                 <button
                                   type="button"
                                   onClick={(e) => { e.stopPropagation(); setHeatmapInfoOpen((prev) => !prev); }}
                                   className="se-icon-btn"
                                   aria-label="What does the Grind Heatmap show?"
                                   title="What Is The Grind Heatmap?"
                                 >
                                   <Info size={16} />
                                 </button>
                                 <button
                                   type="button"
                                   onClick={(e) => { e.stopPropagation(); openMonthView(); }}
                                   className="se-icon-btn"
                                   aria-label="Browse past months of activity"
                                   title="Browse Past Months"
                                 >
                                   <Calendar size={16} />
                                 </button>
                               </div>
                             </div>
                             <span className="se-matrix-sub">{heatmapMonthYearLabel}</span>

                             <div className="se-heat-bars">
                                {grindData.map((d, i) => {
                                  const pct = d.count > 0 ? (d.flowState / 100) * 80 + 20 : 10;
                                  return (
                                    <div key={i} className="se-heat-col group/bar relative">
                                      {/* Tooltip on hover */}
                                      <div className={`se-heat-tip ${i > 3 ? "se-heat-tip-left" : ""} ${i < 2 ? "se-heat-tip-start" : i > 4 ? "se-heat-tip-end" : ""}`}>
                                        <div className="flex justify-between items-center border-b border-white/10 dark:border-slate-200 pb-1.5 font-black text-[13px]">
                                          <span className="text-rose-400 dark:text-rose-600">{d.count > 0 ? `${d.flowState}% ${tierLabel(d.tier)}` : 'Rest Day'}</span>
                                          <span className="text-[11px] text-slate-300 dark:text-slate-500 font-black">{d.day}</span>
                                        </div>
                                        {d.count > 0 ? (
                                          <>
                                            <div className="flex justify-between leading-none text-[11px] mt-0.5">
                                              <span className="opacity-80">Accuracy: <span className="opacity-100 text-emerald-400 dark:text-emerald-600">{d.accuracy}%</span></span>
                                              <span className="opacity-80">Time: <span className="opacity-100">{d.timeSpent}m</span></span>
                                            </div>
                                            <p className="text-[11px] opacity-90 leading-tight text-center border-t border-white/10 dark:border-slate-300 pt-2 font-semibold italic whitespace-normal mt-1">
                                              "{d.insight}"
                                            </p>
                                          </>
                                        ) : (
                                          <span className="text-[12px] opacity-70 text-center py-2">No conquests attempted</span>
                                        )}
                                      </div>
                                      {/* Fixed-height bar track: the bar's height:X% below needs an
                                          explicit-height ancestor to resolve against, otherwise it
                                          collapses to zero (a "ghost" bar that only shows via tooltip). */}
                                      <div className="se-heat-track">
                                        <div
                                          style={{ height: `${pct}%` }}
                                          className={`w-full rounded-t-[6px] transition-all duration-300 hover:scale-y-105 origin-bottom ${TIER_BAR_CLASSES[d.tier] || REST_BAR_CLASSES}`}
                                        />
                                      </div>
                                      <div className="flex flex-col items-center gap-1 mt-2">
                                        <span className="se-heat-day">{d.day}</span>
                                        <span className="se-heat-date">{parseInt(d.date.split("-")[2], 10)}</span>
                                      </div>
                                    </div>
                                  );
                                })}
                             </div>
                             <p className="se-matrix-note">
                                {weeklyConsistencyLabel}
                             </p>
                          </div>

                          {/* RIGHT: Next Conquest */}
                          <div className="se-next flex flex-col min-w-0 min-h-0">
                             <div className="se-heat-head">
                               <h4 className="se-matrix-title se-matrix-title-ink">
                                  <Target size={18} className="text-red-500" /> Next Conquest {conquests.length > 1 && `(${conquestIndex + 1}/${conquests.length})`}
                               </h4>
                               {conquests.length > 1 && (
                                 <div className="flex items-center gap-2 relative z-40 shrink-0">
                                   <button
                                     type="button"
                                     onClick={(e) => {
                                       e.stopPropagation();
                                       setConquestIndex((prev) => (prev - 1 + conquests.length) % conquests.length);
                                     }}
                                     className="se-icon-btn"
                                     aria-label="Previous conquest"
                                   >
                                     <ChevronLeft size={16} />
                                   </button>
                                   <button
                                     type="button"
                                     onClick={(e) => {
                                       e.stopPropagation();
                                       setConquestIndex((prev) => (prev + 1) % conquests.length);
                                     }}
                                     className="se-icon-btn"
                                     aria-label="Next conquest"
                                   >
                                     <ChevronRight size={16} />
                                   </button>
                                 </div>
                               )}
                             </div>
                             <div className="se-next-body">
                               <h5 className="se-next-title">
                                 {activeConquest.title}
                               </h5>
                               <p className="se-next-detail">
                                 {activeConquest.detail}
                               </p>
                             </div>
                             <div className="se-next-actions">
                               <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    Router.push(activeConquest.route);
                                  }}
                                  className="se-btn group/btn"
                               >
                                  {activeConquest.buttonText} <ArrowRight size={16} className="group-hover/btn:translate-x-1 transition-transform" />
                               </button>
                               <span className="se-btn se-btn-quiet se-flip-cta">
                                 Back To Inspiration
                               </span>
                             </div>
                          </div>

                          {/* Grind Heatmap explainer -- portal-mounted straight to
                              document.body (see modalPortalReady above) so it opens
                              as a proper full-viewport overlay instead of being
                              squeezed inside this card's own 3D flip transform.
                              The panel's own onClick still stops clicks on it from
                              reaching the backdrop's close handler. */}
                          {modalPortalReady && heatmapInfoOpen && createPortal(
                            <div
                              className="se-portal fixed inset-0 z-[9999] flex items-center justify-center p-6 sm:p-10 bg-black/60 backdrop-blur-sm"
                              onClick={() => setHeatmapInfoOpen(false)}
                            >
                              <div
                                className="se-sheet max-w-md w-full text-[13px] leading-relaxed p-6 font-medium"
                                onClick={(e) => e.stopPropagation()}
                              >
                                <div className="flex items-center justify-between mb-3">
                                  <p className="se-sheet-title">What Is The Grind Heatmap?</p>
                                  <button
                                    type="button"
                                    onClick={() => setHeatmapInfoOpen(false)}
                                    className="se-icon-btn"
                                    aria-label="Close"
                                  >
                                    <X size={16} />
                                  </button>
                                </div>
                                <p className="mb-2 opacity-80">Each bar is one day. It combines every practice sheet, assessment, and mock exam you completed that day — every attempt counts, not just your last one.</p>
                                <p className="mb-2 opacity-80">The tier (S/A/B/C/D) reflects both your <span className="text-emerald-600 dark:text-emerald-400">accuracy</span> and your <span className="text-amber-600 dark:text-amber-400">pace</span> against each task's own allotted time — finishing accurately and within your time earns the highest tiers.</p>
                                <p className="opacity-60">Bar color shows the tier earned that day; a gray, flat bar means no activity.</p>
                              </div>
                            </div>,
                            document.body
                          )}

                          {/* Grind Heatmap month-browse view (2026-09-03, reworked
                              2026-09-04) -- portal-mounted to document.body for the
                              same reason as the explainer above: `fixed inset-0`
                              inside a transformed ancestor (the flip card's
                              rotateY(180deg), TiltCard's tilt) is NOT
                              viewport-relative, it's scoped to that ancestor, which
                              is exactly why this used to render squeezed inside the
                              small card and force scrolling. */}
                          {modalPortalReady && monthViewOpen && createPortal(
                            <div
                              className="se-portal fixed inset-0 z-[9999] flex items-center justify-center p-4 sm:p-8 bg-black/70 backdrop-blur-sm"
                              onClick={closeMonthView}
                            >
                              <div
                                className="se-sheet w-full max-w-md p-5 max-h-[85vh] overflow-y-auto"
                                onClick={(e) => e.stopPropagation()}
                              >
                                <div className="flex items-center justify-between mb-4">
                                  <div className="flex items-center gap-2">
                                    <button
                                      type="button"
                                      onClick={goToPreviousMonth}
                                      className="se-icon-btn"
                                      aria-label="Previous month"
                                    >
                                      <ChevronLeft size={16} />
                                    </button>
                                    <p className="se-sheet-title w-40 text-center">
                                      {monthCursor ? `${MONTH_NAMES[monthCursor.getMonth()]} ${monthCursor.getFullYear()}` : ""}
                                    </p>
                                    <button
                                      type="button"
                                      onClick={goToNextMonth}
                                      disabled={isCurrentBrowsedMonth}
                                      className="se-icon-btn"
                                      aria-label="Next month"
                                    >
                                      <ChevronRight size={16} />
                                    </button>
                                  </div>
                                  <button
                                    type="button"
                                    onClick={closeMonthView}
                                    className="se-icon-btn"
                                    aria-label="Back to this week"
                                  >
                                    <X size={16} />
                                  </button>
                                </div>

                                {monthRangeQuery.isLoading ? (
                                  <div className="flex items-center justify-center gap-2 py-10 opacity-70 text-[13px] font-bold">
                                    <Loader2 size={16} className="animate-spin" /> Loading Month...
                                  </div>
                                ) : monthRangeQuery.isError ? (
                                  <p className="text-center py-10 text-[13px] font-bold text-rose-600 dark:text-rose-400">
                                    Couldn't load this month. Try again in a moment.
                                  </p>
                                ) : (
                                  <>
                                    <div className="grid grid-cols-7 gap-1.5 mb-2 pb-2 border-b border-slate-200 dark:border-white/10">
                                      {WEEKDAY_LABELS.map((label, i) => (
                                        <div key={i} className="text-center text-[11px] font-bold text-slate-500 dark:text-slate-400">
                                          {label}
                                        </div>
                                      ))}
                                    </div>
                                    <div className="grid grid-cols-7 gap-1.5">
                                      {Array.from({ length: monthCalendarData.leadingBlanks }).map((_, i) => (
                                        <div key={`blank-${i}`} />
                                      ))}
                                      {monthCalendarData.days.map((d) => {
                                        const isActive = hoveredMonthDay === d.date;
                                        return (
                                          <button
                                            key={d.date}
                                            type="button"
                                            onMouseEnter={() => setHoveredMonthDay(d.date)}
                                            onFocus={() => setHoveredMonthDay(d.date)}
                                            onClick={() => setHoveredMonthDay((prev) => (prev === d.date ? null : d.date))}
                                            aria-label={
                                              d.count > 0
                                                ? `${formatCalendarDetailDate(d.date)}: ${d.flowState}% ${d.tier}, ${d.accuracy}% accuracy, ${d.timeSpent} minutes spent`
                                                : `${formatCalendarDetailDate(d.date)}: Rest day, no activity`
                                            }
                                            className={`se-cal-day aspect-square rounded-lg flex items-center justify-center text-[12px] font-black transition-all ${
                                              d.count > 0 ? TIER_BAR_CLASSES[d.tier] || REST_BAR_CLASSES : "bg-slate-100 dark:bg-white/5"
                                            } ${d.count > 0 ? "text-white" : "text-slate-500 dark:text-slate-400"} ${
                                              isActive
                                                ? "ring-2 ring-[var(--mp-role-primary)] ring-offset-1 ring-offset-white dark:ring-offset-slate-900 scale-105"
                                                : "hover:scale-105"
                                            }`}
                                          >
                                            {d.day}
                                          </button>
                                        );
                                      })}
                                    </div>

                                    {/* Detail panel -- replaces the old plain native
                                        `title` attribute (hard to read, and doesn't
                                        work at all on touch) with one clearly
                                        formatted panel that updates on hover,
                                        keyboard focus, or tap. */}
                                    <div className="mt-3 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/5 p-3 min-h-[74px] flex flex-col justify-center">
                                      {activeMonthDay ? (
                                        activeMonthDay.count > 0 ? (
                                          <>
                                            <div className="flex items-center justify-between mb-1.5">
                                              <span className="font-black text-[13px]">{formatCalendarDetailDate(activeMonthDay.date)}</span>
                                              <span className={`text-[11px] font-black px-2 py-0.5 rounded-full text-white ${TIER_BAR_CLASSES[activeMonthDay.tier] || REST_BAR_CLASSES}`}>
                                                {activeMonthDay.flowState}% {tierLabel(activeMonthDay.tier)}
                                              </span>
                                            </div>
                                            <div className="flex items-center gap-4 text-[12px] font-bold opacity-80">
                                              <span className="flex items-center gap-1">
                                                <CheckCircle size={12} className="text-emerald-600 dark:text-emerald-400" /> {activeMonthDay.accuracy}% accuracy
                                              </span>
                                              <span className="flex items-center gap-1">
                                                <Clock size={12} /> {activeMonthDay.timeSpent}m
                                              </span>
                                            </div>
                                            {activeMonthDay.insight && (
                                              <p className="text-[12px] opacity-70 italic mt-1.5 leading-snug">"{activeMonthDay.insight}"</p>
                                            )}
                                          </>
                                        ) : (
                                          <div className="flex items-center justify-between">
                                            <span className="font-black text-[13px]">{formatCalendarDetailDate(activeMonthDay.date)}</span>
                                            <span className="text-[11px] font-bold opacity-60">Rest Day</span>
                                          </div>
                                        )
                                      ) : (
                                        <p className="text-[12px] font-semibold opacity-60 text-center">
                                          Hover or tap a day to see details
                                        </p>
                                      )}
                                    </div>

                                    <p className="text-[12px] font-bold opacity-70 mt-4 text-center">
                                      {monthConsistencyLabel}
                                    </p>
                                  </>
                                )}
                              </div>
                            </div>,
                            document.body
                          )}
                       </div>
                     </div>
                   </div>
                 </motion.div>
               </TiltCard>

            </div>

            {/* RIGHT COLUMN: Quick Links Bento Grid */}
            <div className="se-quick-grid lg:col-span-4 grid grid-cols-2 grid-rows-3 gap-3 sm:gap-4 h-full min-h-0">
              {QuickLinks.map((LinkItem) => {
                const renderIcon = () => {
                  const props = { size: 28, strokeWidth: 2 };
                  switch (LinkItem.Label) {
                    case "Practice": return <BookOpenCheck {...props} />;
                    case "Assessments": return <GraduationCap {...props} />;
                    case "Mock Exams": return <Target {...props} />;
                    case "Progress": return <BarChart3 {...props} />;
                    case "Leaderboard": return <Trophy {...props} />;
                    case "Trophy Room": return <Award {...props} />;
                    default: return <BookOpenCheck {...props} />;
                  }
                };
                
                return (
                  <TiltCard key={LinkItem.Route} onClick={() => Router.push(LinkItem.Route)} className="group h-full">
                    <button type="button" className="se-quick" aria-label={`Open ${LinkItem.Label}`}>
                      <span className="se-quick-icon">
                        {renderIcon()}
                      </span>
                      <span className="se-quick-label">
                        {LinkItem.Label}
                      </span>
                    </button>
                  </TiltCard>
                );
              })}
            </div>

          </div>
        ) : null}

        {AnnouncementsQuery.data?.length ? <StudentSpotlight items={AnnouncementsQuery.data} onViewPoster={SetPosterOpen} /> : null}
        <PosterViewer item={PosterOpen} open={Boolean(PosterOpen)} onClose={() => SetPosterOpen(null)} role="student" />
      </main>
    </AppShell>
  );
}
