"use client";

// 2026-12-11 (Brain Smart, phase 8): the practice library.
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, BookOpenCheck } from "lucide-react";
import { AppShell } from "@/components/common/AppShell";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PracticeLibrary } from "@/components/brainSmart/PracticeLibrary";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { apiErrorMessage } from "@/lib/api";
import { getPracticeLibrary } from "@/lib/api/brainSmartPractice";

export default function StudentBrainSmartPracticePage() {
  const Ready = useProtectedPage(["STUDENT"]);
  const Query = useQuery({ queryKey: ["brain-smart-practice"], queryFn: getPracticeLibrary, enabled: Ready });
  if (!Ready) return null;
  return (
    <AppShell title="Practice library">
      <main className="w-full space-y-5">
        <section className="math-hero">
          <div className="math-block-header"><BookOpenCheck size={14} /> MathPath Brain Smart</div>
          <h1 className="mt-3 text-3xl font-black tracking-tight text-slate-950 dark:text-white sm:text-4xl">Practice library</h1>
          <p className="math-subtitle">A to Z and science questions for your level. There&apos;s no clock and no score, and it doesn&apos;t change your Brain Smart points.</p>
          <Link href="/student/brain-smart" className="math-button-secondary mt-4 inline-flex"><ArrowLeft size={16} /> Brain Smart</Link>
        </section>
        {Query.isLoading ? <LoadingState label="Loading the practice library…" /> : null}
        {Query.error ? <ErrorState message={apiErrorMessage(Query.error)} /> : null}
        {Query.data && !Query.data.available ? (
          <section className="math-card p-6">
            <p className="text-base font-semibold text-slate-700 dark:text-slate-200">The practice library for your level isn&apos;t ready yet. Check back soon.</p>
          </section>
        ) : null}
        {Query.data?.available ? <PracticeLibrary Data={Query.data} /> : null}
      </main>
    </AppShell>
  );
}
