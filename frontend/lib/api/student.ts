import { api } from "@/lib/api";
import type { Assignment, AttemptHistoryEntry } from "@/types/assignment";
import type { AttemptPayload, DpsAttemptPayload } from "@/types/attempt";
import type { AttemptResult } from "@/types/result";
import type { DpsStudentQuestion } from "@/types/question";

type AssignmentsResponse = { assignments: Assignment[] };

export async function getStudentAssignments(): Promise<Assignment[]> {
  const { data } = await api.get<AssignmentsResponse>("/student/assignments");
  return data.assignments;
}

export async function getDpsInstructions(dpsId: string) {
  const { data } = await api.get(`/student/dps/${dpsId}`);
  return data;
}

export async function startAttempt(payload: { assignmentId: string; dpsId: string; mode: string }): Promise<DpsAttemptPayload> {
  const { data } = await api.post<DpsAttemptPayload>("/student/attempts/start", payload);
  return data;
}

export async function resumeAttempt(attemptId: string): Promise<DpsAttemptPayload | { attemptId: string; status: string; message?: string; resultAvailable?: boolean }> {
  const { data } = await api.get(`/student/attempts/${attemptId}`);
  return data;
}

export async function saveAnswer(attemptId: string, payload: { questionId: string; answerText: string }) {
  const { data } = await api.post(`/student/attempts/${attemptId}/answers`, payload);
  return data;
}

export async function submitAttempt(attemptId: string) {
  const { data } = await api.post(`/student/attempts/${attemptId}/submit`, { confirmSubmit: true });
  return data;
}

export async function autoSubmitAttempt(attemptId: string) {
  const { data } = await api.post(`/student/attempts/${attemptId}/auto-submit`, { reason: "TIME_UP" });
  return data;
}

export async function getAttemptResult(attemptId: string): Promise<AttemptResult> {
  const { data } = await api.get<AttemptResult>(`/student/attempts/${attemptId}/result`);
  return data;
}


type AssessmentsResponse = { assessments: Assignment[] };

export async function getStudentAssessments(): Promise<Assignment[]> {
  const { data } = await api.get<AssessmentsResponse>("/student/assessments");
  return data.assessments;
}


export type StudentResultAttempt = {
  attemptId: string;
  assignmentId: string | null;
  assignmentTitle: string | null;
  assignmentType: string;
  recordKind?: string | null;
  progressionRole?: string | null;
  progressionStatus?: string | null;
  status: string;
  score: number | null;
  maxScore: number | null;
  accuracyPercentage: number;
  averageAccuracy?: number | null;
  correct: number;
  wrong: number;
  unanswered: number;
  timeTakenSeconds: number | null;
  expectedDurationSeconds?: number | null;
  benchmarkPercentage?: number | null;
  benchmarkStatus?: string | null;
  requiresAttention?: boolean | null;
  benchmarkMessage?: string | null;
  moduleId: string | null;
  moduleCode: string | null;
  moduleName: string | null;
  levelId: string | null;
  levelCode: string | null;
  levelName: string | null;
  lessonId: string | null;
  lessonNumber: number | null;
  lessonTitle: string | null;
  dpsId: string | null;
  dpsNumber: number | null;
  dpsTitle: string | null;
  requiredDpsCount?: number | null;
  totalDpsCount?: number | null;
  clearedDpsCount?: number | null;
  promotedFromLevelId?: string | null;
  promotedFromLevelCode?: string | null;
  promotedToLevelId?: string | null;
  promotedToLevelCode?: string | null;
  promotedAt?: string | null;
  startedAt: string | null;
  submittedAt: string | null;
  attemptDate: string | null;
  completedDate: string | null;
};

export async function getStudentResults(): Promise<StudentResultAttempt[]> {
  const { data } = await api.get<{ results: StudentResultAttempt[] }>("/student/results");
  return data.results;
}

// Backs the Grind Heatmap's month-browse view (2026-09-03) -- a normalized
// activity event, one per completed DPS/Practice, Assessment, or Competition
// Mock attempt whose completion falls in the requested [start, end) range.
// Same shape the dashboard already builds client-side for the current week
// from getStudentResults/getStudentAssessments/getStudentCompetitionMockAssignments,
// just server-filtered to one range instead of the student's whole history.
export type StudentActivityEvent = {
  completedAt: string;
  timeTakenSeconds: number;
  expectedDurationSeconds: number | null;
  accuracyPercentage: number;
  totalQuestions: number;
};

// start/end must be ISO 8601 timestamps marking a half-open [start, end)
// window -- pass the student's own local-calendar-month boundaries (see
// toLocalDateKey in the dashboard page), never bare year/month numbers, so
// the backend never has to guess the student's timezone.
export async function getStudentActivityRange(start: string, end: string): Promise<StudentActivityEvent[]> {
  const { data } = await api.get<{ events: StudentActivityEvent[] }>("/student/activity/range", {
    params: { start, end },
  });
  return data.events;
}


export type StudentAssessmentEligibility = {
  studentId: string;
  studentName: string;
  studentCode: string;
  className: string | null;
  section: string | null;
  levelId: string | null;
  levelCode: string | null;
  levelName: string | null;
  moduleId: string | null;
  moduleCode: string | null;
  moduleName: string | null;
  benchmarkPercentage: number;
  eligible: boolean;
  status: string;
  statusLabel: string;
  requiredDpsCount: number;
  completedDpsCount: number;
  passedDpsCount: number;
  missingDpsCount: number;
  belowBenchmarkDpsCount: number;
  progressPercentage: number;
  lessons: Array<{
    lessonId: string;
    lessonNumber: number;
    lessonTitle: string;
    requiredDpsCount: number;
    completedDpsCount: number;
    passedDpsCount: number;
    missingDpsCount: number;
    belowBenchmarkDpsCount: number;
    dps: Array<Record<string, unknown>>;
  }>;
  missingDps: Array<Record<string, unknown>>;
  belowBenchmarkDps: Array<Record<string, unknown>>;
  message: string;
};

export async function getStudentAssessmentEligibility(): Promise<StudentAssessmentEligibility> {
  const { data } = await api.get<StudentAssessmentEligibility>("/student/assessment-eligibility");
  return data;
}


// One section of a level assessment, in question order (2026-10-11). Built by
// the server from the questions themselves (AssessmentVersionSections).
export type AssessmentSection = {
  key: string;
  sectionNumber: number;
  title: string | null;
  questionCount: number;
  firstQuestionNumber: number;
  lastQuestionNumber: number;
  marks: number;
  marksPerQuestion: number;
  // 2026-12-09: the section's method(s), e.g. ["VISUAL"]; "method" is the label.
  methods?: string[];
  method?: string | null;
};

export type StudentAssessmentDetail = {
  assignmentId: string;
  // 2026-11-02: the teacher-set date and time (null = open straight away).
  scheduledStartAt?: string | null;
  instructionsOpenAt?: string | null;
  instructionsOpen?: boolean;
  startOpen?: boolean;
  serverNow?: string | null;
  assessmentVersionId: string;
  blueprintId: string;
  title: string;
  moduleCode?: string | null;
  moduleName?: string | null;
  levelCode?: string | null;
  levelName?: string | null;
  status: string;
  attemptId?: string | null;
  resultAttemptId?: string | null;
  action: string;
  // The test account (MP-ST-001) may start the assessment again after a result.
  canRetake?: boolean;
  // 2026-12-09: "PAPER" when written in class; the teacher enters the marks.
  sittingMode?: "ONLINE" | "PAPER";
  details: {
    questions: number;
    totalMarks: number;
    durationSeconds: number;
    durationMinutes: number;
    marksPerQuestion: number;
    benchmarkPercentage: number;
    answerType: string;
    navigationAllowed: boolean;
    autoSubmit: boolean;
  };
  sections: AssessmentSection[];
  instructions: string[];
};

// Assessments are answered by typing since 2026-10-11, in the same answer box
// as practice sheets and the Annual Competition: no options are sent, and a
// saved answer comes back as its text.
export type AssessmentQuestion = DpsStudentQuestion;

export type AssessmentAttemptPayload = {
  attemptId: string;
  assignmentId: string;
  assessmentVersionId: string;
  title: string;
  mode: string;
  status: string;
  moduleCode?: string | null;
  levelCode?: string | null;
  startedAt: string | null;
  expiresAt: string | null;
  remainingSeconds: number;
  totalQuestions: number;
  totalMarks: number;
  benchmarkPercentage: number;
  answerMode?: "TYPED";
  sections: AssessmentSection[];
  questions: AssessmentQuestion[];
  resultAvailable?: boolean;
};

export type AssessmentResultPayload = {
  attemptId: string;
  assignmentId: string;
  assignmentTitle: string;
  assignmentType: string;
  mode: string;
  status: string;
  score: number;
  maxScore: number;
  accuracyPercentage: number;
  percentage: number;
  correct: number;
  wrong: number;
  unanswered: number;
  timeTakenSeconds: number | null;
  benchmarkPercentage: number;
  benchmarkStatus: string;
  requiresAttention: boolean;
  benchmarkMessage: string;
  performanceBand: string;
  progressionStatus?: string | null;
  progressionStatusLabel?: string | null;
  isReadyForNextLevel?: boolean | null;
  isPromoted?: boolean | null;
  progressionMessage?: string | null;
  promotedAt?: string | null;
  toLevelCode?: string | null;
  toLevelName?: string | null;
  hasStartedPromotedLevel?: boolean | null;
  promotedLevelStartedAt?: string | null;
  promotedLevelFirstDpsId?: string | null;
  promotedLevelFirstDpsTitle?: string | null;
  moduleCode?: string | null;
  moduleName?: string | null;
  levelCode?: string | null;
  levelName?: string | null;
  completedDate?: string | null;
  submittedAt?: string | null;
  attemptDate?: string | null;
  questionReview?: Array<{
    questionId: string;
    questionNumber: number;
    questionText?: string | null;
    operands: number[];
    operators: string[];
    isCorrect: boolean;
    displayType?: string | null;
    // The student's answer and the right one, as text. answerMode is "OPTION"
    // for a multiple-choice attempt made before typed answers.
    selectedAnswer?: string | null;
    correctAnswer?: string | null;
    answerMode?: "OPTION" | "TYPED";
    sectionNumber?: number | null;
    sectionTitle?: string | null;
    selectedOption?: { id: string; label: string; value: string } | null;
    correctOption?: { id: string; label: string; value: string } | null;
  }>;
};

export async function getStudentAssessmentDetail(assignmentId: string): Promise<StudentAssessmentDetail> {
  const { data } = await api.get<StudentAssessmentDetail>(`/student/assessment-assignments/${assignmentId}`);
  return data;
}

export async function startAssessmentAttempt(assignmentId: string): Promise<AssessmentAttemptPayload> {
  const { data } = await api.post<AssessmentAttemptPayload>(`/student/assessment-assignments/${assignmentId}/start`, { assignmentId });
  return data;
}

export async function resumeAssessmentAttempt(attemptId: string): Promise<AssessmentAttemptPayload> {
  const { data } = await api.get<AssessmentAttemptPayload>(`/student/assessment-attempts/${attemptId}`);
  return data;
}

// 2026-11-02: the upcoming-section slide pauses the assessment timer. The
// server notes when the slide appears and, when the section starts, moves the
// paper's deadline on by the time the slide was up (once per section, capped).
export type AssessmentBriefingTiming = { status: string; remainingSeconds: number; expiresAt?: string | null; creditedSeconds: number };

export async function startAssessmentSectionBriefing(attemptId: string, sectionNumber: number): Promise<AssessmentBriefingTiming> {
  const { data } = await api.post<AssessmentBriefingTiming>(`/student/assessment-attempts/${attemptId}/section-briefing/start`, { sectionNumber });
  return data;
}

export async function endAssessmentSectionBriefing(attemptId: string, sectionNumber: number): Promise<AssessmentBriefingTiming> {
  const { data } = await api.post<AssessmentBriefingTiming>(`/student/assessment-attempts/${attemptId}/section-briefing/end`, { sectionNumber });
  return data;
}

export async function saveAssessmentAnswer(attemptId: string, payload: { questionId: string; answerText: string }) {
  const { data } = await api.post(`/student/assessment-attempts/${attemptId}/answers`, payload);
  return data;
}

export async function submitAssessmentAttempt(attemptId: string): Promise<AssessmentResultPayload> {
  const { data } = await api.post<AssessmentResultPayload>(`/student/assessment-attempts/${attemptId}/submit`, { confirmSubmit: true });
  return data;
}

export async function autoSubmitAssessmentAttempt(attemptId: string): Promise<AssessmentResultPayload> {
  const { data } = await api.post<AssessmentResultPayload>(`/student/assessment-attempts/${attemptId}/auto-submit`, { reason: "TIME_UP" });
  return data;
}

export async function getAssessmentAttemptResult(attemptId: string): Promise<AssessmentResultPayload> {
  const { data } = await api.get<AssessmentResultPayload>(`/student/assessment-attempts/${attemptId}/result`);
  return data;
}

export type StudentCompetitionMockAssignment = {
  assignmentId: string;
  mockExamId: string;
  status: string;
  assignmentStatus?: string;
  currentAttemptNumber?: number;
  maxAttempts?: number;
  assignedAt?: string | null;
  dueAt?: string | null;
  instructions?: string | null;
  latestAttemptId?: string | null;
  latestAttemptStatus?: string | null;
  latestResult?: {
    score: number;
    maxScore: number;
    percentage: number;
    accuracyPercentage: number;
    timeTakenSeconds?: number | null;
    timeUtilizationPercentage?: number | null;
    performanceBand?: string | null;
    completedAt?: string | null;
  } | null;
  attemptHistory?: AttemptHistoryEntry[];
  mockExam: {
    mockExamId: string;
    title: string;
    mockCode?: string | null;
    status?: string;
    totalQuestions: number;
    totalMarks: number;
    marksPerQuestion: number;
    durationSeconds: number;
    moduleId?: string | null;
    moduleCode?: string | null;
    moduleName?: string | null;
    levelId?: string | null;
    levelCode?: string | null;
    levelName?: string | null;
  };
};

export async function getStudentCompetitionMockAssignments(): Promise<StudentCompetitionMockAssignment[]> {
  const { data } = await api.get<{ assignments: StudentCompetitionMockAssignment[] }>("/student/competition/mock-assignments");
  return data.assignments;
}

export async function getStudentCompetitionMockInstructions(assignmentId: string): Promise<any> {
  const { data } = await api.get(`/student/competition/mock-assignments/${assignmentId}/instructions`);
  return data;
}

export async function startCompetitionMockAttempt(payload: { assignmentId: string }): Promise<AttemptPayload> {
  const { data } = await api.post<AttemptPayload>("/student/competition/mock-attempts/start", payload);
  return data;
}

export async function resumeCompetitionMockAttempt(attemptId: string): Promise<AttemptPayload | { attemptId: string; status: string; message?: string; resultAvailable?: boolean }> {
  const { data } = await api.get(`/student/competition/mock-attempts/${attemptId}`);
  return data;
}

export async function saveCompetitionMockAnswer(attemptId: string, payload: { questionId: string; selectedOptionId: string }) {
  const { data } = await api.post(`/student/competition/mock-attempts/${attemptId}/answers`, payload);
  return data;
}

export async function submitCompetitionMockAttempt(attemptId: string) {
  const { data } = await api.post(`/student/competition/mock-attempts/${attemptId}/submit`, { confirmSubmit: true });
  return data;
}

export async function autoSubmitCompetitionMockAttempt(attemptId: string) {
  const { data } = await api.post(`/student/competition/mock-attempts/${attemptId}/auto-submit`, { reason: "TIME_UP" });
  return data;
}


export type StudentCompetitionMockResult = {
  attemptId: string;
  studentId?: string;
  assignmentId: string;
  mockExamId: string;
  status: string;
  score: number;
  maxScore: number;
  percentage: number;
  accuracyPercentage: number;
  correct: number;
  wrong: number;
  unanswered: number;
  attempted: number;
  totalQuestions: number;
  timeTakenSeconds?: number | null;
  timeUtilizationPercentage?: number | null;
  performanceBand?: string | null;
  completedAt?: string | null;
  submittedAt?: string | null;
  conceptPerformance: Array<{ concept: string; sectionTitle?: string; sectionNumber?: number; correct: number; total: number; percentage: number }>;
  conceptStrengths: Array<{ concept: string; sectionTitle?: string; sectionNumber?: number; correct: number; total: number; percentage: number }>;
  conceptWeaknesses: Array<{ concept: string; sectionTitle?: string; sectionNumber?: number; correct: number; total: number; percentage: number }>;
  recommendation?: { message?: string } | null;
  questionReview?: Array<{
    questionId: string;
    questionNumber: number;
    sectionNumber?: number | null;
    sectionTitle?: string | null;
    concept?: string | null;
    displayType?: string | null;
    questionText?: string | null;
    operands: unknown[];
    operators: string[];
    metadata?: Record<string, unknown>;
    options: Array<{ optionId: string; label: string; value: string; isCorrect?: boolean }>;
    selectedOption?: { optionId: string; label: string; value: string } | null;
    correctOption?: { optionId: string; label: string; value: string } | null;
    isCorrect: boolean;
    isUnanswered: boolean;
    marksAwarded?: number | null;
    marks?: number | null;
  }>;
  mockExam: {
    title: string;
    mockCode?: string | null;
    totalQuestions: number;
    totalMarks: number;
    marksPerQuestion: number;
    durationSeconds: number;
    moduleCode?: string | null;
    moduleName?: string | null;
    levelCode?: string | null;
    levelName?: string | null;
  };
};

export async function getCompetitionMockResult(attemptId: string): Promise<StudentCompetitionMockResult> {
  const { data } = await api.get<StudentCompetitionMockResult>(`/student/competition/mock-attempts/${attemptId}/result`);
  return data;
}

export type StudentCompetitionProgressInsights = {
  overallScore: number;
  overallAccuracy: number;
  overallTimeUtilization: number;
  totalMocksAttempted: number;
  averageTimePerQuestion: number;
  history: Array<{
    mockExamId: string;
    completedAt: string | null;
    score: number;
    accuracyPercentage: number;
    timeUtilizationPercentage: number | null;
    timeTakenSeconds: number | null;
  }>;
  moduleInsights: Array<{
    moduleId: string;
    moduleCode: string;
    moduleName: string;
    levelId: string;
    levelCode: string;
    levelName: string;
    strongConcepts: Array<{
      concept: string;
      accuracy: number;
      totalQuestions: number;
      timePerQuestion: number;
    }>;
    weakConcepts: Array<{
      concept: string;
      accuracy: number;
      totalQuestions: number;
      timePerQuestion: number;
    }>;
  }>;
};

export async function getCompetitionProgressInsights(): Promise<StudentCompetitionProgressInsights> {
  const { data } = await api.get<StudentCompetitionProgressInsights>("/student/competition/progress/insights");
  return data;
}

// ---------------------------------------------------------------------------
// Annual Competition (Package 4/5) -- the real, single scheduled competition
// event, distinct from the always-available Competition Mock practice
// endpoints above. See backend/app/services/annual_competition_attempt_service.py
// for the full design writeup (heartbeat/pause mechanic, single-session
// guard, section-locked answer capture). Field names mirror that service's
// dict payloads verbatim -- no pydantic alias generator sits in front of
// these routes, same as the Competition Mock ones above.
// ---------------------------------------------------------------------------

export type AnnualCompetitionSlotInfo = {
  slotId: string;
  mode: string;
  slotLabel: string | null;
  scheduledStartAt: string | null;
  scheduledEndAt: string | null;
};

export type AnnualCompetitionAssignmentForStudent = {
  assignmentId: string;
  eventId: string;
  eventName: string;
  eventStatus: string;
  competitionDate: string | null;
  assignedLevelCode: string;
  slot: AnnualCompetitionSlotInfo | null;
  // 2026-10-08: true while the student waits for their slot to be chosen
  // (two or more slots list their level). They cannot start until then.
  slotPending?: boolean;
  latestAttemptId: string | null;
  // NOT_STARTED | IN_PROGRESS | SUBMITTED | FINALIZED
  latestAttemptStatus: string;
  // True when an admin has granted this assignment a retry (Grant Retry on
  // the Results tab) that hasn't been used yet -- stays true even while
  // latestAttemptStatus is still SUBMITTED/FINALIZED from the prior
  // attempt, since that's exactly the case this field exists to unblock.
  hasActiveRetryGrant: boolean;
};

export async function getMyAnnualCompetitionAssignments(): Promise<AnnualCompetitionAssignmentForStudent[]> {
  const { data } = await api.get<{ assignments: AnnualCompetitionAssignmentForStudent[] }>("/student/annual-competition/assignments");
  return data.assignments;
}

export type AnnualCompetitionInstructionsSection = {
  sectionNumber: number;
  sectionTitle: string;
  mode: string | null;
  timeLimitSeconds: number;
  questionCount: number;
  conceptFamily: string;
};

export type AnnualCompetitionInstructions = {
  eventId: string;
  eventName: string;
  competitionDate: string | null;
  assignedLevelCode: string;
  slot: AnnualCompetitionSlotInfo | null;
  slotPending?: boolean;
  totalDurationSeconds: number;
  sections: AnnualCompetitionInstructionsSection[];
  isRetry: boolean;
  instructions: string[];
};

export async function getAnnualCompetitionInstructions(eventId: string): Promise<AnnualCompetitionInstructions> {
  const { data } = await api.get<AnnualCompetitionInstructions>(`/student/annual-competition/events/${eventId}/instructions`);
  return data;
}

export type AnnualCompetitionSectionState = {
  sectionNumber: number;
  // Point 5 fix (2026-09-08): now sent by the backend so the attempt
  // screen can show the section's actual name/mode instead of just its
  // number -- null only for a section timer row seeded before this field
  // existed and never re-saved.
  sectionTitle: string | null;
  mode: string | null;
  // PENDING | ACTIVE | COMPLETED | AUTO_SUBMITTED
  status: string;
  timeLimitSeconds: number;
  remainingSeconds: number | null;
  startedAt: string | null;
  submittedAt: string | null;
  // True while this ACTIVE section is still behind its "coming up" screen:
  // its clock is not running and its questions have not been sent
  // (2026-10-07, section screens).
  briefingPending?: boolean;
  // Sent on the full attempt read (page load, begin-section reply).
  questionCount?: number;
};

// Point 8 (2026-09-08): typed free-text answer (DPS-style), not MCQ --
// options/savedOptionId are gone. questionNumber is now 1-based WITHIN
// this section (fixes the "Question 7 of 6" bug -- see the backend
// service's own docstring on _ActiveSectionQuestionsPayload).
export type AnnualCompetitionQuestion = {
  questionId: string;
  questionNumber: number;
  displayType: string;
  questionText?: string | null;
  operands: number[];
  operators: string[];
  savedAnswerText: string | null;
};

export type AnnualCompetitionAttempt = {
  attemptId: string;
  // null for a PRACTICE attempt -- practice is fully decoupled from any
  // event (2026-09-12: "the practice papers should not be related to any
  // event whatsoever").
  eventId: string | null;
  // null for a PRACTICE attempt -- practice papers are batch-assigned
  // directly to a student with no CompetitionEventAssignment involved.
  assignmentId: string | null;
  levelPaperId: string;
  // Phase G (Competition Practice): "OFFICIAL" or "PRACTICE", now present
  // on every attempt payload. competitionLevelCode is what
  // startAnnualCompetitionPracticeAttempt needs even to RESUME a practice
  // attempt (its lookup filters by level code) -- sourced here so the
  // resume bootstrap effect never needs a second round trip to find it.
  attemptType: string;
  competitionLevelCode: string | null;
  // IN_PROGRESS | SUBMITTED | FINALIZED
  status: string;
  currentSectionNumber: number;
  startedAt: string | null;
  submittedAt: string | null;
  sections: AnnualCompetitionSectionState[];
  // Only present on Start/Resume -- see the service's own docstring on why
  // reads never reissue it.
  sessionToken?: string;
  // Only present while status is IN_PROGRESS -- the currently-active
  // section's questions/options/saved-answers.
  activeSectionQuestions?: AnnualCompetitionQuestion[];
  // How long the screen before a section counts down before it starts the
  // section by itself (2026-10-07, section screens).
  sectionBriefingSeconds?: number;

  // Only on the reply to saving an answer (lean since 2026-10-07): exactly
  // what the server stored for that one question.
  savedAnswer?: { questionId: string; savedAnswerText: string };
};

// 2026-10-07 (section screens): every Start/Resume from this build of the
// app tells the server that the paper page can show the screen before each
// section. The server then holds a newly started section (clock not
// running, questions not sent) until beginAnnualCompetitionSection. A page
// from before this build never sends the flag, and nothing changes for it.
const SUPPORTS_SECTION_BRIEFING = true;

export async function startAnnualCompetitionAttempt(eventId: string): Promise<AnnualCompetitionAttempt> {
  const { data } = await api.post<AnnualCompetitionAttempt>("/student/annual-competition/attempts/start", {
    eventId,
    supportsSectionBriefing: SUPPORTS_SECTION_BRIEFING,
  });
  return data;
}

// The student pressed Start Section on the screen before a section, or its
// countdown ran out: the section's clock runs from now. The reply is the
// full attempt with that section's questions. Safe to call again after a
// lost reply. A short limit of its own so a stalled call can be retried.
export async function beginAnnualCompetitionSection(
  attemptId: string,
  payload: { sessionToken: string; sectionNumber: number }
): Promise<AnnualCompetitionAttempt> {
  const { data } = await api.post<AnnualCompetitionAttempt>(`/student/annual-competition/attempts/${attemptId}/sections/begin`, payload, {
    timeout: 12000,
  });
  return data;
}

export async function getAnnualCompetitionAttempt(attemptId: string): Promise<AnnualCompetitionAttempt> {
  const { data } = await api.get<AnnualCompetitionAttempt>(`/student/annual-competition/attempts/${attemptId}`);
  return data;
}

export async function recordAnnualCompetitionHeartbeat(
  attemptId: string,
  payload: { sessionToken: string; sectionNumber: number }
): Promise<AnnualCompetitionAttempt> {
  const { data } = await api.post<AnnualCompetitionAttempt>(`/student/annual-competition/attempts/${attemptId}/heartbeat`, payload);
  return data;
}

export async function submitAnnualCompetitionSection(
  attemptId: string,
  payload: { sessionToken: string; sectionNumber: number }
): Promise<AnnualCompetitionAttempt> {
  const { data } = await api.post<AnnualCompetitionAttempt>(`/student/annual-competition/attempts/${attemptId}/sections/submit`, payload);
  return data;
}

export async function saveAnnualCompetitionAnswer(
  attemptId: string,
  payload: { sessionToken: string; sectionNumber: number; questionId: string; answerText: string }
): Promise<AnnualCompetitionAttempt> {
  // A short limit of its own (the client-wide default is 90 s): a save that
  // has not been answered in 12 seconds is treated as failed, so the paper
  // page can try it again while the section is still open. Since 2026-10-07
  // the reply is lean: the attempt's state plus `savedAnswer`, no questions.
  const { data } = await api.post<AnnualCompetitionAttempt>(`/student/annual-competition/attempts/${attemptId}/answers`, payload, {
    timeout: 12000,
  });
  return data;
}

// Package 6 (Scoring + Results). "released: false" is the expected common
// state (REQUIREMENTS.md item 5's full lock-down) -- this endpoint always
// returns 200 with result: null rather than an error while a result is
// uncomputed/unreleased.
export type AnnualCompetitionResultSectionTime = {
  sectionNumber: number;
  timeLimitSeconds: number;
  timeTakenSeconds: number;
};

export type AnnualCompetitionResult = {
  resultId: string;
  competitionLevelCode: string;
  score: number;
  maxScore: number;
  percentage: number;
  accuracyPercentage: number;
  correctCount: number;
  wrongCount: number;
  unansweredCount: number;
  timeTakenSeconds: number | null;
  perSectionTime: AnnualCompetitionResultSectionTime[];
  rank: number | null;
  releasedAt: string | null;
};

export type AnnualCompetitionResultPayload = {
  attemptId: string;
  attemptStatus: string;
  released: boolean;
  result: AnnualCompetitionResult | null;
};

export async function getAnnualCompetitionResult(attemptId: string): Promise<AnnualCompetitionResultPayload> {
  const { data } = await api.get<AnnualCompetitionResultPayload>(`/student/annual-competition/attempts/${attemptId}/result`);
  return data;
}

// Package 8 (certificate half). Only ever called once the result above
// returns released:true -- the backend re-checks this independently on
// every call regardless, so a stale client-side flag can never produce a
// certificate download early.
export async function downloadAnnualCompetitionCertificate(attemptId: string): Promise<Blob> {
  const { data } = await api.get(`/student/annual-competition/attempts/${attemptId}/certificate`, {
    responseType: "blob",
  });
  return data;
}

// ---------------------------------------------------------------------------
// Annual Competition Practice (Phase G): student-facing "Start Next Practice
// Paper" + bank-remaining + submitted-practice-history + Answer Sheet/
// Scorecard review. Deliberately separate exports from the OFFICIAL ones
// above -- mirrors this same "official vs practice, always a separate
// surface" convention already followed on the admin (lib/api/admin.ts) and
// teacher sides. getAnnualCompetitionAttemptReview below is the one
// exception: it's shared by OFFICIAL and PRACTICE attempts alike (see the
// backend's own docstring on GetCompetitionEventAttemptReviewForStudent --
// is_released already carries the whole distinction, so there's only ever
// one review endpoint, keyed purely by attemptId).
// ---------------------------------------------------------------------------

// Shailesh's Phase G correction (2026-09-11): "the students should be able
// to practice any paper even if they do not have any official competition
// attempts, that is the whole point of this entire practice feature." Then
// fully decoupled from any event (2026-09-12): "the practice papers should
// not be related to any event whatsoever, its only for practice leading to
// the main event." This is the discovery endpoint: every distinct
// competition level this student has ANY practice papers for, independent
// of official assignment AND independent of any event, with the same
// totalAssigned/consumedCount/remainingCount summary the bank endpoint
// gives per-paper -- see ListMyAnnualCompetitionPracticeScopes's own
// docstring on the backend.
export type AnnualCompetitionPracticeScope = {
  competitionLevelCode: string;
  totalAssigned: number;
  consumedCount: number;
  remainingCount: number;
};

export async function getMyAnnualCompetitionPracticeScopes(): Promise<AnnualCompetitionPracticeScope[]> {
  const { data } = await api.get<{ scopes: AnnualCompetitionPracticeScope[] }>("/student/annual-competition/practice/scopes");
  return data.scopes;
}

export async function startAnnualCompetitionPracticeAttempt(competitionLevelCode: string): Promise<AnnualCompetitionAttempt> {
  const { data } = await api.post<AnnualCompetitionAttempt>("/student/annual-competition/practice/attempts/start", {
    competitionLevelCode,
    supportsSectionBriefing: SUPPORTS_SECTION_BRIEFING,
  });
  return data;
}

// 2026-09-14 (Shailesh): practice-equivalent of AnnualCompetitionInstructions
// above -- shown before Start, same as the official flow, so practice gets
// students used to what the real competition day looks like. No eventId/
// slot/competitionDate/isRetry here -- practice has none of those; isResume
// tells the page it's describing an already-started (not yet finished)
// practice attempt rather than a fresh one.
export type AnnualCompetitionPracticeInstructions = {
  competitionLevelCode: string;
  totalDurationSeconds: number;
  sections: AnnualCompetitionInstructionsSection[];
  isResume: boolean;
  instructions: string[];
};

export async function getAnnualCompetitionPracticeInstructions(competitionLevelCode: string): Promise<AnnualCompetitionPracticeInstructions> {
  const { data } = await api.get<AnnualCompetitionPracticeInstructions>(`/student/annual-competition/practice/${competitionLevelCode}/instructions`);
  return data;
}

// Mirrors AnnualCompetitionPracticeBank/-BankPaper in lib/api/admin.ts field
// for field -- same GetAnnualCompetitionPracticeBankForStudent shape, just
// reached via the student-scoped route (no studentId param needed, it's
// always "me").
export type AnnualCompetitionPracticeBankPaper = {
  levelPaperId: string;
  competitionLevelCode: string;
  status: string;
  assignedAt: string | null;
  consumedAt: string | null;
  isConsumed: boolean;
  // paperOrdinal/paperLabel (2026-09-14, Shailesh -- "Practice Paper 1, 2
  // and so on... it should not appear absurdly and without context"):
  // stable position of this paper among every practice paper ever assigned
  // to this student for this level, computed server-side so it can never
  // drift from the same paper's label once it's later consumed/attempted.
  paperOrdinal: number | null;
  paperLabel: string;
};

export type AnnualCompetitionPracticeBank = {
  studentId: string;
  studentCode: string | null;
  competitionLevelCode: string | null;
  totalAssigned: number;
  consumedCount: number;
  remainingCount: number;
  papers: AnnualCompetitionPracticeBankPaper[];
};

export async function getAnnualCompetitionPracticeBank(competitionLevelCode?: string | null): Promise<AnnualCompetitionPracticeBank> {
  const { data } = await api.get<AnnualCompetitionPracticeBank>(`/student/annual-competition/practice/bank`, {
    params: { competitionLevelCode: competitionLevelCode || undefined },
  });
  return data;
}

// Phase E: the submitted-practice-history sibling of the bank query above
// (which only answers "how many are left") -- one row per PRACTICE attempt
// ever started, newest first, IN_PROGRESS ones included so a resumable
// half-done paper still shows up (see the backend's own docstring on
// ListMyAnnualCompetitionPracticeAttempts). 2026-09-12 (decoupling): no
// event scope anymore -- this is every practice attempt this student has
// ever started, across all time.
export type AnnualCompetitionPracticeAttemptResult = {
  score: number;
  maxScore: number;
  percentage: number;
  accuracyPercentage: number;
  correctCount: number;
  wrongCount: number;
  unansweredCount: number;
  timeTakenSeconds: number | null;
};

export type AnnualCompetitionPracticeAttemptRow = {
  attemptId: string;
  // levelPaperId is the join key back to a bank paper (see
  // AnnualCompetitionPracticeBankPaper.levelPaperId above) -- what lets the
  // unified practice-papers table merge "still pending" bank rows with
  // "already attempted" rows into one assignment-ordered list.
  levelPaperId: string;
  competitionLevelCode: string;
  paperOrdinal: number | null;
  paperLabel: string;
  status: string;
  startedAt: string | null;
  submittedAt: string | null;
  result: AnnualCompetitionPracticeAttemptResult | null;
};

export type AnnualCompetitionPracticeAttemptsList = {
  competitionLevelCode: string | null;
  totalAttempts: number;
  attempts: AnnualCompetitionPracticeAttemptRow[];
};

export async function getMyAnnualCompetitionPracticeAttempts(
  competitionLevelCode?: string | null
): Promise<AnnualCompetitionPracticeAttemptsList> {
  const { data } = await api.get<AnnualCompetitionPracticeAttemptsList>(`/student/annual-competition/practice/attempts`, {
    params: { competitionLevelCode: competitionLevelCode || undefined },
  });
  return data;
}

// Phase E/G: the student/parent-facing Answer Sheet + Scorecard -- shared by
// OFFICIAL and PRACTICE attempts (see the module note above). Mirrors
// AnnualCompetitionAttemptReview* in lib/api/admin.ts field for field, with
// one deliberate difference: attemptType/competitionLevelCode/result/
// sections are only ever populated once released is true (an unreleased or
// voided result returns the same lean "not released" shape
// getAnnualCompetitionResult already uses -- never a partial peek), and
// result here has no isReleased/isVoided (released is already known true by
// the time result is non-null).
export type AnnualCompetitionAttemptReviewQuestion = {
  questionId: string;
  questionNumber: number;
  displayType: string | null;
  questionText: string | null;
  operands: Array<number | string>;
  operators: string[];
  studentAnswer: string | null;
  correctAnswer: string | null;
  isUnanswered: boolean;
  isCorrect: boolean;
};

export type AnnualCompetitionAttemptReviewSection = {
  sectionNumber: number;
  sectionTitle: string | null;
  mode: string | null;
  status: string;
  timeLimitSeconds: number | null;
  startedAt: string | null;
  submittedAt: string | null;
  questions: AnnualCompetitionAttemptReviewQuestion[];
};

export type AnnualCompetitionAttemptReviewResult = {
  score: number;
  maxScore: number;
  percentage: number;
  accuracyPercentage: number;
  correctCount: number;
  wrongCount: number;
  unansweredCount: number;
  timeTakenSeconds: number | null;
  rank: number | null;
};

export type AnnualCompetitionAttemptReview = {
  attemptId: string;
  attemptStatus: string;
  attemptType?: string;
  competitionLevelCode?: string | null;
  released: boolean;
  result: AnnualCompetitionAttemptReviewResult | null;
  sections: AnnualCompetitionAttemptReviewSection[] | null;
};

export async function getAnnualCompetitionAttemptReview(attemptId: string): Promise<AnnualCompetitionAttemptReview> {
  const { data } = await api.get<AnnualCompetitionAttemptReview>(`/student/annual-competition/attempts/${attemptId}/review`);
  return data;
}
