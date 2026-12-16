"use client";

// 2026-12-16: Admin › Announcements. Posters on the dashboards: add one with
// its title, a short line, up to three key points, dates and who sees it;
// switch it on once the poster is in. It shows from its start date (or before,
// as a teaser) to its end date, India time, and then disappears by itself.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ImagePlus, Loader2, Megaphone, Pencil, Plus, Power, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { AnnouncementBannerView, PosterSlideArt, PosterViewer, CountdownPill } from "@/components/announcements/Announcements";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PaymentsDialog } from "@/components/payments/PaymentsUi";
import { apiErrorMessage } from "@/lib/api";
import {
  CURRENT_ANNOUNCEMENTS_KEY,
  announcementDates,
  createAnnouncement,
  deleteAnnouncement,
  getAdminAnnouncements,
  posterSrc,
  updateAnnouncement,
  uploadAnnouncementPoster,
  type Announcement,
  type AnnouncementAudience,
  type AnnouncementStatus,
} from "@/lib/api/announcements";

const KEY = ["admin", "announcements"] as const;
const AUDIENCES: [AnnouncementAudience, string][] = [
  ["STUDENT", "Students"],
  ["TEACHER", "Teachers"],
  ["ADMIN", "Admin"],
];
const STATUS_TEXT: Record<AnnouncementStatus, string> = { LIVE: "Live", TEASER: "Teaser", SCHEDULED: "Scheduled", OFF: "Off", ENDED: "Ended" };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MAX_POSTER_BYTES = 8 * 1024 * 1024;

function useInvalidate() {
  const Client = useQueryClient();
  return () => {
    Client.invalidateQueries({ queryKey: KEY });
    Client.invalidateQueries({ queryKey: CURRENT_ANNOUNCEMENTS_KEY });
  };
}

function Audiences(List: AnnouncementAudience[]) {
  return AUDIENCES.filter(([Key]) => List.includes(Key)).map(([, Label]) => Label).join(", ");
}

// ---------- the preview works out the same wording as the server ---------------------------

function ParseDay(Value: string) {
  const [Y, M, D] = Value.split("-").map(Number);
  return Y && M && D ? Date.UTC(Y, M - 1, D) : NaN;
}

function DayText(Value: string, Year = true) {
  const [Y, M, D] = Value.split("-").map(Number);
  if (!Y || !M || !D) return "";
  return Year ? `${D} ${MONTHS[M - 1]} ${Y}` : `${D} ${MONTHS[M - 1]}`;
}

function PreviewWording(StartsOn: string, EndsOn: string, Today: string) {
  const T = ParseDay(Today);
  const S = ParseDay(StartsOn);
  const E = ParseDay(EndsOn);
  if ([T, S, E].some(Number.isNaN)) return { phase: "UPCOMING" as const, countdown: "Choose the dates" };
  const Day = 86_400_000;
  if (T < S) {
    const Days = Math.round((S - T) / Day);
    return { phase: "UPCOMING" as const, countdown: Days === 1 ? "Starts tomorrow" : `Starts ${DayText(StartsOn, false)}` };
  }
  const Left = Math.round((E - T) / Day);
  if (T > E) return { phase: "LIVE" as const, countdown: "Ended" };
  return { phase: "LIVE" as const, countdown: Left <= 0 ? "Last day today" : Left === 1 ? "Ends tomorrow" : `Ends in ${Left} days` };
}

// ---------- the editor -----------------------------------------------------------------------

type Draft = {
  title: string;
  tagline: string;
  points: [string, string, string];
  startsOn: string;
  endsOn: string;
  showBeforeStart: boolean;
  audiences: AnnouncementAudience[];
  isActive: boolean;
};

const EMPTY: Draft = { title: "", tagline: "", points: ["", "", ""], startsOn: "", endsOn: "", showBeforeStart: true, audiences: ["STUDENT", "TEACHER", "ADMIN"], isActive: true };

function Editor({ item, today, onClose }: { item: Announcement | "new" | null; today: string; onClose: () => void }) {
  const Invalidate = useInvalidate();
  const Existing = item && item !== "new" ? item : null;
  const [Draft_, SetDraft] = useState<Draft>(EMPTY);
  const [File_, SetFile] = useState<File | null>(null);
  const [Local, SetLocal] = useState<{ url: string; width: number; height: number } | null>(null);
  const [Error, SetError] = useState<string | null>(null);
  const [Saving, SetSaving] = useState(false);
  const FileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    SetError(null);
    SetFile(null);
    SetLocal(null);
    SetDraft(
      Existing
        ? {
            title: Existing.title,
            tagline: Existing.tagline,
            points: [Existing.points[0] ?? "", Existing.points[1] ?? "", Existing.points[2] ?? ""],
            startsOn: Existing.startsOn,
            endsOn: Existing.endsOn,
            showBeforeStart: Existing.showBeforeStart,
            audiences: Existing.audiences,
            isActive: Existing.isActive,
          }
        : EMPTY
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [item]);
  useEffect(() => () => { if (Local) URL.revokeObjectURL(Local.url); }, [Local]);

  const Wording = PreviewWording(Draft_.startsOn, Draft_.endsOn, today);
  const HasPoster = Boolean(Local || Existing?.imageUrl);
  const PreviewItem: Announcement = useMemo(
    () => ({
      id: Existing?.id ?? "preview",
      title: Draft_.title.trim() || "Your Title",
      tagline: Draft_.tagline.trim(),
      points: Draft_.points.map((Point) => Point.trim()).filter(Boolean),
      imageUrl: Local?.url ?? Existing?.imageUrl ?? null,
      thumbUrl: Local?.url ?? Existing?.thumbUrl ?? null,
      imageWidth: Local?.width ?? Existing?.imageWidth ?? null,
      imageHeight: Local?.height ?? Existing?.imageHeight ?? null,
      startsOn: Draft_.startsOn,
      endsOn: Draft_.endsOn,
      startsOnText: DayText(Draft_.startsOn) || "Start date",
      endsOnText: DayText(Draft_.endsOn) || "End date",
      showBeforeStart: Draft_.showBeforeStart,
      audiences: Draft_.audiences,
      isActive: Draft_.isActive,
      sortOrder: 0,
      phase: Wording.phase,
      status: "LIVE",
      countdown: Wording.countdown,
      dismissed: false,
    }),
    [Draft_, Local, Existing, Wording.phase, Wording.countdown]
  );

  if (!item) return null;
  const Set_ = <K extends keyof Draft>(Key: K, Value: Draft[K]) => SetDraft((Current) => ({ ...Current, [Key]: Value }));
  const SetPoint = (Index: number, Value: string) =>
    SetDraft((Current) => {
      const Points = [...Current.points] as Draft["points"];
      Points[Index] = Value;
      return { ...Current, points: Points };
    });
  const ToggleAudience = (Key: AnnouncementAudience) =>
    SetDraft((Current) => ({ ...Current, audiences: Current.audiences.includes(Key) ? Current.audiences.filter((Each) => Each !== Key) : [...Current.audiences, Key] }));

  const PickFile = (Picked: File | null) => {
    SetError(null);
    if (!Picked) return;
    if (!/^image\/(jpeg|png|webp)$/.test(Picked.type)) return SetError("Use a JPG, PNG or WebP image.");
    if (Picked.size > MAX_POSTER_BYTES) return SetError("The poster is bigger than 8 MB. Choose a smaller file.");
    const Url = URL.createObjectURL(Picked);
    const Probe = new Image();
    Probe.onload = () => {
      if (Probe.naturalWidth < 400 || Probe.naturalHeight < 400) {
        URL.revokeObjectURL(Url);
        SetError("The poster is too small. Use one at least 400 × 400 pixels.");
        return;
      }
      SetFile(Picked);
      SetLocal({ url: Url, width: Probe.naturalWidth, height: Probe.naturalHeight });
    };
    Probe.onerror = () => {
      URL.revokeObjectURL(Url);
      SetError("That file isn't an image we can read. Use a JPG, PNG or WebP.");
    };
    Probe.src = Url;
  };

  const Save = async () => {
    SetError(null);
    if (Draft_.title.trim().length < 3) return SetError("Give it a title of at least 3 characters.");
    if (!Draft_.startsOn || !Draft_.endsOn) return SetError("Choose the start and end dates.");
    if (Draft_.endsOn < Draft_.startsOn) return SetError("The end date must be on or after the start date.");
    if (!Draft_.audiences.length) return SetError("Choose who sees it: students, teachers or admin.");
    if (Draft_.isActive && !HasPoster) return SetError("Add the poster before switching it on, or switch it off for now.");
    const Payload = {
      title: Draft_.title,
      tagline: Draft_.tagline.trim() || null,
      points: Draft_.points.map((Point) => Point.trim()).filter(Boolean),
      startsOn: Draft_.startsOn,
      endsOn: Draft_.endsOn,
      showBeforeStart: Draft_.showBeforeStart,
      audiences: Draft_.audiences,
    };
    SetSaving(true);
    try {
      // the poster goes in before it is switched on, so no dashboard ever
      // shows an announcement without its poster
      const Saved = Existing ? await updateAnnouncement(Existing.id, { ...Payload, ...(Draft_.isActive ? {} : { isActive: false }) }) : await createAnnouncement(Payload);
      if (File_) await uploadAnnouncementPoster(Saved.announcement.id, File_);
      if (Draft_.isActive && !Saved.announcement.isActive) await updateAnnouncement(Saved.announcement.id, { isActive: true });
      Invalidate();
      onClose();
    } catch (Problem) {
      Invalidate();
      SetError(apiErrorMessage(Problem));
    } finally {
      SetSaving(false);
    }
  };

  const Poster = Local?.url ?? (Existing?.imageUrl ? posterSrc(Existing.thumbUrl || Existing.imageUrl) : null);
  return (
    <PaymentsDialog
      open
      wide
      title={Existing ? "Edit Announcement" : "New Announcement"}
      kicker={Existing ? Existing.title : "Announcements"}
      onClose={onClose}
      footer={
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="math-button-secondary" onClick={onClose} disabled={Saving}>Cancel</button>
          <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={Save} disabled={Saving}>
            {Saving ? <Loader2 size={16} className="animate-spin" /> : <Check size={16} />} {Existing ? "Save Changes" : "Add Announcement"}
          </button>
        </div>
      }
    >
      <div className="grid gap-6">
        <div className="grid gap-4">
          <div className="grid gap-2">
            <span className="ad-rw-label">Poster</span>
            <div className="flex flex-wrap items-stretch gap-3">
              {Poster ? (
                <span className="mp-annc-admin-thumb" style={{ "--annc-ratio": String(PreviewItem.imageWidth && PreviewItem.imageHeight ? PreviewItem.imageWidth / PreviewItem.imageHeight : 0.94), width: 88 } as CSSProperties}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={Poster} alt="The poster" />
                </span>
              ) : null}
              <button
                type="button"
                className="ad-rw-drop min-w-0 flex-1"
                onClick={() => FileRef.current?.click()}
                onDragOver={(Event) => Event.preventDefault()}
                onDrop={(Event) => {
                  Event.preventDefault();
                  PickFile(Event.dataTransfer.files?.[0] ?? null);
                }}
              >
                <ImagePlus size={20} />
                <span>{Poster ? "Change Poster" : "Choose The Poster"}</span>
                <span className="ad-rw-hint">JPG, PNG or WebP, up to 8 MB. Kept sharp for the full-screen view, with a small copy for the dashboards.</span>
              </button>
            </div>
            <input ref={FileRef} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(Event) => { PickFile(Event.target.files?.[0] ?? null); Event.target.value = ""; }} aria-label="Poster image" />
          </div>
          <label className="grid gap-2">
            <span className="ad-rw-label">Title</span>
            <input className="math-input" maxLength={80} value={Draft_.title} onChange={(Event) => Set_("title", Event.target.value)} placeholder="For example: Parent Referral Program" />
          </label>
          <label className="grid gap-2">
            <span className="ad-rw-label">Short Line</span>
            <input className="math-input" maxLength={160} value={Draft_.tagline} onChange={(Event) => Set_("tagline", Event.target.value)} placeholder="For example: Welcome 2027 in style with MathPath" />
          </label>
          <div className="grid gap-2">
            <span className="ad-rw-label">Key Points</span>
            <div className="grid gap-2">
              {Draft_.points.map((Point, Index) => (
                <input key={Index} className="math-input" maxLength={40} value={Point} onChange={(Event) => SetPoint(Index, Event.target.value)} placeholder={["₹500 per admission", "Adjusted against fees", "No maximum limit"][Index]} aria-label={`Key point ${Index + 1}`} />
              ))}
            </div>
            <span className="ad-rw-hint">Up to three, 40 characters each. Shown as chips on the banner and as a list on the student spotlight. Leave any blank.</span>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="grid gap-2">
              <span className="ad-rw-label">Starts On</span>
              <input type="date" className="math-input" value={Draft_.startsOn} onChange={(Event) => Set_("startsOn", Event.target.value)} />
            </label>
            <label className="grid gap-2">
              <span className="ad-rw-label">Ends On</span>
              <input type="date" className="math-input" value={Draft_.endsOn} min={Draft_.startsOn || undefined} onChange={(Event) => Set_("endsOn", Event.target.value)} />
            </label>
          </div>
          <div className="grid gap-2">
            <span className="ad-rw-label">Who Sees It</span>
            <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Who sees it">
              {AUDIENCES.map(([Key, Label]) => (
                <button key={Key} type="button" className={`ad-rw-quick ${Draft_.audiences.includes(Key) ? "is-on" : ""}`} aria-pressed={Draft_.audiences.includes(Key)} onClick={() => ToggleAudience(Key)}>
                  {Label}
                </button>
              ))}
            </div>
            <span className="ad-rw-hint">Students get a full-screen spotlight once a day and the first slide of their Live Intel Feed. Teachers and admin get a banner on their dashboard.</span>
          </div>
          <label className="ad-rw-toggle">
            <input type="checkbox" checked={Draft_.showBeforeStart} onChange={(Event) => Set_("showBeforeStart", Event.target.checked)} />
            <span>
              <span className="ad-rw-name block">Show It Before It Starts</span>
              <span className="ad-rw-sub">As a teaser that says when it starts{Draft_.startsOn ? ` (“Starts ${DayText(Draft_.startsOn, false)}”)` : ""}. Switch off to keep it hidden until the start date.</span>
            </span>
          </label>
          <label className="ad-rw-toggle">
            <input type="checkbox" checked={Draft_.isActive} onChange={(Event) => Set_("isActive", Event.target.checked)} />
            <span>
              <span className="ad-rw-name block">On The Dashboards</span>
              <span className="ad-rw-sub">Switch off to take it down at once. After the end date it comes down by itself.</span>
            </span>
          </label>
          {Error ? <ErrorState message={Error} /> : null}
        </div>

        <div className="mp-annc-admin-preview">
          <span className="ad-rw-label">Preview</span>
          <span className="ad-rw-hint">How it reads today on the admin dashboard, and as the first slide of a student&apos;s Live Intel Feed. Teachers see the banner in their own colours.</span>
          <AnnouncementBannerView item={PreviewItem} role="admin" onView={() => undefined} preview />
          <div className="mp-annc-admin-slide">
            {PreviewItem.imageUrl ? <PosterSlideArt item={PreviewItem} /> : null}
            <span className="min-w-0">
              <span className="mp-annc-admin-slide-title">{PreviewItem.title}</span>
              <span className="mp-annc-admin-slide-text mp-annc-slide-line">
                <CountdownPill item={PreviewItem} />
                {PreviewItem.tagline ? <span>{PreviewItem.tagline}</span> : null}
              </span>
            </span>
          </div>
        </div>
      </div>
    </PaymentsDialog>
  );
}

// ---------- the list -------------------------------------------------------------------------

function Row({ item, onEdit, onView }: { item: Announcement; onEdit: () => void; onView: () => void }) {
  const Invalidate = useInvalidate();
  const [Confirming, SetConfirming] = useState(false);
  const [Error, SetError] = useState<string | null>(null);
  const Toggle = useMutation({
    mutationFn: () => updateAnnouncement(item.id, { isActive: !item.isActive }),
    onSuccess: Invalidate,
    onError: (Problem) => SetError(apiErrorMessage(Problem)),
  });
  const Remove = useMutation({
    mutationFn: () => deleteAnnouncement(item.id),
    onSuccess: Invalidate,
    onError: (Problem) => SetError(apiErrorMessage(Problem)),
  });
  const Thumb = posterSrc(item.thumbUrl || item.imageUrl);
  const Ratio = item.imageWidth && item.imageHeight ? item.imageWidth / item.imageHeight : 0.94;
  return (
    <li className="mp-annc-admin-row">
      <button type="button" className="mp-annc-admin-thumb" style={{ "--annc-ratio": String(Ratio) } as CSSProperties} onClick={onView} disabled={!Thumb} aria-label={Thumb ? `View the ${item.title} poster` : "No poster yet"}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {Thumb ? <img src={Thumb} alt="" /> : <ImagePlus size={18} />}
      </button>
      <div className="grid min-w-0 gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="ad-rw-name">{item.title}</span>
          <span className="mp-annc-status" data-status={item.status}>{STATUS_TEXT[item.status]}</span>
          {item.status === "LIVE" || item.status === "TEASER" ? <span className="ad-rw-sub">{item.countdown}</span> : null}
        </div>
        <span className="ad-rw-sub">
          {announcementDates(item)}. For {Audiences(item.audiences)}.
          {item.showBeforeStart ? " Shown as a teaser before it starts." : ""}
          {!item.imageUrl ? " Add the poster to switch it on." : ""}
        </span>
        {item.tagline ? <span className="ad-rw-hint">{item.tagline}</span> : null}
        {Error ? <ErrorState message={Error} /> : null}
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        {Confirming ? (
          <span className="mp-annc-confirm" role="group" aria-label="Confirm delete">
            <span className="ad-rw-sub">Delete it for good?</span>
            <button type="button" className="math-role-action-button h-9 px-3" onClick={() => SetConfirming(false)} disabled={Remove.isPending}>Keep</button>
            <button type="button" className="math-button-primary inline-flex h-9 items-center gap-2 !bg-rose-600" onClick={() => Remove.mutate()} disabled={Remove.isPending}>
              {Remove.isPending ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />} Delete
            </button>
          </span>
        ) : (
          <>
            <button type="button" className="math-role-action-button inline-flex h-9 items-center gap-2 px-3" onClick={() => Toggle.mutate()} disabled={Toggle.isPending || (!item.isActive && !item.imageUrl)} aria-pressed={item.isActive}>
              {Toggle.isPending ? <Loader2 size={15} className="animate-spin" /> : <Power size={15} />}
              {item.isActive ? "Switch Off" : "Switch On"}
            </button>
            <button type="button" className="math-role-action-button inline-flex h-9 items-center gap-2 px-3" onClick={onEdit}>
              <Pencil size={15} /> Edit
            </button>
            <button type="button" className="math-role-action-button inline-flex h-9 items-center gap-2 px-3" onClick={() => SetConfirming(true)} aria-label={`Delete ${item.title}`}>
              <Trash2 size={15} />
            </button>
          </>
        )}
      </div>
    </li>
  );
}

function Section({ title, description, children, action }: { title: string; description: ReactNode; children: ReactNode; action?: ReactNode }) {
  return (
    <div className="ad-rw-panel">
      <div className="mp-headbar ad-rw-head">
        <h2 className="mp-headbar-head ad-rw-h2">{title}</h2>
        <p className="mp-headbar-desc ad-rw-desc">{description}</p>
        {action ? <div className="mp-headbar-act flex flex-wrap gap-2">{action}</div> : null}
      </div>
      {children}
    </div>
  );
}

export function AdminAnnouncementsPage() {
  const Query = useQuery({ queryKey: KEY, queryFn: getAdminAnnouncements });
  const [Editing, SetEditing] = useState<Announcement | "new" | null>(null);
  const [Viewing, SetViewing] = useState<Announcement | null>(null);
  const List = Query.data?.announcements ?? [];
  const Today = Query.data?.today ?? "";
  const Current = List.filter((Item) => Item.status !== "ENDED");
  const Ended = List.filter((Item) => Item.status === "ENDED");
  const Live = List.filter((Item) => Item.status === "LIVE" || Item.status === "TEASER").length;

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="relative z-10">
          <p className="math-block-header"><Megaphone size={14} />Dashboards</p>
          <h1 className="math-title">Announcements</h1>
          <p className="math-subtitle">
            Posters on the student, teacher and admin dashboards. Each shows from its start date to its end date, India time, and comes down by itself after.
            {Query.data ? ` ${Live ? `${Live} on the dashboards now.` : "Nothing on the dashboards right now."}` : ""}
          </p>
        </div>
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <Section
          title="Current And Upcoming"
          description="Students see a spotlight once a day (they can tick Don't show again) and the poster first in their Live Intel Feed. Teachers and admin see a banner under their dashboard header."
          action={
            <button type="button" className="math-button-primary inline-flex items-center gap-2" onClick={() => SetEditing("new")}>
              <Plus size={16} /> New Announcement
            </button>
          }
        >
          {Query.isLoading ? (
            <LoadingState label="Loading" />
          ) : Query.error ? (
            <ErrorState message={apiErrorMessage(Query.error)} />
          ) : Current.length ? (
            <ul>
              {Current.map((Item) => (
                <Row key={Item.id} item={Item} onEdit={() => SetEditing(Item)} onView={() => SetViewing(Item)} />
              ))}
            </ul>
          ) : (
            <div className="ad-rw-empty">
              <span className="ad-rw-empty-icon"><Megaphone size={20} /></span>
              <p className="ad-rw-empty-title">No Announcements On The Way</p>
              <p>Add one with its poster and dates to put it on the dashboards.</p>
            </div>
          )}
        </Section>
        {Ended.length ? (
          <Section title="Ended" description="Past announcements. Edit the dates to run one again.">
            <ul>
              {Ended.map((Item) => (
                <Row key={Item.id} item={Item} onEdit={() => SetEditing(Item)} onView={() => SetViewing(Item)} />
              ))}
            </ul>
          </Section>
        ) : null}
      </section>

      <Editor item={Editing} today={Today} onClose={() => SetEditing(null)} />
      <PosterViewer item={Viewing} open={Boolean(Viewing)} onClose={() => SetViewing(null)} role="admin" />
    </>
  );
}
