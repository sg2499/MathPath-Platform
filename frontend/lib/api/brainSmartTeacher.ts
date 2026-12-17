import { api } from "@/lib/api";
import type { BrainSmartField, BrainSmartLesson, BrainSmartStatus } from "@/lib/api/brainSmart";

// 2026-12-11 (Brain Smart, teachers): the teacher's students' rounds, the
// answers, and a reset with a reason. The server limits it to their own
// students.

export type TeacherBrainSmartStudent = {
  studentId: string;
  studentCode: string;
  name: string;
  photoUrl: string | null;
  levelId: string | null;
  levelCode: string | null;
  enabled: boolean;
  unlocked: number;
  done: number;
  points: number;
  maxPoints: number;
  stars: number;
  lastPlayedAt: string | null;
  needsLook: number;
};

export type TeacherBrainSmartRound = BrainSmartLesson["rounds"][number] & {
  finishReason?: string | null;
  resets?: number;
  canReset?: boolean;
  needsLook?: boolean;
};

export type TeacherBrainSmartDetail = {
  student: { studentId: string; studentCode: string; name: string; photoUrl: string | null; levelCode: string | null; enabled: boolean };
  lessons: (Omit<BrainSmartLesson, "rounds"> & { rounds: TeacherBrainSmartRound[] })[];
  numberQuest: import("@/lib/api/numberQuest").NumberQuestRecord[];
};

export type TeacherBrainSmartAnswers = {
  attemptId: string;
  kind: "SCORED" | "PRACTICE";
  points: number;
  maxPoints: number;
  finishReason: string | null;
  finishedAt: string | null;
  feedback: string | null;
  fields: { field: BrainSmartField; given: unknown; correct: unknown; right: boolean }[];
};

export type TeacherBrainSmartAttempt = {
  attemptId: string;
  kind: "SCORED" | "PRACTICE";
  status: "IN_PROGRESS" | "MARKED" | "INTERRUPTED" | "VOID";
  startedAt: string | null;
  finishedAt: string | null;
  finishReason: string | null;
  points: number | null;
  maxPoints: number;
  voidReason: string | null;
  replacesAttemptId: string | null;
};

export type TeacherBrainSmartRoundDetail = {
  assignmentId: string;
  levelCode: string;
  lessonNumber: number;
  dpsNumber: number;
  title: string;
  skill: string | null;
  intro: string | null;
  version: string;
  challengeId: string;
  format?: string | null;
  band: string;
  /** the band as shown: BRG for Bridge's PL-1 content */
  bandLabel?: string;
  maxPoints: number;
  durationSeconds: number;
  unlockedAt: string | null;
  status: BrainSmartStatus;
  points: number | null;
  completedAt: string | null;
  practiceCount: number;
  restartAvailable: boolean;
  counted: TeacherBrainSmartAnswers | null;
  attempts: TeacherBrainSmartAttempt[];
  practice: TeacherBrainSmartAnswers[];
  resets: { at: string | null; by: string; reason: string | null }[];
  canReset: boolean;
  withdrawnReason?: string | null;
};

const Base = "/teacher/brain-smart";

export async function getTeacherBrainSmartStudents(): Promise<TeacherBrainSmartStudent[]> {
  const { data } = await api.get<{ students: TeacherBrainSmartStudent[] }>(Base);
  return data.students;
}

export async function getTeacherBrainSmartStudent(studentId: string): Promise<TeacherBrainSmartDetail> {
  const { data } = await api.get<TeacherBrainSmartDetail>(`${Base}/students/${encodeURIComponent(studentId)}`);
  return data;
}

export async function getTeacherBrainSmartRound(assignmentId: string): Promise<TeacherBrainSmartRoundDetail> {
  const { data } = await api.get<TeacherBrainSmartRoundDetail>(`${Base}/rounds/${encodeURIComponent(assignmentId)}`);
  return data;
}

export async function resetTeacherBrainSmartRound(assignmentId: string, reason: string): Promise<TeacherBrainSmartRoundDetail> {
  const { data } = await api.post<TeacherBrainSmartRoundDetail>(`${Base}/rounds/${encodeURIComponent(assignmentId)}/reset`, { reason });
  return data;
}
