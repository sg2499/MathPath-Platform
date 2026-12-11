import { api } from "@/lib/api";
import type { BrainSmartField } from "@/lib/api/brainSmart";

// 2026-12-11 (Brain Smart, phase 8): the practice library (the client's G6).
// A to Z and science questions for the child's own level, untimed, with a
// hint on request. Never scored; a question is ticked once it is right.

export type PracticeSetItem = { id: string; label: string | null; topic: string | null; skill: string | null; right: boolean; tried: boolean };
export type PracticeSet = { code: string; title: string; items: PracticeSetItem[]; right: number };
export type PracticeLibrary = { available: boolean; band: string | null; sets: PracticeSet[] };

export type PracticeQuestionData = {
  id: string;
  prompt: string;
  letter?: string | null;
  display_letter?: boolean;
  image?: string | null;
  fields: BrainSmartField[];
  [key: string]: unknown;
};

export type PracticeQuestion = {
  id: string;
  set: string;
  setTitle: string;
  label: string | null;
  topic: string | null;
  skill: string | null;
  hasHint: boolean;
  question: PracticeQuestionData;
};

export type PracticeCheck = {
  right: boolean;
  points: number;
  maxPoints: number;
  fields: { field: BrainSmartField; given: unknown; correct: unknown; right: boolean }[];
  explanation: string | null;
};

const Path = (Id: string) => `/student/brain-smart/practice/${encodeURIComponent(Id)}`;

export async function getPracticeLibrary(): Promise<PracticeLibrary> {
  const { data } = await api.get<PracticeLibrary>("/student/brain-smart/practice");
  return data;
}

export async function getPracticeQuestion(Id: string): Promise<PracticeQuestion> {
  const { data } = await api.get<PracticeQuestion>(Path(Id));
  return data;
}

export async function getPracticeHint(Id: string): Promise<{ hint: string | null }> {
  const { data } = await api.get<{ hint: string | null }>(`${Path(Id)}/hint`);
  return data;
}

export async function checkPractice(Id: string, responses: Record<string, unknown>): Promise<PracticeCheck> {
  const { data } = await api.post<PracticeCheck>(`${Path(Id)}/check`, { responses });
  return data;
}

// ---------- admin review ----------

export type PracticeReviewItem = {
  itemId: string;
  code: string;
  set: string;
  setTitle: string;
  label: string | null;
  topic: string | null;
  question: PracticeQuestionData;
  answers: Record<string, unknown>;
  hint: string | null;
  explanation: string | null;
  reviewStatus: "PENDING" | "APPROVED" | "VOID";
  reviewedBy: string | null;
  reviewedAt: string | null;
  reviewNote: string | null;
};

export type PracticeReviewList = { versions: string[]; version: string | null; band: string; items: PracticeReviewItem[] };

export async function getPracticeReview(band: string, version?: string): Promise<PracticeReviewList> {
  const { data } = await api.get<PracticeReviewList>("/admin/brain-smart/practice", { params: { band, ...(version ? { version } : {}) } });
  return data;
}

export async function reviewPractice(body: { status: string; note?: string; itemIds?: string[]; version?: string; band?: string }): Promise<{ changed: number }> {
  const { data } = await api.post<{ changed: number }>("/admin/brain-smart/practice/review", body);
  return data;
}
