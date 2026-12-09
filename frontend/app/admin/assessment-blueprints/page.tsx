
"use client";

import { SectionMethodTag, SectionTitleWithoutMethod } from "@/components/common/SectionMethodTag";
import { AppShell } from "@/components/common/AppShell";
import { EmptyState } from "@/components/common/EmptyState";
import { QuestionNavigator } from "@/components/student/QuestionNavigator";
import { MathQuestionDisplay } from "@/components/common/MathQuestionDisplay";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { apiErrorMessage } from "@/lib/api";
import { CreatePersistedUiStateKey, usePersistentUiState } from "@/lib/persistedUiState";
import {
  archiveAdminAssessmentBlueprint,
  createAdminAssessmentBlueprint,
  deleteAdminAssessmentBlueprint,
  downloadAssessmentPaper,
  generateAdminAssessmentPreview,
  getAdminAssessmentBlueprints,
  getAdminGeneratedAssessment,
  getAssessmentSectionsForLevel,
  getLessons,
  getLevels,
  getModules,
  makeAdminAssessmentVersionAvailable,
  pauseAdminAssessmentVersion,
  publishAdminAssessmentBlueprint,
  updateAdminAssessmentBlueprint,
  type AssessmentBlueprint,
  type AssessmentGeneratedVersion,
  type AssessmentSectionItem,
} from "@/lib/api/admin";
import { saveBlob } from "@/lib/api/payments";
import type { LessonItem } from "@/types/curriculum";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArrowLeft,
  AlertTriangle,
  BadgeCheck,
  Calculator,
  BookOpenCheck,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  FilePenLine,
  FileText,
  Gauge,
  Hash,
  Info as InfoIcon,
  Layers3,
  ListChecks,
  Loader2,
  RefreshCw,
  Minus,
  PauseCircle,
  PlayCircle,
  Rocket,
  Save,
  Search,
  ShieldCheck,
  Sparkles,
  Target,
  Trash2,
  Zap,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

type BlueprintStatusFilter = "" | "ALL" | "DRAFT" | "PUBLISHED" | "ARCHIVED";

// Generic distribution row -- covers both YLM's lesson-wise distribution and
// IM/MM's section-wise distribution (2026-07-22). itemId/itemNumber/itemTitle
// hold a lessonId/lessonNumber/lessonTitle or a sectionKey/sectionNumber/
// sectionTitle depending on isSection, so the whole Create-tab matrix, Manage
// card preview, and detail tabs below can share one code path instead of two
// parallel ones.
type DistributionRowState = {
  itemId: string;
  itemNumber: number;
  itemTitle: string;
  questionCount: number;
  isSection: boolean;
  // Section rows only (2026-11-02, Shailesh): whole marks per question set by
  // the admin, and whether the section is in the paper ("the option of
  // omission in special scenarios" -- 0 questions when left out).
  marksPerQuestion: number;
  included: boolean;
  // 2026-12-09: the section's method(s), ABACUS / VISUAL.
  methods?: string[];
};

// Each section starts at today's marks: 1, or 5 for Skill Stacker / Concept
// Drill ("keep that as 1 and 5 and let the admin change it").
function defaultSectionMarks(section: AssessmentSectionItem) {
  return Math.max(1, Math.round(Number(section.defaultMarksPerQuestion ?? section.marksPerQuestion ?? 1)));
}

// Marks are whole numbers only ("whole numbers only").
function wholeMarks(value: unknown) {
  const parsed = Math.floor(Number(value));
  return Number.isFinite(parsed) && parsed >= 1 ? Math.min(100, parsed) : 1;
}

function secondsFromMinutes(value: number) {
  return Math.max(60, Math.round(value * 60));
}

function distributeEvenlyFromLessons(lessons: LessonItem[], totalQuestions: number): DistributionRowState[] {
  if (!lessons.length) return [];
  const safeTotal = Math.max(lessons.length, Number(totalQuestions || lessons.length));
  const base = Math.floor(safeTotal / lessons.length);
  let remainder = safeTotal % lessons.length;
  return lessons.map((lesson) => {
    const extra = remainder > 0 ? 1 : 0;
    remainder -= extra;
    return {
      itemId: lesson.lessonId,
      itemNumber: lesson.lessonNumber,
      itemTitle: lesson.lessonTitle,
      questionCount: Math.max(1, base + extra),
      isSection: false,
      marksPerQuestion: 1,
      included: true,
    };
  });
}

function distributeEvenlyFromSections(sections: AssessmentSectionItem[], totalQuestions: number): DistributionRowState[] {
  if (!sections.length) return [];
  const safeTotal = Math.max(sections.length, Number(totalQuestions || sections.length));
  const base = Math.floor(safeTotal / sections.length);
  let remainder = safeTotal % sections.length;
  return sections.map((section) => {
    const extra = remainder > 0 ? 1 : 0;
    remainder -= extra;
    return {
      itemId: section.sectionKey,
      itemNumber: section.sectionNumber,
      itemTitle: section.sectionTitle,
      questionCount: Math.max(1, base + extra),
      isSection: true,
      marksPerQuestion: defaultSectionMarks(section),
      included: true,
      methods: section.methods,
    };
  });
}

function sumDistribution(distribution: DistributionRowState[]) {
  return distribution.reduce((sum, item) => sum + Number(item.questionCount || 0), 0);
}

function partitionWeightedSections(sections: AssessmentSectionItem[]) {
  return {
    weighted: sections.filter((section) => section.isWeighted),
    normal: sections.filter((section) => !section.isWeighted),
  };
}

// 2026-07-23, Shailesh: concept-weighted modules (IM today) must always
// total exactly 100 marks -- (marksPerQuestion x weightedQuestionCount) for
// Skill Stacker/Concept Drill questions + 1 mark x every other question.
// The admin only ever picks weightedQuestionCount; everything else (the
// normal sections' question counts) is derived so the paper can never
// silently drift off 100. Mirrors validate_section_distribution()'s
// enforcement of the same rule in assessment_blueprint_service.py -- this is
// a convenience default, not the source of truth; the backend re-validates
// independently regardless of what the frontend computes.
function distributeWeighted100(sections: AssessmentSectionItem[], weightedQuestionCount: number): DistributionRowState[] {
  const { weighted, normal } = partitionWeightedSections(sections);
  if (!weighted.length || !normal.length) return distributeEvenlyFromSections(sections, sections.length);
  const marksPerWeightedQuestion = weighted[0]?.marksPerQuestion || 5;
  const safeWeightedCount = Math.max(weighted.length, Number(weightedQuestionCount || weighted.length));
  const normalMarksTotal = 100 - safeWeightedCount * marksPerWeightedQuestion;
  const weightedRows = distributeEvenlyFromSections(weighted, safeWeightedCount);
  const normalRows = distributeEvenlyFromSections(normal, Math.max(normal.length, normalMarksTotal));
  // 2026-07-24 fix: computing weighted/normal counts separately must never
  // reorder the matrix. This array's order becomes AssessmentBlueprintSection
  // .display_order on save, which GenerateAssessmentVersion() then iterates
  // in order to number questions -- so returning weighted-first (the original
  // bug here) made Skill Stacker/Concept Drill generate as Questions 1-N and
  // list as the first section everywhere, even though it's Section 8 (last)
  // in every IM level's registry. Re-sort back to the level's real section
  // order (the `sections` param, sourced straight from the registry) before
  // returning.
  const rowsByKey = new Map([...weightedRows, ...normalRows].map((row) => [row.itemId, row]));
  return sections.map((section) => rowsByKey.get(section.sectionKey)!);
}

// Real marks total for a distribution: questions x marks each, added over
// the included sections (2026-11-02: marks are set per section by the admin).
// Keeps the "always exactly 100 marks" rule visible live in the Studio.
function distributionMarksTotal(distribution: DistributionRowState[]): number {
  return distribution.reduce((sum, row) => sum + (row.included ? Number(row.questionCount || 0) * Number(row.marksPerQuestion || 0) : 0), 0);
}

// Auto Balance (2026-11-02): the sections at the most common marks value
// share whatever marks the other sections leave, as evenly as whole questions
// allow; sections set to other marks (e.g. a 5-mark Skill Stacker) keep their
// question count. With the starting marks this gives exactly today's layout
// (e.g. IM-L1: 2 Skill Stacker questions, 18 in each 1-mark section).
function autoBalanceSections(rows: DistributionRowState[]): DistributionRowState[] {
  const included = rows.filter((row) => row.included);
  if (!included.length) return rows;
  const frequency = new Map<number, number>();
  included.forEach((row) => frequency.set(row.marksPerQuestion, (frequency.get(row.marksPerQuestion) || 0) + 1));
  const fillMarks = [...frequency.entries()].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0][0];
  const fillers = included.filter((row) => row.marksPerQuestion === fillMarks);
  const fixedMarks = included.filter((row) => row.marksPerQuestion !== fillMarks).reduce((sum, row) => sum + Math.max(1, row.questionCount) * row.marksPerQuestion, 0);
  const fillQuestions = Math.max(fillers.length, Math.floor(Math.max(0, 100 - fixedMarks) / fillMarks));
  const base = Math.floor(fillQuestions / fillers.length);
  let extra = fillQuestions - base * fillers.length;
  const counts = new Map<string, number>();
  fillers.forEach((row) => {
    const add = extra > 0 ? 1 : 0;
    extra -= add;
    counts.set(row.itemId, Math.max(1, base + add));
  });
  return rows.map((row) => {
    if (!row.included) return { ...row, questionCount: 0 };
    if (counts.has(row.itemId)) return { ...row, questionCount: counts.get(row.itemId)! };
    return { ...row, questionCount: Math.max(1, row.questionCount) };
  });
}

function marksValidationCopy(marks: number | null) {
  if (marks === null) return "Loading...";
  if (marks === 100) return "Total marks are exactly 100. Ready to save or publish.";
  if (marks > 100) return `Total marks are ${marks}, ${marks - 100} over 100. Reduce a section's questions or marks each.`;
  return `Total marks are ${marks}, ${100 - marks} short of 100. Add questions to a section or raise its marks each.`;
}

function marksPerQuestion(totalQuestions: number) {
  return totalQuestions ? "Auto-Balanced" : "—";
}

// MM is flat 1 mark/question everywhere. PM, BM, and IM (and any future
// concept-weighted module) are 5 marks for Skill Stacker/Concept Drill and 1
// otherwise -- PM's and BM's own Concept Drill sections carry the same
// 5-mark weighting as IM's, they just label the module-level default as
// "Flat" here since most of their sections are 1 mark and only Concept Drill
// deviates (kept as a distinct label from IM's so the admin can tell PM/BM's
// Concept Drill is the only weighted section, not a whole different scheme).
// YLM (added 2026-08-11) joins MM's exact flat scheme -- always 100
// questions at 1 mark each, no Skill Stacker/Concept Drill-style weighted
// concept at all. Any future module not listed here keeps the original
// fixed-100-total auto-balanced scheme. See ResolvedAssessmentQuestionMark()
// in assessment_engine_service.py.
function marksModeLabel(moduleCode: string | null | undefined) {
  if (moduleCode === "MM" || moduleCode === "YLM") return "Flat (1 Each)";
  if (moduleCode === "PM" || moduleCode === "BM") return "Flat (1 Each, 5 For Concept Drill)";
  if (moduleCode === "IM") return "Concept-Weighted";
  return "Auto-Balanced";
}

// Marks for a saved paper (2026-11-02): section-wise papers carry the marks
// each section was saved with, so show those rather than the module's old
// fixed rule. Lesson-wise papers keep the module rule.
function blueprintMarksSummary(item: AssessmentBlueprint): { label: string; helper: string } {
  const rows = item.distributionMode === "SECTION_WISE" ? (item.sectionDistribution || []).filter((row) => (row.included ?? row.questionCount > 0) && row.marksPerQuestion != null) : [];
  if (!rows.length) {
    const code = item.moduleCode;
    return {
      label: marksModeLabel(code),
      helper: code === "MM" || code === "YLM" ? "Every Question Is 1 Mark" : code === "PM" || code === "BM" ? "5 For Concept Drill, 1 Otherwise" : code === "IM" ? "5 For Skill Stacker/Concept Drill" : "Exact 100-Mark Total",
    };
  }
  const values = Array.from(new Set(rows.map((row) => Number(row.marksPerQuestion))));
  if (values.length === 1) return { label: `${values[0]} Each`, helper: `Every Question Is ${values[0]} ${values[0] === 1 ? "Mark" : "Marks"}` };
  const groups = values.sort((a, b) => a - b).map((value) => `${value} for ${rows.filter((row) => Number(row.marksPerQuestion) === value).map((row) => row.sectionTitle || row.sectionKey).join(", ")}`);
  return { label: "Set Per Section", helper: groups.join("; ") };
}

// Normalizes a saved blueprint's distribution (whichever mode it's in) into
// one shape for read-only display -- Manage cards, Overview tab -- so those
// don't need their own SECTION_WISE/LESSON_WISE branching.
function blueprintDistributionEntries(item: AssessmentBlueprint) {
  if (item.distributionMode === "SECTION_WISE") {
    return (item.sectionDistribution || []).map((section) => ({
      key: section.sectionKey,
      label: section.sectionNumber != null ? `S${section.sectionNumber}` : section.sectionKey,
      title: SectionTitleWithoutMethod(section.sectionTitle || section.sectionKey, section.methods),
      methods: section.methods || [],
      questionCount: section.questionCount,
      marksPerQuestion: section.marksPerQuestion ?? null,
      included: section.included ?? section.questionCount > 0,
    }));
  }
  return (item.lessonDistribution || []).map((lesson) => ({
    key: lesson.lessonId,
    label: `L${lesson.lessonNumber}`,
    title: lesson.lessonTitle,
    methods: [] as string[],
    questionCount: lesson.questionCount,
    marksPerQuestion: null as number | null,
    included: true,
  }));
}

function statusTone(status: string) {
  const text = String(status || "").toUpperCase();
  if (text === "PUBLISHED") return "border-emerald-200 bg-emerald-50 text-emerald-700";
  if (text === "ARCHIVED") return "border-slate-200 bg-slate-50 text-slate-600";
  return "border-amber-200 bg-amber-50 text-amber-700";
}

function statusIcon(status: string) {
  const text = String(status || "").toUpperCase();
  if (text === "PUBLISHED") return <BadgeCheck size={14} />;
  if (text === "ARCHIVED") return <Archive size={14} />;
  return <FilePenLine size={14} />;
}

function differenceCopy(difference: number) {
  if (difference === 0) return "Perfect match. Ready to save or publish.";
  if (difference > 0) return `Reduce ${difference} question${difference === 1 ? "" : "s"} to match the total.`;
  return `Add ${Math.abs(difference)} question${Math.abs(difference) === 1 ? "" : "s"} to match the total.`;
}

export default function AdminAssessmentBlueprintBuilderPage() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();

  const AssessmentStudioStateKey = CreatePersistedUiStateKey("admin", "assessment-studio");
  const [search, setSearch] = usePersistentUiState(CreatePersistedUiStateKey(AssessmentStudioStateKey, "search"), "");
  const [statusFilter, setStatusFilter] = usePersistentUiState<BlueprintStatusFilter>(CreatePersistedUiStateKey(AssessmentStudioStateKey, "status-filter"), "");
  const [manageModuleFilter, setManageModuleFilter] = usePersistentUiState(CreatePersistedUiStateKey(AssessmentStudioStateKey, "module-filter"), "");
  const [manageLevelFilter, setManageLevelFilter] = usePersistentUiState(CreatePersistedUiStateKey(AssessmentStudioStateKey, "level-filter"), "");
  const [selectedBlueprint, setSelectedBlueprint] = useState<AssessmentBlueprint | null>(null);
  const [editingBlueprint, setEditingBlueprint] = useState<AssessmentBlueprint | null>(null);
  const [pendingDeleteBlueprint, setPendingDeleteBlueprint] = useState<AssessmentBlueprint | null>(null);
  const [activeTab, setActiveTab] = usePersistentUiState<"CREATE" | "MANAGE">(CreatePersistedUiStateKey(AssessmentStudioStateKey, "active-tab"), (() => {
    if (typeof window === "undefined") return "CREATE";
    return new URLSearchParams(window.location.search).get("tab") === "manage" ? "MANAGE" : "CREATE";
  })());


  function ChangeBlueprintTab(NextTab: "CREATE" | "MANAGE") {
    setActiveTab(NextTab);
    if (typeof window === "undefined") return;
    const NextUrl = new URL(window.location.href);
    if (NextTab === "CREATE") NextUrl.searchParams.delete("tab");
    else NextUrl.searchParams.set("tab", "manage");
    window.history.replaceState(null, "", `${NextUrl.pathname}${NextUrl.search}${NextUrl.hash}`);
  }

  const [title, setTitle] = useState("");
  const [moduleId, setModuleId] = useState("");
  const [levelId, setLevelId] = useState("");
  const [totalQuestions, setTotalQuestions] = useState(40);
  // Only used for concept-weighted modules (IM today) -- how many Skill
  // Stacker/Concept Drill questions (5 marks each) to include. Everything
  // else about the paper (normal-section counts, total questions) is
  // derived from this so the assessment always totals exactly 100 marks.
  // Default of 2 matches Shailesh's choice; editable per assessment.
  // 2026-11-02: no longer typed by the admin (marks and questions are set per
  // section in the matrix); kept as the starting layout -- 2 Skill Stacker /
  // Concept Drill questions -- so a new paper starts exactly as before.
  const [weightedQuestionCount] = useState(2);
  const [durationMinutes, setDurationMinutes] = useState(60);
  const [instructions, setInstructions] = useState("Answer all questions carefully. Review your work before submitting.");
  const [distribution, setDistribution] = useState<DistributionRowState[]>([]);

  const modulesQuery = useQuery({ queryKey: ["admin-modules"], queryFn: getModules, enabled: ready });
  const levelsQuery = useQuery({ queryKey: ["admin-levels", moduleId], queryFn: () => getLevels(moduleId), enabled: ready && Boolean(moduleId) });
  const lessonsQuery = useQuery({ queryKey: ["admin-lessons", levelId], queryFn: () => getLessons(levelId), enabled: ready && Boolean(levelId) });
  // Probed for every selected level -- isSectionWise tells the Create tab
  // whether to build its distribution matrix from mock sections (IM/MM) or
  // fall back to the lesson-wise matrix above (YLM, or any module without a
  // section registry yet). See /admin/levels/{levelId}/assessment-sections.
  const sectionsQuery = useQuery({ queryKey: ["admin-assessment-sections", levelId], queryFn: () => getAssessmentSectionsForLevel(levelId), enabled: ready && Boolean(levelId) });
  const blueprintsQuery = useQuery({
    queryKey: ["admin-assessment-blueprints", statusFilter],
    queryFn: () => getAdminAssessmentBlueprints({ includeArchived: statusFilter === "ARCHIVED" || statusFilter === "ALL" || !statusFilter, status: !statusFilter || statusFilter === "ALL" ? undefined : statusFilter }),
    enabled: ready,
  });

  const modules = modulesQuery.data ?? [];
  const levels = levelsQuery.data ?? [];
  const lessons = lessonsQuery.data ?? [];
  const isSectionWiseLevel = Boolean(sectionsQuery.data?.isSectionWise);
  const sections = isSectionWiseLevel ? sectionsQuery.data?.sections ?? [] : [];
  const blueprints = blueprintsQuery.data?.items ?? [];
  const itemNoun = isSectionWiseLevel ? "Section" : "Lesson";
  const distributionSourceCount = isSectionWiseLevel ? sections.length : lessons.length;
  // Concept-weighted (IM today, driven by weightedQuestionCount) vs flat
  // section-wise (MM, always exactly 100 questions at 1 mark) vs lesson-wise
  // (YLM, untouched free-typed Total Questions) -- three distinct paths, see
  // ResolvedAssessmentQuestionMark() in assessment_engine_service.py.
  const weightedSectionCount = sections.filter((section) => section.isWeighted).length;
  const hasWeightedSections = isSectionWiseLevel && weightedSectionCount > 0;
  const isFlatHundredLevel = isSectionWiseLevel && !hasWeightedSections;

  useEffect(() => { setLevelId(""); setDistribution([]); }, [moduleId]);
  useEffect(() => { setManageLevelFilter(""); }, [manageModuleFilter]);
  useEffect(() => {
    // Skip while an existing DRAFT is being edited -- beginEditBlueprint()
    // already loaded its exact saved distribution below; auto-balancing here
    // would silently discard it the moment this level's sections finish
    // loading.
    if (!levelId || sectionsQuery.isLoading || editingBlueprint) return;
    if (isSectionWiseLevel) {
      if (!sections.length) { setDistribution([]); return; }
      if (hasWeightedSections) { setDistribution(distributeWeighted100(sections, weightedQuestionCount)); return; }
      setDistribution(distributeEvenlyFromSections(sections, 100));
      return;
    }
    if (!lessons.length) { setDistribution([]); return; }
    setDistribution(distributeEvenlyFromLessons(lessons, totalQuestions));
  }, [levelId, lessons.length, sections.length, isSectionWiseLevel, sectionsQuery.isLoading, hasWeightedSections, weightedQuestionCount, editingBlueprint]);

  const selectedModule = modules.find((item) => item.moduleId === moduleId);
  const selectedLevel = levels.find((item) => item.levelId === levelId);
  const distributionTotal = sumDistribution(distribution);
  // For section-wise levels, Total Questions is derived from the actual
  // distribution (never independently typed) -- always trivially in sync,
  // so the only real invariant left to check is the marks total.
  const submittedTotalQuestions = isSectionWiseLevel ? distributionTotal : totalQuestions;
  const distributionDifference = isSectionWiseLevel ? 0 : distributionTotal - totalQuestions;
  const distributionMarks = isSectionWiseLevel ? distributionMarksTotal(distribution) : null;
  const marksMismatch = isSectionWiseLevel && distributionMarks !== 100;
  const omittedSections = isSectionWiseLevel ? distribution.filter((item) => !item.included) : [];
  const includedSectionCount = distribution.filter((item) => item.included).length;
  const validDistribution = distribution.length > 0
    && (isSectionWiseLevel
      ? includedSectionCount > 0
        && distribution.every((item) => (item.included ? item.questionCount > 0 && Number.isInteger(item.marksPerQuestion) && item.marksPerQuestion >= 1 : true))
        && !marksMismatch
      : distribution.every((item) => item.questionCount > 0) && distributionTotal === totalQuestions);
  const canCreate = Boolean(title.trim() && moduleId && levelId && submittedTotalQuestions > 0 && durationMinutes > 0 && validDistribution);

  const manageModuleOptions = useMemo(() => {
    const ModuleMap = new Map<string, string>();
    blueprints.forEach((Item) => {
      const Key = String(Item.moduleCode || Item.moduleId || "");
      if (!Key) return;
      const Label = Item.moduleName ? `${Key} · ${Item.moduleName}` : Key;
      if (!ModuleMap.has(Key)) ModuleMap.set(Key, Label);
    });
    return Array.from(ModuleMap.entries()).sort((First, Second) => First[1].localeCompare(Second[1], undefined, { numeric: true }));
  }, [blueprints]);

  const manageLevelOptions = useMemo(() => {
    const LevelMap = new Map<string, string>();
    blueprints
      .filter((Item) => !manageModuleFilter || manageModuleFilter === "ALL" || String(Item.moduleCode || Item.moduleId || "") === manageModuleFilter)
      .forEach((Item) => {
        const Key = String(Item.levelCode || Item.levelId || "");
        if (!Key) return;
        const Label = Item.levelName ? `${Key} · ${Item.levelName}` : Key;
        if (!LevelMap.has(Key)) LevelMap.set(Key, Label);
      });
    return Array.from(LevelMap.entries()).sort((First, Second) => First[1].localeCompare(Second[1], undefined, { numeric: true }));
  }, [blueprints, manageModuleFilter]);

  const filteredBlueprints = useMemo(() => {
    const q = search.trim().toLowerCase();
    return blueprints.filter((item) =>
      (!manageModuleFilter || manageModuleFilter === "ALL" || String(item.moduleCode || item.moduleId || "") === manageModuleFilter) &&
      (!manageLevelFilter || manageLevelFilter === "ALL" || String(item.levelCode || item.levelId || "") === manageLevelFilter) &&
      (!q || [item.title, item.moduleCode, item.moduleName, item.levelCode, item.levelName, item.status, item.createdByName].filter(Boolean).join(" ").toLowerCase().includes(q)),
    );
  }, [blueprints, search, manageModuleFilter, manageLevelFilter]);

  function toDistributionPayload(rows: DistributionRowState[]) {
    return rows.map((item) => item.isSection
      ? { sectionKey: item.itemId, questionCount: item.included ? Number(item.questionCount) : 0, marksPerQuestion: wholeMarks(item.marksPerQuestion) }
      : { lessonId: item.itemId, questionCount: Number(item.questionCount), conceptRules: {} });
  }

  const createMutation = useMutation({
    mutationFn: (status: "DRAFT" | "PUBLISHED") => createAdminAssessmentBlueprint({
      title: title.trim(), moduleId, levelId, totalQuestions: submittedTotalQuestions, durationSeconds: secondsFromMinutes(60), instructions, status,
      lessonDistribution: toDistributionPayload(distribution),
    }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-assessment-blueprints"] });
      setTitle("");
      setInstructions("Answer all questions carefully. Review your work before submitting.");
      if (isSectionWiseLevel) {
        if (sections.length) setDistribution(defaultSectionLayout());
      } else if (lessons.length) setDistribution(distributeEvenlyFromLessons(lessons, totalQuestions));
    },
  });
  const updateMutation = useMutation({
    mutationFn: () => {
      if (!editingBlueprint) throw new Error("No assessment selected for editing.");
      return updateAdminAssessmentBlueprint(editingBlueprint.id, {
        title: title.trim(),
        totalQuestions: submittedTotalQuestions,
        durationSeconds: secondsFromMinutes(60),
        instructions,
        lessonDistribution: toDistributionPayload(distribution),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-assessment-blueprints"] });
      setEditingBlueprint(null);
    },
  });

  const publishMutation = useMutation({ mutationFn: publishAdminAssessmentBlueprint, onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-assessment-blueprints"] }) });
  const listAvailabilityMutation = useMutation({
    mutationFn: ({ BlueprintId, VersionId, IsLive }: { BlueprintId: string; VersionId: string; IsLive: boolean }) =>
      IsLive ? makeAdminAssessmentVersionAvailable(BlueprintId, VersionId) : pauseAdminAssessmentVersion(BlueprintId, VersionId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-assessment-blueprints"] }),
  });
  const archiveMutation = useMutation({ mutationFn: archiveAdminAssessmentBlueprint, onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-assessment-blueprints"] }) });
  const deleteMutation = useMutation({
    mutationFn: deleteAdminAssessmentBlueprint,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-assessment-blueprints"] });
      setPendingDeleteBlueprint(null);
      if (selectedBlueprint && pendingDeleteBlueprint && selectedBlueprint.id === pendingDeleteBlueprint.id) setSelectedBlueprint(null);
    },
  });

  function beginEditBlueprint(item: AssessmentBlueprint) {
    if (item.status !== "DRAFT") return;
    setEditingBlueprint(item);
    ChangeBlueprintTab("CREATE");
    setTitle(item.title || "");
    setModuleId(item.moduleId || "");
    setLevelId(item.levelId || "");
    setTotalQuestions(Number(item.totalQuestions || 40));
    setDurationMinutes(60);
    setInstructions(item.instructions || "");
    if (item.distributionMode === "SECTION_WISE") {
      const rows = (item.sectionDistribution || []).map((section) => ({
        itemId: section.sectionKey,
        itemNumber: section.sectionNumber ?? 0,
        itemTitle: section.sectionTitle || section.sectionKey,
        questionCount: section.questionCount,
        isSection: true,
        marksPerQuestion: wholeMarks(section.marksPerQuestion ?? 1),
        included: section.included ?? section.questionCount > 0,
        methods: section.methods,
      }));
      setDistribution(rows);
      // Best-effort: if this level's section metadata is already cached
      // (admin previously selected it in the Create tab this session), derive
      // the Skill Stacker/Concept Drill count from the saved rows so the
      // field reflects reality instead of resetting to the default of 2. If
      // not cached, the editingBlueprint guard on the distribution effect
      // above still protects these saved rows from being overwritten either way.
      const cachedSections = sectionsQuery.data?.levelId === item.levelId ? sectionsQuery.data.sections : [];
      const weightedKeys = new Set(cachedSections.filter((section) => section.isWeighted).map((section) => section.sectionKey));
      void weightedKeys; // marks and counts now come straight from the saved rows
    } else {
      setDistribution((item.lessonDistribution || []).map((lesson) => ({
        itemId: lesson.lessonId,
        itemNumber: lesson.lessonNumber,
        itemTitle: lesson.lessonTitle,
        questionCount: lesson.questionCount,
        isSection: false,
        marksPerQuestion: 1,
        included: true,
      })));
    }
  }

  function cancelEditBlueprint() {
    setEditingBlueprint(null);
    setTitle("");
    setInstructions("Answer all questions carefully. Review your work before submitting.");
    if (isSectionWiseLevel) {
      if (sections.length) setDistribution(defaultSectionLayout());
    } else if (lessons.length) setDistribution(distributeEvenlyFromLessons(lessons, totalQuestions));
  }

  // A new paper starts exactly as before: every section in, today's marks,
  // 2 Skill Stacker / Concept Drill questions, the rest shared to make 100.
  function defaultSectionLayout() {
    return hasWeightedSections ? distributeWeighted100(sections, weightedQuestionCount) : distributeEvenlyFromSections(sections, 100);
  }

  function updateDistribution(itemId: string, value: number) {
    setDistribution((current) => current.map((item) => item.itemId === itemId ? { ...item, questionCount: Math.max(1, Math.floor(Number(value || 1))) } : item));
  }

  function updateSectionMarks(itemId: string, value: unknown) {
    setDistribution((current) => current.map((item) => item.itemId === itemId ? { ...item, marksPerQuestion: wholeMarks(value) } : item));
  }

  // Leave a section out of this paper, or bring it back (at least one
  // section always stays in).
  function toggleSectionIncluded(itemId: string) {
    setDistribution((current) => {
      const target = current.find((item) => item.itemId === itemId);
      if (!target) return current;
      if (target.included && current.filter((item) => item.included).length <= 1) return current;
      return current.map((item) => item.itemId === itemId
        ? (item.included ? { ...item, included: false, questionCount: 0 } : { ...item, included: true, questionCount: Math.max(1, item.questionCount) })
        : item);
    });
  }

  if (!ready) return null;

  if (selectedBlueprint) {
    return (
      <AppShell>
        <AssessmentDetailsWorkspace
          item={selectedBlueprint}
          onBack={() => setSelectedBlueprint(null)}
          onRefreshBlueprints={() => queryClient.invalidateQueries({ queryKey: ["admin-assessment-blueprints"] })}
        />
      </AppShell>
    );
  }

  return (
    <AppShell>
      <section className="math-hero math-admin-studio-hero">
        <div className="math-admin-studio-glow" />
        <div className="ad-hero-stack relative z-10">
          <div>
            <div className="math-block-header">
              <Sparkles size={14} /> Assessment Studio
            </div>
            <h1 className="math-title">Assessment Studio</h1>
            <p className="math-subtitle">Build, validate, publish, and manage level-wide assessments from one focused workspace.</p>
          </div>
          {/* the five settings as the admin tiles (2026-10, admin revamp):
              label over value, as on every admin page; the figures used to
              sit on the right with their labels on the left */}
          <div className="ad-hero-tiles ad-hero-tiles-5">
            <StudioMetric icon={<FilePenLine size={17} />} label="Assessments" value={blueprintsQuery.data?.total ?? 0} helper="Saved Structures" />
            <StudioMetric icon={<ShieldCheck size={17} />} label="Total Marks" value="100" helper="Fixed Convention" />
            <StudioMetric icon={<Target size={17} />} label="Benchmark" value="70%" helper="Minimum Pass Mark" />
            <StudioMetric icon={<Clock size={17} />} label="Duration" value="60 Mins" helper="Fixed Assessment Time" />
            <StudioMetric icon={<Layers3 size={17} />} label="Coverage" value="All Lessons" helper="Level-Wide Coverage" />
          </div>
        </div>
      </section>

      <section className="mt-5 rounded-[32px] border border-white/70 bg-white/88 p-4 shadow-lg dark:border-slate-800 dark:bg-slate-950/80 sm:p-5">
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className={`math-role-tab-button math-admin-tab-force rounded-2xl px-4 py-2 text-sm font-black transition ${activeTab === "CREATE" ? "is-active math-admin-tab-force-selected" : ""}`}
            aria-selected={activeTab === "CREATE"}
            data-active={activeTab === "CREATE" ? "true" : "false"}
            onClick={() => ChangeBlueprintTab("CREATE")}
          >
            Create Assessment
          </button>
          <button
            type="button"
            className={`math-role-tab-button math-admin-tab-force rounded-2xl px-4 py-2 text-sm font-black transition ${activeTab === "MANAGE" ? "is-active math-admin-tab-force-selected" : ""}`}
            aria-selected={activeTab === "MANAGE"}
            data-active={activeTab === "MANAGE" ? "true" : "false"}
            onClick={() => ChangeBlueprintTab("MANAGE")}
          >
            Manage Assessments
          </button>
        </div>
      </section>

      {activeTab === "CREATE" ? (
        <section className="mt-5 rounded-[36px] border border-white/70 bg-white/90 p-5 shadow-xl dark:border-slate-800 dark:bg-slate-950/80 sm:p-6">
          <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
            <div><p className="math-block-header"><PlayCircle size={14} />Create Assessment</p><h2 className="text-3xl font-black text-slate-950 dark:text-white">Build Assessment Structure</h2><p className="mt-2 max-w-3xl text-sm font-semibold text-slate-500">Complete the setup, review the distribution matrix, then save as draft or publish.</p></div>
            <div className={`rounded-[24px] border px-5 py-4 ${validDistribution ? "border-emerald-200 bg-emerald-50" : "border-amber-200 bg-amber-50"}`}><p className={`text-xs font-black uppercase tracking-[0.14em] ${validDistribution ? "text-emerald-700" : "text-amber-700"}`}>{validDistribution ? "Ready To Publish" : "Distribution Pending"}</p><p className={`mt-1 text-sm font-black ${validDistribution ? "text-emerald-800" : "text-amber-800"}`}>{isSectionWiseLevel ? `${distributionMarks ?? 0} / 100 marks` : `${distributionTotal} / ${totalQuestions} questions`}</p></div>
          </div>
          <div className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-5 xl:grid-cols-[minmax(320px,0.9fr)_minmax(0,1.4fr)]">
            <div className="rounded-[30px] border border-slate-200 bg-slate-50/70 p-5 dark:border-slate-800 dark:bg-slate-900/40">
              <p className="math-block-header"><Rocket size={14} />Step 1</p><h3 className="text-xl font-black text-slate-950 dark:text-white">Assessment Details</h3>
              <div className="mt-5 space-y-4">
                <Field label="Assessment Title"><input className="math-input" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Example: YLM Level 1 Assessment Set A" /></Field>
                <Field label="Module"><select className="math-select" value={moduleId} onChange={(event) => setModuleId(event.target.value)}><option value="">Select Module</option>{modules.map((module) => <option key={module.moduleId} value={module.moduleId}>{module.moduleCode} - {module.moduleName}</option>)}</select></Field>
                <Field label="Level"><select className="math-select" value={levelId} onChange={(event) => setLevelId(event.target.value)} disabled={!moduleId || levelsQuery.isLoading}><option value="">Select Level</option>{levels.map((level) => <option key={level.levelId} value={level.levelId}>{level.levelCode} - {level.levelName}</option>)}</select></Field>
                <div className="grid gap-3 sm:grid-cols-2 items-end">{isSectionWiseLevel ? <Field label="Total Questions"><input className="math-input bg-slate-50 text-slate-700" type="number" value={submittedTotalQuestions || 0} readOnly aria-readonly="true" title="Set by the questions in each section" /></Field> : <Field label="Total Questions"><input className="math-input" type="number" min={distributionSourceCount || 1} value={totalQuestions} onChange={(event) => setTotalQuestions(Math.max(1, Number(event.target.value || 1)))} /></Field>}<Field label="Duration Minutes"><input className="math-input bg-slate-50 text-slate-700" type="number" min={60} value={60} readOnly aria-readonly="true" /></Field></div>
                <Field label="Instructions"><textarea className="math-input min-h-[124px]" value={instructions} onChange={(event) => setInstructions(event.target.value)} placeholder="Instructions shown to students before assessment." /></Field>
              </div>
            </div>
            <div className="rounded-[30px] border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950">
              <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between"><div><p className="math-block-header"><Calculator size={14} />Step 2</p><h3 className="text-xl font-black text-slate-950 dark:text-white">Distribution Matrix</h3><p className="mt-1 text-sm font-semibold text-slate-500">{isSectionWiseLevel ? "One clean matrix for every section this level's mock exam uses." : "One clean matrix for every active lesson in the selected level."}</p></div><div className="flex flex-wrap gap-2"><button type="button" className="math-button-secondary px-3 py-2" disabled={!distributionSourceCount} onClick={() => setDistribution(isSectionWiseLevel ? autoBalanceSections(distribution) : distributeEvenlyFromLessons(lessons, totalQuestions))} title={isSectionWiseLevel ? "Fill the question counts so the paper totals 100 marks with the marks you set" : undefined}><Zap size={15} />Auto Balance</button><button type="button" className="math-button-secondary px-3 py-2" disabled={!distributionSourceCount} onClick={() => setDistribution((current) => current.map((item) => ({ ...item, questionCount: item.included ? 1 : 0 })))}><Minus size={15} />Clear</button></div></div>
              <div className="mt-5 grid gap-3 sm:grid-cols-4"><Info label="Module" value={selectedModule?.moduleCode || "—"} /><Info label="Level" value={selectedLevel?.levelCode || "—"} /><Info label={isSectionWiseLevel ? "Sections" : "Lessons"} value={distributionSourceCount || "—"} /><Info label="Marks Per Question" value={isSectionWiseLevel ? "Set Per Section" : selectedModule ? marksModeLabel(selectedModule.moduleCode) : marksPerQuestion(totalQuestions) || "—"} /></div>
              {isSectionWiseLevel ? <div className="mt-3 grid gap-3 sm:grid-cols-2"><Info label="Total Questions" value={submittedTotalQuestions || "—"} /><Info label="Total Marks" value={distributionMarks ?? "—"} /></div> : null}
              <div className={`mt-5 rounded-[24px] border p-4 ${validDistribution ? "border-emerald-200 bg-emerald-50" : "border-amber-200 bg-amber-50"}`}><div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between"><div><p className={`text-xs font-black uppercase tracking-[0.14em] ${validDistribution ? "text-emerald-700" : "text-amber-700"}`}>Validation</p><p className={`mt-1 text-sm font-black ${validDistribution ? "text-emerald-800" : "text-amber-800"}`}>{isSectionWiseLevel ? marksValidationCopy(distributionMarks) : differenceCopy(distributionDifference)}</p></div><div className={`rounded-2xl px-4 py-2 text-sm font-black ${validDistribution ? "bg-white text-emerald-700" : "bg-white text-amber-700"}`}>{isSectionWiseLevel ? `Marks: ${distributionMarks ?? 0} / 100` : <>Difference: {distributionDifference > 0 ? "+" : ""}{distributionDifference}</>}</div></div></div>
              <div className="mt-5 overflow-hidden rounded-[24px] border border-slate-200 dark:border-slate-800">{isSectionWiseLevel ? <div className="ad-matrix-head ad-matrix-marks grid grid-cols-[52px_minmax(0,1fr)_60px_84px_84px_52px_84px] gap-3 bg-slate-50 px-4 py-3 text-[10px] font-black uppercase tracking-[0.14em] text-slate-500 dark:bg-slate-900"><div>{itemNoun}</div><div>Topic</div><div>Include</div><div>Questions</div><div>Marks Each</div><div>Marks</div><div>Status</div></div> : <div className="ad-matrix-head grid grid-cols-[70px_1fr_130px_110px_120px] gap-3 bg-slate-50 px-4 py-3 text-[10px] font-black uppercase tracking-[0.14em] text-slate-500 dark:bg-slate-900"><div>{itemNoun}</div><div>Topic</div><div>Questions</div><div>Weight</div><div>Status</div></div>}<div className="max-h-[430px] overflow-y-auto bg-white dark:bg-slate-950">{lessonsQuery.isLoading || sectionsQuery.isLoading ? <LoadingState label={`Loading ${itemNoun.toLowerCase()}s...`} /> : null}{!levelId ? <div className="p-6 text-sm font-semibold text-slate-500">Select a module and level to load the distribution matrix.</div> : null}{levelId && !lessonsQuery.isLoading && !sectionsQuery.isLoading && !distributionSourceCount ? <div className="p-6 text-sm font-semibold text-slate-500">No active {itemNoun.toLowerCase()}s found for this level.</div> : null}{isSectionWiseLevel ? (() => { let shownNumber = 0; return distribution.map((item) => {
  const lastIncluded = item.included && includedSectionCount <= 1;
  const rowMarks = item.included ? item.questionCount * item.marksPerQuestion : 0;
  if (item.included) shownNumber += 1;
  const subtitle = !item.included ? "Left out of this paper" : omittedSections.length ? `Students see Section ${shownNumber}` : "In this paper";
  return <div key={item.itemId} className={`ad-matrix-row ad-matrix-marks grid grid-cols-[52px_minmax(0,1fr)_60px_84px_84px_52px_84px] gap-3 border-t border-slate-100 px-4 py-3 text-sm dark:border-slate-800 ${item.included ? "" : "opacity-70"}`}>
    <div className="flex items-center"><span className="math-admin-studio-chip rounded-2xl px-3 py-2 text-xs font-black">S{item.itemNumber}</span></div>
    <div className="min-w-0"><p className="flex min-w-0 flex-wrap items-center gap-2 font-black text-slate-950 dark:text-white" title={item.itemTitle}><span className="truncate">{SectionTitleWithoutMethod(item.itemTitle.replace(/^Section\s+\d+\s*[-:]\s*/i, "") || item.itemTitle, item.methods)}</span><SectionMethodTag methods={item.methods} /></p><p className="mt-1 text-xs font-semibold text-slate-500">{subtitle}</p></div>
    <div className="ad-matrix-include flex items-center"><button type="button" role="switch" aria-checked={item.included} aria-label={`Include ${item.itemTitle}`} disabled={lastIncluded} title={lastIncluded ? "At least one section must stay in the paper" : item.included ? "Leave this section out" : "Put this section back in"} onClick={() => toggleSectionIncluded(item.itemId)} className={`relative h-7 w-12 rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${item.included ? "bg-emerald-500" : "bg-slate-300 dark:bg-slate-700"}`}><span className={`absolute top-1 h-5 w-5 rounded-full bg-white shadow transition-all ${item.included ? "left-6" : "left-1"}`} /></button></div>
    <label className="flex min-w-0 flex-col gap-1"><span className="ad-matrix-cap hidden text-[10px] font-black uppercase tracking-[0.12em] text-slate-500">Questions</span><input className="math-input h-11" type="number" min={1} step={1} aria-label={`Questions in ${item.itemTitle}`} disabled={!item.included} value={item.included ? item.questionCount : 0} onChange={(event) => updateDistribution(item.itemId, Number(event.target.value))} /></label>
    <label className="flex min-w-0 flex-col gap-1"><span className="ad-matrix-cap hidden text-[10px] font-black uppercase tracking-[0.12em] text-slate-500">Marks Each</span><input className="ad-matrix-marks-each math-input h-11" type="number" min={1} max={100} step={1} inputMode="numeric" aria-label={`Marks for each question in ${item.itemTitle}`} disabled={!item.included} value={item.marksPerQuestion} onChange={(event) => updateSectionMarks(item.itemId, event.target.value)} /></label>
    <div className="ad-matrix-weight flex items-center font-black text-slate-700 dark:text-slate-200">{rowMarks}</div>
    <div className="flex items-center">{item.included ? <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-black text-emerald-700">Included</span> : <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-black text-amber-700">Left Out</span>}</div>
  </div>; }); })() : distribution.map((item) => { const weight = submittedTotalQuestions ? ((item.questionCount / submittedTotalQuestions) * 100).toFixed(1) : "0"; return <div key={item.itemId} className="ad-matrix-row grid grid-cols-[70px_1fr_130px_110px_120px] gap-3 border-t border-slate-100 px-4 py-3 text-sm dark:border-slate-800"><div className="flex items-center"><span className="math-admin-studio-chip rounded-2xl px-3 py-2 text-xs font-black">{item.isSection ? "S" : "L"}{item.itemNumber}</span></div><div className="min-w-0"><p className="truncate font-black text-slate-950 dark:text-white">{item.itemTitle}</p><p className="mt-1 text-xs font-semibold text-slate-500">Full-level coverage required</p></div><input className="math-input h-11" type="number" min={1} value={item.questionCount} onChange={(event) => updateDistribution(item.itemId, Number(event.target.value))} /><div className="ad-matrix-weight flex items-center font-black text-slate-700 dark:text-slate-200">{weight}%</div><div className="flex items-center"><span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-black text-emerald-700">Included</span></div></div>; })}</div></div>{omittedSections.length ? <div className="mt-3 rounded-[18px] border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200">{omittedSections.length === 1 ? "1 section is" : `${omittedSections.length} sections are`} left out of this paper ({omittedSections.map((item) => item.itemTitle).join(", ")}). Students only see the included sections, numbered 1, 2, 3 in order.</div> : null}
              {createMutation.error ? <div className="mt-4"><ErrorState message={apiErrorMessage(createMutation.error)} /></div> : null}
              <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:justify-end">{editingBlueprint ? <button type="button" className="math-button-secondary" onClick={cancelEditBlueprint} disabled={updateMutation.isPending}>Cancel Edit</button> : null}<button type="button" className="math-button-secondary" disabled={!canCreate || createMutation.isPending || updateMutation.isPending} title={!canCreate ? (isSectionWiseLevel ? marksValidationCopy(distributionMarks) : differenceCopy(distributionDifference)) : editingBlueprint ? "Save assessment changes" : "Save as draft"} onClick={() => editingBlueprint ? updateMutation.mutate() : createMutation.mutate("DRAFT")}><Save size={17} />{editingBlueprint ? "Save Changes" : "Save Draft"}</button>{!editingBlueprint ? <button type="button" className="math-button-primary" disabled={!canCreate || createMutation.isPending} title={!canCreate ? (isSectionWiseLevel ? marksValidationCopy(distributionMarks) : differenceCopy(distributionDifference)) : "Create and publish"} onClick={() => createMutation.mutate("PUBLISHED")}><Rocket size={17} />Create & Publish</button> : null}</div>
            </div>
          </div>
        </section>
      ) : null}

      {activeTab === "MANAGE" ? (
        <section className="mt-5 rounded-[36px] border border-white/70 bg-white/90 p-5 shadow-xl dark:border-slate-800 dark:bg-slate-950/80 sm:p-6">
          <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between"><div><p className="math-block-header"><ListChecks size={14} />Manage Assessments</p><h2 className="text-3xl font-black text-slate-950 dark:text-white">Assessment Library</h2><p className="mt-2 max-w-3xl text-sm font-semibold text-slate-500">Review draft, published, and archived assessment structures from one focused control panel.</p></div><div className="grid gap-3 sm:grid-cols-3"><MiniCount label="Draft" value={blueprints.filter((item) => item.status === "DRAFT").length} /><MiniCount label="Published" value={blueprints.filter((item) => item.status === "PUBLISHED").length} /><MiniCount label="Archived" value={blueprints.filter((item) => item.status === "ARCHIVED").length} /></div></div>
          <div className="mt-5 grid gap-3 lg:grid-cols-[1fr_220px_220px_190px]"><div className="relative"><Search className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18} /><input className="math-input pl-11" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search Manage Assessments" /></div><select className="math-select" value={manageModuleFilter} onChange={(event) => setManageModuleFilter(event.target.value)} title="Filter by module" aria-label="Filter by module"><option value="" disabled>Choose Module</option><option value="ALL">All Modules</option>{manageModuleOptions.map(([ModuleKey, ModuleLabel]) => <option key={ModuleKey} value={ModuleKey}>{ModuleLabel}</option>)}</select><select className="math-select" value={manageLevelFilter} onChange={(event) => setManageLevelFilter(event.target.value)} title="Filter by level" aria-label="Filter by level"><option value="" disabled>Choose Level</option><option value="ALL">All Levels</option>{manageLevelOptions.map(([LevelKey, LevelLabel]) => <option key={LevelKey} value={LevelKey}>{LevelLabel}</option>)}</select><select className="math-select" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as BlueprintStatusFilter)}><option value="" disabled>Choose Status</option><option value="ALL">All Statuses</option><option value="DRAFT">Draft</option><option value="PUBLISHED">Published</option><option value="ARCHIVED">Archived</option></select></div>
          <div className="mt-6">{blueprintsQuery.isLoading ? <LoadingState label="Loading assessments..." /> : null}{blueprintsQuery.error ? <ErrorState message={apiErrorMessage(blueprintsQuery.error)} /> : null}{!blueprintsQuery.isLoading && !blueprintsQuery.error && !filteredBlueprints.length ? <EmptyState message="Create your first 100-mark level assessment." /> : null}<div className="grid gap-5 xl:grid-cols-2">{filteredBlueprints.map((item) => <AssessmentCard key={item.id} item={item} onView={() => setSelectedBlueprint(item)} onEdit={() => beginEditBlueprint(item)} onPublish={() => publishMutation.mutate(item.id)} onToggleLive={(IsLive) => item.latestPublishedVersionId ? listAvailabilityMutation.mutate({ BlueprintId: item.id, VersionId: item.latestPublishedVersionId, IsLive }) : undefined} onArchive={() => archiveMutation.mutate(item.id)} onDelete={() => setPendingDeleteBlueprint(item)} busy={publishMutation.isPending || listAvailabilityMutation.isPending || archiveMutation.isPending || deleteMutation.isPending} />)}</div></div>
        </section>
      ) : null}
      {pendingDeleteBlueprint ? (
        <DeleteAssessmentDialog
          item={pendingDeleteBlueprint}
          busy={deleteMutation.isPending}
          error={deleteMutation.error ? apiErrorMessage(deleteMutation.error) : null}
          onCancel={() => setPendingDeleteBlueprint(null)}
          onConfirm={() => deleteMutation.mutate(pendingDeleteBlueprint.id)}
        />
      ) : null}
    </AppShell>
  );
}

function IconAction({ label, tooltip, children, onClick, disabled, danger }: { label: string; tooltip: string; children: ReactNode; onClick?: () => void; disabled?: boolean; danger?: boolean }) {
  return (
    <button
      type="button"
      className={danger
        ? "inline-flex h-10 w-10 items-center justify-center rounded-2xl border border-red-200 bg-red-50 text-sm font-black text-red-700 shadow-sm transition hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300"
        : "math-role-action-button h-10 w-10 px-0 text-sm"
      }
      onClick={onClick}
      disabled={disabled}
      title={`${label} — ${tooltip}`}
      aria-label={`${label}. ${tooltip}`}
    >
      {children}
    </button>
  );
}

function AssessmentCard({ item, onView, onEdit, onPublish, onToggleLive, onArchive, onDelete, busy }: { item: AssessmentBlueprint; onView: () => void; onEdit: () => void; onPublish: () => void; onToggleLive: (IsLive: boolean) => void; onArchive: () => void; onDelete: () => void; busy: boolean }) {
  const HasPublishedVersion = Boolean(item.latestPublishedVersionId);
  const IsLive = Boolean(item.latestPublishedVersionIsLive);
  return (
    <article className="group relative overflow-hidden rounded-[32px] border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-2xl dark:border-slate-800 dark:bg-slate-950">
      <div className="pointer-events-none absolute -right-16 -top-16 h-36 w-36 rounded-full math-admin-studio-card-glow blur-3xl transition" />
      <div className="relative z-10">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs font-black uppercase tracking-wide ${statusTone(item.status)}`}>{statusIcon(item.status)}{item.status}</span>
              {item.status === "PUBLISHED" ? <span className={`rounded-full px-3 py-1 text-xs font-black ${IsLive ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>{IsLive ? "LIVE" : "PAUSED"}</span> : null}
              <span className="math-admin-studio-chip rounded-full px-3 py-1 text-xs font-black">{item.moduleCode} · {item.levelCode}</span>
            </div>
            <h3 className="mt-3 text-xl font-black text-slate-950 dark:text-white">{item.title}</h3>
            <p className="mt-2 text-sm font-semibold text-slate-500">{item.levelName}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2 lg:justify-end">
            <button type="button" className="math-role-action-button px-4 py-2 text-sm" onClick={onView} title="View Assessment" aria-label="View Assessment"><Eye size={15} />View</button>
            <div className="flex items-center gap-1.5 rounded-[22px] border border-slate-200 bg-slate-50 p-1.5 shadow-sm dark:border-slate-800 dark:bg-slate-900/70">
              {item.status === "DRAFT" ? <IconAction label="Edit Draft" tooltip="Edit this draft assessment." onClick={onEdit} disabled={busy}><FilePenLine size={16} /></IconAction> : <IconAction label="Edit Locked" tooltip={item.status === "PUBLISHED" ? "Published assessments are locked. Create a revised draft to edit." : "Archived assessments cannot be edited."} disabled><FilePenLine size={16} /></IconAction>}
              {item.status === "DRAFT" ? <IconAction label="Publish" tooltip="Publish a locked generated assessment version." onClick={onPublish} disabled={busy}><Rocket size={16} /></IconAction> : null}
              {item.status === "PUBLISHED" && HasPublishedVersion ? (
                IsLive ? <IconAction label="Pause Assignment" tooltip="Hide this assessment from teacher assignment." onClick={() => onToggleLive(false)} disabled={busy}><PauseCircle size={17} /></IconAction> : <IconAction label="Make Live" tooltip="Allow teachers to assign this assessment." onClick={() => onToggleLive(true)} disabled={busy}><PlayCircle size={17} /></IconAction>
              ) : null}
              {item.status !== "ARCHIVED" ? <IconAction label="Archive" tooltip="Move this assessment out of active use." onClick={onArchive} disabled={busy}><Archive size={16} /></IconAction> : null}
              <IconAction label="Delete" tooltip="Delete this assessment when dependency rules allow." onClick={onDelete} disabled={busy} danger><Trash2 size={16} /></IconAction>
            </div>
          </div>
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-4"><Info label="Questions" value={item.totalQuestions} /><Info label="Marks" value={item.totalMarks} /><Info label="Marks/Question" value={blueprintMarksSummary(item).label} /><Info label="Duration" value="60 Mins" /></div>
        <div className="mt-5 rounded-[24px] bg-slate-50 p-4 dark:bg-slate-900">
          <div className="flex items-center justify-between gap-3"><p className="math-block-header"><BookOpenCheck size={14} />Distribution Preview</p><p className="text-xs font-black text-slate-500">{blueprintDistributionEntries(item).length} {item.distributionMode === "SECTION_WISE" ? "sections" : "lessons"}</p></div>
          <div className="mt-3 flex flex-wrap gap-2">{blueprintDistributionEntries(item).slice(0, 10).map((entry) => <span key={entry.key} className="rounded-full bg-white px-3 py-1 text-xs font-black text-slate-700 shadow-sm dark:bg-slate-950 dark:text-slate-200">{entry.label}: {entry.questionCount}</span>)}{blueprintDistributionEntries(item).length > 10 ? <span className="math-admin-studio-chip rounded-full px-3 py-1 text-xs font-black">+{blueprintDistributionEntries(item).length - 10} more</span> : null}</div>
        </div>
      </div>
    </article>
  );
}

// The printed paper (2026-12-09): the published paper as a PDF for a class
// that sits it on paper. Question Paper or Answer Key, in colour (the usual
// choice) or black and white. Only a published paper can be printed, so the
// paper in the classroom is exactly the paper online students get.
function PaperDownloadMenu({ item }: { item: AssessmentBlueprint }) {
  const [Open, SetOpen] = useState(false);
  const [Busy, SetBusy] = useState<string | null>(null);
  const [Problem, SetProblem] = useState<string | null>(null);
  const MenuRef = useRef<HTMLDivElement | null>(null);
  const ButtonRef = useRef<HTMLButtonElement | null>(null);
  // Pinned to the screen under the button, so the header card (which clips
  // its own glow) can never cut the menu off.
  const [Spot, SetSpot] = useState<{ Top: number; Right: number } | null>(null);

  function Toggle() {
    if (Open) {
      SetOpen(false);
      return;
    }
    const Box = ButtonRef.current?.getBoundingClientRect();
    if (Box) SetSpot({ Top: Box.bottom + 8, Right: Math.max(16, window.innerWidth - Box.right) });
    SetOpen(true);
  }

  useEffect(() => {
    if (!Open) return;
    function HandleClick(Event: MouseEvent) {
      if (MenuRef.current && !MenuRef.current.contains(Event.target as Node)) SetOpen(false);
    }
    function HandleKey(Event: KeyboardEvent) {
      if (Event.key === "Escape") SetOpen(false);
    }
    function Close() {
      SetOpen(false);
    }
    document.addEventListener("mousedown", HandleClick);
    document.addEventListener("keydown", HandleKey);
    window.addEventListener("resize", Close);
    window.addEventListener("scroll", Close, true);
    return () => {
      document.removeEventListener("mousedown", HandleClick);
      document.removeEventListener("keydown", HandleKey);
      window.removeEventListener("resize", Close);
      window.removeEventListener("scroll", Close, true);
    };
  }, [Open]);

  async function DownloadPaper(Copy: "paper" | "answers", Colour: boolean) {
    const Key = `${Copy}-${Colour ? "colour" : "bw"}`;
    SetBusy(Key);
    SetProblem(null);
    try {
      const Blob = await downloadAssessmentPaper(item.id, Copy, Colour);
      const Kind = Copy === "answers" ? "Answer Key" : "Question Paper";
      saveBlob(Blob, `${item.title} - ${Kind}${Colour ? "" : " (Black and White)"}.pdf`);
      SetOpen(false);
    } catch (Error) {
      SetProblem(apiErrorMessage(Error));
    } finally {
      SetBusy(null);
    }
  }

  const Rows: Array<{ Copy: "paper" | "answers"; Label: string; Helper: string }> = [
    { Copy: "paper", Label: "Question Paper", Helper: "For students, with the Marks & Progress Report at the end" },
    { Copy: "answers", Label: "Answer Key", Helper: "Teacher copy, every answer checked before printing" },
  ];

  return (
    <div ref={MenuRef} className="relative">
      <button ref={ButtonRef} type="button" className="math-role-action-button min-h-9 px-4 py-2 text-[13px]" aria-haspopup="menu" aria-expanded={Open} onClick={Toggle}>
        <Download size={15} />Download PDF
      </button>
      {Open ? (
        <div role="menu" style={Spot ? { top: Spot.Top, right: Spot.Right } : undefined} className="fixed z-50 w-[min(22rem,calc(100vw-2rem))] rounded-[22px] border border-slate-200 bg-white p-3 shadow-[0_18px_48px_rgba(15,23,42,0.18)] dark:border-slate-700 dark:bg-slate-950">
          <p className="px-1 pb-2 text-xs font-bold text-slate-600 dark:text-slate-300">The published paper, ready to print.</p>
          <div className="space-y-2">
            {Rows.map((Row) => (
              <div key={Row.Copy} className="rounded-2xl border border-slate-100 bg-slate-50/80 p-3 dark:border-slate-800 dark:bg-slate-900/70">
                <p className="text-sm font-black text-slate-950 dark:text-white">{Row.Label}</p>
                <p className="mt-0.5 text-xs font-semibold text-slate-600 dark:text-slate-300">{Row.Helper}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" role="menuitem" className="math-button-primary min-h-8 px-3 py-1.5 text-xs font-black" disabled={Busy !== null} onClick={() => DownloadPaper(Row.Copy, true)}>
                    {Busy === `${Row.Copy}-colour` ? <Loader2 size={13} className="animate-spin" /> : <FileText size={13} />}Colour
                  </button>
                  <button type="button" role="menuitem" className="math-role-action-button min-h-8 px-3 py-1.5 text-xs" disabled={Busy !== null} onClick={() => DownloadPaper(Row.Copy, false)}>
                    {Busy === `${Row.Copy}-bw` ? <Loader2 size={13} className="animate-spin" /> : <FileText size={13} />}Black &amp; White
                  </button>
                </div>
              </div>
            ))}
          </div>
          {Problem ? <p className="mt-2 rounded-xl bg-rose-50 px-3 py-2 text-xs font-bold text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">{Problem}</p> : null}
        </div>
      ) : null}
    </div>
  );
}

function AssessmentDetailsWorkspace({ item, onBack, onRefreshBlueprints }: { item: AssessmentBlueprint; onBack: () => void; onRefreshBlueprints: () => void }) {
  const queryClient = useQueryClient();
  const PreviewStateKey = CreatePersistedUiStateKey("admin", "assessment-studio", "blueprint-preview", item.id || item.title);
  const [showAnswers, setShowAnswers] = usePersistentUiState(CreatePersistedUiStateKey(PreviewStateKey, "show-answers"), true);
  const [ActiveDetailTab, SetActiveDetailTab] = usePersistentUiState<"OVERVIEW" | "PREVIEW" | "COVERAGE">(CreatePersistedUiStateKey(PreviewStateKey, "active-detail-tab"), "OVERVIEW");

  const generatedQuery = useQuery({
    queryKey: ["admin-generated-assessment", item.id, showAnswers],
    queryFn: () => getAdminGeneratedAssessment(item.id, showAnswers),
  });
  const generatedAssessment = generatedQuery.data?.assessment ?? null;
  const generateMutation = useMutation({
    mutationFn: () => generateAdminAssessmentPreview(item.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-generated-assessment", item.id] });
      onRefreshBlueprints();
    },
  });
  const publishMutation = useMutation({
    mutationFn: () => publishAdminAssessmentBlueprint(item.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-generated-assessment", item.id] });
      onRefreshBlueprints();
    },
  });
  const availabilityMutation = useMutation({
    mutationFn: ({ VersionId, IsAvailable }: { VersionId: string; IsAvailable: boolean }) =>
      IsAvailable ? makeAdminAssessmentVersionAvailable(item.id, VersionId) : pauseAdminAssessmentVersion(item.id, VersionId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-generated-assessment", item.id] });
      onRefreshBlueprints();
    },
  });

  const DetailTabs: Array<{ Key: "OVERVIEW" | "PREVIEW" | "COVERAGE"; Label: string }> = [
    { Key: "OVERVIEW", Label: "Overview" },
    { Key: "PREVIEW", Label: "Question Preview" },
    { Key: "COVERAGE", Label: "Coverage Check" },
  ];

  return (
    <div className="space-y-3">
      <section className="math-admin-studio-detail-hero relative overflow-hidden rounded-[28px] border p-3 shadow-[0_16px_42px_rgba(15,23,42,0.07)] sm:p-4">
        <div className="flex flex-col gap-3 xl:flex-row xl:items-start xl:justify-between">
          <div className="min-w-0">
            <button type="button" onClick={onBack} className="math-role-action-button h-9 px-3 text-xs">
              <ArrowLeft size={14} /> Back To Assessment Studio
            </button>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] font-black uppercase tracking-wide ${statusTone(item.status)}`}>{statusIcon(item.status)}{item.status}</span>
              <span className="math-admin-studio-chip rounded-full px-2.5 py-0.5 text-[10px] font-black">{item.moduleCode} · {item.levelCode}</span>
              {generatedAssessment?.status === "PUBLISHED" ? <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-black ${generatedAssessment.isActive ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800"}`}>{generatedAssessment.isActive ? "LIVE" : "PAUSED"}</span> : null}
            </div>
            <p className="math-block-header mt-2"><FileText size={14} />Assessment Details</p>
            <h1 className="mt-0.5 max-w-4xl truncate text-2xl font-black tracking-tight text-slate-950 dark:text-white sm:text-3xl">{item.title}</h1>
            <p className="mt-1 max-w-3xl text-sm font-bold leading-5 text-slate-700 dark:text-slate-200">Full-level assessment generated from the selected lesson distribution and concept rules.</p>
          </div>
          <div className="flex flex-wrap gap-2 xl:justify-end">
            <button type="button" className="math-role-action-button min-h-9 px-4 py-2 text-[13px]" onClick={() => setShowAnswers((current) => !current)}>
              <Eye size={15} />{showAnswers ? "Hide Answers" : "Show Answers"}
            </button>
            {generatedAssessment?.status === "PUBLISHED" ? <PaperDownloadMenu item={item} /> : null}
            {item.status !== "ARCHIVED" ? (
              <button type="button" className="math-role-action-button min-h-9 px-4 py-2 text-[13px]" onClick={() => generateMutation.mutate()} disabled={generateMutation.isPending || publishMutation.isPending}>
                <RefreshCw size={15} />Generate Preview
              </button>
            ) : null}
            {item.status === "DRAFT" ? (
              <button type="button" className="math-button-primary min-h-9 px-4 py-2 text-[13px] font-black" onClick={() => publishMutation.mutate()} disabled={publishMutation.isPending || generateMutation.isPending}>
                <Rocket size={15} />Publish Locked Version
              </button>
            ) : null}
          </div>
        </div>
      </section>

      <section className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
        <DetailMetric icon={<Target size={16} />} label="Questions" value={item.totalQuestions} helper="Assessment Length" />
        <DetailMetric icon={<ShieldCheck size={16} />} label="Total Marks" value={item.totalMarks} helper="Fixed Total" />
        <DetailMetric icon={<Calculator size={16} />} label="Marks/Question" value={blueprintMarksSummary(item).label} helper={blueprintMarksSummary(item).helper} />
        <DetailMetric icon={<Clock size={16} />} label="Duration" value="60 Mins" helper="Fixed Assessment Time" />
        <DetailMetric icon={<Gauge size={16} />} label="Generated" value={generatedAssessment?.questionCount ?? 0} helper="Preview Set" />
      </section>

      {(generateMutation.error || publishMutation.error || availabilityMutation.error) ? <ErrorState message={apiErrorMessage(generateMutation.error || publishMutation.error || availabilityMutation.error)} /> : null}

      <section className="rounded-[24px] border border-white/70 bg-white/90 p-2.5 shadow-md dark:border-slate-800 dark:bg-slate-950/80">
        <div className="flex flex-wrap gap-2">
          {DetailTabs.map((Tab) => (
            <button
              key={Tab.Key}
              type="button"
              className={`math-role-tab-button math-admin-tab-force ${ActiveDetailTab === Tab.Key ? "is-active math-admin-tab-force-selected" : ""}`}
              onClick={() => SetActiveDetailTab(Tab.Key)}
            >
              {Tab.Label}
            </button>
          ))}
        </div>
      </section>

      {ActiveDetailTab === "OVERVIEW" ? <AssessmentOverviewTab item={item} /> : null}
      {ActiveDetailTab === "PREVIEW" ? (
        <QuestionPreviewTab
          item={item}
          assessment={generatedAssessment}
          showAnswers={showAnswers}
          isLoading={generatedQuery.isLoading}
          error={generatedQuery.error}
        />
      ) : null}
      {ActiveDetailTab === "COVERAGE" ? (
        <CoverageCheckTab
          assessment={generatedAssessment}
          showAnswers={showAnswers}
          isLoading={generatedQuery.isLoading}
          error={generatedQuery.error}
        />
      ) : null}
    </div>
  );
}

function AssessmentOverviewTab({ item }: { item: AssessmentBlueprint }) {
  const isSectionWise = item.distributionMode === "SECTION_WISE";
  const entries = blueprintDistributionEntries(item);
  return (
    <section className="rounded-[32px] border border-white/70 bg-white/90 p-4 shadow-xl dark:border-slate-800 dark:bg-slate-950/80 sm:p-5">
      <div className="grid gap-4 xl:grid-cols-[0.78fr_1.22fr]">
        <div className="rounded-[26px] border border-slate-200 p-5 dark:border-slate-800">
          <p className="math-block-header"><InfoIcon size={14} />Instructions</p>
          <h3 className="mt-2 text-xl font-black text-slate-950 dark:text-white">Student Instructions</h3>
          <p className="mt-3 text-sm font-semibold leading-6 text-slate-600 dark:text-slate-300">{item.instructions || "Answer all questions carefully before submitting."}</p>
          <div className="mt-4 rounded-[22px] bg-slate-50 p-4 text-sm font-bold leading-6 text-slate-700 dark:bg-slate-900/50 dark:text-slate-200">
            {isSectionWise ? "Questions are generated from the section-wise distribution, mirroring this level's mock sections." : "Questions are generated from the lesson-wise distribution and the concept rules mapped to this level."}
          </div>
        </div>

        <div className="overflow-hidden rounded-[26px] border border-slate-200 dark:border-slate-800">
          <div className="flex items-center justify-between gap-3 bg-slate-50 px-5 py-3 dark:bg-slate-900">
            <div>
              <p className="math-block-header"><Calculator size={14} />Distribution Matrix</p>
              <h3 className="text-xl font-black text-slate-950 dark:text-white">{isSectionWise ? "Section-Wise Questions" : "Lesson-Wise Questions"}</h3>
            </div>
            <span className="rounded-full math-admin-studio-chip px-3 py-1 text-xs font-black">{entries.length} {isSectionWise ? "Sections" : "Lessons"}</span>
          </div>
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {entries.map((entry) => (
              <div key={entry.key} className="grid gap-3 px-5 py-3 sm:grid-cols-[72px_1fr_120px_120px] sm:items-center">
                <span className="rounded-2xl math-admin-studio-chip px-3 py-2 text-center text-xs font-black">{entry.label}</span>
                <p className="flex min-w-0 flex-wrap items-center gap-2 font-black text-slate-950 dark:text-white"><span className="truncate">{entry.title}</span><SectionMethodTag methods={entry.methods} /></p>
                <p className="text-sm font-black text-slate-700 dark:text-slate-200">{entry.included ? `${entry.questionCount} Questions` : "Left Out"}</p>
                <p className="text-sm font-black text-slate-500">{isSectionWise && entry.marksPerQuestion != null ? (entry.included ? `${entry.marksPerQuestion} ${entry.marksPerQuestion === 1 ? "Mark" : "Marks"} Each` : "-") : `${item.totalQuestions ? ((entry.questionCount / item.totalQuestions) * 100).toFixed(1) : "0"}%`}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function QuestionPreviewTab({ item, assessment, showAnswers, isLoading, error }: { item: AssessmentBlueprint; assessment: AssessmentGeneratedVersion | null; showAnswers: boolean; isLoading: boolean; error: unknown }) {
  return (
    <section className="rounded-[32px] border border-white/70 bg-white/90 p-4 shadow-xl dark:border-slate-800 dark:bg-slate-950/80 sm:p-5">
      <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
        <div>
          <p className="math-block-header"><Eye size={14} />Question Preview</p>
          <h2 className="text-2xl font-black text-slate-950 dark:text-white">Generated Question Paper</h2>
          <p className="mt-1 max-w-3xl text-sm font-semibold text-slate-500">Review the generated questions in the same vertical format students use during assessment.</p>
        </div>
      </div>

      <div className="mt-4">
        {isLoading ? <LoadingState label="Loading generated assessment..." /> : null}
        {error ? <ErrorState message={apiErrorMessage(error)} /> : null}
        {!isLoading && !error && !assessment ? (
          <EmptyState message="Generate Preview to create the assessment question set." />
        ) : null}
        {assessment ? <GeneratedQuestionPreview item={item} assessment={assessment} showAnswers={showAnswers} /> : null}
      </div>
    </section>
  );
}

function GeneratedQuestionPreview({ item, assessment, showAnswers }: { item: AssessmentBlueprint; assessment: AssessmentGeneratedVersion; showAnswers: boolean }) {
  const Questions = useMemo(
    () => [...assessment.questions].sort((A, B) => A.questionNumber - B.questionNumber),
    [assessment.questions]
  );
  const [CurrentIndex, SetCurrentIndex] = useState(0);

  useEffect(() => {
    SetCurrentIndex(0);
  }, [assessment.id]);

  const CurrentQuestion = Questions[CurrentIndex];
  const CurrentQuestionSectionKey = CurrentQuestion ? (CurrentQuestion.metadata?.assessmentSectionKey as string | undefined) : undefined;
  const CurrentLessonGroup = CurrentQuestion
    ? assessment.lessonGroups.find((Group) => (CurrentQuestionSectionKey ? Group.sectionKey === CurrentQuestionSectionKey : Group.lessonId === CurrentQuestion.lessonId))
    : null;
  const IsSectionGroup = CurrentLessonGroup?.groupKind === "SECTION";

  if (!Questions.length || !CurrentQuestion) {
    return <EmptyState message="Generate Preview to create the assessment question set." />;
  }

  return (
    <div className="mt-4 space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Info label="Status" value={assessment.status} />
        <Info label="Questions" value={`${assessment.questionCount}/${assessment.totalQuestions}`} />
        <Info label="Generated By" value={assessment.generatedByName || "Admin"} />
        <Info label="Mode" value="Assessment" />
      </div>

      <div className="math-card overflow-hidden p-4 sm:p-5">
        <div className="flex flex-col gap-3 border-b border-slate-100 pb-4 dark:border-slate-700/60 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="math-block-header"><Search size={14} />Assessment Preview</p>
            <h2 className="mt-1 text-xl font-black text-slate-950 dark:text-white">
              Question {CurrentQuestion.questionNumber} of {Questions.length}
            </h2>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {/* 2026-07-24: matches the competition mock preview's exact chip
                  pattern (mock-studio/[mockId]/page.tsx) -- section-number
                  chip + section-title chip only, admin role-palette styled
                  (math-admin-studio-chip). No concept-tag or difficulty chip;
                  those were never part of the mock convention this is meant
                  to mirror. */}
              <span className="rounded-full math-admin-studio-chip px-3 py-1 text-xs font-black">
                {IsSectionGroup ? `Section ${CurrentLessonGroup?.sectionNumber ?? "-"}` : `Lesson ${CurrentQuestion.lessonNumber ?? CurrentLessonGroup?.lessonNumber ?? "-"}`}
              </span>
              {/* 2026-07-25: this used to only apply math-admin-studio-chip to
                  the section-name chip for MM, leaving every other module
                  (IM etc.) with a plain gray chip next to the blue
                  section-number chip -- an inconsistency Shailesh flagged
                  directly. Both chips are the same kind of badge and should
                  always match, so this is no longer module-conditional. */}
              <span className="rounded-full math-admin-studio-chip px-3 py-1 text-xs font-black">
                {(IsSectionGroup ? CurrentLessonGroup?.sectionTitle : CurrentQuestion.lessonTitle) || CurrentLessonGroup?.lessonTitle || item.levelName}
              </span>
            </div>
          </div>

          {showAnswers ? (
            <div className="inline-flex w-fit items-center gap-2 rounded-full bg-emerald-50 px-4 py-2 text-sm font-black text-emerald-700">
              <CheckCircle2 size={16} /> Answer: {CurrentQuestion.correctAnswer}
            </div>
          ) : (
            <div className="inline-flex w-fit items-center gap-2 rounded-full bg-slate-100 px-4 py-2 text-sm font-black text-slate-600 dark:bg-slate-800 dark:text-slate-200">
              <Eye size={16} /> Answer Hidden
            </div>
          )}
        </div>

        {(() => {
          const CurrentDisplayType = (CurrentQuestion as any).displayType ?? (CurrentQuestion as any).display_type;
          // 2026-07-25 fix: BODMAS/expression and financial-table questions need
          // the full-width single-column treatment the competition mock preview
          // already gives them (mock-studio/[mockId]/page.tsx's
          // needsWideQuestionLayout) -- this page always used the narrow 360px
          // question column regardless of question type, which is what forced
          // long BODMAS expressions to wrap/shrink instead of sitting on one
          // line the way they do in mocks. Matching the same displayType check
          // here keeps both surfaces visually identical, as they're meant to be.
          const NeedsWideLayout = CurrentDisplayType === "EXPRESSION_WORKSHEET" || CurrentDisplayType === "FINANCIAL_TABLE";
          return (
            <div className={`mt-5 grid gap-5 ${NeedsWideLayout ? "xl:grid-cols-1" : "xl:grid-cols-[minmax(0,360px)_1fr] xl:items-center"}`}>
              <div className={`${NeedsWideLayout ? "w-full" : ""} rounded-[26px] bg-slate-50/90 p-4 dark:bg-slate-900/70 sm:p-5`}>
                <MathQuestionDisplay operands={CurrentQuestion.operands} operators={CurrentQuestion.operators} displayType={CurrentDisplayType} questionText={(CurrentQuestion as any).questionText ?? (CurrentQuestion as any).question_text} />
              </div>

          <div className="grid gap-3 sm:grid-cols-2">
            {CurrentQuestion.options.map((Option) => {
              const IsCorrect = Boolean(showAnswers && Option.isCorrect);
              return (
                <div
                  key={Option.id}
                  className={`flex min-h-[58px] items-center gap-3 rounded-[20px] border px-4 py-3 text-left transition duration-200 ${
                    IsCorrect
                      ? "border-emerald-300 bg-emerald-50 text-emerald-900 shadow-lg shadow-emerald-100/70 dark:border-emerald-500/50 dark:bg-emerald-950/30 dark:text-emerald-100 dark:shadow-none"
                      : "border-slate-200 bg-white/90 text-slate-800 dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-100"
                  }`}
                >
                  <span
                    className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-2xl font-black ${
                      IsCorrect ? "bg-emerald-600 text-white" : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200"
                    }`}
                  >
                    {Option.label}
                  </span>
                  <span className="text-base font-semibold">{Option.value}</span>
                </div>
              );
            })}
          </div>
            </div>
          );
        })()}

        {showAnswers && CurrentQuestion.explanation ? (
          <div className="mt-4 rounded-[22px] bg-emerald-50 p-4 text-sm font-semibold leading-6 text-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-200">
            {CurrentQuestion.explanation}
          </div>
        ) : null}
      </div>

      <div className="math-card p-4">
        <QuestionNavigator
          totalQuestions={Questions.length}
          currentQuestionNumber={CurrentQuestion.questionNumber}
          answeredQuestionNumbers={[]}
          onSelectQuestion={(QuestionNumber) => {
            const TargetIndex = Questions.findIndex((Question) => Question.questionNumber === QuestionNumber);
            if (TargetIndex >= 0) SetCurrentIndex(TargetIndex);
          }}
        />

        <div className="mt-4 flex flex-wrap justify-between gap-3">
          <button
            className="math-role-action-button px-4 py-2 text-xs"
            disabled={CurrentIndex === 0}
            onClick={() => SetCurrentIndex((Value) => Math.max(0, Value - 1))}
          >
            Previous
          </button>

          <button
            className="math-role-action-button px-4 py-2 text-xs"
            disabled={CurrentIndex >= Questions.length - 1}
            onClick={() => SetCurrentIndex((Value) => Math.min(Questions.length - 1, Value + 1))}
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}

function CoverageCheckTab({ assessment, showAnswers, isLoading, error }: { assessment: AssessmentGeneratedVersion | null; showAnswers: boolean; isLoading: boolean; error: unknown }) {
  return (
    <section className="rounded-[32px] border border-white/70 bg-white/90 p-4 shadow-xl dark:border-slate-800 dark:bg-slate-950/80 sm:p-5">
      <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
        <div>
          <p className="math-block-header"><BadgeCheck size={14} />Coverage Check</p>
          <h2 className="text-2xl font-black text-slate-950 dark:text-white">Lesson And Concept Coverage</h2>
          <p className="mt-1 max-w-3xl text-sm font-semibold text-slate-500">Verify lesson coverage, concept coverage, and generated question allocation before publishing.</p>
        </div>
        <span className="w-fit rounded-full math-admin-studio-chip px-3 py-1 text-xs font-black">Admin Metadata</span>
      </div>

      <div className="mt-4">
        {isLoading ? <LoadingState label="Loading coverage check..." /> : null}
        {error ? <ErrorState message={apiErrorMessage(error)} /> : null}
        {!isLoading && !error && !assessment ? <EmptyState message="Generate Preview to review lesson and concept coverage." /> : null}
        {assessment ? <AssessmentCoverageCheck assessment={assessment} showAnswers={showAnswers} /> : null}
      </div>
    </section>
  );
}

function AssessmentCoverageCheck({ assessment, showAnswers }: { assessment: AssessmentGeneratedVersion; showAnswers: boolean }) {
  return (
    <div className="max-h-[70vh] space-y-4 overflow-y-auto pr-1">
      {assessment.lessonGroups.map((Group) => (
        <div key={Group.groupKind === "SECTION" ? `section-${Group.sectionKey}` : `lesson-${Group.lessonId}`} className="overflow-hidden rounded-[26px] border border-slate-200 dark:border-slate-800">
          <div className="flex flex-col gap-2 bg-slate-50 px-5 py-4 dark:bg-slate-900 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="math-block-header"><Hash size={14} />{Group.groupKind === "SECTION" ? `Section ${Group.sectionNumber}` : `Lesson ${Group.lessonNumber}`}</p>
              <h3 className="flex flex-wrap items-center gap-2 text-lg font-black text-slate-950 dark:text-white">
                {Group.groupKind === "SECTION" ? SectionTitleWithoutMethod(Group.sectionTitle, Group.sectionMethods) : Group.lessonTitle}
                {Group.groupKind === "SECTION" ? <SectionMethodTag methods={Group.sectionMethods} /> : null}
              </h3>
            </div>
            <span className="rounded-full math-admin-studio-chip px-3 py-1 text-xs font-black">{Group.questionCount} Questions</span>
          </div>
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {Group.questions.map((Question) => (
              <div key={Question.id} className="grid gap-3 px-5 py-3 text-sm lg:grid-cols-[80px_1fr_180px_120px] lg:items-center">
                <span className="rounded-full bg-slate-100 px-3 py-1 text-center text-xs font-black text-slate-700 dark:bg-slate-800 dark:text-slate-200">Q{Question.questionNumber}</span>
                <p className="font-black text-slate-950 dark:text-white">{(Question as any).questionText || Question.operands.join(" ")}</p>
                <p className="text-xs font-black uppercase tracking-[0.12em] math-role-text">{Question.conceptTag || "Concept Rule"}</p>
                {showAnswers ? <p className="text-xs font-black text-emerald-700">Answer: {Question.correctAnswer}</p> : <p className="text-xs font-black text-slate-400">Answer Hidden</p>}
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function DeleteAssessmentDialog({ item, busy, error, onCancel, onConfirm }: { item: AssessmentBlueprint; busy: boolean; error: string | null; onCancel: () => void; onConfirm: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-[32px] border border-red-100 bg-white p-6 shadow-2xl dark:border-red-900/60 dark:bg-slate-950">
        <div className="flex items-start gap-4">
          <div className="rounded-2xl bg-red-50 p-3 text-red-600 dark:bg-red-950/40 dark:text-red-300"><AlertTriangle size={22} /></div>
          <div>
            <p className="math-block-header text-red-600 dark:text-red-300"><Trash2 size={14} />Delete Assessment</p>
            <h3 className="mt-2 text-2xl font-black text-slate-950 dark:text-white">Delete this assessment?</h3>
            <p className="mt-2 text-sm font-semibold leading-6 text-slate-600 dark:text-slate-300">This will permanently remove <span className="font-black text-slate-950 dark:text-white">{item.title}</span> from Assessment Studio. This action cannot be undone.</p>
          </div>
        </div>
        {error ? <div className="mt-4 rounded-2xl border border-red-200 bg-red-50 p-3 text-sm font-bold text-red-700 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300">{error}</div> : null}
        <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:justify-end">
          <button type="button" className="math-button-secondary" onClick={onCancel} disabled={busy}>Cancel</button>
          <button type="button" className="inline-flex items-center justify-center gap-2 rounded-2xl border border-red-600 bg-red-600 px-5 py-3 text-sm font-black text-white shadow-lg transition hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-60" onClick={onConfirm} disabled={busy}><Trash2 size={17} />Delete Assessment</button>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) { return <label className="block"><span className="mb-2 block text-xs font-black uppercase tracking-[0.14em] text-slate-500">{label}</span>{children}</label>; }
function DetailMetric({ icon, label, value, helper }: { icon: React.ReactNode; label: string; value: string | number; helper: string }) {
  return (
    <div className="group relative overflow-hidden rounded-[22px] border border-white/70 bg-white/88 p-3 shadow-md transition hover:-translate-y-0.5 hover:shadow-xl dark:border-blue-300/20 dark:bg-slate-950/55 dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_18px_40px_rgba(2,6,23,0.28)]">
      <div className="pointer-events-none absolute -right-10 -top-10 h-24 w-24 rounded-full math-admin-studio-card-glow blur-2xl transition" />
      <div className="relative z-10 flex items-start justify-between gap-3">
        <div className="math-icon-shell inline-flex h-9 w-9 items-center justify-center rounded-2xl border shadow-sm">
          {icon}
        </div>
        <p className="text-xl font-black text-slate-950 dark:text-white">{value}</p>
      </div>
      <p className="relative z-10 mt-2 text-[10px] font-black uppercase tracking-[0.14em] text-slate-500">{label}</p>
      <p className="relative z-10 mt-0.5 text-xs font-semibold text-slate-500">{helper}</p>
    </div>
  );
}
function StudioMetric({ icon, label, value, helper }: { icon: React.ReactNode; label: string; value: string | number; helper: string }) {
  return (
    <div className="math-teacher-light-metric-card relative overflow-hidden rounded-[22px] border p-5">
      <div className="math-teacher-icon-chip relative z-10">{icon}</div>
      <p className="relative z-10">{label}</p>
      <p className="relative z-10">{value}</p>
      <p className="relative z-10">{helper}</p>
    </div>
  );
}
function HeroStat({ label, value }: { label: string; value: string | number }) { return <div className="rounded-[22px] bg-slate-50 p-4 dark:bg-slate-900"><p className="text-[10px] font-black uppercase tracking-[0.14em] text-slate-500">{label}</p><p className="mt-2 text-2xl font-black text-slate-950 dark:text-white">{value}</p></div>; }
function CommandStat({ icon, label, value, helper }: { icon: React.ReactNode; label: string; value: string | number; helper: string }) { return <div className="rounded-[28px] border border-white/70 bg-white/85 p-5 shadow-lg dark:border-slate-800 dark:bg-slate-950/80"><div className="math-role-text">{icon}</div><p className="mt-3 text-xs font-black uppercase tracking-[0.14em] text-slate-500">{label}</p><p className="mt-2 text-2xl font-black text-slate-950 dark:text-white">{value}</p><p className="mt-1 text-xs font-semibold text-slate-500">{helper}</p></div>; }
function MiniCount({ label, value }: { label: string; value: string | number }) { return <div className="min-w-[120px] rounded-2xl bg-slate-50 p-4 text-center dark:bg-slate-900"><p className="text-[10px] font-black uppercase tracking-[0.14em] text-slate-500">{label}</p><p className="mt-1 text-xl font-black text-slate-950 dark:text-white">{value}</p></div>; }
function Info({ label, value }: { label: string; value: string | number }) { return <div className="rounded-2xl bg-slate-50 p-4 dark:bg-slate-900"><p className="text-[10px] font-black uppercase tracking-[0.14em] text-slate-500">{label}</p><p className="mt-2 text-lg font-black text-slate-950 dark:text-white">{value}</p></div>; }
