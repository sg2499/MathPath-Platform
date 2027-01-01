// What moves on the sign-in page on the January festivals of 2027: birds over
// the morning sea, kites over the field (sparks the night before), lamps by
// the water, and the march of lanterns up the valley road.
import { LAMPS, ROAD } from "./january2027Places";
import { Glow, IsClear, type Box, type MakePainter, type Room } from "./painter";

const TAU = Math.PI * 2;

export const Rnd = (I: number, K: number) => {
  const V = Math.sin(I * 12.9898 + K * 78.233) * 43758.5453;
  return V - Math.floor(V);
};

/** 1 well away from every word, down to 0 at R from one: things fade as they come near, they never blink out. */
export function Away(Clear: Box[], X: number, Y: number, R: number) {
  let Least = 1;
  for (const C of Clear) {
    const Far = Math.hypot(Math.max(C.l - X, 0, X - C.r), Math.max(C.t - Y, 0, Y - C.b));
    Least = Math.min(Least, Math.max(0, Math.min(1, (Far - R) / 26)));
  }
  return Least;
}

export function Stars(T: number, L: CanvasRenderingContext2D, Star: HTMLCanvasElement, { W, H, Clear, Phone }: Room, Count: number) {
  L.globalCompositeOperation = "lighter";
  for (let I = 0; I < Count; I += 1) {
    const X = Rnd(I, 1) * W;
    const Y = Rnd(I, 2) * H * 0.42;
    if (IsClear(Clear, X, Y)) continue;
    const S = (Phone ? 5 : 7) * (0.7 + Rnd(I, 3));
    L.globalAlpha = 0.12 + 0.6 * Math.pow(0.5 + 0.5 * Math.sin(T * (0.6 + 1.6 * Rnd(I, 4)) + I * 5), 3);
    L.drawImage(Star, X - S / 2, Y - S / 2, S, S);
  }
  L.globalAlpha = 1;
  L.globalCompositeOperation = "source-over";
}

/** Youth Day: the birds of the rock on the wing, and the sun's road glinting on the water. */
export const Sunrise: MakePainter = (Now) => {
  const Day = Now.phase !== "soon";
  const Star = Glow("190,206,255");
  const Glint = Glow("255,206,140");
  let Room: Room | null = null;
  return {
    Fit(Next) {
      Room = Next;
    },
    Draw(T, L, G, Thin) {
      if (!Room) return;
      const { W, H, Clear, Phone, On, Stage } = Room;
      if (!Day) {
        Stars(T, L, Star, Room, Math.round((Phone ? 22 : 44) * Thin));
        return;
      }
      L.globalCompositeOperation = "lighter";
      const Sun = Phone ? 0.63 : 0.545;
      for (let I = 0; I < 46 * Thin; I += 1) {
        const Down = Math.pow(Rnd(I, 11), 0.8);
        const [X, Y] = On(Sun + (Rnd(I, 12) - 0.5) * (0.06 + 0.22 * Down), 0.665 + 0.32 * Down);
        const Wave = Math.pow(0.5 + 0.5 * Math.sin(T * (1.1 + 1.7 * Rnd(I, 13)) + I * 3), 4);
        if (IsClear(Clear, X, Y)) continue;
        const S = (Phone ? 9 : 14) * (0.6 + Down);
        L.globalAlpha = 0.5 * Wave;
        L.drawImage(Glint, X - S * 1.3, Y - S / 4, S * 2.6, S / 2);
      }
      L.globalCompositeOperation = "source-over";
      L.lineCap = "round";
      L.lineJoin = "round";
      for (let I = 0; I < (Phone ? 9 : 20); I += 1) {
        const Turn = T * (0.05 + 0.03 * Rnd(I, 21)) * (I % 3 ? 1 : -1) + Rnd(I, 22) * TAU;
        const X = Stage * (0.5 + 0.56 * Math.cos(Turn) + 0.05 * Math.sin(T * 0.3 + I));
        const Y = H * (0.2 + 0.13 * Math.sin(Turn * 1.7 + I) + 0.09 * Rnd(I, 23));
        const S = (Phone ? 5.5 : 9) * (0.7 + 0.6 * Rnd(I, 24));
        const Shown = Away(Clear, X, Y, S);
        if (X < -20 || X > W + 20 || Shown <= 0) continue;
        const Beat = Math.sin(T * (5 + 2 * Rnd(I, 25)) + I * 2) * (0.45 + 0.55 * Math.max(0, Math.sin(T * 0.5 + I)));
        L.globalAlpha = 0.8 * Shown;
        L.strokeStyle = "#4a2433";
        L.lineWidth = Math.max(1.1, S * 0.17);
        L.beginPath();
        L.moveTo(X - S, Y - S * (0.18 + 0.5 * Beat));
        L.quadraticCurveTo(X - S * 0.5, Y - S * (0.42 + 0.34 * Beat), X, Y);
        L.quadraticCurveTo(X + S * 0.5, Y - S * (0.42 + 0.34 * Beat), X + S, Y - S * (0.18 + 0.5 * Beat));
        L.stroke();
      }
      L.globalAlpha = 1;
    },
  };
};

const PAPER: [string, string][] = [
  ["#e5173f", "#ffd23c"],
  ["#1565d8", "#ffffff"],
  ["#ff7a12", "#7b1fa2"],
  ["#0f9d58", "#ffe14a"],
  ["#d81b72", "#ffb63c"],
  ["#5a2bc2", "#ff8fb4"],
  ["#ffc414", "#d9262e"],
  ["#0aa3b8", "#fff2c2"],
];

/** One paper kite, S high from its middle: a diamond with its bowed spar and a little fan. */
function DrawKite(L: CanvasRenderingContext2D, X: number, Y: number, S: number, Lean: number, Kind: number, [One, Two]: [string, string]) {
  const Side = S * 0.9;
  L.save();
  L.translate(X, Y);
  L.rotate(Lean);
  const Shape = (Points: number[], Fill: string) => {
    L.fillStyle = Fill;
    L.beginPath();
    for (let I = 0; I < Points.length; I += 2) L[I ? "lineTo" : "moveTo"](Points[I] * S, Points[I + 1] * S);
    L.closePath();
    L.fill();
  };
  const Mid = -0.12;
  Shape([-0.22, 1.3, 0, 0.92, 0.22, 1.3], Two);
  Shape([0, -1, 0.9, Mid, 0, 1, -0.9, Mid], One);
  if (Kind === 0) Shape([0, -1, 0.9, Mid, 0, 1], Two);
  else if (Kind === 1) {
    L.fillStyle = Two;
    L.beginPath();
    L.arc(0, Mid * S, S * 0.36, 0, TAU);
    L.fill();
  } else if (Kind === 2) Shape([-0.9, Mid, 0, 1, 0.9, Mid], Two);
  else {
    Shape([0, -1, 0.9, Mid, 0, Mid], Two);
    Shape([0, 1, -0.9, Mid, 0, Mid], Two);
  }
  L.strokeStyle = "rgba(92, 52, 22, 0.6)";
  L.lineWidth = Math.max(0.8, S * 0.045);
  L.beginPath();
  L.moveTo(0, -S);
  L.lineTo(0, S);
  L.moveTo(-Side, Mid * S);
  L.quadraticCurveTo(0, -0.95 * S, Side, Mid * S);
  L.stroke();
  L.restore();
}

/** Makar Sankranti: kites on their strings; the night before, sparks from the Lohri fire. */
export const Kites: MakePainter = (Now) => {
  const Day = Now.phase !== "soon";
  const Star = Glow("190,206,255");
  const Spark = Glow("255,160,66");
  let Room: Room | null = null;
  return {
    Still: Day, // the kites are not in the picture itself, so that none of them ends up behind the words
    Fit(Next) {
      Room = Next;
    },
    Draw(T, L, G, Thin) {
      if (!Room) return;
      const { H, Clear, Phone, Stage, On, Wide } = Room;
      if (!Day) {
        Stars(T, L, Star, Room, Math.round((Phone ? 18 : 36) * Thin));
        const [FX, FY] = Phone ? On(0.243, 0.53) : On(0.093, 0.62);
        L.globalCompositeOperation = "lighter";
        for (let I = 0; I < 60 * Thin; I += 1) {
          const Life = 3.2 + 3 * Rnd(I, 31);
          const K = ((T + Rnd(I, 32) * 20) % Life) / Life;
          const X = FX + Wide * (0.012 + 0.05 * K) * Math.sin(I * 2.4 + K * 5) + Wide * 0.03 * K * (Rnd(I, 33) - 0.3);
          const Y = FY - H * (0.08 + 0.5 * Rnd(I, 34)) * K;
          if (IsClear(Clear, X, Y)) continue;
          const S = (Phone ? 6 : 8) * (0.6 + Rnd(I, 35));
          L.globalAlpha = Math.min(1, K * 9) * Math.pow(1 - K, 1.2) * (0.7 + 0.3 * Math.sin(T * 25 + I * 9));
          L.drawImage(Spark, X - S / 2, Y - S / 2, S, S);
        }
        L.globalAlpha = 1;
        L.globalCompositeOperation = "source-over";
        return;
      }
      const Count = Math.round((Phone ? 9 : 17) * Math.max(0.5, Thin));
      for (let I = Count - 1; I >= 0; I -= 1) {
        const Near = Math.pow(Rnd(I, 41), 1.6);
        const S = (Phone ? 9 : 13) + (Phone ? 11 : 24) * Near;
        const Slow = 0.3 + 0.25 * Rnd(I, 42);
        const X = Stage * ((I * 0.618034 + 0.035) % 1) + Math.sin(T * Slow + I * 2) * S * 1.6 + Math.sin(T * 0.9 + I) * S * 0.3;
        const Y = H * (0.085 + 0.42 * Rnd(I, 43)) + Math.sin(T * Slow * 1.4 + I * 3) * S * 0.8;
        const Shown = Away(Clear, X, Y, S * 1.25);
        if (Shown <= 0) continue;
        const Lean = 0.34 * Math.sin(T * 0.7 + I * 2.2) + 0.12 * Math.sin(T * 1.9 + I);
        // its string, fading long before it reaches the words below
        const Foot = Math.min(H * 0.66, Y + H * 0.36);
        const Line = L.createLinearGradient(0, Y, 0, Foot);
        Line.addColorStop(0, "rgba(255,255,255,0.75)");
        Line.addColorStop(1, "rgba(255,255,255,0)");
        L.globalAlpha = Shown;
        L.strokeStyle = Line;
        L.lineWidth = 1;
        L.beginPath();
        L.moveTo(X, Y);
        L.quadraticCurveTo(X + S * 0.4, (Y + Foot) / 2 + S, X + (Rnd(I, 44) - 0.5) * Stage * 0.16, Foot);
        L.stroke();
        DrawKite(L, X, Y, S, Lean, I % 4, PAPER[I % PAPER.length]);
      }
      L.globalAlpha = 1;
    },
  };
};

/** Guru Gobind Singh Jayanti: the lamps along the steps breathe, and marigold petals drift down. */
export const Gurpurab: MakePainter = () => {
  const Flame = Glow("255,176,80");
  let Room: Room | null = null;
  let Places: [number, number][] = [];
  return {
    Fit(Next) {
      Room = Next;
      const List = Next.Phone ? LAMPS.tall : LAMPS.wide;
      Places = [];
      for (let I = 0; I < List.length; I += 2) Places.push(Next.On(List[I] / 1e4, List[I + 1] / 1e4));
    },
    Draw(T, L, G, Thin) {
      if (!Room) return;
      const { W, H, Clear, Phone } = Room;
      L.globalCompositeOperation = "lighter";
      Places.forEach(([X, Y], I) => {
        const Wave = 0.5 + 0.5 * Math.sin(T * (1.1 + 1.3 * Rnd(I, 51)) + I * 2.3);
        const S = (Phone ? 15 : 20) * (0.9 + 0.35 * Wave);
        L.globalAlpha = 0.16 + 0.42 * Wave * Wave;
        L.drawImage(Flame, X - S / 2, Y - S * 0.56, S, S);
      });
      L.globalAlpha = 1;
      L.globalCompositeOperation = "source-over";
      for (let I = 0; I < (Phone ? 9 : 22) * Thin; I += 1) {
        const Y = ((Rnd(I, 61) * (H + 40) + T * (11 + 9 * Rnd(I, 62))) % (H + 40)) - 20;
        const X = (((Rnd(I, 63) * W + Math.sin(T * 0.5 + I * 2) * 26 + T * 3) % W) + W) % W;
        const S = (Phone ? 3.4 : 4.6) * (0.7 + 0.6 * Rnd(I, 64));
        const Shown = Away(Clear, X, Y, S);
        if (Shown <= 0) continue;
        G.save();
        G.translate(X, Y);
        G.rotate(T * 0.6 * (I % 2 ? 1 : -1) + I);
        G.scale(1, 0.45 + 0.4 * Math.abs(Math.sin(T * 0.9 + I)));
        G.globalAlpha = 0.85 * Shown;
        G.fillStyle = I % 3 ? "#ff9a1f" : "#ffc53d";
        G.beginPath();
        G.moveTo(-S, 0);
        G.quadraticCurveTo(0, -S * 0.9, S, 0);
        G.quadraticCurveTo(0, S * 0.9, -S, 0);
        G.fill();
        G.restore();
      }
      G.globalAlpha = 1;
    },
  };
};

/** Netaji Jayanti: the lamps walk on up the road; the night before, only the first of them are lit. */
export const Lanterns: MakePainter = (Now) => {
  const Day = Now.phase !== "soon";
  const Lamp = Glow("255,150,62");
  const Star = Glow("190,206,255");
  let Room: Room | null = null;
  let Road: { x: number; y: number; at: number }[] = [];
  let Long = 1;
  return {
    Fit(Next) {
      Room = Next;
      const List = Next.Phone ? ROAD.tall : ROAD.wide;
      Road = [];
      Long = 0;
      for (let I = 0; I < List.length; I += 2) {
        const [X, Y] = Next.On(List[I] / 1e4, List[I + 1] / 1e4);
        const Last = Road[Road.length - 1];
        if (Last) Long += Math.hypot(X - Last.x, Y - Last.y);
        Road.push({ x: X, y: Y, at: Long });
      }
    },
    Draw(T, L, G, Thin) {
      if (!Room || Road.length < 2) return;
      const { H, Clear, Phone } = Room;
      if (!Day) Stars(T, L, Star, Room, Math.round((Phone ? 16 : 34) * Thin));
      L.globalCompositeOperation = "lighter";
      const Count = Math.round((Phone ? 34 : 62) * Math.max(0.4, Thin));
      let Leg = 0;
      const Step = ((T * 5) % (Long / Count)) / Long;
      for (let I = 0; I < Count; I += 1) {
        const K = I / Count + Step;
        if (!Day && K > 0.34) break;
        const At = K * Long;
        while (Leg < Road.length - 2 && Road[Leg + 1].at < At) Leg += 1;
        const [A, B] = [Road[Leg], Road[Leg + 1]];
        const U = Math.min(1, (At - A.at) / Math.max(0.01, B.at - A.at));
        const X = A.x + (B.x - A.x) * U;
        const Y = A.y + (B.y - A.y) * U;
        if (IsClear(Clear, X, Y)) continue;
        const Close = Math.min(1, Math.max(0, (Y / H - 0.25) / 0.6));
        const S = (Phone ? 9 : 11) + (Phone ? 12 : 22) * Close;
        L.globalAlpha = (0.3 + 0.35 * Math.pow(0.5 + 0.5 * Math.sin(T * 3 + I * 1.9), 2)) * (Day ? 1 : 1 - K / 0.34);
        L.drawImage(Lamp, X - S / 2, Y - S / 2, S, S);
      }
      L.globalAlpha = 1;
      L.globalCompositeOperation = "source-over";
    },
  };
};
