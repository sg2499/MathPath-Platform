"use client";

// Brain Smart: every lesson's rounds (the client's D2, D6). Each lesson
// shows its rounds as Locked (finish the DPS first), Ready, Done (with its
// points) or Start Again, the lesson's total against the real maximum
// points, and a star once every round of the lesson is done.

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Ban, BookOpenCheck, Brain, CheckCircle2, ChevronRight, Lock, PauseCircle, RotateCcw, Star, Target, Trophy } from "lucide-react";
import { AppShell } from "@/components/common/AppShell";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { apiErrorMessage } from "@/lib/api";
import { getBrainSmartLessons, type BrainSmartLesson, type BrainSmartRound } from "@/lib/api/brainSmart";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { QuestSeconds, getNumberQuest, type NumberQuestOverview } from "@/lib/api/numberQuest";
import { getPracticeLibrary, type PracticeLibrary } from "@/lib/api/brainSmartPractice";

export default function StudentBrainSmartPage() {
  const Ready = useProtectedPage(["STUDENT"]);
  const Query = useQuery({ queryKey: ["brain-smart-lessons"], queryFn: () => getBrainSmartLessons(), enabled: Ready });
  const Quest = useQuery({ queryKey: ["number-quest"], queryFn: getNumberQuest, enabled: Ready });
  const Practice = useQuery({ queryKey: ["brain-smart-practice"], queryFn: getPracticeLibrary, enabled: Ready });
  if (!Ready) return null;
  const Lessons = Query.data || [];
  const Done = Lessons.reduce((Sum, L) => Sum + L.done, 0);
  const Stars = Lessons.filter((L) => L.star).length;
  return (
    <AppShell title="Brain Smart">
      <main className="w-full space-y-5">
        <section className="math-hero">
          <div className="math-block-header"><Brain size={14} /> MathPath Brain Smart</div>
          <h1 className="mt-3 text-3xl font-black tracking-tight text-slate-950 dark:text-white sm:text-4xl">Brain Smart</h1>
          <p className="math-subtitle">
            A short timed challenge after each DPS: attention, memory, reasoning and general knowledge. It is optional and does not change your DPS marks.
          </p>
          {Lessons.length ? (
            <p className="mp-bs-summary">
              <span><CheckCircle2 size={15} aria-hidden="true" /> {Done} rounds done</span>
              <span><Star size={15} aria-hidden="true" /> {Stars} {Stars === 1 ? "lesson" : "lessons"} complete</span>
            </p>
          ) : null}
        </section>

        {Quest.data && (Quest.data.available || Quest.data.reason === "LOCKED") ? <QuestCard Data={Quest.data} /> : null}
        {Practice.data?.available ? <PracticeCard Data={Practice.data} /> : null}

        {Query.isLoading ? <LoadingState label="Loading Brain Smart…" /> : null}
        {Query.error ? <ErrorState message={apiErrorMessage(Query.error)} /> : null}
        {Query.data && !Lessons.length ? (
          <EmptyState message="Finish a DPS and its Brain Smart round appears here." />
        ) : null}

        <div className="grid gap-4 xl:grid-cols-2">
          {Lessons.map((Lesson) => <LessonCard key={Lesson.lessonId} Lesson={Lesson} />)}
        </div>
      </main>
    </AppShell>
  );
}

// Number Quest, the bonus game (G2, G3): first and best, no ranking.
function QuestCard({ Data }: { Data: NumberQuestOverview }) {
  const Record = Data.record;
  const Body = (
    <>
      <span className="mp-nq-badge" aria-hidden="true"><Target size={22} /></span>
      <span className="min-w-0 flex-1">
        <span className="mp-bs-eyebrow">Bonus game</span>
        <span className="mp-bs-lesson-title block">{Data.title}</span>
        <span className="mp-bs-round-meta">
          {Data.available
            ? Record
              ? `First try ${Record.first.highest} / ${Data.lastNumber} · Best ${Record.best.highest} / ${Data.lastNumber}${Record.best.completionMs !== null ? ` in ${QuestSeconds(Record.best.completionMs)}` : ""}`
              : Data.instruction
            : `Opens after your first DPS in ${Data.levelCode}.`}
        </span>
      </span>
      {Data.available ? <span className="mp-bs-round-state">{Record ? <Trophy size={14} aria-hidden="true" /> : null} Play <ChevronRight size={14} aria-hidden="true" /></span> : <span className="mp-bs-round-state"><Lock size={14} aria-hidden="true" /> Locked</span>}
    </>
  );
  return Data.available ? (
    <Link href="/student/brain-smart/number-quest" className="mp-nq-card">{Body}</Link>
  ) : (
    <div className="mp-nq-card is-static">{Body}</div>
  );
}

// The practice library (G6): only once its questions are approved.
function PracticeCard({ Data }: { Data: PracticeLibrary }) {
  const Total = Data.sets.reduce((Sum, S) => Sum + S.items.length, 0);
  const Right = Data.sets.reduce((Sum, S) => Sum + S.right, 0);
  return (
    <Link href="/student/brain-smart/practice" className="mp-nq-card mp-bs-pl-card">
      <span className="mp-nq-badge mp-bs-pl-badge" aria-hidden="true"><BookOpenCheck size={22} /></span>
      <span className="min-w-0 flex-1">
        <span className="mp-bs-eyebrow">Practice library</span>
        <span className="mp-bs-lesson-title block">{Data.sets.map((S) => S.title).join(" and ")}</span>
        <span className="mp-bs-round-meta">{Right ? `${Right} of ${Total} right` : "Untimed questions with hints"}</span>
      </span>
      <span className="mp-bs-round-state">Practise <ChevronRight size={14} aria-hidden="true" /></span>
    </Link>
  );
}

function LessonCard({ Lesson }: { Lesson: BrainSmartLesson }) {
  return (
    <section className="mp-bs-lesson" aria-labelledby={`bs-lesson-${Lesson.lessonId}`}>
      <header className="mp-bs-lesson-head">
        <div className="min-w-0">
          <p className="mp-bs-eyebrow">{Lesson.levelCode} · Lesson {Lesson.lessonNumber}</p>
          <h2 id={`bs-lesson-${Lesson.lessonId}`} className="mp-bs-lesson-title">{Lesson.lessonTitle}</h2>
        </div>
        <div className="mp-bs-lesson-total">
          {Lesson.star ? <span className="mp-bs-star" title="Every round in this lesson is done"><Star size={18} aria-hidden="true" /> Lesson complete</span> : null}
          <span>
            {Lesson.done} of {Lesson.available} done
            {Lesson.maxPoints ? ` · ${Lesson.points} of ${Lesson.maxPoints} points` : ""}
          </span>
        </div>
      </header>
      <ol className="mp-bs-rounds">
        {Lesson.rounds.map((Round) => <RoundRow key={Round.dpsId} Round={Round} />)}
      </ol>
    </section>
  );
}

function RoundRow({ Round }: { Round: BrainSmartRound }) {
  const Status = Round.status;
  const Body = (
    <>
      <span className={`mp-bs-round-no mp-bs-round-${Status.toLowerCase()}`}>{Round.sheet}</span>
      <span className="min-w-0 flex-1">
        <span className="mp-bs-round-title">{Status === "LOCKED" ? `After DPS ${Round.dpsNumber}` : Round.title}</span>
        <span className="mp-bs-round-meta">
          {Status === "LOCKED" ? "Finish the DPS to unlock" : Status === "WITHDRAWN" ? "MathPath took this activity out. It doesn't count." : Round.skill}
          {Round.practiceCount ? ` · ${Round.practiceCount} practice ${Round.practiceCount === 1 ? "round" : "rounds"}` : ""}
        </span>
      </span>
      <span className="mp-bs-round-state">
        {Status === "LOCKED" ? <><Lock size={14} aria-hidden="true" /> Locked</> : null}
        {Status === "READY" ? <><Brain size={14} aria-hidden="true" /> Start</> : null}
        {Status === "IN_PROGRESS" || Status === "INTERRUPTED" ? <><RotateCcw size={14} aria-hidden="true" /> Start Again</> : null}
        {Status === "PAUSED" ? <><PauseCircle size={14} aria-hidden="true" /> Paused</> : null}
        {Status === "WITHDRAWN" ? <><Ban size={14} aria-hidden="true" /> Taken out</> : null}
        {Status === "DONE" ? <><CheckCircle2 size={14} aria-hidden="true" /> {Round.points} / {Round.maxPoints}</> : null}
      </span>
    </>
  );
  return (
    <li>
      {Round.assignmentId && Status !== "LOCKED" && Status !== "WITHDRAWN" ? (
        <Link href={`/student/brain-smart/${Round.assignmentId}`} className="mp-bs-round">{Body}</Link>
      ) : (
        <div className="mp-bs-round is-static">{Body}</div>
      )}
    </li>
  );
}
