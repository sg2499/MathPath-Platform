"use client";

// 2026-12-16: posters on the dashboards. The Parent Referral Program is the
// first (20 Dec 2026 to 15 Jan 2027). Admin and teacher dashboards show a
// campaign banner under the header; the student dashboard opens a spotlight
// once a day (with "Don't show again", kept on the server) and puts the
// poster first in the Live Intel Feed. Every one of them opens the full
// poster. Admin › Announcements manages them.

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Check, Expand, Maximize2, Megaphone, Quote, X, ZoomIn, ZoomOut } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { createPortal } from "react-dom";

import {
  CURRENT_ANNOUNCEMENTS_KEY,
  announcementDates,
  dismissAnnouncement,
  getCurrentAnnouncements,
  posterSrc,
  type Announcement,
} from "@/lib/api/announcements";

export type AnnouncementRole = "admin" | "teacher" | "student";

const PORTAL_CLASS: Record<AnnouncementRole, string> = { admin: "ad-portal", teacher: "te-portal", student: "se-portal" };

export function useCurrentAnnouncements(Enabled: boolean) {
  return useQuery({
    queryKey: CURRENT_ANNOUNCEMENTS_KEY,
    queryFn: getCurrentAnnouncements,
    enabled: Enabled,
    staleTime: 5 * 60_000,
    refetchOnWindowFocus: false,
    retry: false,
  });
}

function Ratio(Item: Pick<Announcement, "imageWidth" | "imageHeight">) {
  return Item.imageWidth && Item.imageHeight ? Item.imageWidth / Item.imageHeight : 0.94;
}

function Tone(Item: Pick<Announcement, "phase" | "countdown">) {
  if (Item.phase === "UPCOMING") return "soon";
  return /^(Last day|Ends tomorrow)/.test(Item.countdown) ? "urgent" : "live";
}

export function CountdownPill({ item, onDark = false }: { item: Pick<Announcement, "phase" | "countdown">; onDark?: boolean }) {
  const ToneName = Tone(item);
  return (
    <span className="mp-annc-pill" data-tone={ToneName} data-on-dark={onDark ? "1" : undefined}>
      {ToneName === "soon" ? <CalendarClock size={13} aria-hidden /> : <span className="mp-annc-pill-dot" aria-hidden />}
      {item.countdown}
    </span>
  );
}

function useBodyLock(Active: boolean) {
  useEffect(() => {
    if (!Active) return;
    const Before = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = Before;
    };
  }, [Active]);
}

/** Esc closes; focus goes to the first button and comes back afterwards. */
function useDialogFocus(Active: boolean, Panel: React.RefObject<HTMLElement | null>, OnClose: () => void) {
  const CloseRef = useRef(OnClose);
  CloseRef.current = OnClose;
  useEffect(() => {
    if (!Active) return;
    const Previous = document.activeElement as HTMLElement | null;
    const Key = (Event: KeyboardEvent) => {
      if (Event.key === "Escape") {
        Event.stopPropagation();
        CloseRef.current();
        return;
      }
      if (Event.key !== "Tab" || !Panel.current) return;
      const Focusable = Array.from(Panel.current.querySelectorAll<HTMLElement>("button, [href], input, [tabindex]:not([tabindex='-1'])")).filter((Each) => !Each.hasAttribute("disabled"));
      if (!Focusable.length) return;
      const First = Focusable[0];
      const Last = Focusable[Focusable.length - 1];
      if (Event.shiftKey && document.activeElement === First) {
        Event.preventDefault();
        Last.focus();
      } else if (!Event.shiftKey && document.activeElement === Last) {
        Event.preventDefault();
        First.focus();
      }
    };
    window.addEventListener("keydown", Key, true);
    const Timer = window.setTimeout(() => Panel.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus(), 30);
    return () => {
      window.removeEventListener("keydown", Key, true);
      window.clearTimeout(Timer);
      Previous?.focus?.();
    };
  }, [Active, Panel]);
}

// ---------- the full poster --------------------------------------------------------------

export function PosterViewer({ item, open, onClose, role }: { item: Announcement | null; open: boolean; onClose: () => void; role: AnnouncementRole }) {
  const [Mounted, SetMounted] = useState(false);
  const [Zoomed, SetZoomed] = useState(false);
  const [Loaded, SetLoaded] = useState(false);
  const PanelRef = useRef<HTMLDivElement>(null);
  useEffect(() => SetMounted(true), []);
  useEffect(() => {
    SetZoomed(false);
    SetLoaded(false);
  }, [item?.id, item?.imageUrl, open]);
  const Active = open && Mounted && Boolean(item?.imageUrl);
  useBodyLock(Active);
  useDialogFocus(Active, PanelRef, onClose);
  if (!Active || !item) return null;

  const Style = { "--annc-ratio": String(Ratio(item)), "--annc-natural": `${item.imageWidth || 1400}px` } as CSSProperties;
  return createPortal(
    <div
      ref={PanelRef}
      className={`mp-annc-viewer ${PORTAL_CLASS[role]}`}
      data-role={role}
      role="dialog"
      aria-modal="true"
      aria-label={`${item.title} poster`}
      onMouseDown={(Event) => {
        if (Event.target === Event.currentTarget) onClose();
      }}
    >
      <div className="mp-annc-viewer-bar">
        <div className="mp-annc-viewer-heading">
          <p className="mp-annc-viewer-title">{item.title}</p>
          <CountdownPill item={item} onDark />
        </div>
        <div className="mp-annc-viewer-tools">
          <button type="button" className="mp-annc-icon-btn" onClick={() => SetZoomed((Now) => !Now)} aria-pressed={Zoomed} aria-label={Zoomed ? "Fit the poster to the screen" : "See the poster at full size"} title={Zoomed ? "Fit To Screen" : "Full Size"}>
            {Zoomed ? <ZoomOut size={18} /> : <ZoomIn size={18} />}
          </button>
          <button type="button" className="mp-annc-icon-btn" onClick={onClose} aria-label="Close the poster" title="Close" data-autofocus>
            <X size={19} />
          </button>
        </div>
      </div>
      <div
        className="mp-annc-viewer-stage"
        data-zoomed={Zoomed ? "1" : undefined}
        onMouseDown={(Event) => {
          if (Event.target === Event.currentTarget) onClose();
        }}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={posterSrc(item.imageUrl)}
          alt={`${item.title} poster. ${item.tagline}`.trim()}
          className="mp-annc-viewer-img"
          data-loaded={Loaded ? "1" : undefined}
          style={{ ...Style, backgroundImage: item.thumbUrl ? `url("${posterSrc(item.thumbUrl)}")` : undefined }}
          onLoad={() => SetLoaded(true)}
          onClick={() => SetZoomed((Now) => !Now)}
          draggable={false}
        />
      </div>
    </div>,
    document.body
  );
}

// ---------- admin and teacher: the campaign banner ---------------------------------------

export function AnnouncementBannerView({ item, role, onView, preview = false }: { item: Announcement; role: AnnouncementRole; onView: () => void; preview?: boolean }) {
  const Thumb = posterSrc(item.thumbUrl || item.imageUrl);
  return (
    <section className="mp-annc mp-annc-banner" data-role={role} data-preview={preview ? "1" : undefined} aria-label={`${item.title}, ${item.countdown}`}>
      <span className="mp-annc-banner-glow" aria-hidden />
      <button type="button" className="mp-annc-thumb" onClick={onView} aria-label={`View the ${item.title} poster`} style={{ "--annc-ratio": String(Ratio(item)) } as CSSProperties}>
        <span className="mp-annc-thumb-sheet" aria-hidden />
        <span className="mp-annc-thumb-face">
          {Thumb ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={Thumb} alt="" draggable={false} />
          ) : (
            <span className="mp-annc-thumb-empty">Poster</span>
          )}
        </span>
      </button>
      <div className="mp-annc-banner-copy">
        <div className="mp-annc-meta">
          <CountdownPill item={item} />
          <span className="mp-annc-dates">{announcementDates(item)}</span>
        </div>
        <h2 className="mp-annc-title">{item.title}</h2>
        {item.tagline ? <p className="mp-annc-tagline">{item.tagline}</p> : null}
        {item.points.length ? (
          <ul className="mp-annc-points" aria-label="Key points">
            {item.points.map((Point) => (
              <li key={Point}>
                <Check size={13} strokeWidth={3} aria-hidden />
                {Point}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
      <button type="button" className="mp-annc-action" onClick={onView}>
        <Expand size={16} />
        View Poster
      </button>
    </section>
  );
}

/** Under the admin and teacher dashboard headers. Shows nothing when there is
 *  no announcement for this role today. */
export function DashboardAnnouncements({ role, enabled }: { role: "admin" | "teacher"; enabled: boolean }) {
  const Query = useCurrentAnnouncements(enabled);
  const [Open, SetOpen] = useState<Announcement | null>(null);
  const Items = Query.data ?? [];
  if (!Items.length) return null;
  return (
    <>
      {Items.map((Item) => (
        <AnnouncementBannerView key={Item.id} item={Item} role={role} onView={() => SetOpen(Item)} />
      ))}
      <PosterViewer item={Open} open={Boolean(Open)} onClose={() => SetOpen(null)} role={role} />
    </>
  );
}

// ---------- student: the spotlight ---------------------------------------------------------

const SEEN_PREFIX = "mp:announcement-seen:";

function IndiaToday() {
  try {
    return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

function SeenToday(Id: string) {
  try {
    return window.localStorage.getItem(SEEN_PREFIX + Id) === IndiaToday();
  } catch {
    return false;
  }
}

function MarkSeen(Id: string) {
  try {
    window.localStorage.setItem(SEEN_PREFIX + Id, IndiaToday());
  } catch {
    // private window or blocked storage: it shows again next time, which is fine
  }
}

/** Another full-screen moment (a rank-up, a badge, a reward) goes first. */
function SomethingElseIsOpen() {
  return Boolean(document.querySelector('[aria-modal="true"], .se-rankfall, .mp-bs-stage'));
}

export function StudentSpotlight({ items, onViewPoster }: { items: Announcement[]; onViewPoster: (Item: Announcement) => void }) {
  const Client = useQueryClient();
  const Candidate = items.find((Item) => Item.imageUrl && !Item.dismissed) ?? null;
  const [Shown, SetShown] = useState<Announcement | null>(null);
  const [NeverAgain, SetNeverAgain] = useState(false);
  const [Mounted, SetMounted] = useState(false);
  const PanelRef = useRef<HTMLDivElement>(null);
  const Checked = useRef<string | null>(null);
  useEffect(() => SetMounted(true), []);

  useEffect(() => {
    if (!Candidate || Checked.current === Candidate.id) return;
    Checked.current = Candidate.id;
    if (SeenToday(Candidate.id)) return;
    let Tries = 0;
    let Timer = 0;
    const Try = () => {
      Tries += 1;
      if (SomethingElseIsOpen() && Tries < 20) {
        Timer = window.setTimeout(Try, 1500);
        return;
      }
      if (!SomethingElseIsOpen()) SetShown(Candidate);
    };
    Timer = window.setTimeout(Try, 900);
    return () => window.clearTimeout(Timer);
  }, [Candidate]);

  const Close = useCallback(() => {
    if (!Shown) return;
    MarkSeen(Shown.id);
    if (NeverAgain) {
      const Id = Shown.id;
      dismissAnnouncement(Id)
        .then(() => Client.setQueryData<Announcement[]>(CURRENT_ANNOUNCEMENTS_KEY, (Now) => (Now ?? []).map((Each) => (Each.id === Id ? { ...Each, dismissed: true } : Each))))
        .catch(() => undefined); // it was marked seen for today either way
    }
    SetShown(null);
  }, [Shown, NeverAgain, Client]);

  const Active = Mounted && Boolean(Shown);
  useBodyLock(Active);
  useDialogFocus(Active, PanelRef, Close);
  if (!Active || !Shown) return null;

  const Style = { "--annc-ratio": String(Ratio(Shown)) } as CSSProperties;
  const Thumb = posterSrc(Shown.thumbUrl || Shown.imageUrl);
  return createPortal(
    <div
      className="mp-annc-spot se-portal"
      data-role="student"
      onMouseDown={(Event) => {
        if (Event.target === Event.currentTarget) Close();
      }}
    >
      <div ref={PanelRef} className="mp-annc mp-annc-spot-card" data-role="student" role="dialog" aria-modal="true" aria-labelledby="mp-annc-spot-title" aria-describedby="mp-annc-spot-line">
        <div className="mp-annc-spot-art">
          {Thumb ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={Thumb} alt="" className="mp-annc-spot-ambient" aria-hidden draggable={false} />
          ) : null}
          <button
            type="button"
            className="mp-annc-spot-poster"
            style={Style}
            onClick={() => {
              const Item = Shown;
              MarkSeen(Item.id);
              SetShown(null);
              onViewPoster(Item);
            }}
            aria-label="See the poster at full size"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={posterSrc(Shown.imageUrl)} alt={`${Shown.title} poster`} draggable={false} style={{ backgroundImage: Thumb ? `url("${Thumb}")` : undefined }} />
            <span className="mp-annc-spot-zoom" aria-hidden>
              <Maximize2 size={14} />
              Full Size
            </span>
          </button>
        </div>
        <div className="mp-annc-spot-body">
          <button type="button" className="mp-annc-spot-close" onClick={Close} aria-label="Close">
            <X size={18} />
          </button>
          <div className="mp-annc-meta">
            <CountdownPill item={Shown} />
          </div>
          <h2 id="mp-annc-spot-title" className="mp-annc-spot-title">{Shown.title}</h2>
          {Shown.tagline ? <p id="mp-annc-spot-line" className="mp-annc-spot-tagline">{Shown.tagline}</p> : <span id="mp-annc-spot-line" hidden />}
          {Shown.points.length ? (
            <ul className="mp-annc-spot-points">
              {Shown.points.map((Point) => (
                <li key={Point}>
                  <span className="mp-annc-spot-tick" aria-hidden>
                    <Check size={14} strokeWidth={3} />
                  </span>
                  {Point}
                </li>
              ))}
            </ul>
          ) : null}
          <p className="mp-annc-spot-dates">
            <CalendarClock size={15} aria-hidden />
            {announcementDates(Shown)}
          </p>
          <div className="mp-annc-spot-foot">
            <label className="mp-annc-check">
              <input type="checkbox" checked={NeverAgain} onChange={(Event) => SetNeverAgain(Event.target.checked)} />
              <span className="mp-annc-check-box" aria-hidden>
                <Check size={12} strokeWidth={3.4} />
              </span>
              Don&apos;t show this again
            </label>
            <button type="button" className="mp-annc-action" onClick={Close} data-autofocus>
              Got It
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
}

/** The poster as a small tilted card, for the student's Live Intel Feed. */
export function PosterSlideArt({ item }: { item: Announcement }) {
  const Thumb = posterSrc(item.thumbUrl || item.imageUrl);
  return (
    <span className="mp-annc-slide-art" style={{ "--annc-ratio": String(Ratio(item)) } as CSSProperties} aria-hidden>
      <span className="mp-annc-thumb-sheet" />
      <span className="mp-annc-thumb-face">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {Thumb ? <img src={Thumb} alt="" draggable={false} /> : null}
      </span>
    </span>
  );
}

/** The student dashboard's own poster card: the poster on the light of its own
 *  colours, with the countdown, key points and View Poster beside it. */
export function StudentPosterCard({ item, onView }: { item: Announcement; onView: () => void }) {
  const Thumb = posterSrc(item.thumbUrl || item.imageUrl);
  return (
    <section className="mp-annc mp-annc-card" data-role="student" aria-label={`${item.title}, ${item.countdown}`}>
      <button type="button" className="mp-annc-card-art" onClick={onView} aria-label={`View the ${item.title} poster`}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {Thumb ? <img src={Thumb} alt="" className="mp-annc-spot-ambient" aria-hidden draggable={false} /> : null}
        <span className="mp-annc-card-poster" style={{ "--annc-ratio": String(Ratio(item)) } as CSSProperties}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {Thumb ? <img src={Thumb} alt="" draggable={false} /> : null}
        </span>
      </button>
      <div className="mp-annc-card-body">
        <div className="mp-annc-meta">
          <CountdownPill item={item} />
          <span className="mp-annc-dates">{announcementDates(item)}</span>
        </div>
        <h2 className="mp-annc-card-title">{item.title}</h2>
        {item.tagline ? <p className="mp-annc-card-tagline">{item.tagline}</p> : null}
        {item.points.length ? (
          <ul className="mp-annc-points" aria-label="Key points">
            {item.points.map((Point) => (
              <li key={Point}>
                <Check size={13} strokeWidth={3} aria-hidden />
                {Point}
              </li>
            ))}
          </ul>
        ) : null}
        <button type="button" className="mp-annc-action mp-annc-card-cta" onClick={onView}>
          <Expand size={16} />
          View Poster
        </button>
      </div>
    </section>
  );
}

/** Student lobby: switch between the campaign poster and the usual quotes.
 *  Shown only while a campaign is live. */
export function PosterQuoteToggle({ showingQuotes, onChange }: { showingQuotes: boolean; onChange: (ShowQuotes: boolean) => void }) {
  return (
    <div className="mp-annc-toggle" role="group" aria-label="Show the poster or the quotes">
      <button type="button" aria-pressed={!showingQuotes} onClick={() => onChange(false)}>
        <Megaphone size={14} aria-hidden />
        Poster
      </button>
      <button type="button" aria-pressed={showingQuotes} onClick={() => onChange(true)}>
        <Quote size={14} aria-hidden />
        Quotes
      </button>
    </div>
  );
}
