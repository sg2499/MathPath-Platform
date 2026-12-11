"use client";

/* 2026-12-11 (Brain Smart, phase 8): Content Review › Practice library.
   The A to Z and science questions of one content level, grouped by set,
   each with its accepted answers, hint and explanation. Like activities,
   nothing reaches students until it is approved; void needs a reason. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, CheckCircle2, Lightbulb, Loader2, RotateCcw, ShieldCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { AnswerText } from "@/components/brainSmart/AnswerControls";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PaymentsDialog } from "@/components/payments/PaymentsUi";
import { apiErrorMessage } from "@/lib/api";
import { getPracticeReview, reviewPractice, type PracticeReviewItem } from "@/lib/api/brainSmartPractice";
import { Plural } from "@/lib/plural";

const KEY = ["admin", "brain-smart", "practice"] as const;
const STATUS_TEXT = { PENDING: "Waiting", APPROVED: "Approved", VOID: "Void" } as const;

export function PracticeReview({ band }: { band: string }) {
  const Client = useQueryClient();
  const [Version, SetVersion] = useState("");
  const [SetCode, SetSetCode] = useState("");
  const [Voiding, SetVoiding] = useState<PracticeReviewItem | null>(null);
  const [Asking, SetAsking] = useState(false);
  const [Notice, SetNotice] = useState<string | null>(null);
  const Query = useQuery({ queryKey: [...KEY, band, Version], queryFn: () => getPracticeReview(band, Version || undefined) });
  useEffect(() => { SetSetCode(""); SetNotice(null); }, [band, Version]);

  const Review = useMutation({
    mutationFn: reviewPractice,
    onSuccess: (Data, Body) => {
      SetNotice(Data.changed ? `${Plural(Data.changed, "question")} marked ${STATUS_TEXT[Body.status as keyof typeof STATUS_TEXT].toLowerCase()}.` : "Nothing to change.");
      Client.invalidateQueries({ queryKey: KEY });
    },
  });

  const Items = Query.data?.items ?? [];
  const Sets = useMemo(() => {
    const Out = new Map<string, { code: string; title: string; items: PracticeReviewItem[] }>();
    for (const Item of Items) {
      if (!Out.has(Item.set)) Out.set(Item.set, { code: Item.set, title: Item.setTitle, items: [] });
      Out.get(Item.set)!.items.push(Item);
    }
    return Array.from(Out.values());
  }, [Items]);
  const Open = Sets.find((S) => S.code === SetCode) || Sets[0];
  const Count = (Status: string) => Items.filter((Item) => Item.reviewStatus === Status).length;

  if (Query.isLoading) return <LoadingState label="Loading" />;
  if (Query.error || !Query.data) return <ErrorState message={apiErrorMessage(Query.error)} />;
  const Current = Query.data.version || "";

  return (
    <div className="grid gap-4">
      <div className="ad-bs-filters">
        <p className="ad-rw-sub">
          {Items.length
            ? `${band} practice: ${Plural(Items.length, "question")} · ${Count("APPROVED")} approved · ${Count("PENDING")} waiting · ${Count("VOID")} void`
            : `No practice questions for ${band}${Current ? ` in ${Current}` : ""} yet. They come with the updated pack.`}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {Query.data.versions.length > 1 ? (
            <select className="math-select ad-bs-version" value={Current} onChange={(Event) => SetVersion(Event.target.value)} aria-label="Content version">
              {Query.data.versions.map((V) => <option key={V} value={V}>{V}</option>)}
            </select>
          ) : null}
          {Count("PENDING") ? (
            <button type="button" className="math-button-primary" disabled={Review.isPending} onClick={() => SetAsking(true)}>
              <ShieldCheck size={16} /> Approve All Practice In {band}
            </button>
          ) : null}
        </div>
      </div>

      {Notice ? <p className="ad-rw-notice is-good" role="status"><CheckCircle2 size={16} aria-hidden="true" /> {Notice}</p> : null}
      {Review.error ? <ErrorState message={apiErrorMessage(Review.error)} /> : null}

      {Sets.length > 1 ? (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Practice set">
          {Sets.map((S) => (
            <button key={S.code} type="button" className={`ad-rw-quick ${Open?.code === S.code ? "is-on" : ""}`} onClick={() => SetSetCode(S.code)}>
              {S.title} ({S.items.filter((Item) => Item.reviewStatus === "APPROVED").length}/{S.items.length})
            </button>
          ))}
        </div>
      ) : null}

      {Open ? (
        <div className="ad-bs-items">
          {Open.items.map((Item) => (
            <PracticeItem
              key={Item.itemId}
              Item={Item}
              Busy={Review.isPending}
              OnApprove={() => Review.mutate({ status: "APPROVED", itemIds: [Item.itemId] })}
              OnPending={() => Review.mutate({ status: "PENDING", itemIds: [Item.itemId] })}
              OnVoid={() => SetVoiding(Item)}
            />
          ))}
        </div>
      ) : null}

      <PracticeVoidDialog
        item={Voiding}
        busy={Review.isPending}
        onClose={() => SetVoiding(null)}
        onVoid={(Note) => Review.mutate({ status: "VOID", note: Note, itemIds: [Voiding!.itemId] }, { onSuccess: () => SetVoiding(null) })}
      />
      <ConfirmDialog
        open={Asking}
        title={`Approve All Practice In ${band}?`}
        message={`${Plural(Count("PENDING"), "waiting question")} in ${band} (${Current}) will reach students at that level in the practice library. Voided ones stay void.`}
        confirmLabel="Approve All"
        onCancel={() => SetAsking(false)}
        onConfirm={() => { SetAsking(false); Review.mutate({ status: "APPROVED", version: Current, band }); }}
      />
    </div>
  );
}

function PracticeItem({ Item, Busy, OnApprove, OnPending, OnVoid }: { Item: PracticeReviewItem; Busy: boolean; OnApprove: () => void; OnPending: () => void; OnVoid: () => void }) {
  const Tone = Item.reviewStatus === "APPROVED" ? "is-collected" : Item.reviewStatus === "VOID" ? "is-rejected" : "is-unlocked";
  return (
    <article className={`ad-bs-item is-${Item.reviewStatus.toLowerCase()}`}>
      <header className="ad-bs-item-head">
        <span className="ad-bs-dps">{Item.label || Item.code.split(":").pop()}</span>
        <div className="min-w-0 flex-1">
          <p className="ad-rw-name">{Item.question.prompt}</p>
          <p className="ad-rw-sub">{Array.from(new Set([Item.setTitle, Item.topic].filter(Boolean))).join(" · ")}</p>
        </div>
        <span className={`ad-rw-chip ${Tone}`}>{STATUS_TEXT[Item.reviewStatus]}</span>
      </header>
      <dl className="ad-bs-answers">
        {(Item.question.fields || []).map((Field) => (
          <div key={Field.id}>
            <dt>{Field.type === "single_choice" ? (Field.options || []).map((O) => `${O.id} ${O.label}`).join(" · ") : "Accepted answers"}</dt>
            <dd>
              <CheckCircle2 size={14} aria-hidden="true" />{" "}
              {Field.type === "short_text" && Array.isArray(Item.answers[Field.id])
                ? (Item.answers[Field.id] as unknown[]).join(", ")
                : AnswerText(Field, Item.answers[Field.id])}
            </dd>
          </div>
        ))}
      </dl>
      {Item.hint ? <p className="ad-bs-feedback"><Lightbulb size={14} aria-hidden="true" className="mr-1 inline" /><b>Hint:</b> {Item.hint}</p> : null}
      {Item.explanation ? <p className="ad-bs-feedback"><b>Explanation:</b> {Item.explanation}</p> : null}
      {Item.reviewStatus !== "PENDING" && (Item.reviewedBy || Item.reviewNote) ? (
        <p className="ad-rw-hint">{STATUS_TEXT[Item.reviewStatus]}{Item.reviewedBy ? ` by ${Item.reviewedBy}` : ""}{Item.reviewNote ? `. Reason: ${Item.reviewNote}` : ""}</p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {Item.reviewStatus !== "APPROVED" ? <button type="button" className="math-role-action-button h-9 px-3" disabled={Busy} onClick={OnApprove}><ShieldCheck size={15} /> Approve</button> : null}
        {Item.reviewStatus !== "VOID" ? <button type="button" className="math-role-action-button h-9 px-3" disabled={Busy} onClick={OnVoid}><Ban size={15} /> Void</button> : null}
        {Item.reviewStatus !== "PENDING" ? <button type="button" className="math-role-action-button h-9 px-3" disabled={Busy} onClick={OnPending}><RotateCcw size={15} /> Back To Waiting</button> : null}
      </div>
    </article>
  );
}

function PracticeVoidDialog({ item, busy, onClose, onVoid }: { item: PracticeReviewItem | null; busy: boolean; onClose: () => void; onVoid: (Note: string) => void }) {
  const [Reason, SetReason] = useState("");
  useEffect(() => SetReason(""), [item]);
  const Ok = Reason.trim().length >= 5;
  return (
    <PaymentsDialog
      open={Boolean(item)}
      title="Void This Question"
      kicker={item ? `${item.setTitle}${item.label ? ` · ${item.label}` : ""}` : undefined}
      onClose={onClose}
      footer={
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="math-button-secondary" onClick={onClose}>Keep It</button>
          <button type="button" className="math-button-primary ad-rw-danger" disabled={busy || !Ok} onClick={() => onVoid(Reason.trim())}>
            {busy ? <Loader2 size={16} className="animate-spin" /> : <Ban size={16} />} Void Question
          </button>
        </div>
      }
    >
      <div className="grid gap-3">
        <p className="ad-rw-desc">A void question is taken out of the practice library straight away. Practice is never scored, so no student's points change.</p>
        <label className="grid gap-2">
          <span className="ad-rw-label">Reason</span>
          <textarea className="math-input min-h-[64px]" maxLength={300} value={Reason} onChange={(Event) => SetReason(Event.target.value)} placeholder="What is wrong with it" />
          <span className="ad-rw-hint">At least 5 characters.</span>
        </label>
      </div>
    </PaymentsDialog>
  );
}
