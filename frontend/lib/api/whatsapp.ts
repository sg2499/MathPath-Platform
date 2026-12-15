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
  marketingRatePerMessage: string;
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
  // 2026-12-02: a mock below this percentage sends mock_below_benchmark.
  mockBenchmarkPercent: number;
  dailyRecipientLimit: number;
  ratePerMessage: string;
  marketingRatePerMessage: string;
}>;

export type TemplateStatus = "NOT_SUBMITTED" | "PENDING" | "APPROVED" | "REJECTED" | "PAUSED" | "DISABLED" | "IN_APPEAL" | string;

export type TemplateField = { name: string; label: string; example: string; auto: boolean };

export type WhatsAppTemplate = {
  name: string;
  title: string;
  group: "PAYMENTS" | "LEARNING" | "CUSTOM";
  when: string;
  custom: boolean;
  body: string;
  originalBody: string | null;
  edited: boolean;
  fields: TemplateField[];
  allowedFields: string[] | null;
  editable: boolean;
  limited: boolean;
  editsUsed: number;
  editsAllowed: number;
  nextEditAt: string | null;
  preview: string;
  footer: string;
  document: string | null;
  button: string | null;
  quietHoursExempt: boolean;
  // 2026-12-03: minutes it waits after the event, so a slip corrected at once never reaches the parent.
  holdMinutes: number;
  status: TemplateStatus;
  category: string | null;
  reason: string | null;
  submittedAt: string | null;
  syncedAt: string | null;
  switchedOn: boolean;
  sentThisMonth: number;
};

export type WhatsAppMessageStatus = "QUEUED" | "SENDING" | "SENT" | "DELIVERED" | "READ" | "FAILED" | "SKIPPED";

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
  // 2026-12-03: Meta's 131026 in plain words, with what to do.
  errorHelp?: string | null;
  text: string;
  document: string | null;
  createdAt: string | null;
  nextAttemptAt: string | null;
  sentAt: string | null;
  deliveredAt: string | null;
  readAt: string | null;
  failedAt: string | null;
};

export type WhatsAppCategory = "ALL" | "DOCUMENTS" | "REMINDERS" | "LEARNING" | "BY_HAND" | "TESTS" | "REPLIES";

export type WhatsAppMonth = {
  monthLabel: string;
  sent: number;
  delivered: number;
  read: number;
  failed: number;
  estimatedCost: string;
  costByCategory: Partial<Record<WhatsAppCategory, string>>;
  ratePerMessage: string;
};

/** 2026-12-03: one row per event (an invoice, a receipt ...) with every parent number's ticks. */
export type WhatsAppEvent = {
  eventKey: string;
  template: string;
  templateTitle: string;
  category: WhatsAppCategory;
  studentId: string | null;
  studentCode: string;
  studentName: string;
  testMode: boolean;
  status: WhatsAppMessageStatus;
  createdAt: string | null;
  // 2026-12-03: when it went, or (still waiting) when it will go.
  sentAt: string | null;
  goesAt: string | null;
  text: string;
  document: string | null;
  messages: WhatsAppMessage[];
};

export type WhatsAppLogFilters = { category?: WhatsAppCategory; status?: string; period?: string; template?: string; studentId?: string; q?: string };

export type WhatsAppMessageList = {
  events: WhatsAppEvent[];
  total: number;
  page: number;
  pageSize: number;
  category: WhatsAppCategory;
  status: string | null;
  periodLabel: string;
  counts: Record<WhatsAppCategory, number>;
  statusCounts: Record<WhatsAppMessageStatus, number>;
  month: WhatsAppMonth;
};

export type WhatsAppRetryResult = { ready: number; skippedStopped: number; skippedOld: number; undeliverable: number; retried: number };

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

export type WhatsAppTemplates = {
  templates: WhatsAppTemplate[];
  custom: WhatsAppTemplate[];
  autoFields: { name: string; label: string; example: string }[];
  ratePerMessage: string;
  marketingRatePerMessage: string;
};

export async function getWhatsAppTemplates(): Promise<WhatsAppTemplates> {
  return (await api.get<WhatsAppTemplates>(`${BASE}/templates`)).data;
}

export async function submitWhatsAppTemplates(names?: string[]): Promise<WhatsAppTemplates & { results: { name: string; status: string; error?: string; skipped?: boolean }[] }> {
  return (await api.post(`${BASE}/templates/submit`, { names: names ?? null })).data;
}

export async function syncWhatsAppTemplates(): Promise<WhatsAppTemplates & { turnedOff: string[]; turnedOn?: string[] }> {
  return (await api.post(`${BASE}/templates/sync`)).data;
}

export async function listWhatsAppMessages(filters: WhatsAppLogFilters, page = 1, pageSize = 25): Promise<WhatsAppMessageList> {
  return (await api.get<WhatsAppMessageList>(`${BASE}/messages`, { params: { ...filters, page, pageSize } })).data;
}

/** Send Again for many failed messages: chosen ids, or every failed one matching the filters. */
export async function retryWhatsAppMessages(body: { messageIds?: string[]; filters?: WhatsAppLogFilters; preview?: boolean }): Promise<WhatsAppRetryResult> {
  return (await api.post<WhatsAppRetryResult>(`${BASE}/messages/retry`, body)).data;
}

export async function recheckWhatsAppNumber(numberId: string): Promise<WhatsAppNumber> {
  return (await api.post<WhatsAppNumber>(`${BASE}/numbers/${encodeURIComponent(numberId)}/recheck`)).data;
}

// 2026-12-09: what parents wrote to the MathPath number.
export type WhatsAppReply = {
  id: string; from: string; studentId: string | null; studentCode: string | null; studentName: string | null;
  kind: string; text: string; autoReplied: boolean; receivedAt: string | null;
};
export type WhatsAppReplies = { replies: WhatsAppReply[]; total: number; page: number; pageSize: number; periodLabel: string };

export async function listWhatsAppReplies(filters: { period?: string; q?: string; studentId?: string }, page = 1, pageSize = 25): Promise<WhatsAppReplies> {
  return (await api.get<WhatsAppReplies>(`${BASE}/replies`, { params: { ...filters, page, pageSize } })).data;
}

/** Don't Send: a message still waiting to go is taken off (kept as "Not sent"). */
export async function withdrawWhatsAppMessage(eventKey: string, reason: string): Promise<{ withdrawn: number; studentName: string | null }> {
  return (await api.post(`${BASE}/messages/withdraw`, { eventKey, reason })).data;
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

// 2026-11-30: editing templates and making new ones on the platform.

export async function editWhatsAppTemplate(name: string, payload: { body: string; footer?: string | null; buttonText?: string | null; examples?: Record<string, string> }): Promise<WhatsAppTemplates> {
  return (await api.post<WhatsAppTemplates>(`${BASE}/templates/${encodeURIComponent(name)}/edit`, payload)).data;
}

export async function resetWhatsAppTemplate(name: string): Promise<WhatsAppTemplates> {
  return (await api.post<WhatsAppTemplates>(`${BASE}/templates/${encodeURIComponent(name)}/reset`)).data;
}

export async function createWhatsAppTemplate(payload: { title: string; category: "UTILITY" | "MARKETING"; body: string; footer?: string | null; examples: Record<string, string> }): Promise<WhatsAppTemplates & { name: string }> {
  return (await api.post<WhatsAppTemplates & { name: string }>(`${BASE}/templates/custom`, payload)).data;
}

export async function deleteWhatsAppTemplate(name: string): Promise<WhatsAppTemplates> {
  return (await api.post<WhatsAppTemplates>(`${BASE}/templates/${encodeURIComponent(name)}/delete`)).data;
}

export type Audience =
  | { kind: "ALL" }
  | { kind: "CENTRE"; centreId: string }
  | { kind: "BATCH"; batchId: string }
  | { kind: "STUDENTS"; studentIds: string[] };

export type AudienceOptions = {
  allStudents: number;
  centres: { id: string; name: string; students: number }[];
  batches: { id: string; name: string; code: string | null; students: number }[];
};

export type SendPreview = {
  students: number;
  studentsWithoutNumber: number;
  messages: number;
  testMode: boolean;
  testNumbers: string[];
  enabled: boolean;
  estimatedCost: string;
  category: string;
  sample: string;
  sampleStudent: string | null;
  quietUntil: string | null;
};

export async function getWhatsAppAudience(): Promise<AudienceOptions> {
  return (await api.get<AudienceOptions>(`${BASE}/audience`)).data;
}

export async function previewWhatsAppSend(name: string, audience: Audience, values: Record<string, string>): Promise<SendPreview> {
  return (await api.post<SendPreview>(`${BASE}/templates/${encodeURIComponent(name)}/send-preview`, { audience, values })).data;
}

export async function sendWhatsAppTemplate(name: string, audience: Audience, values: Record<string, string>, requestId: string): Promise<{ broadcastId: string; students: number; messages: number; testMode: boolean; repeated: boolean }> {
  return (await api.post(`${BASE}/templates/${encodeURIComponent(name)}/send`, { audience, values, requestId })).data;
}

// 2026-12-01: Send To Parents shows the hand sends made so far.
export type WhatsAppBroadcast = {
  id: string;
  template: string;
  templateTitle: string;
  audience: "ALL" | "CENTRE" | "BATCH" | "STUDENTS" | string;
  audienceLabel: string;
  students: number;
  messages: number;
  testMode: boolean;
  createdAt: string | null;
  createdBy: string | null;
};

export async function listWhatsAppBroadcasts(): Promise<{ items: WhatsAppBroadcast[] }> {
  return (await api.get<{ items: WhatsAppBroadcast[] }>(`${BASE}/broadcasts`)).data;
}

// 2026-12-02: the business profile parents see when they tap MathPath.
export type WhatsAppProfile = {
  ready: boolean;
  profile: { pictureUrl: string | null; about: string; address: string; email: string; website: string } | null;
  suggested: { about: string; address: string; email: string; website: string };
  error: string | null;
};

export async function getWhatsAppProfile(): Promise<WhatsAppProfile> {
  const { data } = await api.get<WhatsAppProfile>("/admin/payments/whatsapp/profile");
  return data;
}

export async function saveWhatsAppProfile(payload: { about: string; address: string; email: string; website: string }): Promise<WhatsAppProfile> {
  const { data } = await api.post<WhatsAppProfile>("/admin/payments/whatsapp/profile", payload);
  return data;
}

export async function setWhatsAppLogo(): Promise<WhatsAppProfile> {
  const { data } = await api.post<WhatsAppProfile>("/admin/payments/whatsapp/profile/logo");
  return data;
}
