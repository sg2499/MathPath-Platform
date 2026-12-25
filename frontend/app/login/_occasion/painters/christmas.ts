// The tree's lights and its star twinkle on the picture; snow falls in front.
import { TALL, WIDE } from "./christmasLights";
import { Glow, IsClear, type MakePainter, type Room } from "./painter";

// the star: x, y, size
const STAR = { wide: [0.048, 0.423, 0.07], tall: [0.115, 0.384, 0.12] };
const TINTS = ["255,176,84", "255,178,88", "255,192,110", "255,84,60", "255,178,88", "96,160,255", "255,184,96", "100,236,130"];

export const Christmas: MakePainter = () => {
  const Bulbs = TINTS.map(Glow);
  const Star = Glow("255,206,120");
  let W = 0;
  let H = 0;
  let Clear: Room["Clear"] = [];
  let Lights: { x: number; y: number; s: number; tint: number; speed: number; phase: number }[] = [];
  let Flakes: { x: number; y: number; r: number; v: number; sway: number; phase: number; a: number }[] = [];
  let StarAt = { x: 0, y: 0, s: 0 };

  return {
    Fit(Room) {
      W = Room.W;
      H = Room.H;
      Clear = Room.Clear;
      const Places = Room.Phone ? TALL : WIDE;
      Lights = [];
      for (let I = 0; I < Places.length; I += 3) {
        const Seed = (I * 0.618) % 1;
        if (Seed > 0.62) continue; // most of them twinkle, the rest stay as painted
        const [X, Y] = Room.On(Places[I] / 1e4, Places[I + 1] / 1e4);
        Lights.push({ x: X, y: Y, s: Math.max(6, Room.Wide * (Room.Phone ? 0.016 : 0.0062)), tint: Places[I + 2], speed: 0.7 + Seed * 2.6, phase: Seed * 40 });
      }
      const [StarX, StarY, StarSize] = Room.Phone ? STAR.tall : STAR.wide;
      const [X, Y] = Room.On(StarX, StarY);
      StarAt = { x: X, y: Y, s: StarSize * Room.Wide };
      const Count = Math.round(Math.min(120, (W * H) / (Room.Phone ? 4200 : 8200)));
      Flakes = Array.from({ length: Count }, (_, I) => {
        const Near = Math.pow((I * 0.754877) % 1, 2.4);
        return {
          x: ((I * 0.618034) % 1) * W,
          y: ((I * 0.324718) % 1) * H,
          r: 0.8 + Near * (Room.Phone ? 1.7 : 2.6),
          v: 13 + Near * 30 + ((I * 0.41) % 1) * 8,
          sway: 7 + ((I * 0.27) % 1) * 15,
          phase: I * 1.7,
          a: 0.42 + Near * 0.4,
        };
      });
    },
    Draw(T, L, G, Thin) {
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
        const Y = ((F.y + T * F.v) % (H + 12)) - 6;
        const X = (((F.x + Math.sin(T * 0.6 + F.phase) * F.sway + T * 5) % W) + W) % W;
        if (IsClear(Clear, X, Y)) continue;
        G.globalAlpha = F.a;
        G.beginPath();
        G.arc(X, Y, F.r, 0, 6.2832);
        G.fill();
      }
      G.globalAlpha = 1;
    },
  };
};
