import { api } from "@/lib/api";

// 2026-12-16: posters on the dashboards (the Parent Referral Program first).
// The server decides who sees one and when (India days), and words the
// countdown, so every screen says the same thing.

export type AnnouncementAudience = "STUDENT" | "TEACHER" | "ADMIN";
export type AnnouncementStatus = "LIVE" | "TEASER" | "SCHEDULED" | "OFF" | "ENDED";

export type Announcement = {
  id: string;
  title: string;
  tagline: string;
  points: string[];
  imageUrl: string | null;
  thumbUrl: string | null;
  imageWidth: number | null;
  imageHeight: number | null;
  startsOn: string;
  endsOn: string;
  startsOnText: string;
  endsOnText: string;
  showBeforeStart: boolean;
  audiences: AnnouncementAudience[];
  isActive: boolean;
  sortOrder: number;
  /** UPCOMING (shown as a teaser) or LIVE; null when it is not shown today. */
  phase: "UPCOMING" | "LIVE" | null;
  status: AnnouncementStatus;
  /** "Starts 20 Dec", "Ends in 26 days", "Ends tomorrow", "Last day today" */
  countdown: string;
  /** this user ticked "Don't show again" on the student spotlight */
  dismissed: boolean;
};

export type AnnouncementInput = {
  title?: string;
  tagline?: string | null;
  points?: string[];
  startsOn?: string;
  endsOn?: string;
  audiences?: AnnouncementAudience[];
  showBeforeStart?: boolean;
  isActive?: boolean;
};

type AdminList = { announcements: Announcement[]; today: string };

export const CURRENT_ANNOUNCEMENTS_KEY = ["announcements", "current"] as const;

export async function getCurrentAnnouncements() {
  const { data } = await api.get<{ announcements: Announcement[] }>("/announcements/current");
  return data.announcements;
}

export async function dismissAnnouncement(id: string) {
  await api.post(`/announcements/${encodeURIComponent(id)}/dismiss`);
}

export async function getAdminAnnouncements() {
  const { data } = await api.get<AdminList>("/admin/announcements");
  return data;
}

export async function createAnnouncement(payload: AnnouncementInput) {
  const { data } = await api.post<AdminList & { announcement: Announcement }>("/admin/announcements", payload);
  return data;
}

export async function updateAnnouncement(id: string, payload: AnnouncementInput) {
  const { data } = await api.patch<AdminList & { announcement: Announcement }>(`/admin/announcements/${encodeURIComponent(id)}`, payload);
  return data;
}

export async function uploadAnnouncementPoster(id: string, file: File) {
  const Form = new FormData();
  Form.append("file", file);
  const { data } = await api.post<AdminList & { announcement: Announcement }>(`/admin/announcements/${encodeURIComponent(id)}/poster`, Form, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 120_000,
  });
  return data;
}

export async function deleteAnnouncement(id: string) {
  const { data } = await api.delete<AdminList>(`/admin/announcements/${encodeURIComponent(id)}`);
  return data;
}

/** Same-origin /uploads paths are used as they are (nginx in production, the
 *  Next rewrite locally), like reward photos. */
export function posterSrc(Url?: string | null): string {
  const Clean = String(Url || "").trim();
  if (!Clean) return "";
  if (/^(https?:|blob:|data:)/.test(Clean)) return Clean;
  return Clean.startsWith("/") ? Clean : `/${Clean}`;
}

/** The last day is shown inclusively: "20 Dec 2026 to 15 Jan 2027". */
export function announcementDates(Item: Pick<Announcement, "startsOnText" | "endsOnText">) {
  return `${Item.startsOnText} to ${Item.endsOnText}`;
}
