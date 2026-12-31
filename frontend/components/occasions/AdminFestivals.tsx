"use client";

// 2026-12-26 (Shailesh: "a tab in the admin login where we can set the start
// and end time for wishes for every festival so in that way we can control
// everything end to end"). Users › Festivals: when each one starts and ends,
// its main days, its wishes, its cut scene, and one switch for all of them.
// Everything is in India's time. Untouched, each festival runs as planned.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Check, ExternalLink, History, Loader2, PartyPopper, Pencil, Play, Power, RotateCcw, Search, X } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PaymentsDialog } from "@/components/payments/PaymentsUi";
import { apiErrorDetail, apiErrorMessage } from "@/lib/api";
import { FESTIVALS_KEY, OCCASION_KEY, getFestivals, resetFestival, saveFestival, switchFestivals, type Festival, type FestivalChange, type FestivalChangeKind, type FestivalDates, type FestivalHistory, type FestivalList, type FestivalStatus, type PlannedFestival, type WishAudience } from "@/lib/api/occasions";
import { IsOccasionKey, OCCASIONS, OccasionArt, OccasionMarks, OccasionWords, type OccasionKey, type OccasionNow } from "@/lib/occasions";
import { OccasionPill, OccasionTrim } from "./DashboardOccasion";
import { OccasionOverlay, WarmOccasionScene } from "./OccasionOverlay";
import "./festivals.css";

const AUDIENCES: [WishAudience, string][] = [
  ["STUDENT", "Students"],
  ["TEACHER", "Teachers"],
  ["ADMIN", "Admins"],
];
const STATUS: Record<FestivalStatus, { text: string; look: string }> = {
  LIVE: { text: "On Now", look: "LIVE" },
  NEXT: { text: "Coming Up", look: "TEASER" },
  OFF: { text: "Off", look: "OFF" },
  ENDED: { text: "Ended", look: "ENDED" },
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MAX_WISH = 160;
const IdOf = (Item: Pick<Festival, "key" | "year">) => `${Item.key}-${Item.year}`;
const Say = (Problem: unknown) => apiErrorDetail(Problem)?.message ?? apiErrorMessage(Problem);

// ---------- days and times, as they are written ----------------------------------------------

const Serial = (Day: string) => Math.round(Date.parse(`${Day.slice(0, 10)}T00:00:00Z`) / 86_400_000);
const FromSerial = (Day: number) => new Date(Day * 86_400_000).toISOString().slice(0, 10);

function DayText(Day: string, Year = true) {
  const [Y, M, D] = Day.slice(0, 10).split("-").map(Number);
  return `${D} ${MONTHS[M - 1]}${Year ? ` ${Y}` : ""}`;
}

/** "1 to 7 Jan 2027", "30 Dec 2026 to 7 Jan 2027", "25 Dec 2026" */
function SpanText(From: string, To: string) {
  if (From.slice(0, 10) === To.slice(0, 10)) return DayText(From);
  if (From.slice(0, 7) === To.slice(0, 7)) return `${Number(From.slice(8, 10))} to ${DayText(To)}`;
  return `${DayText(From, From.slice(0, 4) !== To.slice(0, 4))} to ${DayText(To)}`;
}

function TimeText(Value: string) {
  const [H, M] = Value.slice(11, 16).split(":").map(Number);
  return `${H % 12 || 12}:${String(M).padStart(2, "0")} ${H < 12 ? "AM" : "PM"}`;
}

const Midnights = (Item: FestivalDates) => Item.startsAt.endsWith("T00:00") && Item.endsAt.endsWith("T23:59");
const Complete = (Item: FestivalDates) => [Item.startsAt, Item.mainFrom, Item.mainTo, Item.endsAt].every(Boolean);

/** What the platform will do, in words. */
function Story(Item: FestivalDates) {
  const Build = Serial(Item.mainFrom) - Serial(Item.startsAt);
  const After = Serial(Item.endsAt) - Serial(Item.mainTo);
  return [
    Build > 0 ? `Build-up on ${SpanText(Item.startsAt, FromSerial(Serial(Item.mainFrom) - 1))}.` : "",
    `The festival itself on ${SpanText(Item.mainFrom, Item.mainTo)}.`,
    After > 0 ? `Wishes go on for ${After} more day${After === 1 ? "" : "s"}.` : "",
    `The usual look is back right after ${TimeText(Item.endsAt)} on ${DayText(Item.endsAt)}.`,
  ]
    .filter(Boolean)
    .join(" ");
}

function useSaved() {
  const Client = useQueryClient();
  return (List: FestivalList) => {
    Client.setQueryData(FESTIVALS_KEY, List);
    Client.invalidateQueries({ queryKey: OCCASION_KEY });
  };
}

// ---------- how one day looks -----------------------------------------------------------------

type PreviewDay = { id: string; text: string; phase: OccasionNow["phase"]; toGo: number; day?: string };

function PreviewDays(Item: FestivalDates): PreviewDay[] {
  if (!Complete(Item)) return [{ id: "day", text: "The Day", phase: "day", toGo: 0 }];
  const Build = Math.max(0, Math.min(14, Serial(Item.mainFrom) - Serial(Item.startsAt)));
  const Out: PreviewDay[] = [];
  if (Build > 1) Out.push({ id: "build", text: DayText(Item.startsAt, false), phase: "soon", toGo: Build, day: Item.startsAt.slice(0, 10) });
  if (Build > 0) Out.push({ id: "eve", text: DayText(FromSerial(Serial(Item.mainFrom) - 1), false), phase: "soon", toGo: 1, day: FromSerial(Serial(Item.mainFrom) - 1) });
  Out.push({ id: "day", text: SpanText(Item.mainFrom, Item.mainTo).replace(/ \d{4}$/, ""), phase: "day", toGo: 0 });
  if (Serial(Item.endsAt) > Serial(Item.mainTo)) Out.push({ id: "after", text: SpanText(FromSerial(Serial(Item.mainTo) + 1), Item.endsAt).replace(/ \d{4}$/, ""), phase: "belated", toGo: 0 });
  return Out;
}

const Tool = (Now: OccasionNow) => `/login?occasion=${Now.key}${Now.phase === "soon" ? `-soon-${Now.toGo}` : Now.phase === "belated" && OCCASIONS[Now.key].Belated ? "-belated" : ""}`;

function Preview({ item, you, dates, sceneOn, wishes }: { item: Festival; you: string; dates: FestivalDates; sceneOn: boolean; wishes: Festival["wishes"] }) {
  const [Day, SetDay] = useState("day");
  const [Who, SetWho] = useState<WishAudience>("STUDENT");
  const [Playing, SetPlaying] = useState(false);
  useEffect(() => {
    if (IsOccasionKey(item.key)) WarmOccasionScene({ key: item.key, year: item.year });
  }, [item.key, item.year]);
  if (!IsOccasionKey(item.key)) return null;
  const Key: OccasionKey = item.key;
  const Days = PreviewDays(dates);
  const Shown = Days.find((Each) => Each.id === Day) ?? Days.find((Each) => Each.id === "day")!;
  const Now: OccasionNow = { key: Key, phase: Shown.phase, toGo: Shown.toGo, year: item.year, scene: sceneOn, day: Shown.day };
  const Belated = Shown.phase === "belated" && Boolean(OCCASIONS[Key].Belated);
  const Line = (Shown.phase === "belated" && wishes.after[Who].trim()) || wishes.day[Who].trim() || item.planned.wishes.day[Who];
  const Plays = sceneOn && Shown.phase !== "soon";
  const Play_ = () => SetPlaying(true);
  return (
    <div className="mp-fest-preview">
      <div className="mp-fest-picks">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Day">
          {Days.map((Each) => (
            <button key={Each.id} type="button" className={`ad-rw-quick ${Each.id === Shown.id ? "is-on" : ""}`} aria-pressed={Each.id === Shown.id} onClick={() => SetDay(Each.id)}>
              {Each.text}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Who sees it">
          {AUDIENCES.map(([Id, Label]) => (
            <button key={Id} type="button" className={`ad-rw-quick ${Id === Who ? "is-on" : ""}`} aria-pressed={Id === Who} onClick={() => SetWho(Id)}>
              {Label}
            </button>
          ))}
        </div>
      </div>
      <div className="mp-fest-looks">
        <figure>
          <div className="mp-fest-header" {...OccasionMarks(Now)}>
            <OccasionTrim State={{ Now }} Plain />
            <p className="mp-fest-header-label">
              Dashboard
              <OccasionPill State={{ Now, Glow: false, Replay: Play_ }} />
            </p>
          </div>
          <figcaption className="ad-rw-sub">Dashboard Header</figcaption>
        </figure>
        <figure>
          <div className="mp-fest-login" {...OccasionMarks(Now)}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={OccasionArt(Now, "login-wide.webp")} alt="" />
            <span>{OccasionWords(Now).long}</span>
          </div>
          <figcaption className="ad-rw-sub">Sign-In Page</figcaption>
        </figure>
      </div>
      <p className="mp-fest-line">{Shown.phase === "soon" ? "Only the look and the greeting on these days. The wish and the cut scene are kept for the festival itself." : Line.startsWith("\u201c") ? Line : <>&ldquo;{Line}&rdquo;</>}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="ad-rw-quick inline-flex items-center gap-2" onClick={Play_} disabled={!Plays}>
          <Play size={15} /> Play Cut Scene
        </button>
        <a className="ad-rw-quick inline-flex items-center gap-2" href={Tool(Now)} target="_blank" rel="noopener noreferrer">
          <ExternalLink size={15} /> Open Sign-In Page
        </a>
      </div>
      {Playing ? <OccasionOverlay Occasion={Now} Wish={{ title: item.title, firstName: you, line: Line, belated: Belated }} OnDone={() => SetPlaying(false)} /> : null}
    </div>
  );
}

// ---------- the editor ------------------------------------------------------------------------

type Draft = FestivalDates & Pick<Festival, "isOn" | "sceneOn" | "wishes">;
const DraftOf = (Item: Festival): Draft => ({ startsAt: Item.startsAt, mainFrom: Item.mainFrom, mainTo: Item.mainTo, endsAt: Item.endsAt, isOn: Item.isOn, sceneOn: Item.sceneOn, wishes: { day: { ...Item.wishes.day }, after: { ...Item.wishes.after } } });

function Editor({ item, you, onClose }: { item: Festival; you: string; onClose: () => void }) {
  const Saved = useSaved();
  const [Draft_, SetDraft] = useState<Draft>(() => DraftOf(item));
  const [Error, SetError] = useState<string | null>(null);
  const [Asking, SetAsking] = useState(false);
  const Set_ = <K extends keyof Draft>(Key: K, Value: Draft[K]) => {
    SetError(null);
    SetDraft((Current) => ({ ...Current, [Key]: Value }));
  };
  const SetWish = (Part: "day" | "after", Who: WishAudience, Value: string) => Set_("wishes", { ...Draft_.wishes, [Part]: { ...Draft_.wishes[Part], [Who]: Value } });

  const Done = { onSuccess: (List: FestivalList) => { Saved(List); onClose(); }, onError: (Problem: unknown) => SetError(Say(Problem)) };
  const Save = useMutation({ mutationFn: () => saveFestival(item, Draft_ satisfies FestivalChange), ...Done });
  const Reset = useMutation({ mutationFn: () => resetFestival(item), ...Done });
  const Busy = Save.isPending || Reset.isPending;

  const Filled = Complete(Draft_);
  const Ordered = Filled && Draft_.startsAt.slice(0, 10) <= Draft_.mainFrom && Draft_.mainFrom <= Draft_.mainTo && Draft_.mainTo <= Draft_.endsAt.slice(0, 10);
  const HasAfter = Ordered && Serial(Draft_.endsAt) > Serial(Draft_.mainTo);
  const Submit = () => {
    SetError(null);
    if (!Filled) return SetError("Fill in all four dates.");
    Save.mutate();
  };

  const WishFields = (Part: "day" | "after") => (
    <div className="grid gap-3">
      {AUDIENCES.map(([Who, Label]) => {
        const Planned = item.planned.wishes[Part][Who];
        return (
          <label key={Who} className="grid gap-1.5">
            <span className="flex items-baseline justify-between gap-3">
              <span className="ad-rw-label">{Label}</span>
              <span className="ad-rw-hint tabular-nums">{Draft_.wishes[Part][Who].length} / {MAX_WISH}</span>
            </span>
            <textarea className="math-input mp-fest-wish" rows={2} maxLength={MAX_WISH} value={Draft_.wishes[Part][Who]} placeholder={Planned || "Same as on the day"} onChange={(Event) => SetWish(Part, Who, Event.target.value)} />
          </label>
        );
      })}
    </div>
  );

  return (
    <PaymentsDialog
      open
      wide
      title={`${item.name} ${item.year}`}
      kicker="Festival"
      // Escape closes the cut scene being previewed first, and keeps what has been typed
      onClose={() => { if (!document.querySelector(".mp-occ-scene")) onClose(); }}
      footer={
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          {item.changed ? (
            Asking ? (
              <span className="flex flex-wrap items-center gap-2">
                <span className="ad-rw-sub">Planned dates and wishes again?</span>
                <button type="button" className="ad-rw-quick" onClick={() => SetAsking(false)} disabled={Busy}>Keep Mine</button>
                <button type="button" className="ad-rw-quick inline-flex items-center gap-2" onClick={() => Reset.mutate()} disabled={Busy}>
                  {Reset.isPending ? <Loader2 size={15} className="animate-spin" /> : <RotateCcw size={15} />} Yes, Reset
                </button>
              </span>
            ) : (
              <button type="button" className="ad-rw-quick inline-flex items-center gap-2" onClick={() => SetAsking(true)} disabled={Busy}>
                <RotateCcw size={15} /> Reset To Planned
              </button>
            )
          ) : null}
          <span className="mp-fest-foot">
            <button type="button" className="math-button-secondary" onClick={onClose} disabled={Busy}>Cancel</button>
            <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={Submit} disabled={Busy}>
              {Save.isPending ? <Loader2 size={16} className="animate-spin" /> : <Check size={16} />} Save Changes
            </button>
          </span>
        </div>
      }
    >
      <div className="grid gap-6">
        <section className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="grid min-w-0 gap-2">
              <span className="ad-rw-label">Look Starts</span>
              <input type="datetime-local" className="math-input" value={Draft_.startsAt} onChange={(Event) => Set_("startsAt", Event.target.value.slice(0, 16))} />
            </label>
            <label className="grid min-w-0 gap-2">
              <span className="ad-rw-label">Look Ends</span>
              <input type="datetime-local" className="math-input" value={Draft_.endsAt} onChange={(Event) => Set_("endsAt", Event.target.value.slice(0, 16))} />
            </label>
            <label className="grid min-w-0 gap-2">
              <span className="ad-rw-label">First Main Day</span>
              <input type="date" className="math-input" value={Draft_.mainFrom} onChange={(Event) => Set_("mainFrom", Event.target.value)} />
            </label>
            <label className="grid min-w-0 gap-2">
              <span className="ad-rw-label">Last Main Day</span>
              <input type="date" className="math-input" value={Draft_.mainTo} onChange={(Event) => Set_("mainTo", Event.target.value)} />
            </label>
          </div>
          <p className="ad-rw-notice"><CalendarClock size={18} className="shrink-0" /><span>{Ordered ? Story(Draft_) : "The look must start on or before the first main day, and end on or after the last one."}</span></p>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="ad-rw-toggle">
              <input type="checkbox" checked={Draft_.isOn} onChange={(Event) => Set_("isOn", Event.target.checked)} />
              <span>
                <span className="ad-rw-name block">Festival On</span>
                <span className="ad-rw-sub">Off: the usual look stays on these days.</span>
              </span>
            </label>
            <label className="ad-rw-toggle">
              <input type="checkbox" checked={Draft_.sceneOn} onChange={(Event) => Set_("sceneOn", Event.target.checked)} />
              <span>
                <span className="ad-rw-name block">Cut Scene</span>
                <span className="ad-rw-sub">{item.opens ? "Off: the look stays, with no scene." : "It does not open by itself: people play it from their dashboard. Off: the look stays, with no scene."}</span>
              </span>
            </label>
          </div>
        </section>

        <section className="grid gap-3">
          <h3 className="ad-rw-h2">Wishes On The Day</h3>
          {WishFields("day")}
        </section>
        {HasAfter ? (
          <section className="grid gap-3">
            <h3 className="ad-rw-h2">Wishes On The Days After</h3>
            {WishFields("after")}
          </section>
        ) : null}
        <p className="ad-rw-hint">Leave a wish empty to use the planned one. Each person&apos;s first name is added before it.</p>
        {Error ? <ErrorState message={Error} /> : null}

        <section className="grid gap-3">
          <h3 className="ad-rw-h2">Preview</h3>
          <Preview item={item} you={you} dates={Ordered ? Draft_ : item} sceneOn={Draft_.sceneOn} wishes={Draft_.wishes} />
        </section>
      </div>
    </PaymentsDialog>
  );
}

// ---------- the page --------------------------------------------------------------------------

function Row({ item, allOn, onEdit }: { item: Festival; allOn: boolean; onEdit: () => void }) {
  const Saved = useSaved();
  const [Asking, SetAsking] = useState(false);
  const Toggle = useMutation({ mutationFn: () => saveFestival(item, { isOn: !item.isOn }), onSuccess: Saved, onSettled: () => SetAsking(false) });
  const Known = IsOccasionKey(item.key);
  const Over = item.status === "ENDED";
  const Look = STATUS[item.status];
  return (
    <li className="mp-fest-row">
      <span className="mp-fest-thumb" aria-hidden="true">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {Known ? <img src={OccasionArt({ key: item.key as OccasionKey, phase: "day", toGo: 0, year: item.year }, "login-wide.webp")} alt="" /> : null}
      </span>
      <div className="grid min-w-0 gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="ad-rw-name">{item.name}</span>
          <span className="mp-annc-status" data-status={Look.look}>{Look.text}</span>
          {item.changed ? <span className="ad-rw-chip is-ready">Changed</span> : null}
        </div>
        <span className="ad-rw-sub">
          On from {SpanText(item.startsAt, item.endsAt)}
          {Midnights(item) ? "" : `, ${TimeText(item.startsAt)} on the first day until ${TimeText(item.endsAt)} on the last`}. Main {item.mainFrom === item.mainTo ? "day" : "days"} {SpanText(item.mainFrom, item.mainTo)}.
          {item.sceneOn ? (item.opens ? "" : " Its cut scene does not open by itself.") : " Cut scene off."}
        </span>
        {Toggle.error ? <ErrorState message={Say(Toggle.error)} /> : null}
      </div>
      {Asking ? (
        <div className="mp-fest-actions items-center" role="group" aria-label={`Confirm switching ${item.name} off`}>
          <span className="ad-rw-sub">It is on now. Take it down at once?</span>
          <button type="button" className="math-role-action-button h-9 px-3" onClick={() => SetAsking(false)} disabled={Toggle.isPending}>Keep On</button>
          <button type="button" className="math-button-primary ad-rw-danger inline-flex h-9 items-center gap-2" onClick={() => Toggle.mutate()} disabled={Toggle.isPending}>
            {Toggle.isPending ? <Loader2 size={15} className="animate-spin" /> : <Power size={15} />} Switch Off
          </button>
        </div>
      ) : (
      <div className="mp-fest-actions">
        {Over ? null : <button type="button" className="math-role-action-button inline-flex h-9 items-center gap-2 px-3" onClick={() => (item.status === "LIVE" ? SetAsking(true) : Toggle.mutate())} disabled={Toggle.isPending || !allOn} aria-pressed={item.isOn}>
          {Toggle.isPending ? <Loader2 size={15} className="animate-spin" /> : <Power size={15} />}
          {item.isOn ? "Switch Off" : "Switch On"}
        </button>}
        <button type="button" className="math-role-action-button inline-flex h-9 items-center gap-2 px-3" onClick={onEdit}>
          <Pencil size={15} /> Edit
        </button>
      </div>
      )}
    </li>
  );
}

function MasterSwitch({ list }: { list: FestivalList }) {
  const Saved = useSaved();
  const [Asking, SetAsking] = useState(false);
  const Switch = useMutation({ mutationFn: switchFestivals, onSuccess: Saved, onSettled: () => SetAsking(false) });
  useEffect(() => SetAsking(false), [list.isOn]);
  if (list.offByServer) return null;
  if (!list.isOn)
    return (
      <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={() => Switch.mutate(true)} disabled={Switch.isPending}>
        {Switch.isPending ? <Loader2 size={16} className="animate-spin" /> : <Power size={16} />} Switch Festivals On
      </button>
    );
  return Asking ? (
    <span className="mp-annc-confirm" role="group" aria-label="Confirm switching all festivals off">
      <span className="ad-rw-sub">Usual look everywhere, at once?</span>
      <button type="button" className="math-role-action-button h-9 px-3" onClick={() => SetAsking(false)} disabled={Switch.isPending}>Keep On</button>
      <button type="button" className="math-button-primary ad-rw-danger inline-flex h-9 items-center gap-2" onClick={() => Switch.mutate(false)} disabled={Switch.isPending}>
        {Switch.isPending ? <Loader2 size={15} className="animate-spin" /> : <Power size={15} />} Switch All Off
      </button>
    </span>
  ) : (
    <button type="button" className="math-role-action-button inline-flex h-9 items-center gap-2 px-3" onClick={() => SetAsking(true)}>
      <Power size={15} /> Switch All Off
    </button>
  );
}

// ---------- by month and year -----------------------------------------------------------------

/** months: every month its look is on in ("2026-12", "2027-01"), so what is on now is always in this month's list. */
type Entry = { id: string; name: string; year: number; from: string | null; months: string[]; ready?: Festival; planned?: PlannedFestival };

const LONG_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const MonthTitle = (Of: string) => `${LONG_MONTHS[Number(Of.slice(5, 7)) - 1]} ${Of.slice(0, 4)}`;

function MonthsOf(From: string | null, To: string | null): string[] {
  if (!From || !To) return [];
  const Out: string[] = [];
  let [Y, M] = From.slice(0, 7).split("-").map(Number);
  while (Out.length < 24) {
    const Of = `${Y}-${String(M).padStart(2, "0")}`;
    if (Of > To.slice(0, 7)) break;
    Out.push(Of);
    [Y, M] = M === 12 ? [Y + 1, 1] : [Y, M + 1];
  }
  return Out;
}

function Entries(List: FestivalList): Entry[] {
  return [
    ...List.festivals.map((Each) => ({ id: IdOf(Each), name: Each.name, year: Each.year, from: Each.mainFrom, months: MonthsOf(Each.startsAt, Each.endsAt), ready: Each })),
    ...List.coming.map((Each) => ({ id: `${Each.name}-${Each.year}`, name: Each.name, year: Each.year, from: Each.from, months: MonthsOf(Each.from, Each.to), planned: Each })),
  ].sort((A, B) => (A.from ?? "9999").localeCompare(B.from ?? "9999"));
}

/** Opens on this month of this year (Shailesh, 29 Dec 2026), with the platform's usual search box and dropdowns. */
function Calendar({ list, onEdit }: { list: FestivalList; onEdit: (Item: Festival) => void }) {
  const Current = { month: list.now.slice(5, 7), year: list.now.slice(0, 4) };
  // null: nothing chosen yet, so it is this month and this year, and moves on with them
  const [Picked, SetPicked] = useState<{ month: string | null; year: string | null }>({ month: null, year: null });
  const [Search_, SetSearch] = useState("");
  const Month = Picked.month ?? Current.month;
  const Year = Picked.year ?? Current.year;
  const Typed = Search_.trim().toLowerCase();
  const All = Entries(list);
  const Named = Typed ? All.filter((Each) => Each.name.toLowerCase().includes(Typed)) : All;
  const Years = [...new Set([Number(Current.year), ...list.years])].sort((A, B) => A - B);

  // the month it is listed under: the one chosen, or the month of its first main day
  const Under = (Each: Entry): string | null => {
    if (Month !== "ALL") return Each.months.find((Of) => Of.slice(5) === Month && (Year === "ALL" || Of.slice(0, 4) === Year)) ?? null;
    if (!Each.from) return Year === "ALL" || String(Each.year) === Year ? "" : null;
    const Main = Each.from.slice(0, 7);
    return Year === "ALL" || Main.slice(0, 4) === Year ? Main : Each.months.find((Of) => Of.slice(0, 4) === Year) ?? null;
  };
  const Groups = new Map<string, Entry[]>();
  for (const Each of Named) {
    const Of = Under(Each);
    if (Of !== null) Groups.set(Of, [...(Groups.get(Of) ?? []), Each]);
  }
  const Sorted = [...Groups].sort(([A], [B]) => (A || "9999").localeCompare(B || "9999"));

  const Changed = Boolean(Typed) || Month !== Current.month || Year !== Current.year;
  const Clear = () => {
    SetSearch("");
    SetPicked({ month: null, year: null });
  };
  const Where = Month === "ALL" ? (Year === "ALL" ? "Any Month" : Year) : `${LONG_MONTHS[Number(Month) - 1]}${Year === "ALL" ? "" : ` ${Year}`}`;
  const Undated = Month === "ALL" ? 0 : Named.filter((Each) => !Each.from && (Year === "ALL" || String(Each.year) === Year)).length;
  const Elsewhere = Typed ? Named.find((Each) => Each.from && Each.from >= list.now.slice(0, 10)) ?? Named.find((Each) => Each.from) : undefined;

  return (
    <div className="grid gap-5">
      <div className="grid w-full gap-3 min-[360px]:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_220px_170px]">
        <div className="relative min-[360px]:col-span-2 xl:col-span-1">
          <Search className="pointer-events-none absolute left-4 top-1/2 z-10 -translate-y-1/2 text-slate-400" size={18} />
          <input className="math-input pl-11" value={Search_} onChange={(Event) => SetSearch(Event.target.value)} placeholder="Search by festival name" aria-label="Search festivals" />
        </div>
        <select className="math-select" value={Month} onChange={(Event) => SetPicked((Now) => ({ ...Now, month: Event.target.value }))} aria-label="Filter by month">
          <option value="ALL">All Months</option>
          {LONG_MONTHS.map((Name, Index) => <option key={Name} value={String(Index + 1).padStart(2, "0")}>{Name}</option>)}
        </select>
        <select className="math-select" value={Year} onChange={(Event) => SetPicked((Now) => ({ ...Now, year: Event.target.value }))} aria-label="Filter by year">
          <option value="ALL">All Years</option>
          {Years.map((Each) => <option key={Each} value={String(Each)}>{Each}</option>)}
        </select>
      </div>
      {Sorted.map(([Of, Items], Index) => {
        const Ready = Items.flatMap((Each) => (Each.ready ? [Each.ready] : []));
        const Planned = Items.flatMap((Each) => (Each.planned ? [Each.planned] : []));
        const Title = Of ? MonthTitle(Of) : "Date To Be Confirmed";
        return (
          <section key={Of || "none"} className="grid gap-2.5" aria-label={Title}>
            <div className="mp-fest-monthbar">
              <h3 className="mp-fest-month">{Title}</h3>
              <span className="ad-rw-sub">{Items.length} {Items.length === 1 ? "Festival" : "Festivals"}</span>
              {Index === 0 && Changed ? <ClearFilters onClick={Clear} /> : null}
            </div>
            {Ready.length ? (
              <ul className="grid gap-2.5">
                {Ready.map((Each) => (
                  <Row key={IdOf(Each)} item={Each} allOn={list.isOn} onEdit={() => onEdit(Each)} />
                ))}
              </ul>
            ) : null}
            {Planned.length ? (
              <ul className="mp-fest-coming">
                {Planned.map((Each) => (
                  <li key={`${Each.name}-${Each.year}`}>
                    <span className="ad-rw-name">{Each.name}</span>
                    <span className="ad-rw-sub">
                      {Each.from && Each.to ? `${SpanText(Each.from, Each.to)}${Each.moon ? ", by the moon" : ""}` : "Date To Be Confirmed"}
                      {Each.again ? ". New Look Needed" : ""}
                    </span>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
        );
      })}
      {Sorted.length ? null : (
        <>
          <div className="mp-fest-monthbar">
            <h3 className="mp-fest-month">{Where}</h3>
            <span className="ad-rw-sub">0 Festivals</span>
            {Changed ? <ClearFilters onClick={Clear} /> : null}
          </div>
          <EmptyState
            title={Typed ? "No Festival Matches" : "No Festivals"}
            description={Elsewhere?.from ? `${Elsewhere.name} is in ${MonthTitle(Elsewhere.from)}.` : Typed ? "No festival has that name. Check the spelling, or clear the filters." : `Nothing is planned for ${Where}. Choose another month or year.`}
          />
          {Elsewhere?.from ? (
            <button type="button" className="ad-rw-quick justify-self-center" onClick={() => SetPicked({ month: Elsewhere.from!.slice(5, 7), year: Elsewhere.from!.slice(0, 4) })}>
              Show {MonthTitle(Elsewhere.from)}
            </button>
          ) : null}
        </>
      )}
      {Undated ? <p className="ad-rw-hint">{Undated} more {Year === "ALL" ? "" : `in ${Year} `}{Undated === 1 ? "is" : "are"} waiting for {Undated === 1 ? "its" : "their"} date. Choose All Months to see {Undated === 1 ? "it" : "them"}.</p> : null}
    </div>
  );
}

function ClearFilters({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className="ad-rw-sub mp-fest-clear" onClick={onClick}>
      <X size={12} aria-hidden="true" />Clear Filters
    </button>
  );
}

// ---------- recent changes --------------------------------------------------------------------

const KINDS: [FestivalChangeKind, string][] = [
  ["DATES", "Dates"],
  ["WISHES", "Wishes"],
  ["SCENE", "Cut Scene"],
  ["SWITCH", "Switched On Or Off"],
  ["RESET", "Back To Plan"],
];
const KIND_TEXT = Object.fromEntries(KINDS) as Record<FestivalChangeKind, string>;
const NO_PICK = { festival: "ALL", kind: "ALL", who: "ALL", month: "ALL" };
const FIRST_SHOWN = 25;
const India = (Iso: string) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(Iso)).replace(", ", "T");
const Sentence = (Text: string) => Text.charAt(0).toUpperCase() + Text.slice(1);

function Changes({ list }: { list: FestivalList }) {
  const [Typed, SetTyped] = useState("");
  const [Pick, SetPick] = useState(NO_PICK);
  const [Shown, SetShown] = useState(FIRST_SHOWN);
  const All = list.history.map((Each) => ({ ...Each, local: Each.at ? India(Each.at) : "", about: Each.key ? `${Each.name} ${Each.year}` : "All Festivals" }));
  const Set_ = (Field: keyof typeof NO_PICK) => (Value: string) => {
    SetPick((Now) => ({ ...Now, [Field]: Value }));
    SetShown(FIRST_SHOWN);
  };
  const Names = [...new Set(All.flatMap((Each) => (Each.name ? [Each.name] : [])))].sort();
  const People = [...new Set(All.map((Each) => Each.who))].sort();
  const Months = [...new Set(All.flatMap((Each) => (Each.local ? [Each.local.slice(0, 7)] : [])))].sort().reverse();
  const Words = Typed.trim().toLowerCase();
  const Found = All.filter(
    (Each) =>
      (Pick.festival === "ALL" || Each.name === Pick.festival || (Pick.festival === "EVERY" && !Each.key)) &&
      (Pick.kind === "ALL" || Each.kinds.includes(Pick.kind as FestivalChangeKind)) &&
      (Pick.who === "ALL" || Each.who === Pick.who) &&
      (Pick.month === "ALL" || Each.local.startsWith(Pick.month)) &&
      (!Words || `${Each.about} ${Each.lines.join(" ")} ${Each.who}`.toLowerCase().includes(Words)),
  );
  const Changed = Boolean(Words) || Object.values(Pick).some((Each) => Each !== "ALL");
  const Clear = () => {
    SetTyped("");
    SetPick(NO_PICK);
    SetShown(FIRST_SHOWN);
  };
  const Days = new Map<string, typeof Found>();
  for (const Each of Found.slice(0, Shown)) Days.set(Each.local.slice(0, 10), [...(Days.get(Each.local.slice(0, 10)) ?? []), Each]);

  if (!All.length) return <EmptyState title="No Changes Yet" description="Every festival is running as planned. When an admin changes one, it is listed here." />;
  return (
    <div className="grid gap-5">
      <div className="grid w-full gap-3 min-[360px]:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_210px_200px_180px_180px]">
        <div className="relative min-[360px]:col-span-2 xl:col-span-1">
          <Search className="pointer-events-none absolute left-4 top-1/2 z-10 -translate-y-1/2 text-slate-400" size={18} />
          <input className="math-input pl-11" value={Typed} onChange={(Event) => { SetTyped(Event.target.value); SetShown(FIRST_SHOWN); }} placeholder="Search by festival, change or name" aria-label="Search changes" />
        </div>
        <select className="math-select" value={Pick.festival} onChange={(Event) => Set_("festival")(Event.target.value)} aria-label="Filter by festival">
          <option value="ALL">All Festivals</option>
          {Names.map((Each) => <option key={Each} value={Each}>{Each}</option>)}
          {All.some((Each) => !Each.key) ? <option value="EVERY">The Main Switch</option> : null}
        </select>
        <select className="math-select" value={Pick.kind} onChange={(Event) => Set_("kind")(Event.target.value)} aria-label="Filter by kind of change">
          <option value="ALL">All Changes</option>
          {KINDS.map(([Key, Text]) => <option key={Key} value={Key}>{Text}</option>)}
        </select>
        <select className="math-select" value={Pick.who} onChange={(Event) => Set_("who")(Event.target.value)} aria-label="Filter by who changed it">
          <option value="ALL">All Admins</option>
          {People.map((Each) => <option key={Each} value={Each}>{Each}</option>)}
        </select>
        <select className="math-select" value={Pick.month} onChange={(Event) => Set_("month")(Event.target.value)} aria-label="Filter by month">
          <option value="ALL">All Months</option>
          {Months.map((Each) => <option key={Each} value={Each}>{MonthTitle(Each)}</option>)}
        </select>
      </div>
      <div className="mp-fest-monthbar">
        <span className="ad-rw-sub">{Found.length} {Found.length === 1 ? "Change" : "Changes"}, Newest First</span>
        {Changed ? <ClearFilters onClick={Clear} /> : null}
      </div>
      {[...Days].map(([Day, Items]) => (
        <section key={Day || "none"} className="grid gap-2.5" aria-label={Day ? DayText(Day) : "No date"}>
          <h3 className="mp-fest-month">{Day ? DayText(Day) : "No Date"}</h3>
          <ul className="grid gap-2.5">
            {Items.map((Each) => <ChangeRow key={Each.id} item={Each} about={Each.about} time={Each.local ? TimeText(Each.local) : ""} />)}
          </ul>
        </section>
      ))}
      {Found.length > Shown ? <button type="button" className="ad-rw-quick justify-self-center" onClick={() => SetShown((Now) => Now + FIRST_SHOWN)}>Show More</button> : null}
      {Found.length ? null : <EmptyState title="No Change Matches" description="Choose another festival, kind of change, admin or month, or clear the filters." />}
    </div>
  );
}

function ChangeRow({ item, about, time }: { item: FestivalHistory; about: string; time: string }) {
  return (
    <li className="mp-fest-row is-change">
      <span className="mp-fest-thumb" aria-hidden="true">
        {item.key && item.year && IsOccasionKey(item.key)
          // eslint-disable-next-line @next/next/no-img-element
          ? <img src={OccasionArt({ key: item.key, phase: "day", toGo: 0, year: item.year }, "login-wide.webp")} alt="" />
          : <Power size={18} />}
      </span>
      <div className="grid min-w-0 gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="ad-rw-name">{about}</span>
          {item.kinds.map((Kind) => <span key={Kind} className="ad-rw-chip is-ready">{KIND_TEXT[Kind]}</span>)}
        </div>
        <span className="ad-rw-sub">{item.lines.map(Sentence).join(". ")}.</span>
      </div>
      <div className="mp-fest-who">
        <span>{item.who}</span>
        <span className="ad-rw-sub">{time}</span>
      </div>
    </li>
  );
}

// ---------- the page --------------------------------------------------------------------------

type View = "festivals" | "changes";
const VIEWS: [View, string, ReactNode][] = [
  ["festivals", "All Festivals", <PartyPopper key="i" size={16} />],
  ["changes", "Recent Changes", <History key="i" size={16} />],
];

export function AdminFestivalsPage() {
  const Params = useSearchParams();
  const Query = useQuery({ queryKey: FESTIVALS_KEY, queryFn: getFestivals });
  const [Tab, SetTab] = useState<View>(() => (Params.get("tab") === "changes" ? "changes" : "festivals"));
  const [Editing, SetEditing] = useState<string | null>(null);
  const List = Query.data;
  const Item = List?.festivals.find((Each) => IdOf(Each) === Editing) ?? null;
  const Live = List?.festivals.find((Each) => Each.status === "LIVE");

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="relative z-10">
          <p className="math-block-header"><PartyPopper size={14} />Festive Looks</p>
          <h1 className="math-title">Festivals</h1>
          <p className="math-subtitle">
            When each festival starts and ends on the sign-in page and the dashboards, and what it wishes everyone. All times are India time, and the usual look comes back by itself.
            {List ? (!List.isOn ? " All festivals are off right now." : Live ? ` ${Live.name} is on now.` : " No festival is on right now.") : ""}
          </p>
        </div>
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <div className="mp-fest-bar">
          <div role="tablist" aria-label="Festival views" className="flex min-w-0 flex-wrap gap-2">
            {VIEWS.map(([Key, Label, Icon]) => (
              <button
                key={Key}
                type="button"
                role="tab"
                aria-selected={Tab === Key}
                onClick={() => SetTab(Key)}
                className={`math-role-tab-button math-admin-tab-force inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-2xl px-4 py-2.5 text-sm font-black transition ${Tab === Key ? "is-active math-admin-tab-force-selected" : ""}`}
              >
                {Icon}{Label}
              </button>
            ))}
          </div>
          {List && Tab === "festivals" ? <MasterSwitch list={List} /> : null}
        </div>
        <div className="mt-5" role="tabpanel" aria-label={Tab === "festivals" ? "All Festivals" : "Recent Changes"}>
          {Query.isLoading ? (
            <LoadingState label="Loading" />
          ) : Query.error || !List ? (
            <ErrorState message={apiErrorMessage(Query.error)} />
          ) : Tab === "changes" ? (
            <Changes list={List} />
          ) : (
            <div className="grid gap-5">
              {List.isOn ? null : <p className="ad-rw-notice"><Power size={18} className="shrink-0" /><span>{List.offByServer ? "Festivals are switched off on the server itself, so they can't be switched on from here." : "All festivals are off. The platform shows its usual look on every day until they are switched on again."}</span></p>}
              <Calendar list={List} onEdit={(Each) => SetEditing(IdOf(Each))} />
              <p className="ad-rw-hint">Festivals with a picture are ready to change. The others show their planned dates, and open up as their look is made.</p>
            </div>
          )}
        </div>
      </section>

      {Item && List ? <Editor key={Editing} item={Item} you={List.you} onClose={() => SetEditing(null)} /> : null}
    </>
  );
}
