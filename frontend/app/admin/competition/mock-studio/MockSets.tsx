"use client";

// 2026-12-29 (Shailesh: one new mock should give ten sets, named in order).
// The names every set will get, shown before anything is made, and the block
// that keeps the sets of one run together in the Mock Paper Library.

import { getMockSetNames, type CompetitionMockExamSummary, type MockSetName } from "@/lib/api/admin";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronDown, ListOrdered } from "lucide-react";
import { useEffect, useId, useState, type ReactNode } from "react";

export const MaxMockSets = 10;

/** The names for this run. They come from the server, which knows every name
 *  the level already uses; anything the admin types over one is kept until
 *  the title, the code or the level changes. */
export function useMockSetNames({ LevelId, Title, Code, Count, Enabled }: { LevelId: string; Title: string; Code: string; Count: number; Enabled: boolean }) {
  const Asked = JSON.stringify([LevelId, Title.trim(), Code.trim(), Count]);
  const [Settled, SetSettled] = useState(Asked);
  useEffect(() => {
    const Timer = window.setTimeout(() => SetSettled(Asked), 300);
    return () => window.clearTimeout(Timer);
  }, [Asked]);
  const [SettledLevel, SettledTitle, SettledCode, SettledCount] = JSON.parse(Settled) as [string, string, string, number];
  const Active = Enabled && Count > 1 && Boolean(LevelId);
  const Query = useQuery({
    queryKey: ["admin", "competition", "mock-set-names", Settled],
    queryFn: () => getMockSetNames({ levelId: SettledLevel, title: SettledTitle || undefined, mockCode: SettledCode || undefined, count: SettledCount }),
    enabled: Active && Boolean(SettledLevel) && SettledCount > 1,
    placeholderData: keepPreviousData,
    staleTime: 0,
    refetchOnWindowFocus: false,
  });
  const [Edits, SetEdits] = useState<Record<number, Partial<MockSetName>>>({});
  useEffect(() => SetEdits({}), [LevelId, Title, Code]);
  const Sets = (Query.data?.sets || []).map((Item, Index) => ({ ...Item, ...Edits[Index] }));
  const NoName = Sets.findIndex((Item) => !Item.title.trim());
  const BadCode = Sets.findIndex((Item) => Item.mockCode !== null && (Item.mockCode.trim().length < 2 || Item.mockCode.trim().length > 25));
  const Problem = !Active ? null : NoName >= 0 ? `Set ${NoName + 1} needs a name.` : BadCode >= 0 ? `The code of set ${BadCode + 1} must have 2 to 25 characters.` : null;
  return {
    Active,
    Sets,
    Skipped: Query.data?.skippedTitles || [],
    Error: Query.error,
    Refresh: Query.refetch,
    Problem,
    Ready: !Active || (Settled === Asked && !Query.isFetching && Query.isSuccess && Sets.length === Count && !Problem),
    Edit: (Index: number, Change: Partial<MockSetName>) => SetEdits((Current) => ({ ...Current, [Index]: { ...Current[Index], ...Change } })),
  };
}

export function MockSetNamesPanel({ Sets, Skipped, Problem, onEdit }: { Sets: MockSetName[]; Skipped: string[]; Problem: string | null; onEdit: (Index: number, Change: Partial<MockSetName>) => void }) {
  if (!Sets.length) return null;
  const HasCodes = Sets.some((Item) => Item.mockCode !== null);
  return (
    <div data-mock-set-names className="rounded-[28px] border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-900/40">
      <p className="math-block-header"><ListOrdered size={14} />Set Names</p>
      <p className="mt-1 text-sm font-bold text-slate-500 dark:text-slate-400">Every set has the same sections, questions, marks and minutes, with different sums. Check the names, and change any of them here.</p>
      {Skipped.length ? (
        <p data-mock-set-skipped className="mt-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200">
          Already used in this level, so left out: {Skipped.join(", ")}.
        </p>
      ) : null}
      <ol className={`mt-4 grid gap-2.5 ${HasCodes ? "" : "sm:grid-cols-2"}`}>
        {Sets.map((Item, Index) => (
          <li key={Index} className="flex items-center gap-3">
            <span className="w-6 shrink-0 text-right text-sm font-black tabular-nums text-slate-500 dark:text-slate-400">{Index + 1}</span>
            <span className={`grid min-w-0 flex-1 gap-2.5 ${HasCodes ? "sm:grid-cols-[1.35fr_0.65fr]" : ""}`}>
              <input value={Item.title} onChange={(EventValue) => onEdit(Index, { title: EventValue.target.value })} maxLength={255} aria-label={`Name of set ${Index + 1}`} className="math-input" />
              {HasCodes ? (
                <input value={Item.mockCode || ""} onChange={(EventValue) => onEdit(Index, { mockCode: EventValue.target.value.toUpperCase().replace(/\s+/g, "-") })} maxLength={25} aria-label={`Code of set ${Index + 1}`} className="math-input" />
              ) : null}
            </span>
          </li>
        ))}
      </ol>
      {Problem ? <p data-mock-set-problem role="alert" className="mt-3 rounded-2xl bg-rose-50 px-4 py-2.5 text-sm font-bold text-rose-800 dark:bg-rose-950/30 dark:text-rose-200">{Problem}</p> : null}
    </div>
  );
}

export type MockLibraryEntry = { batchId?: undefined; mock: CompetitionMockExamSummary } | { batchId: string; sets: CompetitionMockExamSummary[] };

/** Sets made together become one entry, where the first of them stood. A set
 *  left on its own (the others deleted or filtered out) stays a plain row. */
export function groupMockSets(Mocks: CompetitionMockExamSummary[]): MockLibraryEntry[] {
  const Batches = new Map<string, CompetitionMockExamSummary[]>();
  Mocks.forEach((Mock) => {
    const BatchId = Mock.generationConfig?.mockSet?.batchId;
    if (BatchId) Batches.set(BatchId, [...(Batches.get(BatchId) || []), Mock]);
  });
  const Entries: MockLibraryEntry[] = [];
  const Done = new Set<string>();
  Mocks.forEach((Mock) => {
    const BatchId = Mock.generationConfig?.mockSet?.batchId;
    const Sets = BatchId ? Batches.get(BatchId) || [] : [];
    if (!BatchId || Sets.length < 2) Entries.push({ mock: Mock });
    else if (!Done.has(BatchId)) {
      Done.add(BatchId);
      Entries.push({ batchId: BatchId, sets: [...Sets].sort((First, Second) => (First.generationConfig?.mockSet?.number || 0) - (Second.generationConfig?.mockSet?.number || 0)) });
    }
  });
  return Entries;
}

export function MockSetBlock({ BatchId, Sets, Facts, Selected, Chips, Open, onToggle, children }: { BatchId: string; Sets: CompetitionMockExamSummary[]; Facts: string; Selected: number; Chips: ReactNode; Open: boolean; onToggle: () => void; children: ReactNode }) {
  const PanelId = useId();
  return (
    <div data-mock-set-block={BatchId} className="scroll-mt-36 rounded-3xl border border-slate-200 bg-slate-50 shadow-sm dark:border-slate-800 dark:bg-slate-900/40">
      <button type="button" aria-expanded={Open} aria-controls={PanelId} onClick={onToggle} className="flex w-full items-center gap-3 rounded-3xl !bg-transparent !bg-none p-4 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--mp-role-primary)]">
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-black text-slate-950 dark:text-white"><span className="inline-block">{Sets[0].title} To</span> <span className="inline-block">{Sets[Sets.length - 1].title}</span></span>
          <span className="mt-1 block text-xs font-bold text-slate-500 dark:text-slate-400">{Facts}</span>
          <span className="mt-2 flex flex-wrap items-center gap-2 empty:hidden">
            {Chips}
            {Selected ? <span className="inline-flex rounded-full bg-[var(--mp-role-soft)] px-3 py-1 text-xs font-black text-[color:var(--mp-role-primary)] dark:text-blue-100">{Selected} Selected</span> : null}
          </span>
        </span>
        <span aria-hidden="true" className="grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-slate-200 bg-white text-slate-600 dark:border-slate-700 dark:bg-slate-950/60 dark:text-slate-200">
          <ChevronDown size={18} className={`transition-transform ${Open ? "rotate-180" : ""}`} />
        </span>
      </button>
      <div id={PanelId} hidden={!Open} className="space-y-3 px-3 pb-3">{Open ? children : null}</div>
    </div>
  );
}
