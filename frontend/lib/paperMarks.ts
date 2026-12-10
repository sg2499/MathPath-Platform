// Assessments written on paper in class (2026-12-09, Shailesh). The teacher
// enters the marks section by section from the paper's Marks & Progress
// Report page; the result then counts exactly like an online one.

export const PAPER_BACKDATE_DAYS = 60;

export type SittingMode = "ONLINE" | "PAPER";

export type PaperSection = {
  sectionNumber: number;
  key: string;
  title?: string | null;
  method?: string | null;
  methods?: string[];
  questionCount: number;
  marksEach: number;
  maxMarks: number;
};

export type PaperSectionMarks = PaperSection & { marks: number; correct: number };

export type PaperMarksEntry = { sectionNumber: number; marks: number };

export type PaperCorrection = {
  at: string;
  byName?: string | null;
  reason: string;
  before: { score: number; status: string; sections: PaperSectionMarks[] };
  after: { score: number; status: string; sections: PaperSectionMarks[] };
};

export type PaperMarksState = {
  assignmentId: string;
  sittingMode: SittingMode;
  studentId: string;
  studentName?: string | null;
  studentCode?: string | null;
  title: string;
  levelCode?: string | null;
  levelName?: string | null;
  examAt: string;
  versionNumber?: number | null;
  totalMarks: number;
  benchmarkPercentage: number;
  sections: PaperSection[];
  canEnter: boolean;
  blockedReason?: string | null;
  recorded?: {
    attemptId: string;
    sections: PaperSectionMarks[];
    score: number;
    maxScore: number;
    percentage: number;
    status: string;
    examAt?: string | null;
    recordedAt?: string | null;
    recordedByName?: string | null;
    corrections: PaperCorrection[];
  } | null;
};

// What the form holds while typing: text per section number.
export type PaperMarksDraft = Record<number, string>;

export type PaperMarksCheck = {
  rows: Array<PaperSection & { value: string; marks: number | null; error: string | null }>;
  total: number;
  complete: boolean;
  valid: boolean;
  percentage: number;
  cleared: boolean;
};

function Show(Value: number) {
  return Number.isInteger(Value) ? String(Value) : String(Number(Value.toFixed(2)));
}

// The same checks the server makes, so a typo shows at once by its row.
export function CheckPaperMarksDraft(Sections: PaperSection[], Draft: PaperMarksDraft, TotalMarks: number, Benchmark: number): PaperMarksCheck {
  let Total = 0;
  let Complete = true;
  let Valid = true;
  const Rows = Sections.map((Section) => {
    const Value = (Draft[Section.sectionNumber] ?? "").trim();
    if (!Value) {
      Complete = false;
      return { ...Section, value: Value, marks: null, error: null };
    }
    const Marks = Number(Value);
    let Error: string | null = null;
    if (!Number.isFinite(Marks)) Error = "Enter a number.";
    else if (Marks < 0 || Marks > Section.maxMarks + 1e-9) Error = `From 0 to ${Show(Section.maxMarks)}.`;
    else if (Section.marksEach && Math.abs(Marks / Section.marksEach - Math.round(Marks / Section.marksEach)) > 1e-9) Error = `A multiple of ${Show(Section.marksEach)}.`;
    if (Error) {
      Valid = false;
      return { ...Section, value: Value, marks: null, error: Error };
    }
    Total += Marks;
    return { ...Section, value: Value, marks: Marks, error: null };
  });
  // Exactly the server's rounding (NormalizeAssessmentScore and
  // NormalizeAssessmentPercentage): whole marks, whole percent, half up.
  const Whole = (Value: number) => Math.floor(Math.max(0, Value) + 0.5);
  const Score = Whole(TotalMarks > 0 ? Math.min(Total, TotalMarks) : Total);
  const Percentage = TotalMarks > 0 ? Math.min(100, Whole((Score / TotalMarks) * 100)) : 0;
  return { rows: Rows, total: Total, complete: Complete, valid: Valid, percentage: Percentage, cleared: Percentage >= Benchmark };
}

export function PaperMarksEntries(Check: PaperMarksCheck): PaperMarksEntry[] {
  return Check.rows.map((Row) => ({ sectionNumber: Row.sectionNumber, marks: Number(Row.marks ?? 0) }));
}

export function DraftFromRecorded(Sections?: PaperSectionMarks[] | null): PaperMarksDraft {
  const Draft: PaperMarksDraft = {};
  for (const Section of Sections || []) Draft[Section.sectionNumber] = String(Section.marks);
  return Draft;
}

export function ShowMarks(Value: number | null | undefined) {
  if (Value == null || Number.isNaN(Value)) return "-";
  return Show(Value);
}
