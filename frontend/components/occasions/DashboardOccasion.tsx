"use client";

// 2026-12-25 (Shailesh): festivals and special days on the three dashboards.
//
//  * the cut scene opens once per person per festival (the server remembers).
//    It normally plays straight after sign-in (app/login/_occasion); here it
//    is for someone already signed in, and for a student whose birthday card
//    went first. An assessment that is on, or about to start, is never
//    interrupted;
//  * for the rest of the day the header wears the day's lights, and the pill
//    beside its label plays the scene again.
//
// If anything here fails, the dashboard is simply the usual dashboard.

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { getOccasionToday, markOccasionSeen, OCCASION_KEY, type OccasionToday } from "@/lib/api/occasions";
import { IsOccasionKey, OCCASIONS, OccasionArt, OccasionLookName, OccasionMarks, OccasionWords, type OccasionKey, type OccasionNow } from "@/lib/occasions";
import { OccasionOverlay, WarmOccasionScene } from "./OccasionOverlay";
import { JustPlayed, RememberHere, SavesData, SeenHere } from "./occasionMemory";
import "./occasions.css";
import "./festivals-2027.css";

const SomethingElseIsOpen = () => Boolean(document.querySelector('[aria-modal="true"]'));

export type DashboardOccasionState = {
  Item: OccasionToday | null;
  Key: OccasionKey | null;
  Now: OccasionNow | null;
  /** What the header is marked with, for the day's colours. */
  Marks: ReturnType<typeof OccasionMarks>;
  /** Whether the poster pop-up may open: not on the visit that plays the scene. */
  PosterAllowed: boolean;
  Replay: () => void;
  /** The scene has just closed: the pill shows where to find it again. */
  Glow: boolean;
  Overlay: ReactNode;
};

/**
 * Ready: the person is signed in. Wait: a birthday card may still be about to
 * open. Hold: an assessment matters more right now; only the pill shows.
 */
export function useDashboardOccasion({ Ready, Wait = false, Hold: HoldHere = false }: { Ready: boolean; Wait?: boolean; Hold?: boolean }): DashboardOccasionState {
  const Client = useQueryClient();
  const Query = useQuery({ queryKey: OCCASION_KEY, queryFn: getOccasionToday, enabled: Ready, staleTime: 5 * 60_000, retry: false, refetchOnWindowFocus: true, refetchInterval: 10 * 60_000 });
  const Item = Query.data ?? null;
  const Key = Item && IsOccasionKey(Item.key) ? Item.key : null;
  const Now: OccasionNow | null = Item && Key ? { key: Key, phase: Item.phase, toGo: Item.toGo, year: Item.year, scene: Item.scene, day: Item.day } : null;
  const [Open, SetOpen] = useState(false);
  const [PlayedNow, SetPlayedNow] = useState(false);
  const [Glow, SetGlow] = useState(false);
  const Hold = HoldHere || Item?.hold === "assessment";
  const Waiting = Wait && Item?.hold === "birthday";
  const Tried = useRef("");
  const HoldRef = useRef(Hold);
  HoldRef.current = Hold;

  const WillPlay = Boolean(Item && Key && !Item.seen && !Hold);

  useEffect(() => {
    if (!Ready || !Item || !Key || Item.seen || Hold || Waiting) return;
    const Mark = `${Item.day}:${Key}`;
    if (Tried.current === Mark || SeenHere(Item.key, Item.personId) || SavesData()) return;
    let Stopped = false;
    let Timer = 0;
    // opens at once, unless the tab is out of view or something else is open
    const Try = () => {
      if (Stopped || HoldRef.current) return;
      if (document.hidden) {
        // a tab in the background waits, however long, until it is looked at
        document.addEventListener("visibilitychange", Try, { once: true });
        return;
      }
      if (SomethingElseIsOpen()) {
        Timer = window.setTimeout(Try, 900);
        return;
      }
      Tried.current = Mark;
      SetPlayedNow(true);
      SetOpen(true);
    };
    Timer = window.setTimeout(Try, Item.hold === "birthday" ? 600 : 0);
    return () => {
      Stopped = true;
      window.clearTimeout(Timer);
      document.removeEventListener("visibilitychange", Try);
    };
  }, [Ready, Item, Key, Hold, Waiting]);

  // it played over the sign-in page a moment ago
  useEffect(() => {
    if (JustPlayed()) SetGlow(true);
  }, []);

  // the greeting's button starts it at once: what it needs is already here
  const Year = Item?.year;
  const CanPlay = Boolean(Key && Year && Item?.phase !== "soon" && Item?.scene !== false);
  useEffect(() => {
    if (!CanPlay || !Key || !Year || SavesData()) return;
    const Timer = window.setTimeout(() => WarmOccasionScene({ key: Key, year: Year }), 2500);
    return () => window.clearTimeout(Timer);
  }, [CanPlay, Key, Year]);

  const Close = useCallback(() => {
    SetOpen(false);
    SetGlow(true);
    if (!Item || !Key || Item.seen) return;
    RememberHere(Item.key, Item.personId);
    Client.setQueryData<OccasionToday | null>(OCCASION_KEY, { ...Item, seen: true });
    markOccasionSeen(Key).catch(() => undefined); // this device remembers it either way
  }, [Client, Item, Key]);

  const Replay = useCallback(() => {
    if (!Key || Item?.phase === "soon" || Item?.scene === false) return;
    SetGlow(false);
    SetPlayedNow(true); // and no poster on top of it when it closes
    SetOpen(true);
  }, [Key, Item?.phase, Item?.scene]);

  return {
    Item,
    Key,
    Now,
    Marks: OccasionMarks(Now),
    PosterAllowed: Query.isFetched && !JustPlayed() && !Open && !PlayedNow && !(WillPlay && Item && !SeenHere(Item.key, Item.personId) && !SavesData()),
    Replay,
    Glow,
    Overlay: Open && Item && Key ? <OccasionOverlay Occasion={{ key: Key, year: Item.year }} Wish={Item} OnDone={Close} /> : null,
  };
}

/** The day's picture behind the dashboard header, with lights along its top and something small moving over it.
 *  Plain: the small sample on the Festivals page. */
export function OccasionTrim({ State, Student = false, Plain = false }: { State: Pick<DashboardOccasionState, "Now">; Student?: boolean; Plain?: boolean }) {
  const { Now } = State;
  if (!Now) return null;
  const Look = OCCASIONS[Now.key];
  return (
    <div className="mp-occ-trim" {...OccasionMarks(Now)} data-stage={Look.Stage?.(Now)} aria-hidden="true">
      <picture>
        <source media="(max-width: 767px)" srcSet={OccasionArt(Now, "header-tall.webp")} />
        {Look.RoomyHeader ? <source media={Plain ? undefined : `(max-width: ${Student ? 1399 : 1199}px)`} srcSet={OccasionArt(Now, "header-plain.webp")} /> : null}
        {Look.RoomyHeader && Student ? <source media="(min-width: 1400px)" srcSet={OccasionArt(Now, "header-student.webp")} /> : null}
        <img src={OccasionArt(Now, "header-wide.webp")} alt="" decoding="async" draggable={false} />
      </picture>
      <div className="mp-occ-snow"><i /><i /></div>
      <div className="mp-occ-string"><i /><i /><i /></div>
    </div>
  );
}

/** The day's pill. It sits inside the header's label and hangs out beside it, out of the flow, so
 *  the label, the title under it and everything else keep the place they have on any other day.
 *  On the days before, and when the scene is switched off, it only greets. */
export function OccasionPill({ State }: { State: Pick<DashboardOccasionState, "Now" | "Glow" | "Replay"> }) {
  const { Now } = State;
  if (!Now) return null;
  const Words = OccasionWords(Now);
  const Text =
    Words.long === Words.short ? (
      <span>{Words.long}</span>
    ) : (
      <>
        <span className="is-long">{Words.long}</span>
        <span className="is-short">{Words.short}</span>
      </>
    );
  if (Now.phase === "soon" || Now.scene === false) {
    return (
      <span className="mp-occ-pill is-soon" data-occasion={OccasionLookName(Now)}>
        {Text}
      </span>
    );
  }
  return (
    <button type="button" className={`mp-occ-pill${State.Glow ? " is-found" : ""}`} data-occasion={OccasionLookName(Now)} onClick={State.Replay} aria-label={`${Words.long}. Play It Again`} title="Play It Again">
      {Text}
      <i className="mp-occ-play" aria-hidden="true">
        <Play size={9} fill="currentColor" />
      </i>
    </button>
  );
}
