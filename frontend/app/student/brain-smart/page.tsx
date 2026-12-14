"use client";

// Brain Smart: every lesson's rounds (the client's D2, D6). Each lesson
// shows its rounds as Locked (finish the DPS first), Ready, Done (with its
// points) or Start Again, the lesson's total against the real maximum
// points, and a star once every round of the lesson is done.
//
// 2026-12-14: laid out like Assigned Practice: the hero with its tiles, the
// two extras (Number Quest and the practice library) side by side, then a
// section heading and the lessons.

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Ban, BookOpenCheck, Brain, CheckCircle2, ChevronRight, Lock, PauseCircle, PlayCircle, RotateCcw, Sparkles, Star, Target, Trophy } from "lucide-react";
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
  const Rounds = Lessons.flatMap((L) => L.rounds);
  const Done = Lessons.reduce((Sum, L) => Sum + L.done, 0);
  const Stars = Lessons.filter((L) => L.star).length;
  const Points = Lessons.reduce((Sum, L) => Sum + Number(L.points || 0), 0);
  const MaxPoints = Lessons.reduce((Sum, L) => Sum + (L.done ? Number(L.maxPoints || 0) : 0), 0);
  const ReadyCount = Rounds.filter((R) => R.status === "READY" || R.status === "INTERRUPTED" || R.status === "IN_PROGRESS").length;
  const ShowQuest = Boolean(Quest.data && (Quest.data.available || Quest.data.reason === "LOCKED"));
  const ShowPractice = Boolean(Practice.data?.available);
  return (
    <AppShell title="Brain Smart">
      <main className="w-full space-y-5">
        <section className="math-hero">
          <div className="math-block-header"><Brain size={14} /> MathPath Brain Smart</div>
          <h1 className="mt-3 text-3xl font-black tracking-tight text-slate-950 dark:text-white sm:text-4xl">Brain Smart</h1>
          <p className="math-subtitle">
            Every DPS sheet comes with a short timed Brain Smart activity: attention, memory, reasoning and general knowledge. It opens as soon as you submit the sheet. It doesn&apos;t change your DPS marks.
          </p>
          {Lessons.length ? (
            <div className="mp-bs-metrics">
              <Metric Icon={<CheckCircle2 size={18} />} Label="Rounds Done" Value={Done} />
              <Metric Icon={<Sparkles size={18} />} Label="First Scores" Value={MaxPoints ? `${Points} / ${MaxPoints}` : "—"} />
              <Metric Icon={<Star size={18} />} Label="Lessons Complete" Value={Stars} />
              <Metric Icon={<PlayCircle size={18} />} Label="Ready To Play" Value={ReadyCount} />
            </div>
          ) : null}
        </section>

        {ShowQuest || ShowPractice ? (
          <div className={`mp-bs-extras ${ShowQuest && ShowPractice ? "is-pair" : ""}`}>
            {ShowQuest && Quest.data ? <QuestCard Data={Quest.data} /> : null}
            {ShowPractice && Practice.data ? <PracticeCard Data={Practice.data} /> : null}
          </div>
        ) : null}

        {Query.isLoading ? <LoadingState label="Loading Brain Smart…" /> : null}
        {Query.error ? <ErrorState message={apiErrorMessage(Query.error)} /> : null}
        {Query.data && !Lessons.length ? (
          <EmptyState message="Finish a DPS and its Brain Smart round appears here." />
        ) : null}

        {Lessons.length ? (
          <section className="mp-bs-section-head">
            <div className="math-block-header"><Brain size={14} /> Brain Smart Rounds</div>
            <h2 className="mt-2 text-2xl font-black tracking-tight text-slate-950 dark:text-white">Your Rounds</h2>
            <p className="math-subtitle">Each DPS you finish unlocks its round. Your first try is your score; playing again is practice.</p>
          </section>
        ) : null}

        <div className="mp-bs-lessons">
          {Lessons.map((Lesson) => <LessonCard key={Lesson.lessonId} Lesson={Lesson} />)}
        </div>
      </main>
    </AppShell>
  );
}

function Metric({ Icon, Label, Value }: { Icon: ReactNode; Label: string; Value: string | number }) {
  return (
    <div className="math-student-metric-card relative overflow-hidden">
      <div className="math-student-icon-chip relative z-10">{Icon}</div>
      <p className="relative z-10 mt-3 text-xs font-black uppercase tracking-[0.16em] text-slate-800 dark:text-slate-100">{Label}</p>
      <p className="relative z-10 mt-1 text-3xl font-black text-slate-950 dark:text-white">{Value}</p>
    </div>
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
        <span className="mp-bs-round-title">{Status === "LOCKED" || Status === "BEFORE_START" ? `After DPS ${Round.dpsNumber}` : Round.title}</span>
        <span className="mp-bs-round-meta">
          {Status === "LOCKED" ? "Finish the DPS to unlock" : Status === "BEFORE_START" ? "Done before Brain Smart started" : Status === "WITHDRAWN" ? "MathPath took this activity out. It doesn't count." : Round.skill}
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
      {Round.assignmentId && Status !== "LOCKED" && Status !== "BEFORE_START" && Status !== "WITHDRAWN" ? (
        <Link href={`/student/brain-smart/${Round.assignmentId}`} className="mp-bs-round">{Body}</Link>
      ) : (
        <div className={`mp-bs-round is-static ${Status === "BEFORE_START" ? "is-before" : ""}`}>{Body}</div>
      )}
    </li>
  );
}
