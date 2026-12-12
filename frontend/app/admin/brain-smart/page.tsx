"use client";

// 2026-12-11 (Brain Smart, phase 3): Learning Path › Brain Smart.
import { Suspense } from "react";

import { AppShell } from "@/components/common/AppShell";
import { AdminBrainSmartPage } from "@/components/brainSmart/AdminBrainSmart";
import { useProtectedPage } from "@/hooks/useProtectedPage";

function Page() {
  const Ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  if (!Ready) return null;
  return (
    <AppShell title="Brain Smart">
      <AdminBrainSmartPage />
    </AppShell>
  );
}

export default function AdminBrainSmartRoute() {
  return (
    <Suspense fallback={null}>
      <Page />
    </Suspense>
  );
}
