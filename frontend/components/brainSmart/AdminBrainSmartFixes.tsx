"use client";

/* 2026-12-11 (Brain Smart, phase 6): fixing an activity students already
   have (the client's F7). Correct: change its answer or explanation; every
   student's copy and every marked round of it is marked again. Void: new
   students never get it, and optionally withdraw it from those who have it
   (it stops counting and can't be played). Both need a reason and are
   recorded. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, CheckCircle2, Loader2, PencilLine, Undo2 } from "lucide-react";
import { useEffect, useState } from "react";

import { AnswerText } from "@/components/brainSmart/AnswerControls";
import { ErrorState } from "@/components/common/ErrorState";
import { PaymentsDialog } from "@/components/payments/PaymentsUi";
import { apiErrorMessage } from "@/lib/api";
import type { BrainSmartField } from "@/lib/api/brainSmart";
import {
  correctBrainSmartItem,
  getBrainSmartItemImpact,
  withdrawBrainSmartItem,
  type BrainSmartItemImpact,
  type BrainSmartReviewItem,
} from "@/lib/api/brainSmartAdmin";
import { Plural } from "@/lib/plural";

const KEY = ["admin", "brain-smart"] as const;

function IndiaTime(Iso: string | null) {
  if (!Iso) return "";
  return new Date(Iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });
}

function useImpact(ItemId: string | null) {
  return useQuery({ queryKey: [...KEY, "impact", ItemId], queryFn: () => getBrainSmartItemImpact(ItemId as string), enabled: Boolean(ItemId) });
}

function ImpactLine({ Impact }: { Impact: BrainSmartItemImpact | undefined }) {
  if (!Impact) return <p className="ad-rw-hint">Checking who has it…</p>;
  if (!Impact.students) return <p className="ad-rw-hint">No student has this activity yet.</p>;
  return (
    <p className="ad-rw-notice">
      {Plural(Impact.students, "student")} {Impact.students === 1 ? "has" : "have"} it: {Plural(Impact.scored, "first score")} and {Plural(Impact.practice, "practice round")}.
    </p>
  );
}

function History({ Impact }: { Impact: BrainSmartItemImpact | undefined }) {
  if (!Impact?.history.length) return null;
  return (
    <details className="ad-bs-history">
      <summary>Earlier changes ({Impact.history.length})</summary>
      <ul>
        {Impact.history.map((Row, Index) => (
          <li key={Index}>
            <b>{Row.action === "ITEM_CORRECTED" ? "Corrected" : "Withdrawn"}</b> by {Row.by}, {IndiaTime(Row.at)}: {Row.reason}
          </li>
        ))}
      </ul>
    </details>
  );
}

// ---------- the answer editors ----------------------------------------------------------

function AnswerEditor({ Field, Value, OnChange }: { Field: BrainSmartField; Value: unknown; OnChange: (Next: unknown) => void }) {
  if (Field.type === "integer") {
    return (
      <input
        className="math-input max-w-[160px]"
        inputMode="numeric"
        value={Value === null || Value === undefined ? "" : String(Value)}
        onChange={(Event) => OnChange(Event.target.value.replace(/[^\d-]/g, "").slice(0, 4))}
        aria-label={Field.prompt}
      />
    );
  }
  if (Field.type === "single_choice") {
    return (
      <select className="math-select" value={String(Value ?? "")} onChange={(Event) => OnChange(Event.target.value)} aria-label={Field.prompt}>
        {(Field.options ?? []).map((Option) => <option key={Option.id} value={Option.id}>{Option.id} · {Option.label}</option>)}
      </select>
    );
  }
  if (Field.type === "ordered_tokens") {
    const Picked = Array.isArray(Value) ? (Value as string[]) : [];
    const Length = Field.length ?? 0;
    return (
      <div className="grid gap-2">
        <p className="ad-bs-order">{Picked.length ? AnswerText(Field, Picked) : "Tap the pieces in the right order."}</p>
        <div className="flex flex-wrap gap-2">
          {(Field.tokens ?? []).map((Token) => (
            <button key={Token.id} type="button" className="ad-rw-quick" disabled={Picked.length >= Length} onClick={() => OnChange([...Picked, Token.id])}>{Token.label}</button>
          ))}
          <button type="button" className="ad-rw-quick" disabled={!Picked.length} onClick={() => OnChange(Picked.slice(0, -1))}><Undo2 size={14} aria-hidden="true" /> Undo</button>
        </div>
        <span className="ad-rw-hint">{Picked.length} of {Length} placed</span>
      </div>
    );
  }
  if (Field.type === "short_text") {
    const Lines = Array.isArray(Value) ? (Value as string[]).join("\n") : String(Value ?? "");
    return (
      <label className="grid gap-1">
        <textarea className="math-input min-h-[80px]" value={Lines} onChange={(Event) => OnChange(Event.target.value.split("\n"))} aria-label={Field.prompt} />
        <span className="ad-rw-hint">One accepted answer per line.</span>
      </label>
    );
  }
  return <p className="ad-rw-hint">This kind of answer can&apos;t be changed here.</p>;
}

function Ready(Field: BrainSmartField, Value: unknown) {
  if (Field.type === "integer") return /^-?\d+$/.test(String(Value ?? ""));
  if (Field.type === "ordered_tokens") return Array.isArray(Value) && Value.length === (Field.length ?? 0);
  if (Field.type === "short_text") return Array.isArray(Value) && Value.some((Line) => String(Line).trim());
  return Value !== null && Value !== undefined && Value !== "";
}

function ForServer(Field: BrainSmartField, Value: unknown) {
  if (Field.type === "integer") return Number(Value);
  if (Field.type === "short_text") return (Value as string[]).map((Line) => Line.trim()).filter(Boolean);
  return Value;
}

// ---------- Correct ---------------------------------------------------------------------

export function CorrectDialog({ item, onClose }: { item: BrainSmartReviewItem | null; onClose: () => void }) {
  const Client = useQueryClient();
  const Impact = useImpact(item?.itemId ?? null);
  const [Answers, SetAnswers] = useState<Record<string, unknown>>({});
  const [Feedback, SetFeedback] = useState("");
  const [Reason, SetReason] = useState("");
  useEffect(() => {
    SetAnswers(item ? { ...item.answers } : {});
    SetFeedback(item?.feedback ?? "");
    SetReason("");
  }, [item]);
  const Save = useMutation({
    mutationFn: () => {
      const Fields = item?.fields ?? [];
      const Body: Record<string, unknown> = {};
      for (const Field of Fields) Body[Field.id] = ForServer(Field, Answers[Field.id]);
      return correctBrainSmartItem(item!.itemId, { answers: Body, feedback: Feedback.trim() || null, reason: Reason.trim() });
    },
    onSuccess: () => Client.invalidateQueries({ queryKey: KEY }),
  });
  const Close = () => {
    Save.reset();
    onClose();
  };
  const AllReady = Boolean(item) && (item?.fields ?? []).every((Field) => Ready(Field, Answers[Field.id])) && Reason.trim().length >= 5;
  const Done = Save.data;

  return (
    <PaymentsDialog
      open={Boolean(item)}
      wide
      title="Correct This Activity"
      kicker={item ? `${item.band} · Lesson ${item.lessonNumber} · DPS ${item.sheet} · ${item.title}` : undefined}
      onClose={Close}
      footer={
        Done ? (
          <div className="flex flex-wrap justify-end gap-2"><button type="button" className="math-button-primary" onClick={Close}>Done</button></div>
        ) : (
          <div className="flex flex-wrap justify-end gap-2">
            <button type="button" className="math-button-secondary" onClick={Close}>Cancel</button>
            <button type="button" className="math-button-primary" disabled={!AllReady || Save.isPending} onClick={() => Save.mutate()}>
              {Save.isPending ? <Loader2 size={16} className="animate-spin" /> : <PencilLine size={16} />} Save And Mark Again
            </button>
          </div>
        )
      }
    >
      {item ? (
        <div className="grid gap-4">
          {Done ? (
            <p className="ad-rw-notice is-good">
              <CheckCircle2 size={16} aria-hidden="true" /> Saved. {Plural(Done.remarked, "round")} marked again for {Plural(Done.assignments, "student")}
              {Done.scoresChanged ? `; ${Plural(Done.scoresChanged, "first score")} changed (${Done.scoresUp} up, ${Done.scoresDown} down).` : "; no first score changed."}
            </p>
          ) : (
            <>
              <p className="ad-rw-desc">The new answer applies to everyone: each student&apos;s copy of this activity and every round of it already marked is marked again, so scores can go up or down. New students get the corrected activity.</p>
              <ImpactLine Impact={Impact.data} />
              {item.fields.map((Field) => (
                <div key={Field.id} className="grid gap-2">
                  <span className="ad-rw-label">{Field.prompt}</span>
                  <span className="ad-rw-hint">Now: {AnswerText(Field, item.answers[Field.id])}</span>
                  <AnswerEditor Field={Field} Value={Answers[Field.id]} OnChange={(Next) => SetAnswers((Before) => ({ ...Before, [Field.id]: Next }))} />
                </div>
              ))}
              <label className="grid gap-2">
                <span className="ad-rw-label">Explanation students see</span>
                <textarea className="math-input min-h-[72px]" maxLength={400} value={Feedback} onChange={(Event) => SetFeedback(Event.target.value)} />
              </label>
              <label className="grid gap-2">
                <span className="ad-rw-label">Reason</span>
                <textarea className="math-input min-h-[64px]" maxLength={300} value={Reason} onChange={(Event) => SetReason(Event.target.value)} placeholder="What was wrong" />
                <span className="ad-rw-hint">At least 5 characters. Kept with the change.</span>
              </label>
              {Save.error ? <ErrorState message={apiErrorMessage(Save.error)} /> : null}
              <History Impact={Impact.data} />
            </>
          )}
        </div>
      ) : null}
    </PaymentsDialog>
  );
}

// ---------- Void / Withdraw ----------------------------------------------------------------

const VOID_REASONS = ["The answer key is wrong", "The picture doesn't match the question", "Too hard for this level"];

export function VoidDialog({ item, busy, onClose, onVoid }: { item: BrainSmartReviewItem | null; busy: boolean; onClose: () => void; onVoid: (Note: string) => void }) {
  const Client = useQueryClient();
  const Impact = useImpact(item?.itemId ?? null);
  const [Reason, SetReason] = useState("");
  const [Withdraw, SetWithdraw] = useState(false);
  const AlreadyVoid = item?.reviewStatus === "VOID";
  useEffect(() => {
    SetReason(AlreadyVoid ? item?.reviewNote ?? "" : "");
    SetWithdraw(Boolean(AlreadyVoid));
  }, [item, AlreadyVoid]);
  const Pull = useMutation({
    mutationFn: () => withdrawBrainSmartItem(item!.itemId, Reason.trim()),
    onSuccess: () => Client.invalidateQueries({ queryKey: KEY }),
  });
  const Close = () => {
    Pull.reset();
    onClose();
  };
  const Ok = Reason.trim().length >= 5;
  const Students = Impact.data?.students ?? 0;
  const Done = Pull.data;

  return (
    <PaymentsDialog
      open={Boolean(item)}
      title={AlreadyVoid ? "Withdraw From Students" : "Void This Activity"}
      kicker={item ? `${item.band} · Lesson ${item.lessonNumber} · DPS ${item.sheet}` : undefined}
      onClose={Close}
      footer={
        Done ? (
          <div className="flex flex-wrap justify-end gap-2"><button type="button" className="math-button-primary" onClick={Close}>Done</button></div>
        ) : (
          <div className="flex flex-wrap justify-end gap-2">
            <button type="button" className="math-button-secondary" onClick={Close}>Keep It</button>
            <button
              type="button"
              className="math-button-primary ad-rw-danger"
              disabled={busy || Pull.isPending || !Ok || (AlreadyVoid && !Students)}
              onClick={() => (Withdraw && Students ? Pull.mutate() : onVoid(Reason.trim()))}
            >
              {busy || Pull.isPending ? <Loader2 size={16} className="animate-spin" /> : <Ban size={16} />} {Withdraw && Students ? "Void And Withdraw" : "Void Activity"}
            </button>
          </div>
        )
      }
    >
      <div className="grid gap-4">
        {Done ? (
          <p className="ad-rw-notice is-good"><CheckCircle2 size={16} aria-hidden="true" /> Withdrawn from {Plural(Done.students, "student")}{Done.openRoundsClosed ? `; ${Plural(Done.openRoundsClosed, "round")} being played was closed` : ""}. It no longer counts anywhere.</p>
        ) : (
          <>
            <p className="ad-rw-desc">A void activity is never given to a new student.</p>
            <ImpactLine Impact={Impact.data} />
            {Students ? (
              <label className="ad-bs-check">
                <input type="checkbox" className="ad-rw-check" checked={Withdraw} disabled={AlreadyVoid} onChange={(Event) => SetWithdraw(Event.target.checked)} />
                <span>
                  <b>Also withdraw it from the {Students === 1 ? "student who has it" : `${Students} students who have it`}.</b> It shows as taken out, can&apos;t be played, and leaves every count and report. Their rounds are kept on record. To fix a wrong answer instead, use Correct.
                </span>
              </label>
            ) : null}
            {!AlreadyVoid ? (
              <div className="flex flex-wrap gap-2" role="group" aria-label="Quick reasons">
                {VOID_REASONS.map((Text) => (
                  <button key={Text} type="button" className={`ad-rw-quick ${Reason === Text ? "is-on" : ""}`} onClick={() => SetReason(Text)}>{Text}</button>
                ))}
              </div>
            ) : null}
            <label className="grid gap-2">
              <span className="ad-rw-label">Reason</span>
              <textarea className="math-input min-h-[88px]" maxLength={300} value={Reason} onChange={(Event) => SetReason(Event.target.value)} placeholder="What is wrong with it" />
              <span className="ad-rw-hint">{Ok ? `${Reason.length} / 300` : "At least 5 characters."}</span>
            </label>
            {Pull.error ? <ErrorState message={apiErrorMessage(Pull.error)} /> : null}
            <History Impact={Impact.data} />
          </>
        )}
      </div>
    </PaymentsDialog>
  );
}
