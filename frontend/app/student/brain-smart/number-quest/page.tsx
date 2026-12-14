"use client";

// 2026-12-11 (Brain Smart, phase 6): Number Quest, the bonus game.
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Target } from "lucide-react";
import { AppShell } from "@/components/common/AppShell";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { NumberQuestPlayer } from "@/components/brainSmart/NumberQuestPlayer";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { apiErrorMessage } from "@/lib/api";
import { getNumberQuest } from "@/lib/api/numberQuest";

export default function StudentNumberQuestPage() {
  const Ready = useProtectedPage(["STUDENT"]);
  const Query = useQuery({ queryKey: ["number-quest"], queryFn: getNumberQuest, enabled: Ready });
  if (!Ready) return null;
  return (
    <AppShell title="Number Quest">
      {Query.isLoading ? <LoadingState label="Loading Number Quest…" /> : null}
      {Query.error ? <ErrorState message={apiErrorMessage(Query.error)} /> : null}
      {Query.data && !Query.data.available ? (
        <main className="w-full space-y-5">
          <section className="math-hero">
            <div className="math-block-header"><Target size={14} /> Bonus Game</div>
            <h1 className="mt-3 text-3xl font-black tracking-tight text-slate-950 dark:text-white sm:text-4xl">Number Quest</h1>
            <p className="math-subtitle">{Query.data.instruction}</p>
            <Link href="/student/brain-smart" className="math-button-secondary mt-4 inline-flex"><ArrowLeft size={16} /> Brain Smart</Link>
          </section>
          <EmptyState
            title={Query.data.reason === "LOCKED" ? "Opens Soon" : "Not Open Yet"}
            message={Query.data.reason === "LOCKED" ? `Number Quest opens after you finish a DPS in ${Query.data.levelCode}.` : "Number Quest isn't open for your level yet."}
          />
        </main>
      ) : null}
      {Query.data?.available ? <NumberQuestPlayer Overview={Query.data} /> : null}
    </AppShell>
  );
}
