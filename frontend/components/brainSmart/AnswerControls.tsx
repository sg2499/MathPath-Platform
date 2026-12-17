"use client";

// The answer controls for a Brain Smart round, styled like the portal (the
// client's F2): a number pad, A-D choices, tap-in-order tokens with Undo,
// and a short typed answer. They show and work only in the Answer phase.
// Each control reports a complete answer or null (not answered yet), so only
// whole answers are ever saved.

import { useEffect, useMemo, useState } from "react";
import { Delete, Undo2 } from "lucide-react";
import type { BrainSmartChallenge, BrainSmartField } from "@/lib/api/brainSmart";
import type { BrainSmartEngine } from "@/lib/brainSmart/engine";

const SHAPES: Record<string, string> = { star: "★", circle: "●", triangle: "▲", diamond: "◆", moon: "☾", heart: "♥", square: "■" };
const ARROWS: Record<string, string> = { up: "↑", right: "→", down: "↓", left: "←" };

type Token = NonNullable<BrainSmartField["tokens"]>[number];

export function TokenGlyph({ Token: T, Challenge, Engine }: { Token: Token; Challenge: BrainSmartChallenge; Engine: BrainSmartEngine | null }) {
  const Kind = T.art;
  if (!Kind || Kind === "tile" || Kind === "text") return null;
  const Shape = T.shape || T.id.toLowerCase();
  const Glyph = Kind === "emoji" ? T.emoji : Kind === "shape" ? SHAPES[Shape] : Kind === "direction" ? ARROWS[T.id] : "●";
  let Colour: string | undefined;
  if (Kind === "shape") Colour = Engine?.draw.fill[T.colour || Engine?.draw.shapeColour[Shape]];
  if (Kind === "colour") Colour = Challenge.data?.mode === "words" ? Engine?.inks[T.id] : Engine?.draw.fill[T.id];
  return (
    <span className="mp-bs-glyph" aria-hidden="true" style={Colour ? { color: Colour } : undefined}>
      {Glyph}
    </span>
  );
}

function NumberField({ Field, Value, Active, OnChange }: { Field: BrainSmartField; Value: number | null; Active: boolean; OnChange: (Value: number | null) => void }) {
  const [Text, SetText] = useState(Value === null || Value === undefined ? "" : String(Value));
  const Max = typeof Field.max === "number" ? Field.max : 9999;
  const Min = typeof Field.min === "number" ? Field.min : 0;
  const MaxDigits = String(Math.max(Math.abs(Max), Math.abs(Min))).length;
  function Set(Next: string) {
    if (Next.length > MaxDigits) return;
    SetText(Next);
    const N = Next === "" ? null : Number(Next);
    OnChange(N !== null && Number.isInteger(N) && N >= Min && N <= Max ? N : null);
  }
  useEffect(() => {
    if (!Active) return;
    const OnKey = (Event: KeyboardEvent) => {
      if (Event.target instanceof HTMLInputElement || Event.target instanceof HTMLTextAreaElement) return;
      if (/^[0-9]$/.test(Event.key)) Set(Text + Event.key);
      else if (Event.key === "Backspace") Set(Text.slice(0, -1));
    };
    window.addEventListener("keydown", OnKey);
    return () => window.removeEventListener("keydown", OnKey);
  });
  return (
    <div className="mp-bs-number">
      <output className="mp-bs-number-display" aria-live="polite" aria-label={Field.prompt}>
        {Text || <span className="opacity-40">?</span>}
      </output>
      <div className="mp-bs-keypad" role="group" aria-label="Number pad">
        {["1", "2", "3", "4", "5", "6", "7", "8", "9"].map((Digit) => (
          <button key={Digit} type="button" disabled={!Active} onClick={() => Set(Text + Digit)}>{Digit}</button>
        ))}
        <button type="button" disabled={!Active || !Text} onClick={() => Set("")} aria-label="Clear">C</button>
        <button type="button" disabled={!Active} onClick={() => Set(Text + "0")}>0</button>
        <button type="button" disabled={!Active || !Text} onClick={() => Set(Text.slice(0, -1))} aria-label="Delete last digit">
          <Delete size={18} />
        </button>
      </div>
      <p className="mp-bs-hint">From {Min} to {Max}</p>
    </div>
  );
}

function ChoiceField({ Field, Value, Active, Challenge, OnChange }: { Field: BrainSmartField; Value: string | null; Active: boolean; Challenge: BrainSmartChallenge; OnChange: (Value: string) => void }) {
  return (
    <div className="mp-bs-choices" role="radiogroup" aria-label={Field.prompt}>
      {(Field.options || []).map((Option, Index) => {
        const Art = Challenge.options?.[Index];
        return (
          <button
            key={Option.id}
            type="button"
            role="radio"
            aria-checked={Value === Option.id}
            disabled={!Active}
            className={`mp-bs-choice ${Value === Option.id ? "is-picked" : ""}`}
            onClick={() => OnChange(Option.id)}
          >
            <span className="mp-bs-choice-id">{Option.id}</span>
            {Art?.emoji ? <span className="mp-bs-glyph" aria-hidden="true">{Art.emoji}</span> : null}
            <span className="min-w-0">{Option.label}</span>
          </button>
        );
      })}
    </div>
  );
}

function TokenField({ Field, Value, Active, Challenge, Engine, OnChange }: { Field: BrainSmartField; Value: string[] | null; Active: boolean; Challenge: BrainSmartChallenge; Engine: BrainSmartEngine | null; OnChange: (Value: string[] | null) => void }) {
  const Tokens = Field.tokens || [];
  const Length = Field.length || Tokens.length;
  const [Chosen, SetChosen] = useState<string[]>(Value || []);
  const ById = useMemo(() => new Map(Tokens.map((T) => [T.id, T])), [Tokens]);
  function Update(Next: string[]) {
    SetChosen(Next);
    OnChange(Next.length === Length ? Next : null);
  }
  return (
    <div className="mp-bs-tokens-field">
      <div className="mp-bs-slots" aria-label="Your order">
        {Array.from({ length: Length }, (_, Index) => {
          const T = Chosen[Index] ? ById.get(Chosen[Index]) : null;
          return (
            <span key={Index} className={`mp-bs-slot ${T ? "is-filled" : ""}`}>
              {T ? (
                <>
                  <TokenGlyph Token={T} Challenge={Challenge} Engine={Engine} />
                  {T.label}
                </>
              ) : (
                Index + 1
              )}
            </span>
          );
        })}
      </div>
      <div className="mp-bs-token-buttons">
        {Tokens.map((T) => (
          <button key={T.id} type="button" className="mp-bs-token" disabled={!Active || Chosen.length >= Length} onClick={() => Update([...Chosen, T.id])}>
            <TokenGlyph Token={T} Challenge={Challenge} Engine={Engine} />
            {T.label}
          </button>
        ))}
      </div>
      <button type="button" className="mp-bs-undo" disabled={!Active || !Chosen.length} onClick={() => Update(Chosen.slice(0, -1))}>
        <Undo2 size={15} /> Undo
      </button>
    </div>
  );
}

// A typed answer (the pack's short_text): letters, digits, spaces, hyphens and
// apostrophes, at most max_length. The child types the whole answer; when the
// question shows its starting letter, the placeholder says so.
const TEXT_NOT_ALLOWED = /[^\p{L}\p{N} '‘’ʼ\-‐‑‒–—]/gu; // pasted typographic apostrophes and dashes are kept; the server makes them plain
function TextField({ Field, Value, Active, OnChange }: { Field: BrainSmartField; Value: string | null; Active: boolean; OnChange: (Value: string | null) => void }) {
  const Start = Field.starts_with;
  return (
    <div className="mp-bs-text-row">
      <input
        className="mp-bs-text"
        value={Value || ""}
        disabled={!Active}
        maxLength={Field.max_length || 30}
        autoComplete="off"
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        enterKeyHint="done"
        placeholder={Start ? `Starts with ${Start}…` : "Type your answer"}
        aria-label={Start ? `${Field.prompt} (starts with ${Start})` : Field.prompt}
        onKeyDown={(Event) => { if (Event.key === "Enter") Event.preventDefault(); }}
        onChange={(Event) => {
          const Text = Event.target.value.replace(TEXT_NOT_ALLOWED, "");
          OnChange(Text.trim() ? Text : null);
        }}
      />
      {Start ? <p className="mp-bs-hint mp-bs-text-hint">Type the whole answer, not just the letter.</p> : null}
    </div>
  );
}

export function AnswerControls({
  Challenge,
  Engine,
  Active,
  Values,
  OnChange,
}: {
  Challenge: BrainSmartChallenge;
  Engine: BrainSmartEngine | null;
  Active: boolean;
  Values: Record<string, unknown>;
  OnChange: (FieldId: string, Value: unknown) => void;
}) {
  return (
    <div className="space-y-4">
      {Challenge.fields.map((Field) => (
        <fieldset key={Field.id} className="mp-bs-field" disabled={!Active}>
          <legend className="mp-bs-field-prompt">{Field.prompt}</legend>
          {Field.type === "integer" ? (
            <NumberField Field={Field} Value={(Values[Field.id] as number) ?? null} Active={Active} OnChange={(V) => OnChange(Field.id, V)} />
          ) : Field.type === "single_choice" ? (
            <ChoiceField Field={Field} Value={(Values[Field.id] as string) ?? null} Active={Active} Challenge={Challenge} OnChange={(V) => OnChange(Field.id, V)} />
          ) : Field.type === "ordered_tokens" ? (
            <TokenField Field={Field} Value={(Values[Field.id] as string[]) ?? null} Active={Active} Challenge={Challenge} Engine={Engine} OnChange={(V) => OnChange(Field.id, V)} />
          ) : (
            <TextField Field={Field} Value={(Values[Field.id] as string) ?? null} Active={Active} OnChange={(V) => OnChange(Field.id, V)} />
          )}
        </fieldset>
      ))}
    </div>
  );
}

// How an answer reads on the result screen.
export function AnswerText(Field: BrainSmartField, Value: unknown): string {
  if (Value === null || Value === undefined || Value === "") return "No answer";
  if (Field.type === "single_choice") {
    const Option = (Field.options || []).find((O) => O.id === Value);
    return Option ? `${Option.id} · ${Option.label}` : String(Value);
  }
  if (Field.type === "ordered_tokens" && Array.isArray(Value)) {
    const ById = new Map((Field.tokens || []).map((T) => [T.id, T.label]));
    return Value.map((Id) => ById.get(String(Id)) || String(Id)).join(" → ");
  }
  if (Array.isArray(Value)) return Value.join(", ");
  return String(Value);
}
