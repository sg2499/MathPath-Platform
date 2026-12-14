"use client";

import { Suspense } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { AppShell } from "@/components/common/AppShell";
import { BrainSmartPlayer } from "@/components/brainSmart/BrainSmartPlayer";
import { useProtectedPage } from "@/hooks/useProtectedPage";

// ?after=<DPS attempt id>: opened straight after that DPS sheet was submitted
// (2026-12-14). The round starts from here, and Back returns to the result.
function Player() {
  const Params = useParams<{ assignmentId: string }>();
  const Search = useSearchParams();
  const After = Search.get("after");
  return <BrainSmartPlayer AssignmentId={String(Params.assignmentId)} AfterAttemptId={After && /^[A-Za-z0-9-]{1,64}$/.test(After) ? After : null} />;
}

export default function StudentBrainSmartPlayerPage() {
  const Ready = useProtectedPage(["STUDENT"]);
  if (!Ready) return null;
  return (
    <AppShell title="Brain Smart">
      <Suspense fallback={null}>
        <Player />
      </Suspense>
    </AppShell>
  );
}
