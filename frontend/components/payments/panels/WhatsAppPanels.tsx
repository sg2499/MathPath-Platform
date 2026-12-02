"use client";

// 2026-11-29 (WhatsApp Release 1), reorganised 2026-12-01 into five tabs,
// one job each (Shailesh: "everything belongs exactly where it should"):
//   Settings           -- readiness checks first, then the switches with the
//                         test phones, the sending rules and prices, and the
//                         Meta connection folded away at the bottom.
//   Automatic Messages -- WhatsAppTemplatePanels.tsx
//   Send To Parents    -- WhatsAppTemplatePanels.tsx
//   Message Log        -- every message with its ticks and this month's cost.
//   Parent Numbers     -- each parent number and its consent, 50 a page.
// The WhatsApp keys live only on the server (backend/.env).

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, Ban, Check, CheckCheck, CheckCircle2, ChevronDown, Clock3, Copy, FileText, ListChecks, Loader2, MessageCircle,
  Phone, RotateCcw, Search, Send, ShieldCheck, SlidersHorizontal, Users, Wallet, Webhook, X, XCircle,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { ErrorState } from "@/components/common/ErrorState";
import {
  EmptyNote, Hero, KEY, Notice, Panel, Switch, formatPhone, useWhatsAppSettings,
} from "@/components/payments/panels/WhatsAppShared";
import { WhatsAppProfilePanel } from "@/components/payments/panels/WhatsAppProfilePanel";
import { FieldLabel, InlineError, PaymentsDialog, PaymentsLoading, PaymentsMetric } from "@/components/payments/PaymentsUi";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { formatMathPathDateTime } from "@/lib/date";
import {
  getStudentWhatsApp, getWhatsAppNumbers, getWhatsAppTemplates, listWhatsAppMessages, retryWhatsAppMessage,
  setWhatsAppConsent, setWhatsAppStopped, updateWhatsAppSettings,
  type NumberProblem, type WhatsAppMessage, type WhatsAppNumber, type WhatsAppSettings, type WhatsAppSettingsUpdate,
} from "@/lib/api/whatsapp";

export { WhatsAppAutomaticPanel, WhatsAppSendPanel } from "@/components/payments/panels/WhatsAppTemplatePanels";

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

function SubCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-w-0 rounded-2xl border border-slate-200 bg-white/70 p-4 dark:border-slate-800 dark:bg-slate-950/50">
      <h3 className="text-sm font-black uppercase tracking-[0.1em] text-slate-500 dark:text-slate-400">{title}</h3>
      <div className="mt-3 grid gap-3">{children}</div>
    </div>
  );
}

function SavedNote({ show }: { show: boolean }) {
  return show ? <span role="status" className="inline-flex items-center gap-1 text-sm font-black text-emerald-700 dark:text-emerald-300"><Check size={15} />Saved</span> : null;
}

function useSavedFlash() {
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (!saved) return;
    const timer = window.setTimeout(() => setSaved(false), 2500);
    return () => window.clearTimeout(timer);
  }, [saved]);
  return [saved, () => setSaved(true)] as const;
}

function modeLabel(settings: WhatsAppSettings): string {
  if (!settings.enabled) return "Off";
  return settings.testMode ? "Test Mode" : "Live";
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

type Confirm = { title: string; body: ReactNode; change: WhatsAppSettingsUpdate; action: string };

const KEY_NAMES: { key: keyof WhatsAppSettings["keys"]; name: string; label: string }[] = [
  { key: "accessToken", name: "WHATSAPP_ACCESS_TOKEN", label: "Access token" },
  { key: "phoneNumberId", name: "WHATSAPP_PHONE_NUMBER_ID", label: "Phone number ID" },
  { key: "businessAccountId", name: "WHATSAPP_BUSINESS_ACCOUNT_ID", label: "Business account ID" },
  { key: "appId", name: "WHATSAPP_APP_ID", label: "App ID (for PDF samples)" },
  { key: "appSecret", name: "WHATSAPP_APP_SECRET", label: "App secret" },
  { key: "webhookVerifyToken", name: "WHATSAPP_WEBHOOK_VERIFY_TOKEN", label: "Webhook verify token" },
];

export function WhatsAppSettingsPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const query = useWhatsAppSettings(ready);
  const templates = useQuery({ queryKey: [...KEY, "templates"], queryFn: getWhatsAppTemplates, enabled: ready });
  const [confirming, setConfirming] = useState<Confirm | null>(null);
  const [phones, setPhones] = useState("");
  const [rules, setRules] = useState({ centrePhone: "", quietStart: "", quietEnd: "", dailyRecipientLimit: "", ratePerMessage: "", marketingRatePerMessage: "", mockBenchmarkPercent: "" });
  const [phonesSaved, flashPhones] = useSavedFlash();
  const [rulesSaved, flashRules] = useSavedFlash();

  useEffect(() => {
    if (!query.data) return;
    setPhones(query.data.testNumbers.map(formatPhone).join(", "));
    setRules({
      centrePhone: query.data.centrePhone,
      quietStart: query.data.quietStart,
      quietEnd: query.data.quietEnd,
      dailyRecipientLimit: String(query.data.dailyRecipientLimit),
      ratePerMessage: query.data.ratePerMessage,
      marketingRatePerMessage: query.data.marketingRatePerMessage,
      mockBenchmarkPercent: String(query.data.mockBenchmarkPercent),
    });
  }, [query.data]);

  const afterSave = (data: WhatsAppSettings) => {
    queryClient.setQueryData([...KEY, "settings"], data);
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
  };
  const mutation = useMutation({
    mutationFn: updateWhatsAppSettings,
    onSuccess: (data) => {
      afterSave(data);
      queryClient.invalidateQueries({ queryKey: KEY });
      setConfirming(null);
    },
  });
  const savePhones = useMutation({
    mutationFn: () => updateWhatsAppSettings({ testNumbers: phones }),
    onSuccess: (data) => { afterSave(data); flashPhones(); },
  });
  const saveRules = useMutation({
    mutationFn: () => updateWhatsAppSettings({ ...rules, dailyRecipientLimit: Number(rules.dailyRecipientLimit), mockBenchmarkPercent: Number(rules.mockBenchmarkPercent) }),
    onSuccess: (data) => { afterSave(data); flashRules(); },
  });

  if (!ready) return null;
  if (query.isLoading) return <PaymentsLoading label="Loading WhatsApp settings..." variant="cards" />;
  if (query.error || !query.data) return <ErrorState message="WhatsApp settings could not be loaded. Refresh the page to try again." />;
  const settings = query.data;
  const approved = (templates.data?.templates ?? []).filter((item) => item.status === "APPROVED").length;
  const total = templates.data?.templates.length ?? 18;
  const queued = (settings.queue.QUEUED ?? 0) + (settings.queue.SENDING ?? 0);
  const heard = settings.webhookReady && Boolean(settings.lastWebhookAt);

  const checks: { ok: boolean; title: string; text: ReactNode }[] = [
    {
      ok: settings.keysReady,
      title: "Connected To Meta",
      text: settings.keysReady ? "The WhatsApp keys are on the server." : "Some WhatsApp keys are missing on the server: see Meta Connection below.",
    },
    {
      ok: heard,
      title: "Delivery Ticks From Meta",
      text: heard ? <>Last heard from Meta {formatMathPathDateTime(settings.lastWebhookAt)}.</> : "Meta has not called back yet: see Meta Connection below.",
    },
    {
      ok: approved > 0,
      title: "Messages Approved By Meta",
      text: `${approved} of ${total} approved. ${approved < total ? "Their review is on Automatic Messages." : ""}`,
    },
    {
      ok: settings.testNumbers.length > 0,
      title: "A Test Phone",
      text: settings.testNumbers.length ? settings.testNumbers.map(formatPhone).join(", ") : "Add your own phone under Test Mode below, to try each message first.",
    },
    {
      ok: Boolean(settings.keys.appId),
      title: "PDF Attachments",
      text: settings.keys.appId ? "Invoices and receipts go with their PDF." : "The App ID is missing on the server: see Meta Connection below.",
    },
    {
      ok: settings.onlinePaymentsLive,
      title: "Online Payments",
      text: settings.onlinePaymentsLive ? "Live: the Pay Online button opens the student's pay link." : "Off: messages with a Pay Online button stay off until online payments are live.",
    },
  ];
  const readyCount = checks.filter((check) => check.ok).length;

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
        <p>Test mode is on: messages go only to the test phones ({settings.testNumbers.map(formatPhone).join(", ") || "none yet"}), never to a parent. Only messages switched on in Automatic Messages are sent.</p>
      ) : (
        <Notice tone="amber">Test mode is off: parents with consent start receiving the messages that are switched on, from the next event.</Notice>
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
          <p>Messages stop going to the test phones and go to parents instead: only to numbers with consent ticked on Parent Numbers, and only for the messages switched on.</p>
          <Notice tone="amber">Messages already waiting for the test phones are still sent to them. Nothing from before today is sent to parents.</Notice>
        </div>
      ),
    });
  };

  const switchRow = "flex items-start justify-between gap-4";
  const rowCard = "rounded-3xl border border-slate-200 bg-white/80 p-5 dark:border-slate-800 dark:bg-slate-950/60";

  return (
    <>
      <Hero title="WhatsApp Settings" subtitle="Fee messages and learning updates go to parents on WhatsApp from +91 89810 13400. Check what is ready, switch sending on, and set when messages may go.">
        <PaymentsMetric label="Status" value={modeLabel(settings)} icon={<MessageCircle size={14} />} tone={!settings.enabled ? "slate" : settings.testMode ? "amber" : "emerald"} />
        <PaymentsMetric label="Ready" value={`${readyCount} / ${checks.length}`} icon={<ListChecks size={14} />} tone={readyCount === checks.length ? "emerald" : "amber"} />
        <PaymentsMetric label="Waiting" value={queued} icon={<Clock3 size={14} />} tone={queued ? "amber" : "slate"} />
      </Hero>

      <Panel icon={<ListChecks size={14} />} kicker="Checklist" title="Ready To Send" description="What WhatsApp needs before messages go out. Each line turns green on its own.">
        <ul className="grid gap-3 md:grid-cols-2">
          {checks.map((check) => <CheckRow key={check.title} ok={check.ok} title={check.title}>{check.text}</CheckRow>)}
        </ul>
      </Panel>

      <Panel icon={<ShieldCheck size={14} />} kicker="Switches" title="Sending">
        <div className="grid gap-3">
          <div className={rowCard}>
            <div className={switchRow}>
              <div className="min-w-0">
                <h3 className="text-lg font-black text-slate-950 dark:text-white">Send WhatsApp Messages</h3>
                <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">The main switch. While it is off nothing is sent or even queued, so switching on later never sends old events.</p>
                {!settings.keysReady ? <p className="mt-2 text-sm font-bold text-amber-700 dark:text-amber-300">Can be switched on once WhatsApp is connected to Meta.</p> : null}
              </div>
              <Switch label="Send WhatsApp Messages" on={settings.enabled} disabled={!settings.enabled && !settings.keysReady} busy={mutation.isPending && mutation.variables?.enabled !== undefined} onToggle={askEnabled} />
            </div>
          </div>
          <div className={rowCard}>
            <div className={switchRow}>
              <div className="min-w-0">
                <h3 className="text-lg font-black text-slate-950 dark:text-white">Test Mode</h3>
                <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">While it is on, every message goes only to the test phones, never to a parent. Keep it on for the first week.</p>
              </div>
              <Switch label="Test Mode" on={settings.testMode} busy={mutation.isPending && mutation.variables?.testMode !== undefined} onToggle={askTestMode} />
            </div>
            <form
              className="mt-4 flex flex-col gap-3 border-t border-slate-100 pt-4 dark:border-slate-800 sm:flex-row sm:items-end"
              onSubmit={(event) => { event.preventDefault(); savePhones.mutate(); }}
            >
              <label className="min-w-0 flex-1">
                <FieldLabel hint="Up to 5, separated by commas. Also used by Send A Test.">Test Phones</FieldLabel>
                <input className="math-input" value={phones} onChange={(event) => setPhones(event.target.value)} placeholder="98123 45678, 98765 43210" />
              </label>
              <div className="flex items-center gap-3">
                <SavedNote show={phonesSaved} />
                <button type="submit" className="math-button-secondary whitespace-nowrap" disabled={savePhones.isPending}>
                  {savePhones.isPending ? <Loader2 size={16} className="animate-spin" /> : <Check size={16} />}Save Phones
                </button>
              </div>
            </form>
            {savePhones.error ? <div className="mt-3"><InlineError error={savePhones.error} /></div> : null}
          </div>
        </div>
        {!confirming && mutation.error ? <div className="mt-3"><InlineError error={mutation.error} /></div> : null}
      </Panel>

      <Panel icon={<SlidersHorizontal size={14} />} kicker="Rules" title="Sending Rules And Prices" description="When messages may go, how many a day, the phone parents are asked to call, the mock score that counts as low, and Meta's prices for the cost estimates.">
        <form className="grid gap-4 md:grid-cols-2 xl:grid-cols-4" onSubmit={(event) => { event.preventDefault(); saveRules.mutate(); }}>
          <SubCard title="Quiet Hours">
            <div className="grid grid-cols-2 gap-3">
              <label className="min-w-0">
                <FieldLabel>From</FieldLabel>
                <input className="math-input tabular-nums" value={rules.quietStart} onChange={(event) => setRules({ ...rules, quietStart: event.target.value })} placeholder="21:30" />
              </label>
              <label className="min-w-0">
                <FieldLabel>Until</FieldLabel>
                <input className="math-input tabular-nums" value={rules.quietEnd} onChange={(event) => setRules({ ...rules, quietEnd: event.target.value })} placeholder="07:30" />
              </label>
            </div>
            <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">India time. Messages wait until the morning; money receipts still go at once.</p>
          </SubCard>
          <SubCard title="Limit And Contact">
            <label className="min-w-0">
              <FieldLabel hint="Meta's limit for this number">Different Numbers A Day</FieldLabel>
              <input className="math-input tabular-nums" inputMode="numeric" value={rules.dailyRecipientLimit} onChange={(event) => setRules({ ...rules, dailyRecipientLimit: event.target.value })} />
            </label>
            <label className="min-w-0">
              <FieldLabel hint="In messages that say “call us”">Centre Phone</FieldLabel>
              <input className="math-input" value={rules.centrePhone} onChange={(event) => setRules({ ...rules, centrePhone: event.target.value })} />
            </label>
            <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">Over the limit, the rest go the next hour, so nobody is skipped.</p>
          </SubCard>
          <SubCard title="Meta Prices (₹ Per Message)">
            <label className="min-w-0">
              <FieldLabel hint="Payment messages">Utility</FieldLabel>
              <input className="math-input tabular-nums" inputMode="decimal" value={rules.ratePerMessage} onChange={(event) => setRules({ ...rules, ratePerMessage: event.target.value })} />
            </label>
            <label className="min-w-0">
              <FieldLabel hint="Your own offers">Marketing</FieldLabel>
              <input className="math-input tabular-nums" inputMode="decimal" value={rules.marketingRatePerMessage} onChange={(event) => setRules({ ...rules, marketingRatePerMessage: event.target.value })} />
            </label>
            <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">Before GST. Used only for the cost estimates.</p>
          </SubCard>
          <SubCard title="Mock Benchmark">
            <label className="min-w-0">
              <FieldLabel hint="1 to 100">Below This Score (%)</FieldLabel>
              <input className="math-input tabular-nums" inputMode="numeric" value={rules.mockBenchmarkPercent} onChange={(event) => setRules({ ...rules, mockBenchmarkPercent: event.target.value })} />
            </label>
            <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">A mock scored below this sends the parent the &ldquo;Mock below benchmark&rdquo; message.</p>
          </SubCard>
          <div className="flex flex-wrap items-center justify-end gap-3 md:col-span-2 xl:col-span-4">
            <SavedNote show={rulesSaved} />
            <button type="submit" className="math-button-primary" disabled={saveRules.isPending}>
              {saveRules.isPending ? <Loader2 size={17} className="animate-spin" /> : <Check size={17} />}Save Changes
            </button>
          </div>
          {saveRules.error ? <div className="md:col-span-2 xl:col-span-4"><InlineError error={saveRules.error} /></div> : null}
        </form>
      </Panel>

      {settings.keysReady ? <WhatsAppProfilePanel /> : null}

      <details className="group mt-6 math-card p-5 sm:p-6">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-4 [&::-webkit-details-marker]:hidden">
          <span className="min-w-0">
            <span className="math-block-header"><Webhook size={14} />Meta Connection</span>
            <span className="block text-xl font-black text-slate-950 dark:text-white sm:text-2xl">Keys And Webhook</span>
            <span className="mt-1 block text-sm font-semibold text-slate-600 dark:text-slate-300">
              {settings.keysReady && heard ? "Connected. Only needed again if the keys or the webhook change." : "Setup for whoever manages the server and the Meta app."}
            </span>
          </span>
          <ChevronDown size={20} className="shrink-0 text-slate-400 transition group-open:rotate-180" />
        </summary>
        <div className="mt-5 grid gap-5 lg:grid-cols-2">
          <div className="min-w-0">
            <p className="mb-2 text-sm font-black text-slate-700 dark:text-slate-200">Keys On The Server</p>
            <ul className="grid gap-2">
              {KEY_NAMES.map((row) => (
                <li key={row.key} className="flex items-center justify-between gap-3 rounded-xl border border-slate-100 bg-white/80 px-3 py-2 dark:border-slate-800 dark:bg-slate-950/60">
                  <span className="min-w-0">
                    <span className="block text-sm font-black text-slate-800 dark:text-slate-100">{row.label}</span>
                    <code className="block truncate text-[11px] font-bold text-slate-400">{row.name}</code>
                  </span>
                  {settings.keys[row.key] ? (
                    <span className="inline-flex shrink-0 items-center gap-1 text-xs font-black text-emerald-700 dark:text-emerald-300"><CheckCircle2 size={14} />Set</span>
                  ) : (
                    <span className="inline-flex shrink-0 items-center gap-1 text-xs font-black text-amber-700 dark:text-amber-300"><XCircle size={14} />Missing</span>
                  )}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs font-semibold text-slate-500 dark:text-slate-400">They live only in the backend&apos;s .env and are never shown here. After changing one, restart the backend.</p>
          </div>
          <div className="grid min-w-0 content-start gap-4">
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
            <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">
              In Meta: the app MathPath Updates &gt; WhatsApp &gt; Configuration &gt; Webhook &gt; Edit. Paste the callback URL, use the same phrase as WHATSAPP_WEBHOOK_VERIFY_TOKEN as the verify token, then subscribe to the two fields.
            </p>
          </div>
        </div>
      </details>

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
// Message Log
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

const STATUS_FILTERS: { value: string; label: string }[] = [
  { value: "QUEUED", label: "Waiting" },
  { value: "SENT", label: "Sent" },
  { value: "DELIVERED", label: "Delivered" },
  { value: "READ", label: "Read" },
  { value: "FAILED", label: "Failed" },
];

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
  const filtered = Boolean(status || template || q);
  const ownTemplates = templates.data?.custom ?? [];

  return (
    <>
      <Hero title="Message Log" subtitle="Every WhatsApp message to a parent or a test phone, with its ticks from Meta. A failed message shows Meta's reason and can be sent again.">
        <PaymentsMetric label="Sent" value={data?.month.sent ?? "…"} icon={<Send size={14} />} />
        <PaymentsMetric label="Delivered" value={data?.month.delivered ?? "…"} icon={<CheckCheck size={14} />} tone="emerald" />
        <PaymentsMetric label="Cost" value={data ? `₹${data.month.estimatedCost}` : "…"} icon={<Wallet size={14} />} tone="cyan" />
      </Hero>

      <section className="mt-6 math-card p-5 sm:p-6">
        {data ? (
          <p className="mb-4 text-sm font-semibold text-slate-500 dark:text-slate-400">
            {data.month.monthLabel}: an estimate of Meta&apos;s charge, ₹{data.month.ratePerMessage} for each delivered payment message plus 18% GST.{data.month.failed ? ` ${data.month.failed} failed (not charged).` : ""}
          </p>
        ) : null}
        <div className="grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <label className="relative min-w-0">
            <span className="sr-only">Search</span>
            <Search size={16} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
            <input className="math-input pl-11" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Student name, code, or phone" />
          </label>
          <select className="math-input" aria-label="Status" value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
            <option value="">Every status</option>
            {STATUS_FILTERS.map((row) => <option key={row.value} value={row.value}>{row.label}</option>)}
          </select>
          <select className="math-input" aria-label="Message" value={template} onChange={(event) => { setTemplate(event.target.value); setPage(1); }}>
            <option value="">Every message</option>
            <optgroup label="Automatic messages">
              {(templates.data?.templates ?? []).map((item) => <option key={item.name} value={item.name}>{item.title}</option>)}
            </optgroup>
            {ownTemplates.length ? (
              <optgroup label="Your own templates">
                {ownTemplates.map((item) => <option key={item.name} value={item.name}>{item.title}</option>)}
              </optgroup>
            ) : null}
          </select>
        </div>

        {query.isLoading ? <div className="mt-5"><PaymentsLoading label="Loading messages..." /></div> : null}
        {query.error ? <div className="mt-5"><ErrorState message="Messages could not be loaded. Refresh the page to try again." /></div> : null}
        {data && !data.items.length ? (
          <div className="mt-5"><EmptyNote>{filtered ? "No messages for this search." : "No messages yet. They appear here as soon as one is queued."}</EmptyNote></div>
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
        {data && pages > 1 ? <Pager page={page} pages={pages} total={data.total} noun="messages" onPage={setPage} /> : null}
      </section>
    </>
  );
}

function Pager({ page, pages, total, noun, onPage }: { page: number; pages: number; total: number; noun: string; onPage: (page: number) => void }) {
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm font-bold text-slate-600 dark:text-slate-300">
      <span className="tabular-nums">Page {page} of {pages} · {total} {noun}</span>
      <span className="flex gap-2">
        <button type="button" className="math-button-secondary h-10" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <button type="button" className="math-button-secondary h-10" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Parent Numbers
// ---------------------------------------------------------------------------

const PROBLEM_LABEL: Record<Exclude<NumberProblem, null>, string> = {
  NO_CONSENT: "No consent yet",
  UNREADABLE: "Number can't be read",
  NOT_ON_WHATSAPP: "Not on WhatsApp",
  STOPPED: "Parent asked to stop",
};

function NumberStatus({ row }: { row: WhatsAppNumber }) {
  if (!row.problem) return <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-black text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-200"><CheckCircle2 size={12} />Ready</span>;
  const tone = row.problem === "NO_CONSENT" ? "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200" : "bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-200";
  return <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-black ${tone}`}>{PROBLEM_LABEL[row.problem]}</span>;
}

const NUMBERS_PAGE_SIZE = 50;
const NO_NUMBER = "NO_NUMBER";

export function WhatsAppNumbersPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  useEffect(() => {
    const timer = window.setTimeout(() => setQ(search.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [search]);
  const problem = filter === NO_NUMBER ? "" : filter;
  const query = useQuery({ queryKey: [...KEY, "numbers", problem, q], queryFn: () => getWhatsAppNumbers({ problem: problem || undefined, q: q || undefined }), enabled: ready });
  const done = () => {
    setChosen(new Set());
    queryClient.invalidateQueries({ queryKey: [...KEY, "numbers"] });
    queryClient.invalidateQueries({ queryKey: [...KEY, "student"] });
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
  };
  const consent = useMutation({ mutationFn: ({ ids, on }: { ids: string[]; on: boolean }) => setWhatsAppConsent(ids, on), onSuccess: done });
  const stop = useMutation({ mutationFn: ({ id, on }: { id: string; on: boolean }) => setWhatsAppStopped(id, on), onSuccess: done });
  useEffect(() => { setChosen(new Set()); setPage(1); }, [filter, q]);

  const items = useMemo(() => query.data?.items ?? [], [query.data]);
  const pages = Math.max(1, Math.ceil(items.length / NUMBERS_PAGE_SIZE));
  const shown = items.slice((page - 1) * NUMBERS_PAGE_SIZE, page * NUMBERS_PAGE_SIZE);
  const choosable = shown.filter((row) => row.number);
  const allChosen = choosable.length > 0 && choosable.every((row) => chosen.has(row.id));
  const withoutNumber = useMemo(() => {
    const rows = query.data?.studentsWithoutNumber ?? [];
    const needle = q.toLowerCase();
    return needle ? rows.filter((row) => `${row.studentName} ${row.studentCode}`.toLowerCase().includes(needle)) : rows;
  }, [query.data, q]);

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
    { key: NO_NUMBER, label: "No number", count: summary.studentsWithoutNumber },
  ];

  return (
    <>
      <Hero title="Parent Numbers" subtitle="Each student's father and mother numbers, from the student record (the WhatsApp number, or the mobile when that is empty). A message goes only to a number with consent.">
        <PaymentsMetric label="Ready" value={summary.ready} icon={<CheckCircle2 size={14} />} tone="emerald" />
        <PaymentsMetric label="No Consent" value={summary.noConsent} icon={<Users size={14} />} tone={summary.noConsent ? "amber" : "slate"} />
        <PaymentsMetric label="To Fix" value={summary.unreadable + summary.notOnWhatsApp + summary.studentsWithoutNumber} icon={<AlertTriangle size={14} />} tone={summary.unreadable + summary.notOnWhatsApp + summary.studentsWithoutNumber ? "amber" : "slate"} />
      </Hero>

      <Panel
        icon={<Phone size={14} />}
        kicker="Consent"
        title="Numbers And Consent"
        description="Tick the numbers whose parent agreed to WhatsApp updates (on the admission form or a call), then press Consent Given. To fix a number, correct it on the student's record: changing a number clears its consent."
      >
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap gap-2" role="tablist" aria-label="Show">
            {chips.map((chip) => (
              <button
                key={chip.key || "all"}
                type="button"
                role="tab"
                aria-selected={filter === chip.key}
                onClick={() => setFilter(chip.key)}
                className={`rounded-full px-3.5 py-2 text-sm font-black transition ${filter === chip.key ? "bg-slate-900 text-white dark:bg-white dark:text-slate-950" : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-900 dark:text-slate-300"}`}
              >
                {chip.label} <span className="tabular-nums opacity-70">{chip.count}</span>
              </button>
            ))}
          </div>
          <label className="relative min-w-0 lg:w-80">
            <span className="sr-only">Search</span>
            <Search size={16} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
            <input className="math-input pl-11" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Student, parent, or phone" />
          </label>
        </div>
        <div className="mt-3"><InlineError error={consent.error || stop.error} /></div>

        {filter === NO_NUMBER ? (
          withoutNumber.length ? (
            <div className="mt-4 overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800">
              <table className="w-full min-w-[480px] text-left text-sm">
                <thead className="bg-slate-50 text-xs font-black uppercase tracking-[0.08em] text-slate-500 dark:bg-slate-900 dark:text-slate-400">
                  <tr><th className="px-3 py-3">Student</th><th className="px-3 py-3">What To Do</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {withoutNumber.map((row) => (
                    <tr key={row.studentId} className="bg-white/80 dark:bg-slate-950/60">
                      <td className="px-3 py-3"><p className="font-black text-slate-950 dark:text-white">{row.studentName}</p><p className="text-xs font-bold text-slate-400">{row.studentCode}</p></td>
                      <td className="px-3 py-3 font-semibold text-slate-600 dark:text-slate-300">Add the father&apos;s or mother&apos;s mobile on the student&apos;s record.</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="mt-4"><EmptyNote>Every student has at least one parent number{q ? " for this search" : ""}.</EmptyNote></div>
          )
        ) : !items.length ? (
          <div className="mt-4"><EmptyNote>Nothing here{filter || q ? " for this filter" : ""}.</EmptyNote></div>
        ) : (
          <>
            <div className="mt-4 overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="bg-slate-50 text-xs font-black uppercase tracking-[0.08em] text-slate-500 dark:bg-slate-900 dark:text-slate-400">
                  <tr>
                    <th className="w-10 px-3 py-3">
                      <input
                        type="checkbox"
                        aria-label="Choose every number on this page"
                        checked={allChosen}
                        onChange={() => {
                          const next = new Set(chosen);
                          choosable.forEach((row) => (allChosen ? next.delete(row.id) : next.add(row.id)));
                          setChosen(next);
                        }}
                      />
                    </th>
                    <th className="px-3 py-3">Student</th>
                    <th className="px-3 py-3">Parent</th>
                    <th className="px-3 py-3">Number</th>
                    <th className="px-3 py-3">Status</th>
                    <th className="px-3 py-3 text-right">Messages</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {shown.map((row) => (
                    <tr key={row.id} className={chosen.has(row.id) ? "bg-blue-50/70 dark:bg-blue-950/20" : "bg-white/80 dark:bg-slate-950/60"}>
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
            {pages > 1 ? <Pager page={page} pages={pages} total={items.length} noun="numbers" onPage={setPage} /> : null}
          </>
        )}
      </Panel>

      {chosen.size ? (
        <div className="pointer-events-none fixed inset-x-0 bottom-0 z-40 flex justify-center px-4 pb-[calc(1rem+env(safe-area-inset-bottom,0px))]">
          <div role="region" aria-label="Chosen numbers" className="pointer-events-auto flex max-w-full flex-wrap items-center gap-2 rounded-3xl border border-slate-200 bg-white/95 p-2 pl-4 shadow-xl backdrop-blur dark:border-slate-700 dark:bg-slate-950/95">
            <span className="text-sm font-black tabular-nums text-slate-800 dark:text-slate-100">{chosen.size} chosen</span>
            <button type="button" className="math-button-primary h-10" disabled={consent.isPending} onClick={() => consent.mutate({ ids: [...chosen], on: true })}>
              {consent.isPending && consent.variables?.on ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}Consent Given
            </button>
            <button type="button" className="math-button-secondary h-10" disabled={consent.isPending} onClick={() => consent.mutate({ ids: [...chosen], on: false })}>
              {consent.isPending && consent.variables?.on === false ? <Loader2 size={16} className="animate-spin" /> : <XCircle size={16} />}Remove Consent
            </button>
            <button type="button" className="math-role-action-button h-10 px-3 text-xs" aria-label="Clear the choice" onClick={() => setChosen(new Set())}>
              <X size={15} />Clear
            </button>
          </div>
        </div>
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
            {!enabled ? "WhatsApp messages are switched off." : testMode ? "Test mode: messages go to the test phones only." : "Messages go to the numbers with consent."}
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
