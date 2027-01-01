// What moves on the sign-in page around Republic Day 2027: the lamps of the
// avenue breathe while it is still dark, and petals drift down it on the day.
import { Away, Rnd, Stars } from "./january2027";
import { Glow, IsClear, type MakePainter, type Room } from "./painter";

/** Where the nearer lamps stand in the backdrops of the 24th and 25th: x, y in ten-thousandths of
 *  the picture, written by the scene itself (project() in public/cutscenes/occasion/). */
const LAMPS = {
  wide: [7653, 2910, 5303, 4292, 7722, 4719, 4576, 4719, 6561, 4927, 4223, 4927, 5875, 5049, 4014, 5049, 5421, 5131, 3876, 5131, 5099, 5188, 3778, 5188, 4858, 5231, 3705, 5231, 4672, 5265, 3648, 5265, 4523, 5291, 3603, 5291, 4402, 5313, 3566, 5313, 4301, 5331, 3535, 5331, 4215, 5346, 3509, 5346, 4142, 5359, 3487, 5359],
  tall: [8089, 4426, 6789, 4895, 6152, 5125, 9103, 5269, 5773, 5262, 8299, 5358, 5523, 5353, 7725, 5421, 5344, 5417, 7295, 5468, 5211, 5465, 6961, 5505, 5108, 5503, 6693, 5534, 5025, 5533, 6474, 5559, 4957, 5557, 6292, 5579, 4901, 5577, 6138, 5596, 4854, 5595, 6005, 5610, 4813, 5609, 5891, 5623, 4778, 5622, 5791, 5634],
};
/** The height the avenue runs to, in the same pictures. */
const FAR = { wide: 0.5485, tall: 0.5745 };
const PETALS = ["#ff9a1f", "#fff6e2", "#6fa53a", "#ffb52e", "#fffaf0"];

export const Avenue: MakePainter = (Now) => {
  const Day = Now.phase !== "soon";
  const Dark = !Day && Now.toGo > 1;
  const Lamp = Glow("255,190,110");
  const Star = Glow("200,212,255");
  let Room: Room | null = null;
  let Posts: { x: number; y: number; size: number }[] = [];
  return {
    Fit(Next) {
      Room = Next;
      const List = Next.Phone ? LAMPS.tall : LAMPS.wide;
      const Far = Next.Phone ? FAR.tall : FAR.wide;
      Posts = [];
      for (let I = 0; I < List.length; I += 2) {
        const [X, Y] = Next.On(List[I] / 1e4, List[I + 1] / 1e4);
        Posts.push({ x: X, y: Y, size: Math.min(Next.Phone ? 46 : 120, 8 + Next.Wide * 0.3 * Math.max(0, Far - List[I + 1] / 1e4)) });
      }
    },
    Draw(T, L, G, Thin) {
      if (!Room) return;
      const { W, H, Clear, Phone } = Room;
      if (Dark) Stars(T, L, Star, Room, Math.round((Phone ? 16 : 34) * Thin));
      if (!Day) {
        L.globalCompositeOperation = "lighter";
        Posts.forEach((Post, I) => {
          if (IsClear(Clear, Post.x, Post.y)) return;
          const Wave = 0.5 + 0.5 * Math.sin(T * (0.8 + 0.7 * Rnd(I, 71)) + I * 2.1);
          const S = Post.size * (0.95 + 0.12 * Wave);
          L.globalAlpha = (Dark ? 0.34 : 0.2) + 0.2 * Wave;
          L.drawImage(Lamp, Post.x - S / 2, Post.y - S / 2, S, S);
        });
        L.globalAlpha = 1;
        L.globalCompositeOperation = "source-over";
      }
      if (Dark) return;
      for (let I = 0; I < (Phone ? 18 : 46) * (Day ? 1 : 0.3) * Thin; I += 1) {
        const Y = ((Rnd(I, 61) * (H + 40) + T * (12 + 10 * Rnd(I, 62))) % (H + 40)) - 20;
        const X = (((Rnd(I, 63) * W + Math.sin(T * 0.5 + I * 2) * 28 + T * 4) % W) + W) % W;
        const S = (Phone ? 3.4 : 5) * (0.7 + 0.6 * Rnd(I, 64));
        const Shown = Away(Clear, X, Y, S + 16); // well clear: beside a word a petal reads as a comma
        if (Shown <= 0) continue;
        G.save();
        G.translate(X, Y);
        G.rotate(T * 0.6 * (I % 2 ? 1 : -1) + I);
        G.scale(1, 0.45 + 0.4 * Math.abs(Math.sin(T * 0.9 + I)));
        G.globalAlpha = 0.92 * Shown;
        G.fillStyle = PETALS[I % PETALS.length];
        G.beginPath();
        G.moveTo(-S, 0);
        G.quadraticCurveTo(0, -S * 0.95, S, 0);
        G.quadraticCurveTo(0, S * 0.95, -S, 0);
        G.fill();
        G.restore();
      }
      G.globalAlpha = 1;
    },
  };
};
