import { api } from "@/lib/api";

// 2026-12-11 (Brain Smart, phase 6): Number Quest, the optional bonus game
// for PL-2 and above (the client's G2, G3). The server keeps the clock and
// the board, and checks every tap.

export type NumberQuestRun = { runId: string; highest: number; completionMs: number | null; finishedAt: string | null };

export type NumberQuestRecord = {
  levelId: string | null;
  levelCode: string | null;
  first: NumberQuestRun;
  best: NumberQuestRun;
  runs: number;
  lastPlayedAt: string | null;
};

export type NumberQuestOverview = {
  available: boolean;
  reason?: "NO_LEVEL" | "LEVEL" | "OFF" | "LOCKED";
  levelCode?: string;
  levelId?: string;
  title: string;
  instruction: string;
  seconds: number;
  lastNumber: number;
  record: NumberQuestRecord | null;
};

export type NumberQuestBoard = {
  width: number;
  height: number;
  centerX: number;
  centerY: number;
  hitRadius: number;
  degreesPerSecond: number;
  readyMs: number;
  huntMs: number;
  lastNumber: number;
  cells: { number: number; radius: number; angle: number }[];
};

export type NumberQuestStart = {
  runId: string;
  serverNow: string;
  startsAt: string;
  huntStartsAt: string;
  huntEndsAt: string;
  board: NumberQuestBoard;
};

/** Every tap is sent, found or not (the guide's p10): its time from the
 *  start of the hunt and where it landed on the 720 x 1280 board. "hit" is
 *  the page's own judgement; the server replays and checks it. */
export type NumberQuestTap = { t: number; x: number; y: number; hit: boolean; n?: number };

export type NumberQuestResult = NumberQuestRun & { lastNumber: number; isFirst: boolean; isBest: boolean; record: NumberQuestRecord | null };

export async function getNumberQuest(): Promise<NumberQuestOverview> {
  const { data } = await api.get<NumberQuestOverview>("/student/brain-smart/number-quest");
  return data;
}

export async function startNumberQuest(): Promise<NumberQuestStart> {
  const { data } = await api.post<NumberQuestStart>("/student/brain-smart/number-quest/start", {});
  return data;
}

export async function finishNumberQuest(runId: string, taps: NumberQuestTap[]): Promise<NumberQuestResult> {
  const { data } = await api.post<NumberQuestResult>(`/student/brain-smart/number-quest/${encodeURIComponent(runId)}/finish`, { taps });
  return data;
}

/** "48.3 s" */
export function QuestSeconds(Ms: number | null | undefined) {
  return Ms === null || Ms === undefined ? "" : `${(Ms / 1000).toLocaleString("en-IN", { maximumFractionDigits: 1, minimumFractionDigits: 1 })} s`;
}
