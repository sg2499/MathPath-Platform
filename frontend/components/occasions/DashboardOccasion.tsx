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
import { IsOccasionKey, OCCASIONS, type OccasionKey } from "@/lib/occasions";
import { OccasionOverlay } from "./OccasionOverlay";
import { JustPlayed, RememberHere, SavesData, SeenHere } from "./occasionMemory";
import "./occasions.css";

const SomethingElseIsOpen = () => Boolean(document.querySelector('[aria-modal="true"]'));

export type DashboardOccasionState = {
  Item: OccasionToday | null;
  Key: OccasionKey | null;
  /** Whether the poster pop-up may open: not on the visit that plays the scene. */
  PosterAllowed: boolean;
  Replay: () => void;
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
  const [Open, SetOpen] = useState(false);
  const [PlayedNow, SetPlayedNow] = useState(false);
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

  const Close = useCallback(() => {
    SetOpen(false);
    if (!Item || !Key || Item.seen) return;
    RememberHere(Item.key, Item.personId);
    Client.setQueryData<OccasionToday | null>(OCCASION_KEY, { ...Item, seen: true });
    markOccasionSeen(Key).catch(() => undefined); // this device remembers it either way
  }, [Client, Item, Key]);

  const Replay = useCallback(() => {
    if (Key) SetOpen(true);
  }, [Key]);

  return {
    Item,
    Key,
    PosterAllowed: Query.isFetched && !JustPlayed() && !Open && !PlayedNow && !(WillPlay && Item && !SeenHere(Item.key, Item.personId) && !SavesData()),
    Replay,
    Overlay: Open && Item && Key ? <OccasionOverlay Occasion={Key} Wish={Item} OnDone={Close} /> : null,
  };
}

/** The day's picture behind the dashboard header, with lights along its top and a light fall of snow. */
export function OccasionTrim({ Occasion }: { Occasion: OccasionKey | null }) {
  if (!Occasion) return null;
  return (
    <div className="mp-occ-trim" data-occasion={Occasion} aria-hidden="true">
      <picture>
        <source media="(max-width: 767px)" srcSet={`/occasions/${Occasion}/header-tall.webp`} />
        <img src={`/occasions/${Occasion}/header-wide.webp`} alt="" decoding="async" draggable={false} />
      </picture>
      <div className="mp-occ-snow"><i /><i /></div>
      <div className="mp-occ-string"><i /><i /><i /></div>
    </div>
  );
}

/** The day's pill. It sits inside the header's label and hangs out beside it, out of the flow, so
 *  the label, the title under it and everything else keep the place they have on any other day. */
export function OccasionPill({ State }: { State: DashboardOccasionState }) {
  if (!State.Key || !State.Item) return null;
  const Look = OCCASIONS[State.Key];
  const Words = State.Item.belated ? Look.Belated : State.Item.title;
  return (
    <button type="button" className="mp-occ-pill" data-occasion={State.Key} onClick={State.Replay} aria-label={`${Words}. Play It Again`} title="Play It Again">
      <span className={State.Item.belated ? "is-long" : undefined}>{Words}</span>
      {State.Item.belated ? <span className="is-short">{Look.BelatedShort}</span> : null}
      <Play size={11} fill="currentColor" aria-hidden="true" />
    </button>
  );
}
