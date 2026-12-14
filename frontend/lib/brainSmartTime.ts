// How long a Brain Smart round runs, in words. Every activity runs two
// minutes (14 Dec 2026), plus any extra seconds a centre gives.
export function RoundLength(Seconds: number | null | undefined, Long = false): string {
  const Total = Math.max(0, Math.round(Number(Seconds) || 0));
  const Minutes = Math.floor(Total / 60);
  const Rest = Total % 60;
  const Min = (N: number) => (Long ? `${N} minute${N === 1 ? "" : "s"}` : `${N} min`);
  const Sec = (N: number) => (Long ? `${N} second${N === 1 ? "" : "s"}` : `${N} s`);
  if (!Minutes) return Sec(Rest);
  return Rest ? `${Min(Minutes)} ${Sec(Rest)}` : Min(Minutes);
}
