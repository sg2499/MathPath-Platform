"use client";

// 2026-12-14 (Shailesh): an assessment assigned to the student shows on the
// dashboard the moment they log in, beside the fees pill, so it is never
// only reachable through the Assessments page.

import Link from "next/link";
import { CalendarClock, ChevronRight } from "lucide-react";
import { AssessmentNowMs, AssessmentStartAtMs, FormatAssessmentClock, FormatAssessmentSchedule } from "@/lib/assessmentSchedule";

type AssessmentLike = Record<string, any>;

const FINISHED = new Set(["COMPLETED", "CLEARED", "NEEDS_RE_ATTEMPT", "REATTEMPT_AVAILABLE"]);

export function unfinishedAssessments(Rows: AssessmentLike[]): AssessmentLike[] {
  return Rows.filter((Row) => Row && !FINISHED.has(String(Row.status || "").toUpperCase())).sort(
    (A, B) => (AssessmentStartAtMs(A) ?? 0) - (AssessmentStartAtMs(B) ?? 0),
  );
}

function istDayKey(Ms: number) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date(Ms));
}

/** True when the assessment is open now, or set for today (India time). */
export function assessmentIsForToday(Row: AssessmentLike): boolean {
  const StartMs = AssessmentStartAtMs(Row);
  if (StartMs == null) return true;
  const NowMs = AssessmentNowMs();
  return StartMs <= NowMs || istDayKey(StartMs) === istDayKey(NowMs);
}

export function assessmentWhenText(Row: AssessmentLike): string {
  const OnPaper = String(Row.sittingMode || "").toUpperCase() === "PAPER";
  const Status = String(Row.status || "").toUpperCase();
  if (Status === "IN_PROGRESS") return "in progress";
  const StartMs = AssessmentStartAtMs(Row);
  if (StartMs == null) return OnPaper ? "on paper in class" : "open now";
  if (StartMs <= AssessmentNowMs()) return OnPaper ? "on paper in class" : "open now";
  const Prefix = OnPaper ? "in class" : "";
  const When = assessmentIsForToday(Row) ? `today, ${FormatAssessmentClock(Row.scheduledStartAt)}` : FormatAssessmentSchedule(Row.scheduledStartAt);
  return `${Prefix ? `${Prefix} ` : ""}${When}`;
}

/** An assessment being written, or starting within a quarter of an hour (or that
 *  started in the last two): nothing should open over the lobby then. */
export function assessmentNeedsFocusNow(Rows: AssessmentLike[]): boolean {
  const NowMs = AssessmentNowMs();
  return unfinishedAssessments(Rows).some((Row) => {
    if (String(Row.status || "").toUpperCase() === "IN_PROGRESS") return true;
    const StartMs = AssessmentStartAtMs(Row);
    return StartMs != null && StartMs - NowMs <= 15 * 60_000 && NowMs - StartMs <= 2 * 60 * 60_000;
  });
}

export function assessmentLink(Row: AssessmentLike): string {
  const Id = Row.assessmentAssignmentId || Row.assignmentId;
  return Id ? `/student/assessments?assignmentId=${encodeURIComponent(String(Id))}` : "/student/assessments";
}

export function StudentAssessmentPill({ Rows }: { Rows: AssessmentLike[] }) {
  const Open = unfinishedAssessments(Rows);
  if (!Open.length) return null;
  const Next = Open[0];
  const Title = String(Next.title || Next.assessmentTitle || "Assessment");
  const When = assessmentWhenText(Next);
  const More = Open.length - 1;
  return (
    <Link
      href={assessmentLink(Next)}
      className="group mt-1 inline-flex w-fit max-w-full items-center gap-2.5 rounded-full border border-blue-200 bg-blue-50 py-1.5 pl-1.5 pr-3 text-sm transition hover:-translate-y-0.5 hover:shadow-md focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-200 dark:border-blue-900/60 dark:bg-blue-950/30 dark:focus-visible:ring-blue-900"
      aria-label={`Assessment: ${Title}, ${When}${More > 0 ? `, and ${More} more` : ""}. Open Assessments.`}
    >
      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-blue-600 text-white">
        <CalendarClock size={15} />
      </span>
      <span className="min-w-0 truncate font-bold text-slate-700 dark:text-slate-200">
        <span className="font-black text-slate-950 dark:text-white">{Title}</span>
        <span className="text-slate-500 dark:text-slate-400"> · {When}{More > 0 ? ` · +${More} more` : ""}</span>
      </span>
      <span className="inline-flex shrink-0 items-center gap-0.5 font-black text-blue-700 dark:text-blue-300">
        Open
        <ChevronRight size={16} className="transition group-hover:translate-x-0.5" />
      </span>
    </Link>
  );
}
