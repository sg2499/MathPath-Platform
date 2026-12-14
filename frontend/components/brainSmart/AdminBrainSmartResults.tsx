"use client";

/* 2026-12-11 (Brain Smart, phase 5): the Results tab of Learning Path ›
   Brain Smart (also Reports › Brain Smart Results). The client's E6: filter
   by centre, level or content level, teacher, student, lesson, dates and
   status; by student or by round; Excel with the activity ID and content
   version. Demo accounts follow the Show Demo switch (E7). Totals use each
   activity's real maximum (D6). */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, CheckCircle2, Download, Eye, Filter, Loader2, Repeat2, RotateCcw, Search, SlidersHorizontal, Square, Star, Users } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { Choices, Section, Tile } from "@/components/brainSmart/AdminBrainSmartUi";
import { RoundReviewDialog } from "@/components/brainSmart/RoundReview";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { apiErrorMessage } from "@/lib/api";
import { formatMathPathDateTimeCompact } from "@/lib/date";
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

const IndiaTime = (Iso: string | null) => formatMathPathDateTimeCompact(Iso);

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
  const [More, SetMore] = useState(false);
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

  const MoreSet = ["centreId", "teacherId", "band", "lesson", "start", "end"].filter((Key) => Filters[Key as keyof BrainSmartReportFilters]).length + (Filters.status && Filters.status !== "ALL" ? 1 : 0);
  const Field = (Label: string, Control: ReactNode, Extra = "") => (
    <label className={`ad-bs-field-card ${Extra}`}>
      <span className="math-label">{Label}</span>
      {Control}
    </label>
  );

  return (
    <div className="ad-bs-stack">
      <Section
        icon={<Filter size={14} />}
        kicker="Brain Smart Results"
        title="Find Rounds"
        text="Every student's Brain Smart rounds and first scores. Practice replays never count, and demo accounts follow the Show Demo switch."
        action={
          <>
            {Filtered ? (
              <button type="button" className="math-role-action-button ad-bs-act" onClick={() => { SetFilters({ status: "ALL" }); SetSearchText(""); }}><RotateCcw size={15} /> Clear Filters</button>
            ) : null}
            <button type="button" className="math-button-primary" onClick={Excel} disabled={Saving || !Data?.totals.rounds} title="A Students sheet and a Rounds sheet, with each activity's ID and content version">
              {Saving ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />} Download Excel
            </button>
          </>
        }
      >
        <div className={`ad-bs-filter-grid ${More ? "is-more" : ""}`}>
          {Field("Student", (
            <span className="relative block">
              <Search className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={17} />
              <input className="math-input pl-11" value={SearchText} onChange={(Event) => SetSearchText(Event.target.value)} placeholder="Name or student ID" aria-label="Search students" />
            </span>
          ), "is-wide")}
          {Field("Level", (
            <select className="math-select" value={Filters.levelId || ""} onChange={(Event) => Set_("levelId")(Event.target.value)}>
              <option value="">All Levels</option>
              {(O?.levels ?? []).map((Row) => <option key={Row.id} value={Row.id}>{Row.code}</option>)}
            </select>
          ))}
          {Field("Status", (
            <select className="math-select" value={Filters.status || "ALL"} onChange={(Event) => Set_("status")(Event.target.value)}>
              {(O?.statuses ?? ["ALL"]).map((Key) => <option key={Key} value={Key}>{STATUS_LABEL[Key] || Key}</option>)}
            </select>
          ))}
          {Field("Centre", (
            <select className="math-select" value={Filters.centreId || ""} onChange={(Event) => Set_("centreId")(Event.target.value)}>
              <option value="">All Centres</option>
              {(O?.centres ?? []).map((Row) => <option key={Row.id} value={Row.id}>{Row.name}</option>)}
            </select>
          ), "is-extra")}
          {Field("Teacher", (
            <select className="math-select" value={Filters.teacherId || ""} onChange={(Event) => Set_("teacherId")(Event.target.value)}>
              <option value="">All Teachers</option>
              {(O?.teachers ?? []).map((Row) => <option key={Row.id} value={Row.id}>{Row.name}</option>)}
            </select>
          ), "is-extra")}
          {Field("Content", (
            <select className="math-select" value={Filters.band || ""} onChange={(Event) => Set_("band")(Event.target.value)}>
              <option value="">All Content</option>
              {(O?.bands ?? []).map((Band) => <option key={Band} value={Band}>{Band}</option>)}
            </select>
          ), "is-extra")}
          {Field("Lesson", (
            <input className="math-input" inputMode="numeric" value={Filters.lesson || ""} onChange={(Event) => Set_("lesson")(Event.target.value.replace(/\D/g, "").slice(0, 3))} placeholder="Any lesson" />
          ), "is-extra")}
          {Field("Played From", <input type="date" className="math-input" value={Filters.start || ""} onChange={(Event) => Set_("start")(Event.target.value)} />, "is-extra")}
          {Field("Played To", <input type="date" className="math-input" value={Filters.end || ""} onChange={(Event) => Set_("end")(Event.target.value)} />, "is-extra")}
        </div>
        <button type="button" className="ad-bs-more-filters" aria-expanded={More} onClick={() => SetMore(!More)}>
          <SlidersHorizontal size={15} aria-hidden="true" /> {More ? "Fewer Filters" : `More Filters${MoreSet ? ` (${MoreSet} set)` : ""}`}
        </button>
        {Filters.start || Filters.end ? <p className="ad-bs-cell-note">Dates pick rounds by when they were first played, so rounds not played yet are left out.</p> : null}
      </Section>

      {Problem ? <ErrorState message={Problem} /> : null}
      {Report.isLoading ? <LoadingState label="Loading" /> : Report.error || !Data ? <ErrorState message={apiErrorMessage(Report.error)} /> : (
        <>
          <div className="pr-ov-tiles ad-bs-kpis" aria-busy={Report.isFetching || undefined}>
            <Tile icon={<Users size={16} />} label="Students" value={Data.totals.students.toLocaleString("en-IN")} note="With a Brain Smart round" />
            <Tile icon={<Square size={16} />} label="Rounds" value={Data.totals.rounds.toLocaleString("en-IN")} note="Unlocked by a DPS" />
            <Tile icon={<CheckCircle2 size={16} />} label="Done" value={Data.totals.done.toLocaleString("en-IN")} note={Data.totals.rounds ? `${Math.round((Data.totals.done / Data.totals.rounds) * 100)}% of rounds` : "None yet"} />
            <Tile icon={<Star size={16} />} label="First Scores" value={Data.totals.done ? Score(Data.totals.points, Data.totals.maxPoints) : "—"} note="Points from first tries" />
            <Tile icon={<BarChart3 size={16} />} label="Stopped Early" value={Data.totals.stoppedEarly.toLocaleString("en-IN")} note="Left before the end" />
            <Tile icon={<Repeat2 size={16} />} label="Resets" value={Data.totals.resets.toLocaleString("en-IN")} note="By a teacher or admin" />
          </div>

          <Section
            icon={<BarChart3 size={14} />}
            kicker="Rounds"
            title={View === "students" ? "By Student" : "Every Round"}
            text={View === "students" ? "One row per student. Pick a name to see their rounds." : "One row per round. Open a round to see the child's answers, or reset it."}
            action={
              <>
                {Report.isFetching ? <Loader2 size={16} className="animate-spin text-slate-400" aria-label="Updating" /> : null}
                <Choices label="View" value={View} onChange={SetView} options={[{ value: "students", label: "By Student" }, { value: "rounds", label: "Every Round" }]} />
              </>
            }
          >
            {!Data.totals.rounds ? (
              <div className="ad-rw-empty"><p className="ad-rw-empty-title">No Rounds</p><p>{Filtered ? "Nothing matches these filters." : "No student has a Brain Smart activity yet. They appear once a level is switched on and its activities are approved."}</p></div>
            ) : View === "students" ? (
              <div className="math-table ad-bs-results-table">
                <table className="ad-cards">
                  <thead>
                    <tr>
                      <th><span className="math-table-header-label">Student</span></th>
                      <th><span className="math-table-header-label">Centre · Teacher</span></th>
                      <th className="pr-center"><span className="math-table-header-label">Done</span></th>
                      <th className="pr-center"><span className="math-table-header-label">First Scores</span></th>
                      <th className="pr-center"><span className="math-table-header-label">Stopped Early</span></th>
                      <th className="pr-center"><span className="math-table-header-label">Resets</span></th>
                      <th><span className="math-table-header-label">Last Played</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {Data.students.map((Row) => (
                      <tr key={Row.studentId}>
                        <td className="ad-card-title">
                          <button type="button" className="ad-bs-link text-left" onClick={() => { SetSearchText(Row.studentCode); SetView("rounds"); }} title="See this student's rounds">
                            <span className="pr-name block">{Row.studentName}</span>
                            <span className="pr-sub">{Row.studentCode} · {Row.levelCode}</span>
                          </button>
                        </td>
                        <td data-label="Centre · Teacher"><span className="pr-sub">{[Row.centre, Row.teacher].filter(Boolean).join(" · ") || "—"}</span></td>
                        <td data-label="Done" className="pr-center ad-bs-num">{Row.done} / {Row.rounds}</td>
                        <td data-label="First Scores" className="pr-center ad-bs-num">{Row.done ? Score(Row.points, Row.maxPoints) : "—"}</td>
                        <td data-label="Stopped Early" className="pr-center ad-bs-num">{Row.stoppedEarly ? <span className="ad-rw-chip is-unlocked">{Row.stoppedEarly}</span> : "—"}</td>
                        <td data-label="Resets" className="pr-center ad-bs-num">{Row.resets || "—"}</td>
                        <td data-label="Last Played" className="ad-bs-nowrap">{IndiaTime(Row.lastPlayedAt)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <>
                <div className="math-table ad-bs-results-table">
                  <table className="ad-cards">
                    <thead>
                      <tr>
                        <th><span className="math-table-header-label">Student</span></th>
                        <th><span className="math-table-header-label">Where</span></th>
                        <th><span className="math-table-header-label">Activity</span></th>
                        <th><span className="math-table-header-label">Status</span></th>
                        <th className="pr-center"><span className="math-table-header-label">First Score</span></th>
                        <th><span className="math-table-header-label">Played</span></th>
                        <th><span className="math-table-header-label">Practice · Resets</span></th>
                        <th><span className="sr-only">Open</span></th>
                      </tr>
                    </thead>
                    <tbody>
                      {Data.rounds.map((Row) => (
                        <tr key={Row.assignmentId}>
                          <td className="ad-card-title"><p className="pr-name">{Row.studentName}</p><p className="pr-sub">{Row.studentCode}</p></td>
                          <td data-label="Where"><p className="pr-name ad-bs-small-name">{Row.levelCode} · Lesson {Row.lessonNumber} · DPS {Row.dpsNumber}</p><p className="pr-sub">{Row.band} · {Row.version}</p></td>
                          <td data-label="Activity"><p className="pr-name ad-bs-small-name">{Row.title}</p><p className="pr-sub">{Row.skill || ""}</p></td>
                          <td data-label="Status"><RoundStatus Row={Row} /></td>
                          <td data-label="First Score" className="pr-center ad-bs-num">{Row.status === "DONE" ? Score(Row.points, Row.maxPoints) : "—"}{Row.status === "DONE" && Row.finishReason && Row.finishReason !== "INTERRUPTED" ? <span className="pr-sub block">{HOW[Row.finishReason]}</span> : null}</td>
                          <td data-label="Played" className="ad-bs-nowrap">{IndiaTime(Row.playedAt)}</td>
                          <td data-label="Practice · Resets">{[Row.practiceCount ? Plural(Row.practiceCount, "practice") : "", Row.resets ? Plural(Row.resets, "reset") : ""].filter(Boolean).join(" · ") || "—"}</td>
                          <td className="ad-card-wide ad-bs-row-end"><button type="button" className="math-role-action-button ad-bs-act" onClick={() => SetOpen({ id: Row.assignmentId, name: Row.studentName })}><Eye size={15} /> Open</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {Data.truncated ? <p className="ad-bs-cell-note">Showing the first {Plural(Data.rounds.length, "round")}. Narrow the filters, or download the Excel file for all of them.</p> : null}
              </>
            )}
          </Section>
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
