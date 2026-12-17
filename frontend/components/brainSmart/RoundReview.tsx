"use client";

/* 2026-12-11 (Brain Smart, phases 4 and 6): one student's round: the first
   score with the answers next to the right ones, practice rounds, the
   history, the pack's video for staff, and a reset with a reason (the
   client's E1, E2). Shared by the teacher page and the admin Results tab;
   the caller passes how to load and reset. Styles: .bs-rv-* in
   app/globals.css (they follow the admin or teacher colours). */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Loader2, RotateCcw, XCircle } from "lucide-react";
import { useState } from "react";

import { AnswerText } from "@/components/brainSmart/AnswerControls";
import { VideoClip, useBrainSmartVideos } from "@/components/brainSmart/VideoLibrary";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PaymentsDialog } from "@/components/payments/PaymentsUi";
import { formatMathPathDate, formatMathPathDateTimeCompact } from "@/lib/date";
import { apiErrorMessage } from "@/lib/api";
import type { BrainSmartStatus } from "@/lib/api/brainSmart";
import { HasVideo } from "@/lib/api/brainSmartStaff";
import type { TeacherBrainSmartAnswers, TeacherBrainSmartAttempt, TeacherBrainSmartRoundDetail } from "@/lib/api/brainSmartTeacher";
import { RoundLength } from "@/lib/brainSmartTime";

export const STATUS_TEXT: Record<BrainSmartStatus, string> = {
  LOCKED: "Locked",
  BEFORE_START: "Done before Brain Smart started",
  READY: "Not played",
  IN_PROGRESS: "Playing now",
  INTERRUPTED: "Stopped early",
  DONE: "Done",
  PAUSED: "Paused",
  WITHDRAWN: "Withdrawn",
};

// The platform's own date forms: "11 Dec, 2:17 PM" (the year only when it is
// not this year), or "11 Dec 2026" without the time.
export function IndiaTime(Iso: string | null | undefined, WithTime = true) {
  if (!Iso) return "";
  return WithTime ? formatMathPathDateTimeCompact(Iso) : formatMathPathDate(Iso);
}

export const Score = (Points: number | null | undefined, Max: number) => `${Number(Points ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 1 })} / ${Max}`;

export function StatusChip({ status, finishReason }: { status: BrainSmartStatus; finishReason?: string | null }) {
  const Tone = status === "DONE" ? (finishReason === "INTERRUPTED" ? "warn" : "good") : status === "INTERRUPTED" || status === "IN_PROGRESS" ? "warn" : status === "READY" ? "ready" : status === "WITHDRAWN" ? "bad" : "mute";
  const Text = status === "DONE" && finishReason === "INTERRUPTED" ? "Done · stopped early" : status === "DONE" && finishReason === "TIME_UP" ? "Done · time ran out" : STATUS_TEXT[status];
  return <span className={`bs-rv-chip is-${Tone}`}>{Text}</span>;
}

function Answers({ Data }: { Data: TeacherBrainSmartAnswers }) {
  return (
    <div className="grid gap-3">
      <ul className="bs-rv-answers">
        {Data.fields.map(({ field, given, correct, right }) => (
          <li key={field.id} className={right ? "is-right" : "is-wrong"}>
            <p className="bs-rv-answer-prompt">{field.prompt}</p>
            <p className="bs-rv-answer-row">
              {right ? <CheckCircle2 size={15} aria-hidden="true" /> : <XCircle size={15} aria-hidden="true" />}
              <span><b>Answered:</b> {AnswerText(field, given)}</span>
            </p>
            {!right ? (
              <p className="bs-rv-answer-row is-correct">
                <CheckCircle2 size={15} aria-hidden="true" />
                <span><b>Correct:</b> {AnswerText(field, field.type === "short_text" && Array.isArray(correct) ? correct[0] : correct)}</span>
              </p>
            ) : null}
          </li>
        ))}
      </ul>
      {Data.feedback ? <p className="bs-rv-feedback"><b>Explanation:</b> {Data.feedback}</p> : null}
    </div>
  );
}

function AttemptText(Row: TeacherBrainSmartAttempt) {
  const What = Row.kind === "PRACTICE" ? "Practice" : "Scored try";
  if (Row.status === "VOID") return `${What}, set aside${Row.points !== null ? ` (${Score(Row.points, Row.maxPoints)})` : ""}${Row.voidReason ? `: ${Row.voidReason.replace(/^Reset: /, "reset, ")}` : ""}`;
  if (Row.status === "INTERRUPTED") return `${What}, stopped before the end; a fresh restart was given`;
  if (Row.status === "IN_PROGRESS") return `${What}, playing now`;
  const How = Row.finishReason === "TIME_UP" ? "time ran out" : Row.finishReason === "INTERRUPTED" ? "stopped again, marked as it stood" : "submitted";
  return `${What}, ${Score(Row.points, Row.maxPoints)}, ${How}`;
}

const QUICK_REASONS = ["The app closed or froze mid-round", "Another child played this round", "The internet dropped during the round"];

export function RoundReviewDialog({
  AssignmentId,
  Name,
  QueryKey,
  Load,
  ResetRound,
  OnChanged,
  OnClose,
  ResetNote = "Admins can see it.",
}: {
  AssignmentId: string | null;
  Name: string;
  QueryKey: readonly unknown[];
  Load: (Id: string) => Promise<TeacherBrainSmartRoundDetail>;
  ResetRound: (Id: string, Reason: string) => Promise<TeacherBrainSmartRoundDetail>;
  OnChanged: () => void;
  OnClose: () => void;
  ResetNote?: string;
}) {
  const Client = useQueryClient();
  const Videos = useBrainSmartVideos();
  const Round = useQuery({ queryKey: [...QueryKey, "round", AssignmentId], queryFn: () => Load(AssignmentId as string), enabled: Boolean(AssignmentId) });
  const [Resetting, SetResetting] = useState(false);
  const [Reason, SetReason] = useState("");
  const [Done, SetDone] = useState(false);
  const Reset = useMutation({
    mutationFn: () => ResetRound(AssignmentId as string, Reason.trim()),
    onSuccess: (Data) => {
      Client.setQueryData([...QueryKey, "round", AssignmentId], Data);
      OnChanged();
      SetResetting(false);
      SetReason("");
      SetDone(true);
    },
  });
  const Close = () => {
    SetResetting(false);
    SetReason("");
    SetDone(false);
    Reset.reset();
    OnClose();
  };
  const Data = Round.data;
  const Ready = Reason.trim().length >= 5;

  return (
    <PaymentsDialog
      open={Boolean(AssignmentId)}
      wide
      title={Data ? Data.title : "Brain Smart"}
      kicker={Data ? `${Data.levelCode} · Lesson ${Data.lessonNumber} · DPS ${Data.dpsNumber}` : undefined}
      onClose={Close}
      footer={
        Resetting ? (
          <div className="bs-rv-foot flex flex-wrap justify-end gap-2">
            <button type="button" className="math-button-secondary" onClick={() => SetResetting(false)}>Keep It</button>
            <button type="button" className="math-button-primary" disabled={!Ready || Reset.isPending} onClick={() => Reset.mutate()}>
              {Reset.isPending ? <Loader2 size={16} className="animate-spin" /> : <RotateCcw size={16} />} Reset Round
            </button>
          </div>
        ) : (
          <div className="bs-rv-foot flex flex-wrap justify-end gap-2">
            {Data?.canReset ? <button type="button" className="math-button-secondary" onClick={() => { SetResetting(true); SetDone(false); }}><RotateCcw size={16} /> Reset Round</button> : null}
            <button type="button" className="math-button-primary" onClick={Close}>Done</button>
          </div>
        )
      }
    >
      {Round.isLoading ? <LoadingState label="Loading" /> : Round.error || !Data ? <ErrorState message={apiErrorMessage(Round.error)} /> : (
        <div className="bs-rv grid gap-5">
          {Done ? <p className="bs-rv-notice is-good"><CheckCircle2 size={16} aria-hidden="true" /> Reset. {Name} can play this round again, and that try is the one that counts.</p> : null}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <StatusChip status={Data.status} finishReason={Data.counted?.finishReason} />
            <span className="bs-rv-sub">{Data.skill ? `${Data.skill} · ` : ""}{RoundLength(Data.durationSeconds)} · unlocked {IndiaTime(Data.unlockedAt, false)}</span>
          </div>
          {Data.withdrawnReason ? <p className="bs-rv-notice is-warn">MathPath withdrew this activity: {Data.withdrawnReason}. It no longer counts and can&apos;t be played.</p> : null}

          {Resetting ? (
            <div className="grid gap-3">
              <p className="bs-rv-text">
                {Name}&apos;s {Data.counted ? `first score of ${Score(Data.counted.points, Data.counted.maxPoints)} is set aside, kept on record,` : "unfinished round is set aside"} and they can play this round again for a score. Their practice rounds stay. Use this when they couldn&apos;t play it properly.
              </p>
              <div className="flex flex-wrap gap-2" role="group" aria-label="Quick reasons">
                {QUICK_REASONS.map((Text) => <button key={Text} type="button" className={`bs-rv-pill ${Reason === Text ? "is-on" : ""}`} onClick={() => SetReason(Text)}>{Text}</button>)}
              </div>
              <label className="grid gap-2">
                <span className="bs-rv-label">Reason</span>
                <textarea className="math-input min-h-[88px]" maxLength={300} value={Reason} onChange={(Event) => SetReason(Event.target.value)} placeholder="What happened" />
                <span className="bs-rv-sub">{Ready ? `${Reason.length} / 300` : `At least 5 characters. ${ResetNote}`}</span>
              </label>
              {Reset.error ? <ErrorState message={apiErrorMessage(Reset.error)} /> : null}
            </div>
          ) : (
            <>
              {Data.counted ? (
                <section className="grid gap-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h3 className="bs-rv-h3">First Score</h3>
                    <span className="bs-rv-big">{Score(Data.counted.points, Data.counted.maxPoints)}<small>{Data.counted.finishedAt ? ` · ${IndiaTime(Data.counted.finishedAt)}` : ""}</small></span>
                  </div>
                  <Answers Data={Data.counted} />
                </section>
              ) : (
                <p className="bs-rv-text">{Data.status === "READY" ? `${Name} hasn't played this round yet. Answers show here once they have.` : Data.status === "INTERRUPTED" ? `${Name}'s round stopped before the end. They can start it once more by themselves; after that it needs a reset.` : Data.status === "IN_PROGRESS" ? `${Name} is playing this round now.` : "No score yet."}</p>
              )}

              {Data.practice.length ? (
                <details className="bs-rv-more">
                  <summary>Practice rounds ({Data.practiceCount})</summary>
                  <div className="grid gap-4 pt-3">
                    {Data.practice.slice().reverse().map((Row) => (
                      <div key={Row.attemptId} className="grid gap-2">
                        <p className="bs-rv-sub">{IndiaTime(Row.finishedAt)} · {Score(Row.points, Row.maxPoints)}</p>
                        <Answers Data={Row} />
                      </div>
                    ))}
                  </div>
                </details>
              ) : null}

              {Data.attempts.length ? (
                <details className="bs-rv-more" open={Data.resets.length > 0 || Data.attempts.some((Row) => Row.status !== "MARKED")}>
                  <summary>History</summary>
                  <ol className="bs-rv-history">
                    {Data.attempts.map((Row) => (
                      <li key={Row.attemptId} className={`is-${Row.status.toLowerCase()}`}>
                        <span className="bs-rv-sub">{IndiaTime(Row.finishedAt || Row.startedAt)}</span>
                        <span>{AttemptText(Row)}</span>
                      </li>
                    ))}
                  </ol>
                  {Data.resets.length ? (
                    <ul className="bs-rv-resets">
                      {Data.resets.map((Row, Index) => <li key={Index}><RotateCcw size={13} aria-hidden="true" /> Reset by {Row.by}, {IndiaTime(Row.at)}: {Row.reason}</li>)}
                    </ul>
                  ) : null}
                </details>
              ) : null}
              {HasVideo(Videos.data, Data.band, Data.lessonNumber, Data.dpsNumber, Data.format ?? "") ? (
                <VideoClip key={Data.assignmentId} Band={Data.band} Lesson={Data.lessonNumber} Sheet={Data.dpsNumber} Label="Watch this activity's video" />
              ) : null}
              <p className="bs-rv-sub">Activity {Data.challengeId} · content {Data.bandLabel && Data.bandLabel !== Data.band ? `${Data.bandLabel} (${Data.band})` : Data.band} {Data.version}</p>
            </>
          )}
        </div>
      )}
    </PaymentsDialog>
  );
}
