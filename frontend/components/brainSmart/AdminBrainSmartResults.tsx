"use client";

/* 2026-12-11 (Brain Smart, phase 5): the Results tab of Learning Path ›
   Brain Smart (also Reports › Brain Smart Results). The client's E6: filter
   by centre, level or content level, teacher, student, lesson, dates and
   status; by student or by round; Excel with the activity ID and content
   version. Demo accounts follow the Show Demo switch (E7). Totals use each
   activity's real maximum (D6). */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Eye, Loader2, RotateCcw, Search } from "lucide-react";
import { useEffect, useState } from "react";

import { RoundReviewDialog } from "@/components/brainSmart/RoundReview";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { apiErrorMessage } from "@/lib/api";
import {
  downloadBrainSmartReport,
  getAdminBrainSmartRound,
  resetAdminBrainSmartRound,
  getBrainSmartReport,
  getBrainSmartReportOptions,
  type BrainSmartReportFilters,
  type BrainSmartReportRound,
} from "@/lib/api/brainSmartAdmin";
import { saveBlob } from "@/lib/api/payments";
import { Plural } from "@/lib/plural";

const STATUS_LABEL: Record<string, string> = { ALL: "Any Status", DONE: "Done", NOT_PLAYED: "Not Played", STOPPED_EARLY: "Stopped Early" };
const HOW: Record<string, string> = { SUBMITTED: "Submitted", TIME_UP: "Time ran out", INTERRUPTED: "Stopped early" };

function IndiaTime(Iso: string | null) {
  if (!Iso) return "—";
  return new Date(Iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });
}

const Score = (Points: number | null | undefined, Max: number) => `${Number(Points ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 1 })} / ${Max}`;

function RoundStatus({ Row }: { Row: BrainSmartReportRound }) {
  if (Row.status === "DONE") {
    const Early = Row.finishReason === "INTERRUPTED";
    return <span className={`ad-rw-chip ${Early ? "is-unlocked" : "is-collected"}`}>{Early ? "Done · stopped early" : Row.finishReason === "TIME_UP" ? "Done · time ran out" : "Done"}</span>;
  }
  return <span className={`ad-rw-chip ${Row.status === "STOPPED" ? "is-unlocked" : "is-plain"}`}>{Row.status === "STOPPED" ? "Stopped, can restart" : "Not played"}</span>;
}

export function ResultsTab() {
  const Options = useQuery({ queryKey: ["admin", "brain-smart", "report-options"], queryFn: getBrainSmartReportOptions, staleTime: 60_000 });
  const [Filters, SetFilters] = useState<BrainSmartReportFilters>({ status: "ALL" });
  const [SearchText, SetSearchText] = useState("");
  const [View, SetView] = useState<"students" | "rounds">("students");
  const [Saving, SetSaving] = useState(false);
  const [Problem, SetProblem] = useState<string | null>(null);
  const [Open, SetOpen] = useState<{ id: string; name: string } | null>(null);
  const Client = useQueryClient();
  useEffect(() => {
    const Timer = setTimeout(() => SetFilters((Before) => (Before.q === SearchText.trim() ? Before : { ...Before, q: SearchText.trim() })), 300);
    return () => clearTimeout(Timer);
  }, [SearchText]);
  const Report = useQuery({
    queryKey: ["admin", "brain-smart", "report", Filters],
    queryFn: () => getBrainSmartReport(Filters),
    placeholderData: (Previous) => Previous,
  });
  const Set_ = (Key: keyof BrainSmartReportFilters) => (Value: string) => SetFilters((Before) => ({ ...Before, [Key]: Value }));
  const Data = Report.data;
  const Filtered = Object.entries(Filters).some(([Key, Value]) => Value && Value !== "ALL" && Key !== "q") || Boolean(SearchText.trim());
  const O = Options.data;

  async function Excel() {
    SetSaving(true);
    SetProblem(null);
    try {
      saveBlob(await downloadBrainSmartReport(Filters), "MathPath Brain Smart Results.xlsx");
    } catch (Error_) {
      SetProblem(apiErrorMessage(Error_));
    } finally {
      SetSaving(false);
    }
  }

  return (
    <div className="ad-rw-panel">
      <div className="mp-headbar ad-rw-head">
        <h2 className="mp-headbar-head ad-rw-h2">Results</h2>
        <p className="mp-headbar-desc ad-rw-desc">Every student&apos;s Brain Smart rounds and first scores. Practice replays never count. Demo accounts follow the Show Demo switch. The Excel file has a Students sheet and a Rounds sheet with each activity&apos;s ID and content version.</p>
        <div className="mp-headbar-act flex flex-wrap gap-2">
          <button type="button" className="math-button-primary" onClick={Excel} disabled={Saving || !Data?.totals.rounds}>
            {Saving ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />} Download Excel
          </button>
        </div>
      </div>

      <div className="ad-bs-report-filters">
        <label className="relative ad-bs-report-search">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
          <input className="math-input pl-11" value={SearchText} onChange={(Event) => SetSearchText(Event.target.value)} placeholder="Student name or ID" aria-label="Search students" />
        </label>
        <select className="math-select" value={Filters.centreId || ""} onChange={(Event) => Set_("centreId")(Event.target.value)} aria-label="Centre">
          <option value="">All Centres</option>
          {(O?.centres ?? []).map((Row) => <option key={Row.id} value={Row.id}>{Row.name}</option>)}
        </select>
        <select className="math-select" value={Filters.teacherId || ""} onChange={(Event) => Set_("teacherId")(Event.target.value)} aria-label="Teacher">
          <option value="">All Teachers</option>
          {(O?.teachers ?? []).map((Row) => <option key={Row.id} value={Row.id}>{Row.name}</option>)}
        </select>
        <select className="math-select" value={Filters.levelId || ""} onChange={(Event) => Set_("levelId")(Event.target.value)} aria-label="Level">
          <option value="">All Levels</option>
          {(O?.levels ?? []).map((Row) => <option key={Row.id} value={Row.id}>{Row.code}</option>)}
        </select>
        <select className="math-select" value={Filters.band || ""} onChange={(Event) => Set_("band")(Event.target.value)} aria-label="Content level">
          <option value="">All Content</option>
          {(O?.bands ?? []).map((Band) => <option key={Band} value={Band}>{Band}</option>)}
        </select>
        <input className="math-input" inputMode="numeric" value={Filters.lesson || ""} onChange={(Event) => Set_("lesson")(Event.target.value.replace(/\D/g, "").slice(0, 3))} placeholder="Lesson" aria-label="Lesson number" />
        <select className="math-select" value={Filters.status || "ALL"} onChange={(Event) => Set_("status")(Event.target.value)} aria-label="Status">
          {(O?.statuses ?? ["ALL"]).map((Key) => <option key={Key} value={Key}>{STATUS_LABEL[Key] || Key}</option>)}
        </select>
        <label className="ad-bs-report-date">
          <span className="ad-rw-sub">Played from</span>
          <input type="date" className="math-input" value={Filters.start || ""} onChange={(Event) => Set_("start")(Event.target.value)} />
        </label>
        <label className="ad-bs-report-date">
          <span className="ad-rw-sub">to</span>
          <input type="date" className="math-input" value={Filters.end || ""} onChange={(Event) => Set_("end")(Event.target.value)} />
        </label>
        {Filtered ? (
          <button type="button" className="math-role-action-button h-10 px-3 self-end" onClick={() => { SetFilters({ status: "ALL" }); SetSearchText(""); }}><RotateCcw size={15} /> Clear</button>
        ) : null}
      </div>

      {Problem ? <ErrorState message={Problem} /> : null}
      {Report.isLoading ? <LoadingState label="Loading" /> : Report.error || !Data ? <ErrorState message={apiErrorMessage(Report.error)} /> : (
        <>
          <dl className="ad-bs-totals">
            <div><dt>Students</dt><dd>{Data.totals.students.toLocaleString("en-IN")}</dd></div>
            <div><dt>Rounds</dt><dd>{Data.totals.rounds.toLocaleString("en-IN")}</dd></div>
            <div><dt>Done</dt><dd>{Data.totals.done.toLocaleString("en-IN")}</dd></div>
            <div><dt>First Scores</dt><dd>{Data.totals.done ? Score(Data.totals.points, Data.totals.maxPoints) : "—"}</dd></div>
            <div><dt>Stopped Early</dt><dd>{Data.totals.stoppedEarly}</dd></div>
            <div><dt>Resets</dt><dd>{Data.totals.resets}</dd></div>
          </dl>
          {Filters.start || Filters.end ? <p className="ad-rw-hint">Dates pick rounds by when they were first played, so rounds not played yet are left out.</p> : null}

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2" role="group" aria-label="View">
              <button type="button" aria-pressed={View === "students"} className={`ad-rw-quick ${View === "students" ? "is-on" : ""}`} onClick={() => SetView("students")}>By Student</button>
              <button type="button" aria-pressed={View === "rounds"} className={`ad-rw-quick ${View === "rounds" ? "is-on" : ""}`} onClick={() => SetView("rounds")}>Every Round</button>
            </div>
            {Report.isFetching ? <Loader2 size={16} className="animate-spin text-slate-400" aria-label="Updating" /> : null}
          </div>

          {!Data.totals.rounds ? (
            <div className="ad-rw-empty"><p className="ad-rw-empty-title">No Rounds</p><p>{Filtered ? "Nothing matches these filters." : "No student has a Brain Smart activity yet. They appear once a level is switched on and its activities are approved."}</p></div>
          ) : View === "students" ? (
            <div className="overflow-x-auto">
              <table className="ad-cards w-full table-fixed text-left text-sm">
                <thead>
                  <tr>
                    <th className="w-[24%] px-3 py-2">Student</th>
                    <th className="px-3 py-2">Centre · Teacher</th>
                    <th className="px-3 py-2">Done</th>
                    <th className="px-3 py-2">First Scores</th>
                    <th className="px-3 py-2">Stopped Early</th>
                    <th className="px-3 py-2">Resets</th>
                    <th className="px-3 py-2">Last Played</th>
                  </tr>
                </thead>
                <tbody>
                  {Data.students.map((Row) => (
                    <tr key={Row.studentId} className="border-t border-slate-100 align-middle dark:border-slate-800">
                      <td className="ad-card-title px-3 py-3">
                        <button type="button" className="ad-bs-link text-left" onClick={() => { SetSearchText(Row.studentCode); SetView("rounds"); }} title="See this student's rounds">
                          <span className="ad-rw-name block">{Row.studentName}</span>
                          <span className="ad-rw-sub">{Row.studentCode} · {Row.levelCode}</span>
                        </button>
                      </td>
                      <td data-label="Centre · Teacher" className="px-3 py-3"><span className="ad-rw-sub">{[Row.centre, Row.teacher].filter(Boolean).join(" · ") || "—"}</span></td>
                      <td data-label="Done" className="px-3 py-3 font-bold tabular-nums">{Row.done} / {Row.rounds}</td>
                      <td data-label="First Scores" className="px-3 py-3 font-bold tabular-nums">{Row.done ? Score(Row.points, Row.maxPoints) : "—"}</td>
                      <td data-label="Stopped Early" className="px-3 py-3 tabular-nums">{Row.stoppedEarly || "—"}</td>
                      <td data-label="Resets" className="px-3 py-3 tabular-nums">{Row.resets || "—"}</td>
                      <td data-label="Last Played" className="px-3 py-3 tabular-nums">{IndiaTime(Row.lastPlayedAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="ad-cards w-full table-fixed text-left text-sm">
                  <thead>
                    <tr>
                      <th className="w-[18%] px-3 py-2">Student</th>
                      <th className="w-[12%] px-3 py-2">Where</th>
                      <th className="w-[22%] px-3 py-2">Activity</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2">First Score</th>
                      <th className="px-3 py-2">Played</th>
                      <th className="px-3 py-2">Practice · Resets</th>
                      <th className="w-[96px] px-3 py-2"><span className="sr-only">Open</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {Data.rounds.map((Row) => (
                      <tr key={Row.assignmentId} className="border-t border-slate-100 align-middle dark:border-slate-800">
                        <td className="ad-card-title px-3 py-3"><span className="ad-rw-name block">{Row.studentName}</span><span className="ad-rw-sub">{Row.studentCode}</span></td>
                        <td data-label="Where" className="px-3 py-3"><span className="ad-rw-name block">{Row.levelCode} · L{Row.lessonNumber} · DPS {Row.dpsNumber}</span><span className="ad-rw-sub">{Row.band} {Row.version}</span></td>
                        <td data-label="Activity" className="px-3 py-3"><span className="ad-rw-name block">{Row.title}</span><span className="ad-rw-sub">{Row.skill || ""}</span></td>
                        <td data-label="Status" className="px-3 py-3"><RoundStatus Row={Row} /></td>
                        <td data-label="First Score" className="px-3 py-3 font-bold tabular-nums">{Row.status === "DONE" ? Score(Row.points, Row.maxPoints) : "—"}{Row.status === "DONE" && Row.finishReason && Row.finishReason !== "INTERRUPTED" ? <span className="ad-rw-sub block font-semibold">{HOW[Row.finishReason]}</span> : null}</td>
                        <td data-label="Played" className="px-3 py-3 tabular-nums">{IndiaTime(Row.playedAt)}</td>
                        <td data-label="Practice · Resets" className="px-3 py-3 tabular-nums">{[Row.practiceCount ? Plural(Row.practiceCount, "practice") : "", Row.resets ? Plural(Row.resets, "reset") : ""].filter(Boolean).join(" · ") || "—"}</td>
                        <td className="ad-card-wide px-3 py-3"><button type="button" className="math-role-action-button h-9 px-3" onClick={() => SetOpen({ id: Row.assignmentId, name: Row.studentName })}><Eye size={15} /> Open</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {Data.truncated ? <p className="ad-rw-hint">Showing the first {Plural(Data.rounds.length, "round")}. Narrow the filters, or download the Excel file for all of them.</p> : null}
            </>
          )}
        </>
      )}
      <RoundReviewDialog
        AssignmentId={Open?.id ?? null}
        Name={Open?.name ?? ""}
        QueryKey={["admin", "brain-smart"]}
        Load={getAdminBrainSmartRound}
        ResetRound={resetAdminBrainSmartRound}
        OnChanged={() => Client.invalidateQueries({ queryKey: ["admin", "brain-smart", "report"] })}
        OnClose={() => SetOpen(null)}
        ResetNote="It is kept with the reset."
      />
    </div>
  );
}
