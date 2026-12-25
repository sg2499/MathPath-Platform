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
  Pill: string;
};

export const OCCASIONS: Record<OccasionKey, OccasionLook> = {
  christmas: { key: "christmas", Title: "Merry Christmas", SceneVersion: "20261225c", Pill: "Merry Christmas" },
};

/** Fixed dates, month-day. */
const FIXED_DAYS: Record<string, OccasionKey> = {
  "12-25": "christmas",
};

export function IsOccasionKey(Value: unknown): Value is OccasionKey {
  return typeof Value === "string" && Object.prototype.hasOwnProperty.call(OCCASIONS, Value);
}

export function IndiaDay(Now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(Now);
}

export function OccasionToday(Now: Date = new Date()): OccasionKey | null {
  return FIXED_DAYS[IndiaDay(Now).slice(5)] ?? null;
}
