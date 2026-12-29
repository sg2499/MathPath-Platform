// What moves on the sign-in page on a special day: each occasion has a painter
// of its own, and OccasionLoginLayer.tsx runs it.
import type { OccasionNow } from "@/lib/occasions";

export type Box = { l: number; t: number; r: number; b: number };

/** The page as it is laid out now. */
export type Room = {
  W: number;
  H: number;
  Phone: boolean;
  /** The words, the logo, the theme button and the form: nothing is drawn over them. */
  Clear: Box[];
  /** From a place on the backdrop (0 to 1) to the page, with the picture's own "cover, from the left". */
  On: (X: number, Y: number) => [number, number];
  /** How far right the picture can be seen: up to the form beside it, or all the way. */
  Stage: number;
  /** The backdrop's width on the page. */
  Wide: number;
};

export type Painter = {
  /** With motion reduced it is drawn once and stands still: for a look whose picture leaves something to be painted. */
  Still?: boolean;
  Fit: (Room: Room) => void;
  /** Behind: on the picture, under the hero. Front: over the hero. Thin: 1 down to 0 on a struggling device. */
  Draw: (T: number, Behind: CanvasRenderingContext2D, Front: CanvasRenderingContext2D, Thin: number) => void;
};

export type MakePainter = (Now: OccasionNow) => Painter;

export const IsClear = (Clear: Box[], X: number, Y: number) => Clear.some((R) => X > R.l && X < R.r && Y > R.t && Y < R.b);

/** A small round light in one colour. */
export function Glow(Tint: string) {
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
