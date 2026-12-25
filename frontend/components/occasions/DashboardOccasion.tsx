"use client";

// 2026-12-25 (Shailesh): festivals and special days on the three dashboards.
//
//  * the day's cut scene opens once per person per day (the server remembers),
//    after anything more urgent: a birthday card goes first, and an assessment
//    that is on, or about to start, is never interrupted;
//  * for the rest of the day the header wears the day's lights, and the pill
//    beside its label plays the scene again.
//
// If anything here fails, the dashboard is simply the usual dashboard.

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { getOccasionToday, markOccasionSeen, OCCASION_KEY, type OccasionToday } from "@/lib/api/occasions";
import { IsOccasionKey, type OccasionKey } from "@/lib/occasions";
import { OccasionOverlay, PrefetchOccasionScene } from "./OccasionOverlay";
import "./occasions.css";

const SEEN_HERE = "mp_occasion_seen";

function SeenHere(Item: OccasionToday) {
  try {
    return window.localStorage.getItem(SEEN_HERE) === `${Item.day}:${Item.key}:${Item.firstName}`;
  } catch {
    return false;
  }
}

function RememberHere(Item: OccasionToday) {
  try {
    window.localStorage.setItem(SEEN_HERE, `${Item.day}:${Item.key}:${Item.firstName}`);
  } catch {
    // no storage: the server's note is enough
  }
}

const SavesData = () => Boolean((navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData);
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
 * Ready: the dashboard has loaded and knows what else wants to open.
 * Hold: something matters more right now (an assessment); only the pill shows.
 */
export function useDashboardOccasion({ Ready, Hold = false }: { Ready: boolean; Hold?: boolean }): DashboardOccasionState {
  const Client = useQueryClient();
  const Query = useQuery({ queryKey: OCCASION_KEY, queryFn: getOccasionToday, enabled: Ready, staleTime: 5 * 60_000, retry: false, refetchOnWindowFocus: true, refetchInterval: 10 * 60_000 });
  const Item = Query.data ?? null;
  const Key = Item && IsOccasionKey(Item.key) ? Item.key : null;
  const [Open, SetOpen] = useState(false);
  const [PlayedNow, SetPlayedNow] = useState(false);
  const Tried = useRef("");
  const HoldRef = useRef(Hold);
  HoldRef.current = Hold;

  const WillPlay = Boolean(Item && Key && !Item.seen && !Hold);

  useEffect(() => {
    if (!Ready || !Item || !Key || Item.seen || Hold) return;
    const Mark = `${Item.day}:${Key}`;
    if (Tried.current === Mark || SeenHere(Item) || SavesData()) return;
    let Stopped = false;
    let Timer = 0;
    // opens when its files are here, the tab is in view and nothing else is open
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
    void PrefetchOccasionScene(Key).then((Here) => {
      if (Here && !Stopped) Timer = window.setTimeout(Try, 500);
    });
    return () => {
      Stopped = true;
      window.clearTimeout(Timer);
      document.removeEventListener("visibilitychange", Try);
    };
  }, [Ready, Item, Key, Hold]);

  const Close = useCallback(() => {
    SetOpen(false);
    if (!Item || !Key || Item.seen) return;
    RememberHere(Item);
    Client.setQueryData<OccasionToday | null>(OCCASION_KEY, { ...Item, seen: true });
    markOccasionSeen(Key).catch(() => undefined); // this device remembers it either way
  }, [Client, Item, Key]);

  const Replay = useCallback(() => {
    if (Key) SetOpen(true);
  }, [Key]);

  return {
    Item,
    Key,
    PosterAllowed: Query.isFetched && !Open && !PlayedNow && !(WillPlay && Item && !SeenHere(Item) && !SavesData()),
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
  return (
    <button type="button" className="mp-occ-pill" data-occasion={State.Key} onClick={State.Replay} aria-label={`${State.Item.title}. Play It Again`} title="Play It Again">
      <span>{State.Item.title}</span>
      <Play size={11} fill="currentColor" aria-hidden="true" />
    </button>
  );
}
