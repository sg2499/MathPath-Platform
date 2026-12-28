import { api } from "@/lib/api";

// 2026-12-28: pending re-attempts, for the alert on the student and teacher
// dashboards and their Re-Attempts pages. The server puts each sheet in one
// group (backend app/services/reattempts_service.py); the alert counts DO_NOW.

export type ReattemptGroup = "DO_NOW" | "OPENS_LATER" | "WAITING_ADMIN" | "NEEDS_TEACHER";

export type ReattemptRow = {
  key: string;
  group: ReattemptGroup;
  inProgress: boolean;
  studentId: string;
  studentName: string;
  studentCode: string;
  moduleCode: string | null;
  moduleName: string | null;
  levelCode: string | null;
  levelName: string | null;
  lessonNumber: number | null;
  lessonTitle: string | null;
  dpsId: string;
  dpsNumber: number | null;
  dpsTitle: string | null;
  questionCount: number | null;
  durationSeconds: number | null;
  assignmentId: string | null;
  attemptId: string | null;
  earlierLevel: boolean;
  lastAccuracy: number | null;
  lastAttemptId: string | null;
  waitingSince: string | null;
  daysWaiting: number;
  opensAt: string | null;
  dpsChain: Record<string, any>;
};

export type ReattemptTotals = {
  doNow: number;
  students: number;
  overAWeek: number;
  oldestDays: number;
  opensLater: number;
  waitingAdmin: number;
  needsTeacher: number;
  needsReattempt: number;
};

export type ReattemptAssessment = {
  assessmentAssignmentId: string;
  group: "ASSIGN_IT" | "WAITING_ADMIN" | "NEEDS_ADMIN";
  studentId: string;
  studentName: string;
  studentCode: string;
  title: string;
  moduleCode: string | null;
  levelId: string | null;
  levelCode: string | null;
  approvedAt: string | null;
};

export type TeacherReattempts = {
  summary: ReattemptTotals & { pendingSheets: number };
  rows: ReattemptRow[];
  assessments: ReattemptAssessment[];
};

export type StudentReattempts = { summary: ReattemptTotals; rows: ReattemptRow[]; assessmentsWaiting: number };

export async function getTeacherReattempts(): Promise<TeacherReattempts> {
  const { data } = await api.get<TeacherReattempts>("/teacher/re-attempts");
  return data;
}

export async function getStudentReattempts(): Promise<StudentReattempts> {
  const { data } = await api.get<StudentReattempts>("/student/re-attempts");
  return data;
}
