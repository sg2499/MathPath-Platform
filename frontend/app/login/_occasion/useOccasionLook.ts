"use client";

import { useEffect, useState } from "react";
import { OccasionInRuns, type OccasionNow } from "@/lib/occasions";

const EVERY_MS = 10 * 60_000;
const DAY_MS = 86_400_000;
const Same = (A: OccasionNow | null, B: OccasionNow | null) => A?.key === B?.key && A?.phase === B?.phase && A?.toGo === B?.toGo && (A?.scene ?? true) === (B?.scene ?? true);

/**
 * The look this page was sent with, kept right while the page stays open for
 * hours: a festival that begins, moves on a day or ends is picked up at
 * midnight in India or within ten minutes, without loading the page again, so
 * nothing that has been typed is lost. Busy: signing in; nothing changes then.
 */
export function useOccasionLook(Sent: OccasionNow | null, Fixed: boolean, Busy: boolean) {
  const [Look, SetLook] = useState(Sent);
  useEffect(() => {
    if (Fixed || Busy) return;
    let Stopped = false;
    let Midnight = 0;
    const Check = async () => {
      try {
        const Response = await fetch("/api/occasions/schedule", { cache: "no-store", signal: AbortSignal.timeout(8000) });
        const Body = Response.ok ? await Response.json() : null;
        if (Stopped || !Array.isArray(Body?.runs)) return;
        const Next = OccasionInRuns(Body.runs, Body.now ? new Date(Body.now) : new Date());
        SetLook((Was) => (Same(Was, Next) ? Was : Next));
      } catch {
        // as it is
      }
    };
    const Arm = () => {
      const SinceMidnight = (Date.now() + 5.5 * 3_600_000) % DAY_MS;
      Midnight = window.setTimeout(() => {
        void Check();
        Arm();
      }, DAY_MS - SinceMidnight + 2000);
    };
    Arm();
    const Every = window.setInterval(() => {
      if (!document.hidden) void Check();
    }, EVERY_MS);
    return () => {
      Stopped = true;
      window.clearTimeout(Midnight);
      window.clearInterval(Every);
    };
  }, [Fixed, Busy]);
  return Look;
}
