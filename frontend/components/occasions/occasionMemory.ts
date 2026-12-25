// What this device remembers about the day's scene, beside the server's own
// record: who saw it here last (an id, never a name), and whether it has only
// just played.
import { IndiaDay } from "@/lib/occasions";

const SEEN_HERE = "mp_occasion_seen";
const JUST_PLAYED = "mp_occasion_played";

const Mark = (Key: string, PersonId: string) => `${Key}:${IndiaDay().slice(0, 4)}:${PersonId}`;

export function SeenHere(Key: string, PersonId: string) {
  try {
    return window.localStorage.getItem(SEEN_HERE) === Mark(Key, PersonId);
  } catch {
    return false;
  }
}

/** Someone has already watched this occasion on this device. */
export function AnyoneSawHere(Key: string) {
  try {
    return (window.localStorage.getItem(SEEN_HERE) ?? "").startsWith(`${Key}:`);
  } catch {
    return false;
  }
}

export function RememberHere(Key: string, PersonId: string) {
  try {
    window.localStorage.setItem(SEEN_HERE, Mark(Key, PersonId));
    window.sessionStorage.setItem(JUST_PLAYED, String(Date.now()));
  } catch {
    // no storage: the server's note is enough
  }
}

/** It played in the last few minutes (on the sign-in page): no poster on top of it. */
export function JustPlayed() {
  try {
    return Date.now() - Number(window.sessionStorage.getItem(JUST_PLAYED) ?? 0) < 3 * 60_000;
  } catch {
    return false;
  }
}

export const SavesData = () => Boolean((navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData);
