"use client";

/* 2026-12-11 (Brain Smart, phase 4): Practice › Brain Smart for teachers.
   Plan: `claude/mathpath-brain-smart-implementation-plan-dec11.md`.

   The client's E1: for each of the teacher's students, every activity's
   level, lesson and DPS, the activity, its status, the first valid score out
   of its maximum, the date (India time), and the child's answers with the
   right ones and the explanation. E2: reset a round with a reason; the old
   attempt is kept, marked void and recorded. No notifications (E3).
   Styles: the "brain smart" block in app/teacher/teacher-elevate.css.

   2026-12-14: each view opens with the teacher pages' section heading
   (eyebrow, title, one line); the filters sit in one toolbar; the video
   library opens each recording full screen. */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Brain,
  CheckCircle2,
  ChevronRight,
  Clock3,
  Eye,
  Film,
  Lock,
  Search,
  Star,
  Target,
  UsersRound,
} from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";
import { useMemo, useState } from "react";

import { IndiaTime, RoundReviewDialog, Score, StatusChip } from "@/components/brainSmart/RoundReview";
import { VideoLibrary } from "@/components/brainSmart/VideoLibrary";
import { QuestSeconds } from "@/lib/api/numberQuest";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { ProfileAvatar } from "@/components/common/ProfileAvatar";
import { apiErrorMessage } from "@/lib/api";
import {
  getTeacherBrainSmartRound,
  getTeacherBrainSmartStudent,
  getTeacherBrainSmartStudents,
  resetTeacherBrainSmartRound,
  type TeacherBrainSmartRound,
  type TeacherBrainSmartStudent,
} from "@/lib/api/brainSmartTeacher";
import { Plural } from "@/lib/plural";
import { RoundLength } from "@/lib/brainSmartTime";

const KEY = ["teacher", "brain-smart"] as const;

function Metric({ label, value, icon }: { label: string; value: number | string; icon: ReactNode }) {
  return (
    <div className="math-teacher-light-metric-card relative overflow-hidden rounded-[22px] border p-4">
      <div className="math-teacher-icon-chip relative z-10">{icon}</div>
      <p className="relative z-10">{label}</p>
      <p className="relative z-10">{value}</p>
    </div>
  );
}

// ---------- the list ---------------------------------------------------------------

function StudentRow({ Row, OnOpen }: { Row: TeacherBrainSmartStudent; OnOpen: () => void }) {
  const Share = Row.unlocked ? Math.round((Row.done / Row.unlocked) * 100) : 0;
  return (
    <li>
      <button type="button" className="te-bs-student" onClick={OnOpen}>
        <span className="flex min-w-0 items-center gap-3">
          <ProfileAvatar name={Row.name} imageUrl={Row.photoUrl} role="STUDENT" className="h-10 w-10 text-xs" />
          <span className="min-w-0">
            <span className="te-bs-name block truncate">{Row.name}</span>
            <span className="te-bs-sub">{Row.studentCode}{Row.levelCode ? ` · ${Row.levelCode}` : ""}{!Row.enabled ? " · Brain Smart off" : ""}</span>
          </span>
        </span>
        <span className="te-bs-cell" data-label="Done">
          <span className="te-bs-figure">{Row.done}<small> / {Row.unlocked}</small></span>
          <span className="te-bs-bar" aria-hidden="true"><span style={{ width: `${Share}%` }} /></span>
        </span>
        <span className="te-bs-cell" data-label="Points">
          <span className="te-bs-figure">{Row.done ? Score(Row.points, Row.maxPoints) : "—"}</span>
        </span>
        <span className="te-bs-cell" data-label="Stars">
          <span className="te-bs-figure inline-flex items-center gap-1">{Row.stars ? <Star size={15} className="te-bs-star" aria-hidden="true" /> : null}{Row.stars || "—"}</span>
        </span>
        <span className="te-bs-cell" data-label="Last played">
          <span className="te-bs-sub">{Row.lastPlayedAt ? IndiaTime(Row.lastPlayedAt, false) : "Not yet"}</span>
          {Row.needsLook ? <span className="te-bs-chip is-warn mt-1"><AlertTriangle size={12} aria-hidden="true" /> {Plural(Row.needsLook, "round")} stopped early</span> : null}
        </span>
        <ChevronRight size={18} className="te-bs-go" aria-hidden="true" />
      </button>
    </li>
  );
}

function StudentList({ OnOpen }: { OnOpen: (Id: string) => void }) {
  const Students = useQuery({ queryKey: [...KEY, "students"], queryFn: getTeacherBrainSmartStudents, staleTime: 20_000 });
  const [Q, SetQ] = useState("");
  const [LevelCode, SetLevelCode] = useState("ALL");
  const [Show, SetShow] = useState<"all" | "played" | "look">("all");
  const [View, SetView] = useState<"students" | "videos">("students");
  const Rows = useMemo(() => Students.data ?? [], [Students.data]);
  const Levels = useMemo(() => Array.from(new Set(Rows.map((Row) => Row.levelCode).filter(Boolean))) as string[], [Rows]);
  const Shown = useMemo(() => {
    const Term = Q.trim().toLowerCase();
    return Rows.filter((Row) =>
      (!Term || Row.name.toLowerCase().includes(Term) || Row.studentCode.toLowerCase().includes(Term)) &&
      (LevelCode === "ALL" || Row.levelCode === LevelCode) &&
      (Show === "all" || (Show === "played" ? Row.done > 0 : Row.needsLook > 0)),
    );
  }, [Rows, Q, LevelCode, Show]);
  const Totals = useMemo(() => ({
    playing: Rows.filter((Row) => Row.done > 0).length,
    done: Rows.reduce((Sum, Row) => Sum + Row.done, 0),
    waiting: Rows.reduce((Sum, Row) => Sum + Math.max(0, Row.unlocked - Row.done), 0),
    look: Rows.reduce((Sum, Row) => Sum + Row.needsLook, 0),
    on: Rows.some((Row) => Row.enabled),
  }), [Rows]);

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="te-hero-stack relative z-10">
          <div>
            <p className="math-block-header"><Brain size={14} />Practice</p>
            <h1 className="math-title">Brain Smart</h1>
            <p className="math-subtitle">
              The short timed activity each student gets after a DPS. See who has played, their first score, and their answers. Reset a round when a child couldn&apos;t play it properly.
            </p>
          </div>
          <div className="te-hero-tiles">
            <Metric label="Students Playing" value={Students.data ? Totals.playing : "—"} icon={<UsersRound size={18} />} />
            <Metric label="Rounds Done" value={Students.data ? Totals.done : "—"} icon={<CheckCircle2 size={18} />} />
            <Metric label="Unlocked, Not Played" value={Students.data ? Totals.waiting : "—"} icon={<Clock3 size={18} />} />
            <Metric label="Stopped Early" value={Students.data ? Totals.look : "—"} icon={<AlertTriangle size={18} />} />
          </div>
        </div>
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <div role="tablist" aria-label="Brain Smart views" className="mb-5 flex min-w-0 flex-wrap gap-2">
          {([["students", "Students", <UsersRound key="i" size={16} />], ["videos", "Video Library", <Film key="i" size={16} />]] as const).map(([Key, Label, Icon]) => (
            <button
              key={Key}
              type="button"
              role="tab"
              aria-selected={View === Key}
              data-active={View === Key ? "true" : "false"}
              onClick={() => SetView(Key)}
              className={`math-role-tab-button math-teacher-tab-force inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-2xl px-4 py-2.5 text-sm font-black transition ${View === Key ? "is-active math-teacher-tab-force-selected" : ""}`}
            >
              {Icon}{Label}
            </button>
          ))}
        </div>
        <div className="te-bs-section-head">
          <p className="math-block-header">{View === "videos" ? <Film size={14} /> : <UsersRound size={14} />}{View === "videos" ? "Video Library" : "Your Students"}</p>
          <h2 className="te-section-title">{View === "videos" ? "The Pack's Recordings" : "Rounds And First Scores"}</h2>
          <p className="te-section-note">{View === "videos"
            ? "One recording for each activity of Lessons 1 to 4 at every content level, and Number Quest. Each opens full screen. Students never see these."
            : "Each DPS a student submits unlocks its activity. Open a student to see every round, their answers and the right ones."}</p>
        </div>
        {View === "videos" ? <VideoLibrary /> : (
        <div className="grid gap-4">
          {Students.data && !Totals.on && !Totals.done ? (
            <p className="te-bs-notice"><Brain size={16} aria-hidden="true" /> Brain Smart isn&apos;t switched on for your students&apos; levels yet. Once it is, each DPS they submit unlocks its activity here.</p>
          ) : null}
          <div className="te-bs-toolbar">
            <div className="relative te-bs-toolbar-search">
              <Search className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
              <input className="math-input pl-11" value={Q} onChange={(Event) => SetQ(Event.target.value)} placeholder="Search by name or student ID" aria-label="Search students" />
            </div>
            <select className="math-select te-bs-toolbar-level" value={LevelCode} onChange={(Event) => SetLevelCode(Event.target.value)} aria-label="Filter by level">
              <option value="ALL">All Levels</option>
              {Levels.map((Code) => <option key={Code} value={Code}>{Code}</option>)}
            </select>
            <div className="te-bs-filters" role="group" aria-label="Show">
              {([["all", "All Students"], ["played", "Have Played"], ["look", `Stopped Early${Totals.look ? ` (${Totals.look})` : ""}`]] as const).map(([Key, Label]) => (
                <button key={Key} type="button" aria-pressed={Show === Key} className={`te-bs-filter ${Show === Key ? "is-on" : ""}`} onClick={() => SetShow(Key)}>{Label}</button>
              ))}
            </div>
          </div>
          {Students.isLoading ? <LoadingState label="Loading" /> : Students.error ? <ErrorState message={apiErrorMessage(Students.error)} /> : Shown.length ? (
            <>
              <div className="te-bs-head" aria-hidden="true">
                <span>Student</span><span>Done</span><span>First Scores</span><span>Stars</span><span>Last Played</span><span />
              </div>
              <ul className="te-bs-students">{Shown.map((Row) => <StudentRow key={Row.studentId} Row={Row} OnOpen={() => OnOpen(Row.studentId)} />)}</ul>
            </>
          ) : (
            <div className="te-empty"><p>{Rows.length ? "No students match these filters." : "You have no students yet."}</p></div>
          )}
        </div>
        )}
      </section>
    </>
  );
}

// ---------- one student --------------------------------------------------------------

function RoundLine({ Round, OnOpen }: { Round: TeacherBrainSmartRound; OnOpen: () => void }) {
  const Before = Round.status === "BEFORE_START";
  const Locked = Round.status === "LOCKED" || Before;
  return (
    <li className={`te-bs-round ${Round.needsLook ? "is-look" : ""} ${Before ? "is-before" : ""}`}>
      <span className="te-bs-dps">DPS {Round.dpsNumber}</span>
      <span className="min-w-0">
        <span className="te-bs-name block">{Locked ? (Round.dpsTitle || `DPS ${Round.dpsNumber}`) : Round.title}</span>
        <span className="te-bs-sub">{Before ? "Done before Brain Smart started" : Locked ? "Unlocks when the DPS is submitted" : `${Round.skill || "Brain Smart"} · ${RoundLength(Round.durationSeconds)}`}</span>
      </span>
      <span className="te-bs-round-status">
        {Before ? <span className="te-bs-chip is-mute">No activity</span> : Locked ? <span className="te-bs-chip is-mute"><Lock size={12} aria-hidden="true" /> Locked</span> : <StatusChip status={Round.status} finishReason={Round.finishReason} />}
        {Round.status === "DONE" ? <span className="te-bs-sub">{IndiaTime(Round.completedAt)}</span> : null}
      </span>
      <span className="te-bs-round-score">
        {Round.status === "DONE" ? <b>{Score(Round.points, Round.maxPoints ?? 1)}</b> : <span className="te-bs-sub">—</span>}
        {Round.practiceCount ? <span className="te-bs-sub">{Plural(Round.practiceCount, "practice")}</span> : null}
        {Round.resets ? <span className="te-bs-sub">Reset {Round.resets === 1 ? "once" : `${Round.resets} times`}</span> : null}
      </span>
      <span className="te-bs-round-act">
        {!Locked && Round.assignmentId ? (
          <button type="button" className="math-role-action-button h-9 px-3" onClick={OnOpen}><Eye size={15} /> {Round.status === "DONE" ? "Answers" : "Open"}</button>
        ) : null}
      </span>
    </li>
  );
}

function StudentView({ StudentId, OnBack }: { StudentId: string; OnBack: () => void }) {
  const Client = useQueryClient();
  const Detail = useQuery({ queryKey: [...KEY, "student", StudentId], queryFn: () => getTeacherBrainSmartStudent(StudentId) });
  const [Open, SetOpen] = useState<string | null>(null);
  const Data = Detail.data;
  const Totals = useMemo(() => {
    const Rounds = (Data?.lessons ?? []).flatMap((Lesson) => Lesson.rounds.filter((Round) => Round.status !== "LOCKED" && Round.status !== "BEFORE_START"));
    const Done = Rounds.filter((Round) => Round.status === "DONE");
    return {
      unlocked: Rounds.length,
      done: Done.length,
      points: Done.reduce((Sum, Round) => Sum + Number(Round.points ?? 0), 0),
      max: Done.reduce((Sum, Round) => Sum + Number(Round.maxPoints ?? 0), 0),
      stars: (Data?.lessons ?? []).filter((Lesson) => Lesson.star).length,
    };
  }, [Data]);

  return (
    <>
      <div className="te-back-row">
        <button type="button" className="te-back" onClick={OnBack}><ArrowLeft size={16} /> All Students</button>
      </div>
      {Detail.isLoading ? <LoadingState label="Loading" /> : Detail.error || !Data ? <ErrorState message={apiErrorMessage(Detail.error)} /> : (
        <>
          <section className="math-hero math-slide-up">
            <div className="te-hero-stack relative z-10">
              <div className="flex min-w-0 items-center gap-4">
                <ProfileAvatar name={Data.student.name} imageUrl={Data.student.photoUrl} role="STUDENT" className="h-16 w-16 text-base" />
                <div className="min-w-0">
                  <p className="math-block-header"><Brain size={14} />Brain Smart</p>
                  <h1 className="math-title">{Data.student.name}</h1>
                  <p className="math-subtitle">{Data.student.studentCode}{Data.student.levelCode ? ` · ${Data.student.levelCode}` : ""}{Data.student.enabled ? "" : " · Brain Smart is off for this level"}</p>
                </div>
              </div>
              <div className="te-hero-tiles te-hero-tiles-3">
                <Metric label="Rounds Done" value={`${Totals.done} / ${Totals.unlocked}`} icon={<CheckCircle2 size={18} />} />
                <Metric label="First Scores" value={Totals.done ? Score(Totals.points, Totals.max) : "—"} icon={<Brain size={18} />} />
                <Metric label="Lesson Stars" value={Totals.stars} icon={<Star size={18} />} />
              </div>
            </div>
          </section>
          <section className="mt-6 grid gap-5">
            {Data.lessons.length ? Data.lessons.map((Lesson) => (
              <article key={Lesson.lessonId} className="te-bs-lesson math-card">
                <header className="te-bs-lesson-head">
                  <div className="min-w-0">
                    <p className="math-block-header"><Brain size={14} />{Lesson.levelCode} · Lesson {Lesson.lessonNumber}</p>
                    <h2 className="te-section-title mt-1">{Lesson.lessonTitle || `Lesson ${Lesson.lessonNumber}`}</h2>
                  </div>
                  <span className="te-bs-lesson-total">
                    {Lesson.star ? <Star size={16} className="te-bs-star" aria-label="Every round done" /> : null}
                    {Lesson.done} of {Lesson.available} done{Lesson.done ? ` · ${Score(Lesson.points, Lesson.maxPoints)}` : ""}
                  </span>
                </header>
                <ul className="te-bs-rounds">
                  {Lesson.rounds.map((Round) => <RoundLine key={Round.dpsId} Round={Round} OnOpen={() => SetOpen(Round.assignmentId || null)} />)}
                </ul>
              </article>
            )) : (
              <div className="te-empty math-card p-6"><p>{Data.student.name} has no Brain Smart activities yet. Each DPS they submit at a level where Brain Smart is on unlocks one.</p></div>
            )}
            {Data.numberQuest?.length ? (
              <article className="te-bs-lesson math-card">
                <header className="te-bs-lesson-head">
                  <div className="min-w-0">
                    <p className="math-block-header"><Target size={14} />Bonus Game</p>
                    <h2 className="te-section-title mt-1">Number Quest</h2>
                    <p className="te-section-note">1 to 50 in order in two minutes. First try and personal best; no ranking.</p>
                  </div>
                </header>
                <ul className="te-bs-rounds">
                  {Data.numberQuest.map((Row) => (
                    <li key={Row.levelId || "none"} className="te-bs-round te-bs-quest">
                      <span className="te-bs-dps">{Row.levelCode || "—"}</span>
                      <span className="te-bs-round-score"><span className="te-bs-sub">First try</span><b>{Row.first.highest} / 50{Row.first.completionMs !== null ? ` · ${QuestSeconds(Row.first.completionMs)}` : ""}</b></span>
                      <span className="te-bs-round-score"><span className="te-bs-sub">Best</span><b>{Row.best.highest} / 50{Row.best.completionMs !== null ? ` · ${QuestSeconds(Row.best.completionMs)}` : ""}</b></span>
                      <span className="te-bs-round-score"><span className="te-bs-sub">Played</span><b>{Row.runs}×</b></span>
                      <span className="te-bs-sub">{IndiaTime(Row.lastPlayedAt)}</span>
                    </li>
                  ))}
                </ul>
              </article>
            ) : null}
          </section>
          <RoundReviewDialog
            AssignmentId={Open}
            Name={Data.student.name}
            QueryKey={KEY}
            Load={getTeacherBrainSmartRound}
            ResetRound={resetTeacherBrainSmartRound}
            OnChanged={() => {
              Client.invalidateQueries({ queryKey: [...KEY, "student", StudentId] });
              Client.invalidateQueries({ queryKey: [...KEY, "students"] });
            }}
            OnClose={() => SetOpen(null)}
          />
        </>
      )}
    </>
  );
}

// ---------- the page ---------------------------------------------------------------

export function TeacherBrainSmartPage() {
  const Params = useSearchParams();
  const Router = useRouter();
  const StudentId = Params.get("student");
  const Go = (Id: string | null) => Router.push(Id ? `/teacher/brain-smart?student=${encodeURIComponent(Id)}` : "/teacher/brain-smart");
  return StudentId ? <StudentView StudentId={StudentId} OnBack={() => Go(null)} /> : <StudentList OnOpen={(Id) => Go(Id)} />;
}
