"use client";

import { AppShell } from "@/components/common/AppShell";
import { StatePill, studentPracticeAction, type ChainTone } from "@/components/common/DetailWorkspaceViews";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { EarlierLevelChip, LevelBlock, ModuleHeading, groupByModuleAndLevel, plural, sheetName, useOpenLevels } from "@/components/reattempts/Reattempts";
import { opensOnLabel } from "@/components/student/AssignmentCard";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { useStudentReattempts } from "@/hooks/useReattempts";
import { apiErrorMessage } from "@/lib/api";
import type { ReattemptRow } from "@/lib/api/reattempts";
import { ClipboardList, Clock3, Hourglass, Lock, PlayCircle, RotateCcw, Trophy } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

// 2026-12-28: every sheet this student still has to try again, in one place.
export default function StudentReattemptsPage() {
  return (
    <Suspense fallback={null}>
      <StudentReattemptsContent />
    </Suspense>
  );
}

function StudentReattemptsContent() {
  const Ready = useProtectedPage(["STUDENT"]);
  const Query = useStudentReattempts(Boolean(Ready));
  const Data = Query.data;
  const Rows = Data?.rows ?? [];
  const Now = Rows.filter((Row) => Row.group === "DO_NOW");
  const Modules = groupByModuleAndLevel(Now);
  // Only one level to show: nothing to choose between, so it is open.
  const Levels = useOpenLevels(Modules.reduce((Sum, Module) => Sum + Module.levels.length, 0) === 1, "only");
  if (!Ready) return null;

  const Later = Rows.filter((Row) => Row.group === "OPENS_LATER");
  // A sheet with nothing to open is the centre's to sort out, so to the
  // student it reads the same as one waiting for approval.
  const Waiting = Rows.filter((Row) => Row.group === "WAITING_ADMIN" || Row.group === "NEEDS_TEACHER");

  return (
    <AppShell>
      <main className="ra-page w-full space-y-5">
        <section className="math-hero">
          <div className="math-block-header">
            <RotateCcw size={14} />
            Practice
          </div>
          <h1 className="mt-3 text-3xl font-black tracking-tight text-slate-950 dark:text-white sm:text-4xl">My Re-Attempts</h1>
          <p className="math-subtitle">
            {Data
              ? Now.length
                ? `${plural(Now.length, "sheet", "sheets")} to try again. Reach 70% or more to clear ${Now.length === 1 ? "it" : "each one"}.`
                : "Sheets you need to try again show here."
              : "Sheets to try again, by module and level."}
          </p>
        </section>

        {Query.isLoading ? <LoadingState label="Loading your re-attempts..." /> : null}
        {Query.error && !Data ? <ErrorState message={apiErrorMessage(Query.error)} /> : null}

        {Data && !Now.length ? (
          <section className="ra-done">
            <span className="ra-done-mark" aria-hidden="true"><Trophy size={24} /></span>
            <div className="min-w-0">
              <h2 className="ra-done-title">{Waiting.length || Later.length ? "Nothing To Do Right Now" : "All Clear, Well Done!"}</h2>
              <p className="ra-done-text">
                {Waiting.length || Later.length
                  ? "The sheets below will open for you soon."
                  : "You have no re-attempts pending. Keep going with your assigned practice."}
              </p>
            </div>
            <Link href="/student/practice" className="ra-done-link">Assigned DPS</Link>
          </section>
        ) : null}

        {Modules.map((Module) => (
          <section key={Module.moduleCode} className="ra-module" aria-label={`${Module.moduleName} re-attempts`}>
            <ModuleHeading Module={Module} />
            {Module.levels.map((Level) => (
              <LevelBlock
                key={Level.levelCode}
                Code={Level.levelCode}
                Facts={`${plural(Level.rows.length, "sheet", "sheets")} to try again`}
                Chips={Level.rows.some((Row) => Row.earlierLevel) ? <EarlierLevelChip /> : null}
                Open={Levels.isOpen(Level.levelCode)}
                onToggle={() => Levels.toggle(Level.levelCode)}
              >
                <div className="ra-cards">
                  {Level.rows.map((Row) => <SheetCard key={Row.key} Row={Row} />)}
                </div>
              </LevelBlock>
            ))}
          </section>
        ))}

        {Later.length ? (
          <QuietList Icon={<Lock size={18} />} Title="Opening Soon" Text="Each of these opens on its own day.">
            {Later.map((Row) => <QuietRow key={Row.key} Row={Row} Note={opensOnLabel(Row.opensAt)} />)}
          </QuietList>
        ) : null}

        {Waiting.length ? (
          <QuietList Icon={<Hourglass size={18} />} Title="Waiting For Approval" Text="Your centre will open the next try on these for you.">
            {Waiting.map((Row) => <QuietRow key={Row.key} Row={Row} Note="Nothing to do yet" />)}
          </QuietList>
        ) : null}

        {Data?.assessmentsWaiting ? (
          <p className="ra-footnote">
            {Data.assessmentsWaiting === 1 ? "You also have an assessment to take again." : `You also have ${Data.assessmentsWaiting} assessments to take again.`} Your teacher will set the day for it, and it will show on your dashboard.
          </p>
        ) : null}
      </main>
    </AppShell>
  );
}

function SheetCard({ Row }: { Row: ReattemptRow }) {
  const Action = studentPracticeAction(Row);
  const Href = Row.inProgress && Row.attemptId ? `/student/attempt/${Row.attemptId}` : `/student/dps/${Row.dpsId}?assignmentId=${Row.assignmentId}`;
  const Minutes = Math.floor(Number(Row.durationSeconds || 0) / 60);
  return (
    <article className="ra-card" aria-label={`${Row.levelCode || ""} ${sheetName(Row)}`}>
      <div className="ra-card-main">
        <h4 className="ra-card-title">{sheetName(Row)}</h4>
        {Row.dpsTitle || Row.lessonTitle ? <p className="ra-card-text">{Row.dpsTitle || Row.lessonTitle}</p> : null}
      </div>
      <p className="ra-card-facts">
        {Row.questionCount ? <span><ClipboardList size={16} aria-hidden="true" />{plural(Row.questionCount, "Question", "Questions")}</span> : null}
        {Minutes ? <span><Clock3 size={16} aria-hidden="true" />{Minutes} Min</span> : null}
      </p>
      <p className="ra-card-score">
        {Row.lastAccuracy !== null ? <span className="ra-score"><span className="ra-score-label">Last Score</span> {Row.lastAccuracy}%</span> : null}
        {Row.inProgress ? <StatePill tone={(Row.dpsChain.tone || "blue") as ChainTone}>In Progress</StatePill> : null}
      </p>
      <Link href={Href} className="ra-start">
        {Row.inProgress ? <RotateCcw size={18} aria-hidden="true" /> : <PlayCircle size={18} aria-hidden="true" />}
        {Action.label}
      </Link>
    </article>
  );
}

function QuietList({ Icon, Title, Text, children }: { Icon: React.ReactNode; Title: string; Text: string; children: React.ReactNode }) {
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

function QuietRow({ Row, Note }: { Row: ReattemptRow; Note: string }) {
  return (
    <li className="ra-quiet-row">
      <span className="ra-quiet-name">{Row.levelCode} · {sheetName(Row)}</span>
      <span className="ra-quiet-note">{Note}</span>
    </li>
  );
}
