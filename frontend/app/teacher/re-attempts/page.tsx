"use client";

import { AppShell } from "@/components/common/AppShell";
import { StatePill, type ChainTone } from "@/components/common/DetailWorkspaceViews";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { EarlierLevelChip, LevelBlock, ModuleHeading, groupByModuleAndLevel, levelCodesOf, plural, sheetName, useOpenLevels, waitingText } from "@/components/reattempts/Reattempts";
import { opensOnLabel } from "@/components/student/AssignmentCard";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { useTeacherReattempts } from "@/hooks/useReattempts";
import { useUrlParamState, useUrlTabState } from "@/hooks/useUrlTabState";
import { apiErrorMessage } from "@/lib/api";
import type { ReattemptAssessment, ReattemptRow } from "@/lib/api/reattempts";
import { CheckCircle2, ChevronRight, Hourglass, Lock, RotateCcw, Search, ShieldCheck, TriangleAlert, UsersRound } from "lucide-react";
import Link from "next/link";
import { Suspense, useMemo, type ReactNode } from "react";

// 2026-12-28: every pending re-attempt of this teacher's students. Three tabs
// (Shailesh: one page was too cluttered): the sheets students can do now, by
// module and level (the figure on the dashboard); assessments; and the sheets
// waiting for the admin.
const TABS = ["sheets", "assessments", "admin-approval"] as const;
type Tab = (typeof TABS)[number];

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
  const Groups = new Map<string, { id: string; name: string; code: string; rows: ReattemptRow[] }>();
  Rows.forEach((Row) => {
    const Known = Groups.get(Row.studentId);
    if (Known) Known.rows.push(Row);
    else Groups.set(Row.studentId, { id: Row.studentId, name: Row.studentName, code: Row.studentCode, rows: [Row] });
  });
  const Oldest = (Items: ReattemptRow[]) => Math.max(...Items.map((Row) => Row.daysWaiting));
  return [...Groups.values()].sort((A, B) => B.rows.length - A.rows.length || Oldest(B.rows) - Oldest(A.rows) || A.name.localeCompare(B.name));
}

function TeacherReattemptsContent() {
  const Ready = useProtectedPage(["TEACHER"]);
  const Query = useTeacherReattempts(Boolean(Ready));
  const [ActiveTab, SetTab] = useUrlTabState<Tab>("tab", TABS, "sheets");
  const [ModuleValue, SetModule] = useUrlParamState("module", "");
  const [LevelValue, SetLevel] = useUrlParamState("level", "");
  const [WaitValue, SetWait] = useUrlParamState("waiting", "");
  const [SearchValue, SetSearch] = useUrlParamState("q", "");

  const Data = Query.data;
  const AllNow = useMemo(() => (Data?.rows ?? []).filter((Row) => Row.group === "DO_NOW"), [Data]);
  const AllLater = (Data?.rows ?? []).filter((Row) => Row.group === "OPENS_LATER");
  const AllWaiting = (Data?.rows ?? []).filter((Row) => Row.group === "WAITING_ADMIN");
  const AllNoSheet = (Data?.rows ?? []).filter((Row) => Row.group === "NEEDS_TEACHER");
  const AllAssessments = Data?.assessments ?? [];
  const Modules = useMemo(() => groupByModuleAndLevel(AllNow), [AllNow]);

  // Each tab filters its own rows. A filter left in the address for something
  // no longer there is ignored.
  const OnSheets = ActiveTab === "sheets";
  const Module = OnSheets && Modules.some((Item) => Item.moduleCode === ModuleValue) ? ModuleValue : "";
  const TabRows: Array<{ moduleCode: string | null; levelCode: string | null }> = OnSheets
    ? AllNow.filter((Row) => !Module || Row.moduleCode === Module)
    : ActiveTab === "assessments" ? AllAssessments : [...AllWaiting, ...AllNoSheet];
  const Levels = levelCodesOf(TabRows);
  const Level = Levels.includes(LevelValue) ? LevelValue : "";
  const Needle = SearchValue.trim().toLowerCase();
  const Week = OnSheets && WaitValue === "week";
  const Filtered = Boolean(Module || Level || Needle || Week);

  const Matches = (Row: { moduleCode: string | null; levelCode: string | null; studentName: string; studentCode: string }) =>
    (!Module || Row.moduleCode === Module) &&
    (!Level || Row.levelCode === Level) &&
    (!Needle || `${Row.studentName} ${Row.studentCode}`.toLowerCase().includes(Needle));
  const Shown = groupByModuleAndLevel(AllNow.filter((Row) => Matches(Row) && (!Week || Row.daysWaiting > 7)));
  const Later = AllLater.filter(Matches);
  const Waiting = AllWaiting.filter(Matches);
  const NoSheet = AllNoSheet.filter(Matches);
  const Assessments = AllAssessments.filter(Matches);
  const LevelsShown = Shown.reduce((Sum, Item) => Sum + Item.levels.length, 0);
  const Blocks = useOpenLevels(Boolean(Needle || Level) || LevelsShown === 1, `${Module}|${Level}|${Needle}|${Week}`);

  if (!Ready) return null;

  const Totals = Data?.summary;
  const Clear = () => { SetModule(""); SetLevel(""); SetWait(""); SetSearch(""); };
  const Nothing = (Title: string, Text: string, All: number) => {
    const NoMatch = Filtered && All > 0;
    return (
      <section className="ra-done">
        <span className="ra-done-mark" aria-hidden="true"><CheckCircle2 size={24} /></span>
        <div className="min-w-0">
          <h2 className="ra-done-title">{NoMatch ? "No Match" : Title}</h2>
          <p className="ra-done-text">{NoMatch ? "Nothing here matches these filters." : Text}</p>
        </div>
        {NoMatch ? <button type="button" className="ra-done-link" onClick={Clear}>Clear Filters</button> : null}
      </section>
    );
  };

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
            <section className="math-card ra-filters" aria-label="Tabs and filters">
              <div role="tablist" aria-label="Re-attempt views" className="ra-tabs">
                <TabButton Id="sheets" Active={ActiveTab} Count={AllNow.length} onPick={SetTab}>Practice Sheets</TabButton>
                <TabButton Id="assessments" Active={ActiveTab} Count={AllAssessments.length} onPick={SetTab}>Assessments</TabButton>
                <TabButton Id="admin-approval" Active={ActiveTab} Count={AllWaiting.length + AllNoSheet.length} onPick={SetTab}>Admin Approval</TabButton>
              </div>
              {OnSheets && Modules.length > 1 ? (
                <div className="ra-modules" role="group" aria-label="Module">
                  <ModuleButton On={!Module} Label="All Modules" Count={AllNow.length} onClick={() => { SetModule(""); SetLevel(""); }} />
                  {Modules.map((Item) => (
                    <ModuleButton key={Item.moduleCode} On={Module === Item.moduleCode} Label={Item.moduleCode} Count={Item.count} onClick={() => { SetModule(Item.moduleCode); SetLevel(""); }} />
                  ))}
                </div>
              ) : null}
              {/* a handful of rows needs no search */}
              {TabRows.length > 6 || Filtered ? (
                <div className="ra-fields" data-two={OnSheets ? undefined : "true"}>
                  <div className="relative">
                    <Search className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18} aria-hidden="true" />
                    <input className="math-input pl-11" value={SearchValue} onChange={(Event) => SetSearch(Event.target.value)} placeholder="Search by name or student ID" aria-label="Search students" />
                  </div>
                  <select className="math-select" value={Level} onChange={(Event) => SetLevel(Event.target.value)} aria-label="Level">
                    <option value="">All Levels</option>
                    {Levels.map((Code) => <option key={Code} value={Code}>{Code}</option>)}
                  </select>
                  {OnSheets ? (
                    <select className="math-select" value={Week ? "week" : ""} onChange={(Event) => SetWait(Event.target.value)} aria-label="How long it has been waiting">
                      <option value="">Any Wait</option>
                      <option value="week">Over A Week</option>
                    </select>
                  ) : null}
                </div>
              ) : null}
            </section>

            {OnSheets ? (
              <div role="tabpanel" id="ra-panel-sheets" aria-labelledby="ra-tab-sheets" className="space-y-5">
                {!Shown.length ? Nothing("No Re-Attempts Pending", "None of your students has a sheet to try again right now.", AllNow.length) : null}
                {Shown.map((Group) => (
                  <section key={Group.moduleCode} className="ra-module" aria-label={`${Group.moduleName} re-attempts`}>
                    <ModuleHeading Module={Group} />
                    {Group.levels.map((Item) => {
                      const Students = new Set(Item.rows.map((Row) => Row.studentId)).size;
                      const Old = Item.rows.filter((Row) => Row.daysWaiting > 7).length;
                      return (
                        <LevelBlock
                          key={Item.levelCode}
                          Code={Item.levelCode}
                          Facts={`${plural(Item.rows.length, "sheet", "sheets")} · ${plural(Students, "student", "students")}`}
                          Chips={Old ? <span className="ra-count">{Old} Over A Week</span> : null}
                          Open={Blocks.isOpen(Item.levelCode)}
                          onToggle={() => Blocks.toggle(Item.levelCode)}
                        >
                          <StudentTable Rows={Item.rows} />
                        </LevelBlock>
                      );
                    })}
                  </section>
                ))}
                {Later.length ? (
                  <Panel Icon={<Lock size={18} />} Title="Opening Soon" Text="Scheduled for a later day.">
                    <ul className="ra-quiet-list">{Later.map((Row) => <QuietLine key={Row.key} Row={Row} Note={opensOnLabel(Row.opensAt)} />)}</ul>
                  </Panel>
                ) : null}
              </div>
            ) : null}

            {ActiveTab === "assessments" ? (
              <div role="tabpanel" id="ra-panel-assessments" aria-labelledby="ra-tab-assessments" className="space-y-5">
                {Assessments.length ? (
                  <Panel Title="Assessment Re-Attempts" Text="Below the benchmark, with the next assessment still to be given.">
                    <div className="ra-cols ra-assess" aria-hidden="true"><span>Student</span><span>Assessment</span><span>Status</span><span /></div>
                    <ul>{Assessments.map((Row) => <AssessmentLine key={Row.assessmentAssignmentId} Row={Row} />)}</ul>
                  </Panel>
                ) : Nothing("No Assessments Pending", "No student is waiting to take an assessment again.", AllAssessments.length)}
              </div>
            ) : null}

            {ActiveTab === "admin-approval" ? (
              <div role="tabpanel" id="ra-panel-admin-approval" aria-labelledby="ra-tab-admin-approval" className="space-y-5">
                {Waiting.length ? (
                  <Panel Title="Waiting For Admin Approval" Text="All tries are used. The student can go on once the admin opens the next sheet.">
                    <StudentTable Rows={Waiting} ShowLevel />
                  </Panel>
                ) : null}
                {NoSheet.length ? (
                  <Panel Icon={<TriangleAlert size={18} />} Title="No Sheet Open" Text="These students have nothing they can open. Please ask the admin to check them.">
                    <StudentTable Rows={NoSheet} ShowLevel />
                  </Panel>
                ) : null}
                {!Waiting.length && !NoSheet.length ? Nothing("Nothing Waiting For The Admin", "No sheet needs the admin's approval right now.", AllWaiting.length + AllNoSheet.length) : null}
              </div>
            ) : null}
          </>
        ) : null}
      </main>
    </AppShell>
  );
}

function TabButton({ Id, Active, Count, onPick, children }: { Id: Tab; Active: Tab; Count: number; onPick: (Next: Tab) => void; children: ReactNode }) {
  const On = Active === Id;
  return (
    <button
      type="button"
      role="tab"
      id={`ra-tab-${Id}`}
      aria-selected={On}
      aria-controls={On ? `ra-panel-${Id}` : undefined}
      data-active={On ? "true" : "false"}
      onClick={() => onPick(Id)}
      className={`math-role-tab-button math-teacher-tab-force ra-tab rounded-2xl px-4 py-2.5 text-sm font-black transition ${On ? "is-active math-teacher-tab-force-selected" : ""}`}
    >
      {children}
      <span className="ra-module-btn-count">{Count}</span>
    </button>
  );
}

/** One student per block, their sheets as rows. */
function StudentTable({ Rows, ShowLevel = false }: { Rows: ReattemptRow[]; ShowLevel?: boolean }) {
  return (
    <div className="ra-table" data-level={ShowLevel ? "true" : undefined}>
      <div className="ra-cols" aria-hidden="true">
        <span>Student</span>
        <span className="ra-line ra-line-head"><span>Sheet</span><span>Status</span><span>Last Score</span><span>Tries Used</span><span>Waiting</span><span /></span>
      </div>
      {byStudent(Rows).map((Student) => (
        <div key={Student.id} className="ra-student">
          <div className="ra-who">
            <span className="ra-who-name">{Student.name}</span>
            <span className="ra-who-code">{Student.code}</span>
            {Student.rows.some((Row) => Row.earlierLevel) ? <EarlierLevelChip /> : null}
          </div>
          <ul className="ra-lines">
            {Student.rows.map((Row) => <SheetLine key={Row.key} Row={Row} ShowLevel={ShowLevel} />)}
          </ul>
        </div>
      ))}
    </div>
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

function SheetLine({ Row, ShowLevel }: { Row: ReattemptRow; ShowLevel: boolean }) {
  const Chain = Row.dpsChain;
  return (
    <li className="ra-line">
      <span className="ra-cell-sheet" title={Row.lessonTitle || undefined}>{ShowLevel && Row.levelCode ? `${Row.levelCode} · ` : ""}{sheetName(Row)}</span>
      <span className="ra-cell-state">
        {Row.group === "NEEDS_TEACHER"
          ? <StatePill tone="slate">No Sheet Open</StatePill>
          : <StatePill tone={(Chain.tone || "purple") as ChainTone}>{Chain.step || Row.group !== "DO_NOW" ? Chain.label : Row.inProgress ? "Re-Attempt In Progress" : "Re-Attempt Open"}</StatePill>}
      </span>
      <span className="ra-cell" data-label="Last Score"><span className="sr-only">Last Score </span>{Row.lastAccuracy === null ? "—" : `${Row.lastAccuracy}%`}</span>
      <span className="ra-cell" data-label="Tries Used"><span className="sr-only">Tries Used </span>{Chain.triesUsed} of {Chain.triesAllowed}</span>
      <span className="ra-cell" data-label="Waiting" data-old={Row.daysWaiting > 7 ? "true" : undefined}><span className="sr-only">Waiting </span>{waitingText(Row.daysWaiting)}</span>
      <Link href={reviewHref(Row)} className="ra-review" aria-label={`Review ${Row.studentName}, ${Row.levelCode} ${sheetName(Row)}`}>
        Review<ChevronRight size={15} aria-hidden="true" />
      </Link>
    </li>
  );
}

function Panel({ Icon, Title, Text, children }: { Icon?: ReactNode; Title: string; Text: string; children: ReactNode }) {
  return (
    <section className="ra-quiet">
      <div className="ra-quiet-head">
        {Icon ? <span className="ra-quiet-icon" aria-hidden="true">{Icon}</span> : null}
        <div className="min-w-0">
          <h2 className="ra-quiet-title">{Title}</h2>
          <p className="ra-quiet-text">{Text}</p>
        </div>
      </div>
      <div className="ra-panel-body">{children}</div>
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

const ASSESSMENT_STATUS: Record<ReattemptAssessment["group"], [string, ChainTone]> = {
  ASSIGN_IT: ["Approved, Ready To Assign", "green"],
  WAITING_ADMIN: ["Awaiting Admin Approval", "red"],
  NEEDS_ADMIN: ["Not Approved By The Admin", "slate"],
};

function AssessmentLine({ Row }: { Row: ReattemptAssessment }) {
  const [Label, Tone] = ASSESSMENT_STATUS[Row.group];
  return (
    <li className="ra-student ra-assess">
      <span className="ra-who">
        <span className="ra-who-name">{Row.studentName}</span>
        <span className="ra-who-code">{Row.studentCode}</span>
      </span>
      <span className="ra-cell-sheet">{Row.levelCode} Assessment</span>
      <span className="ra-cell-state"><StatePill tone={Tone}>{Label}</StatePill></span>
      {Row.group === "ASSIGN_IT" ? (
        <Link href="/teacher/assign-assessment" className="ra-review" aria-label={`Assign the re-attempt to ${Row.studentName}`}>Assign It<ChevronRight size={15} aria-hidden="true" /></Link>
      ) : null}
    </li>
  );
}
