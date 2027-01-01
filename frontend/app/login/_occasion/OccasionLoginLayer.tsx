"use client";

import { Component, useEffect, useRef } from "react";
import type { ReactNode } from "react";
import { OccasionArt, OccasionLookName, OccasionWords, type OccasionNow } from "@/lib/occasions";
import "@/components/occasions/festivals-2027.css";
import { Christmas } from "./painters/christmas";
import { Gurpurab, Kites, Lanterns, Sunrise } from "./painters/january2027";
import { NewYear } from "./painters/newYear";
import { Avenue } from "./painters/republicDay2027";
import type { MakePainter, Painter } from "./painters/painter";

// The sign-in page on a special day (2026-12-25): a picture of that day's cut
// scene behind the page, with its own lights moving over it. It only
// decorates: every part of the page keeps its own place and size (Shailesh:
// "everything else remains the same"), nothing here takes a click, and if any
// of it fails the page simply goes without.

/** Never let the decoration take the sign-in page down with it. */
export class OccasionBoundary extends Component<{ children: ReactNode }, { Failed: boolean }> {
  state = { Failed: false };
  static getDerivedStateFromError() {
    return { Failed: true };
  }
  render() {
    return this.state.Failed ? null : this.props.children;
  }
}

const PHONE = "(max-width: 899px)";
/** The backdrops' own sizes, the same for every occasion. */
const PLATE = { wide: { w: 2200, h: 1108 }, tall: { w: 1100, h: 900 } };
/** By the name of the look. A look with none is a still picture. */
const PAINTERS: Record<string, MakePainter> = {
  christmas: Christmas,
  "new-year": NewYear,
  "youth-day-2027": Sunrise,
  "makar-sankranti-2027": Kites,
  "guru-gobind-singh-2027": Gurpurab,
  "netaji-jayanti-2027": Lanterns,
  "republic-day-2027": Avenue,
};

/** Behind: the canvas on the picture. Front: the one over the hero. */
function StartScene(Layer: HTMLElement, Behind: HTMLCanvasElement, Front: HTMLCanvasElement, Paint: Painter) {
  const L = Behind.getContext("2d");
  const G = Front.getContext("2d");
  if (!L || !G) return () => {};
  const Phone = window.matchMedia(PHONE);
  const Reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  let W = 0;
  let H = 0;
  let Ratio = 1;
  let Raf = 0;
  let Last = 0;
  let Heavy = 0;
  let Thin = 1;

  function Fit() {
    const Box = Layer.getBoundingClientRect();
    const Next = { w: Math.round(Box.width), h: Math.round(Box.height) };
    if (Next.w < 2 || Next.h < 2 || (Next.w === W && Next.h === H)) return;
    W = Next.w;
    H = Next.h;
    Ratio = Math.min(window.devicePixelRatio || 1, 1.5);
    for (const Each of [Behind, Front]) {
      Each.width = Math.round(W * Ratio);
      Each.height = Math.round(H * Ratio);
    }
    // the words, the logo, the theme button and the form stay clear
    const Clear = [".mp-si-logo", ".mp-si-theme", ".mp-si-title", ".mp-si-sheet", ".mp-si-occ-title"].flatMap((Part) => {
      const R = Layer.parentElement?.querySelector(Part)?.getBoundingClientRect();
      return R && R.width ? [{ l: R.left - Box.left - 5, t: R.top - Box.top - 5, r: R.right - Box.left + 5, b: R.bottom - Box.top + 5 }] : [];
    });
    const Sheet = Layer.parentElement?.querySelector(".mp-si-sheet")?.getBoundingClientRect();
    const Stage = Phone.matches || !Sheet ? W : Sheet.left - Box.left;
    const Plate = Phone.matches ? PLATE.tall : PLATE.wide;
    // the same "cover, from the left" the picture itself uses
    const Scale = Math.max(W / Plate.w, H / Plate.h);
    const Top = (H - Plate.h * Scale) * 0.5;
    Paint.Fit({ W, H, Phone: Phone.matches, Clear, Stage, Wide: Plate.w * Scale, On: (X, Y) => [X * Plate.w * Scale, Y * Plate.h * Scale + Top] });
    if (Reduced.matches && Paint.Still && L && G) {
      for (const Each of [L, G]) Each.setTransform(Ratio, 0, 0, Ratio, 0, 0);
      Paint.Draw(4, L, G, 1);
    }
  }

  function Loop(Ms: number) {
    Raf = requestAnimationFrame(Loop);
    if (Ms - Last < 30 || !L || !G || !W) return; // thirty frames a second is plenty
    Last = Ms;
    const Before = performance.now();
    for (const Each of [L, G]) {
      Each.setTransform(Ratio, 0, 0, Ratio, 0, 0);
      Each.clearRect(0, 0, W, H);
    }
    Paint.Draw(Ms / 1000, L, G, Thin);
    // a struggling device gets less of it, then none
    Heavy = Heavy * 0.9 + (performance.now() - Before) * 0.1;
    if (Heavy > 7 && Thin > 0) {
      Thin = Math.max(0, Thin - 0.34);
      Heavy = 0;
    }
  }

  function Run() {
    cancelAnimationFrame(Raf);
    if (document.hidden || Reduced.matches) return;
    Raf = requestAnimationFrame(Loop);
  }

  Fit();
  Run();
  const Watch = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(Fit);
  Watch?.observe(Layer);
  document.addEventListener("visibilitychange", Run);
  return () => {
    cancelAnimationFrame(Raf);
    Watch?.disconnect();
    document.removeEventListener("visibilitychange", Run);
  };
}

export default function OccasionLoginLayer({ Now }: { Now: OccasionNow }) {
  const LayerRef = useRef<HTMLDivElement>(null);
  const BehindRef = useRef<HTMLCanvasElement>(null);
  const FrontRef = useRef<HTMLCanvasElement>(null);
  const { key: Key, phase: Phase, toGo: ToGo, year: Year } = Now;

  useEffect(() => {
    if (!LayerRef.current || !BehindRef.current || !FrontRef.current) return;
    const Make = PAINTERS[OccasionLookName({ key: Key, year: Year })];
    if (!Make) return;
    try {
      return StartScene(LayerRef.current, BehindRef.current, FrontRef.current, Make({ key: Key, phase: Phase, toGo: ToGo, year: Year }));
    } catch {
      return; // the still picture is enough
    }
  }, [Key, Phase, ToGo, Year]);

  const Words = OccasionWords(Now);
  return (
    <>
      <div className="mp-si-occ" ref={LayerRef} aria-hidden="true" data-testid="login-occasion">
        <picture>
          <source media={PHONE} srcSet={OccasionArt(Now, "login-tall.webp")} />
          <img src={OccasionArt(Now, "login-wide.webp")} alt="" decoding="async" fetchPriority="high" draggable={false} />
        </picture>
        <canvas ref={BehindRef} />
      </div>
      <canvas className="mp-si-occ-air" ref={FrontRef} aria-hidden="true" />
      <div className="mp-si-occ-lights" aria-hidden="true">
        <i />
        <i />
        <i />
      </div>
      {Words.long === Words.short ? (
        <p className={`mp-si-occ-title is-${Phase}`}>{Words.long}</p>
      ) : (
        <p className={`mp-si-occ-title is-${Phase}`}>
          <span className="is-long">{Words.long}</span>
          <span className="is-short">{Words.short}</span>
        </p>
      )}
    </>
  );
}
