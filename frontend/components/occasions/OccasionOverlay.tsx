"use client";

// 2026-12-25 (Shailesh): the day's cut scene over the dashboard
// (public/cutscenes/occasion.html). It runs in an iframe, so a scene that
// cannot start never takes the dashboard down: the person sees a still picture
// of the same scene with the same wish instead.

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { OCCASIONS, type OccasionKey } from "@/lib/occasions";
import "./occasions.css";

const LOAD_TIMEOUT_MS = 16000;
const FADE_MS = 550;

export type OccasionWish = { title: string; firstName: string; line: string };

/** Everything the scene loads, fetched while the dashboard is still in use. */
function SceneFiles(Key: OccasionKey) {
  const V = OCCASIONS[Key].SceneVersion;
  const Vendor = "/cutscenes/rank/vendor/";
  return [
    `/cutscenes/occasion.html?scene=${Key}&v=${V}`,
    `/cutscenes/occasion/scene.js?v=${V}`,
    `/cutscenes/occasion/${Key}.js?v=${V}`,
    `/cutscenes/occasion/audio/${Key}.mp3?v=${V}`,
    "/cutscenes/occasion/fonts/great-vibes.woff2",
    "/cutscenes/occasion/fonts/gabarito.woff2",
    ...["three.module.min.js", "three.core.min.js", "postprocessing/EffectComposer.js", "postprocessing/RenderPass.js", "postprocessing/UnrealBloomPass.js", "postprocessing/OutputPass.js", "postprocessing/FXAAPass.js", "postprocessing/Pass.js", "postprocessing/ShaderPass.js", "postprocessing/MaskPass.js", "shaders/CopyShader.js", "shaders/LuminosityHighPassShader.js", "shaders/OutputShader.js", "shaders/FXAAShader.js"].map((File) => Vendor + File),
  ];
}

const Fetched = new Map<OccasionKey, Promise<boolean>>();
/** True once the files are in the browser's cache; false if they could not be fetched. */
export function PrefetchOccasionScene(Key: OccasionKey): Promise<boolean> {
  let Job = Fetched.get(Key);
  if (!Job) {
    Job = Promise.all(SceneFiles(Key).map((Url) => fetch(Url).then((Response) => (Response.ok ? Response.arrayBuffer() : Promise.reject(new Error(Url))))))
      .then(() => true)
      .catch(() => {
        Fetched.delete(Key);
        return false;
      });
    Fetched.set(Key, Job);
  }
  return Job;
}

type Phase = "loading" | "playing" | "still";

export function OccasionOverlay({ Occasion, Wish, OnDone }: { Occasion: OccasionKey; Wish: OccasionWish; OnDone: () => void }) {
  const [PhaseState, SetPhase] = useState<Phase>("loading");
  const FrameRef = useRef<HTMLIFrameElement>(null);
  const PanelRef = useRef<HTMLDivElement>(null);
  const DoneRef = useRef(false);
  const Look = OCCASIONS[Occasion];

  const Done = useCallback(() => {
    if (DoneRef.current) return;
    DoneRef.current = true;
    OnDone();
  }, [OnDone]);

  useEffect(() => {
    const OnMessage = (Event: MessageEvent) => {
      if (Event.origin !== window.location.origin || !FrameRef.current || Event.source !== FrameRef.current.contentWindow) return;
      const Kind = Event.data?.type;
      if (Kind === "mathpath-occasion-ready") SetPhase((Now) => (Now === "loading" ? "playing" : Now));
      else if (Kind === "mathpath-occasion-error") SetPhase("still");
      else if (Kind === "mathpath-occasion-done") Done();
    };
    const OnKey = (Event: KeyboardEvent) => {
      if (Event.key !== "Escape") return;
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

  // too slow to arrive: the still picture, not a long dark wait
  useEffect(() => {
    if (PhaseState !== "loading") return;
    const Timer = window.setTimeout(() => SetPhase("still"), LOAD_TIMEOUT_MS);
    return () => window.clearTimeout(Timer);
  }, [PhaseState]);

  // the scene starts once it is fully faded in; the name and the wish travel
  // with that message, never in an address
  useEffect(() => {
    if (PhaseState !== "playing") return;
    FrameRef.current?.focus();
    const Timer = window.setTimeout(() => {
      FrameRef.current?.contentWindow?.postMessage(
        { type: "mathpath-occasion-start", text: { title: Wish.title, name: `${Wish.firstName},`, line: Wish.line } },
        window.location.origin,
      );
    }, FADE_MS);
    return () => window.clearTimeout(Timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [PhaseState]);

  // the page behind neither scrolls nor redraws, and focus comes back after
  useEffect(() => {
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
  }, []);

  return createPortal(
    <div ref={PanelRef} className="mp-occ-scene" role="dialog" aria-modal="true" aria-label={Wish.title} tabIndex={-1} data-testid="occasion-scene">
      {PhaseState !== "still" ? (
        <iframe
          ref={FrameRef}
          src={`/cutscenes/occasion.html?scene=${Occasion}&v=${Look.SceneVersion}`}
          title={Wish.title}
          allow="autoplay"
          style={{ opacity: PhaseState === "playing" ? 1 : 0 }}
        />
      ) : (
        <div className="mp-occ-still">
          <picture>
            <source media="(max-aspect-ratio: 19/20)" srcSet={`/occasions/${Occasion}/login-tall.webp`} />
            <img src={`/occasions/${Occasion}/login-wide.webp`} alt="" />
          </picture>
          <div className="mp-occ-still-card">
            <p className="mp-occ-still-title">{Wish.title}</p>
            <p className="mp-occ-still-name">{Wish.firstName},</p>
            <p className="mp-occ-still-line">{Wish.line}</p>
            <button type="button" onClick={Done} autoFocus>
              Continue
            </button>
          </div>
        </div>
      )}
      {PhaseState === "loading" ? (
        <button type="button" className="mp-occ-skip" onClick={Done}>
          Skip
        </button>
      ) : null}
    </div>,
    document.body,
  );
}
