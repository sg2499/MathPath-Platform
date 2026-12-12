"use client";

import { useParams } from "next/navigation";
import { AppShell } from "@/components/common/AppShell";
import { BrainSmartPlayer } from "@/components/brainSmart/BrainSmartPlayer";
import { useProtectedPage } from "@/hooks/useProtectedPage";

export default function StudentBrainSmartPlayerPage() {
  const Ready = useProtectedPage(["STUDENT"]);
  const Params = useParams<{ assignmentId: string }>();
  if (!Ready) return null;
  return (
    <AppShell title="Brain Smart">
      <BrainSmartPlayer AssignmentId={String(Params.assignmentId)} />
    </AppShell>
  );
}
