import { api } from "@/lib/api";

// 2026-12-11 (Brain Smart, phase 6): the pack's videos, for admins and
// teachers only (the client's G1). Fetched as files through the API, so the
// sign-in goes with them; they are never linked for students.

export type BrainSmartVideoClip = { lesson: number; sheet: number; format: string; bytes: number; title?: string | null; skill?: string | null };

export type BrainSmartVideoLibrary = {
  available: boolean;
  count: number;
  numberQuest: boolean;
  bands: Record<string, BrainSmartVideoClip[]>;
};

export async function getBrainSmartVideos(): Promise<BrainSmartVideoLibrary> {
  const { data } = await api.get<BrainSmartVideoLibrary>("/staff/brain-smart/videos");
  return data;
}

export async function getBrainSmartVideo(band: string, lesson: number, sheet: number): Promise<Blob> {
  const { data } = await api.get(`/staff/brain-smart/videos/${encodeURIComponent(band)}/${lesson}/${sheet}`, { responseType: "blob" });
  return data;
}

export async function getNumberQuestVideo(): Promise<Blob> {
  const { data } = await api.get("/staff/brain-smart/videos/number-quest", { responseType: "blob" });
  return data;
}

// A clip belongs to an activity only if its format matches too: when a pack
// version changes a slot's activity, the old clip is never shown for it.
export function HasVideo(Library: BrainSmartVideoLibrary | undefined, Band: string, Lesson: number, Sheet: number, Format?: string | null) {
  return Boolean(Library?.bands[Band]?.some((Clip) => Clip.lesson === Lesson && Clip.sheet === Sheet && (!Format || Clip.format === Format)));
}
