// The bridge's lights glitter on the picture and paper lanterns climb behind
// the hero, a few at dusk and more each night; on New Year's Day flowers of
// light open in the sky. A little gold dust drifts up in front.
import { TALL, WIDE } from "./newYearLights";
import { Glow, IsClear, type MakePainter, type Room } from "./painter";

const TINTS = ["255,176,72", "255,92,110", "92,150,255", "196,116,255", "96,232,160"];
const EVERY = 0.95; // seconds between two flowers of light
const LIFE = 2.5;

const Rnd = (I: number, K: number) => {
  const V = Math.sin(I * 12.9898 + K * 78.233) * 43758.5453;
  return V - Math.floor(V);
};

function LanternSprite() {
  const Sprite = document.createElement("canvas");
  Sprite.width = Sprite.height = 72;
  const G = Sprite.getContext("2d");
  if (!G) return Sprite;
  const Halo = G.createRadialGradient(36, 38, 2, 36, 38, 36);
  Halo.addColorStop(0, "rgba(255,170,80,0.5)");
  Halo.addColorStop(1, "rgba(255,140,50,0)");
  G.fillStyle = Halo;
  G.fillRect(0, 0, 72, 72);
  const Paper = G.createLinearGradient(0, 18, 0, 52);
  Paper.addColorStop(0, "#c8561d");
  Paper.addColorStop(0.55, "#ff9a3c");
  Paper.addColorStop(1, "#fff0b8");
  G.fillStyle = Paper;
  G.beginPath();
  G.moveTo(27, 52);
  G.bezierCurveTo(20, 38, 20, 22, 29, 19);
  G.quadraticCurveTo(36, 16, 43, 19);
  G.bezierCurveTo(52, 22, 52, 38, 45, 52);
  G.closePath();
  G.fill();
  return Sprite;
}

export const NewYear: MakePainter = (Now) => {
  const Day = Now.phase !== "soon";
  const Lanterns = Day ? 12 : Now.toGo > 1 ? 3 : 9;
  const Bulb = Glow(TINTS[0]);
  const Tones = TINTS.map(Glow);
  const Paper = LanternSprite();
  let Room: Room | null = null;
  let Bulbs: { x: number; y: number; speed: number; phase: number }[] = [];

  /** They open where the sky can be seen: right of the hero, left of it, then high above it. */
  function Flowers(T: number, L: CanvasRenderingContext2D, Thin: number) {
    if (!Room) return;
    const { W, H, Clear, Phone, Stage } = Room;
    const First = Math.floor((T - LIFE) / EVERY) + 1;
    L.lineCap = "round";
    for (let N = Math.max(0, First); N * EVERY <= T; N += 1) {
      const Age = T - N * EVERY;
      const K = Age / LIFE;
      if (K >= 1) continue;
      const Side = N % 3;
      const X = Stage * (Side === 0 ? 0.84 + 0.12 * Rnd(N, 1) : Side === 1 ? 0.03 + 0.13 * Rnd(N, 1) : 0.3 + 0.4 * Rnd(N, 1));
      const Y = H * (Side === 2 ? 0.1 + 0.05 * Rnd(N, 2) : 0.17 + 0.15 * Rnd(N, 2));
      if (IsClear(Clear, X, Y)) continue;
      const R = Math.min(Stage, H) * (Phone ? 0.3 : 0.23) * (0.8 + 0.4 * Rnd(N, 3));
      const Tint = TINTS[N % TINTS.length];
      const Tone = Tones[N % TINTS.length];
      const Fade = Math.pow(1 - K, 0.9);
      const Head = 1 - Math.exp(-Age * 3);
      const Tail = 1 - Math.exp(-Math.max(0, Age - 0.3 - 0.25 * K) * 3);
      const Drop = 34 * Age * Age * (H / 900);
      if (Age < 0.5) {
        const Flash = R * (0.7 + Age * 3);
        L.globalAlpha = 0.9 * (1 - Age / 0.5);
        L.drawImage(Tone, X - Flash / 2, Y - Flash / 2, Flash, Flash);
      }
      // a full bloom: petals all the way in, each a long trail with a bright tip
      const Count = Math.round((Phone ? 54 : 92) * Math.max(0.45, Thin));
      for (let I = 0; I < Count; I += 1) {
        const Turn = I * 2.39996 + N;
        const Far = R * Math.pow((I + 0.5) / Count, 0.42) * (0.92 + 0.14 * Rnd(I, N));
        const HX = X + Math.cos(Turn) * Far * Head;
        const HY = Y + Math.sin(Turn) * Far * Head + Drop;
        const TX = X + Math.cos(Turn) * Far * Tail;
        const TY = Y + Math.sin(Turn) * Far * Tail + Drop * 0.6;
        // no part of a trail crosses the words
        if ([0, 0.25, 0.5, 0.75, 1].some((M) => IsClear(Clear, TX + (HX - TX) * M, TY + (HY - TY) * M))) continue;
        const Spark = K > 0.55 ? 0.45 + 0.55 * Math.sin(T * 26 + I * 7) ** 2 : 1;
        L.strokeStyle = `rgb(${I % 5 === 0 ? "255,226,170" : Tint})`;
        L.lineWidth = (Phone ? 1.6 : 2.4) * (1 - 0.45 * K);
        L.globalAlpha = Fade * 0.7 * Spark;
        L.beginPath();
        L.moveTo(TX, TY);
        L.lineTo(HX, HY);
        L.stroke();
        const S = (Phone ? 12 : 18) * (1 - 0.3 * K);
        L.globalAlpha = Math.min(1, Fade * 1.2) * Spark;
        L.drawImage(Tone, HX - S / 2, HY - S / 2, S, S);
      }
    }
  }

  return {
    Fit(Next) {
      Room = Next;
      const Places = Next.Phone ? TALL : WIDE;
      Bulbs = [];
      for (let I = 0; I < Places.length; I += 2) {
        const [X, Y] = Next.On(Places[I] / 1e4, Places[I + 1] / 1e4);
        Bulbs.push({ x: X, y: Y, speed: 0.8 + 2.4 * Rnd(I, 5), phase: I * 0.8 });
      }
    },
    Draw(T, L, G, Thin) {
      if (!Room) return;
      const { W, H, Clear, Phone } = Room;
      L.globalCompositeOperation = "lighter";
      const Bright = Now.toGo > 1 ? 0.35 : 1;
      for (const B of Bulbs) {
        const Wave = 0.5 + 0.5 * Math.sin(T * B.speed + B.phase);
        L.globalAlpha = (0.08 + 0.72 * Wave * Wave) * Bright;
        const S = (Phone ? 8 : 10) * (1 + 0.5 * Wave);
        L.drawImage(Bulb, B.x - S / 2, B.y - S / 2, S, S);
      }
      if (Day) Flowers(T, L, Thin);
      L.globalCompositeOperation = "source-over";
      const Sky = H * 0.72;
      for (let I = 0; I < Lanterns; I += 1) {
        const Near = Rnd(I, 11);
        const Y = Sky - ((Rnd(I, 12) * Sky + T * (5 + 7 * Near)) % (Sky + 60));
        const X = W * ((I * 0.618034 + 0.08) % 1) + Math.sin(T * 0.25 + I * 2.1) * 14;
        const S = (Phone ? 26 : 34) * (0.55 + 0.75 * Near);
        if (IsClear(Clear, X, Y) || Clear.some((C) => X + S * 0.4 > C.l && X - S * 0.4 < C.r && Y + S * 0.4 > C.t && Y - S * 0.4 < C.b)) continue;
        L.globalAlpha = Math.min(1, Math.max(0, (Sky - Y) / 70)) * (0.8 + 0.2 * Math.sin(T * 4 + I * 5));
        L.drawImage(Paper, X - S / 2, Y - S / 2, S, S);
      }
      L.globalAlpha = 1;
      const Dust = Math.round((Phone ? 16 : 34) * (Now.toGo > 1 ? 0.4 : 1) * Thin);
      for (let I = 0; I < Dust; I += 1) {
        const Y = H - ((Rnd(I, 21) * H + T * (8 + 16 * Rnd(I, 22))) % (H + 10));
        const X = (((Rnd(I, 23) * W + Math.sin(T * 0.5 + I) * 16) % W) + W) % W;
        if (IsClear(Clear, X, Y)) continue;
        const S = 4 + 5 * Rnd(I, 24);
        G.globalAlpha = 0.18 + 0.5 * Math.pow(0.5 + 0.5 * Math.sin(T * 1.7 + I * 3), 2);
        G.drawImage(Bulb, X - S / 2, Y - S / 2, S, S);
      }
      G.globalAlpha = 1;
    },
  };
};
