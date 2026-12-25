import { api } from "@/lib/api";

// 2026-12-25: today's festival or special day, with the wish for the person
// signed in. The server decides the day (India's) and remembers who has seen it.
export type OccasionToday = {
  key: string;
  day: string;
  title: string;
  firstName: string;
  line: string;
  seen: boolean;
};

export const OCCASION_KEY = ["occasion", "today"] as const;

export async function getOccasionToday() {
  const { data } = await api.get<{ occasion: OccasionToday | null }>("/occasions/today");
  return data.occasion;
}

export async function markOccasionSeen(key: string) {
  await api.post(`/occasions/${encodeURIComponent(key)}/seen`);
}
