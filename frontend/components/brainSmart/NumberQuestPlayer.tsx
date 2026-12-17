"use client";

// Number Quest (the client's G2, G3), rebuilt from the pack's
// Play_Number_Quest.html: find 1 to 50 in order on a slowly turning board in
// two minutes (the pack's one minute, lengthened 14 Dec 2026). The board's
// places, turning speed and hit size are the pack's;
// the server shuffles which number sits where for each run and checks every
// tap against its own clock. Optional and unlimited; the first run and the
// best run are kept for the student and their teacher. No ranking.

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Clock3, Loader2, RotateCcw, Sparkles, Target, Trophy } from "lucide-react";
import { apiErrorMessage } from "@/lib/api";
import {
  QuestSeconds,
  finishNumberQuest,
  startNumberQuest,
  type NumberQuestBoard,
  type NumberQuestOverview,
  type NumberQuestResult,
  type NumberQuestStart,
  type NumberQuestTap,
} from "@/lib/api/numberQuest";
import { LoadBrainSmartEngine, ServerOffsetMs, type BrainSmartEngine } from "@/lib/brainSmart/engine";
import { RoundLength } from "@/lib/brainSmartTime";
import { PlayerFrame } from "@/components/brainSmart/BrainSmartPlayer";

type Flash = { x: number; y: number; at: number; good: boolean };

const RING_COLOURS = ["#ffd87e", "#72daff", "#93f6c3", "#ff9fd0", "#c4a8ff"];

function Place(Board: NumberQuestBoard, Number_: number, AtMs: number) {
  const Cell = Board.cells.find((Item) => Item.number === Number_)!;
  const Angle = ((Cell.angle + (AtMs / 1000) * Board.degreesPerSecond) * Math.PI) / 180;
  return { x: Board.centerX + Cell.radius * Math.cos(Angle), y: Board.centerY + Cell.radius * Math.sin(Angle), radius: Cell.radius };
}

function RoundRect(Ctx: CanvasRenderingContext2D, X: number, Y: number, W: number, H: number, R: number) {
  Ctx.beginPath();
  Ctx.moveTo(X + R, Y);
  Ctx.arcTo(X + W, Y, X + W, Y + H, R);
  Ctx.arcTo(X + W, Y + H, X, Y + H, R);
  Ctx.arcTo(X, Y + H, X, Y, R);
  Ctx.arcTo(X, Y, X + W, Y, R);
  Ctx.closePath();
}

function Draw(Ctx: CanvasRenderingContext2D, Board: NumberQuestBoard, HuntMs: number, Found: number, Flashes: Flash[], Logo: HTMLImageElement | null, Now: number) {
  const { width: W, height: H } = Board;
  const Sky = Ctx.createLinearGradient(0, 0, 0, H);
  Sky.addColorStop(0, "#172a4d");
  Sky.addColorStop(1, "#22163f");
  Ctx.fillStyle = Sky;
  Ctx.fillRect(0, 0, W, H);

  // Header: the logo and the name, as the pack's screens have them.
  if (Logo && Logo.naturalWidth) {
    Ctx.fillStyle = "#ffffff";
    RoundRect(Ctx, 36, 44, 168, 72, 16);
    Ctx.fill();
    const Scale = Math.min(148 / Logo.naturalWidth, 56 / Logo.naturalHeight);
    Ctx.drawImage(Logo, 36 + (168 - Logo.naturalWidth * Scale) / 2, 44 + (72 - Logo.naturalHeight * Scale) / 2, Logo.naturalWidth * Scale, Logo.naturalHeight * Scale);
  }
  Ctx.fillStyle = "#ffffff";
  Ctx.font = "800 30px 'Open Sans', sans-serif";
  Ctx.textAlign = "left";
  Ctx.fillText("BRAIN SMART", 226, 76);
  Ctx.fillStyle = "#93f6c3";
  Ctx.font = "700 22px 'Open Sans', sans-serif";
  Ctx.fillText("NUMBER QUEST", 226, 106);

  // The clock.
  const Ready = HuntMs < 0;
  const Over = HuntMs >= Board.huntMs || Found >= Board.lastNumber;
  const Left = Ready ? Board.huntMs : Math.max(0, Board.huntMs - HuntMs);
  Ctx.fillStyle = "rgba(255,255,255,0.08)";
  RoundRect(Ctx, 36, 150, W - 72, 92, 20);
  Ctx.fill();
  const AllFound = Found >= Board.lastNumber;
  Ctx.fillStyle = AllFound ? "#93f6c3" : Over ? "#ff9fb4" : "#72daff";
  Ctx.font = "800 26px 'Open Sans', sans-serif";
  Ctx.fillText(AllFound ? "ALL FOUND" : Over ? "TIME'S UP" : Ready ? "GET READY" : "FIND IN ORDER", 62, 194);
  Ctx.textAlign = "right";
  Ctx.fillStyle = "#ffffff";
  Ctx.font = "800 38px 'Open Sans', sans-serif";
  const Seconds = Math.ceil(Left / 1000);
  Ctx.fillText(`${String(Math.floor(Seconds / 60)).padStart(2, "0")}:${String(Seconds % 60).padStart(2, "0")}`, W - 62, 198);
  Ctx.fillStyle = "rgba(255,255,255,0.14)";
  RoundRect(Ctx, 62, 214, W - 124, 10, 5);
  Ctx.fill();
  Ctx.fillStyle = AllFound ? "#93f6c3" : Over ? "#ff9fb4" : "#72daff";
  RoundRect(Ctx, 62, 214, Math.max(10, (W - 124) * (Left / Board.huntMs)), 10, 5);
  Ctx.fill();

  // The board.
  Ctx.fillStyle = "rgba(10,18,38,0.55)";
  Ctx.beginPath();
  Ctx.arc(Board.centerX, Board.centerY, 300, 0, Math.PI * 2);
  Ctx.fill();
  Ctx.strokeStyle = "rgba(114,218,255,0.18)";
  Ctx.lineWidth = 2;
  for (const Radius of [64, 126, 189, 252]) {
    Ctx.beginPath();
    Ctx.arc(Board.centerX, Board.centerY, Radius, 0, Math.PI * 2);
    Ctx.stroke();
  }
  const Rings = Array.from(new Set(Board.cells.map((Cell) => Cell.radius))).sort((A, B) => A - B);
  Ctx.textAlign = "center";
  Ctx.textBaseline = "middle";
  for (const Cell of Board.cells) {
    const Spot = Place(Board, Cell.number, HuntMs);
    const Got = Cell.number <= Found;
    Ctx.beginPath();
    Ctx.arc(Spot.x, Spot.y, 25, 0, Math.PI * 2);
    Ctx.fillStyle = Got ? "rgba(147,246,195,0.16)" : "#26365a";
    Ctx.fill();
    Ctx.lineWidth = 3;
    Ctx.strokeStyle = Got ? "rgba(147,246,195,0.55)" : RING_COLOURS[Rings.indexOf(Cell.radius) % RING_COLOURS.length];
    Ctx.stroke();
    Ctx.fillStyle = Got ? "rgba(255,255,255,0.35)" : "#ffffff";
    Ctx.font = "800 22px 'Open Sans', sans-serif";
    Ctx.fillText(String(Cell.number), Spot.x, Spot.y + 1);
  }
  for (const Item of Flashes) {
    const Age = (Now - Item.at) / 350;
    if (Age >= 1) continue;
    Ctx.beginPath();
    Ctx.arc(Item.x, Item.y, 26 + Age * 22, 0, Math.PI * 2);
    Ctx.lineWidth = 5 * (1 - Age);
    Ctx.strokeStyle = Item.good ? `rgba(147,246,195,${1 - Age})` : `rgba(255,120,150,${1 - Age})`;
    Ctx.stroke();
  }
  if (Ready) {
    Ctx.fillStyle = "rgba(16,22,42,0.55)";
    Ctx.beginPath();
    Ctx.arc(Board.centerX, Board.centerY, 300, 0, Math.PI * 2);
    Ctx.fill();
    Ctx.fillStyle = "#ffffff";
    Ctx.font = "800 120px 'Open Sans', sans-serif";
    Ctx.fillText(String(Math.max(1, Math.ceil(-HuntMs / 1000))), Board.centerX, Board.centerY);
  }

  // Below the board.
  Ctx.textBaseline = "alphabetic";
  Ctx.fillStyle = "#93f6c3";
  Ctx.font = "800 44px 'Open Sans', sans-serif";
  Ctx.fillText(`${Found} / ${Board.lastNumber}`, W / 2, 1060);
  Ctx.fillStyle = "#b7c2e2";
  Ctx.font = "600 26px 'Open Sans', sans-serif";
  Ctx.fillText(Over ? (Found >= Board.lastNumber ? "All 50 found!" : "Time's up") : Ready ? "Find 1, then 2, then 3…" : `Find ${Found + 1} next`, W / 2, 1104);
}

export function NumberQuestPlayer({ Overview }: { Overview: NumberQuestOverview }) {
  const QueryClient = useQueryClient();
  const [Engine, SetEngine] = useState<BrainSmartEngine | null>(null);
  const [Run, SetRun] = useState<NumberQuestStart | null>(null);
  const [Stage_, SetStage] = useState<"intro" | "playing" | "finishing" | "result">("intro");
  const [Found, SetFound] = useState(0);
  const [Result, SetResult] = useState<NumberQuestResult | null>(null);
  const [Problem, SetProblem] = useState<string | null>(null);
  const [Starting, SetStarting] = useState(false);
  const CanvasRef = useRef<HTMLCanvasElement | null>(null);
  const OffsetRef = useRef(0);
  const TapsRef = useRef<NumberQuestTap[]>([]);
  const FoundRef = useRef(0);
  const LastFindRef = useRef(-1_000_000);
  const FlashesRef = useRef<Flash[]>([]);
  const DoneRef = useRef(false);

  useEffect(() => {
    LoadBrainSmartEngine().then(SetEngine, () => SetEngine(null));
  }, []);

  const HuntNow = useCallback(() => (Run ? Date.now() + OffsetRef.current - Date.parse(Run.huntStartsAt) : -1), [Run]);

  const Finish = useCallback(async () => {
    if (!Run || DoneRef.current) return;
    DoneRef.current = true;
    SetStage("finishing");
    try {
      SetResult(await finishNumberQuest(Run.runId, TapsRef.current));
      QueryClient.invalidateQueries({ queryKey: ["number-quest"] });
    } catch (Error_) {
      SetProblem(apiErrorMessage(Error_));
    }
    SetStage("result");
  }, [Run, QueryClient]);

  async function Start() {
    SetStarting(true);
    SetProblem(null);
    try {
      const Sent = Date.now();
      const Data = await startNumberQuest();
      OffsetRef.current = ServerOffsetMs(Data.serverNow, Sent, Date.now());
      TapsRef.current = [];
      FoundRef.current = 0;
      LastFindRef.current = -1_000_000;
      FlashesRef.current = [];
      DoneRef.current = false;
      SetFound(0);
      SetResult(null);
      SetRun(Data);
      SetStage("playing");
    } catch (Error_) {
      SetProblem(apiErrorMessage(Error_));
    } finally {
      SetStarting(false);
    }
  }

  // Drawing, on the server's clock.
  useEffect(() => {
    if (!Run || !CanvasRef.current) return;
    const Canvas = CanvasRef.current;
    const Ctx = Canvas.getContext("2d");
    if (!Ctx) return;
    let Frame = 0;
    const Tick = () => {
      const Ratio = Math.min(window.devicePixelRatio || 1, 2);
      const Rect = Canvas.getBoundingClientRect();
      const Width = Math.max(1, Math.round(Rect.width * Ratio));
      const Height = Math.max(1, Math.round(Rect.height * Ratio));
      if (Canvas.width !== Width || Canvas.height !== Height) {
        Canvas.width = Width;
        Canvas.height = Height;
      }
      const Scale = Math.min(Width / Run.board.width, Height / Run.board.height);
      Ctx.setTransform(1, 0, 0, 1, 0, 0);
      Ctx.fillStyle = "#10162a";
      Ctx.fillRect(0, 0, Width, Height);
      Ctx.setTransform(Scale, 0, 0, Scale, (Width - Run.board.width * Scale) / 2, (Height - Run.board.height * Scale) / 2);
      const Hunt = DoneRef.current && FoundRef.current >= Run.board.lastNumber ? LastFindRef.current : Math.min(HuntNow(), Run.board.huntMs);
      Draw(Ctx, Run.board, Hunt, FoundRef.current, FlashesRef.current, Engine?.logo ?? null, performance.now());
      if (!DoneRef.current && HuntNow() >= Run.board.huntMs) Finish();
      Frame = requestAnimationFrame(Tick);
    };
    Frame = requestAnimationFrame(Tick);
    return () => cancelAnimationFrame(Frame);
  }, [Run, Engine, HuntNow, Finish]);

  function Tap(Event: React.PointerEvent<HTMLCanvasElement>) {
    if (!Run || DoneRef.current || Stage_ !== "playing") return;
    const At = HuntNow();
    if (At < 0 || At >= Run.board.huntMs) return;
    const Rect = Event.currentTarget.getBoundingClientRect();
    const Scale = Math.min(Rect.width / Run.board.width, Rect.height / Run.board.height);
    const X = (Event.clientX - Rect.left - (Rect.width - Run.board.width * Scale) / 2) / Scale;
    const Y = (Event.clientY - Rect.top - (Rect.height - Run.board.height * Scale) / 2) / Scale;
    const Next = FoundRef.current + 1;
    const Spot = Place(Run.board, Next, At);
    const Good = Math.hypot(X - Spot.x, Y - Spot.y) <= Run.board.hitRadius * 1.25 && At - LastFindRef.current >= 120;
    FlashesRef.current = [...FlashesRef.current.filter((Item) => performance.now() - Item.at < 400), { x: Good ? Spot.x : X, y: Good ? Spot.y : Y, at: performance.now(), good: Good }];
    // Every tap goes to the server, misses too, so it can replay the round.
    const Tapped: NumberQuestTap = { t: Math.round(At), x: Math.round(X * 10) / 10, y: Math.round(Y * 10) / 10, hit: Good };
    TapsRef.current = [...TapsRef.current, Good ? { ...Tapped, n: Next } : Tapped].slice(0, 600);
    if (!Good) return;
    FoundRef.current = Next;
    LastFindRef.current = Math.round(At);
    SetFound(Next);
    if (Next >= Run.board.lastNumber) Finish();
  }

  const Record = Result?.record ?? Overview.record;
  return (
    <PlayerFrame
      Label={`Number Quest${Overview.levelCode ? ` · ${Overview.levelCode}` : ""}`}
      Chip={Stage_ === "playing" || Stage_ === "finishing" ? <span className="mp-bs-phase mp-bs-phase-answer">{Found} / {Run?.board.lastNumber ?? 50}</span> : null}
      StageName={Stage_}
      Answering={Stage_ === "playing" || Stage_ === "finishing"}
      Screen={
        <>
          {Run ? (
            <canvas ref={CanvasRef} className="mp-bs-canvas mp-nq-canvas" onPointerDown={Tap} aria-label="Number Quest board: tap the numbers from 1 in order" />
          ) : (
            <div className="mp-bs-cover mp-nq-cover">
              <img src="/brain-smart/mathpath-logo.png" alt="MathPath" className="mp-bs-cover-logo" />
              <p className="mp-bs-eyebrow"><Sparkles size={14} aria-hidden="true" /> MathPath Brain Smart</p>
              <h1 className="mp-bs-cover-title">{Overview.title}</h1>
              <p className="mp-bs-skill">1 to {Overview.lastNumber} in {RoundLength(Overview.seconds, true)}</p>
            </div>
          )}
        </>
      }
    >
      <p className="mp-bs-eyebrow"><Target size={14} aria-hidden="true" /> Number Quest{Overview.levelCode ? ` · ${Overview.levelCode}` : ""}</p>
      <h2 className="mp-bs-title">{Overview.title}</h2>
      {Stage_ === "intro" ? (
        <>
          <p className="mp-bs-intro">{Overview.instruction}</p>
          <ul className="mp-bs-rules">
            <li><Clock3 size={15} aria-hidden="true" /> {RoundLength(Overview.seconds, true).replace(/^./, (C) => C.toUpperCase())}. The board turns slowly.</li>
            <li><Sparkles size={15} aria-hidden="true" /> A bonus game: play as often as you like. It never changes your marks.</li>
          </ul>
        </>
      ) : null}
      {Stage_ === "playing" || Stage_ === "finishing" ? (
        <div className="mp-nq-progress">
          <span className="mp-nq-count">{Found} <small>/ {Run?.board.lastNumber ?? 50}</small></span>
          <span className="mp-bs-wait">{Stage_ === "finishing" ? "Checking…" : `Tap ${Found + 1} on the board.`}</span>
        </div>
      ) : null}
      {Stage_ === "result" && Result ? (
        <div className={`mp-bs-score ${Result.highest >= Result.lastNumber ? "is-full" : ""}`}>
          <span className="mp-bs-score-value">{Result.highest}<small> / {Result.lastNumber}</small></span>
          <span>{Result.highest >= Result.lastNumber ? `All found in ${QuestSeconds(Result.completionMs)}` : Result.highest ? `You reached ${Result.highest}` : "Tap 1 first, then keep going in order"}{Result.isBest ? " · new personal best!" : ""}</span>
        </div>
      ) : null}
      {Record && Stage_ !== "playing" && Stage_ !== "finishing" ? (
        <dl className="mp-nq-records">
          <div><dt>First Try</dt><dd>{Record.first.highest} / {Overview.lastNumber}{Record.first.completionMs !== null ? ` · ${QuestSeconds(Record.first.completionMs)}` : ""}</dd></div>
          <div><dt><Trophy size={13} aria-hidden="true" /> Best</dt><dd>{Record.best.highest} / {Overview.lastNumber}{Record.best.completionMs !== null ? ` · ${QuestSeconds(Record.best.completionMs)}` : ""}</dd></div>
          <div><dt>Played</dt><dd>{Record.runs} {Record.runs === 1 ? "time" : "times"}</dd></div>
        </dl>
      ) : null}
      {Problem ? <p className="mp-bs-error">{Problem}</p> : null}
      {Stage_ === "intro" || Stage_ === "result" ? (
        <div className="mp-bs-actions">
          <Link href="/student/brain-smart" className="math-button-secondary"><ArrowLeft size={16} /> Back</Link>
          <button type="button" className="math-button-primary" disabled={Starting} onClick={Start}>
            {Starting ? <Loader2 size={16} className="animate-spin" /> : Stage_ === "result" ? <RotateCcw size={16} /> : <Target size={16} />}
            {Stage_ === "result" ? "Play Again" : "Start"}
          </button>
        </div>
      ) : null}
    </PlayerFrame>
  );
}
