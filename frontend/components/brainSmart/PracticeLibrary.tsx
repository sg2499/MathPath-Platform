"use client";

// 2026-12-11 (Brain Smart, phase 8): the practice library (the client's G6).
// The child picks a set (A to Z, Science), taps a question tile, answers in
// the same controls as a Brain Smart round, can ask for a hint, and checks.
// No clock and no score: a tile turns green once its question is right.

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ChevronRight, Lightbulb, RotateCcw, XCircle } from "lucide-react";
import { AnswerControls, AnswerText } from "@/components/brainSmart/AnswerControls";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { apiErrorMessage } from "@/lib/api";
import type { BrainSmartChallenge, BrainSmartField } from "@/lib/api/brainSmart";
import {
  checkPractice,
  getPracticeHint,
  getPracticeQuestion,
  type PracticeCheck,
  type PracticeLibrary as Library,
  type PracticeSet,
} from "@/lib/api/brainSmartPractice";

export function PracticeLibrary({ Data }: { Data: Library }) {
  const [SetCode, SetSetCode] = useState(Data.sets[0]?.code || "");
  const Set = Data.sets.find((S) => S.code === SetCode) || Data.sets[0];
  const [Picked, SetPicked] = useState<string | null>(null);
  const PanelRef = useRef<HTMLElement>(null);

  function Pick(Id: string) {
    SetPicked(Id);
    // On a phone the question sits below the tiles.
    if (window.matchMedia("(max-width: 900px)").matches) {
      requestAnimationFrame(() => PanelRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    }
  }

  function Next() {
    if (!Set || !Picked) return;
    const Index = Set.items.findIndex((Item) => Item.id === Picked);
    const After = [...Set.items.slice(Index + 1), ...Set.items.slice(0, Index)].find((Item) => !Item.right);
    SetPicked(After ? After.id : null);
  }

  if (!Set) return null;
  return (
    <div className="mp-bs-pl">
      <section className="mp-bs-pl-sets" aria-label="Practice sets">
        {Data.sets.length > 1 ? (
          <div className="mp-bs-pl-tabs" role="tablist" aria-label="Choose a set">
            {Data.sets.map((S) => (
              <button
                key={S.code}
                type="button"
                role="tab"
                aria-selected={S.code === Set.code}
                className="mp-bs-pl-tab"
                onClick={() => { SetSetCode(S.code); SetPicked(null); }}
              >
                {S.title}
                <span className="mp-bs-pl-tab-count">{S.right}/{S.items.length}</span>
              </button>
            ))}
          </div>
        ) : null}
        <SetTiles Set={Set} Picked={Picked} OnPick={Pick} />
      </section>
      <section ref={PanelRef} className="mp-bs-pl-panel" aria-live="polite">
        {Picked ? (
          <QuestionPanel key={Picked} Id={Picked} OnNext={Next} />
        ) : (
          <div className="mp-bs-pl-empty">
            <p className="mp-bs-lesson-title">{Set.right === Set.items.length ? `Every ${Set.title} question is right. Well done!` : "Pick a question to start."}</p>
            <p className="mp-bs-round-meta">There's no clock and no score. Ask for a hint whenever you need one.</p>
          </div>
        )}
      </section>
    </div>
  );
}

function SetTiles({ Set, Picked, OnPick }: { Set: PracticeSet; Picked: string | null; OnPick: (Id: string) => void }) {
  return (
    <>
      <p className="mp-bs-pl-progress">
        <span className="mp-bs-pl-bar" aria-hidden="true"><span style={{ width: `${Set.items.length ? (Set.right / Set.items.length) * 100 : 0}%` }} /></span>
        {Set.right} of {Set.items.length} right
      </p>
      <ol className="mp-bs-pl-tiles">
        {Set.items.map((Item, Index) => {
          const State = Item.right ? "right" : Item.tried ? "tried" : "new";
          const Name = Item.label || String(Index + 1);
          return (
            <li key={Item.id}>
              <button
                type="button"
                className={`mp-bs-pl-tile is-${State}`}
                aria-pressed={Picked === Item.id}
                aria-label={`${Item.label ? `Letter ${Item.label}` : `Question ${Index + 1}`}${Item.topic ? `, ${Item.topic}` : ""}${Item.right ? ", right" : Item.tried ? ", tried" : ""}`}
                onClick={() => OnPick(Item.id)}
              >
                <span className="mp-bs-pl-tile-name">{Name}</span>
                {Item.right ? <CheckCircle2 size={13} className="mp-bs-pl-tile-mark" aria-hidden="true" /> : null}
              </button>
            </li>
          );
        })}
      </ol>
    </>
  );
}

// A choice reads as its words alone ("Apple"), not "a · Apple".
function Said(Field: BrainSmartField, Value: unknown) {
  const Option = Field.type === "single_choice" ? (Field.options || []).find((O) => O.id === Value) : undefined;
  return Option ? Option.label : AnswerText(Field, Value);
}

function QuestionPanel({ Id, OnNext }: { Id: string; OnNext: () => void }) {
  const Client = useQueryClient();
  const Query = useQuery({ queryKey: ["brain-smart-practice-question", Id], queryFn: () => getPracticeQuestion(Id) });
  const [Values, SetValues] = useState<Record<string, unknown>>({});
  const [Hint, SetHint] = useState<string | null>(null);
  const [Result, SetResult] = useState<PracticeCheck | null>(null);
  const HintMutation = useMutation({ mutationFn: () => getPracticeHint(Id), onSuccess: (Data) => SetHint(Data.hint || "No hint for this one.") });
  const Check = useMutation({
    mutationFn: () => checkPractice(Id, Values),
    onSuccess: (Data) => {
      SetResult(Data);
      if (Data.right) Client.invalidateQueries({ queryKey: ["brain-smart-practice"] });
    },
  });
  useEffect(() => { SetValues({}); SetHint(null); SetResult(null); }, [Id]);

  if (Query.isLoading) return <LoadingState label="Loading the question…" />;
  if (Query.error || !Query.data) return <ErrorState message={apiErrorMessage(Query.error)} />;
  const Q = Query.data;
  const Fields = Q.question.fields || [];
  const Answered = Fields.every((Field) => Values[Field.id] !== null && Values[Field.id] !== undefined && Values[Field.id] !== "");
  // The question is the heading above, so a field that repeats it is labelled
  // "Your answer" instead.
  const Shown = Fields.map((Field) => (Field.prompt === Q.question.prompt ? { ...Field, prompt: "Your answer" } : Field));
  const Challenge = { ...Q.question, fields: Shown, title: Q.label || Q.setTitle, duration_ms: 0, phases: [], response_window: { start_ms: 0, end_ms: 0 } } as unknown as BrainSmartChallenge;

  return (
    <article className="mp-bs-pl-question">
      <header className="mp-bs-pl-question-head">
        {Q.question.display_letter && Q.label ? <span className="mp-bs-pl-letter" aria-hidden="true">{Q.label}</span> : null}
        <div className="min-w-0">
          <p className="mp-bs-eyebrow">{Q.setTitle}{Q.topic && Q.topic !== Q.setTitle ? ` · ${Q.topic}` : ""}</p>
          <h2 className="mp-bs-lesson-title">{Q.question.prompt}</h2>
        </div>
      </header>

      <AnswerControls
        Challenge={Challenge}
        Engine={null}
        Active={!Result}
        Values={Values}
        OnChange={(FieldId, Value) => SetValues((Old) => ({ ...Old, [FieldId]: Value }))}
      />

      {Hint ? <p className="mp-bs-pl-hint"><Lightbulb size={16} aria-hidden="true" /> {Hint}</p> : null}
      {Check.error ? <ErrorState message={apiErrorMessage(Check.error)} /> : null}

      {Result ? (
        <div className={`mp-bs-pl-result ${Result.right ? "is-right" : "is-wrong"}`}>
          <p className="mp-bs-pl-result-head">
            {Result.right ? <CheckCircle2 size={18} aria-hidden="true" /> : <XCircle size={18} aria-hidden="true" />}
            {Result.right ? "That's right!" : "Not quite."}
          </p>
          {!Result.right ? Result.fields.map((F) => (
            <p key={F.field.id} className="mp-bs-pl-result-line">
              You said <strong>{Said(F.field, F.given)}</strong>. The answer is <strong>{Said(F.field, F.correct)}</strong>.
            </p>
          )) : null}
          {Result.explanation ? <p className="mp-bs-pl-result-line">{Result.explanation}</p> : null}
        </div>
      ) : null}

      <div className="mp-bs-pl-actions">
        {Result ? (
          <>
            {!Result.right ? (
              <button type="button" className="math-button-secondary" onClick={() => { SetResult(null); SetValues({}); }}>
                <RotateCcw size={16} aria-hidden="true" /> Try again
              </button>
            ) : null}
            <button type="button" className="math-button-primary" onClick={OnNext}>
              Next question <ChevronRight size={16} aria-hidden="true" />
            </button>
          </>
        ) : (
          <>
            <button type="button" className="math-button-primary" disabled={!Answered || Check.isPending} onClick={() => Check.mutate()}>
              {Check.isPending ? "Checking…" : "Check"}
            </button>
            {Q.hasHint && !Hint ? (
              <button type="button" className="math-button-secondary" disabled={HintMutation.isPending} onClick={() => HintMutation.mutate()}>
                <Lightbulb size={16} aria-hidden="true" /> Show a hint
              </button>
            ) : null}
          </>
        )}
      </div>
    </article>
  );
}
