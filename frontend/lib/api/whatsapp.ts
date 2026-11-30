// 2026-11-29 (WhatsApp Release 1): Payments > WhatsApp. Fee and payment
// messages to parents, sent through Meta's WhatsApp Cloud API. Admin only.
import { api } from "@/lib/api";

export type WhatsAppSettings = {
  enabled: boolean;
  testMode: boolean;
  testNumbers: string[];
  templateSwitches: Record<string, boolean>;
  quietStart: string;
  quietEnd: string;
  centrePhone: string;
  mockBenchmarkPercent: number;
  ratePerMessage: string;
  dailyRecipientLimit: number;
  lastWebhookAt: string | null;
  keys: Record<"accessToken" | "appSecret" | "appId" | "phoneNumberId" | "businessAccountId" | "webhookVerifyToken", boolean>;
  keysReady: boolean;
  webhookReady: boolean;
  webhookUrl: string;
  onlinePaymentsLive: boolean;
  queue: Record<string, number>;
  updatedAt: string | null;
};

export type WhatsAppSettingsUpdate = Partial<{
  enabled: boolean;
  testMode: boolean;
  testNumbers: string[] | string;
  templateSwitches: Record<string, boolean>;
  quietStart: string;
  quietEnd: string;
  centrePhone: string;
  dailyRecipientLimit: number;
  ratePerMessage: string;
}>;

export type TemplateStatus = "NOT_SUBMITTED" | "PENDING" | "APPROVED" | "REJECTED" | "PAUSED" | "DISABLED" | "IN_APPEAL" | string;

export type WhatsAppTemplate = {
  name: string;
  title: string;
  group: "PAYMENTS" | "LEARNING";
  when: string;
  body: string;
  preview: string;
  footer: string;
  document: string | null;
  button: string | null;
  quietHoursExempt: boolean;
  status: TemplateStatus;
  category: string | null;
  reason: string | null;
  submittedAt: string | null;
  syncedAt: string | null;
  switchedOn: boolean;
  sentThisMonth: number;
};

export type WhatsAppMessageStatus = "QUEUED" | "SENDING" | "SENT" | "DELIVERED" | "READ" | "FAILED";

export type WhatsAppMessage = {
  id: string;
  template: string;
  templateTitle: string;
  studentId: string | null;
  studentCode: string;
  studentName: string;
  to: string;
  status: WhatsAppMessageStatus;
  testMode: boolean;
  attempts: number;
  errorCode: string | null;
  errorText: string | null;
  text: string;
  document: string | null;
  createdAt: string | null;
  nextAttemptAt: string | null;
  sentAt: string | null;
  deliveredAt: string | null;
  readAt: string | null;
  failedAt: string | null;
};

export type WhatsAppMonth = { monthLabel: string; sent: number; delivered: number; failed: number; estimatedCost: string; ratePerMessage: string };

export type WhatsAppMessageList = { items: WhatsAppMessage[]; total: number; page: number; pageSize: number; month: WhatsAppMonth };

export type NumberProblem = "UNREADABLE" | "STOPPED" | "NOT_ON_WHATSAPP" | "NO_CONSENT" | null;

export type WhatsAppNumber = {
  id: string;
  studentId: string;
  studentCode: string;
  studentName: string;
  slot: "FATHER" | "MOTHER";
  parentName: string | null;
  raw: string | null;
  number: string | null;
  consent: boolean;
  consentAt: string | null;
  onWhatsApp: "UNKNOWN" | "YES" | "NO";
  stopped: boolean;
  stoppedReason: string | null;
  lastError: string | null;
  lastDeliveredAt: string | null;
  problem: NumberProblem;
};

export type WhatsAppNumbers = {
  items: WhatsAppNumber[];
  summary: { numbers: number; ready: number; noConsent: number; unreadable: number; notOnWhatsApp: number; stopped: number; studentsWithoutNumber: number; distinctReady: number };
  studentsWithoutNumber: { studentId: string; studentCode: string; studentName: string }[];
};

export type StudentWhatsApp = { numbers: WhatsAppNumber[]; messages: WhatsAppMessage[]; enabled: boolean; testMode: boolean };

const BASE = "/admin/payments/whatsapp";

export async function getWhatsAppSettings(): Promise<WhatsAppSettings> {
  return (await api.get<WhatsAppSettings>(`${BASE}/settings`)).data;
}

export async function updateWhatsAppSettings(payload: WhatsAppSettingsUpdate): Promise<WhatsAppSettings> {
  return (await api.patch<WhatsAppSettings>(`${BASE}/settings`, payload)).data;
}

export async function getWhatsAppTemplates(): Promise<{ templates: WhatsAppTemplate[] }> {
  return (await api.get<{ templates: WhatsAppTemplate[] }>(`${BASE}/templates`)).data;
}

export async function submitWhatsAppTemplates(names?: string[]): Promise<{ templates: WhatsAppTemplate[]; results: { name: string; status: string; error?: string; skipped?: boolean }[] }> {
  return (await api.post(`${BASE}/templates/submit`, { names: names ?? null })).data;
}

export async function syncWhatsAppTemplates(): Promise<{ templates: WhatsAppTemplate[]; turnedOff: string[] }> {
  return (await api.post(`${BASE}/templates/sync`)).data;
}

export async function listWhatsAppMessages(filters: { status?: string; template?: string; studentId?: string; q?: string }, page = 1, pageSize = 50): Promise<WhatsAppMessageList> {
  return (await api.get<WhatsAppMessageList>(`${BASE}/messages`, { params: { ...filters, page, pageSize } })).data;
}

export async function retryWhatsAppMessage(messageId: string): Promise<WhatsAppMessage> {
  return (await api.post<WhatsAppMessage>(`${BASE}/messages/${encodeURIComponent(messageId)}/retry`)).data;
}

export async function getWhatsAppNumbers(filters: { problem?: string; q?: string }): Promise<WhatsAppNumbers> {
  return (await api.get<WhatsAppNumbers>(`${BASE}/numbers`, { params: filters })).data;
}

export async function setWhatsAppConsent(numberIds: string[], consent: boolean): Promise<{ changed: number }> {
  return (await api.post<{ changed: number }>(`${BASE}/numbers/consent`, { numberIds, consent })).data;
}

export async function setWhatsAppStopped(numberId: string, stopped: boolean): Promise<WhatsAppNumber> {
  return (await api.post<WhatsAppNumber>(`${BASE}/numbers/${encodeURIComponent(numberId)}/stop`, { stopped })).data;
}

export async function getStudentWhatsApp(studentId: string): Promise<StudentWhatsApp> {
  return (await api.get<StudentWhatsApp>(`${BASE}/students/${encodeURIComponent(studentId)}`)).data;
}

export async function sendWhatsAppTest(template: string, to: string): Promise<WhatsAppMessage> {
  return (await api.post<WhatsAppMessage>(`${BASE}/test-send`, { template, to })).data;
}
