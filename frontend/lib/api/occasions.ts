import { api } from "@/lib/api";
import type { OccasionPhase } from "@/lib/occasions";

// 2026-12-25: today's festival or special day, with the wish for the person
// signed in. The server decides the day (India's) and remembers who has seen it.
export type OccasionToday = {
  key: string;
  day: string;
  title: string;
  /** soon: the days that lead up to it, with no scene yet. */
  phase: OccasionPhase;
  toGo: number;
  year: number;
  /** The main day is over: the wishes look back at it. */
  belated: boolean;
  /** false: an admin has left the cut scene out. */
  scene: boolean;
  personId: string;
  firstName: string;
  line: string;
  seen: boolean;
  /** Something that goes first for a student right now. */
  hold: "birthday" | "assessment" | null;
};

export const OCCASION_KEY = ["occasion", "today"] as const;

export async function getOccasionToday() {
  const { data } = await api.get<{ occasion: OccasionToday | null }>("/occasions/today");
  return data.occasion;
}

export async function markOccasionSeen(key: string) {
  await api.post(`/occasions/${encodeURIComponent(key)}/seen`);
}

// ---------- Users > Festivals (2026-12-26) ---------------------------------------------------

export type WishAudience = "STUDENT" | "TEACHER" | "ADMIN";
export type FestivalStatus = "LIVE" | "NEXT" | "OFF" | "ENDED";
export type FestivalDates = {
  /** India's clock time, "2026-12-30T00:00". */
  startsAt: string;
  mainFrom: string;
  mainTo: string;
  /** Its last minute. */
  endsAt: string;
};
export type Festival = FestivalDates & {
  key: string;
  /** What it is called, and what it says. */
  name: string;
  title: string;
  /** The year of its main day. */
  year: number;
  isOn: boolean;
  sceneOn: boolean;
  /** false: a calm festival, whose scene waits to be played from the dashboard. */
  opens: boolean;
  status: FestivalStatus;
  /** The wishes in use; after is empty where the day's own go on. */
  wishes: { day: Record<WishAudience, string>; after: Record<WishAudience, string> };
  planned: FestivalDates & { wishes: { day: Record<WishAudience, string>; after: Record<WishAudience, string> } };
  /** An admin has changed something about it. */
  changed: boolean;
};
/** Its look for that year is still to be made. No dates: not checked for that year yet. */
export type PlannedFestival = { name: string; year: number; from: string | null; to: string | null; moon: boolean; /** It had a look in a year before. */ again: boolean };
export type FestivalList = {
  now: string;
  /** The first name in the preview's cut scene. */
  you: string;
  isOn: boolean;
  offByServer: boolean;
  festivals: Festival[];
  /** Every year that has something in it. */
  years: number[];
  coming: PlannedFestival[];
  /** Newest first. */
  history: FestivalHistory[];
};
export type FestivalChangeKind = "DATES" | "WISHES" | "SCENE" | "SWITCH" | "RESET";
/** One saved change. No key and no name: it was about all festivals. */
export type FestivalHistory = { id: string; who: string; at: string | null; what: string; key: string | null; year: number | null; name: string | null; lines: string[]; kinds: FestivalChangeKind[] };
export type FestivalChange = Partial<FestivalDates & Pick<Festival, "isOn" | "sceneOn" | "wishes">>;

export const FESTIVALS_KEY = ["admin", "festivals"] as const;
const FestivalPath = (Item: Pick<Festival, "key" | "year">) => `/admin/occasions/${encodeURIComponent(Item.key)}/${Item.year}`;

export async function getFestivals() {
  return (await api.get<FestivalList>("/admin/occasions")).data;
}

export async function saveFestival(Item: Pick<Festival, "key" | "year">, Change: FestivalChange) {
  return (await api.patch<FestivalList>(FestivalPath(Item), Change)).data;
}

export async function resetFestival(Item: Pick<Festival, "key" | "year">) {
  return (await api.delete<FestivalList>(FestivalPath(Item))).data;
}

export async function switchFestivals(isOn: boolean) {
  return (await api.put<FestivalList>("/admin/occasions/switch", { isOn })).data;
}
