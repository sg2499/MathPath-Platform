"use client";

/* 2026-12-11 (Brain Smart, phase 4): Practice › Brain Smart for teachers.
   Plan: `claude/mathpath-brain-smart-implementation-plan-dec11.md`.

   The client's E1: for each of the teacher's students, every activity's
   level, lesson and DPS, the activity, its status, the first valid score out
   of its maximum, the date (India time), and the child's answers with the
   right ones and the explanation. E2: reset a round with a reason; the old
   attempt is kept, marked void and recorded. No notifications (E3).
   Styles: the "brain smart" block in app/teacher/teacher-elevate.css. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Brain,
  CheckCircle2,
  ChevronRight,
  Clock3,
  Eye,
  Loader2,
  Lock,
  RotateCcw,
  Search,
  Star,
  UsersRound,
  XCircle,
} from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";
import { useMemo, useState } from "react";

import { AnswerText } from "@/components/brainSmart/AnswerControls";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { ProfileAvatar } from "@/components/common/ProfileAvatar";
import { PaymentsDialog } from "@/components/payments/PaymentsUi";
import { apiErrorMessage } from "@/lib/api";
import type { BrainSmartStatus } from "@/lib/api/brainSmart";
import {
  getTeacherBrainSmartRound,
  getTeacherBrainSmartStudent,
  getTeacherBrainSmartStudents,
  resetTeacherBrainSmartRound,
  type TeacherBrainSmartAnswers,
  type TeacherBrainSmartAttempt,
  type TeacherBrainSmartRound,
  type TeacherBrainSmartStudent,
} from "@/lib/api/brainSmartTeacher";
import { Plural } from "@/lib/plural";

const KEY = ["teacher", "brain-smart"] as const;

const STATUS_TEXT: Record<BrainSmartStatus, string> = {
  LOCKED: "Locked",
  READY: "Not played",
  IN_PROGRESS: "Playing now",
  INTERRUPTED: "Stopped early",
  DONE: "Done",
  PAUSED: "Paused",
};

function IndiaTime(Iso: string | null | undefined, WithTime = true) {
  if (!Iso) return "";
  return new Date(Iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", ...(WithTime ? { hour: "numeric", minute: "2-digit" } : {}) });
}

const Score = (Points: number | null | undefined, Max: number) => `${Number(Points ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 1 })} / ${Max}`;

function Metric({ label, value, icon }: { label: string; value: number | string; icon: ReactNode }) {
  return (
    <div className="math-teacher-light-metric-card relative overflow-hidden rounded-[22px] border p-4">
      <div className="math-teacher-icon-chip relative z-10">{icon}</div>
      <p className="relative z-10">{label}</p>
      <p className="relative z-10">{value}</p>
    </div>
  );
}

function StatusChip({ status, finishReason }: { status: BrainSmartStatus; finishReason?: string | null }) {
  const Tone = status === "DONE" ? (finishReason === "INTERRUPTED" ? "warn" : "good") : status === "INTERRUPTED" || status === "IN_PROGRESS" ? "warn" : status === "READY" ? "ready" : "mute";
  const Text = status === "DONE" && finishReason === "INTERRUPTED" ? "Done · stopped early" : status === "DONE" && finishReason === "TIME_UP" ? "Done · time ran out" : STATUS_TEXT[status];
  return <span className={`te-bs-chip is-${Tone}`}>{Text}</span>;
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
        <div className="grid gap-4">
          {Students.data && !Totals.on && !Totals.done ? (
            <p className="te-bs-notice"><Brain size={16} aria-hidden="true" /> Brain Smart isn&apos;t switched on for your students&apos; levels yet. Once it is, each DPS they submit unlocks its activity here.</p>
          ) : null}
          <div className="grid w-full gap-3 sm:grid-cols-[minmax(0,1fr)_180px]">
            <div className="relative">
              <Search className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
              <input className="math-input pl-11" value={Q} onChange={(Event) => SetQ(Event.target.value)} placeholder="Search by name or student ID" aria-label="Search students" />
            </div>
            <select className="math-select" value={LevelCode} onChange={(Event) => SetLevelCode(Event.target.value)} aria-label="Filter by level">
              <option value="ALL">All Levels</option>
              {Levels.map((Code) => <option key={Code} value={Code}>{Code}</option>)}
            </select>
          </div>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Show">
            {([["all", "All Students"], ["played", "Have Played"], ["look", `Stopped Early${Totals.look ? ` (${Totals.look})` : ""}`]] as const).map(([Key, Label]) => (
              <button key={Key} type="button" aria-pressed={Show === Key} className={`te-bs-filter ${Show === Key ? "is-on" : ""}`} onClick={() => SetShow(Key)}>{Label}</button>
            ))}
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
      </section>
    </>
  );
}

// ---------- one student --------------------------------------------------------------

function RoundLine({ Round, OnOpen }: { Round: TeacherBrainSmartRound; OnOpen: () => void }) {
  const Locked = Round.status === "LOCKED";
  return (
    <li className={`te-bs-round ${Round.needsLook ? "is-look" : ""}`}>
      <span className="te-bs-dps">DPS {Round.dpsNumber}</span>
      <span className="min-w-0">
        <span className="te-bs-name block">{Locked ? (Round.dpsTitle || `DPS ${Round.dpsNumber}`) : Round.title}</span>
        <span className="te-bs-sub">{Locked ? "Unlocks when the DPS is submitted" : `${Round.skill || "Brain Smart"} · about ${Round.durationSeconds} s`}</span>
      </span>
      <span className="te-bs-round-status">
        {Locked ? <span className="te-bs-chip is-mute"><Lock size={12} aria-hidden="true" /> Locked</span> : <StatusChip status={Round.status} finishReason={Round.finishReason} />}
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
  const Detail = useQuery({ queryKey: [...KEY, "student", StudentId], queryFn: () => getTeacherBrainSmartStudent(StudentId) });
  const [Open, SetOpen] = useState<string | null>(null);
  const Data = Detail.data;
  const Totals = useMemo(() => {
    const Rounds = (Data?.lessons ?? []).flatMap((Lesson) => Lesson.rounds.filter((Round) => Round.status !== "LOCKED"));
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
                    <h2 className="te-bs-h2">{Lesson.levelCode} · Lesson {Lesson.lessonNumber}</h2>
                    <p className="te-bs-sub">{Lesson.lessonTitle}</p>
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
          </section>
          <RoundDialog AssignmentId={Open} StudentId={StudentId} Name={Data.student.name} OnClose={() => SetOpen(null)} />
        </>
      )}
    </>
  );
}

// ---------- one round: answers, history, reset ----------------------------------------

function Answers({ Data }: { Data: TeacherBrainSmartAnswers }) {
  return (
    <div className="grid gap-3">
      <ul className="te-bs-answers">
        {Data.fields.map(({ field, given, correct, right }) => (
          <li key={field.id} className={right ? "is-right" : "is-wrong"}>
            <p className="te-bs-answer-prompt">{field.prompt}</p>
            <p className="te-bs-answer-row">
              {right ? <CheckCircle2 size={15} aria-hidden="true" /> : <XCircle size={15} aria-hidden="true" />}
              <span><b>Answered:</b> {AnswerText(field, given)}</span>
            </p>
            {!right ? (
              <p className="te-bs-answer-row is-correct">
                <CheckCircle2 size={15} aria-hidden="true" />
                <span><b>Correct:</b> {AnswerText(field, field.type === "short_text" && Array.isArray(correct) ? correct[0] : correct)}</span>
              </p>
            ) : null}
          </li>
        ))}
      </ul>
      {Data.feedback ? <p className="te-bs-feedback"><b>Explanation:</b> {Data.feedback}</p> : null}
    </div>
  );
}

function AttemptText(Row: TeacherBrainSmartAttempt) {
  const What = Row.kind === "PRACTICE" ? "Practice" : "Scored try";
  if (Row.status === "VOID") return `${What}, set aside${Row.points !== null ? ` (${Score(Row.points, Row.maxPoints)})` : ""}${Row.voidReason ? `: ${Row.voidReason.replace(/^Reset: /, "reset, ")}` : ""}`;
  if (Row.status === "INTERRUPTED") return `${What}, stopped before the end; a fresh restart was given`;
  if (Row.status === "IN_PROGRESS") return `${What}, playing now`;
  const How = Row.finishReason === "TIME_UP" ? "time ran out" : Row.finishReason === "INTERRUPTED" ? "stopped again, marked as it stood" : "submitted";
  return `${What}, ${Score(Row.points, Row.maxPoints)}, ${How}`;
}

const QUICK_REASONS = ["The app closed or froze mid-round", "Another child played this round", "The internet dropped during the round"];

function RoundDialog({ AssignmentId, StudentId, Name, OnClose }: { AssignmentId: string | null; StudentId: string; Name: string; OnClose: () => void }) {
  const Client = useQueryClient();
  const Round = useQuery({ queryKey: [...KEY, "round", AssignmentId], queryFn: () => getTeacherBrainSmartRound(AssignmentId as string), enabled: Boolean(AssignmentId) });
  const [Resetting, SetResetting] = useState(false);
  const [Reason, SetReason] = useState("");
  const [Done, SetDone] = useState(false);
  const Reset = useMutation({
    mutationFn: () => resetTeacherBrainSmartRound(AssignmentId as string, Reason.trim()),
    onSuccess: (Data) => {
      Client.setQueryData([...KEY, "round", AssignmentId], Data);
      Client.invalidateQueries({ queryKey: [...KEY, "student", StudentId] });
      Client.invalidateQueries({ queryKey: [...KEY, "students"] });
      SetResetting(false);
      SetReason("");
      SetDone(true);
    },
  });
  const Close = () => {
    SetResetting(false);
    SetReason("");
    SetDone(false);
    Reset.reset();
    OnClose();
  };
  const Data = Round.data;
  const Ready = Reason.trim().length >= 5;

  return (
    <PaymentsDialog
      open={Boolean(AssignmentId)}
      wide
      title={Data ? Data.title : "Brain Smart"}
      kicker={Data ? `${Data.levelCode} · Lesson ${Data.lessonNumber} · DPS ${Data.dpsNumber}` : undefined}
      onClose={Close}
      footer={
        Resetting ? (
          <div className="te-bs-foot flex flex-wrap justify-end gap-2">
            <button type="button" className="math-button-secondary" onClick={() => SetResetting(false)}>Keep It</button>
            <button type="button" className="math-button-primary" disabled={!Ready || Reset.isPending} onClick={() => Reset.mutate()}>
              {Reset.isPending ? <Loader2 size={16} className="animate-spin" /> : <RotateCcw size={16} />} Reset Round
            </button>
          </div>
        ) : (
          <div className="te-bs-foot flex flex-wrap justify-end gap-2">
            {Data?.canReset ? <button type="button" className="math-button-secondary" onClick={() => { SetResetting(true); SetDone(false); }}><RotateCcw size={16} /> Reset Round</button> : null}
            <button type="button" className="math-button-primary" onClick={Close}>Done</button>
          </div>
        )
      }
    >
      {Round.isLoading ? <LoadingState label="Loading" /> : Round.error || !Data ? <ErrorState message={apiErrorMessage(Round.error)} /> : (
        <div className="te-bs-dialog grid gap-5">
          {Done ? <p className="te-bs-notice is-good"><CheckCircle2 size={16} aria-hidden="true" /> Reset. {Name} can play this round again, and that try is the one that counts.</p> : null}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <StatusChip status={Data.status} finishReason={Data.counted?.finishReason} />
            <span className="te-bs-sub">{Data.skill ? `${Data.skill} · ` : ""}about {Data.durationSeconds} s · unlocked {IndiaTime(Data.unlockedAt, false)}</span>
          </div>

          {Resetting ? (
            <div className="grid gap-3">
              <p className="te-bs-text">
                {Name}&apos;s {Data.counted ? `first score of ${Score(Data.counted.points, Data.counted.maxPoints)} is set aside, kept on record,` : "unfinished round is set aside"} and they can play this round again for a score. Their practice rounds stay. Use this when they couldn&apos;t play it properly.
              </p>
              <div className="flex flex-wrap gap-2" role="group" aria-label="Quick reasons">
                {QUICK_REASONS.map((Text) => <button key={Text} type="button" className={`te-bs-filter ${Reason === Text ? "is-on" : ""}`} onClick={() => SetReason(Text)}>{Text}</button>)}
              </div>
              <label className="grid gap-2">
                <span className="te-bs-label">Reason</span>
                <textarea className="math-input min-h-[88px]" maxLength={300} value={Reason} onChange={(Event) => SetReason(Event.target.value)} placeholder="What happened" />
                <span className="te-bs-sub">{Ready ? `${Reason.length} / 300` : "At least 5 characters. Admins can see it."}</span>
              </label>
              {Reset.error ? <ErrorState message={apiErrorMessage(Reset.error)} /> : null}
            </div>
          ) : (
            <>
              {Data.counted ? (
                <section className="grid gap-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h3 className="te-bs-h3">First Score</h3>
                    <span className="te-bs-big">{Score(Data.counted.points, Data.counted.maxPoints)}<small>{Data.counted.finishedAt ? ` · ${IndiaTime(Data.counted.finishedAt)}` : ""}</small></span>
                  </div>
                  <Answers Data={Data.counted} />
                </section>
              ) : (
                <p className="te-bs-text">{Data.status === "READY" ? `${Name} hasn't played this round yet. Answers show here once they have.` : Data.status === "INTERRUPTED" ? `${Name}'s round stopped before the end. They can start it once more by themselves; after that it needs a reset.` : Data.status === "IN_PROGRESS" ? `${Name} is playing this round now.` : "No score yet."}</p>
              )}

              {Data.practice.length ? (
                <details className="te-bs-more">
                  <summary>Practice rounds ({Data.practiceCount})</summary>
                  <div className="grid gap-4 pt-3">
                    {Data.practice.slice().reverse().map((Row) => (
                      <div key={Row.attemptId} className="grid gap-2">
                        <p className="te-bs-sub">{IndiaTime(Row.finishedAt)} · {Score(Row.points, Row.maxPoints)}</p>
                        <Answers Data={Row} />
                      </div>
                    ))}
                  </div>
                </details>
              ) : null}

              {Data.attempts.length ? (
                <details className="te-bs-more" open={Data.resets.length > 0 || Data.attempts.some((Row) => Row.status !== "MARKED")}>
                  <summary>History</summary>
                  <ol className="te-bs-history">
                    {Data.attempts.map((Row) => (
                      <li key={Row.attemptId} className={`is-${Row.status.toLowerCase()}`}>
                        <span className="te-bs-sub">{IndiaTime(Row.finishedAt || Row.startedAt)}</span>
                        <span>{AttemptText(Row)}</span>
                      </li>
                    ))}
                  </ol>
                  {Data.resets.length ? (
                    <ul className="te-bs-resets">
                      {Data.resets.map((Row, Index) => <li key={Index}><RotateCcw size={13} aria-hidden="true" /> Reset by {Row.by}, {IndiaTime(Row.at)}: {Row.reason}</li>)}
                    </ul>
                  ) : null}
                </details>
              ) : null}
              <p className="te-bs-sub">Activity {Data.challengeId} · content {Data.band} {Data.version}</p>
            </>
          )}
        </div>
      )}
    </PaymentsDialog>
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
