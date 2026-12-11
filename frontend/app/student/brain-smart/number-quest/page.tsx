"use client";

// 2026-12-11 (Brain Smart, phase 6): Number Quest, the bonus game.
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { AppShell } from "@/components/common/AppShell";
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
        <section className="math-card p-6">
          <p className="text-base font-semibold text-slate-700 dark:text-slate-200">
            {Query.data.reason === "LOCKED" ? `Number Quest opens after you finish a DPS in ${Query.data.levelCode}.` : "Number Quest isn't open for you yet."}
          </p>
          <Link href="/student/brain-smart" className="math-button-secondary mt-4 inline-flex"><ArrowLeft size={16} /> Brain Smart</Link>
        </section>
      ) : null}
      {Query.data?.available ? <NumberQuestPlayer Overview={Query.data} /> : null}
    </AppShell>
  );
}
