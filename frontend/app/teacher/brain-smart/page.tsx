"use client";

// 2026-12-11 (Brain Smart, phase 4): Practice › Brain Smart for teachers.
import { Suspense } from "react";

import { TeacherBrainSmartPage } from "@/components/brainSmart/TeacherBrainSmart";
import { AppShell } from "@/components/common/AppShell";
import { useProtectedPage } from "@/hooks/useProtectedPage";

function Page() {
  const Ready = useProtectedPage(["TEACHER"]);
  if (!Ready) return null;
  return (
    <AppShell title="Brain Smart">
      <TeacherBrainSmartPage />
    </AppShell>
  );
}

export default function TeacherBrainSmartRoute() {
  return (
    <Suspense fallback={null}>
      <Page />
    </Suspense>
  );
}
