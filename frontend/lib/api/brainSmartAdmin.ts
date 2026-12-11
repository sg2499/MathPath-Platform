import { api } from "@/lib/api";
import type { BrainSmartChallenge, BrainSmartField, BrainSmartResult } from "@/lib/api/brainSmart";

// 2026-12-11 (Brain Smart, admin): switches per level and centre, extra
// time, content review (only approved activities reach students) and a
// preview of any activity as a student at a level would get it.

export type BrainSmartReviewStatus = "PENDING" | "APPROVED" | "VOID";

export type BrainSmartAdminLevel = {
  levelId: string;
  levelCode: string;
  levelName: string;
  lessonCount: number;
  bands: { band: string; lessons: string; approvedSlots: number }[];
  enabled: boolean;
  centres: Record<string, boolean>;
  extraWatchSeconds: number;
  extraAnswerSeconds: number;
  checkFirst: string | null;
};

export type BrainSmartVersion = {
  version: string;
  schemaVersion: string | number | null;
  importedAt: string | null;
  items: number;
  approved: number;
  pending: number;
  void: number;
};

export type BrainSmartOverview = {
  levels: BrainSmartAdminLevel[];
  centres: { centreId: string; code: string; name: string }[];
  versions: BrainSmartVersion[];
  bands: string[];
  maxExtraSeconds: number;
};

export type BrainSmartReviewGrid = {
  version: string | null;
  band: string;
  lessons: { lessonNumber: number; approved: number; pending: number; void: number; total: number }[];
};

export type BrainSmartReviewItem = {
  itemId: string;
  version: string;
  band: string;
  lessonNumber: number;
  sheet: number;
  challengeId: string;
  format: string;
  title: string;
  skill: string | null;
  intro: string | null;
  durationSeconds: number;
  answerSeconds: number;
  maxPoints: number;
  fields: BrainSmartField[];
  answers: Record<string, unknown>;
  feedback: string | null;
  reviewStatus: BrainSmartReviewStatus;
  reviewedBy: string | null;
  reviewedAt: string | null;
  reviewNote: string | null;
};

export type BrainSmartPreview = {
  itemId: string;
  version: string;
  band: string;
  reviewStatus: BrainSmartReviewStatus;
  title: string;
  skill: string | null;
  intro: string | null;
  levelCode: string;
  lessonNumber: number;
  dpsNumber: number;
  durationSeconds: number;
  extraWatchSeconds: number;
  extraAnswerSeconds: number;
  challenge: BrainSmartChallenge;
};

const Base = "/admin/brain-smart";

export async function getBrainSmartOverview(): Promise<BrainSmartOverview> {
  const { data } = await api.get<BrainSmartOverview>(Base);
  return data;
}

export async function saveBrainSmartSetting(body: {
  levelId: string;
  centreId?: string | null;
  enabled?: boolean | null;
  extraWatchSeconds?: number;
  extraAnswerSeconds?: number;
}): Promise<BrainSmartOverview> {
  const { data } = await api.put<BrainSmartOverview>(`${Base}/settings`, body);
  return data;
}

export async function getBrainSmartReviewGrid(band: string, version?: string | null): Promise<BrainSmartReviewGrid> {
  const { data } = await api.get<BrainSmartReviewGrid>(`${Base}/review`, { params: { band, version: version || undefined } });
  return data;
}

export async function getBrainSmartReviewLesson(band: string, lesson: number, version?: string | null): Promise<{ version: string; band: string; lessonNumber: number; items: BrainSmartReviewItem[] }> {
  const { data } = await api.get(`${Base}/review/lesson`, { params: { band, lesson, version: version || undefined } });
  return data;
}

export async function reviewBrainSmart(body: {
  status: BrainSmartReviewStatus;
  note?: string | null;
  itemIds?: string[];
  version?: string | null;
  band?: string;
  lessons?: number[];
}): Promise<{ changed: number; matched: number }> {
  const { data } = await api.post(`${Base}/review`, body);
  return data;
}

export async function getBrainSmartPreview(params: { levelId?: string; lesson?: number; sheet?: number; itemId?: string }): Promise<BrainSmartPreview> {
  const { data } = await api.get<BrainSmartPreview>(`${Base}/preview`, { params });
  return data;
}

export async function checkBrainSmartPreview(itemId: string, responses: Record<string, unknown>): Promise<BrainSmartResult> {
  const { data } = await api.post<BrainSmartResult>(`${Base}/preview/check`, { itemId, responses });
  return data;
}
