"use client";

// 2026-11-29 (WhatsApp Release 1): Payments > WhatsApp. Fee and payment
// messages to parents on WhatsApp, straight through Meta (no provider in
// between). Four tabs: Settings (the switches, test mode, setup checks),
// Templates (the 10 approved messages, sent to Meta for review, one switch
// each), Messages (every message with its ticks and this month's cost) and
// Numbers (each parent number, its consent, and the numbers to fix).
// The WhatsApp keys live only on the server (backend/.env).

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, BadgeCheck, Ban, Check, CheckCheck, CheckCircle2, Clock3, Copy, FileText, KeyRound, Link2, Loader2, MessageCircle,
  Moon, PencilLine, Phone, Plus, RefreshCw, RotateCcw, Search, Send, ShieldCheck, Smartphone, Trash2, Users, Wallet, Webhook, XCircle,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { ErrorState } from "@/components/common/ErrorState";
import { SendTemplateDialog, TemplateEditorDialog } from "@/components/payments/panels/WhatsAppTemplateTools";
import { FieldLabel, InlineError, PaymentsDialog, PaymentsLoading, PaymentsMetric } from "@/components/payments/PaymentsUi";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { formatMathPathDateTime } from "@/lib/date";
import {
  getStudentWhatsApp, getWhatsAppNumbers, getWhatsAppSettings, getWhatsAppTemplates, listWhatsAppMessages, retryWhatsAppMessage, sendWhatsAppTest,
  setWhatsAppConsent, setWhatsAppStopped, submitWhatsAppTemplates, syncWhatsAppTemplates, updateWhatsAppSettings,
  deleteWhatsAppTemplate, resetWhatsAppTemplate, type WhatsAppTemplates,
  type NumberProblem, type WhatsAppMessage, type WhatsAppNumber, type WhatsAppSettings, type WhatsAppSettingsUpdate, type WhatsAppTemplate,
} from "@/lib/api/whatsapp";

const KEY = ["admin", "payments", "whatsapp"] as const;

function Switch({ on, disabled, label, onToggle, busy }: { on: boolean; disabled?: boolean; label: string; onToggle: () => void; busy?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      disabled={disabled || busy}
      onClick={onToggle}
      className={`relative inline-flex h-8 w-14 shrink-0 items-center rounded-full transition focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-200 disabled:cursor-not-allowed disabled:opacity-50 dark:focus-visible:ring-blue-900 ${
        on ? "bg-emerald-600" : "bg-slate-300 dark:bg-slate-700"
      }`}
    >
      <span className={`inline-grid h-6 w-6 place-items-center rounded-full bg-white shadow transition ${on ? "translate-x-7" : "translate-x-1"}`}>
        {busy ? <Loader2 size={13} className="animate-spin text-slate-500" /> : null}
      </span>
    </button>
  );
}

function CheckRow({ ok, title, children }: { ok: boolean; title: string; children: ReactNode }) {
  return (
    <li className="flex items-start gap-3 rounded-2xl border border-slate-100 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-950/60">
      {ok ? <CheckCircle2 size={20} className="mt-0.5 shrink-0 text-emerald-600 dark:text-emerald-400" /> : <XCircle size={20} className="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />}
      <div className="min-w-0">
        <p className="font-black text-slate-950 dark:text-white">{title}</p>
        <div className="mt-0.5 text-sm font-semibold text-slate-600 dark:text-slate-300">{children}</div>
      </div>
    </li>
  );
}

function CopyField({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 1800);
    return () => window.clearTimeout(timer);
  }, [copied]);
  return (
    <div className="flex min-w-0 items-stretch gap-2">
      <code className="min-w-0 flex-1 overflow-x-auto whitespace-nowrap rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm font-bold text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100">{value}</code>
      <button
        type="button"
        className="math-role-action-button h-auto shrink-0 px-3 text-xs"
        aria-label={label}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(value);
            setCopied(true);
          } catch {
            setCopied(false);
          }
        }}
      >
        {copied ? <CheckCircle2 size={14} /> : <Copy size={14} />}
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

function Hero({ title, subtitle, children }: { title: string; subtitle: string; children?: ReactNode }) {
  return (
    <section className="math-hero math-slide-up">
      <div className="relative z-10 flex flex-col gap-6 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <p className="math-block-header"><MessageCircle size={14} />WhatsApp</p>
          <h1 className="math-title">{title}</h1>
          <p className="math-subtitle">{subtitle}</p>
        </div>
        {children ? <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-3 xl:shrink-0">{children}</div> : null}
      </div>
    </section>
  );
}

function formatPhone(value: string | null | undefined): string {
  if (!value) return "—";
  const match = /^\+91(\d{5})(\d{5})$/.exec(value);
  return match ? `+91 ${match[1]} ${match[2]}` : value;
}

function modeLabel(settings: WhatsAppSettings): string {
  if (!settings.enabled) return "Off";
  return settings.testMode ? "Test Mode" : "Live";
}

function useSettings(enabled = true) {
  return useQuery({ queryKey: [...KEY, "settings"], queryFn: getWhatsAppSettings, enabled });
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

type Confirm = { title: string; body: ReactNode; change: WhatsAppSettingsUpdate; action: string };

export function WhatsAppSettingsPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const query = useSettings(ready);
  const templates = useQuery({ queryKey: [...KEY, "templates"], queryFn: getWhatsAppTemplates, enabled: ready });
  const [confirming, setConfirming] = useState<Confirm | null>(null);
  const [form, setForm] = useState({ testNumbers: "", centrePhone: "", quietStart: "", quietEnd: "", dailyRecipientLimit: "", ratePerMessage: "", marketingRatePerMessage: "" });
  const [savedNote, setSavedNote] = useState(false);

  useEffect(() => {
    if (!query.data) return;
    setForm({
      testNumbers: query.data.testNumbers.map(formatPhone).join(", "),
      centrePhone: query.data.centrePhone,
      quietStart: query.data.quietStart,
      quietEnd: query.data.quietEnd,
      dailyRecipientLimit: String(query.data.dailyRecipientLimit),
      ratePerMessage: query.data.ratePerMessage,
      marketingRatePerMessage: query.data.marketingRatePerMessage,
    });
  }, [query.data]);

  const mutation = useMutation({
    mutationFn: updateWhatsAppSettings,
    onSuccess: (data) => {
      queryClient.setQueryData([...KEY, "settings"], data);
      queryClient.invalidateQueries({ queryKey: KEY });
      queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
      setConfirming(null);
    },
  });
  const save = useMutation({
    mutationFn: () => updateWhatsAppSettings({
      testNumbers: form.testNumbers,
      centrePhone: form.centrePhone,
      quietStart: form.quietStart,
      quietEnd: form.quietEnd,
      dailyRecipientLimit: Number(form.dailyRecipientLimit),
      ratePerMessage: form.ratePerMessage,
      marketingRatePerMessage: form.marketingRatePerMessage,
    }),
    onSuccess: (data) => {
      queryClient.setQueryData([...KEY, "settings"], data);
      queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
      setSavedNote(true);
      window.setTimeout(() => setSavedNote(false), 2500);
    },
  });

  if (!ready) return null;
  if (query.isLoading) return <PaymentsLoading label="Loading WhatsApp settings..." variant="cards" />;
  if (query.error || !query.data) return <ErrorState message="WhatsApp settings could not be loaded. Refresh the page to try again." />;
  const settings = query.data;
  const approved = (templates.data?.templates ?? []).filter((item) => item.status === "APPROVED").length;
  const total = templates.data?.templates.length ?? 10;
  const switchedOn = Object.values(settings.templateSwitches).filter(Boolean).length;
  const queued = (settings.queue.QUEUED ?? 0) + (settings.queue.SENDING ?? 0);

  const askEnabled = () => {
    mutation.reset();
    if (settings.enabled) {
      mutation.mutate({ enabled: false });
      return;
    }
    setConfirming({
      title: "Switch on WhatsApp messages?",
      action: "Switch On",
      change: { enabled: true },
      body: settings.testMode ? (
        <p>Test mode is on: messages go only to the test phones ({settings.testNumbers.map(formatPhone).join(", ") || "none yet"}), never to a parent. Only templates switched on in Templates are sent.</p>
      ) : (
        <p className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">Test mode is off: parents with consent start receiving the templates that are switched on, from the next event.</p>
      ),
    });
  };
  const askTestMode = () => {
    mutation.reset();
    if (!settings.testMode) {
      mutation.mutate({ testMode: true });
      return;
    }
    setConfirming({
      title: "Send to parents?",
      action: "Send To Parents",
      change: { testMode: false },
      body: (
        <div className="grid gap-3">
          <p>Messages stop going to the test phones and go to parents instead: only to numbers with consent ticked on Numbers, and only for the templates switched on.</p>
          <p className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">Messages already waiting for the test phones are still sent to them. Nothing from before today is sent to parents.</p>
        </div>
      ),
    });
  };

  return (
    <>
      <Hero title="WhatsApp Settings" subtitle="Invoices, receipts and fee reminders sent to parents on WhatsApp from +91 89810 13400, with the PDF attached.">
        <PaymentsMetric label="Status" value={modeLabel(settings)} icon={<MessageCircle size={14} />} tone={!settings.enabled ? "slate" : settings.testMode ? "amber" : "emerald"} />
        <PaymentsMetric label="Templates" value={`${switchedOn} On`} icon={<FileText size={14} />} tone={switchedOn ? "emerald" : "slate"} />
        <PaymentsMetric label="Waiting" value={queued} icon={<Clock3 size={14} />} tone={queued ? "amber" : "slate"} />
      </Hero>

      <section className="mt-6 math-card p-5 sm:p-6">
        <p className="math-block-header"><ShieldCheck size={14} />Switches</p>
        <h2 className="text-2xl font-black text-slate-950 dark:text-white">Sending</h2>
        <div className="mt-5 grid gap-3">
          <div className="flex items-start justify-between gap-4 rounded-3xl border border-slate-200 bg-white/80 p-5 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="min-w-0">
              <h3 className="text-lg font-black text-slate-950 dark:text-white">Send WhatsApp Messages</h3>
              <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">
                The master switch. While off, nothing is sent or even queued, so switching on later never sends old events.
              </p>
              {!settings.keysReady ? <p className="mt-2 text-sm font-bold text-amber-700 dark:text-amber-300">Can be switched on once the WhatsApp keys are on the server (see the checks below).</p> : null}
            </div>
            <Switch label="Send WhatsApp Messages" on={settings.enabled} disabled={!settings.enabled && !settings.keysReady} busy={mutation.isPending && mutation.variables?.enabled !== undefined} onToggle={askEnabled} />
          </div>
          <div className="flex items-start justify-between gap-4 rounded-3xl border border-slate-200 bg-white/80 p-5 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="min-w-0">
              <h3 className="text-lg font-black text-slate-950 dark:text-white">Test Mode</h3>
              <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">
                While on, every message goes only to the test phones below, never to a parent. Keep it on for the first week.
              </p>
            </div>
            <Switch label="Test Mode" on={settings.testMode} busy={mutation.isPending && mutation.variables?.testMode !== undefined} onToggle={askTestMode} />
          </div>
        </div>
        {!confirming ? <div className="mt-3"><InlineError error={mutation.error} /></div> : null}
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <p className="math-block-header"><Smartphone size={14} />Details</p>
        <h2 className="text-2xl font-black text-slate-950 dark:text-white">Phones, Quiet Hours And Limits</h2>
        <form
          className="mt-5 grid gap-4 lg:grid-cols-2"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <label className="min-w-0 lg:col-span-2">
            <FieldLabel hint="Up to 5, separated by commas">Test Phones</FieldLabel>
            <input className="math-input" value={form.testNumbers} onChange={(event) => setForm({ ...form, testNumbers: event.target.value })} placeholder="98123 45678, 98765 43210" />
          </label>
          <label className="min-w-0">
            <FieldLabel hint="In the messages that say “call us”">Centre Phone</FieldLabel>
            <input className="math-input" value={form.centrePhone} onChange={(event) => setForm({ ...form, centrePhone: event.target.value })} />
          </label>
          <div className="grid min-w-0 grid-cols-2 gap-3">
            <label className="min-w-0">
              <FieldLabel hint="India time">Quiet From</FieldLabel>
              <input className="math-input tabular-nums" value={form.quietStart} onChange={(event) => setForm({ ...form, quietStart: event.target.value })} placeholder="21:30" />
            </label>
            <label className="min-w-0">
              <FieldLabel>Quiet Until</FieldLabel>
              <input className="math-input tabular-nums" value={form.quietEnd} onChange={(event) => setForm({ ...form, quietEnd: event.target.value })} placeholder="07:30" />
            </label>
          </div>
          <label className="min-w-0">
            <FieldLabel hint="Meta's limit for this number">Different Numbers Per 24 Hours</FieldLabel>
            <input className="math-input tabular-nums" inputMode="numeric" value={form.dailyRecipientLimit} onChange={(event) => setForm({ ...form, dailyRecipientLimit: event.target.value })} />
          </label>
          <label className="min-w-0">
            <FieldLabel hint="Before GST, for the cost estimate">Meta Utility Price Per Message (₹)</FieldLabel>
            <input className="math-input tabular-nums" inputMode="decimal" value={form.ratePerMessage} onChange={(event) => setForm({ ...form, ratePerMessage: event.target.value })} />
          </label>
          <label className="min-w-0">
            <FieldLabel hint="For your own Marketing templates">Meta Marketing Price Per Message (₹)</FieldLabel>
            <input className="math-input tabular-nums" inputMode="decimal" value={form.marketingRatePerMessage} onChange={(event) => setForm({ ...form, marketingRatePerMessage: event.target.value })} />
          </label>
          <p className="text-sm font-semibold text-slate-500 dark:text-slate-400 lg:col-span-2">
            In quiet hours messages wait until the morning; money receipts still go at once. Over the daily limit, the rest go the next hour, so nobody is skipped.
          </p>
          <div className="flex flex-wrap items-center gap-3 lg:col-span-2">
            <button type="submit" className="math-button-primary" disabled={save.isPending}>
              {save.isPending ? <Loader2 size={17} className="animate-spin" /> : <Check size={17} />}Save Details
            </button>
            {savedNote ? <span role="status" className="text-sm font-black text-emerald-700 dark:text-emerald-300">Saved.</span> : null}
          </div>
          <div className="lg:col-span-2"><InlineError error={save.error} /></div>
        </form>
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <p className="math-block-header"><KeyRound size={14} />Checks</p>
        <h2 className="text-2xl font-black text-slate-950 dark:text-white">Ready To Send?</h2>
        <ul className="mt-5 grid gap-3 lg:grid-cols-2">
          <CheckRow ok={settings.keysReady} title="WhatsApp Keys On The Server">
            {settings.keysReady ? <>WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_BUSINESS_ACCOUNT_ID are set.</> : (
              <>Missing: {Object.entries({ WHATSAPP_ACCESS_TOKEN: settings.keys.accessToken, WHATSAPP_PHONE_NUMBER_ID: settings.keys.phoneNumberId, WHATSAPP_BUSINESS_ACCOUNT_ID: settings.keys.businessAccountId }).filter(([, ok]) => !ok).map(([name]) => name).join(", ")}. Add them to the backend&apos;s .env, then restart the backend.</>
            )}
          </CheckRow>
          <CheckRow ok={settings.webhookReady && Boolean(settings.lastWebhookAt)} title="Delivery Ticks From Meta">
            {!settings.webhookReady ? <>Add WHATSAPP_APP_SECRET and WHATSAPP_WEBHOOK_VERIFY_TOKEN to the .env, then set up the webhook below in Meta.</> : settings.lastWebhookAt ? <>Last heard from Meta {formatMathPathDateTime(settings.lastWebhookAt)}.</> : <>Keys set. Waiting for the first call from Meta: set up the webhook below.</>}
          </CheckRow>
          <CheckRow ok={approved > 0} title="Templates Approved By Meta">
            {approved} of {total} approved. Send them for review on the Templates tab.
          </CheckRow>
          <CheckRow ok={settings.testNumbers.length > 0} title="A Test Phone">
            {settings.testNumbers.length ? settings.testNumbers.map(formatPhone).join(", ") : <>Add your own phone above to try every message first.</>}
          </CheckRow>
          <CheckRow ok={Boolean(settings.keys.appId)} title="App ID (For Invoice And Receipt Templates)">
            {settings.keys.appId ? <>Set. Meta reviews the PDF templates with a sample file.</> : <>Add WHATSAPP_APP_ID to the .env (1720732129759057).</>}
          </CheckRow>
          <CheckRow ok={settings.onlinePaymentsLive} title="Online Payments (For The Pay Online Button)">
            {settings.onlinePaymentsLive ? <>Live. The button opens the student&apos;s pay link.</> : <>Off. Templates with a Pay Online button can be switched on once online payments are live.</>}
          </CheckRow>
        </ul>
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <p className="math-block-header"><Webhook size={14} />Meta Webhook</p>
        <h2 className="text-2xl font-black text-slate-950 dark:text-white">Delivery Ticks And Replies</h2>
        <p className="mt-1 max-w-3xl text-sm font-semibold text-slate-600 dark:text-slate-300">
          In Meta, the app MathPath Updates &gt; WhatsApp &gt; Configuration &gt; Webhook &gt; Edit. Paste this address, and as the verify token the same phrase as WHATSAPP_WEBHOOK_VERIFY_TOKEN in the .env. Then subscribe to the two fields.
        </p>
        <div className="mt-5 grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div className="min-w-0">
            <p className="mb-1.5 text-sm font-black text-slate-700 dark:text-slate-200">Callback URL</p>
            <CopyField value={settings.webhookUrl} label="Copy the callback URL" />
          </div>
          <div className="min-w-0">
            <p className="mb-1.5 text-sm font-black text-slate-700 dark:text-slate-200">Fields To Subscribe</p>
            <div className="flex flex-wrap gap-2">
              {["messages", "message_template_status_update"].map((field) => (
                <code key={field} className="rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs font-black text-slate-700 dark:bg-slate-900 dark:text-slate-200">{field}</code>
              ))}
            </div>
          </div>
        </div>
      </section>

      <PaymentsDialog
        open={Boolean(confirming)}
        title={confirming?.title ?? ""}
        onClose={() => setConfirming(null)}
        footer={
          <>
            <button type="button" className="math-button-secondary" onClick={() => setConfirming(null)}>Cancel</button>
            <button type="button" className="math-button-primary" disabled={mutation.isPending} onClick={() => confirming && mutation.mutate(confirming.change)}>
              {mutation.isPending ? <Loader2 size={17} className="animate-spin" /> : null}{confirming?.action}
            </button>
          </>
        }
      >
        <div className="grid gap-3 text-sm font-semibold text-slate-700 dark:text-slate-200">
          {confirming?.body}
          <InlineError error={mutation.error} />
        </div>
      </PaymentsDialog>
    </>
  );
}

// ---------------------------------------------------------------------------
// Templates
// ---------------------------------------------------------------------------

const STATUS_STYLE: Record<string, { label: string; className: string }> = {
  APPROVED: { label: "Approved", className: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-200" },
  PENDING: { label: "In Review", className: "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200" },
  IN_APPEAL: { label: "In Appeal", className: "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200" },
  REJECTED: { label: "Rejected", className: "bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-200" },
  PAUSED: { label: "Paused By Meta", className: "bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-200" },
  DISABLED: { label: "Disabled By Meta", className: "bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-200" },
  NOT_SUBMITTED: { label: "Not Sent For Review", className: "bg-slate-100 text-slate-600 dark:bg-slate-900 dark:text-slate-300" },
};

function TemplateStatusPill({ status }: { status: string }) {
  const style = STATUS_STYLE[status] ?? { label: status, className: STATUS_STYLE.NOT_SUBMITTED.className };
  return <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-black ${style.className}`}>{style.label}</span>;
}

function Bubble({ item }: { item: WhatsAppTemplate }) {
  return (
    <div className="max-w-xl rounded-2xl rounded-tl-md border border-emerald-100 bg-[#e7fbe0] p-3 text-[13px] leading-relaxed text-slate-900 shadow-sm dark:border-emerald-900/50 dark:bg-emerald-950/40 dark:text-emerald-50">
      {item.document ? (
        <div className="mb-2 flex items-center gap-2 rounded-xl bg-white/80 px-3 py-2 text-xs font-black text-slate-700 dark:bg-slate-900/60 dark:text-slate-200"><FileText size={15} className="text-rose-600" />{item.document}</div>
      ) : null}
      <p className="whitespace-pre-line font-medium">{item.preview}</p>
      <p className="mt-2 text-[11px] font-semibold text-slate-500 dark:text-emerald-200/70">{item.footer}</p>
      {item.button ? (
        <div className="mt-2 flex items-center justify-center gap-1.5 border-t border-emerald-200/80 pt-2 text-sm font-black text-sky-700 dark:border-emerald-900/60 dark:text-sky-300"><Link2 size={14} />{item.button}</div>
      ) : null}
    </div>
  );
}

type TemplateConfirm = { kind: "reset" | "delete"; item: WhatsAppTemplate };

function editBlockedReason(item: WhatsAppTemplate): string | null {
  if (item.editable) return null;
  if (item.status === "PENDING" || item.status === "IN_APPEAL") return "Meta is reviewing it: it can be edited once the review is over.";
  if (item.status === "DISABLED") return "Meta has disabled this template.";
  if (item.nextEditAt) return `Meta allows one edit a day and 10 in 30 days: it can be edited again from ${formatMathPathDateTime(item.nextEditAt)}.`;
  return null;
}

function TemplateCard({
  item, settings, toggle, onEdit, onTest, onReset, onSend, onDelete,
}: {
  item: WhatsAppTemplate;
  settings: WhatsAppSettings;
  toggle?: { pending: boolean; error: unknown; onToggle: () => void };
  onEdit: () => void;
  onTest: () => void;
  onReset?: () => void;
  onSend?: () => void;
  onDelete?: () => void;
}) {
  const blocked = editBlockedReason(item);
  return (
    <section className="math-card p-5 sm:p-6">
      <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-black text-slate-950 dark:text-white">{item.title}</h3>
            <TemplateStatusPill status={item.status} />
            {item.category && (item.custom || item.category !== "UTILITY") ? (
              <span className={`rounded-full px-2.5 py-1 text-xs font-black ${item.category === "MARKETING" ? "bg-violet-100 text-violet-700 dark:bg-violet-950/40 dark:text-violet-200" : "bg-slate-100 text-slate-600 dark:bg-slate-900 dark:text-slate-300"}`}>
                {item.category === "MARKETING" ? "Marketing" : item.category === "UTILITY" ? "Utility" : item.category}
              </span>
            ) : null}
            {item.edited ? <span className="rounded-full bg-blue-100 px-2.5 py-1 text-xs font-black text-blue-700 dark:bg-blue-950/40 dark:text-blue-200">Wording edited</span> : null}
            {item.quietHoursExempt ? <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2.5 py-1 text-xs font-black text-sky-700 dark:bg-sky-950/40 dark:text-sky-200"><Moon size={12} />Sent in quiet hours too</span> : null}
          </div>
          <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">{item.when}</p>
          <p className="mt-0.5 text-xs font-bold text-slate-400">{item.name}{item.sentThisMonth ? ` · ${item.sentThisMonth} sent this month` : ""}</p>
          {item.reason ? <p className="mt-2 text-sm font-bold text-rose-700 dark:text-rose-300">{item.reason}</p> : null}
          {item.status === "REJECTED" ? <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">Change the wording with Edit Wording; it goes back to Meta for review.</p> : null}
          {!item.custom && item.button && !item.switchedOn && !settings.onlinePaymentsLive ? (
            <p className="mt-2 text-sm font-bold text-amber-700 dark:text-amber-300">Has a {item.button} button: can be switched on once online payments are live.</p>
          ) : null}
          {toggle?.error ? <div className="mt-2"><InlineError error={toggle.error} /></div> : null}
          <div className="mt-4"><Bubble item={item} /></div>
          {blocked ? <p className="mt-3 flex items-center gap-1.5 text-xs font-bold text-slate-500"><Clock3 size={13} />{blocked}</p> : null}
        </div>
        <div className="flex shrink-0 flex-row flex-wrap items-center gap-2 lg:w-44 lg:flex-col lg:items-stretch">
          {toggle ? (
            <div className="flex items-center gap-2 lg:justify-end">
              <span className="text-xs font-black text-slate-500 lg:hidden">Send</span>
              <Switch
                label={`Send “${item.title}”`}
                on={item.switchedOn}
                disabled={!item.switchedOn && (item.status !== "APPROVED" || (Boolean(item.button) && !settings.onlinePaymentsLive))}
                busy={toggle.pending}
                onToggle={toggle.onToggle}
              />
            </div>
          ) : null}
          {onSend ? (
            <button type="button" className="math-button-primary h-10 whitespace-nowrap px-3 text-xs" disabled={item.status !== "APPROVED"} onClick={onSend}
              title={item.status !== "APPROVED" ? "Can be sent once Meta approves it" : undefined}>
              <Send size={14} />Send
            </button>
          ) : null}
          <button type="button" className="math-role-action-button h-10 whitespace-nowrap px-3 text-xs" disabled={!item.editable} onClick={onEdit} title={blocked ?? undefined}>
            <PencilLine size={14} />Edit Wording
          </button>
          {onReset && item.edited ? (
            <button type="button" className="math-role-action-button h-10 whitespace-nowrap px-3 text-xs" disabled={!item.editable} onClick={onReset}>
              <RotateCcw size={14} />Reset To Original
            </button>
          ) : null}
          <button
            type="button"
            className="math-role-action-button h-10 whitespace-nowrap px-3 text-xs"
            disabled={item.status !== "APPROVED" || !settings.testNumbers.length}
            onClick={onTest}
          >
            <Smartphone size={14} />Send A Test
          </button>
          {onDelete ? (
            <button type="button" className="math-role-action-button h-10 whitespace-nowrap px-3 text-xs text-rose-700 dark:text-rose-300" onClick={onDelete}>
              <Trash2 size={14} />Delete
            </button>
          ) : null}
        </div>
      </div>
    </section>
  );
}

export function WhatsAppTemplatesPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const settings = useSettings(ready);
  const query = useQuery({ queryKey: [...KEY, "templates"], queryFn: getWhatsAppTemplates, enabled: ready });
  const [testing, setTesting] = useState<WhatsAppTemplate | null>(null);
  const [testTo, setTestTo] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [editing, setEditing] = useState<WhatsAppTemplate | "new" | null>(null);
  const [sending, setSending] = useState<WhatsAppTemplate | null>(null);
  const [confirm, setConfirm] = useState<TemplateConfirm | null>(null);

  const refresh = (data?: WhatsAppTemplates) => {
    if (data) {
      const { templates, custom, autoFields, ratePerMessage, marketingRatePerMessage } = data;
      queryClient.setQueryData([...KEY, "templates"], { templates, custom, autoFields, ratePerMessage, marketingRatePerMessage });
    }
    queryClient.invalidateQueries({ queryKey: [...KEY, "settings"] });
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
  };
  const submit = useMutation({
    mutationFn: (names?: string[]) => submitWhatsAppTemplates(names),
    onSuccess: (data) => {
      refresh(data);
      const failed = data.results.filter((row) => row.error);
      const sent = data.results.filter((row) => !row.error && !row.skipped).length;
      setNote(failed.length ? `${sent} sent for review; ${failed.length} refused by Meta (see the reasons below).` : `${sent} sent to Meta for review. Approval usually takes from a few minutes to a day.`);
    },
  });
  const sync = useMutation({
    mutationFn: syncWhatsAppTemplates,
    onSuccess: (data) => {
      refresh(data);
      setNote(data.turnedOff.length ? `Meta moved ${data.turnedOff.join(", ")} to Marketing, so it was switched off. Check it before switching it on again.` : "Statuses updated from Meta.");
    },
  });
  const toggle = useMutation({
    mutationFn: ({ name, on }: { name: string; on: boolean }) => updateWhatsAppSettings({ templateSwitches: { [name]: on } }),
    onSuccess: (data) => {
      queryClient.setQueryData([...KEY, "settings"], data);
      queryClient.invalidateQueries({ queryKey: [...KEY, "templates"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
    },
  });
  const test = useMutation({
    mutationFn: () => sendWhatsAppTest(testing?.name ?? "", testTo),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [...KEY, "messages"] }),
  });
  const confirmAction = useMutation({
    mutationFn: (value: TemplateConfirm) => (value.kind === "reset" ? resetWhatsAppTemplate(value.item.name) : deleteWhatsAppTemplate(value.item.name)),
    onSuccess: (data, value) => {
      refresh(data);
      setConfirm(null);
      setNote(value.kind === "reset" ? `“${value.item.title}” is back to the original wording${value.item.status === "NOT_SUBMITTED" ? "" : " and went to Meta for review"}.` : `“${value.item.title}” was deleted.`);
    },
  });

  if (!ready) return null;
  if (query.isLoading || settings.isLoading) return <PaymentsLoading label="Loading templates..." variant="cards" />;
  if (query.error || !query.data || !settings.data) return <ErrorState message="The templates could not be loaded. Refresh the page to try again." />;
  const items = query.data.templates;
  const custom = query.data.custom ?? [];
  const approved = items.filter((item) => item.status === "APPROVED").length;
  const unsent = [...items, ...custom].filter((item) => item.status === "NOT_SUBMITTED").map((item) => item.name);
  const keysReady = settings.data.keysReady;
  const settingsData = settings.data;

  return (
    <>
      <Hero title="Message Templates" subtitle="The payment messages approved by MathPath, and your own messages to send by hand. Meta reviews each one, and every change, before it is sent.">
        <PaymentsMetric label="Approved" value={`${approved} / ${items.length}`} icon={<BadgeCheck size={14} />} tone={approved === items.length ? "emerald" : "amber"} />
        <PaymentsMetric label="Switched On" value={items.filter((item) => item.switchedOn).length} icon={<CheckCircle2 size={14} />} tone="cyan" />
        <PaymentsMetric label="This Month" value={[...items, ...custom].reduce((sum, item) => sum + item.sentThisMonth, 0)} icon={<Send size={14} />} />
      </Hero>

      <section className="mt-6 math-card p-5 sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="min-w-0">
            <p className="math-block-header"><ShieldCheck size={14} />Meta Review</p>
            <h2 className="text-2xl font-black text-slate-950 dark:text-white">Send For Review, Then Switch On</h2>
            <p className="mt-1 max-w-3xl text-sm font-semibold text-slate-600 dark:text-slate-300">
              The payment messages are Utility messages (transaction updates), the cheaper kind parents cannot be advertised with. Each goes automatically once Meta approves it and it is switched on. Edit Wording changes a message; the new wording goes to Meta for review first.
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2">
            <button type="button" className="math-button-secondary" disabled={!keysReady || sync.isPending} onClick={() => { setNote(null); sync.mutate(); }}>
              {sync.isPending ? <Loader2 size={16} className="animate-spin" /> : <RefreshCw size={16} />}Check Status With Meta
            </button>
            <button type="button" className="math-button-primary" disabled={!keysReady || !unsent.length || submit.isPending} onClick={() => { setNote(null); submit.mutate(unsent); }}>
              {submit.isPending ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}Send {unsent.length || ""} For Review
            </button>
          </div>
        </div>
        {!keysReady ? <p className="mt-3 text-sm font-bold text-amber-700 dark:text-amber-300">The WhatsApp keys are not on the server yet (Settings tab).</p> : null}
        {note ? <p role="status" className="mt-3 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-bold text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200">{note}</p> : null}
        <div className="mt-3 grid gap-2"><InlineError error={submit.error || sync.error} /></div>
      </section>

      <div className="mt-6 grid gap-4">
        {items.map((item) => (
          <TemplateCard
            key={item.name}
            item={item}
            settings={settingsData}
            toggle={{
              pending: toggle.isPending && toggle.variables?.name === item.name,
              error: toggle.error && toggle.variables?.name === item.name ? toggle.error : null,
              onToggle: () => toggle.mutate({ name: item.name, on: !item.switchedOn }),
            }}
            onEdit={() => setEditing(item)}
            onReset={() => { confirmAction.reset(); setConfirm({ kind: "reset", item }); }}
            onTest={() => { test.reset(); setTestTo(settingsData.testNumbers[0] ?? ""); setTesting(item); }}
          />
        ))}
      </div>

      <section className="mt-8 math-card p-5 sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="min-w-0">
            <p className="math-block-header"><PencilLine size={14} />Your Own Templates</p>
            <h2 className="text-2xl font-black text-slate-950 dark:text-white">Messages You Send By Hand</h2>
            <p className="mt-1 max-w-3xl text-sm font-semibold text-slate-600 dark:text-slate-300">
              Holiday notices, timing changes, events or offers. Write one, Meta reviews it, then send it to everyone, a centre, a batch or chosen students. Only parents with consent get it.
            </p>
          </div>
          <button type="button" className="math-button-primary shrink-0" disabled={!keysReady} onClick={() => setEditing("new")}><Plus size={16} />New Template</button>
        </div>
      </section>
      {custom.length ? (
        <div className="mt-4 grid gap-4">
          {custom.map((item) => (
            <TemplateCard
              key={item.name}
              item={item}
              settings={settingsData}
              onEdit={() => setEditing(item)}
              onSend={() => setSending(item)}
              onDelete={() => { confirmAction.reset(); setConfirm({ kind: "delete", item }); }}
              onTest={() => { test.reset(); setTestTo(settingsData.testNumbers[0] ?? ""); setTesting(item); }}
            />
          ))}
        </div>
      ) : (
        <p className="mt-4 rounded-2xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm font-semibold text-slate-500 dark:border-slate-800">No templates of your own yet. New Template makes one.</p>
      )}

      <TemplateEditorDialog
        open={editing !== null}
        item={editing === "new" ? null : editing}
        data={query.data}
        onClose={() => setEditing(null)}
        onSaved={(data, message) => { refresh(data); setEditing(null); setNote(message); }}
      />
      <SendTemplateDialog
        item={sending}
        onClose={() => setSending(null)}
        onSent={(message) => { setSending(null); setNote(message); queryClient.invalidateQueries({ queryKey: [...KEY, "messages"] }); }}
      />

      <PaymentsDialog
        open={Boolean(confirm)}
        title={confirm?.kind === "reset" ? `Reset “${confirm.item.title}”?` : `Delete “${confirm?.item.title ?? ""}”?`}
        onClose={() => setConfirm(null)}
        footer={
          <>
            <button type="button" className="math-button-secondary" onClick={() => setConfirm(null)}>Cancel</button>
            <button type="button" className="math-button-primary" disabled={confirmAction.isPending} onClick={() => confirm && confirmAction.mutate(confirm)}>
              {confirmAction.isPending ? <Loader2 size={17} className="animate-spin" /> : null}{confirm?.kind === "reset" ? "Reset To Original" : "Delete Template"}
            </button>
          </>
        }
      >
        <div className="grid gap-3 text-sm font-semibold text-slate-700 dark:text-slate-200">
          {confirm?.kind === "reset" ? (
            <>
              <p>The wording goes back to the one MathPath approved:</p>
              <p className="whitespace-pre-line rounded-2xl bg-slate-50 p-3 text-[13px] font-medium dark:bg-slate-900">{confirm.item.originalBody}</p>
              {confirm.item.status !== "NOT_SUBMITTED" ? <p className="text-xs font-bold text-slate-500">It goes to Meta for review, and counts as one of Meta&apos;s edits (once a day, 10 in 30 days).</p> : null}
            </>
          ) : (
            <>
              <p>It is deleted here and from Meta. Messages of it still waiting are not sent.</p>
              <p className="text-xs font-bold text-slate-500">Meta keeps the name reserved for 30 days, so a new template made with the same name in that time gets a number after it.</p>
            </>
          )}
          <InlineError error={confirmAction.error} />
        </div>
      </PaymentsDialog>

      <PaymentsDialog
        open={Boolean(testing)}
        title={`Test: ${testing?.title ?? ""}`}
        kicker="Sent now, with the example values"
        onClose={() => setTesting(null)}
        footer={
          <>
            <button type="button" className="math-button-secondary" onClick={() => setTesting(null)}>Close</button>
            <button type="button" className="math-button-primary" disabled={test.isPending || !testTo} onClick={() => test.mutate()}>
              {test.isPending ? <Loader2 size={17} className="animate-spin" /> : <Send size={17} />}Send Test
            </button>
          </>
        }
      >
        <div className="grid gap-3 text-sm font-semibold text-slate-700 dark:text-slate-200">
          <label>
            <FieldLabel>To</FieldLabel>
            <select className="math-input" value={testTo} onChange={(event) => setTestTo(event.target.value)}>
              {settingsData.testNumbers.map((number) => <option key={number} value={number}>{formatPhone(number)}</option>)}
            </select>
          </label>
          {testing ? <Bubble item={testing} /> : null}
          {testing?.button ? <p className="text-xs font-bold text-slate-500">In a test the button opens a page that says the link is not valid: real messages carry the student&apos;s own pay link.</p> : null}
          {test.data ? (
            <p role="status" className={`rounded-2xl px-4 py-3 font-bold ${test.data.status === "FAILED" ? "border border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-200" : "border border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200"}`}>
              {test.data.status === "FAILED" ? `Meta refused it: ${test.data.errorText}` : "Sent. It should arrive in a few seconds."}
            </p>
          ) : null}
          <InlineError error={test.error} />
        </div>
      </PaymentsDialog>
    </>
  );
}

// ---------------------------------------------------------------------------
// Messages
// ---------------------------------------------------------------------------

function Ticks({ message }: { message: WhatsAppMessage }) {
  const map: Record<string, { icon: ReactNode; label: string; className: string }> = {
    QUEUED: { icon: <Clock3 size={14} />, label: "Waiting", className: "text-slate-500" },
    SENDING: { icon: <Loader2 size={14} className="animate-spin" />, label: "Sending", className: "text-slate-500" },
    SENT: { icon: <Check size={14} />, label: "Sent", className: "text-slate-600 dark:text-slate-300" },
    DELIVERED: { icon: <CheckCheck size={14} />, label: "Delivered", className: "text-slate-700 dark:text-slate-200" },
    READ: { icon: <CheckCheck size={14} />, label: "Read", className: "text-sky-600 dark:text-sky-300" },
    FAILED: { icon: <AlertTriangle size={14} />, label: "Failed", className: "text-rose-600 dark:text-rose-300" },
  };
  const style = map[message.status] ?? map.QUEUED;
  return <span className={`inline-flex items-center gap-1 text-xs font-black ${style.className}`}>{style.icon}{style.label}</span>;
}

export function WhatsAppMessagesPanel({ studentId }: { studentId?: string }) {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const [template, setTemplate] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    const timer = window.setTimeout(() => { setQ(search.trim()); setPage(1); }, 350);
    return () => window.clearTimeout(timer);
  }, [search]);
  const filters = { status: status || undefined, template: template || undefined, q: q || undefined, studentId };
  const query = useQuery({ queryKey: [...KEY, "messages", filters, page], queryFn: () => listWhatsAppMessages(filters, page), enabled: ready, refetchInterval: 20_000 });
  const templates = useQuery({ queryKey: [...KEY, "templates"], queryFn: getWhatsAppTemplates, enabled: ready });
  const retry = useMutation({ mutationFn: retryWhatsAppMessage, onSuccess: () => queryClient.invalidateQueries({ queryKey: [...KEY, "messages"] }) });

  if (!ready) return null;
  const data = query.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;

  return (
    <>
      <Hero title="Messages" subtitle="Every WhatsApp message, with its ticks from Meta. Failed messages show Meta's reason.">
        <PaymentsMetric label="Sent" value={data?.month.sent ?? "…"} icon={<Send size={14} />} />
        <PaymentsMetric label="Delivered" value={data?.month.delivered ?? "…"} icon={<CheckCheck size={14} />} tone="emerald" />
        <PaymentsMetric label="Cost" value={data ? `₹${data.month.estimatedCost}` : "…"} icon={<Wallet size={14} />} tone="cyan" />
      </Hero>
      {data ? (
        <p className="mt-3 text-sm font-semibold text-slate-500 dark:text-slate-400">
          {data.month.monthLabel}: an estimate of Meta&apos;s charge, ₹{data.month.ratePerMessage} for each delivered message plus 18% GST. {data.month.failed ? `${data.month.failed} failed (not charged).` : ""}
        </p>
      ) : null}

      <section className="mt-6 math-card p-5 sm:p-6">
        <div className="grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <label className="relative min-w-0">
            <span className="sr-only">Search</span>
            <Search size={16} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
            <input className="math-input pl-11" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Student name, code, or phone" />
          </label>
          <select className="math-input" aria-label="Status" value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
            <option value="">Every status</option>
            {["QUEUED", "SENT", "DELIVERED", "READ", "FAILED"].map((value) => <option key={value} value={value}>{value.charAt(0) + value.slice(1).toLowerCase()}</option>)}
          </select>
          <select className="math-input" aria-label="Template" value={template} onChange={(event) => { setTemplate(event.target.value); setPage(1); }}>
            <option value="">Every template</option>
            {(templates.data?.templates ?? []).map((item) => <option key={item.name} value={item.name}>{item.title}</option>)}
          </select>
        </div>

        {query.isLoading ? <div className="mt-5"><PaymentsLoading label="Loading messages..." /></div> : null}
        {query.error ? <div className="mt-5"><ErrorState message="Messages could not be loaded. Refresh the page to try again." /></div> : null}
        {data && !data.items.length ? (
          <p className="mt-5 rounded-2xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm font-semibold text-slate-500 dark:border-slate-800">No messages yet{status || template || q ? " for this search" : ""}.</p>
        ) : null}
        {data?.items.length ? (
          <ul className="mt-5 grid gap-2">
            {data.items.map((message) => (
              <li key={message.id} className="rounded-2xl border border-slate-200 bg-white/80 dark:border-slate-800 dark:bg-slate-950/60">
                <button type="button" className="flex w-full flex-col gap-2 px-4 py-3 text-left sm:flex-row sm:items-center sm:justify-between" aria-expanded={open === message.id} onClick={() => setOpen(open === message.id ? null : message.id)}>
                  <span className="min-w-0">
                    <span className="block font-black text-slate-950 dark:text-white">
                      {message.templateTitle}
                      {message.testMode ? <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-black text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">Test</span> : null}
                    </span>
                    <span className="block truncate text-sm font-semibold text-slate-600 dark:text-slate-300">
                      {message.studentName ? `${message.studentName} (${message.studentCode}) · ` : ""}{formatPhone(message.to)}
                    </span>
                  </span>
                  <span className="flex shrink-0 items-center gap-3">
                    <Ticks message={message} />
                    <span className="text-xs font-bold tabular-nums text-slate-400">{formatMathPathDateTime(message.readAt || message.deliveredAt || message.sentAt || message.failedAt || message.createdAt)}</span>
                  </span>
                </button>
                {open === message.id ? (
                  <div className="grid gap-3 border-t border-slate-100 px-4 py-4 dark:border-slate-800 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                    <div className="min-w-0 max-w-xl rounded-2xl rounded-tl-md bg-[#e7fbe0] p-3 text-[13px] leading-relaxed text-slate-900 dark:bg-emerald-950/40 dark:text-emerald-50">
                      {message.document ? <p className="mb-2 flex items-center gap-2 text-xs font-black"><FileText size={14} className="text-rose-600" />{message.document}</p> : null}
                      <p className="whitespace-pre-line font-medium">{message.text}</p>
                    </div>
                    <dl className="grid content-start gap-1.5 text-sm font-semibold text-slate-600 dark:text-slate-300">
                      <div><dt className="inline font-black text-slate-800 dark:text-slate-100">Queued: </dt><dd className="inline">{formatMathPathDateTime(message.createdAt)}</dd></div>
                      {message.sentAt ? <div><dt className="inline font-black text-slate-800 dark:text-slate-100">Sent: </dt><dd className="inline">{formatMathPathDateTime(message.sentAt)}</dd></div> : null}
                      {message.deliveredAt ? <div><dt className="inline font-black text-slate-800 dark:text-slate-100">Delivered: </dt><dd className="inline">{formatMathPathDateTime(message.deliveredAt)}</dd></div> : null}
                      {message.readAt ? <div><dt className="inline font-black text-slate-800 dark:text-slate-100">Read: </dt><dd className="inline">{formatMathPathDateTime(message.readAt)}</dd></div> : null}
                      {message.nextAttemptAt ? <div><dt className="inline font-black text-slate-800 dark:text-slate-100">Goes: </dt><dd className="inline">{formatMathPathDateTime(message.nextAttemptAt)}</dd></div> : null}
                      {message.errorText ? <div className="text-rose-700 dark:text-rose-300"><dt className="inline font-black">Meta&apos;s reason: </dt><dd className="inline">{message.errorText}{message.errorCode ? ` (${message.errorCode})` : ""}</dd></div> : null}
                      {message.status === "FAILED" ? (
                        <div className="mt-2">
                          <button type="button" className="math-role-action-button h-9 px-3 text-xs" disabled={retry.isPending} onClick={() => retry.mutate(message.id)}>
                            {retry.isPending && retry.variables === message.id ? <Loader2 size={14} className="animate-spin" /> : <RotateCcw size={14} />}Send Again
                          </button>
                        </div>
                      ) : null}
                    </dl>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        ) : null}
        <div className="mt-3"><InlineError error={retry.error} /></div>
        {data && pages > 1 ? (
          <div className="mt-4 flex items-center justify-between gap-3 text-sm font-bold text-slate-600 dark:text-slate-300">
            <span className="tabular-nums">Page {page} of {pages} · {data.total} messages</span>
            <span className="flex gap-2">
              <button type="button" className="math-button-secondary h-10" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <button type="button" className="math-button-secondary h-10" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
            </span>
          </div>
        ) : null}
      </section>
    </>
  );
}

// ---------------------------------------------------------------------------
// Numbers
// ---------------------------------------------------------------------------

const PROBLEM_LABEL: Record<Exclude<NumberProblem, null>, string> = {
  NO_CONSENT: "No consent yet",
  UNREADABLE: "Number can't be read",
  NOT_ON_WHATSAPP: "Not on WhatsApp",
  STOPPED: "Parent asked to stop",
};

function NumberStatus({ row }: { row: WhatsAppNumber }) {
  if (!row.problem) return <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-black text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-200"><CheckCircle2 size={12} />Ready</span>;
  const tone = row.problem === "NO_CONSENT" ? "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200" : "bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-200";
  return <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-black ${tone}`}>{PROBLEM_LABEL[row.problem]}</span>;
}

export function WhatsAppNumbersPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const [problem, setProblem] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  useEffect(() => {
    const timer = window.setTimeout(() => setQ(search.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [search]);
  const query = useQuery({ queryKey: [...KEY, "numbers", problem, q], queryFn: () => getWhatsAppNumbers({ problem: problem || undefined, q: q || undefined }), enabled: ready });
  const done = () => {
    setChosen(new Set());
    queryClient.invalidateQueries({ queryKey: [...KEY, "numbers"] });
    queryClient.invalidateQueries({ queryKey: [...KEY, "student"] });
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
  };
  const consent = useMutation({ mutationFn: ({ ids, on }: { ids: string[]; on: boolean }) => setWhatsAppConsent(ids, on), onSuccess: done });
  const stop = useMutation({ mutationFn: ({ id, on }: { id: string; on: boolean }) => setWhatsAppStopped(id, on), onSuccess: done });
  useEffect(() => setChosen(new Set()), [problem, q]);

  const items = useMemo(() => query.data?.items ?? [], [query.data]);
  const choosable = items.filter((row) => row.number);
  const allChosen = choosable.length > 0 && choosable.every((row) => chosen.has(row.id));

  if (!ready) return null;
  if (query.isLoading && !query.data) return <PaymentsLoading label="Loading parent numbers..." variant="cards" />;
  if (query.error || !query.data) return <ErrorState message="Parent numbers could not be loaded. Refresh the page to try again." />;
  const summary = query.data.summary;
  const chips: { key: string; label: string; count: number }[] = [
    { key: "", label: "All", count: summary.numbers },
    { key: "NO_CONSENT", label: "No consent", count: summary.noConsent },
    { key: "UNREADABLE", label: "Can't be read", count: summary.unreadable },
    { key: "NOT_ON_WHATSAPP", label: "Not on WhatsApp", count: summary.notOnWhatsApp },
    { key: "STOPPED", label: "Stopped", count: summary.stopped },
  ];

  return (
    <>
      <Hero title="Parent Numbers" subtitle="Each student's father and mother numbers, from the student record (the WhatsApp number, or the mobile when that is empty). A message goes only to a number with consent ticked.">
        <PaymentsMetric label="Ready" value={summary.ready} icon={<CheckCircle2 size={14} />} tone="emerald" />
        <PaymentsMetric label="No Consent" value={summary.noConsent} icon={<Users size={14} />} tone={summary.noConsent ? "amber" : "slate"} />
        <PaymentsMetric label="To Fix" value={summary.unreadable + summary.notOnWhatsApp} icon={<AlertTriangle size={14} />} tone={summary.unreadable + summary.notOnWhatsApp ? "amber" : "slate"} />
      </Hero>

      <section className="mt-6 math-card p-5 sm:p-6">
        <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">
          Tick consent once the parent has agreed to updates on WhatsApp (the admission form, or a call). To fix a number that can&apos;t be read, correct it on the student&apos;s record: it shows here the next time this page opens. Changing a number clears its consent.
        </p>
        <div className="mt-4 flex flex-wrap gap-2" role="tablist" aria-label="Show">
          {chips.map((chip) => (
            <button
              key={chip.key || "all"}
              type="button"
              role="tab"
              aria-selected={problem === chip.key}
              onClick={() => setProblem(chip.key)}
              className={`rounded-full px-3.5 py-2 text-sm font-black transition ${problem === chip.key ? "bg-slate-900 text-white dark:bg-white dark:text-slate-950" : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-900 dark:text-slate-300"}`}
            >
              {chip.label} <span className="tabular-nums opacity-70">{chip.count}</span>
            </button>
          ))}
        </div>
        <div className="mt-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <label className="relative min-w-0 md:w-96">
            <span className="sr-only">Search</span>
            <Search size={16} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
            <input className="math-input pl-11" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Student, parent, or phone" />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-bold tabular-nums text-slate-500">{chosen.size} chosen</span>
            <button type="button" className="math-button-primary h-10" disabled={!chosen.size || consent.isPending} onClick={() => consent.mutate({ ids: [...chosen], on: true })}>
              {consent.isPending && consent.variables?.on ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}Consent Given
            </button>
            <button type="button" className="math-button-secondary h-10" disabled={!chosen.size || consent.isPending} onClick={() => consent.mutate({ ids: [...chosen], on: false })}>
              {consent.isPending && consent.variables?.on === false ? <Loader2 size={16} className="animate-spin" /> : <XCircle size={16} />}Remove Consent
            </button>
          </div>
        </div>
        <div className="mt-3"><InlineError error={consent.error || stop.error} /></div>

        {!items.length ? (
          <p className="mt-5 rounded-2xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm font-semibold text-slate-500 dark:border-slate-800">Nothing here{problem || q ? " for this filter" : ""}.</p>
        ) : (
          <div className="mt-5 overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="bg-slate-50 text-xs font-black uppercase tracking-[0.08em] text-slate-500 dark:bg-slate-900 dark:text-slate-400">
                <tr>
                  <th className="w-10 px-3 py-3">
                    <input type="checkbox" aria-label="Choose every number shown" checked={allChosen} onChange={() => setChosen(allChosen ? new Set() : new Set(choosable.map((row) => row.id)))} />
                  </th>
                  <th className="px-3 py-3">Student</th>
                  <th className="px-3 py-3">Parent</th>
                  <th className="px-3 py-3">Number</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-3 py-3 text-right">Stop</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {items.map((row) => (
                  <tr key={row.id} className="bg-white/80 dark:bg-slate-950/60">
                    <td className="px-3 py-3">
                      <input
                        type="checkbox"
                        aria-label={`Choose ${row.studentName}'s ${row.slot.toLowerCase()} number`}
                        disabled={!row.number}
                        checked={chosen.has(row.id)}
                        onChange={() => {
                          const next = new Set(chosen);
                          if (next.has(row.id)) next.delete(row.id);
                          else next.add(row.id);
                          setChosen(next);
                        }}
                      />
                    </td>
                    <td className="px-3 py-3">
                      <p className="font-black text-slate-950 dark:text-white">{row.studentName}</p>
                      <p className="text-xs font-bold text-slate-400">{row.studentCode}</p>
                    </td>
                    <td className="px-3 py-3">
                      <p className="font-bold text-slate-800 dark:text-slate-100">{row.parentName || "—"}</p>
                      <p className="text-xs font-bold text-slate-400">{row.slot === "FATHER" ? "Father" : "Mother"}</p>
                    </td>
                    <td className="px-3 py-3 tabular-nums">
                      <p className="font-bold text-slate-800 dark:text-slate-100">{row.number ? formatPhone(row.number) : row.raw}</p>
                      {row.lastError ? <p className="max-w-[260px] truncate text-xs font-bold text-rose-600 dark:text-rose-300" title={row.lastError}>{row.lastError}</p> : null}
                    </td>
                    <td className="px-3 py-3"><NumberStatus row={row} /></td>
                    <td className="px-3 py-3 text-right">
                      {row.number ? (
                        <button
                          type="button"
                          className="math-role-action-button h-9 whitespace-nowrap px-3 text-xs"
                          disabled={stop.isPending}
                          onClick={() => stop.mutate({ id: row.id, on: !row.stopped })}
                          title={row.stopped ? row.stoppedReason ?? "" : "Stop every message to this number"}
                        >
                          {row.stopped ? <><Phone size={14} />Resume</> : <><Ban size={14} />Stop</>}
                        </button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {query.data.studentsWithoutNumber.length ? (
        <section className="mt-6 math-card p-5 sm:p-6">
          <p className="math-block-header"><AlertTriangle size={14} />No Number</p>
          <h2 className="text-xl font-black text-slate-950 dark:text-white">{query.data.studentsWithoutNumber.length} {query.data.studentsWithoutNumber.length === 1 ? "Student" : "Students"} Without A Parent Number</h2>
          <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">Add the father&apos;s or mother&apos;s mobile on the student&apos;s record.</p>
          <ul className="mt-4 flex flex-wrap gap-2">
            {query.data.studentsWithoutNumber.map((row) => (
              <li key={row.studentId} className="rounded-full bg-slate-100 px-3 py-1.5 text-sm font-bold text-slate-700 dark:bg-slate-900 dark:text-slate-200">{row.studentName} <span className="text-xs text-slate-400">{row.studentCode}</span></li>
            ))}
          </ul>
        </section>
      ) : null}
    </>
  );
}

// ---------------------------------------------------------------------------
// A student's WhatsApp (Collections > Student Fees)
// ---------------------------------------------------------------------------

export function WhatsAppStudentCard({ studentId, compact = false }: { studentId: string; compact?: boolean }) {
  const queryClient = useQueryClient();
  const key = [...KEY, "student", studentId];
  const query = useQuery({ queryKey: key, queryFn: () => getStudentWhatsApp(studentId) });
  const consent = useMutation({
    mutationFn: ({ id, on }: { id: string; on: boolean }) => setWhatsAppConsent([id], on),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: key });
      queryClient.invalidateQueries({ queryKey: [...KEY, "numbers"] });
    },
  });
  if (query.isLoading || !query.data) return null;
  const { numbers, messages, enabled, testMode } = query.data;

  return (
    <div className={`${compact ? "" : "mt-5 "}min-w-0 rounded-2xl border border-slate-200 bg-white/70 p-4 dark:border-slate-800 dark:bg-slate-950/50`}>
      <div className="flex min-w-0 items-start gap-3">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-200"><MessageCircle size={18} /></span>
        <div className="min-w-0 flex-1">
          <p className="font-black text-slate-950 dark:text-white">WhatsApp To Parents</p>
          <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">
            {!enabled ? "WhatsApp messages are switched off." : testMode ? "Test mode: messages go to the test phones only." : "Invoices, receipts and reminders go to the numbers with consent."}
          </p>
        </div>
      </div>
      {numbers.length ? (
        <ul className="mt-3 grid gap-2">
          {numbers.map((row) => (
            <li key={row.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-900/60">
              <span className="min-w-0">
                <span className="block text-sm font-black text-slate-800 dark:text-slate-100">{row.slot === "FATHER" ? "Father" : "Mother"}{row.parentName ? ` · ${row.parentName}` : ""}</span>
                <span className="block text-xs font-bold tabular-nums text-slate-500">{row.number ? formatPhone(row.number) : row.raw}</span>
              </span>
              <span className="flex items-center gap-2">
                <NumberStatus row={row} />
                {row.number && !row.stopped && row.onWhatsApp !== "NO" ? (
                  <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-black text-slate-600 dark:text-slate-300">
                    <input type="checkbox" checked={row.consent} disabled={consent.isPending} onChange={() => consent.mutate({ id: row.id, on: !row.consent })} />
                    Consent
                  </label>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-sm font-semibold text-slate-500">No parent number on the student&apos;s record.</p>
      )}
      {messages.length ? (
        <div className="mt-3">
          <p className="text-xs font-black uppercase tracking-[0.12em] text-slate-400">Last messages</p>
          <ul className="mt-1.5 grid gap-1">
            {messages.slice(0, 5).map((message) => (
              <li key={message.id} className="flex items-center justify-between gap-2 text-sm">
                <span className="min-w-0 truncate font-bold text-slate-700 dark:text-slate-200">{message.templateTitle} <span className="text-xs font-semibold text-slate-400">{formatPhone(message.to)}</span></span>
                <Ticks message={message} />
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="mt-2"><InlineError error={consent.error} /></div>
    </div>
  );
}
