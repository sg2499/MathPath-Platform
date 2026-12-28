"use client";

import { AppShell } from "@/components/common/AppShell";
import { StatePill, type ChainTone } from "@/components/common/DetailWorkspaceViews";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { EarlierLevelChip, ModuleHeading, groupByModuleAndLevel, levelCodesOf, plural, sheetName, waitingText } from "@/components/reattempts/Reattempts";
import { opensOnLabel } from "@/components/student/AssignmentCard";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { useTeacherReattempts } from "@/hooks/useReattempts";
import { useUrlParamState } from "@/hooks/useUrlTabState";
import { apiErrorMessage } from "@/lib/api";
import type { ReattemptAssessment, ReattemptRow } from "@/lib/api/reattempts";
import { CheckCircle2, ChevronRight, FilePenLine, Hourglass, Lock, RotateCcw, Search, ShieldCheck, TriangleAlert, UsersRound } from "lucide-react";
import Link from "next/link";
import { Suspense, useMemo, type ReactNode } from "react";

// 2026-12-28: every pending re-attempt of this teacher's students, by module
// and level. Only sheets the student can do now are in the main list (the
// figure on the dashboard); the ones waiting for someone else sit below it.
export default function TeacherReattemptsPage() {
  return (
    <Suspense fallback={null}>
      <TeacherReattemptsContent />
    </Suspense>
  );
}

function reviewHref(Row: ReattemptRow) {
  const Params = new URLSearchParams();
  if (Row.moduleCode) Params.set("moduleCode", Row.moduleCode);
  if (Row.levelCode) Params.set("levelCode", Row.levelCode);
  Params.set("dpsId", Row.dpsId);
  if (Row.assignmentId) Params.set("assignmentId", Row.assignmentId);
  return `/teacher/assignment-tracker/student/${encodeURIComponent(Row.studentCode)}?${Params.toString()}`;
}

// The student with the most to do first, then the one waiting longest.
function byStudent(Rows: ReattemptRow[]) {
  const Groups: Array<{ id: string; name: string; code: string; rows: ReattemptRow[] }> = [];
  Rows.forEach((Row) => {
    const Last = Groups[Groups.length - 1];
    if (Last && Last.id === Row.studentId) Last.rows.push(Row);
    else Groups.push({ id: Row.studentId, name: Row.studentName, code: Row.studentCode, rows: [Row] });
  });
  const Oldest = (Items: ReattemptRow[]) => Math.max(...Items.map((Row) => Row.daysWaiting));
  return Groups.sort((A, B) => B.rows.length - A.rows.length || Oldest(B.rows) - Oldest(A.rows) || A.name.localeCompare(B.name));
}

function TeacherReattemptsContent() {
  const Ready = useProtectedPage(["TEACHER"]);
  const Query = useTeacherReattempts(Boolean(Ready));
  const [ModuleValue, SetModule] = useUrlParamState("module", "");
  const [LevelValue, SetLevel] = useUrlParamState("level", "");
  const [WaitValue, SetWait] = useUrlParamState("waiting", "");
  const [SearchValue, SetSearch] = useUrlParamState("q", "");

  const Data = Query.data;
  const AllNow = useMemo(() => (Data?.rows ?? []).filter((Row) => Row.group === "DO_NOW"), [Data]);
  const Modules = useMemo(() => groupByModuleAndLevel(AllNow), [AllNow]);
  // A filter left in the address for something no longer pending is ignored.
  const Module = Modules.some((Item) => Item.moduleCode === ModuleValue) ? ModuleValue : "";
  const Levels = useMemo(() => levelCodesOf(AllNow.filter((Row) => !Module || Row.moduleCode === Module)), [AllNow, Module]);
  const Level = Levels.includes(LevelValue) ? LevelValue : "";
  const Needle = SearchValue.trim().toLowerCase();
  const Week = WaitValue === "week";

  if (!Ready) return null;

  const Matches = (Row: { moduleCode: string | null; levelCode: string | null; studentName: string; studentCode: string }) =>
    (!Module || Row.moduleCode === Module) &&
    (!Level || Row.levelCode === Level) &&
    (!Needle || `${Row.studentName} ${Row.studentCode}`.toLowerCase().includes(Needle));
  const Shown = AllNow.filter((Row) => Matches(Row) && (!Week || Row.daysWaiting > 7));
  const Rest = (Data?.rows ?? []).filter((Row) => Row.group !== "DO_NOW" && Matches(Row));
  const Later = Rest.filter((Row) => Row.group === "OPENS_LATER");
  const Waiting = Rest.filter((Row) => Row.group === "WAITING_ADMIN");
  const NoSheet = Rest.filter((Row) => Row.group === "NEEDS_TEACHER");
  const Assessments = (Data?.assessments ?? []).filter(Matches);
  const Filtered = Boolean(Module || Level || Needle || Week);
  const Totals = Data?.summary;
  const Clear = () => { SetModule(""); SetLevel(""); SetWait(""); SetSearch(""); };

  return (
    <AppShell>
      <main className="ra-page w-full space-y-5">
        <section className="math-hero">
          <div className="te-hero-stack relative z-10">
            <div>
              <p className="math-block-header"><RotateCcw size={14} />Practice</p>
              <h1 className="math-title">Re-Attempts</h1>
              <p className="math-subtitle">Every sheet your students still have to try again, by module and level.</p>
            </div>
            <div className="te-hero-tiles">
              <Metric Label="Pending Now" Value={Totals?.doNow} Icon={<RotateCcw size={18} />} />
              <Metric Label="Students" Value={Totals?.students} Icon={<UsersRound size={18} />} />
              <Metric Label="Over A Week" Value={Totals?.overAWeek} Icon={<Hourglass size={18} />} />
              <Metric Label="Awaiting Approval" Value={Totals?.waitingAdmin} Icon={<ShieldCheck size={18} />} />
            </div>
          </div>
        </section>

        {Query.isLoading ? <LoadingState label="Loading re-attempts..." /> : null}
        {Query.error && !Data ? <ErrorState message={apiErrorMessage(Query.error)} /> : null}

        {Data ? (
          <>
            {Data.rows.length || Data.assessments.length ? (
              <section className="math-card ra-filters" aria-label="Filters">
                {Modules.length > 1 ? (
                  <div className="ra-modules" role="group" aria-label="Module">
                    <ModuleButton On={!Module} Label="All Modules" Count={AllNow.length} onClick={() => { SetModule(""); SetLevel(""); }} />
                    {Modules.map((Item) => (
                      <ModuleButton key={Item.moduleCode} On={Module === Item.moduleCode} Label={Item.moduleCode} Count={Item.count} onClick={() => { SetModule(Item.moduleCode); SetLevel(""); }} />
                    ))}
                  </div>
                ) : null}
                <div className="ra-fields">
                  <div className="relative">
                    <Search className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18} aria-hidden="true" />
                    <input className="math-input pl-11" value={SearchValue} onChange={(Event) => SetSearch(Event.target.value)} placeholder="Search by name or student ID" aria-label="Search students" />
                  </div>
                  <select className="math-select" value={Level} onChange={(Event) => SetLevel(Event.target.value)} aria-label="Level">
                    <option value="">All Levels</option>
                    {Levels.map((Code) => <option key={Code} value={Code}>{Code}</option>)}
                  </select>
                  <select className="math-select" value={Week ? "week" : ""} onChange={(Event) => SetWait(Event.target.value)} aria-label="How long it has been waiting">
                    <option value="">Any Wait</option>
                    <option value="week">Over A Week</option>
                  </select>
                </div>
              </section>
            ) : null}

            {!Shown.length ? (
              <section className="ra-done">
                <span className="ra-done-mark" aria-hidden="true"><CheckCircle2 size={24} /></span>
                <div className="min-w-0">
                  <h2 className="ra-done-title">{Filtered && AllNow.length ? "No Match" : "No Re-Attempts Pending"}</h2>
                  <p className="ra-done-text">{Filtered && AllNow.length ? "No pending re-attempt matches these filters." : "None of your students has a sheet to try again right now."}</p>
                </div>
                {Filtered && AllNow.length ? <button type="button" className="ra-done-link" onClick={Clear}>Clear Filters</button> : null}
              </section>
            ) : null}

            {groupByModuleAndLevel(Shown).map((Group) => (
              <section key={Group.moduleCode} className="ra-module" aria-label={`${Group.moduleName} re-attempts`}>
                <ModuleHeading Module={Group} />
                {Group.levels.map((Item) => {
                  const Students = byStudent(Item.rows);
                  return (
                    <div key={Item.levelCode} className="ra-level ra-table">
                      <div className="ra-level-head">
                        <h3 className="ra-level-title">{Item.levelCode}</h3>
                        <span className="ra-level-count">{plural(Item.rows.length, "sheet", "sheets")} · {plural(Students.length, "student", "students")}</span>
                      </div>
                      <div className="ra-cols" aria-hidden="true">
                        <span>Student</span>
                        <span className="ra-line ra-line-head"><span>Sheet</span><span>Status</span><span>Last Score</span><span>Tries Used</span><span>Waiting</span><span /></span>
                      </div>
                      {Students.map((Student) => (
                        <div key={Student.id} className="ra-student">
                          <div className="ra-who">
                            <span className="ra-who-name">{Student.name}</span>
                            <span className="ra-who-code">{Student.code}</span>
                            {Student.rows[0].earlierLevel ? <EarlierLevelChip /> : null}
                          </div>
                          <ul className="ra-lines">
                            {Student.rows.map((Row) => <SheetLine key={Row.key} Row={Row} />)}
                          </ul>
                        </div>
                      ))}
                    </div>
                  );
                })}
              </section>
            ))}

            {Assessments.length ? (
              <Quiet Icon={<FilePenLine size={18} />} Title="Assessments" Text="Below the benchmark, with the next assessment still to be given.">
                {Assessments.map((Row) => <AssessmentLine key={Row.assessmentAssignmentId} Row={Row} />)}
              </Quiet>
            ) : null}
            {NoSheet.length ? (
              <Quiet Icon={<TriangleAlert size={18} />} Title="No Sheet Open" Text="These students have nothing they can open. Please ask the admin to check them.">
                {NoSheet.map((Row) => <QuietLine key={Row.key} Row={Row} Note={`${waitingText(Row.daysWaiting)}`} />)}
              </Quiet>
            ) : null}
            {Later.length ? (
              <Quiet Icon={<Lock size={18} />} Title="Opening Soon" Text="Scheduled for a later day.">
                {Later.map((Row) => <QuietLine key={Row.key} Row={Row} Note={opensOnLabel(Row.opensAt)} />)}
              </Quiet>
            ) : null}
            {Waiting.length ? (
              <Quiet Icon={<Hourglass size={18} />} Title="Waiting For Admin Approval" Text="All tries are used. The student can go on once the admin opens the next sheet.">
                {Waiting.map((Row) => <QuietLine key={Row.key} Row={Row} Note={Row.daysWaiting < 1 ? "Since today" : `Waiting ${waitingText(Row.daysWaiting)}`} />)}
              </Quiet>
            ) : null}
          </>
        ) : null}
      </main>
    </AppShell>
  );
}

function Metric({ Label, Value, Icon }: { Label: string; Value: number | undefined; Icon: ReactNode }) {
  return (
    <div className="math-teacher-light-metric-card relative overflow-hidden rounded-[22px] border p-4">
      <div className="math-teacher-icon-chip relative z-10">{Icon}</div>
      <p className="relative z-10">{Label}</p>
      <p className="relative z-10">{Value ?? "—"}</p>
    </div>
  );
}

function ModuleButton({ On, Label, Count, onClick }: { On: boolean; Label: string; Count: number; onClick: () => void }) {
  return (
    <button type="button" className="ra-module-btn" aria-pressed={On} onClick={onClick}>
      {Label}
      <span className="ra-module-btn-count">{Count}</span>
    </button>
  );
}

function SheetLine({ Row }: { Row: ReattemptRow }) {
  const Chain = Row.dpsChain;
  return (
    <li className="ra-line">
      <span className="ra-cell-sheet" title={Row.lessonTitle || undefined}>{sheetName(Row)}</span>
      <span className="ra-cell-state"><StatePill tone={(Chain.tone || "purple") as ChainTone}>{Chain.step ? Chain.label : Row.inProgress ? "Re-Attempt In Progress" : "Re-Attempt Open"}</StatePill></span>
      <span className="ra-cell" data-label="Last Score"><span className="sr-only">Last Score </span>{Row.lastAccuracy === null ? "—" : `${Row.lastAccuracy}%`}</span>
      <span className="ra-cell" data-label="Tries Used"><span className="sr-only">Tries Used </span>{Chain.triesUsed} of {Chain.triesAllowed}</span>
      <span className="ra-cell" data-label="Waiting" data-old={Row.daysWaiting > 7 ? "true" : undefined}><span className="sr-only">Waiting </span>{waitingText(Row.daysWaiting)}</span>
      <Link href={reviewHref(Row)} className="ra-review" aria-label={`Review ${Row.studentName}, ${Row.levelCode} ${sheetName(Row)}`}>
        Review<ChevronRight size={15} aria-hidden="true" />
      </Link>
    </li>
  );
}

function Quiet({ Icon, Title, Text, children }: { Icon: ReactNode; Title: string; Text: string; children: ReactNode }) {
  return (
    <section className="ra-quiet">
      <div className="ra-quiet-head">
        <span className="ra-quiet-icon" aria-hidden="true">{Icon}</span>
        <div className="min-w-0">
          <h2 className="ra-quiet-title">{Title}</h2>
          <p className="ra-quiet-text">{Text}</p>
        </div>
      </div>
      <ul className="ra-quiet-list">{children}</ul>
    </section>
  );
}

function QuietLine({ Row, Note }: { Row: ReattemptRow; Note: string }) {
  return (
    <li className="ra-quiet-row">
      <span className="ra-quiet-name">{Row.studentName}<span className="ra-who-code">{Row.studentCode}</span></span>
      <span className="ra-quiet-sheet">{Row.levelCode} · {sheetName(Row)}</span>
      <span className="ra-quiet-note">{Note}</span>
    </li>
  );
}

function AssessmentLine({ Row }: { Row: ReattemptAssessment }) {
  return (
    <li className="ra-quiet-row">
      <span className="ra-quiet-name">{Row.studentName}<span className="ra-who-code">{Row.studentCode}</span></span>
      <span className="ra-quiet-sheet">{Row.levelCode} · Assessment</span>
      {Row.group === "ASSIGN_IT" ? (
        <Link href="/teacher/assign-assessment" className="ra-review ra-quiet-note" aria-label={`Assign the re-attempt to ${Row.studentName}`}>Assign It<ChevronRight size={15} aria-hidden="true" /></Link>
      ) : (
        <span className="ra-quiet-note">{Row.group === "WAITING_ADMIN" ? "Waiting for admin approval" : "Not approved by the admin"}</span>
      )}
    </li>
  );
}
