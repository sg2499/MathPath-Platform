"use client";

/* 2026-12-11 (Brain Smart, phase 3): Learning Path › Brain Smart for admins.
   Plan: `claude/mathpath-brain-smart-implementation-plan-dec11.md`.

   Levels & Switches: Brain Smart on or off per level, everywhere or for one
   centre (the client's A2), and extra seconds to watch and to answer per
   level (B4). Content Review: nothing reaches a student until it is approved
   (E3); approve, void with a reason, or send back to waiting, one activity,
   a lesson or a whole content level at a time. Preview: any activity as a
   student at a level would get it, with that level's extra time (E5).
   Versions: every imported content version and its review counts.
   Styles: the "brain smart" block in app/admin/admin-elevate.css.

   2026-12-14: laid out like the platform's other admin pages: a hero with
   its tiles, view cards like Performance Reports, and each view built from
   section cards (eyebrow, title, one line), labelled filters and the shared
   table. Levels & Switches is one table; each activity in Content Review has
   one action bar. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Ban,
  BarChart3,
  Brain,
  CheckCircle2,
  ChevronDown,
  Clock3,
  Download,
  Eye,
  Film,
  Layers,
  Loader2,
  MoreHorizontal,
  PencilLine,
  Play,
  Power,
  RotateCcw,
  ShieldCheck,
  SlidersHorizontal,
  Timer,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import type { ReactNode } from "react";
import { useEffect, useMemo, useRef, useState } from "react";

import { AnswerText } from "@/components/brainSmart/AnswerControls";
import { ResultsTab } from "@/components/brainSmart/AdminBrainSmartResults";
import { Choices, Section } from "@/components/brainSmart/AdminBrainSmartUi";
import { PracticeReview } from "@/components/brainSmart/AdminBrainSmartPractice";
import { CorrectDialog, VoidDialog } from "@/components/brainSmart/AdminBrainSmartFixes";
import { VideoLibrary, VideoViewer, useBrainSmartVideos } from "@/components/brainSmart/VideoLibrary";
import { HasVideo } from "@/lib/api/brainSmartStaff";
import { BrainSmartPlayer } from "@/components/brainSmart/BrainSmartPlayer";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { apiErrorMessage } from "@/lib/api";
import { formatMathPathDateTimeCompact } from "@/lib/date";
import {
  approveBrainSmartEverything,
  downloadBrainSmartRegister,
  getBrainSmartOverview,
  getBrainSmartWaitingEverywhere,
  getBrainSmartPreview,
  getBrainSmartReviewGrid,
  getBrainSmartReviewLesson,
  reviewBrainSmart,
  saveBrainSmartSetting,
  type BrainSmartAdminLevel,
  type BrainSmartOverview,
  type BrainSmartPreview,
  type BrainSmartReviewItem,
  type BrainSmartReviewStatus,
} from "@/lib/api/brainSmartAdmin";
import { saveBlob } from "@/lib/api/payments";
import { Plural } from "@/lib/plural";
import { RoundLength } from "@/lib/brainSmartTime";

type Tab = "results" | "levels" | "review" | "preview" | "videos" | "versions";
const TABS: Tab[] = ["results", "levels", "review", "preview", "videos", "versions"];
const KEY = ["admin", "brain-smart"] as const;
const SHEETS = [1, 2, 3, 4, 5];
const ANSWER_TEXT: Record<string, string> = {
  integer: "number answer",
  single_choice: "choice answer",
  ordered_tokens: "order answer",
  short_text: "short answer",
};

/** "recipe-recall" → "Recipe recall". */
function FormatText(Format: string) {
  if (Format === "az-quiz") return "A to Z quiz";
  const Text = String(Format || "").replace(/[-_]+/g, " ").trim();
  return Text ? Text[0].toUpperCase() + Text.slice(1) : "Activity";
}
const STATUS_TEXT: Record<BrainSmartReviewStatus, string> = { PENDING: "Waiting", APPROVED: "Approved", VOID: "Void" };

const IndiaTime = (Iso: string | null) => (Iso ? formatMathPathDateTimeCompact(Iso) : "");

// ---------- small pieces -------------------------------------------------------------

function Metric({ label, value, icon, onClick }: { label: string; value: number | string; icon: ReactNode; onClick?: () => void }) {
  const Body = (
    <>
      <div className="math-teacher-icon-chip relative z-10">{icon}</div>
      <p className="relative z-10">{label}</p>
      <p className="relative z-10">{value}</p>
    </>
  );
  return onClick ? (
    <button type="button" onClick={onClick} className="math-teacher-light-metric-card ad-bday-tile relative overflow-hidden rounded-[22px] border p-4 text-left">{Body}</button>
  ) : (
    <div className="math-teacher-light-metric-card relative overflow-hidden rounded-[22px] border p-4">{Body}</div>
  );
}

function StatusChip({ status }: { status: BrainSmartReviewStatus }) {
  const Tone = status === "APPROVED" ? "is-collected" : status === "VOID" ? "is-rejected" : "is-unlocked";
  return <span className={`ad-rw-chip ${Tone}`}>{STATUS_TEXT[status]}</span>;
}

function useOverview() {
  return useQuery({ queryKey: [...KEY, "overview"], queryFn: getBrainSmartOverview, staleTime: 10_000 });
}

function useInvalidate() {
  const Client = useQueryClient();
  return () => Client.invalidateQueries({ queryKey: KEY });
}

// ---------- Levels & Switches -----------------------------------------------------------

type Ask = { title: string; message: string; confirmLabel: string; run: () => void } | null;

function LevelsTab({ onReview }: { onReview: (Band: string) => void }) {
  const Overview = useOverview();
  const Client = useQueryClient();
  const [Asking, SetAsking] = useState<Ask>(null);
  const [Problem, SetProblem] = useState<string | null>(null);
  const Save = useMutation({
    mutationFn: saveBrainSmartSetting,
    onSuccess: (Data) => {
      SetProblem(null);
      Client.setQueryData([...KEY, "overview"], Data);
    },
    onError: (Error_) => SetProblem(apiErrorMessage(Error_)),
  });

  if (Overview.isLoading) return <LoadingState label="Loading" />;
  if (Overview.error || !Overview.data) return <ErrorState message={apiErrorMessage(Overview.error)} />;
  const Data = Overview.data;

  function SwitchLevel(Level: BrainSmartAdminLevel, On: boolean) {
    if (!On) {
      SetAsking({
        title: `Pause Brain Smart For ${Level.levelCode}?`,
        message: "Students at this level stop getting new activities and can't start one. Scores already earned stay. Centres you switched on separately stay on.",
        confirmLabel: "Pause",
        run: () => Save.mutate({ levelId: Level.levelId, enabled: false }),
      });
      return;
    }
    const Approved = Level.bands.reduce((Sum, Band) => Sum + Band.approvedSlots, 0);
    const Notes = [
      "From now on, each student at this level gets a Brain Smart activity after each DPS they submit.",
      Level.checkFirst ? `Check first: ${Level.checkFirst}` : "",
      Approved ? "" : "No activity for this level is approved yet, so students will see nothing until you approve some in Content Review.",
    ].filter(Boolean);
    SetAsking({
      title: `Switch On Brain Smart For ${Level.levelCode}?`,
      message: Notes.join(" "),
      confirmLabel: "Switch On",
      run: () => Save.mutate({ levelId: Level.levelId, enabled: true }),
    });
  }

  const OnCount = Data.levels.filter((Level) => Level.enabled).length;
  return (
    <Section
      icon={<Power size={14} />}
      kicker="Switches"
      title="Levels & Switches"
      text={<>Switch Brain Smart on for a level everywhere, or set a centre on its own: a centre&apos;s choice wins over the level&apos;s. Extra seconds give children at that level more time to watch and to answer, for activities they get from now on; ones already given keep their time.</>}
      action={<span className="ad-rw-chip is-ready">{OnCount} of {Plural(Data.levels.length, "level")} on everywhere</span>}
    >
      {Problem ? <ErrorState message={Problem} /> : null}
      <div className="math-table ad-bs-levels-table">
        <table className="ad-cards">
          <thead>
            <tr>
              <th><span className="math-table-header-label">Level</span></th>
              <th><span className="math-table-header-label">Content</span></th>
              <th><span className="math-table-header-label">Brain Smart</span></th>
              <th><span className="math-table-header-label">Centres</span></th>
              <th><span className="math-table-header-label">Extra Time</span></th>
            </tr>
          </thead>
          <tbody>
            {Data.levels.map((Level) => (
              <LevelRow
                key={Level.levelId}
                Level={Level}
                Overview={Data}
                Busy={Save.isPending}
                OnSwitch={(On) => SwitchLevel(Level, On)}
                OnCentre={(CentreId, Value) => Save.mutate({ levelId: Level.levelId, centreId: CentreId, enabled: Value })}
                OnExtra={(Watch, Answer) => Save.mutate({ levelId: Level.levelId, extraWatchSeconds: Watch, extraAnswerSeconds: Answer })}
                OnBand={(Band, On) => Save.mutate({ levelId: Level.levelId, band: Band, bandEnabled: On })}
                OnReview={onReview}
              />
            ))}
          </tbody>
        </table>
      </div>
      <ConfirmDialog
        open={Boolean(Asking)}
        title={Asking?.title || ""}
        message={Asking?.message || ""}
        confirmLabel={Asking?.confirmLabel}
        onCancel={() => SetAsking(null)}
        onConfirm={() => {
          Asking?.run();
          SetAsking(null);
        }}
      />
    </Section>
  );
}

function LevelRow({
  Level,
  Overview,
  Busy,
  OnSwitch,
  OnCentre,
  OnExtra,
  OnBand,
  OnReview,
}: {
  Level: BrainSmartAdminLevel;
  Overview: BrainSmartOverview;
  Busy: boolean;
  OnSwitch: (On: boolean) => void;
  OnCentre: (CentreId: string, Value: boolean | null) => void;
  OnExtra: (Watch: number, Answer: number) => void;
  OnBand: (Band: string, On: boolean) => void;
  OnReview: (Band: string) => void;
}) {
  const [Watch, SetWatch] = useState(String(Level.extraWatchSeconds));
  const [Answer, SetAnswer] = useState(String(Level.extraAnswerSeconds));
  const OwnCentres = Object.keys(Level.centres).length;
  const [ShowCentres, SetShowCentres] = useState(OwnCentres > 0);
  useEffect(() => {
    SetWatch(String(Level.extraWatchSeconds));
    SetAnswer(String(Level.extraAnswerSeconds));
  }, [Level.extraWatchSeconds, Level.extraAnswerSeconds]);
  const Max = Overview.maxExtraSeconds;
  const Valid = (Text: string) => /^\d{1,2}$/.test(Text) && Number(Text) <= Max;
  const Dirty = Watch !== String(Level.extraWatchSeconds) || Answer !== String(Level.extraAnswerSeconds);
  const Slots = Level.lessonCount * SHEETS.length;
  const Live = Level.enabled || Object.values(Level.centres).some(Boolean);
  const Gaps = Live && Slots && Level.bands.length === 1 && Level.bands[0].approvedSlots < Slots;

  return (
    <>
      <tr className={`ad-bs-level-row ${Level.enabled ? "is-on" : ""}`}>
        <td className="ad-card-title">
          <p className="pr-name">{Level.levelCode}</p>
          <p className="pr-sub">{Level.levelName} · {Plural(Level.lessonCount, "lesson")}</p>
          {Level.checkFirst ? <p className="ad-bs-warn-line"><AlertTriangle size={13} aria-hidden="true" /> <span><b>Check first.</b> {Level.checkFirst}</span></p> : null}
        </td>
        <td data-label="Content">
          <div className="ad-bs-band-list">
            {Level.bands.map((Band) => (
              <div key={Band.band} className="ad-bs-band-item">
                <button type="button" className={`ad-bs-band-chip ${Band.switchable && Band.enabled === false ? "is-off" : ""}`} onClick={() => OnReview(Band.band)} title="Open in Content Review">
                  <b>{Band.label && Band.label !== Band.band ? Band.label : Band.band}</b>
                  <span>{Band.label && Band.label !== Band.band ? `${Band.band} content · ` : ""}{Band.lessons === "all" ? "All lessons" : `Lessons ${Band.lessons}`}</span>
                  <i className={Band.approvedSlots ? "" : "is-none"}>{Band.approvedSlots ? `${Band.approvedSlots} approved` : "None approved"}</i>
                </button>
                {Band.switchable ? (
                  <button
                    type="button"
                    role="switch"
                    aria-checked={Band.enabled !== false}
                    aria-label={`${Band.band} (lessons ${Band.lessons}) on or off`}
                    className={`ad-bs-switch ad-bs-band-switch ${Band.enabled !== false ? "is-on" : ""}`}
                    disabled={Busy}
                    onClick={() => OnBand(Band.band, Band.enabled === false)}
                  >
                    <span className="ad-bs-switch-knob" aria-hidden="true" />
                    <span>{Band.enabled !== false ? "On" : "Off"}</span>
                  </button>
                ) : null}
              </div>
            ))}
          </div>
          {Gaps ? <p className="ad-bs-cell-note">{Plural(Slots, "DPS", "DPS")} in all; a DPS without an approved activity has no Brain Smart.</p> : null}
        </td>
        <td data-label="Brain Smart">
          <button
            type="button"
            role="switch"
            aria-checked={Level.enabled}
            aria-label={`Brain Smart for ${Level.levelCode} everywhere`}
            className={`ad-bs-switch ${Level.enabled ? "is-on" : ""}`}
            disabled={Busy}
            onClick={() => OnSwitch(!Level.enabled)}
          >
            <span className="ad-bs-switch-knob" aria-hidden="true" />
            <span>{Level.enabled ? "On everywhere" : "Off"}</span>
          </button>
        </td>
        <td data-label="Centres">
          <button type="button" className="ad-bs-centres-toggle" aria-expanded={ShowCentres} onClick={() => SetShowCentres(!ShowCentres)}>
            <span>{OwnCentres ? `${Plural(OwnCentres, "centre")} set on their own` : "All follow the level"}</span>
            <ChevronDown size={15} aria-hidden="true" />
          </button>
        </td>
        <td data-label="Extra Time">
          <form
            className="ad-bs-extra"
            onSubmit={(Event) => {
              Event.preventDefault();
              if (Dirty && Valid(Watch) && Valid(Answer)) OnExtra(Number(Watch), Number(Answer));
            }}
          >
            <label className="ad-bs-extra-field">
              <span>Watch</span>
              <span className="ad-bs-seconds">
                <input className="math-input" inputMode="numeric" value={Watch} onChange={(Event) => SetWatch(Event.target.value.replace(/\D/g, "").slice(0, 2))} aria-label={`Extra seconds to watch for ${Level.levelCode}`} />
                <span>s</span>
              </span>
            </label>
            <label className="ad-bs-extra-field">
              <span>Answer</span>
              <span className="ad-bs-seconds">
                <input className="math-input" inputMode="numeric" value={Answer} onChange={(Event) => SetAnswer(Event.target.value.replace(/\D/g, "").slice(0, 2))} aria-label={`Extra seconds to answer for ${Level.levelCode}`} />
                <span>s</span>
              </span>
            </label>
            {Dirty ? (
              <button type="submit" className="math-button-primary ad-bs-extra-save" disabled={Busy || !Valid(Watch) || !Valid(Answer)}><Timer size={15} /> Save</button>
            ) : null}
            {Dirty && (!Valid(Watch) || !Valid(Answer)) ? <span className="ad-bs-cell-note basis-full">Up to {Max} seconds each.</span> : null}
          </form>
        </td>
      </tr>
      {ShowCentres ? (
        <tr className="ad-bs-centres-row">
          <td colSpan={5} className="ad-card-wide">
            <div className="ad-bs-centre-list">
              {Overview.centres.map((Centre) => {
                const Own = Level.centres[Centre.centreId];
                const Value = Own === undefined ? "follow" : Own ? "on" : "off";
                return (
                  <label key={Centre.centreId} className="ad-bs-centre">
                    <span className="min-w-0">
                      <span className="pr-name block truncate">{Centre.name}</span>
                      <span className="pr-sub">{Value === "follow" ? `Follows ${Level.levelCode}: ${Level.enabled ? "on" : "off"}` : `Set here: ${Value}`}</span>
                    </span>
                    <select
                      className="math-select ad-bs-centre-select"
                      value={Value}
                      disabled={Busy}
                      aria-label={`Brain Smart for ${Level.levelCode} at ${Centre.name}`}
                      onChange={(Event) => OnCentre(Centre.centreId, Event.target.value === "follow" ? null : Event.target.value === "on")}
                    >
                      <option value="follow">Follow level</option>
                      <option value="on">On</option>
                      <option value="off">Off</option>
                    </select>
                  </label>
                );
              })}
            </div>
          </td>
        </tr>
      ) : null}
    </>
  );
}

// ---------- Content Review -----------------------------------------------------------

function ReviewTab({ band, onBand, onPreview }: { band: string; onBand: (Band: string) => void; onPreview: (ItemId: string) => void }) {
  const Overview = useOverview();
  const Invalidate = useInvalidate();
  const [Version, SetVersion] = useState<string>("");
  const [Lesson, SetLesson] = useState<number | null>(null);
  const [Asking, SetAsking] = useState<Ask>(null);
  const [Voiding, SetVoiding] = useState<BrainSmartReviewItem | null>(null);
  const [Correcting, SetCorrecting] = useState<BrainSmartReviewItem | null>(null);
  const [Notice, SetNotice] = useState<string | null>(null);
  const [Problem, SetProblem] = useState<string | null>(null);
  const [What, SetWhat] = useState<"activities" | "practice">("activities");

  const Versions = Overview.data?.versions ?? [];
  const Current = Version || Versions[0]?.version || "";
  const Grid = useQuery({
    queryKey: [...KEY, "grid", band, Current],
    queryFn: () => getBrainSmartReviewGrid(band, Current),
    enabled: Boolean(band && Current),
  });
  const Items = useQuery({
    queryKey: [...KEY, "lesson", band, Current, Lesson],
    queryFn: () => getBrainSmartReviewLesson(band, Lesson as number, Current),
    enabled: Boolean(band && Current && Lesson),
  });
  useEffect(() => SetLesson(null), [band, Current]);

  const Review = useMutation({
    mutationFn: reviewBrainSmart,
    onSuccess: (Data, Body) => {
      SetProblem(null);
      SetNotice(Data.changed ? `${Plural(Data.changed, "activity", "activities")} marked ${STATUS_TEXT[Body.status].toLowerCase()}.` : "Nothing to change.");
      Invalidate();
    },
    onError: (Error_) => SetProblem(apiErrorMessage(Error_)),
  });

  const Everything = useMutation({
    mutationFn: approveBrainSmartEverything,
    onSuccess: (Data) => {
      SetProblem(null);
      SetNotice(Data.activities || Data.practice
        ? `Approved ${Plural(Data.activities, "activity", "activities")} and ${Plural(Data.practice, "practice question")} across every content level (${Data.version}).`
        : "Nothing was waiting: everything is already approved or void.");
      Invalidate();
    },
    onError: (Error_) => SetProblem(apiErrorMessage(Error_)),
  });
  const [Counting, SetCounting] = useState(false);
  async function AskEverything() {
    SetCounting(true);
    SetProblem(null);
    try {
      const Waiting = await getBrainSmartWaitingEverywhere(Current);
      if (!Waiting.activities && !Waiting.practice) {
        SetNotice("Nothing is waiting: every activity and practice question is already approved or void.");
        return;
      }
      const Levels = Waiting.bands.map((Row) => Row.band).join(", ");
      SetAsking({
        title: "Approve Everything?",
        message: `${Plural(Waiting.activities, "waiting activity", "waiting activities")} across every content level and lesson (${Levels}) and ${Plural(Waiting.practice, "waiting practice question")} in ${Waiting.version} will be approved. They reach students at levels where Brain Smart is switched on. Voided ones stay void, and each approval is recorded.`,
        confirmLabel: "Approve Everything",
        run: () => Everything.mutate({ version: Waiting.version, practice: true }),
      });
    } catch (Error_) {
      SetProblem(apiErrorMessage(Error_));
    } finally {
      SetCounting(false);
    }
  }

  const Totals = useMemo(() => {
    const Rows = Grid.data?.lessons ?? [];
    return Rows.reduce((All, Row) => ({ approved: All.approved + Row.approved, pending: All.pending + Row.pending, void: All.void + Row.void, total: All.total + Row.total }), { approved: 0, pending: 0, void: 0, total: 0 });
  }, [Grid.data]);

  if (Overview.isLoading) return <LoadingState label="Loading" />;
  if (Overview.error || !Overview.data) return <ErrorState message={apiErrorMessage(Overview.error)} />;

  const LessonItems = Items.data?.items ?? [];
  return (
    <div className="ad-bs-stack">
      <Section
        icon={<ShieldCheck size={14} />}
        kicker="Content Review"
        title={What === "practice" ? "Practice Library" : "Activities"}
        text={What === "practice"
          ? "A to Z and science questions, untimed and never scored. Only approved questions reach students: check each answer, hint and explanation."
          : "Only approved activities reach students. Open a lesson to check each DPS's activity, answer and explanation, then approve it, or void it with a reason so it is never used."}
        action={
          <>
          <button
            type="button"
            className="math-role-action-button ad-bs-act"
            disabled={Counting || Everything.isPending || Review.isPending}
            onClick={AskEverything}
            title="Every waiting activity in every content level and lesson, and every waiting practice question"
          >
            {Counting || Everything.isPending ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />} Approve Everything
          </button>
          {What === "activities" && Totals.pending ? (
            <button
              type="button"
              className="math-button-primary"
              disabled={Review.isPending}
              onClick={() =>
                SetAsking({
                  title: `Approve All Of ${band}?`,
                  message: `${Plural(Totals.pending, "waiting activity", "waiting activities")} in ${band} (${Current}) will be approved and can reach students at levels where Brain Smart is on. Voided ones stay void.`,
                  confirmLabel: "Approve All",
                  run: () => Review.mutate({ status: "APPROVED", version: Current, band }),
                })
              }
            >
              <ShieldCheck size={16} /> Approve All In {band}
            </button>
          ) : null}
          </>
        }
      >
        <div className="ad-bs-toolbar">
          <div className="ad-bs-toolbar-field">
            <span className="math-label">Review</span>
            <Choices label="What to review" value={What} onChange={SetWhat} options={[{ value: "activities", label: "Activities" }, { value: "practice", label: "Practice library" }]} />
          </div>
          <div className="ad-bs-toolbar-field ad-bs-toolbar-grow">
            <span className="math-label">Content level</span>
            <Choices label="Content level" value={band} onChange={onBand} options={Overview.data.bands.map((Band) => ({ value: Band, label: Band }))} />
          </div>
          {What === "practice" ? null : (
            <div className="ad-bs-toolbar-field">
              <span className="math-label">Version</span>
              {Versions.length > 1 ? (
                <select className="math-select ad-bs-version" value={Current} onChange={(Event) => SetVersion(Event.target.value)} aria-label="Content version">
                  {Versions.map((Row) => <option key={Row.version} value={Row.version}>{Row.version}</option>)}
                </select>
              ) : (
                <span className="ad-bs-version-text">{Current || "—"}</span>
              )}
            </div>
          )}
        </div>

        {Notice ? <p className="ad-rw-notice is-good" role="status"><CheckCircle2 size={16} aria-hidden="true" /> {Notice}</p> : null}
        {Problem ? <ErrorState message={Problem} /> : null}
        {What === "practice" ? <PracticeReview band={band} /> : (
          <>
            {Grid.isLoading ? <LoadingState label="Loading" /> : Grid.error ? <ErrorState message={apiErrorMessage(Grid.error)} /> : (
              <>
                <div className="ad-bs-counts">
                  <span className="ad-rw-chip is-plain">{band} · {Plural(Totals.total, "activity", "activities")}</span>
                  <span className="ad-rw-chip is-collected">{Totals.approved.toLocaleString("en-IN")} approved</span>
                  <span className="ad-rw-chip is-unlocked">{Totals.pending.toLocaleString("en-IN")} waiting</span>
                  {Totals.void ? <span className="ad-rw-chip is-rejected">{Totals.void} void</span> : null}
                </div>
                <ol className="ad-bs-grid" aria-label={`${band} lessons`}>
                  {(Grid.data?.lessons ?? []).map((Row) => {
                    const State = Row.approved === Row.total ? "is-done" : Row.approved ? "is-part" : "";
                    return (
                      <li key={Row.lessonNumber}>
                        <button
                          type="button"
                          className={`ad-bs-cell ${State} ${Lesson === Row.lessonNumber ? "is-open" : ""}`}
                          aria-pressed={Lesson === Row.lessonNumber}
                          aria-label={`Lesson ${Row.lessonNumber}: ${Row.approved} of ${Row.total} approved${Row.void ? `, ${Row.void} void` : ""}`}
                          onClick={() => SetLesson(Lesson === Row.lessonNumber ? null : Row.lessonNumber)}
                        >
                          <span className="ad-bs-cell-num">{Row.lessonNumber}</span>
                          <span className="ad-bs-cell-count">{Row.approved}/{Row.total}</span>
                          {Row.void ? <span className="ad-bs-cell-void" title={`${Row.void} void`}>{Row.void}</span> : null}
                        </button>
                      </li>
                    );
                  })}
                </ol>
                <p className="ad-bs-legend">
                  <span><i className="is-done" /> All approved</span>
                  <span><i className="is-part" /> Some approved</span>
                  <span><i /> None approved</span>
                  <span><i className="is-void" /> Has a void</span>
                  <span className="ad-bs-legend-tip">Pick a lesson to check its activities.</span>
                </p>
              </>
            )}
          </>
        )}
      </Section>

      {What === "activities" && Lesson ? (
        <Section
          icon={<Brain size={14} />}
          kicker={`${band} · Lesson ${Lesson}`}
          title={`Lesson ${Lesson} Activities`}
          text="One activity per DPS. Preview plays it as a student sees it."
          action={
            LessonItems.some((Item) => Item.reviewStatus === "PENDING") ? (
              <button
                type="button"
                className="math-button-primary"
                disabled={Review.isPending}
                onClick={() => Review.mutate({ status: "APPROVED", version: Current, band, lessons: [Lesson] })}
              >
                <ShieldCheck size={16} /> Approve This Lesson
              </button>
            ) : null
          }
        >
          {Items.isLoading ? <LoadingState label="Loading" /> : Items.error ? <ErrorState message={apiErrorMessage(Items.error)} /> : (
            <div className="ad-bs-items">
              {LessonItems.map((Item) => (
                <ReviewItem
                  key={Item.itemId}
                  Item={Item}
                  Busy={Review.isPending}
                  OnApprove={() => Review.mutate({ status: "APPROVED", itemIds: [Item.itemId] })}
                  OnPending={() => Review.mutate({ status: "PENDING", itemIds: [Item.itemId] })}
                  OnVoid={() => SetVoiding(Item)}
                  OnCorrect={() => SetCorrecting(Item)}
                  OnPreview={() => onPreview(Item.itemId)}
                />
              ))}
            </div>
          )}
        </Section>
      ) : null}

      <CorrectDialog item={Correcting} onClose={() => SetCorrecting(null)} />
      <VoidDialog
        item={Voiding}
        busy={Review.isPending}
        onClose={() => SetVoiding(null)}
        onVoid={(Note) => Review.mutate({ status: "VOID", note: Note, itemIds: [Voiding!.itemId] }, { onSuccess: () => SetVoiding(null) })}
      />
      <ConfirmDialog
        open={Boolean(Asking)}
        title={Asking?.title || ""}
        message={Asking?.message || ""}
        confirmLabel={Asking?.confirmLabel}
        onCancel={() => SetAsking(null)}
        onConfirm={() => {
          Asking?.run();
          SetAsking(null);
        }}
      />
    </div>
  );
}

/** A small menu for the less common actions, so each card keeps one row of buttons. */
function MoreMenu({ children, label }: { children: ReactNode; label: string }) {
  const [Open, SetOpen] = useState(false);
  const Root = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!Open) return;
    const Away = (Event: MouseEvent) => { if (Root.current && !Root.current.contains(Event.target as Node)) SetOpen(false); };
    const Key = (Event: KeyboardEvent) => { if (Event.key === "Escape") SetOpen(false); };
    document.addEventListener("mousedown", Away);
    document.addEventListener("keydown", Key);
    return () => {
      document.removeEventListener("mousedown", Away);
      document.removeEventListener("keydown", Key);
    };
  }, [Open]);
  return (
    <div ref={Root} className="ad-bs-more">
      <button type="button" className="math-role-action-button ad-bs-act ad-bs-more-button" aria-haspopup="menu" aria-expanded={Open} aria-label={label} title={label} onClick={() => SetOpen(!Open)}>
        <MoreHorizontal size={16} aria-hidden="true" />
      </button>
      <div className="ad-bs-more-list" role="menu" hidden={!Open} onClick={() => SetOpen(false)}>{children}</div>
    </div>
  );
}

function ReviewItem({ Item, Busy, OnApprove, OnPending, OnVoid, OnCorrect, OnPreview }: { Item: BrainSmartReviewItem; Busy: boolean; OnApprove: () => void; OnPending: () => void; OnVoid: () => void; OnCorrect: () => void; OnPreview: () => void }) {
  const Videos = useBrainSmartVideos();
  const [Watching, SetWatching] = useState(false);
  const HasClip = HasVideo(Videos.data, Item.band, Item.lessonNumber, Item.sheet, Item.format);
  const Kinds = Array.from(new Set(Item.fields.map((Field) => ANSWER_TEXT[Field.type] || Field.type))).join(", ");
  return (
    <article className={`ad-bs-item is-${Item.reviewStatus.toLowerCase()}`}>
      <header className="ad-bs-item-head">
        <span className="ad-bs-dps">DPS {Item.sheet}</span>
        <div className="min-w-0 flex-1">
          <p className="pr-name ad-bs-item-title">{Item.title}</p>
          <p className="pr-sub">{Item.skill || FormatText(Item.format)}</p>
        </div>
        <StatusChip status={Item.reviewStatus} />
      </header>
      <ul className="ad-bs-facts" aria-label="About this activity">
        <li>{FormatText(Item.format)}</li>
        <li>{Kinds}</li>
        <li><Clock3 size={12} aria-hidden="true" /> {RoundLength(Item.durationSeconds)} · {RoundLength(Item.answerSeconds)} to answer</li>
        <li>{Plural(Item.maxPoints, "point")}</li>
      </ul>
      {Item.intro ? <p className="ad-bs-item-intro">{Item.intro}</p> : null}
      <dl className="ad-bs-answers">
        {Item.fields.map((Field) => (
          <div key={Field.id}>
            <dt>{Field.prompt}</dt>
            <dd><CheckCircle2 size={14} aria-hidden="true" /> {AnswerText(Field, Item.answers[Field.id])}</dd>
          </div>
        ))}
      </dl>
      {Item.feedback ? <p className="ad-bs-feedback"><b>Explanation:</b> {Item.feedback}</p> : null}
      {Item.reviewStatus !== "PENDING" && (Item.reviewedBy || Item.reviewNote) ? (
        <p className="ad-bs-cell-note">
          {STATUS_TEXT[Item.reviewStatus]}{Item.reviewedBy ? ` by ${Item.reviewedBy}` : ""}{Item.reviewedAt ? `, ${IndiaTime(Item.reviewedAt)}` : ""}{Item.reviewNote ? `. Reason: ${Item.reviewNote}` : ""}
        </p>
      ) : null}
      <footer className="ad-bs-item-actions">
        {Item.reviewStatus !== "APPROVED" ? <button type="button" className="math-button-primary ad-bs-act" disabled={Busy} onClick={OnApprove}><ShieldCheck size={15} /> Approve</button> : null}
        <button type="button" className="math-role-action-button ad-bs-act" onClick={OnPreview}><Play size={15} /> Preview</button>
        <button type="button" className="math-role-action-button ad-bs-act" disabled={Busy} onClick={OnCorrect}><PencilLine size={15} /> Correct</button>
        <button type="button" className="math-role-action-button ad-bs-act" disabled={Busy} onClick={OnVoid}><Ban size={15} /> {Item.reviewStatus === "VOID" ? "Withdraw" : "Void"}</button>
        {HasClip || Item.reviewStatus !== "PENDING" ? (
          <MoreMenu label={`More for DPS ${Item.sheet}`}>
            {HasClip ? <button type="button" role="menuitem" onClick={() => SetWatching(true)}><Film size={15} aria-hidden="true" /> Watch the pack&apos;s video</button> : null}
            {Item.reviewStatus !== "PENDING" ? <button type="button" role="menuitem" disabled={Busy} onClick={OnPending}><RotateCcw size={15} aria-hidden="true" /> Back To Waiting</button> : null}
          </MoreMenu>
        ) : null}
      </footer>
      {Watching ? (
        <VideoViewer
          Clips={[{ Band: Item.band, Lesson: Item.lessonNumber, Sheet: Item.sheet, Title: Item.title, Meta: `${Item.band} · Lesson ${Item.lessonNumber} · DPS ${Item.sheet}` }]}
          OnClose={() => SetWatching(false)}
        />
      ) : null}
    </article>
  );
}

// ---------- Preview -----------------------------------------------------------------

function PreviewTab({ onPlay }: { onPlay: (Data: BrainSmartPreview) => void }) {
  const Overview = useOverview();
  const Levels = Overview.data?.levels ?? [];
  const [LevelId, SetLevelId] = useState("");
  const [Lesson, SetLesson] = useState("1");
  const [Sheet, SetSheet] = useState(1);
  const [Problem, SetProblem] = useState<string | null>(null);
  const [Loading, SetLoading] = useState(false);
  const Level = Levels.find((Row) => Row.levelId === LevelId) || Levels[0];
  const LessonCount = Math.max(1, Level?.lessonCount || 40);

  async function Open(Event: React.FormEvent) {
    Event.preventDefault();
    if (!Level) return;
    SetLoading(true);
    SetProblem(null);
    try {
      onPlay(await getBrainSmartPreview({ levelId: Level.levelId, lesson: Number(Lesson), sheet: Sheet }));
    } catch (Error_) {
      SetProblem(apiErrorMessage(Error_));
    } finally {
      SetLoading(false);
    }
  }

  if (Overview.isLoading) return <LoadingState label="Loading" />;
  if (Overview.error) return <ErrorState message={apiErrorMessage(Overview.error)} />;

  return (
    <Section
      icon={<Eye size={14} />}
      kicker="Preview"
      title="Preview As A Student"
      text="Play the activity a student at a level gets after a DPS, exactly as they would see it, full screen and with that level's extra time. It shows the approved activity, or the waiting one if none is approved yet. Nothing is saved."
    >
      <form className="ad-bs-preview-form" onSubmit={Open}>
        <label className="ad-bs-field-card">
          <span className="math-label">Level</span>
          <select className="math-select" value={Level?.levelId || ""} onChange={(Event) => SetLevelId(Event.target.value)}>
            {Levels.map((Row) => <option key={Row.levelId} value={Row.levelId}>{Row.levelCode} · {Row.levelName}</option>)}
          </select>
        </label>
        <label className="ad-bs-field-card">
          <span className="math-label">Lesson</span>
          <select className="math-select" value={Lesson} onChange={(Event) => SetLesson(Event.target.value)}>
            {Array.from({ length: LessonCount }, (_, Index) => Index + 1).map((Number_) => <option key={Number_} value={Number_}>Lesson {Number_}</option>)}
          </select>
        </label>
        <div className="ad-bs-field-card">
          <span className="math-label">DPS</span>
          <Choices label="DPS" value={String(Sheet)} onChange={(Next) => SetSheet(Number(Next))} options={SHEETS.map((Number_) => ({ value: String(Number_), label: String(Number_) }))} />
        </div>
        <button type="submit" className="math-button-primary ad-bs-preview-go" disabled={Loading || !Level}>
          {Loading ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />} Preview
        </button>
      </form>
      {Level && (Level.extraWatchSeconds || Level.extraAnswerSeconds) ? (
        <p className="ad-rw-notice"><Timer size={16} aria-hidden="true" /> {Level.levelCode} has extra time: {Level.extraWatchSeconds} s to watch, {Level.extraAnswerSeconds} s to answer. The preview includes it.</p>
      ) : null}
      {Problem ? <ErrorState message={Problem} /> : null}
    </Section>
  );
}

// ---------- Versions -----------------------------------------------------------------

function VersionsTab() {
  const Overview = useOverview();
  const [Saving, SetSaving] = useState<string | null>(null);
  const [Problem, SetProblem] = useState<string | null>(null);
  if (Overview.isLoading) return <LoadingState label="Loading" />;
  if (Overview.error || !Overview.data) return <ErrorState message={apiErrorMessage(Overview.error)} />;
  const Rows = Overview.data.versions;
  async function Register(Version: string) {
    SetSaving(Version);
    SetProblem(null);
    try {
      saveBlob(await downloadBrainSmartRegister(Version), `MathPath Brain Smart Review Register ${Version}.xlsx`);
    } catch (Error_) {
      SetProblem(apiErrorMessage(Error_));
    } finally {
      SetSaving(null);
    }
  }
  return (
    <Section
      icon={<Layers size={14} />}
      kicker="Versions"
      title="Content Versions"
      text="Each content pack is imported as a version with every activity waiting for review. New activities come from the newest approved version; an activity a student already has stays as it was given. The review register lists every activity and practice question of a version, with its answer and who approved it, and when."
    >
      {Problem ? <ErrorState message={Problem} /> : null}
      <div className="math-table ad-bs-versions-table">
        <table className="ad-cards">
          <thead>
            <tr>
              <th><span className="math-table-header-label">Version</span></th>
              <th><span className="math-table-header-label">Imported</span></th>
              <th className="pr-center"><span className="math-table-header-label">Activities</span></th>
              <th className="pr-center"><span className="math-table-header-label">Approved</span></th>
              <th className="pr-center"><span className="math-table-header-label">Waiting</span></th>
              <th className="pr-center"><span className="math-table-header-label">Void</span></th>
              <th><span className="sr-only">Review register</span></th>
            </tr>
          </thead>
          <tbody>
            {Rows.map((Row, Index) => (
              <tr key={Row.version}>
                <td className="ad-card-title">
                  <p className="pr-name">{Row.version}</p>
                  <p className="pr-sub">{Index === 0 ? "Newest" : "Earlier"} · schema {Row.schemaVersion}</p>
                </td>
                <td data-label="Imported" className="ad-bs-nowrap">{IndiaTime(Row.importedAt)}</td>
                <td data-label="Activities" className="pr-center ad-bs-num">{Row.items.toLocaleString("en-IN")}</td>
                <td data-label="Approved" className="pr-center"><span className="ad-rw-chip is-collected">{Row.approved.toLocaleString("en-IN")}</span></td>
                <td data-label="Waiting" className="pr-center"><span className={`ad-rw-chip ${Row.pending ? "is-unlocked" : "is-plain"}`}>{Row.pending.toLocaleString("en-IN")}</span></td>
                <td data-label="Void" className="pr-center"><span className={`ad-rw-chip ${Row.void ? "is-rejected" : "is-plain"}`}>{Row.void.toLocaleString("en-IN")}</span></td>
                <td className="ad-card-wide ad-bs-row-end">
                  <button type="button" className="math-role-action-button ad-bs-act" disabled={Saving === Row.version} onClick={() => Register(Row.version)}>
                    {Saving === Row.version ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />} Review Register
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

// ---------- the page ---------------------------------------------------------------

export function AdminBrainSmartPage() {
  const Params = useSearchParams();
  const [TabValue, SetTabValue] = useState<Tab>(() => (TABS.includes((Params.get("tab") ?? "") as Tab) ? (Params.get("tab") as Tab) : "results"));
  // The menu's "Brain Smart Results" opens this page at its Results tab,
  // even when the page is already open at another tab.
  const TabParam = Params.get("tab");
  useEffect(() => {
    if (TabParam && TABS.includes(TabParam as Tab)) SetTabValue(TabParam as Tab);
  }, [TabParam]);
  const [Band, SetBand] = useState("YLP");
  const [Playing, SetPlaying] = useState<BrainSmartPreview | null>(null);
  const [Problem, SetProblem] = useState<string | null>(null);
  const Overview = useOverview();
  const Data = Overview.data;

  const SetTab = (Next: Tab) => {
    SetTabValue(Next);
    const Url = new URL(window.location.href);
    Url.searchParams.set("tab", Next);
    window.history.replaceState(null, "", `${Url.pathname}${Url.search}`);
  };

  const Totals = useMemo(() => {
    const Latest = Data?.versions[0];
    return {
      on: Data ? Data.levels.filter((Level) => Level.enabled || Object.values(Level.centres).some(Boolean)).length : null,
      approved: Latest?.approved ?? null,
      pending: Latest?.pending ?? null,
      version: Latest?.version ?? "—",
    };
  }, [Data]);

  async function PreviewItem(ItemId: string) {
    SetProblem(null);
    try {
      SetPlaying(await getBrainSmartPreview({ itemId: ItemId }));
    } catch (Error_) {
      SetProblem(apiErrorMessage(Error_));
    }
  }

  const Clips = useBrainSmartVideos().data;
  const Tabs: { key: Tab; title: string; kicker: string; text: string; icon: ReactNode }[] = [
    { key: "results", title: "Results", kicker: "Rounds", text: "Every student's rounds and first scores.", icon: <BarChart3 size={16} /> },
    { key: "levels", title: "Levels & Switches", kicker: Totals.on === null ? "Switches" : `${Totals.on} on`, text: "Where it is on, and extra time.", icon: <Power size={16} /> },
    { key: "review", title: "Content Review", kicker: Totals.pending ? `${Totals.pending.toLocaleString("en-IN")} waiting` : "All checked", text: "Approve each activity before a child sees it.", icon: <ShieldCheck size={16} /> },
    { key: "preview", title: "Preview", kicker: "As a student", text: "Play any activity, full screen.", icon: <Eye size={16} /> },
    { key: "videos", title: "Videos", kicker: Clips?.available ? `${Clips.count} recordings` : "Recordings", text: "The pack's recording of each activity.", icon: <Film size={16} /> },
    { key: "versions", title: "Versions", kicker: Totals.version, text: "Each content pack and its review register.", icon: <Layers size={16} /> },
  ];

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="ad-hero-stack relative z-10">
          <div>
            <p className="math-block-header"><Brain size={14} />Learning Path</p>
            <h1 className="math-title">Brain Smart</h1>
            <p className="math-subtitle">
              The short timed activity a student gets after each DPS. Choose where it is on, give a level extra time, and check every activity before it reaches a child.
            </p>
          </div>
          <div className="ad-hero-tiles">
            <Metric label="Levels Switched On" value={Totals.on ?? "—"} icon={<Power size={18} />} onClick={() => SetTab("levels")} />
            <Metric label="Activities Approved" value={Totals.approved?.toLocaleString("en-IN") ?? "—"} icon={<ShieldCheck size={18} />} onClick={() => SetTab("review")} />
            <Metric label="Waiting For Review" value={Totals.pending?.toLocaleString("en-IN") ?? "—"} icon={<Clock3 size={18} />} onClick={() => SetTab("review")} />
            <Metric label="Content Version" value={Totals.version} icon={<SlidersHorizontal size={18} />} onClick={() => SetTab("versions")} />
          </div>
        </div>
      </section>

      <section className="math-report-mode-tabs-section mt-5 math-card p-3">
        <div role="tablist" aria-label="Brain Smart views" className="ad-bs-views">
          {Tabs.map((Item) => (
            <button
              key={Item.key}
              type="button"
              role="tab"
              aria-selected={TabValue === Item.key}
              onClick={() => SetTab(Item.key)}
              className={`math-report-scope-tab math-role-tab-card ${TabValue === Item.key ? "math-report-scope-tab-active math-role-tab-card-active" : "math-report-scope-tab-inactive"}`}
            >
              <span className="flex items-start gap-3">
                <span className="math-report-scope-tab-icon">{Item.icon}</span>
                <span className="min-w-0">
                  <span className="math-report-scope-tab-kicker">{Item.kicker}</span>
                  <span className="math-report-scope-tab-title">{Item.title}</span>
                  <span className="math-report-scope-tab-text">{Item.text}</span>
                </span>
              </span>
            </button>
          ))}
        </div>
      </section>

      <div className="mt-5">
        {Problem ? <ErrorState message={Problem} /> : null}
        {TabValue === "results" ? <ResultsTab /> : null}
        {TabValue === "levels" ? <LevelsTab onReview={(Next) => { SetBand(Next); SetTab("review"); }} /> : null}
        {TabValue === "review" ? <ReviewTab band={Band} onBand={SetBand} onPreview={PreviewItem} /> : null}
        {TabValue === "preview" ? <PreviewTab onPlay={SetPlaying} /> : null}
        {TabValue === "videos" ? (
          <Section
            icon={<Film size={14} />}
            kicker="Video Library"
            title="The Pack's Recordings"
            text="One recording for each activity of Lessons 1 to 4 at every content level, and Number Quest. Each opens full screen. Teachers see the same library."
          >
            <VideoLibrary />
          </Section>
        ) : null}
        {TabValue === "versions" ? <VersionsTab /> : null}
      </div>

      {Playing ? <BrainSmartPlayer key={`${Playing.itemId}-${Playing.levelCode}`} Preview={{ Data: Playing, OnClose: () => SetPlaying(null) }} /> : null}
    </>
  );
}
