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
  /** label: the name shown (BRG for Bridge); switchable: Master's MM-1 / MM-2 can be turned on or off on their own */
  bands: { band: string; label?: string; lessons: string; approvedSlots: number; switchable?: boolean; enabled?: boolean }[];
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
  spokenIntro?: string | null;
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
  band?: string;
  bandEnabled?: boolean;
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

// 2026-12-14: Approve Everything: every waiting activity of a version, in
// every content level and lesson, and every waiting practice question.
export type BrainSmartWaitingEverywhere = {
  version: string;
  activities: number;
  practice: number;
  bands: { band: string; activities: number; practice: number }[];
};

export async function getBrainSmartWaitingEverywhere(version?: string | null): Promise<BrainSmartWaitingEverywhere> {
  const { data } = await api.get<BrainSmartWaitingEverywhere>("/admin/brain-smart/review/everything", { params: version ? { version } : {} });
  return data;
}

export async function approveBrainSmartEverything(body: { version?: string | null; practice?: boolean }): Promise<{ version: string; activities: number; practice: number }> {
  const { data } = await api.post("/admin/brain-smart/review/everything", body);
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

// ---------- results report (phase 5) ----------

export type BrainSmartReportFilters = {
  centreId?: string;
  levelId?: string;
  band?: string;
  teacherId?: string;
  q?: string;
  lesson?: string;
  start?: string;
  end?: string;
  status?: string;
};

export type BrainSmartReportOptions = {
  centres: { id: string; name: string }[];
  levels: { id: string; code: string }[];
  bands: string[];
  teachers: { id: string; name: string }[];
  statuses: string[];
};

export type BrainSmartReportRound = {
  assignmentId: string;
  studentId: string;
  studentCode: string;
  studentName: string;
  centre: string;
  teacher: string;
  levelCode: string;
  band: string;
  lessonNumber: number;
  dpsNumber: number;
  title: string;
  skill: string | null;
  challengeId: string;
  version: string;
  unlockedAt: string | null;
  status: "DONE" | "NOT_PLAYED" | "STOPPED";
  points: number | null;
  maxPoints: number;
  finishReason: string | null;
  playedAt: string | null;
  practiceCount: number;
  resets: number;
};

export type BrainSmartReportStudent = {
  studentId: string;
  studentCode: string;
  studentName: string;
  centre: string;
  teacher: string;
  levelCode: string;
  rounds: number;
  done: number;
  points: number;
  maxPoints: number;
  stoppedEarly: number;
  resets: number;
  lastPlayedAt: string | null;
};

export type BrainSmartReport = {
  totals: { students: number; rounds: number; done: number; points: number; maxPoints: number; stoppedEarly: number; resets: number };
  students: BrainSmartReportStudent[];
  rounds: BrainSmartReportRound[];
  truncated: boolean;
};

function CleanFilters(Filters: BrainSmartReportFilters) {
  return Object.fromEntries(Object.entries(Filters).filter(([, Value]) => Value !== undefined && Value !== "" && Value !== "ALL"));
}

export async function getBrainSmartReportOptions(): Promise<BrainSmartReportOptions> {
  const { data } = await api.get<BrainSmartReportOptions>(`${Base}/report/options`);
  return data;
}

export async function getBrainSmartReport(filters: BrainSmartReportFilters): Promise<BrainSmartReport> {
  const { data } = await api.get<BrainSmartReport>(`${Base}/report`, { params: CleanFilters(filters) });
  return data;
}

export async function downloadBrainSmartRegister(version?: string): Promise<Blob> {
  const { data } = await api.get(`${Base}/register/export`, { params: version ? { version } : undefined, responseType: "blob" });
  return data as Blob;
}

export async function downloadBrainSmartReport(filters: BrainSmartReportFilters): Promise<Blob> {
  const { data } = await api.get(`${Base}/report/export`, { params: CleanFilters(filters), responseType: "blob" });
  return data;
}

// ---------- corrections, withdrawals, rounds (phase 6) ----------

export type BrainSmartItemImpact = {
  itemId: string;
  students: number;
  withdrawn: number;
  scored: number;
  practice: number;
  history: { action: "ITEM_CORRECTED" | "ITEM_WITHDRAWN"; at: string | null; by: string; reason: string | null; after: Record<string, unknown> }[];
};

export async function getBrainSmartItemImpact(itemId: string): Promise<BrainSmartItemImpact> {
  const { data } = await api.get<BrainSmartItemImpact>(`${Base}/items/${encodeURIComponent(itemId)}/impact`);
  return data;
}

export async function correctBrainSmartItem(itemId: string, body: { answers: Record<string, unknown>; feedback?: string | null; reason: string }): Promise<{ assignments: number; remarked: number; scoresChanged: number; scoresUp: number; scoresDown: number }> {
  const { data } = await api.post(`${Base}/items/${encodeURIComponent(itemId)}/correct`, body);
  return data;
}

export async function withdrawBrainSmartItem(itemId: string, reason: string): Promise<{ withdrawn: number; students: number; openRoundsClosed: number }> {
  const { data } = await api.post(`${Base}/items/${encodeURIComponent(itemId)}/withdraw`, { reason });
  return data;
}

export async function getAdminBrainSmartRound(assignmentId: string) {
  const { data } = await api.get<import("@/lib/api/brainSmartTeacher").TeacherBrainSmartRoundDetail>(`${Base}/rounds/${encodeURIComponent(assignmentId)}`);
  return data;
}

export async function resetAdminBrainSmartRound(assignmentId: string, reason: string) {
  const { data } = await api.post<import("@/lib/api/brainSmartTeacher").TeacherBrainSmartRoundDetail>(`${Base}/rounds/${encodeURIComponent(assignmentId)}/reset`, { reason });
  return data;
}
