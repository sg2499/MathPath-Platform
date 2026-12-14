"use client";

import type { Assignment } from "@/types/assignment";
import {
  ArrowRight,
  Clock3,
  ClipboardList,
  FileCheck2,
  Lock,
  PlayCircle,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { InitCaps } from "@/lib/initCaps";
import { parseMathPathDate } from "@/lib/date";
import { type ChainTone, hasDpsChain, isChainCurrentRow, StatePill, studentPracticeAction } from "@/components/common/DetailWorkspaceViews";

// 2026-10-14: a card whose DPS has a shared state (the trackers' and Lesson
// Insights' "Approved Re-Attempt 3 Open", "Re-Attempt 1 In Progress", ...)
// shows that state and the matching button ("Start Re-Attempt 3"), so the
// student sees the same thing on every page.
function chainState(assignment: Assignment) {
  return hasDpsChain(assignment) && isChainCurrentRow(assignment) && assignment.mode !== "ASSESSMENT";
}

// 2026-12-14: a sheet assigned for a later day. "Mon, 21 Dec 2026" in India time.
export function isLockedAssignment(assignment: Assignment) {
  return assignment.status === "LOCKED" || assignment.locked === true;
}

export function opensOnLabel(value?: string | null) {
  const DateValue = parseMathPathDate(value);
  if (!DateValue) return "Opens on its scheduled day";
  const Parts: Record<string, string> = {};
  new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  })
    .formatToParts(DateValue)
    .forEach((Part) => {
      if (Part.type !== "literal") Parts[Part.type] = Part.value;
    });
  return `Opens ${Parts.weekday}, ${Parts.day} ${Parts.month} ${Parts.year}`;
}

function getAssignmentAction(assignment: Assignment) {
  const status = assignment.status;
  if (isLockedAssignment(assignment)) {
    return {
      label: opensOnLabel(assignment.availableFrom),
      href: "",
      disabled: true,
      icon: Lock,
    };
  }
  const ChainAction = chainState(assignment) ? studentPracticeAction(assignment) : null;

  if (status === "NOT_STARTED" || status === "REATTEMPT_AVAILABLE") {
    return {
      label: ChainAction ? ChainAction.label : status === "REATTEMPT_AVAILABLE" ? "Start Re-Attempt" : assignment.mode === "ASSESSMENT" ? "Start Assessment" : "Start Practice",
      href: `/student/dps/${assignment.dpsId}?assignmentId=${assignment.assignmentId}`,
      disabled: false,
      icon: PlayCircle,
    };
  }

  if (status === "IN_PROGRESS") {
    return {
      label: ChainAction ? ChainAction.label : "Resume Practice",
      href: assignment.attemptId
        ? `/student/attempt/${assignment.attemptId}`
        : `/student/dps/${assignment.dpsId}?assignmentId=${assignment.assignmentId}`,
      disabled: false,
      icon: RotateCcw,
    };
  }

  if (status === "SUBMITTED" || status === "AUTO_SUBMITTED") {
    return {
      label: "View Result",
      href: assignment.attemptId ? `/student/result/${assignment.attemptId}` : "",
      disabled: !assignment.attemptId,
      icon: FileCheck2,
    };
  }

  return {
    label: "Open",
    href: `/student/dps/${assignment.dpsId}?assignmentId=${assignment.assignmentId}`,
    disabled: false,
    icon: ArrowRight,
  };
}

function getStatusStyle(status: string) {
  if (status === "NOT_STARTED") return "bg-blue-50 text-blue-700 border-blue-200";
  if (status === "IN_PROGRESS") return "bg-amber-50 text-amber-700 border-amber-200";
  if (status === "SUBMITTED") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (status === "AUTO_SUBMITTED") return "bg-rose-50 text-rose-700 border-rose-200";
  if (status === "REATTEMPT_AVAILABLE") return "bg-violet-50 text-violet-700 border-violet-200";
  return "bg-slate-50 text-slate-700 border-slate-200";
}

export function AssignmentCard({ assignment }: { assignment: Assignment }) {
  const router = useRouter();
  const action = getAssignmentAction(assignment);
  const ActionIcon = action.icon;
  const Locked = isLockedAssignment(assignment);

  function handleClick() {
    if (action.disabled || !action.href) return;
    router.push(action.href);
  }

  return (
    <div
      className={`math-card flex h-full flex-col overflow-hidden p-5 sm:p-6 bg-white/40 dark:bg-slate-900/40 border border-white/50 dark:border-white/10 backdrop-blur-2xl shadow-[0_8px_30px_rgb(0,0,0,0.04)] transition-all duration-500 relative group ${Locked ? "mp-assignment-locked" : "math-card-hover hover:shadow-[0_20px_50px_rgba(0,0,0,0.1)] hover:-translate-y-1"}`}
      aria-disabled={Locked || undefined}
    >
      <div className="absolute inset-0 bg-gradient-to-br from-white/30 to-transparent dark:from-white/5 dark:to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-500 pointer-events-none" />
      <div className="relative z-10 flex flex-1 flex-col">
        {/* 2026-10 (platform rule): the status sits on the top row with the
            mode chip, so the title and the sheet's description run the full
            width of the card (they wrapped in a column beside the status
            while the space under it stayed empty). */}
        <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="inline-flex items-center gap-2 rounded-full bg-blue-50 px-3 py-1 text-xs font-black uppercase tracking-[0.18em] text-blue-700">
              <Sparkles size={12} />
              {InitCaps(assignment.mode === "ASSESSMENT" ? "ASSESSMENT" : assignment.mode)}
            </div>

          {Locked ? (
            <span className="math-badge w-fit shrink-0 border-slate-200 bg-slate-100 text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
              <Lock size={12} aria-hidden="true" /> Locked
            </span>
          ) : chainState(assignment) && assignment.chainRowLabel ? (
            <span className="w-fit shrink-0">
              <StatePill tone={(assignment.chainRowTone || "slate") as ChainTone}>{assignment.chainRowLabel}</StatePill>
            </span>
          ) : (
            <span className={`math-badge w-fit ${getStatusStyle(assignment.status)}`}>
              {InitCaps(assignment.status)}
            </span>
          )}
        </div>

        <div>
            <h3 className="se-card-title mt-4 text-xl font-black text-slate-950 dark:text-white sm:text-2xl">
              {assignment.title}
            </h3>

            <p className="mt-2 text-sm font-semibold text-slate-700 dark:text-slate-200 sm:text-base">
              Lesson {assignment.lessonNumber} · DPS {assignment.dpsNumber}
            </p>

            <p className="mt-1 text-sm leading-6 text-slate-500 dark:text-slate-400">
              {assignment.dpsTitle}
            </p>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-3">
          <div className="rounded-2xl bg-white/60 p-4 dark:bg-slate-900/70 border border-white/50 dark:border-white/5 shadow-sm">
            <span className="inline-flex items-center gap-2 text-sm font-semibold text-slate-500 dark:text-slate-400">
              <ClipboardList size={16} /> Questions
            </span>
            <p className="mt-2 text-2xl font-black text-slate-900 dark:text-white">
              {assignment.questionCount}
            </p>
          </div>

          <div className="rounded-2xl bg-white/60 p-4 dark:bg-slate-900/70 border border-white/50 dark:border-white/5 shadow-sm">
            <span className="inline-flex items-center gap-2 text-sm font-semibold text-slate-500 dark:text-slate-400">
              <Clock3 size={16} /> Duration
            </span>
            <p className="mt-2 text-2xl font-black text-slate-900 dark:text-white">
              {Math.floor(assignment.durationSeconds / 60)} min
            </p>
          </div>

          <div className="rounded-2xl bg-white/60 p-4 dark:bg-slate-900/70 border border-white/50 dark:border-white/5 shadow-sm">
            <span className="inline-flex items-center gap-2 text-sm font-semibold text-slate-500 dark:text-slate-400">
              <Sparkles size={16} /> Level
            </span>
            <p className="mt-2 text-lg font-black text-slate-900 dark:text-white">
              {assignment.levelCode}
            </p>
          </div>
        </div>
      </div>

      <button
        className={`mt-6 w-full ${
          action.disabled
            ? "math-button-secondary opacity-70"
            : action.label === "View Result"
              ? "math-role-action-button px-4 py-3 text-sm"
              : "math-button-primary"
        }`}
        onClick={handleClick}
        disabled={action.disabled}
        style={{ position: 'relative', zIndex: 10 }}
      >
        <ActionIcon size={18} />
        {action.label}
      </button>
    </div>
  );
}
