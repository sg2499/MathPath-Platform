"use client";

import { Component, useEffect, useRef } from "react";
import type { ReactNode } from "react";
import type { OccasionKey } from "@/lib/occasions";
import { OCCASIONS } from "@/lib/occasions";
import { TALL, WIDE } from "./christmasLights";

// The sign-in page on a special day (2026-12-25): a picture of that day's cut
// scene behind the page, with its lights twinkling and snow falling over it.
// It only decorates: every part of the page keeps its own place and size
// (Shailesh: "everything else remains the same"), nothing here takes a click,
// and if any of it fails the page simply goes without.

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
// the two backdrops: size, the bulbs, and the star (x, y, size)
const PLATE = {
  wide: { w: 2200, h: 1108, lights: WIDE, star: [0.048, 0.423, 0.07] },
  tall: { w: 1100, h: 900, lights: TALL, star: [0.115, 0.384, 0.12] },
};
const TINTS = ["255,176,84", "255,178,88", "255,192,110", "255,84,60", "255,178,88", "96,160,255", "255,184,96", "100,236,130"];

function Glow(Tint: string) {
  const Sprite = document.createElement("canvas");
  Sprite.width = Sprite.height = 48;
  const G = Sprite.getContext("2d");
  if (!G) return Sprite;
  const Ring = G.createRadialGradient(24, 24, 0, 24, 24, 24);
  Ring.addColorStop(0, "rgba(255,250,236,1)");
  Ring.addColorStop(0.16, `rgba(${Tint},0.85)`);
  Ring.addColorStop(0.45, `rgba(${Tint},0.2)`);
  Ring.addColorStop(1, `rgba(${Tint},0)`);
  G.fillStyle = Ring;
  G.fillRect(0, 0, 48, 48);
  return Sprite;
}

/** Tree: the canvas on the picture (its lights). Air: the one in front of the hero (the snow). */
function StartScene(Layer: HTMLElement, Tree: HTMLCanvasElement, Air: HTMLCanvasElement) {
  const L = Tree.getContext("2d");
  const G = Air.getContext("2d");
  if (!L || !G) return () => {};
  const Phone = window.matchMedia(PHONE);
  const Reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const Bulbs = TINTS.map(Glow);
  const Star = Glow("255,206,120");
  let W = 0;
  let H = 0;
  let Ratio = 1;
  let Lights: { x: number; y: number; s: number; tint: number; speed: number; phase: number }[] = [];
  let Flakes: { x: number; y: number; r: number; v: number; sway: number; phase: number; a: number }[] = [];
  let StarAt = { x: 0, y: 0, s: 0 };
  // the words, the logo, the theme button and the form stay clear: no snow falls over them
  let Clear: { l: number; t: number; r: number; b: number }[] = [];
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
    for (const Each of [Tree, Air]) {
      Each.width = Math.round(W * Ratio);
      Each.height = Math.round(H * Ratio);
    }
    Clear = [".mp-si-logo", ".mp-si-theme", ".mp-si-title", ".mp-si-sheet"].flatMap((Part) => {
      const R = Layer.parentElement?.querySelector(Part)?.getBoundingClientRect();
      return R ? [{ l: R.left - Box.left - 5, t: R.top - Box.top - 5, r: R.right - Box.left + 5, b: R.bottom - Box.top + 5 }] : [];
    });
    const Plate = Phone.matches ? PLATE.tall : PLATE.wide;
    // the same "cover, from the left" the picture itself uses
    const Scale = Math.max(W / Plate.w, H / Plate.h);
    const Top = (H - Plate.h * Scale) * 0.5;
    Lights = [];
    for (let I = 0; I < Plate.lights.length; I += 3) {
      const Seed = (I * 0.618) % 1;
      if (Seed > 0.62) continue; // most of them twinkle, the rest stay as painted
      Lights.push({
        x: (Plate.lights[I] / 1e4) * Plate.w * Scale,
        y: (Plate.lights[I + 1] / 1e4) * Plate.h * Scale + Top,
        s: Math.max(6, Plate.w * Scale * (Phone.matches ? 0.016 : 0.0062)),
        tint: Plate.lights[I + 2],
        speed: 0.7 + Seed * 2.6,
        phase: Seed * 40,
      });
    }
    const [StarX, StarY, StarSize] = Plate.star;
    StarAt = { x: StarX * Plate.w * Scale, y: StarY * Plate.h * Scale + Top, s: StarSize * Plate.w * Scale };
    const Count = Math.round(Math.min(120, (W * H) / (Phone.matches ? 4200 : 8200)));
    Flakes = Array.from({ length: Count }, (_, I) => {
      const Near = Math.pow((I * 0.754877) % 1, 2.4);
      return {
        x: ((I * 0.618034) % 1) * W,
        y: ((I * 0.324718) % 1) * H,
        r: 0.8 + Near * (Phone.matches ? 1.7 : 2.6),
        v: 13 + Near * 30 + ((I * 0.41) % 1) * 8,
        sway: 7 + ((I * 0.27) % 1) * 15,
        phase: I * 1.7,
        a: 0.42 + Near * 0.4,
      };
    });
  }

  function Draw(Ms: number) {
    if (!G || !L) return;
    const T = Ms / 1000;
    for (const Each of [L, G]) {
      Each.setTransform(Ratio, 0, 0, Ratio, 0, 0);
      Each.clearRect(0, 0, W, H);
    }
    L.globalCompositeOperation = "lighter";
    for (const Bulb of Lights) {
      const Wave = 0.5 + 0.5 * Math.sin(T * Bulb.speed + Bulb.phase);
      L.globalAlpha = 0.06 + 0.8 * Wave * Wave * Wave;
      const S = Bulb.s * (1 + 0.7 * Wave);
      L.drawImage(Bulbs[Bulb.tint] || Bulbs[0], Bulb.x - S / 2, Bulb.y - S / 2, S, S);
    }
    const Pulse = 0.5 + 0.5 * Math.sin(T * 1.3);
    L.globalAlpha = 0.1 + 0.2 * Pulse;
    const StarSize = StarAt.s * (0.9 + 0.22 * Pulse);
    L.drawImage(Star, StarAt.x - StarSize / 2, StarAt.y - StarSize / 2, StarSize, StarSize);
    G.fillStyle = "#f2f6ff";
    const Shown = Math.round(Flakes.length * Thin);
    for (let I = 0; I < Shown; I += 1) {
      const F = Flakes[I];
      const Y = (F.y + T * F.v) % (H + 12);
      const X = (((F.x + Math.sin(T * 0.6 + F.phase) * F.sway + T * 5) % W) + W) % W;
      if (Clear.some((R) => X > R.l && X < R.r && Y - 6 > R.t && Y - 6 < R.b)) continue;
      G.globalAlpha = F.a;
      G.beginPath();
      G.arc(X, Y - 6, F.r, 0, 6.2832);
      G.fill();
    }
    G.globalAlpha = 1;
  }

  function Loop(Ms: number) {
    Raf = requestAnimationFrame(Loop);
    if (Ms - Last < 30) return; // thirty frames a second is plenty for snow
    Last = Ms;
    const Before = performance.now();
    Draw(Ms);
    // a struggling device gets less snow, then none
    Heavy = Heavy * 0.9 + (performance.now() - Before) * 0.1;
    if (Heavy > 7 && Thin > 0) {
      Thin = Math.max(0, Thin - 0.34);
      Heavy = 0;
    }
  }

  function Run() {
    cancelAnimationFrame(Raf);
    if (document.hidden) return;
    if (Reduced.matches) {
      return;
    }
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

export default function OccasionLoginLayer({ Occasion, Belated }: { Occasion: OccasionKey; Belated: boolean }) {
  const LayerRef = useRef<HTMLDivElement>(null);
  const TreeRef = useRef<HTMLCanvasElement>(null);
  const AirRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (!LayerRef.current || !TreeRef.current || !AirRef.current) return;
    try {
      return StartScene(LayerRef.current, TreeRef.current, AirRef.current);
    } catch {
      return; // the still picture is enough
    }
  }, [Occasion]);

  return (
    <>
      <div className="mp-si-occ" ref={LayerRef} aria-hidden="true" data-testid="login-occasion">
        <picture>
          <source media={PHONE} srcSet={`/occasions/${Occasion}/login-tall.webp`} />
          <img src={`/occasions/${Occasion}/login-wide.webp`} alt="" decoding="async" fetchPriority="high" draggable={false} />
        </picture>
        <canvas ref={TreeRef} />
      </div>
      <canvas className="mp-si-occ-air" ref={AirRef} aria-hidden="true" />
      <div className="mp-si-occ-lights" aria-hidden="true">
        <i />
        <i />
        <i />
      </div>
      {Belated ? (
        <p className="mp-si-occ-title is-belated">
          <span className="is-long">{OCCASIONS[Occasion].Belated}</span>
          <span className="is-short">{OCCASIONS[Occasion].BelatedShort}</span>
        </p>
      ) : (
        <p className="mp-si-occ-title">{OCCASIONS[Occasion].Title}</p>
      )}
    </>
  );
}
