import type { OccasionRun } from "@/lib/occasions";

// The festivals as an admin has set them (Users > Festivals), kept in this
// server's memory. A request is given what is already known and never waits
// long: the list is asked for again in the background once a minute. Only when
// there is nothing to go on, or it is old, does a request wait, for a blink;
// with still nothing known, the page goes by the planned dates.

const FRESH_MS = 60_000;
const RETRY_MS = 30_000;
const OLD_MS = 5 * 60_000;
const BLINK_MS = 300;

let Known: OccasionRun[] | null = null;
let KnownAt = 0;
let TriedAt = 0;
let Blink: Promise<unknown> | null = null;

function Origin() {
  const Raw = (process.env.BACKEND_ORIGIN || process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").trim().replace(/\/+$/, "");
  return Raw.endsWith("/api") ? Raw.slice(0, -4) : Raw;
}

async function Ask() {
  try {
    const Response = await fetch(`${Origin()}/api/occasions/schedule`, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    const Body = Response.ok ? await Response.json() : null;
    if (!Array.isArray(Body?.runs)) return;
    Known = Body.runs;
    KnownAt = Date.now();
  } catch {
    // the last list stays
  }
}

export async function KnownRuns(): Promise<OccasionRun[] | null> {
  const Now = Date.now();
  if (Now - KnownAt > FRESH_MS && Now - TriedAt > RETRY_MS) {
    TriedAt = Now;
    Blink = Promise.race([Ask(), new Promise((Resolve) => setTimeout(Resolve, BLINK_MS))]);
  }
  if (Blink && Now - KnownAt > OLD_MS) await Blink;
  return Known;
}
