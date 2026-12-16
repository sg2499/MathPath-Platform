"use client";

// 2026-12-16: Users › Announcements (posters on the dashboards).
import { Suspense } from "react";

import { AdminAnnouncementsPage } from "@/components/announcements/AdminAnnouncements";
import { AppShell } from "@/components/common/AppShell";
import { useProtectedPage } from "@/hooks/useProtectedPage";

function Page() {
  const Ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  if (!Ready) return null;
  return (
    <AppShell title="Announcements">
      <AdminAnnouncementsPage />
    </AppShell>
  );
}

export default function AdminAnnouncementsRoute() {
  return (
    <Suspense fallback={null}>
      <Page />
    </Suspense>
  );
}
