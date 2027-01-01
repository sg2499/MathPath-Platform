// Festivals and special days (2026-12-25, Shailesh: "wishes for every kind of
// festival ... cut scenes, animations and visuals specific for each").
//
// What each occasion looks like in the app. The day itself is always India's.
// The dashboards ask the server which occasion it is today (and whether this
// person has seen it). The sign-in page works it out here, from the runs an
// admin has set under Users > Festivals (app/login/_occasion/schedule.ts), or
// from the planned dates below when those can't be had. The server's planned
// dates are in app/services/occasion_calendar.py.

export type OccasionKey = "christmas" | "new-year" | "youth-day" | "makar-sankranti" | "guru-gobind-singh" | "netaji-jayanti" | "republic-day";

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
  /** Today in India. Left out by the tools and previews that show a look on another day. */
  day?: string;
};

/** One festival in one year, as an admin has set it. endsAt is the first moment after it. */
export type OccasionRun = { key: string; year: number; startsAt: string; mainFrom: string; mainTo: string; endsAt: string; scene: boolean };

/** The greeting where there is room, and where there is little. */
type Words = { long: string; short: string };

export type OccasionLook = {
  key: OccasionKey;
  /** The greeting on the day, as it is written on screen. */
  Title: string;
  /** A calm festival: its scene never opens by itself, only from the dashboard. */
  Quiet?: boolean;
  /** The scene page's version: bump it whenever a scene file changes. */
  SceneVersion: string;
  /** Other words for the day itself where there is little room. */
  Day?: (Now: { year: number }) => Words;
  Soon?: (Now: { toGo: number; year: number; day?: string }) => Words;
  Belated?: Words;
  /** The folder of the pictures for that day; "" when every day has the same ones. */
  Stage?: (Now: { phase: OccasionPhase; toGo: number }) => string;
  /** The header's picture has something in it that needs room: there is a plain one for narrower
   *  windows and one of its own for the student (otherwise the wide one is turned round). */
  RoomyHeader?: boolean;
  /** Its pictures are taken to one plan, so they share their rules (festivals-2027.css): the
   *  subject right of the title in the header, a wide view behind the sign-in page. */
  Vista?: boolean;
  /** Pictures of full daylight: the page keeps dark words over them, in the light theme. */
  Bright?: (Now: { phase: OccasionPhase }) => boolean;
};

const EveOrDay = ({ phase }: { phase: OccasionPhase }) => (phase === "soon" ? "eve" : "day");

export const OCCASIONS: Record<OccasionKey, OccasionLook> = {
  christmas: {
    key: "christmas",
    Title: "Merry Christmas",
    SceneVersion: "20261231b",
    Soon: ({ toGo }) => (toGo <= 1 ? { long: "Christmas Eve", short: "Christmas Eve" } : { long: `${toGo} Days To Christmas`, short: `${toGo} Days To Go` }),
    Belated: { long: "Belated Merry Christmas", short: "Belated Wishes" },
  },
  "new-year": {
    key: "new-year",
    Title: "Happy New Year",
    SceneVersion: "20261231b",
    Day: ({ year }) => ({ long: "Happy New Year", short: `Happy ${year}` }),
    Soon: ({ toGo, year }) => (toGo <= 1 ? { long: "New Year's Eve", short: "New Year's Eve" } : { long: `${toGo} Days To ${year}`, short: `${toGo} Days To ${year}` }),
    Stage: ({ phase, toGo }) => (phase !== "soon" ? "day" : toGo > 1 ? "dusk" : "eve"),
    RoomyHeader: true,
  },
  "youth-day": {
    key: "youth-day",
    Title: "Happy Youth Day",
    SceneVersion: "20261231c",
    Day: () => ({ long: "Happy Youth Day", short: "Youth Day" }),
    Soon: ({ toGo }) => (toGo <= 1 ? { long: "Youth Day Is Tomorrow", short: "Youth Day Eve" } : { long: `${toGo} Days To Youth Day`, short: `${toGo} Days To Go` }),
    Stage: EveOrDay,
    RoomyHeader: true,
    Vista: true,
  },
  "makar-sankranti": {
    key: "makar-sankranti",
    Title: "Happy Makar Sankranti",
    SceneVersion: "20261231c",
    Day: () => ({ long: "Happy Makar Sankranti", short: "Happy Sankranti" }),
    // the night before it is Lohri, and its bonfire. Lohri keeps its own date if an admin moves Sankranti.
    Soon: ({ toGo, day }) => ((day ? day.endsWith("-01-13") : toGo <= 1) ? { long: "Happy Lohri", short: "Happy Lohri" } : toGo <= 1 ? { long: "Sankranti Is Tomorrow", short: "Sankranti Eve" } : { long: `${toGo} Days To Makar Sankranti`, short: `${toGo} Days To Go` }),
    Stage: EveOrDay,
    RoomyHeader: true,
    Vista: true,
    Bright: ({ phase }) => phase !== "soon",
  },
  "guru-gobind-singh": {
    key: "guru-gobind-singh",
    Title: "Happy Gurpurab",
    Quiet: true,
    SceneVersion: "20261231c",
    // the day's full name wherever there is room for it
    Day: () => ({ long: "Guru Gobind Singh Jayanti", short: "Happy Gurpurab" }),
    Soon: ({ toGo }) => (toGo <= 1 ? { long: "Gurpurab Is Tomorrow", short: "Gurpurab Eve" } : { long: `${toGo} Days To Gurpurab`, short: `${toGo} Days To Go` }),
    RoomyHeader: true,
    Vista: true,
  },
  "netaji-jayanti": {
    key: "netaji-jayanti",
    Title: "Netaji Jayanti",
    SceneVersion: "20261231c",
    Soon: ({ toGo }) => (toGo <= 1 ? { long: "Netaji Jayanti Is Tomorrow", short: "Netaji Jayanti Eve" } : { long: `${toGo} Days To Netaji Jayanti`, short: `${toGo} Days To Go` }),
    Stage: EveOrDay,
    RoomyHeader: true,
    Vista: true,
  },
  "republic-day": {
    key: "republic-day",
    Title: "Happy Republic Day",
    SceneVersion: "20270101a",
    Day: () => ({ long: "Happy Republic Day", short: "Republic Day" }),
    Soon: ({ toGo }) => (toGo <= 1 ? { long: "Republic Day Is Tomorrow", short: "Republic Day Eve" } : { long: `${toGo} Days To Republic Day`, short: `${toGo} Days To Go` }),
    // the avenue before dawn with its lamps lit, then hung with marigolds, then the day
    Stage: ({ phase, toGo }) => (phase !== "soon" ? "day" : toGo > 1 ? "lamps" : "garlands"),
    RoomyHeader: true,
    Vista: true,
  },
};

/** One entry for each festival and year. main: the first day itself. days: how
 *  many. before: the days that lead up to it. after: the days the wishes are
 *  belated. Christmas stays until the 29th; New Year takes over from the 30th
 *  and stays until 7 January (Shailesh, 25 and 26 Dec 2026). Every year gets
 *  new visuals, so last year's never comes back by itself. */
const CALENDAR: { key: OccasionKey; main: string; days: number; before: number; after: number }[] = [
  { key: "christmas", main: "2026-12-25", days: 1, before: 0, after: 4 },
  { key: "new-year", main: "2027-01-01", days: 7, before: 2, after: 0 },
  { key: "youth-day", main: "2027-01-12", days: 1, before: 1, after: 0 },
  { key: "makar-sankranti", main: "2027-01-14", days: 1, before: 1, after: 0 },
  { key: "guru-gobind-singh", main: "2027-01-15", days: 1, before: 0, after: 0 },
  { key: "netaji-jayanti", main: "2027-01-23", days: 1, before: 1, after: 0 },
  { key: "republic-day", main: "2027-01-26", days: 1, before: 2, after: 0 },
];

/** The name of a festival's look that year: its folder of pictures, its scene, its music, its film
 *  and its colours. The first two, made before there was one for each year, go by their own names. */
export function OccasionLookName(Now: Pick<OccasionNow, "key" | "year">): string {
  return Now.key === "christmas" || Now.key === "new-year" ? Now.key : `${Now.key}-${Now.year}`;
}

/** What a header or a page says about today's look, for its colours. */
export function OccasionMarks(Now: OccasionNow | null) {
  if (!Now) return {};
  const Look = OCCASIONS[Now.key];
  return { "data-occasion": OccasionLookName(Now), "data-vista": Look.Vista ? "" : undefined, "data-bright": Look.Bright?.(Now) ? "" : undefined };
}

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
    return { key: Each.key, phase: Today < Each.mainFrom ? "soon" : Today <= Each.mainTo ? "day" : "belated", toGo: Math.max(0, DaysBetween(Today, Each.mainFrom)), year: Each.year, scene: Each.scene, day: Today };
  }
  return null;
}

/** The planned dates, for when the runs can't be had. */
export function OccasionToday(Now: Date = new Date()): OccasionNow | null {
  const Today = IndiaDay(Now);
  for (const Each of CALENDAR) {
    const ToGo = DaysBetween(Today, Each.main);
    if (ToGo > Each.before || -ToGo >= Each.days + Each.after) continue;
    return { key: Each.key, phase: ToGo > 0 ? "soon" : -ToGo < Each.days ? "day" : "belated", toGo: Math.max(0, ToGo), year: Number(Each.main.slice(0, 4)), day: Today };
  }
  return null;
}

/** ?occasion=new-year, new-year-soon-2 or christmas-belated: any day's look, on any day (tools and previews). */
export function OccasionFromTool(Asked: string): OccasionNow | null {
  const Found = /^(.+?)(?:-(belated)|-soon-(\d{1,2}))?$/.exec(Asked);
  if (!Found || !IsOccasionKey(Found[1])) return null;
  const Look = OCCASIONS[Found[1]];
  if ((Found[2] && !Look.Belated) || (Found[3] && !Look.Soon)) return null;
  // the year of its next look, or of its last one
  const Years = CALENDAR.filter((Each) => Each.key === Found[1]);
  const Next = Years.find((Each) => DaysBetween(IndiaDay(), Each.main) >= -(Each.days + Each.after)) ?? Years[Years.length - 1];
  return { key: Found[1], phase: Found[2] ? "belated" : Found[3] ? "soon" : "day", toGo: Number(Found[3] ?? 0), year: Number(Next.main.slice(0, 4)) };
}

/** What to write for that day. */
export function OccasionWords(Now: OccasionNow): Words {
  const Look = OCCASIONS[Now.key];
  const Own = Now.phase === "soon" ? Look.Soon?.(Now) : (Now.phase === "belated" && Look.Belated) || Look.Day?.(Now);
  return Own ?? { long: Look.Title, short: Look.Title };
}

/** The address of one of that day's pictures. */
export function OccasionArt(Now: Pick<OccasionNow, "key" | "phase" | "toGo" | "year">, File: string) {
  const Stage = OCCASIONS[Now.key].Stage?.(Now);
  return `/occasions/${OccasionLookName(Now)}/${Stage ? `${Stage}/` : ""}${File}`;
}
