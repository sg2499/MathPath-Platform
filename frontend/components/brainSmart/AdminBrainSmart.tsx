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
   Styles: the "brain smart" block in app/admin/admin-elevate.css. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Ban,
  BarChart3,
  Brain,
  CheckCircle2,
  Clock3,
  Download,
  Eye,
  Film,
  Layers,
  Loader2,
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
import { useEffect, useMemo, useState } from "react";

import { AnswerText } from "@/components/brainSmart/AnswerControls";
import { ResultsTab } from "@/components/brainSmart/AdminBrainSmartResults";
import { PracticeReview } from "@/components/brainSmart/AdminBrainSmartPractice";
import { CorrectDialog, VoidDialog } from "@/components/brainSmart/AdminBrainSmartFixes";
import { VideoClip, VideoLibrary, useBrainSmartVideos } from "@/components/brainSmart/VideoLibrary";
import { HasVideo } from "@/lib/api/brainSmartStaff";
import { BrainSmartPlayer } from "@/components/brainSmart/BrainSmartPlayer";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { apiErrorMessage } from "@/lib/api";
import {
  downloadBrainSmartRegister,
  getBrainSmartOverview,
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

function IndiaTime(Iso: string | null) {
  if (!Iso) return "";
  return new Date(Iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });
}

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

function SectionHead({ title, description, action }: { title: string; description: ReactNode; action?: ReactNode }) {
  return (
    <div className="mp-headbar ad-rw-head">
      <h2 className="mp-headbar-head ad-rw-h2">{title}</h2>
      <p className="mp-headbar-desc ad-rw-desc">{description}</p>
      {action ? <div className="mp-headbar-act flex flex-wrap gap-2">{action}</div> : null}
    </div>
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

  return (
    <div className="ad-rw-panel">
      <SectionHead
        title="Levels & Switches"
        description="Switch Brain Smart on for a level everywhere, or for one centre only. A centre's own choice wins over the level's. Extra seconds give children at that level more time to watch and to answer, from the next activity they get."
      />
      {Problem ? <ErrorState message={Problem} /> : null}
      <div className="ad-bs-levels">
        {Data.levels.map((Level) => (
          <LevelCard
            key={Level.levelId}
            Level={Level}
            Overview={Data}
            Busy={Save.isPending}
            OnSwitch={(On) => SwitchLevel(Level, On)}
            OnCentre={(CentreId, Value) => Save.mutate({ levelId: Level.levelId, centreId: CentreId, enabled: Value })}
            OnExtra={(Watch, Answer) => Save.mutate({ levelId: Level.levelId, extraWatchSeconds: Watch, extraAnswerSeconds: Answer })}
            OnReview={onReview}
          />
        ))}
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
    </div>
  );
}

function LevelCard({
  Level,
  Overview,
  Busy,
  OnSwitch,
  OnCentre,
  OnExtra,
  OnReview,
}: {
  Level: BrainSmartAdminLevel;
  Overview: BrainSmartOverview;
  Busy: boolean;
  OnSwitch: (On: boolean) => void;
  OnCentre: (CentreId: string, Value: boolean | null) => void;
  OnExtra: (Watch: number, Answer: number) => void;
  OnReview: (Band: string) => void;
}) {
  const [Watch, SetWatch] = useState(String(Level.extraWatchSeconds));
  const [Answer, SetAnswer] = useState(String(Level.extraAnswerSeconds));
  useEffect(() => {
    SetWatch(String(Level.extraWatchSeconds));
    SetAnswer(String(Level.extraAnswerSeconds));
  }, [Level.extraWatchSeconds, Level.extraAnswerSeconds]);
  const Max = Overview.maxExtraSeconds;
  const Valid = (Text: string) => /^\d{1,2}$/.test(Text) && Number(Text) <= Max;
  const Dirty = Watch !== String(Level.extraWatchSeconds) || Answer !== String(Level.extraAnswerSeconds);
  const OwnCentres = Object.keys(Level.centres).length;
  const Slots = Level.lessonCount * SHEETS.length;

  return (
    <article className={`ad-bs-level ${Level.enabled ? "is-on" : ""}`}>
      <header className="ad-bs-level-head">
        <div className="min-w-0">
          <p className="ad-bs-level-code">{Level.levelCode}</p>
          <p className="ad-rw-sub">{Level.levelName} · {Plural(Level.lessonCount, "lesson")}</p>
        </div>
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
      </header>

      <ul className="ad-bs-bands">
        {Level.bands.map((Band) => (
          <li key={Band.band}>
            <button type="button" className="ad-bs-band" onClick={() => OnReview(Band.band)} title="Open in Content Review">
              <span className="ad-bs-band-code">{Band.band}</span>
              <span className="ad-rw-sub">Lessons {Band.lessons}</span>
              <span className={`ad-bs-band-count ${Band.approvedSlots ? "" : "is-none"}`}>{Band.approvedSlots ? `${Band.approvedSlots} approved` : "None approved"}</span>
            </button>
          </li>
        ))}
      </ul>
      {(Level.enabled || Object.values(Level.centres).some(Boolean)) && Slots && Level.bands.length === 1 && Level.bands[0].approvedSlots < Slots ? (
        <p className="ad-rw-hint">This level has {Plural(Slots, "DPS", "DPS")} across its lessons; a DPS without an approved activity simply has no Brain Smart.</p>
      ) : null}

      {Level.checkFirst ? (
        <p className="ad-bs-warn"><AlertTriangle size={15} aria-hidden="true" /> <span><b>Check before switching on.</b> {Level.checkFirst}</span></p>
      ) : null}

      <details className="ad-bs-centres" open={OwnCentres > 0}>
        <summary>
          <span className="ad-rw-label">By centre</span>
          <span className="ad-rw-sub">{OwnCentres ? `${Plural(OwnCentres, "centre")} set separately` : "All centres follow the level"}</span>
        </summary>
        <div className="ad-bs-centre-list">
          {Overview.centres.map((Centre) => {
            const Own = Level.centres[Centre.centreId];
            const Value = Own === undefined ? "follow" : Own ? "on" : "off";
            return (
              <label key={Centre.centreId} className="ad-bs-centre">
                <span className="min-w-0">
                  <span className="ad-rw-name block truncate">{Centre.name}</span>
                  <span className="ad-rw-sub">{Value === "follow" ? `Follows the level: ${Level.enabled ? "on" : "off"}` : `Set here: ${Value}`}</span>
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
      </details>

      <form
        className="ad-bs-extra"
        onSubmit={(Event) => {
          Event.preventDefault();
          if (Dirty && Valid(Watch) && Valid(Answer)) OnExtra(Number(Watch), Number(Answer));
        }}
      >
        <span className="ad-rw-label inline-flex items-center gap-1.5"><Timer size={15} aria-hidden="true" /> Extra time</span>
        <label className="ad-bs-extra-field">
          <span className="ad-rw-sub">To watch</span>
          <span className="ad-bs-seconds">
            <input className="math-input" inputMode="numeric" value={Watch} onChange={(Event) => SetWatch(Event.target.value.replace(/\D/g, "").slice(0, 2))} aria-label={`Extra seconds to watch for ${Level.levelCode}`} />
            <span>s</span>
          </span>
        </label>
        <label className="ad-bs-extra-field">
          <span className="ad-rw-sub">To answer</span>
          <span className="ad-bs-seconds">
            <input className="math-input" inputMode="numeric" value={Answer} onChange={(Event) => SetAnswer(Event.target.value.replace(/\D/g, "").slice(0, 2))} aria-label={`Extra seconds to answer for ${Level.levelCode}`} />
            <span>s</span>
          </span>
        </label>
        {Dirty ? (
          <button type="submit" className="math-button-primary h-10 px-4" disabled={Busy || !Valid(Watch) || !Valid(Answer)}>Save</button>
        ) : null}
        <span className="ad-rw-hint basis-full">{Dirty && (!Valid(Watch) || !Valid(Answer)) ? `Up to ${Max} seconds each.` : "Used for activities students get from now on; ones already given keep their time."}</span>
      </form>
    </article>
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

  const Totals = useMemo(() => {
    const Rows = Grid.data?.lessons ?? [];
    return Rows.reduce((All, Row) => ({ approved: All.approved + Row.approved, pending: All.pending + Row.pending, void: All.void + Row.void, total: All.total + Row.total }), { approved: 0, pending: 0, void: 0, total: 0 });
  }, [Grid.data]);

  if (Overview.isLoading) return <LoadingState label="Loading" />;
  if (Overview.error || !Overview.data) return <ErrorState message={apiErrorMessage(Overview.error)} />;

  return (
    <div className="ad-rw-panel">
      <SectionHead
        title="Content Review"
        description={What === "practice"
          ? "The practice library: A to Z and science questions, untimed and never scored. Only approved questions reach students; check each answer, hint and explanation."
          : "Only approved activities reach students. Open a lesson to check each DPS's activity, its answer and its explanation, then approve it, or void it with a reason so it is never used."}
        action={
          What === "activities" && Totals.pending ? (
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
          ) : null
        }
      />

      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="What to review">
        {([["activities", "Activities"], ["practice", "Practice library"]] as const).map(([Key, Label]) => (
          <button key={Key} type="button" role="radio" aria-checked={What === Key} className={`ad-rw-quick ${What === Key ? "is-on" : ""}`} onClick={() => SetWhat(Key)}>{Label}</button>
        ))}
      </div>
      <div className="ad-bs-filters">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Content level">
          {Overview.data.bands.map((Band) => (
            <button key={Band} type="button" className={`ad-rw-quick ${band === Band ? "is-on" : ""}`} onClick={() => onBand(Band)}>{Band}</button>
          ))}
        </div>
        {What === "practice" ? null : Versions.length > 1 ? (
          <select className="math-select ad-bs-version" value={Current} onChange={(Event) => SetVersion(Event.target.value)} aria-label="Content version">
            {Versions.map((Row) => <option key={Row.version} value={Row.version}>{Row.version}</option>)}
          </select>
        ) : (
          <span className="ad-rw-sub">Content version {Current || "—"}</span>
        )}
      </div>

      {What === "practice" ? <PracticeReview band={band} /> : (
      <>
      {Notice ? <p className="ad-rw-notice is-good" role="status"><CheckCircle2 size={16} aria-hidden="true" /> {Notice}</p> : null}
      {Problem ? <ErrorState message={Problem} /> : null}

      {Grid.isLoading ? <LoadingState label="Loading" /> : Grid.error ? <ErrorState message={apiErrorMessage(Grid.error)} /> : (
        <>
          <p className="ad-rw-sub">
            {band}: {Plural(Totals.total, "activity", "activities")} · {Totals.approved} approved · {Totals.pending} waiting · {Totals.void} void
          </p>
          <ol className="ad-bs-grid" aria-label={`${band} lessons`}>
            {(Grid.data?.lessons ?? []).map((Row) => {
              const State = Row.approved === Row.total ? "is-done" : Row.approved ? "is-part" : "";
              return (
                <li key={Row.lessonNumber}>
                  <button
                    type="button"
                    className={`ad-bs-cell ${State} ${Lesson === Row.lessonNumber ? "is-open" : ""}`}
                    aria-pressed={Lesson === Row.lessonNumber}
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
          <p className="ad-bs-legend ad-rw-hint">
            <span><i className="is-done" /> All approved</span>
            <span><i className="is-part" /> Some approved</span>
            <span><i /> None approved</span>
            <span><i className="is-void" /> Has a void</span>
          </p>
        </>
      )}

      {Lesson ? (
        <section className="ad-bs-lesson" aria-label={`${band} lesson ${Lesson}`}>
          <div className="ad-bs-lesson-head">
            <h3 className="ad-rw-h2">{band} · Lesson {Lesson}</h3>
            {(Items.data?.items ?? []).some((Item) => Item.reviewStatus === "PENDING") ? (
              <button
                type="button"
                className="math-role-action-button h-10 px-4"
                disabled={Review.isPending}
                onClick={() => Review.mutate({ status: "APPROVED", version: Current, band, lessons: [Lesson] })}
              >
                <ShieldCheck size={16} /> Approve This Lesson
              </button>
            ) : null}
          </div>
          {Items.isLoading ? <LoadingState label="Loading" /> : Items.error ? <ErrorState message={apiErrorMessage(Items.error)} /> : (
            <div className="ad-bs-items">
              {(Items.data?.items ?? []).map((Item) => (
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
        </section>
      ) : null}
      </>
      )}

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

function ReviewItem({ Item, Busy, OnApprove, OnPending, OnVoid, OnCorrect, OnPreview }: { Item: BrainSmartReviewItem; Busy: boolean; OnApprove: () => void; OnPending: () => void; OnVoid: () => void; OnCorrect: () => void; OnPreview: () => void }) {
  const Videos = useBrainSmartVideos();
  return (
    <article className={`ad-bs-item is-${Item.reviewStatus.toLowerCase()}`}>
      <header className="ad-bs-item-head">
        <span className="ad-bs-dps">DPS {Item.sheet}</span>
        <div className="min-w-0 flex-1">
          <p className="ad-rw-name">{Item.title}</p>
          <p className="ad-rw-sub">
            {Item.skill ? `${Item.skill} · ` : ""}{FormatText(Item.format)}, {Array.from(new Set(Item.fields.map((Field) => ANSWER_TEXT[Field.type] || Field.type))).join(", ")} · {Item.durationSeconds} s in all, {Item.answerSeconds} s to answer · {Plural(Item.maxPoints, "point")}
          </p>
        </div>
        <StatusChip status={Item.reviewStatus} />
      </header>
      {Item.intro ? <p className="ad-rw-desc">{Item.intro}</p> : null}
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
        <p className="ad-rw-hint">
          {STATUS_TEXT[Item.reviewStatus]}{Item.reviewedBy ? ` by ${Item.reviewedBy}` : ""}{Item.reviewedAt ? `, ${IndiaTime(Item.reviewedAt)}` : ""}{Item.reviewNote ? `. Reason: ${Item.reviewNote}` : ""}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <button type="button" className="math-role-action-button h-9 px-3" onClick={OnPreview}><Play size={15} /> Preview</button>
        {Item.reviewStatus !== "APPROVED" ? <button type="button" className="math-role-action-button h-9 px-3" disabled={Busy} onClick={OnApprove}><ShieldCheck size={15} /> Approve</button> : null}
        <button type="button" className="math-role-action-button h-9 px-3" disabled={Busy} onClick={OnCorrect}><PencilLine size={15} /> Correct</button>
        <button type="button" className="math-role-action-button h-9 px-3" disabled={Busy} onClick={OnVoid}><Ban size={15} /> {Item.reviewStatus === "VOID" ? "Withdraw" : "Void"}</button>
        {Item.reviewStatus !== "PENDING" ? <button type="button" className="math-role-action-button h-9 px-3" disabled={Busy} onClick={OnPending}><RotateCcw size={15} /> Back To Waiting</button> : null}
      </div>
      {HasVideo(Videos.data, Item.band, Item.lessonNumber, Item.sheet, Item.format) ? <VideoClip Band={Item.band} Lesson={Item.lessonNumber} Sheet={Item.sheet} Label="Watch the pack's video" /> : null}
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
    <div className="ad-rw-panel">
      <SectionHead
        title="Preview As A Student"
        description="Play the activity a student at a level gets after a DPS, exactly as they would see it, with that level's extra time. It shows the approved activity, or the waiting one if none is approved yet. Nothing is saved."
      />
      <form className="ad-bs-preview-form" onSubmit={Open}>
        <label className="grid gap-1.5">
          <span className="ad-rw-label">Level</span>
          <select className="math-select" value={Level?.levelId || ""} onChange={(Event) => SetLevelId(Event.target.value)}>
            {Levels.map((Row) => <option key={Row.levelId} value={Row.levelId}>{Row.levelCode} · {Row.levelName}</option>)}
          </select>
        </label>
        <label className="grid gap-1.5">
          <span className="ad-rw-label">Lesson</span>
          <select className="math-select" value={Lesson} onChange={(Event) => SetLesson(Event.target.value)}>
            {Array.from({ length: LessonCount }, (_, Index) => Index + 1).map((Number_) => <option key={Number_} value={Number_}>Lesson {Number_}</option>)}
          </select>
        </label>
        <div className="grid gap-1.5">
          <span className="ad-rw-label">DPS</span>
          <div className="flex flex-wrap gap-2" role="group" aria-label="DPS">
            {SHEETS.map((Number_) => (
              <button key={Number_} type="button" className={`ad-rw-quick ${Sheet === Number_ ? "is-on" : ""}`} aria-pressed={Sheet === Number_} onClick={() => SetSheet(Number_)}>{Number_}</button>
            ))}
          </div>
        </div>
        <button type="submit" className="math-button-primary self-end" disabled={Loading || !Level}>
          {Loading ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />} Preview
        </button>
      </form>
      {Level && (Level.extraWatchSeconds || Level.extraAnswerSeconds) ? (
        <p className="ad-rw-hint">{Level.levelCode} has extra time: {Level.extraWatchSeconds} s to watch, {Level.extraAnswerSeconds} s to answer. The preview includes it.</p>
      ) : null}
      {Problem ? <ErrorState message={Problem} /> : null}
    </div>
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
    <div className="ad-rw-panel">
      <SectionHead
        title="Content Versions"
        description="Each content pack is imported as a version with every activity waiting for review. New activities come from the newest approved version; an activity a student already has stays as it was given. The review register lists every activity and practice question of a version with its answer and who approved it, and when."
      />
      {Problem ? <ErrorState message={Problem} /> : null}
      <div className="overflow-x-auto">
        <table className="ad-cards w-full table-fixed text-left text-sm">
          <thead>
            <tr>
              <th className="px-3 py-2">Version</th>
              <th className="px-3 py-2">Imported</th>
              <th className="px-3 py-2">Activities</th>
              <th className="px-3 py-2">Approved</th>
              <th className="px-3 py-2">Waiting</th>
              <th className="px-3 py-2">Void</th>
              <th className="px-3 py-2"><span className="sr-only">Review register</span></th>
            </tr>
          </thead>
          <tbody>
            {Rows.map((Row) => (
              <tr key={Row.version} className="border-t border-slate-100 align-middle dark:border-slate-800">
                <td className="ad-card-title px-3 py-3"><span className="ad-rw-name">{Row.version}</span></td>
                <td data-label="Imported" className="px-3 py-3 font-bold tabular-nums">{IndiaTime(Row.importedAt)}</td>
                <td data-label="Activities" className="px-3 py-3 font-bold tabular-nums">{Row.items.toLocaleString("en-IN")}</td>
                <td data-label="Approved" className="px-3 py-3 font-bold tabular-nums">{Row.approved.toLocaleString("en-IN")}</td>
                <td data-label="Waiting" className="px-3 py-3 font-bold tabular-nums">{Row.pending.toLocaleString("en-IN")}</td>
                <td data-label="Void" className="px-3 py-3 font-bold tabular-nums">{Row.void.toLocaleString("en-IN")}</td>
                <td className="px-3 py-3">
                  <button type="button" className="math-role-action-button h-9 px-3" disabled={Saving === Row.version} onClick={() => Register(Row.version)}>
                    {Saving === Row.version ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />} Review Register
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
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

  const Tabs: [Tab, string, ReactNode][] = [
    ["results", "Results", <BarChart3 key="i" size={16} />],
    ["levels", "Levels & Switches", <Power key="i" size={16} />],
    ["review", `Content Review${Totals.pending ? ` (${Totals.pending.toLocaleString("en-IN")})` : ""}`, <ShieldCheck key="i" size={16} />],
    ["preview", "Preview", <Eye key="i" size={16} />],
    ["videos", "Videos", <Film key="i" size={16} />],
    ["versions", "Versions", <Layers key="i" size={16} />],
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

      <section className="mt-6 math-card p-5 sm:p-6">
        <div role="tablist" aria-label="Brain Smart views" className="flex min-w-0 flex-wrap gap-2">
          {Tabs.map(([Key, Label, Icon]) => (
            <button
              key={Key}
              type="button"
              role="tab"
              aria-selected={TabValue === Key}
              onClick={() => SetTab(Key)}
              className={`math-role-tab-button math-admin-tab-force inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-2xl px-4 py-2.5 text-sm font-black transition ${TabValue === Key ? "is-active math-admin-tab-force-selected" : ""}`}
            >
              {Icon}{Label}
            </button>
          ))}
        </div>
        <div className="mt-6">
          {Problem ? <ErrorState message={Problem} /> : null}
          {TabValue === "results" ? <ResultsTab /> : null}
          {TabValue === "levels" ? <LevelsTab onReview={(Next) => { SetBand(Next); SetTab("review"); }} /> : null}
          {TabValue === "review" ? <ReviewTab band={Band} onBand={SetBand} onPreview={PreviewItem} /> : null}
          {TabValue === "preview" ? <PreviewTab onPlay={SetPlaying} /> : null}
          {TabValue === "videos" ? (
            <div className="ad-rw-panel">
              <div className="mp-headbar ad-rw-head">
                <h2 className="mp-headbar-head ad-rw-h2">Video Library</h2>
                <p className="mp-headbar-desc ad-rw-desc">The pack&apos;s recordings of each activity, for staff to preview. Teachers see the same library.</p>
              </div>
              <VideoLibrary />
            </div>
          ) : null}
          {TabValue === "versions" ? <VersionsTab /> : null}
        </div>
      </section>

      {Playing ? <BrainSmartPlayer key={`${Playing.itemId}-${Playing.levelCode}`} Preview={{ Data: Playing, OnClose: () => SetPlaying(null) }} /> : null}
    </>
  );
}
