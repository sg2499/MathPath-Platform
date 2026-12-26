// Festivals and special days (2026-12-25, Shailesh: "wishes for every kind of
// festival ... cut scenes, animations and visuals specific for each").
//
// What each occasion looks like in the app. The day itself is always India's.
// The dashboards ask the server which occasion it is today (and whether this
// person has seen it). The sign-in page works it out here, from the runs an
// admin has set under Users > Festivals (app/login/_occasion/schedule.ts), or
// from the planned dates below when those can't be had. The server's planned
// dates are in app/services/occasion_calendar.py.

export type OccasionKey = "christmas" | "new-year";

/** soon: the days that lead up to it. day: the day itself. belated: the days after. */
export type OccasionPhase = "soon" | "day" | "belated";

/** Where in an occasion today is. */
export type OccasionNow = {
  key: OccasionKey;
  phase: OccasionPhase;
  toGo: number;
  year: number;
  /** false: an admin has left the cut scene out; the look stays. */
  scene?: boolean;
};

/** One festival in one year, as an admin has set it. endsAt is the first moment after it. */
export type OccasionRun = { key: string; year: number; startsAt: string; mainFrom: string; mainTo: string; endsAt: string; scene: boolean };

/** The greeting where there is room, and where there is little. */
type Words = { long: string; short: string };

export type OccasionLook = {
  key: OccasionKey;
  /** The greeting on the day, as it is written on screen. */
  Title: string;
  /** The scene page's version: bump it whenever a scene file changes. */
  SceneVersion: string;
  /** Other words for the day itself where there is little room. */
  Day?: (Now: { year: number }) => Words;
  Soon?: (Now: { toGo: number; year: number }) => Words;
  Belated?: Words;
  /** The folder of the pictures for that day; "" when every day has the same ones. */
  Stage?: (Now: { phase: OccasionPhase; toGo: number }) => string;
  /** The header's picture has something in it that needs room: there is a plain one for narrower
   *  windows and one of its own for the student (otherwise the wide one is turned round). */
  RoomyHeader?: boolean;
};

export const OCCASIONS: Record<OccasionKey, OccasionLook> = {
  christmas: {
    key: "christmas",
    Title: "Merry Christmas",
    SceneVersion: "20261226a",
    Soon: ({ toGo }) => (toGo <= 1 ? { long: "Christmas Eve", short: "Christmas Eve" } : { long: `${toGo} Days To Christmas`, short: `${toGo} Days To Go` }),
    Belated: { long: "Belated Merry Christmas", short: "Belated Wishes" },
  },
  "new-year": {
    key: "new-year",
    Title: "Happy New Year",
    SceneVersion: "20261226a",
    Day: ({ year }) => ({ long: "Happy New Year", short: `Happy ${year}` }),
    Soon: ({ toGo, year }) => (toGo <= 1 ? { long: "New Year's Eve", short: "New Year's Eve" } : { long: `${toGo} Days To ${year}`, short: `${toGo} Days To ${year}` }),
    Stage: ({ phase, toGo }) => (phase !== "soon" ? "day" : toGo > 1 ? "dusk" : "eve"),
    RoomyHeader: true,
  },
};

/** main: the first day itself. days: how many. before: the days that lead up to
 *  it. after: the days the wishes are belated. Christmas stays until the 29th;
 *  New Year takes over from the 30th and stays until 7 January (Shailesh, 25
 *  and 26 Dec 2026). years: those with a look of their own; every year gets new
 *  visuals, so last year's never comes back by itself. */
const CALENDAR: { key: OccasionKey; main: string; days: number; before: number; after: number; years: number[] }[] = [
  { key: "christmas", main: "12-25", days: 1, before: 0, after: 4, years: [2026] },
  { key: "new-year", main: "01-01", days: 7, before: 2, after: 0, years: [2027] },
];

export function IsOccasionKey(Value: unknown): Value is OccasionKey {
  return typeof Value === "string" && Object.prototype.hasOwnProperty.call(OCCASIONS, Value);
}

export function IndiaDay(Now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(Now);
}

const DaysBetween = (From: string, To: string) => Math.round((Date.parse(`${To}T00:00:00Z`) - Date.parse(`${From}T00:00:00Z`)) / 86_400_000);

/** Which festival is on at this moment, from the runs an admin has set. A page passes the server's own time. */
export function OccasionInRuns(Runs: OccasionRun[], Now: Date = new Date()): OccasionNow | null {
  const Moment = Now.getTime();
  const Today = IndiaDay(Now);
  for (const Each of Runs) {
    if (!IsOccasionKey(Each.key) || Moment < Date.parse(Each.startsAt) || !(Moment < Date.parse(Each.endsAt))) continue;
    return { key: Each.key, phase: Today < Each.mainFrom ? "soon" : Today <= Each.mainTo ? "day" : "belated", toGo: Math.max(0, DaysBetween(Today, Each.mainFrom)), year: Each.year, scene: Each.scene };
  }
  return null;
}

/** The planned dates, for when the runs can't be had. */
export function OccasionToday(Now: Date = new Date()): OccasionNow | null {
  const Today = Date.parse(`${IndiaDay(Now)}T00:00:00Z`) / 86_400_000;
  const Year = new Date(Today * 86_400_000).getUTCFullYear();
  for (const Each of CALENDAR) {
    // the days before 1 January are in the old year
    for (const Of of [Year, Year + 1, Year - 1]) {
      if (!Each.years.includes(Of)) continue;
      const Main = Date.parse(`${Of}-${Each.main}T00:00:00Z`) / 86_400_000;
      const Last = Main + Each.days - 1;
      if (Today < Main - Each.before || Today > Last + Each.after) continue;
      return { key: Each.key, phase: Today < Main ? "soon" : Today <= Last ? "day" : "belated", toGo: Math.max(0, Main - Today), year: Of };
    }
  }
  return null;
}

/** ?occasion=new-year, new-year-soon-2 or christmas-belated: any day's look, on any day (tools and previews). */
export function OccasionFromTool(Asked: string): OccasionNow | null {
  const Found = /^(.+?)(?:-(belated)|-soon-(\d{1,2}))?$/.exec(Asked);
  if (!Found || !IsOccasionKey(Found[1])) return null;
  const Look = OCCASIONS[Found[1]];
  if ((Found[2] && !Look.Belated) || (Found[3] && !Look.Soon)) return null;
  const [Year, Month] = IndiaDay().split("-").map(Number);
  return { key: Found[1], phase: Found[2] ? "belated" : Found[3] ? "soon" : "day", toGo: Number(Found[3] ?? 0), year: Found[1] === "new-year" && Month >= 10 ? Year + 1 : Year };
}

/** What to write for that day. */
export function OccasionWords(Now: OccasionNow): Words {
  const Look = OCCASIONS[Now.key];
  const Own = Now.phase === "soon" ? Look.Soon?.(Now) : (Now.phase === "belated" && Look.Belated) || Look.Day?.(Now);
  return Own ?? { long: Look.Title, short: Look.Title };
}

/** The address of one of that day's pictures. */
export function OccasionArt(Now: Pick<OccasionNow, "key" | "phase" | "toGo">, File: string) {
  const Stage = OCCASIONS[Now.key].Stage?.(Now);
  return `/occasions/${Now.key}/${Stage ? `${Stage}/` : ""}${File}`;
}
