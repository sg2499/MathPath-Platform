// Festivals and special days (2026-12-25, Shailesh: "wishes for every kind of
// festival ... cut scenes, animations and visuals specific for each").
//
// What each occasion looks like in the app. The day itself is always India's.
// The dashboards ask the server which occasion it is today (and whether this
// person has seen it); the sign-in page works it out here, so it never waits
// on a request. The server's calendar is app/services/occasion_service.py.

export type OccasionKey = "christmas";

export type OccasionLook = {
  key: OccasionKey;
  /** The greeting, as it is written on screen. */
  Title: string;
  /** The scene page's version: bump it whenever a scene file changes. */
  SceneVersion: string;
  /** After the main day: the greeting where there is room, and where there is little. */
  Belated: string;
  BelatedShort: string;
};

/** What the sign-in page shows: which occasion, and whether its main day is over. */
export type OccasionNow = { key: OccasionKey; belated: boolean };

export const OCCASIONS: Record<OccasionKey, OccasionLook> = {
  christmas: { key: "christmas", Title: "Merry Christmas", SceneVersion: "20261225e", Belated: "Belated Merry Christmas", BelatedShort: "Belated Wishes" },
};

/** From, last main day, to (month-day, all included). Christmas stays until the
 *  29th, belated from the 26th; New Year takes over from the 30th (Shailesh,
 *  25 Dec 2026). */
const FIXED_DAYS: { from: string; main: string; to: string; key: OccasionKey }[] = [
  { from: "12-25", main: "12-25", to: "12-29", key: "christmas" },
];

export function IsOccasionKey(Value: unknown): Value is OccasionKey {
  return typeof Value === "string" && Object.prototype.hasOwnProperty.call(OCCASIONS, Value);
}

export function IndiaDay(Now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(Now);
}

export function OccasionToday(Now: Date = new Date()): OccasionNow | null {
  const Day = IndiaDay(Now).slice(5);
  const Found = FIXED_DAYS.find((Each) => Each.from <= Day && Day <= Each.to);
  return Found ? { key: Found.key, belated: Day > Found.main } : null;
}
