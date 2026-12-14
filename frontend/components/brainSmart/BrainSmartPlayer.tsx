"use client";

// One Brain Smart round, full screen (the client's responses, 26 Nov 2026).
// Before Start: the instructions, with everything loaded (C5). Start asks the
// server, which sets the round's start a moment ahead and keeps the deadline;
// the page runs on the server's clock, so a reload or a wrong device clock
// never adds time (C8). No pause. Answers open only in the Answer phase and
// are saved as they are given; when time runs out the last saved answers are
// marked, Submit or not (C4). Then: the score, the child's answer, the right
// answer and the explanation (C6). Play Again is practice and never counts.

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Brain, CheckCircle2, Clock3, Loader2, Maximize2, Minimize2, RotateCcw, Sparkles, Square, Volume2, XCircle } from "lucide-react";
import { apiErrorMessage } from "@/lib/api";
import {
  finishBrainSmart,
  getBrainSmartActivity,
  getBrainSmartResult,
  saveBrainSmartResponses,
  startBrainSmart,
  type BrainSmartActivity,
  type BrainSmartResult,
  type BrainSmartRoundStart,
} from "@/lib/api/brainSmart";
import { LoadBrainSmartEngine, ServerOffsetMs, type BrainSmartEngine } from "@/lib/brainSmart/engine";
import { checkBrainSmartPreview, type BrainSmartPreview } from "@/lib/api/brainSmartAdmin";
import { RoundLength } from "@/lib/brainSmartTime";
import { AnswerControls, AnswerText } from "@/components/brainSmart/AnswerControls";

type StageName = "intro" | "playing" | "finishing" | "result";

// Preview (admin, the client's E5): the same player on an activity of any
// level, lesson and DPS, with that level's extra time. Nothing is saved:
// the round runs on this device's clock and is marked without recording.
type PreviewProps = { Data: BrainSmartPreview; OnClose: () => void };

export function BrainSmartPlayer({ AssignmentId = "", Preview, AfterAttemptId = null }: { AssignmentId?: string; Preview?: PreviewProps; AfterAttemptId?: string | null }) {
  const QueryClient = useQueryClient();
  const Activity = useQuery({
    queryKey: ["brain-smart-activity", AssignmentId],
    queryFn: () => getBrainSmartActivity(AssignmentId),
    enabled: !Preview,
  });
  const [Engine, SetEngine] = useState<BrainSmartEngine | null>(null);
  const [EngineError, SetEngineError] = useState<string | null>(null);
  const [Stage_, SetStage] = useState<StageName>("intro");
  const [Round, SetRound] = useState<BrainSmartRoundStart | null>(null);
  const [Result, SetResult] = useState<BrainSmartResult | null>(null);
  const [Error_, SetError] = useState<string | null>(null);
  const [Starting, SetStarting] = useState(false);
  const [Phase, SetPhase] = useState<string>("ready");
  const [PhaseText, SetPhaseText] = useState<string>("Get ready");
  const [Values, SetValues] = useState<Record<string, unknown>>({});
  const [SaveState, SetSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const CanvasRef = useRef<HTMLCanvasElement | null>(null);
  const OffsetRef = useRef(0);
  const ValuesRef = useRef<Record<string, unknown>>({});
  const FinishedRef = useRef(false);
  const SaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    LoadBrainSmartEngine().then(SetEngine, (Problem) => SetEngineError(String(Problem?.message || Problem)));
  }, []);

  // A round already marked: show its result.
  const ScoredAttemptId = Activity.data?.scoredAttemptId;
  useEffect(() => {
    if (Stage_ === "intro" && ScoredAttemptId && !Result) {
      getBrainSmartResult(ScoredAttemptId).then((Data) => {
        SetResult(Data);
        SetStage("result");
      }, () => undefined);
    }
  }, [ScoredAttemptId, Stage_, Result]);

  const Challenge = Round?.challenge || Result?.challenge || null;
  const StartsAt = Round ? Date.parse(Round.startsAt) : 0;
  const ServerNow = () => Date.now() + OffsetRef.current;

  const Finish = useCallback(async () => {
    if (!Round || FinishedRef.current) return;
    FinishedRef.current = true;
    SetStage("finishing");
    if (SaveTimer.current) clearTimeout(SaveTimer.current);
    try {
      const Late = Date.now() + OffsetRef.current >= Date.parse(Round.deadlineAt);
      const Data = Preview
        ? { ...(await checkBrainSmartPreview(Preview.Data.itemId, Clean(ValuesRef.current))), finishReason: Late ? ("TIME_UP" as const) : ("SUBMITTED" as const) }
        : await finishBrainSmart(Round.attemptId, Clean(ValuesRef.current));
      SetResult(Data);
      SetStage("result");
      QueryClient.invalidateQueries({ queryKey: ["brain-smart-activity", AssignmentId] });
      QueryClient.invalidateQueries({ queryKey: ["brain-smart-lessons"] });
    } catch (Problem) {
      SetError(apiErrorMessage(Problem));
      SetStage("result");
    }
  }, [Round, AssignmentId, QueryClient, Preview]);

  // The drawing loop, on the server's clock.
  useEffect(() => {
    if (!Round || !Engine || !CanvasRef.current || (Stage_ !== "playing" && Stage_ !== "finishing")) return;
    const Canvas = CanvasRef.current;
    const Context = Canvas.getContext("2d");
    if (!Context) return;
    let Frame = 0;
    const Size = () => {
      const Ratio = Math.min(window.devicePixelRatio || 1, 2);
      const Rect = Canvas.getBoundingClientRect();
      const Width = Math.max(1, Math.round(Rect.width * Ratio));
      const Height = Math.max(1, Math.round(Rect.height * Ratio));
      if (Canvas.width !== Width || Canvas.height !== Height) {
        Canvas.width = Width;
        Canvas.height = Height;
      }
    };
    const Tick = () => {
      Size();
      const Ms = Math.min(Round.challenge.duration_ms, Math.max(0, ServerNow() - StartsAt));
      const Current = Engine.draw.render(Context, Round.challenge, Ms, Engine.logo);
      SetPhase((Before) => (Before === Current.name ? Before : Current.name));
      SetPhaseText((Before) => (Before === Current.label ? Before : Current.label));
      if (Current.name === "done" || Ms >= Round.challenge.response_window.end_ms) {
        Finish();
      }
      if (Ms < Round.challenge.duration_ms) Frame = requestAnimationFrame(Tick);
    };
    Frame = requestAnimationFrame(Tick);
    return () => cancelAnimationFrame(Frame);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [Round, Engine, Stage_, Finish, StartsAt]);

  // The last frame stays on screen with the result.
  useEffect(() => {
    if (Stage_ !== "result" || !Engine || !CanvasRef.current || !Challenge) return;
    const Canvas = CanvasRef.current;
    const Context = Canvas.getContext("2d");
    if (!Context) return;
    const Ratio = Math.min(window.devicePixelRatio || 1, 2);
    const Rect = Canvas.getBoundingClientRect();
    Canvas.width = Math.max(1, Math.round(Rect.width * Ratio));
    Canvas.height = Math.max(1, Math.round(Rect.height * Ratio));
    Engine.draw.render(Context, Challenge, Challenge.duration_ms, Engine.logo);
  }, [Stage_, Engine, Challenge]);

  async function Start(Kind: "SCORED" | "PRACTICE") {
    if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
    SetStarting(true);
    SetError(null);
    try {
      const Sent = Date.now();
      const Data: BrainSmartRoundStart = Preview
        ? PreviewRound(Preview.Data)
        : await startBrainSmart(AssignmentId, Kind);
      OffsetRef.current = Preview ? 0 : ServerOffsetMs(Data.serverNow, Sent, Date.now());
      FinishedRef.current = false;
      ValuesRef.current = {};
      SetValues({});
      SetSaveState("idle");
      SetResult(null);
      SetRound(Data);
      SetPhase("ready");
      SetStage("playing");
    } catch (Problem) {
      SetError(apiErrorMessage(Problem));
      if (!Preview) Activity.refetch();
    } finally {
      SetStarting(false);
    }
  }

  function Change(FieldId: string, Value: unknown) {
    const Next = { ...ValuesRef.current, [FieldId]: Value };
    ValuesRef.current = Next;
    SetValues(Next);
    if (!Round || FinishedRef.current || Preview) return;
    if (SaveTimer.current) clearTimeout(SaveTimer.current);
    SaveTimer.current = setTimeout(() => {
      SetSaveState("saving");
      saveBrainSmartResponses(Round.attemptId, Clean(ValuesRef.current)).then(
        (Data) => SetSaveState(Data.saved ? "saved" : "error"),
        () => SetSaveState("error"),
      );
    }, 250);
  }

  const Answering = Stage_ === "playing" && Phase === "answer";
  const Complete = useMemo(() => (Challenge ? Challenge.fields.every((Field) => Values[Field.id] !== null && Values[Field.id] !== undefined) : false), [Challenge, Values]);
  const Data = Preview ? PreviewActivity(Preview.Data) : Activity.data;
  const Back = Preview ? (
    <button type="button" className="math-button-secondary" onClick={Preview.OnClose}><ArrowLeft size={16} /> Close</button>
  ) : AfterAttemptId ? (
    <Link href={`/student/result/${AfterAttemptId}`} className="math-button-secondary"><ArrowLeft size={16} /> DPS Result</Link>
  ) : (
    <Link href="/student/brain-smart" className="math-button-secondary"><ArrowLeft size={16} /> Back</Link>
  );
  // Straight after a DPS sheet: every sheet comes with its activity, so the
  // start screen offers Start only (Back appears once the round is done, or
  // if it can't be started).

  if (!Preview && Activity.isLoading) {
    return <Stage><div className="mp-bs-loading"><Loader2 className="animate-spin" size={20} /> Loading Brain Smart…</div></Stage>;
  }
  if (!Data) {
    return (
      <Stage>
        <div className="mp-bs-panel mp-bs-solo">
          <p className="mp-bs-error">{apiErrorMessage(Activity.error)}</p>
          <Link href="/student/brain-smart" className="math-button-secondary mt-4 inline-flex"><ArrowLeft size={16} /> Brain Smart</Link>
        </div>
      </Stage>
    );
  }

  const Interrupted = Data.status === "INTERRUPTED" || Data.status === "IN_PROGRESS";

  const Label = Preview
    ? `Preview · ${Preview.Data.band} · Lesson ${Data.lessonNumber} · DPS ${Data.dpsNumber}`
    : `${Data.levelCode} · Lesson ${Data.lessonNumber} · after DPS ${Data.dpsNumber}`;
  const Playing = Stage_ === "playing" || Stage_ === "finishing";
  const Kind = Preview ? "Preview: not saved" : Round?.kind === "PRACTICE" ? "Practice round" : "Brain Smart";

  return (
    <PlayerFrame
      Label={Playing ? `${Kind} · ${Data.title}` : Label}
      Chip={Playing ? <span className={`mp-bs-phase mp-bs-phase-${Phase}`}>{PhaseText}</span> : null}
      StageName={Stage_}
      Answering={Answering || Stage_ === "finishing"}
      Screen={
        Stage_ === "intro" ? (
          <div className="mp-bs-cover">
            <img src="/brain-smart/mathpath-logo.png" alt="MathPath" className="mp-bs-cover-logo" />
            <p className="mp-bs-eyebrow"><Brain size={14} aria-hidden="true" /> MathPath Brain Smart</p>
            <h1 className="mp-bs-cover-title">{Data.title}</h1>
            {Data.skill ? <p className="mp-bs-skill">{Data.skill}</p> : null}
          </div>
        ) : (
          <canvas ref={CanvasRef} className="mp-bs-canvas" aria-label={`${Challenge?.title || "Brain Smart"} challenge`} />
        )
      }
    >
      {Stage_ === "intro" ? (
        <>
          <p className="mp-bs-eyebrow"><Brain size={14} aria-hidden="true" /> {Data.levelCode} · Lesson {Data.lessonNumber} · after DPS {Data.dpsNumber}</p>
          <h2 className="mp-bs-title">{Data.title}</h2>
          {Data.intro ? <p className="mp-bs-intro">{Data.intro}</p> : null}
          {Data.spokenIntro ? <HearIt Text={Data.spokenIntro} /> : null}
          <ul className="mp-bs-rules">
            <li><Clock3 size={15} aria-hidden="true" /> {RoundLength(Data.durationSeconds, true)}, with no pause.</li>
            <li><Sparkles size={15} aria-hidden="true" /> Watch first. Your answer buttons appear when it says Answer.</li>
          </ul>
          {Interrupted && Data.status !== "DONE" ? (
            <p className="mp-bs-note">Your last try stopped before it finished. You can start again once; this new round is the one that counts.</p>
          ) : null}
          {Data.resetByTeacher && Data.status === "READY" ? (
            <p className="mp-bs-note">Your teacher has reset this round. This new try is the one that counts.</p>
          ) : null}
          {Data.status === "PAUSED" ? <p className="mp-bs-note">Brain Smart is paused for this level.</p> : null}
          {Error_ ? <p className="mp-bs-error">{Error_}</p> : null}
          {EngineError ? <p className="mp-bs-error">The challenge could not load. Check your connection and refresh the page.</p> : null}
          {Preview ? <PreviewNote Data={Preview.Data} /> : null}
          {AfterAttemptId && Data.status !== "PAUSED" && Data.status !== "DONE" && !EngineError ? (
            <p className="mp-bs-note">Your DPS is submitted. Every DPS comes with its Brain Smart activity: start it now.</p>
          ) : null}
          <div className="mp-bs-actions">
            {AfterAttemptId && Data.status !== "PAUSED" && Data.status !== "DONE" && !EngineError && !Error_ ? <span /> : Back}
            {Data.status !== "PAUSED" && Data.status !== "DONE" ? (
              <button type="button" className="math-button-primary" disabled={!Engine || Starting} onClick={() => Start("SCORED")}>
                {Starting || !Engine ? <Loader2 size={16} className="animate-spin" /> : <Brain size={16} />}
                {Interrupted ? "Start Again" : "Start"}
              </button>
            ) : null}
          </div>
        </>
      ) : null}

      {Playing && Challenge ? (
        Answering || Stage_ === "finishing" ? (
          <form
            className="mp-bs-answer-form"
            onSubmit={(Event) => {
              Event.preventDefault();
              if (Complete) Finish();
            }}
          >
            <AnswerControls Challenge={Challenge} Engine={Engine} Active={Answering} Values={Values} OnChange={Change} />
            <div className="mp-bs-actions mp-bs-submit-row">
              <span className="mp-bs-save">{SaveState === "saving" ? "Saving…" : SaveState === "saved" ? "Saved" : SaveState === "error" ? "Not saved yet" : ""}</span>
              <button type="submit" className="math-button-primary" disabled={!Answering || !Complete}>
                {Stage_ === "finishing" ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}
                Submit
              </button>
            </div>
          </form>
        ) : (
          <p className="mp-bs-wait">{Phase === "ready" ? "Get ready…" : Phase === "mask" ? "Keep it in mind…" : Phase === "solve" ? "Work it out…" : "Watch carefully. The answers come next."}</p>
        )
      ) : null}

      {Stage_ === "result" ? (
        <ResultPanel
          Result={Result}
          Problem={Error_}
          CanPractice={Boolean(Preview) || Boolean(Data.scoredAttemptId) || Result?.kind === "SCORED"}
          Starting={Starting}
          OnPractice={() => Start("PRACTICE")}
          Back={Back}
          IsPreview={Boolean(Preview)}
        />
      ) : null}
    </PlayerFrame>
  );
}

// The player's frame, for a Brain Smart round and for Number Quest. The
// activity is the pack's 9:16 frame: it is always shown whole, at the
// largest size the screen allows, never cropped or stretched. On a phone or
// an upright tablet the panel (instructions, answers, result) sits under it
// and appears only when there is something to do; on a wider screen it sits
// beside it. A slim bar on top names the round and offers Full screen.
export function PlayerFrame({
  Label,
  Chip,
  StageName,
  Answering = false,
  Screen,
  children,
}: {
  Label: ReactNode;
  Chip?: ReactNode;
  StageName: string;
  Answering?: boolean;
  Screen: ReactNode;
  children: ReactNode;
}) {
  return (
    <Stage>
      <div className="mp-bs-frame" data-stage={StageName} data-answering={Answering ? "yes" : "no"}>
        <div className="mp-bs-bar">
          <p className="mp-bs-bar-label"><Brain size={14} aria-hidden="true" /> <span>{Label}</span></p>
          <div className="mp-bs-bar-end">
            {Chip}
            <FullScreenButton />
          </div>
        </div>
        <div className="mp-bs-body">
          <div className="mp-bs-area">
            <div className="mp-bs-screen">{Screen}</div>
          </div>
          <aside className="mp-bs-panel" aria-live="polite">{children}</aside>
        </div>
      </div>
    </Stage>
  );
}

// Full screen where the browser allows it (not on an iPhone, which has no
// full-screen mode for pages; the frame already fills its screen).
function FullScreenButton() {
  const [Can, SetCan] = useState(false);
  const [On, SetOn] = useState(false);
  useEffect(() => {
    SetCan(Boolean(document.fullscreenEnabled));
    const Sync = () => SetOn(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", Sync);
    return () => document.removeEventListener("fullscreenchange", Sync);
  }, []);
  if (!Can) return null;
  function Toggle() {
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => undefined);
      return;
    }
    const Target = document.querySelector<HTMLElement>(".mp-bs-stage");
    Target?.requestFullscreen().catch(() => undefined);
  }
  return (
    <button type="button" className="mp-bs-full" onClick={Toggle} aria-pressed={On} aria-label={On ? "Leave full screen" : "Full screen"} title={On ? "Leave full screen" : "Full screen"}>
      {On ? <Minimize2 size={16} aria-hidden="true" /> : <Maximize2 size={16} aria-hidden="true" />}
      <span>{On ? "Exit full screen" : "Full screen"}</span>
    </button>
  );
}

// Full screen, above the portal's header and menus: nothing to tap away to
// mid-round (no pause, C5).
export function Stage({ children }: { children: ReactNode }) {
  const [Mounted, SetMounted] = useState(false);
  useEffect(() => SetMounted(true), []);
  if (!Mounted) return null;
  return createPortal(<div className="mp-bs-stage">{children}</div>, document.body);
}

function Clean(Values: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(Values).filter(([, Value]) => Value !== null && Value !== undefined));
}

function ResultPanel({ Result, Problem, CanPractice, Starting, OnPractice, Back, IsPreview }: { Result: BrainSmartResult | null; Problem: string | null; CanPractice: boolean; Starting: boolean; OnPractice: () => void; Back: ReactNode; IsPreview: boolean }) {
  if (!Result) {
    return (
      <>
        <p className="mp-bs-error">{Problem || "This round has no result."}</p>
        <div className="mp-bs-actions">{Back}</div>
      </>
    );
  }
  const Full = Result.points >= Result.maxPoints;
  return (
    <>
      <p className="mp-bs-eyebrow"><Brain size={14} aria-hidden="true" /> {Result.kind === "PREVIEW" ? "Preview: not saved" : Result.kind === "PRACTICE" ? "Practice round: not counted" : "Brain Smart result"}</p>
      <h2 className="mp-bs-title">{Result.title}</h2>
      <div className={`mp-bs-score ${Full ? "is-full" : ""}`}>
        <span className="mp-bs-score-value">{Result.points}<small> / {Result.maxPoints}</small></span>
        <span>{Full ? "All correct" : Result.points > 0 ? "Some correct" : "Not this time"}{Result.finishReason === "TIME_UP" ? " · time ran out" : ""}</span>
      </div>
      <ul className="mp-bs-answers">
        {Result.fields.map(({ field, given, correct, right }) => (
          <li key={field.id} className={right ? "is-right" : "is-wrong"}>
            <p className="mp-bs-answer-prompt">{field.prompt}</p>
            <p className="mp-bs-answer-row">
              {right ? <CheckCircle2 size={16} aria-hidden="true" /> : <XCircle size={16} aria-hidden="true" />}
              <span><b>Your answer:</b> {AnswerText(field, given)}</span>
            </p>
            {!right ? (
              <p className="mp-bs-answer-row is-correct">
                <CheckCircle2 size={16} aria-hidden="true" />
                <span><b>Correct answer:</b> {AnswerText(field, field.type === "short_text" && Array.isArray(correct) ? correct[0] : correct)}</span>
              </p>
            ) : null}
          </li>
        ))}
      </ul>
      {Result.feedback ? <p className="mp-bs-feedback">{Result.feedback}</p> : null}
      {Problem ? <p className="mp-bs-error">{Problem}</p> : null}
      <div className="mp-bs-actions">
        {Back}
        {CanPractice ? (
          <button type="button" className="math-button-primary" disabled={Starting} onClick={OnPractice}>
            {Starting ? <Loader2 size={16} className="animate-spin" /> : <RotateCcw size={16} />} Play Again
          </button>
        ) : null}
      </div>
      {CanPractice && !IsPreview ? <p className="mp-bs-hint mt-3 text-right">Playing again is practice. Your first score stays.</p> : null}
    </>
  );
}

// A preview round runs on this device's clock: start a moment ahead, as the
// server does for a student, with the answer window from the activity.
function PreviewRound(Data: BrainSmartPreview): BrainSmartRoundStart {
  const Now = Date.now();
  const StartsAt = Now + 1500;
  const Window = Data.challenge.response_window;
  return {
    attemptId: "preview",
    kind: "PRACTICE",
    challenge: Data.challenge,
    serverNow: new Date(Now).toISOString(),
    startsAt: new Date(StartsAt).toISOString(),
    answerOpensAt: new Date(StartsAt + Window.start_ms).toISOString(),
    deadlineAt: new Date(StartsAt + Window.end_ms).toISOString(),
    responses: {},
    restarted: false,
  };
}

function PreviewActivity(Data: BrainSmartPreview): BrainSmartActivity {
  return {
    levelCode: Data.levelCode,
    lessonNumber: Data.lessonNumber,
    dpsId: "",
    dpsNumber: Data.dpsNumber,
    title: Data.title,
    skill: Data.skill,
    intro: Data.intro,
    durationSeconds: Data.durationSeconds,
    answerTypes: [],
    assignmentId: "preview",
    status: "READY",
    points: null,
    maxPoints: 0,
    scoredAttemptId: null,
    completedAt: null,
    practiceCount: 0,
    restartAvailable: false,
    spokenIntro: Data.spokenIntro ?? null,
    practice: [],
  };
}

function PreviewNote({ Data }: { Data: BrainSmartPreview }) {
  const Extra = Data.extraWatchSeconds || Data.extraAnswerSeconds;
  return (
    <p className="mp-bs-note">
      Preview of {Data.band} lesson {Data.lessonNumber}, DPS {Data.dpsNumber} ({Data.version}, {Data.reviewStatus.toLowerCase()}). Nothing is saved.
      {Extra ? ` Includes this level's extra time: ${Data.extraWatchSeconds} s to watch, ${Data.extraAnswerSeconds} s to answer.` : ""}
    </p>
  );
}

// Tap-to-hear for the youngest (the client's F5): instructions read aloud
// before the timer, only when the child taps, never by itself. Shown only
// when the pack gives a spoken intro (Bloomers, YLP and PL-1).
function HearIt({ Text }: { Text: string }) {
  const [Speaking, SetSpeaking] = useState(false);
  const Can = typeof window !== "undefined" && "speechSynthesis" in window;
  useEffect(() => () => {
    if (Can) window.speechSynthesis.cancel();
  }, [Can]);
  if (!Can) return null;
  function Toggle() {
    const Voice = window.speechSynthesis;
    if (Speaking) {
      Voice.cancel();
      SetSpeaking(false);
      return;
    }
    const Line = new SpeechSynthesisUtterance(Text);
    Line.lang = "en-IN";
    Line.rate = 0.9;
    Line.onend = () => SetSpeaking(false);
    Line.onerror = () => SetSpeaking(false);
    Voice.cancel();
    Voice.speak(Line);
    SetSpeaking(true);
  }
  return (
    <button type="button" className="mp-bs-hear" onClick={Toggle} aria-pressed={Speaking}>
      {Speaking ? <Square size={15} aria-hidden="true" /> : <Volume2 size={16} aria-hidden="true" />} {Speaking ? "Stop" : "Hear it"}
    </button>
  );
}
