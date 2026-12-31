"use client";

// 2026-12-25 (Shailesh): the day's cut scene over the dashboard
// (public/cutscenes/occasion.html). It runs in an iframe, so a scene that
// cannot start never takes the dashboard down: the person sees a still picture
// of the same scene with the same wish instead.

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { OCCASIONS, OccasionArt, OccasionLookName, type OccasionNow } from "@/lib/occasions";
import "./occasions.css";

const LOAD_TIMEOUT_MS = 10000;
const FADE_MS = 450;

export type OccasionWish = { title: string; firstName: string; line: string; belated?: boolean };

/** Which festival, and of which year. */
export type FestivalYear = Pick<OccasionNow, "key" | "year">;

const Warmed = new Set<string>();
/** The small files of a scene (all but the film, which plays while it arrives), fetched while the page is quiet. */
export function WarmOccasionScene(Festival: FestivalYear) {
  const Name = OccasionLookName(Festival);
  if (Warmed.has(Name)) return;
  Warmed.add(Name);
  const V = OCCASIONS[Festival.key].SceneVersion;
  PreloadOpening(Festival);
  for (const File of [`occasion.html?scene=${Name}&v=${V}`, `occasion/scene.js?v=${V}`, `occasion/looks.js?v=${V}`, `occasion/audio/${Name}.mp3?v=${V}`, "occasion/fonts/great-vibes.woff2", "occasion/fonts/gabarito.woff2"]) fetch(`/cutscenes/${File}`).then((Response) => Response.arrayBuffer()).catch(() => undefined);
}

/** Its opening picture, shown the moment the scene is wanted. */
export function PreloadOpening(Festival: FestivalYear) {
  const Tall = window.matchMedia("(max-aspect-ratio: 19/20)").matches;
  const Picture = new Image();
  Picture.src = `/occasions/${OccasionLookName(Festival)}/opening-${Tall ? "tall" : "wide"}.webp`;
}

/** The small line above the greeting. */
const Eyebrow = (Wish: OccasionWish) => (Wish.belated ? "Belated Wishes From MathPath" : "MathPath Wishes You");

type Phase = "building" | "ready" | "still";

/**
 * Show false: the scene is built out of sight, ready to start (the sign-in
 * page does this while the person signs in). Show true: the opening picture is
 * there at once and the scene takes over from it without a break.
 * After: what the button says once pressed, when a page is about to open; the
 * scene then stays up until that page replaces it.
 */
export function OccasionOverlay({ Occasion, Wish, Show = true, After = "", OnDone }: { Occasion: FestivalYear; Wish: OccasionWish | null; Show?: boolean; After?: string; OnDone: () => void }) {
  const [PhaseState, SetPhase] = useState<Phase>("building");
  const [Live, SetLive] = useState(false);
  // shown before it was built: the opening picture is painted first, then the building starts
  const [Building, SetBuilding] = useState(!Show);
  const FrameRef = useRef<HTMLIFrameElement>(null);
  const PanelRef = useRef<HTMLDivElement>(null);
  const DoneRef = useRef(false);
  const ShowRef = useRef(Show);
  ShowRef.current = Show;
  const Look = OCCASIONS[Occasion.key];
  const Name = OccasionLookName(Occasion);
  const TheDay = { key: Occasion.key, year: Occasion.year, phase: "day", toGo: 0 } as const;

  const Done = useCallback(() => {
    if (DoneRef.current || !ShowRef.current) return;
    DoneRef.current = true;
    OnDone();
  }, [OnDone]);

  useEffect(() => {
    const OnMessage = (Event: MessageEvent) => {
      if (Event.origin !== window.location.origin || !FrameRef.current || Event.source !== FrameRef.current.contentWindow) return;
      const Kind = Event.data?.type;
      if (Kind === "mathpath-occasion-ready") SetPhase((Now) => (Now === "building" ? "ready" : Now));
      else if (Kind === "mathpath-occasion-error") SetPhase("still");
      else if (Kind === "mathpath-occasion-done") Done();
    };
    const OnKey = (Event: KeyboardEvent) => {
      if (Event.key !== "Escape" || !ShowRef.current) return;
      Event.preventDefault();
      Done();
    };
    window.addEventListener("message", OnMessage);
    window.addEventListener("keydown", OnKey);
    return () => {
      window.removeEventListener("message", OnMessage);
      window.removeEventListener("keydown", OnKey);
    };
  }, [Done]);

  useEffect(() => {
    if (Building) return;
    let Second = 0;
    const First = requestAnimationFrame(() => {
      Second = requestAnimationFrame(() => SetBuilding(true));
    });
    return () => {
      cancelAnimationFrame(First);
      cancelAnimationFrame(Second);
    };
  }, [Building]);

  // out of sight means out of reach too: no tabbing into it from the form
  useEffect(() => {
    PanelRef.current?.toggleAttribute("inert", !Show);
  }, [Show]);

  // too slow to arrive: the still picture, not a long wait
  useEffect(() => {
    if (!Show || PhaseState !== "building") return;
    const Timer = window.setTimeout(() => SetPhase("still"), LOAD_TIMEOUT_MS);
    return () => window.clearTimeout(Timer);
  }, [Show, PhaseState]);

  // the scene starts as it comes into view; the name and the wish travel with
  // that message, never in an address
  useEffect(() => {
    if (!Show || !Wish || PhaseState !== "ready") return;
    SetLive(true);
    FrameRef.current?.focus();
    const Timer = window.setTimeout(() => {
      FrameRef.current?.contentWindow?.postMessage(
        { type: "mathpath-occasion-start", text: { eyebrow: Eyebrow(Wish), title: Wish.title, name: `${Wish.firstName},`, line: Wish.line, after: After } },
        window.location.origin,
      );
    }, 60);
    return () => window.clearTimeout(Timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [Show, PhaseState]);

  // the page behind neither scrolls nor redraws, and focus comes back after
  useEffect(() => {
    if (!Show) return;
    const Before = document.activeElement as HTMLElement | null;
    const Overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    PanelRef.current?.focus();
    const Root = document.documentElement;
    const Timer = window.setTimeout(() => Root.setAttribute("data-occasion-scene", "open"), FADE_MS);
    return () => {
      window.clearTimeout(Timer);
      Root.removeAttribute("data-occasion-scene");
      document.body.style.overflow = Overflow;
      Before?.focus?.({ preventScroll: true });
    };
  }, [Show]);

  const Dialog = Show ? ({ role: "dialog", "aria-modal": true, "aria-label": Wish?.title ?? Look.Title, tabIndex: -1 } as const) : ({ "aria-hidden": true } as const);
  return createPortal(
    <div ref={PanelRef} className={`mp-occ-scene${Show ? "" : " is-waiting"}`} data-testid="occasion-scene" {...Dialog}>
      {PhaseState !== "still" ? (
        <>
          {Show ? (
            <div className="mp-occ-opening" data-occasion={Name} aria-hidden="true">
              <picture>
                <source media="(max-aspect-ratio: 19/20)" srcSet={`/occasions/${Name}/opening-tall.webp`} />
                <img src={`/occasions/${Name}/opening-wide.webp`} alt="" />
              </picture>
              <i />
              <i />
            </div>
          ) : null}
          {Building ? (
            <iframe
              ref={FrameRef}
              src={`/cutscenes/occasion.html?scene=${Name}&v=${Look.SceneVersion}`}
              title={Look.Title}
              allow="autoplay"
              tabIndex={Show ? 0 : -1}
              style={{ opacity: Live ? 1 : 0 }}
            />
          ) : null}
        </>
      ) : Show && Wish ? (
        <div className="mp-occ-still">
          <picture>
            <source media="(max-aspect-ratio: 19/20)" srcSet={OccasionArt(TheDay, "login-tall.webp")} />
            <img src={OccasionArt(TheDay, "login-wide.webp")} alt="" />
          </picture>
          <div className="mp-occ-still-card">
            <p className="mp-occ-still-eyebrow">{Eyebrow(Wish)}</p>
            <p className="mp-occ-still-title">{Wish.title}</p>
            <p className="mp-occ-still-name">{Wish.firstName},</p>
            <p className="mp-occ-still-line">{Wish.line}</p>
            <button type="button" onClick={Done} autoFocus>
              Continue
            </button>
          </div>
        </div>
      ) : null}
      {Show && !Live && PhaseState !== "still" ? (
        <button type="button" className="mp-occ-skip" onClick={Done}>
          Skip
        </button>
      ) : null}
    </div>,
    document.body,
  );
}
