"use client";

// 2026-12-26: Users › Festivals (when each festival is on, and its wishes).
import { Suspense } from "react";

import { AdminFestivalsPage } from "@/components/occasions/AdminFestivals";
import { AppShell } from "@/components/common/AppShell";
import { useProtectedPage } from "@/hooks/useProtectedPage";

export default function AdminFestivalsRoute() {
  const Ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  if (!Ready) return null;
  return (
    <AppShell title="Festivals">
      <Suspense fallback={null}>
        <AdminFestivalsPage />
      </Suspense>
    </AppShell>
  );
}
