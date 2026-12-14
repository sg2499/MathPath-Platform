import { api } from "@/lib/api";

// 2026-12-11 (Brain Smart): a short timed activity after each DPS worksheet.
// Optional and kept apart from DPS marks, promotion, coins and leaderboards.

export type BrainSmartStatus = "LOCKED" | "BEFORE_START" | "READY" | "IN_PROGRESS" | "INTERRUPTED" | "DONE" | "PAUSED" | "WITHDRAWN";

export type BrainSmartRound = {
  sheet: number;
  dpsId: string;
  dpsNumber: number;
  status: BrainSmartStatus;
  dpsTitle?: string;
  assignmentId?: string;
  title?: string;
  skill?: string | null;
  durationSeconds?: number;
  unlockedAt?: string | null;
  points?: number | null;
  maxPoints?: number;
  scoredAttemptId?: string | null;
  completedAt?: string | null;
  practiceCount?: number;
  restartAvailable?: boolean;
};

export type BrainSmartLesson = {
  lessonId: string;
  lessonNumber: number;
  lessonTitle: string;
  levelId: string;
  levelCode: string;
  enabled: boolean;
  rounds: BrainSmartRound[];
  available: number;
  done: number;
  points: number;
  maxPoints: number;
  star: boolean;
};

export type BrainSmartCard = ({ available: false }) | ({ available: true; levelCode: string; lessonNumber: number } & BrainSmartRound);

export type BrainSmartField = {
  id: string;
  type: "integer" | "single_choice" | "ordered_tokens" | "short_text" | string;
  prompt: string;
  min?: number;
  max?: number;
  length?: number;
  max_length?: number;
  starts_with?: string;
  allowed?: string;
  options?: { id: string; label: string }[];
  tokens?: { id: string; label: string; art?: string; emoji?: string; shape?: string; colour?: string }[];
};

export type BrainSmartChallenge = {
  id: string;
  title: string;
  skill?: string;
  intro?: string;
  kind?: string;
  duration_ms: number;
  fields: BrainSmartField[];
  options?: { emoji?: string; name?: string }[];
  phases: { name: string; label: string; start_ms: number; end_ms: number }[];
  response_window: { start_ms: number; end_ms: number };
  data?: { mode?: string };
  [key: string]: unknown;
};

export type BrainSmartActivity = {
  levelCode: string;
  lessonNumber: number;
  dpsId: string;
  dpsNumber: number;
  title: string;
  skill: string | null;
  intro: string | null;
  durationSeconds: number;
  answerTypes: string[];
  assignmentId: string;
  status: BrainSmartStatus;
  points: number | null;
  maxPoints: number;
  scoredAttemptId: string | null;
  completedAt: string | null;
  practiceCount: number;
  restartAvailable: boolean;
  resetByTeacher?: boolean;
  spokenIntro?: string | null;
  practice: { attemptId: string; points: number | null; finishedAt: string | null }[];
};

export type BrainSmartRoundStart = {
  attemptId: string;
  kind: "SCORED" | "PRACTICE";
  challenge: BrainSmartChallenge;
  serverNow: string;
  startsAt: string;
  answerOpensAt: string;
  deadlineAt: string;
  responses: Record<string, unknown>;
  restarted: boolean;
};

export type BrainSmartResult = {
  attemptId: string;
  assignmentId: string;
  kind: "SCORED" | "PRACTICE" | "PREVIEW";
  title: string;
  skill: string | null;
  points: number;
  maxPoints: number;
  finishReason: "SUBMITTED" | "TIME_UP" | "INTERRUPTED" | null;
  finishedAt: string | null;
  feedback: string | null;
  fields: { field: BrainSmartField; given: unknown; correct: unknown; right: boolean }[];
  challenge: BrainSmartChallenge;
};

export async function getBrainSmartLessons(lessonId?: string): Promise<BrainSmartLesson[]> {
  const { data } = await api.get<{ lessons: BrainSmartLesson[] }>("/student/brain-smart/lessons", { params: lessonId ? { lessonId } : undefined });
  return data.lessons;
}

export async function getBrainSmartCardAfterAttempt(attemptId: string): Promise<BrainSmartCard> {
  const { data } = await api.get<BrainSmartCard>(`/student/brain-smart/after-attempt/${encodeURIComponent(attemptId)}`);
  return data;
}

export async function getBrainSmartActivity(assignmentId: string): Promise<BrainSmartActivity> {
  const { data } = await api.get<BrainSmartActivity>(`/student/brain-smart/activities/${encodeURIComponent(assignmentId)}`);
  return data;
}

export async function startBrainSmart(assignmentId: string, kind: "SCORED" | "PRACTICE"): Promise<BrainSmartRoundStart> {
  const { data } = await api.post<BrainSmartRoundStart>(`/student/brain-smart/activities/${encodeURIComponent(assignmentId)}/start`, { kind });
  return data;
}

export async function saveBrainSmartResponses(attemptId: string, responses: Record<string, unknown>): Promise<{ saved: boolean }> {
  const { data } = await api.put(`/student/brain-smart/rounds/${encodeURIComponent(attemptId)}/responses`, { responses });
  return data;
}

export async function finishBrainSmart(attemptId: string, responses: Record<string, unknown> | null): Promise<BrainSmartResult> {
  const { data } = await api.post<BrainSmartResult>(`/student/brain-smart/rounds/${encodeURIComponent(attemptId)}/finish`, { responses });
  return data;
}

export async function getBrainSmartResult(attemptId: string): Promise<BrainSmartResult> {
  const { data } = await api.get<BrainSmartResult>(`/student/brain-smart/rounds/${encodeURIComponent(attemptId)}/result`);
  return data;
}
