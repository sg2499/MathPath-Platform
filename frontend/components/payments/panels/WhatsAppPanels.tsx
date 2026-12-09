"use client";

// 2026-11-29 (WhatsApp Release 1), reorganised 2026-12-01 into five tabs,
// one job each (Shailesh: "everything belongs exactly where it should"), and
// tidied 2026-12-03 ("clean, neat, professional, top notch"):
//   Settings           -- sub-tabs: Overview (ready checks and the two
//                         switches), Sending Rules, Business Profile, Meta
//                         Connection.
//   Automatic Messages -- WhatsAppTemplatePanels.tsx (Payments / Learning)
//   Send To Parents    -- WhatsAppTemplatePanels.tsx
//   Message Log        -- one row per event, sub-tabs by kind, day headings,
//                         Send Again for every failed message at once.
//   Parent Numbers     -- one row per student, father and mother side by side.
// The WhatsApp keys live only on the server (backend/.env).

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, Ban, BellRing, BookOpenCheck, Check, CheckCheck, CheckCircle2, ChevronDown, Clock3, Copy, FileText, FlaskConical, Inbox, ListChecks,
  Loader2, MessageCircle, PencilLine, Phone, RotateCcw, Search, Send, ShieldCheck, SlidersHorizontal, UserRound, Users, Wallet, Webhook, X, XCircle,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { ErrorState } from "@/components/common/ErrorState";
import {
  EmptyNote, Hero, KEY, Notice, Panel, SubTabs, Switch, formatPhone, useSubTab, useWhatsAppSettings,
} from "@/components/payments/panels/WhatsAppShared";
import { WhatsAppProfilePanel } from "@/components/payments/panels/WhatsAppProfilePanel";
import { FieldLabel, InlineError, PaymentsDialog, PaymentsLoading, PaymentsMetric } from "@/components/payments/PaymentsUi";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { formatMathPathDateTime, formatMathPathTime } from "@/lib/date";
import {
  getStudentWhatsApp, getWhatsAppNumbers, getWhatsAppTemplates, listWhatsAppMessages, listWhatsAppReplies, recheckWhatsAppNumber, retryWhatsAppMessage, retryWhatsAppMessages,
  setWhatsAppConsent, setWhatsAppStopped, updateWhatsAppSettings, withdrawWhatsAppMessage,
  type NumberProblem, type WhatsAppCategory, type WhatsAppEvent, type WhatsAppLogFilters, type WhatsAppMessage, type WhatsAppNumber,
  type WhatsAppSettings, type WhatsAppSettingsUpdate,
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
// 2026-12-03: four sub-tabs instead of one long page. Overview (is it ready,
// the two switches), Sending Rules, Business Profile and Meta Connection.

type Confirm = { title: string; body: ReactNode; change: WhatsAppSettingsUpdate; action: string };

const KEY_NAMES: { key: keyof WhatsAppSettings["keys"]; name: string; label: string }[] = [
  { key: "accessToken", name: "WHATSAPP_ACCESS_TOKEN", label: "Access token" },
  { key: "phoneNumberId", name: "WHATSAPP_PHONE_NUMBER_ID", label: "Phone number ID" },
  { key: "businessAccountId", name: "WHATSAPP_BUSINESS_ACCOUNT_ID", label: "Business account ID" },
  { key: "appId", name: "WHATSAPP_APP_ID", label: "App ID (for PDF samples)" },
  { key: "appSecret", name: "WHATSAPP_APP_SECRET", label: "App secret" },
  { key: "webhookVerifyToken", name: "WHATSAPP_WEBHOOK_VERIFY_TOKEN", label: "Webhook verify token" },
];

const SETTINGS_VIEWS = ["overview", "rules", "profile", "meta"] as const;
type SettingsView = (typeof SETTINGS_VIEWS)[number];
const DEFAULT_QUIET = { quietStart: "21:30", quietEnd: "07:30" };

export function WhatsAppSettingsPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const query = useWhatsAppSettings(ready);
  const templates = useQuery({ queryKey: [...KEY, "templates"], queryFn: getWhatsAppTemplates, enabled: ready });
  const [view, setView] = useSubTab<SettingsView>(SETTINGS_VIEWS, "overview");
  const [confirming, setConfirming] = useState<Confirm | null>(null);
  const [phones, setPhones] = useState("");
  const [editPhones, setEditPhones] = useState(false);
  const [showChecks, setShowChecks] = useState(false);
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
    onSuccess: (data) => { afterSave(data); flashPhones(); setEditPhones(false); },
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
  const total = templates.data?.templates.length ?? 19;
  const queued = (settings.queue.QUEUED ?? 0) + (settings.queue.SENDING ?? 0);
  const heard = settings.webhookReady && Boolean(settings.lastWebhookAt);
  const quietOff = rules.quietStart === rules.quietEnd;

  const checks: { ok: boolean; title: string; text: ReactNode }[] = [
    {
      ok: settings.keysReady,
      title: "Connected To Meta",
      text: settings.keysReady ? "The WhatsApp keys are on the server." : "Some WhatsApp keys are missing on the server: see Meta Connection.",
    },
    {
      ok: heard,
      title: "Delivery Ticks From Meta",
      text: heard ? <>Last heard from Meta {formatMathPathDateTime(settings.lastWebhookAt)}.</> : "Meta has not called back yet: see Meta Connection.",
    },
    {
      ok: approved > 0,
      title: "Messages Approved By Meta",
      text: `${approved} of ${total} approved.${approved < total ? " The rest are on Automatic Messages." : ""}`,
    },
    {
      ok: settings.testNumbers.length > 0,
      title: "A Test Phone",
      text: settings.testNumbers.length ? settings.testNumbers.map(formatPhone).join(", ") : "Add your own phone under Test Phones, to try each message first.",
    },
    {
      ok: Boolean(settings.keys.appId),
      title: "PDF Attachments",
      text: settings.keys.appId ? "Invoices and receipts go with their PDF." : "The App ID is missing on the server: see Meta Connection.",
    },
    {
      ok: settings.onlinePaymentsLive,
      title: "Online Payments",
      text: settings.onlinePaymentsLive ? "Live: the Pay Online button opens the student's pay link." : "Off: messages with a Pay Online button stay off until online payments are live.",
    },
  ];
  const readyCount = checks.filter((check) => check.ok).length;
  const allReady = readyCount === checks.length;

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
  const phonesForm = (
    <form
      className="flex flex-col gap-3 sm:flex-row sm:items-end"
      onSubmit={(event) => { event.preventDefault(); savePhones.mutate(); }}
    >
      <label className="min-w-0 flex-1">
        <FieldLabel hint="Up to 5, separated by commas">Test Phones</FieldLabel>
        <input className="math-input" value={phones} onChange={(event) => setPhones(event.target.value)} placeholder="98123 45678, 98765 43210" />
      </label>
      <div className="flex items-center gap-3">
        <SavedNote show={phonesSaved} />
        <button type="submit" className="math-button-secondary whitespace-nowrap" disabled={savePhones.isPending}>
          {savePhones.isPending ? <Loader2 size={16} className="animate-spin" /> : <Check size={16} />}Save Phones
        </button>
      </div>
    </form>
  );

  return (
    <>
      <Hero title="WhatsApp Settings" subtitle="Messages to parents go from +91 89810 13400. Check what is ready, switch sending on, and set when messages may go.">
        <PaymentsMetric label="Status" value={modeLabel(settings)} icon={<MessageCircle size={14} />} tone={!settings.enabled ? "slate" : settings.testMode ? "amber" : "emerald"} />
        <PaymentsMetric label="Ready" value={`${readyCount} / ${checks.length}`} icon={<ListChecks size={14} />} tone={allReady ? "emerald" : "amber"} />
        <PaymentsMetric label="Waiting" value={queued} icon={<Clock3 size={14} />} tone={queued ? "amber" : "slate"} />
      </Hero>

      <SubTabs<SettingsView>
        label="Settings sections"
        value={view}
        onChange={setView}
        tabs={[
          { key: "overview", label: "Overview", icon: <ShieldCheck size={15} />, flag: !allReady },
          { key: "rules", label: "Sending Rules", icon: <SlidersHorizontal size={15} /> },
          { key: "profile", label: "Business Profile", icon: <UserRound size={15} /> },
          { key: "meta", label: "Meta Connection", icon: <Webhook size={15} />, flag: !(settings.keysReady && heard) },
        ]}
      />

      {view === "overview" ? (
        <>
          <Panel icon={<ListChecks size={14} />} kicker="Checklist" title="Ready To Send">
            {allReady && !showChecks ? (
              <div className="flex flex-col gap-3 rounded-2xl border border-emerald-200 bg-emerald-50/80 px-4 py-3 dark:border-emerald-900/60 dark:bg-emerald-950/30 sm:flex-row sm:items-center sm:justify-between">
                <p className="flex items-start gap-2 text-sm font-bold text-emerald-800 dark:text-emerald-200">
                  <CheckCircle2 size={18} className="mt-0.5 shrink-0" />
                  <span>All {checks.length} checks pass: connected to Meta, ticks coming back, {approved} of {total} messages approved, PDFs attached.</span>
                </p>
                <button type="button" className="math-role-action-button h-9 shrink-0 px-3 text-xs" onClick={() => setShowChecks(true)}>Show Checks</button>
              </div>
            ) : (
              <ul className="grid gap-3 md:grid-cols-2">
                {checks.map((check) => <CheckRow key={check.title} ok={check.ok} title={check.title}>{check.text}</CheckRow>)}
              </ul>
            )}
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
                    <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">
                      {settings.testMode ? "On: every message goes only to the test phones, never to a parent." : "Off: messages go to parents. Test students' messages still go only to the test phones."}
                    </p>
                  </div>
                  <Switch label="Test Mode" on={settings.testMode} busy={mutation.isPending && mutation.variables?.testMode !== undefined} onToggle={askTestMode} />
                </div>
                <div className="mt-4 border-t border-slate-100 pt-4 dark:border-slate-800">
                  {settings.testMode || editPhones || !settings.testNumbers.length ? phonesForm : (
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                      <p className="min-w-0 text-sm font-semibold text-slate-600 dark:text-slate-300">
                        <span className="font-black text-slate-800 dark:text-slate-100">Test phones: </span>
                        <span className="tabular-nums">{settings.testNumbers.map(formatPhone).join(", ")}</span>
                        <span className="block text-xs text-slate-500 dark:text-slate-400">Used by Send A Test and for the test students.</span>
                      </p>
                      <div className="flex shrink-0 items-center gap-3">
                        <SavedNote show={phonesSaved} />
                        <button type="button" className="math-role-action-button h-9 px-3 text-xs" onClick={() => setEditPhones(true)}><PencilLine size={14} />Change</button>
                      </div>
                    </div>
                  )}
                  {savePhones.error ? <div className="mt-3"><InlineError error={savePhones.error} /></div> : null}
                </div>
              </div>
            </div>
            {!confirming && mutation.error ? <div className="mt-3"><InlineError error={mutation.error} /></div> : null}
          </Panel>
        </>
      ) : null}

      {view === "rules" ? (
        <Panel icon={<SlidersHorizontal size={14} />} kicker="Rules" title="Sending Rules And Prices" description="When messages may go, how many a day, the phone parents are asked to call, the mock score that counts as low, and Meta's prices for the cost estimates.">
          <form className="grid gap-4 md:grid-cols-2" onSubmit={(event) => { event.preventDefault(); saveRules.mutate(); }}>
            <SubCard title="Quiet Hours">
              <div className="flex items-center justify-between gap-3">
                <span className="text-sm font-bold text-slate-700 dark:text-slate-200">{quietOff ? "No quiet hours" : "Quiet hours on"}</span>
                <Switch
                  label="Quiet hours"
                  on={!quietOff}
                  onToggle={() => setRules(quietOff ? { ...rules, ...DEFAULT_QUIET } : { ...rules, quietStart: "00:00", quietEnd: "00:00" })}
                />
              </div>
              {!quietOff ? (
                <div className="grid grid-cols-2 gap-3">
                  <label className="min-w-0">
                    <FieldLabel>From</FieldLabel>
                    <input type="time" className="math-input tabular-nums" value={rules.quietStart} onChange={(event) => setRules({ ...rules, quietStart: event.target.value })} />
                  </label>
                  <label className="min-w-0">
                    <FieldLabel>Until</FieldLabel>
                    <input type="time" className="math-input tabular-nums" value={rules.quietEnd} onChange={(event) => setRules({ ...rules, quietEnd: event.target.value })} />
                  </label>
                </div>
              ) : null}
              <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">
                {quietOff
                  ? "Messages go at any time of day."
                  : `India time. Between ${rules.quietStart} and ${rules.quietEnd} messages wait until ${rules.quietEnd}.`}
                {" "}Money receipts and the 9 pm practice message always go at once.
              </p>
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
              <div className="grid grid-cols-2 gap-3">
                <label className="min-w-0">
                  <FieldLabel hint="Payments, learning">Utility</FieldLabel>
                  <input className="math-input tabular-nums" inputMode="decimal" value={rules.ratePerMessage} onChange={(event) => setRules({ ...rules, ratePerMessage: event.target.value })} />
                </label>
                <label className="min-w-0">
                  <FieldLabel hint="Your offers">Marketing</FieldLabel>
                  <input className="math-input tabular-nums" inputMode="decimal" value={rules.marketingRatePerMessage} onChange={(event) => setRules({ ...rules, marketingRatePerMessage: event.target.value })} />
                </label>
              </div>
              <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">Before GST. Used only for the cost estimates.</p>
            </SubCard>
            <SubCard title="Mock Benchmark">
              <label className="min-w-0">
                <FieldLabel hint="1 to 100">Below This Score (%)</FieldLabel>
                <input className="math-input tabular-nums" inputMode="numeric" value={rules.mockBenchmarkPercent} onChange={(event) => setRules({ ...rules, mockBenchmarkPercent: event.target.value })} />
              </label>
              <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">A mock scored below this sends the parent the &ldquo;Mock below benchmark&rdquo; message.</p>
            </SubCard>
            <div className="flex flex-wrap items-center justify-end gap-3 md:col-span-2">
              <SavedNote show={rulesSaved} />
              <button type="submit" className="math-button-primary" disabled={saveRules.isPending}>
                {saveRules.isPending ? <Loader2 size={17} className="animate-spin" /> : <Check size={17} />}Save Changes
              </button>
            </div>
            {saveRules.error ? <div className="md:col-span-2"><InlineError error={saveRules.error} /></div> : null}
          </form>
        </Panel>
      ) : null}

      {view === "profile" ? (
        settings.keysReady ? <WhatsAppProfilePanel /> : (
          <Panel icon={<UserRound size={14} />} kicker="What Parents See" title="Business Profile">
            <Notice tone="amber">The profile can be set once WhatsApp is connected to Meta: see Meta Connection.</Notice>
          </Panel>
        )
      ) : null}

      {view === "meta" ? (
        <Panel
          icon={<Webhook size={14} />}
          kicker="Meta Connection"
          title="Keys And Webhook"
          description={settings.keysReady && heard ? "Connected. Only needed again if the keys or the webhook change." : "Setup for whoever manages the server and the Meta app."}
        >
          <div className="grid gap-5 lg:grid-cols-2">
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
              {heard ? <p className="text-xs font-bold text-slate-500 dark:text-slate-400">Last heard from Meta {formatMathPathDateTime(settings.lastWebhookAt)}.</p> : null}
            </div>
          </div>
        </Panel>
      ) : null}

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
// 2026-12-03 (Shailesh: "sub tabs in that tab so that we can select different
// categories and then see the logs for those message groups only"). One row
// per event (an invoice, a receipt, a reminder ...) with every parent number
// under it, grouped by day; sub-tabs by kind, a period and status chips. The
// failed view can send every failed message again in one go.

const TICKS: Record<string, { icon: ReactNode; label: string; className: string }> = {
  QUEUED: { icon: <Clock3 size={14} />, label: "Waiting", className: "text-slate-500 dark:text-slate-400" },
  SENDING: { icon: <Loader2 size={14} className="animate-spin" />, label: "Sending", className: "text-slate-500 dark:text-slate-400" },
  SENT: { icon: <Check size={14} />, label: "Sent", className: "text-slate-600 dark:text-slate-300" },
  DELIVERED: { icon: <CheckCheck size={14} />, label: "Delivered", className: "text-slate-700 dark:text-slate-200" },
  READ: { icon: <CheckCheck size={14} />, label: "Read", className: "text-sky-600 dark:text-sky-300" },
  FAILED: { icon: <AlertTriangle size={14} />, label: "Failed", className: "text-rose-600 dark:text-rose-300" },
  SKIPPED: { icon: <Ban size={14} />, label: "Not sent", className: "text-slate-400 dark:text-slate-500" },
};

function Ticks({ message }: { message: Pick<WhatsAppMessage, "status"> }) {
  const style = TICKS[message.status] ?? TICKS.QUEUED;
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap text-xs font-black ${style.className}`}>{style.icon}{style.label}</span>;
}

const CATEGORY_TABS: { key: WhatsAppCategory; label: string; icon: ReactNode }[] = [
  { key: "ALL", label: "All", icon: <Inbox size={15} /> },
  { key: "DOCUMENTS", label: "Invoices & Receipts", icon: <FileText size={15} /> },
  { key: "REMINDERS", label: "Reminders", icon: <BellRing size={15} /> },
  { key: "LEARNING", label: "Learning", icon: <BookOpenCheck size={15} /> },
  { key: "BY_HAND", label: "Sent By Hand", icon: <Send size={15} /> },
  { key: "TESTS", label: "Tests", icon: <FlaskConical size={15} /> },
  { key: "REPLIES", label: "Replies", icon: <MessageCircle size={15} /> },
];
const CATEGORY_KEYS = CATEGORY_TABS.map((tab) => tab.key);

const STATUS_CHIPS: { value: string; label: string }[] = [
  { value: "", label: "Every status" },
  { value: "FAILED", label: "Needs attention" },
  { value: "QUEUED", label: "Waiting" },
  { value: "SENT", label: "Sent" },
  { value: "DELIVERED", label: "Delivered" },
  { value: "READ", label: "Read" },
];

function monthOptions(): { value: string; label: string }[] {
  const now = new Date();
  const rows: { value: string; label: string }[] = [];
  for (let back = 1; back <= 11; back += 1) {
    const day = new Date(now.getFullYear(), now.getMonth() - back, 1);
    rows.push({ value: `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}`, label: day.toLocaleDateString("en-IN", { month: "long", year: "numeric" }) });
  }
  return rows;
}

const IST = "Asia/Kolkata";
function istDayKey(value: string | null): string {
  if (!value) return "";
  return new Intl.DateTimeFormat("en-CA", { timeZone: IST, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(value));
}
function dayHeading(key: string): string {
  if (!key) return "Earlier";
  const today = istDayKey(new Date().toISOString());
  const yesterday = istDayKey(new Date(Date.now() - 86_400_000).toISOString());
  if (key === today) return "Today";
  if (key === yesterday) return "Yesterday";
  const [year, month, day] = key.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day, 6)).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: IST });
}

function eventTimeline(message: WhatsAppMessage): { label: string; at: string | null }[] {
  return [
    { label: "Queued", at: message.createdAt },
    { label: "Sent", at: message.sentAt },
    { label: "Delivered", at: message.deliveredAt },
    { label: "Read", at: message.readAt },
    { label: "Failed", at: message.failedAt },
  ].filter((row) => row.at);
}

// 2026-12-09: what parents wrote back (an "already paid", a question), so the
// office sees it the same day. The MathPath number answers once a day with
// the centre's phone; replies are read here.
function RepliesList({ period, q, studentId }: { period: string; q: string; studentId?: string }) {
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [period, q, studentId]);
  const query = useQuery({
    queryKey: [...KEY, "replies", period, q, studentId, page],
    queryFn: () => listWhatsAppReplies({ period, q: q || undefined, studentId }, page),
    refetchInterval: 30_000,
  });
  const data = query.data;
  if (query.isLoading) return <div className="mt-5"><PaymentsLoading label="Loading replies..." /></div>;
  if (query.error) return <div className="mt-5"><ErrorState message="Replies could not be loaded. Refresh the page to try again." /></div>;
  if (!data?.replies.length) return <div className="mt-5"><EmptyNote>{`No replies from parents for ${(data?.periodLabel ?? "this period").toLowerCase()}${q ? " and this search" : ""}.`}</EmptyNote></div>;
  const pages = Math.max(1, Math.ceil(data.total / data.pageSize));
  return (
    <>
      <ul className="mt-5 divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white/80 dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-950/60">
        {data.replies.map((reply) => (
          <li key={reply.id} className="grid gap-1 px-4 py-3 sm:grid-cols-[7rem_minmax(0,1fr)] sm:gap-4">
            <span className="text-xs font-black tabular-nums text-slate-400 sm:pt-0.5">{formatMathPathDateTime(reply.receivedAt)}</span>
            <span className="min-w-0">
              <span className="block text-sm font-black text-slate-950 dark:text-white">
                {reply.studentName ? `${reply.studentName} (${reply.studentCode})` : "Number not on any student"}
                <span className="ml-2 text-xs font-bold tabular-nums text-slate-500 dark:text-slate-400">{formatPhone(reply.from)}</span>
              </span>
              <span className="mt-1 inline-block max-w-xl whitespace-pre-line rounded-2xl rounded-tl-md bg-slate-100 px-3 py-2 text-[13px] font-medium leading-relaxed text-slate-900 dark:bg-slate-900 dark:text-slate-100">
                {reply.text || "(empty)"}
              </span>
            </span>
          </li>
        ))}
      </ul>
      {pages > 1 ? <Pager page={page} pages={pages} total={data.total} noun="replies" onPage={setPage} /> : null}
    </>
  );
}

export function WhatsAppMessagesPanel({ studentId }: { studentId?: string }) {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const [category, setCategory] = useSubTab<WhatsAppCategory>(CATEGORY_KEYS, "ALL");
  const [status, setStatus] = useState(() => {
    const wanted = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("status") : null;
    return wanted === "FAILED" || wanted === "QUEUED" ? wanted : "";
  });
  const [period, setPeriod] = useState("month");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [allInFilter, setAllInFilter] = useState(false);
  const [confirmRetry, setConfirmRetry] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    const timer = window.setTimeout(() => { setQ(search.trim()); setPage(1); }, 350);
    return () => window.clearTimeout(timer);
  }, [search]);
  const filters: WhatsAppLogFilters = { category, status: status || undefined, period, q: q || undefined, studentId };
  useEffect(() => { setChosen(new Set()); setAllInFilter(false); }, [category, status, period, q]);
  const query = useQuery({ queryKey: [...KEY, "messages", filters, page], queryFn: () => listWhatsAppMessages(filters, page), enabled: ready, refetchInterval: 20_000 });
  const refresh = () => queryClient.invalidateQueries({ queryKey: [...KEY, "messages"] });
  const retryOne = useMutation({ mutationFn: retryWhatsAppMessage, onSuccess: refresh });
  const [withdrawing, setWithdrawing] = useState<WhatsAppEvent | null>(null);
  const [withdrawReason, setWithdrawReason] = useState("");
  const withdraw = useMutation({
    mutationFn: () => withdrawWhatsAppMessage(withdrawing?.eventKey ?? "", withdrawReason.trim() || "Paid, recording later"),
    onSuccess: (result) => {
      setNote(`${withdrawing?.templateTitle ?? "The message"} for ${result.studentName ?? "this student"} will not be sent.`);
      setWithdrawing(null);
      refresh();
    },
  });
  const replies = category === "REPLIES";
  const retryBody = () => (allInFilter ? { filters: { category, period, q: q || undefined, studentId } } : { messageIds: [...chosen] });
  const preview = useMutation({ mutationFn: () => retryWhatsAppMessages({ ...retryBody(), preview: true }) });
  const retryMany = useMutation({
    mutationFn: () => retryWhatsAppMessages(retryBody()),
    onSuccess: (data) => {
      setConfirmRetry(false);
      setChosen(new Set());
      setAllInFilter(false);
      setNote(`${data.retried} message${data.retried === 1 ? "" : "s"} queued to go again.`);
      refresh();
    },
  });
  const months = useMemo(() => monthOptions(), []);

  if (!ready) return null;
  const data = query.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;
  const filtered = Boolean(status || q || period !== "month");
  const failedView = status === "FAILED";
  const failedIdsOf = (event: WhatsAppEvent) => event.messages.filter((message) => message.status === "FAILED").map((message) => message.id);
  const pageFailedIds = (data?.events ?? []).flatMap(failedIdsOf);
  const pageAllChosen = pageFailedIds.length > 0 && pageFailedIds.every((id) => chosen.has(id));
  const chosenCount = allInFilter ? (data?.statusCounts.FAILED ?? 0) : chosen.size;
  const groups: { key: string; events: WhatsAppEvent[] }[] = [];
  for (const event of data?.events ?? []) {
    const key = istDayKey(event.createdAt);
    const last = groups[groups.length - 1];
    if (last && last.key === key) last.events.push(event);
    else groups.push({ key, events: [event] });
  }
  const month = data?.month;
  const readRate = month && month.delivered ? Math.round((month.read / month.delivered) * 100) : null;

  return (
    <>
      <Hero title="Message Log" subtitle="Every message to parents, one row per invoice, receipt or reminder, with each parent number's ticks from Meta.">
        <PaymentsMetric label="Sent" value={month?.sent ?? "…"} icon={<Send size={14} />} />
        <PaymentsMetric label="Read" value={readRate === null ? "…" : `${readRate}%`} icon={<CheckCheck size={14} />} tone="emerald" />
        <PaymentsMetric label="Cost" value={month ? `₹${month.estimatedCost}` : "…"} icon={<Wallet size={14} />} tone="cyan" />
      </Hero>

      <SubTabs<WhatsAppCategory>
        label="Kinds of message"
        value={category}
        onChange={(key) => { setCategory(key); setPage(1); setOpen(null); }}
        tabs={CATEGORY_TABS.map((tab) => ({ ...tab, count: data ? data.counts[tab.key] : undefined }))}
      />

      <section className="mt-4 math-card p-5 sm:p-6">
        <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_14rem]">
          <label className="relative min-w-0">
            <span className="sr-only">Search</span>
            <Search size={16} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
            <input className="math-input pl-11" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Student name, code, or phone" />
          </label>
          <select className="math-input" aria-label="Period" value={period} onChange={(event) => { setPeriod(event.target.value); setPage(1); }}>
            <option value="today">Today</option>
            <option value="7d">Last 7 days</option>
            <option value="month">This month</option>
            {months.map((row) => <option key={row.value} value={row.value}>{row.label}</option>)}
            <option value="all">All time</option>
          </select>
        </div>
        <div className={`mt-3 flex flex-wrap gap-2 ${replies ? "hidden" : ""}`} role="group" aria-label="Status">
          {STATUS_CHIPS.map((chip) => {
            const count = chip.value && data ? data.statusCounts[chip.value as keyof typeof data.statusCounts] + (chip.value === "QUEUED" ? data.statusCounts.SENDING : 0) : null;
            const active = status === chip.value;
            const alert = chip.value === "FAILED" && Boolean(count);
            return (
              <button
                key={chip.value || "all"}
                type="button"
                aria-pressed={active}
                onClick={() => { setStatus(chip.value); setPage(1); setNote(null); }}
                className={`rounded-full px-3.5 py-1.5 text-sm font-black transition ${
                  active ? (alert ? "bg-rose-600 text-white" : "bg-slate-900 text-white dark:bg-white dark:text-slate-950")
                    : alert ? "bg-rose-50 text-rose-700 hover:bg-rose-100 dark:bg-rose-950/40 dark:text-rose-200" : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-900 dark:text-slate-300"
                }`}
              >
                {chip.label}{count !== null ? <span className="ml-1.5 tabular-nums opacity-70">{count}</span> : null}
              </button>
            );
          })}
        </div>

        {note ? <div className="mt-4"><Notice>{note}</Notice></div> : null}

        {replies ? <RepliesList period={period} q={q} studentId={studentId} /> : null}

        {!replies && failedView && data && data.statusCounts.FAILED > 0 ? (
          <div className="mt-4 flex flex-col gap-3 rounded-2xl border border-rose-200 bg-rose-50/70 px-4 py-3 dark:border-rose-900/60 dark:bg-rose-950/25 sm:flex-row sm:items-center">
            <label className="inline-flex items-center gap-2 text-sm font-black text-slate-800 dark:text-slate-100 sm:mr-auto">
              <input
                type="checkbox"
                className="h-4 w-4 accent-rose-600"
                checked={allInFilter || pageAllChosen}
                onChange={() => {
                  if (allInFilter || pageAllChosen) { setAllInFilter(false); setChosen(new Set()); return; }
                  setChosen(new Set(pageFailedIds));
                }}
              />
              {allInFilter ? `All ${data.statusCounts.FAILED} failed chosen` : chosen.size ? `${chosen.size} chosen` : "Choose failed messages"}
            </label>
            {!allInFilter && pageAllChosen && data.total > data.events.length ? (
              <button type="button" className="text-left text-sm font-black text-rose-700 underline underline-offset-2 dark:text-rose-300" onClick={() => setAllInFilter(true)}>
                Choose all {data.statusCounts.FAILED} failed in this view
              </button>
            ) : null}
            <button
              type="button"
              className="math-button-primary h-10 whitespace-nowrap"
              disabled={!chosenCount}
              onClick={() => { preview.reset(); retryMany.reset(); setConfirmRetry(true); preview.mutate(); }}
            >
              <RotateCcw size={16} />Send Again{chosenCount ? ` (${chosenCount})` : ""}
            </button>
          </div>
        ) : null}

        {!replies && query.isLoading ? <div className="mt-5"><PaymentsLoading label="Loading messages..." /></div> : null}
        {!replies && query.error ? <div className="mt-5"><ErrorState message="Messages could not be loaded. Refresh the page to try again." /></div> : null}
        {!replies && data && !data.events.length ? (
          <div className="mt-5"><EmptyNote>{filtered ? `No messages here for ${data.periodLabel.toLowerCase()}${q ? " and this search" : ""}.` : "No messages of this kind this month."}</EmptyNote></div>
        ) : null}

        {(replies ? [] : groups).map((group) => (
          <div key={group.key || "earlier"} className="mt-5">
            <h3 className="mb-2 text-xs font-black uppercase tracking-[0.12em] text-slate-400">{dayHeading(group.key)}</h3>
            <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white/80 dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-950/60">
              {group.events.map((event) => {
                const failedIds = failedIdsOf(event);
                const isOpen = open === event.eventKey;
                const picked = allInFilter || (failedIds.length > 0 && failedIds.every((id) => chosen.has(id)));
                return (
                  <li key={event.eventKey} className={picked && failedView ? "bg-rose-50/50 dark:bg-rose-950/15" : undefined}>
                    <div className="flex items-start gap-3 px-4 py-3">
                      {failedView ? (
                        <input
                          type="checkbox"
                          className="mt-1 h-4 w-4 shrink-0 accent-rose-600"
                          aria-label={`Choose ${event.templateTitle} for ${event.studentName || "this message"}`}
                          disabled={!failedIds.length || allInFilter}
                          checked={picked}
                          onChange={() => {
                            const next = new Set(chosen);
                            failedIds.forEach((id) => (picked ? next.delete(id) : next.add(id)));
                            setChosen(next);
                          }}
                        />
                      ) : null}
                      <button type="button" className="grid min-w-0 flex-1 gap-1 text-left sm:grid-cols-[4.5rem_minmax(0,1fr)_auto] sm:items-start sm:gap-4" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : event.eventKey)}>
                        <span className="text-xs font-black tabular-nums text-slate-400 sm:pt-0.5" title={event.goesAt ? "Waits a few minutes, so a slip corrected at once never reaches the parent" : undefined}>
                          {event.goesAt ? <><span className="block text-[11px] font-bold">Goes at</span>{formatMathPathTime(event.goesAt)}</> : formatMathPathTime(event.sentAt ?? event.createdAt)}
                        </span>
                        <span className="min-w-0">
                          <span className="flex flex-wrap items-center gap-2">
                            <span className="font-black text-slate-950 dark:text-white">{event.templateTitle}</span>
                            {event.testMode ? <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-black text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">Test</span> : null}
                          </span>
                          <span className="block truncate text-sm font-semibold text-slate-600 dark:text-slate-300">
                            {event.studentName ? `${event.studentName} (${event.studentCode})` : "No student"}
                          </span>
                          <span className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
                            {event.messages.map((message) => (
                              <span key={message.id} className="inline-flex items-center gap-1.5 text-xs font-bold tabular-nums text-slate-500 dark:text-slate-400">
                                {formatPhone(message.to)} <Ticks message={message} />
                              </span>
                            ))}
                          </span>
                        </span>
                        <span className="flex items-center gap-2 sm:pt-0.5">
                          <Ticks message={event} />
                          <ChevronDown size={16} className={`text-slate-400 transition ${isOpen ? "rotate-180" : ""}`} />
                        </span>
                      </button>
                    </div>
                    {isOpen ? (
                      <div className="grid gap-4 border-t border-slate-100 bg-slate-50/60 px-4 py-4 dark:border-slate-800 dark:bg-slate-900/30 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                        <div className="min-w-0 max-w-xl rounded-2xl rounded-tl-md bg-[#e7fbe0] p-3 text-[13px] leading-relaxed text-slate-900 dark:bg-emerald-950/40 dark:text-emerald-50">
                          {event.document ? <p className="mb-2 flex items-center gap-2 text-xs font-black"><FileText size={14} className="text-rose-600" />{event.document}</p> : null}
                          <p className="whitespace-pre-line font-medium">{event.text}</p>
                          {event.status === "QUEUED" && !event.sentAt ? (
                            <button
                              type="button"
                              className="math-role-action-button mt-3 h-9 bg-white px-3 text-xs dark:bg-slate-950"
                              onClick={() => { withdraw.reset(); setWithdrawReason(""); setWithdrawing(event); }}
                            >
                              <Ban size={14} />Don&apos;t Send
                            </button>
                          ) : null}
                        </div>
                        <ul className="grid content-start gap-3">
                          {event.messages.map((message) => (
                            <li key={message.id} className="rounded-2xl border border-slate-200 bg-white/80 p-3 text-sm dark:border-slate-800 dark:bg-slate-950/60">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-black tabular-nums text-slate-800 dark:text-slate-100">{formatPhone(message.to)}</span>
                                <Ticks message={message} />
                              </div>
                              <dl className="mt-1.5 grid gap-0.5 text-xs font-semibold text-slate-500 dark:text-slate-400">
                                {eventTimeline(message).map((row) => (
                                  <div key={row.label}><dt className="inline font-black">{row.label}: </dt><dd className="inline">{formatMathPathDateTime(row.at)}</dd></div>
                                ))}
                                {message.nextAttemptAt ? <div><dt className="inline font-black">Goes: </dt><dd className="inline">{formatMathPathDateTime(message.nextAttemptAt)}</dd></div> : null}
                              </dl>
                              {message.errorText ? (
                                <p className="mt-2 text-xs font-bold text-rose-700 dark:text-rose-300">
                                  {message.errorHelp ?? `Meta's reason: ${message.errorText}`}{message.errorCode ? ` (${message.errorCode})` : ""}
                                </p>
                              ) : null}
                              {message.status === "FAILED" ? (
                                <button type="button" className="math-role-action-button mt-2 h-9 px-3 text-xs" disabled={retryOne.isPending} onClick={() => retryOne.mutate(message.id)}>
                                  {retryOne.isPending && retryOne.variables === message.id ? <Loader2 size={14} className="animate-spin" /> : <RotateCcw size={14} />}Send Again
                                </button>
                              ) : null}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
        <div className="mt-3"><InlineError error={retryOne.error} /></div>
        {!replies && data && pages > 1 ? <Pager page={page} pages={pages} total={data.total} noun="messages" onPage={(next) => { setPage(next); setOpen(null); }} /> : null}
        {month ? (
          <p className="mt-5 border-t border-slate-100 pt-4 text-xs font-semibold text-slate-500 dark:border-slate-800 dark:text-slate-400">
            {month.monthLabel}: {month.delivered} delivered, an estimated ₹{month.estimatedCost} with 18% GST (₹{month.ratePerMessage} a delivered utility message).
            {Object.entries(month.costByCategory).length ? ` By kind: ${CATEGORY_TABS.filter((tab) => month.costByCategory[tab.key]).map((tab) => `${tab.label} ₹${month.costByCategory[tab.key]}`).join(", ")}.` : ""}
            {month.failed ? ` ${month.failed} failed (not charged).` : ""}
          </p>
        ) : null}
      </section>

      <PaymentsDialog
        open={Boolean(withdrawing)}
        title="Don't send this message?"
        onClose={() => { if (!withdraw.isPending) setWithdrawing(null); }}
        footer={
          <>
            <button type="button" className="math-button-secondary" disabled={withdraw.isPending} onClick={() => setWithdrawing(null)}>Keep It</button>
            <button type="button" className="math-button-primary" disabled={withdraw.isPending} onClick={() => withdraw.mutate()}>
              {withdraw.isPending ? <Loader2 size={17} className="animate-spin" /> : <Ban size={17} />}Don&apos;t Send
            </button>
          </>
        }
      >
        <div className="grid gap-3 text-sm font-semibold text-slate-700 dark:text-slate-200">
          <p>
            {withdrawing?.templateTitle} for {withdrawing?.studentName ?? "this student"} will not go to any of their numbers. It stays in the log as &ldquo;Not sent&rdquo;, and is not made again this month.
          </p>
          <label className="block">
            <FieldLabel hint="kept in the history">Why</FieldLabel>
            <input className="math-input" value={withdrawReason} onChange={(event) => setWithdrawReason(event.target.value)} placeholder="Paid, recording later" />
          </label>
          <InlineError error={withdraw.error} />
        </div>
      </PaymentsDialog>

      <PaymentsDialog
        open={confirmRetry}
        title="Send these messages again?"
        onClose={() => setConfirmRetry(false)}
        footer={
          <>
            <button type="button" className="math-button-secondary" onClick={() => setConfirmRetry(false)}>Cancel</button>
            <button type="button" className="math-button-primary" disabled={retryMany.isPending || !preview.data?.ready} onClick={() => retryMany.mutate()}>
              {retryMany.isPending ? <Loader2 size={17} className="animate-spin" /> : <RotateCcw size={17} />}Send {preview.data?.ready ?? ""} Again
            </button>
          </>
        }
      >
        <div className="grid gap-3 text-sm font-semibold text-slate-700 dark:text-slate-200">
          {preview.isPending ? <p><Loader2 size={15} className="mr-1 inline animate-spin" />Checking the messages...</p> : null}
          {preview.data ? (
            <>
              <p>{preview.data.ready} failed message{preview.data.ready === 1 ? "" : "s"} will go again, with the details as they were.</p>
              {preview.data.skippedOld ? <p className="text-slate-500">{preview.data.skippedOld} left out: failed more than 7 days ago, or past its cut-off time, so the details may be out of date.</p> : null}
              {preview.data.skippedStopped ? <p className="text-slate-500">{preview.data.skippedStopped} left out: the parent asked to stop messages.</p> : null}
              {preview.data.undeliverable ? (
                <Notice tone="amber">{preview.data.undeliverable} could not be delivered last time (the number may not be on WhatsApp, or WhatsApp needs updating). They fail again until the parent updates WhatsApp.</Notice>
              ) : null}
            </>
          ) : null}
          <InlineError error={preview.error || retryMany.error} />
        </div>
      </PaymentsDialog>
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
// 2026-12-03: one row per student (father and mother side by side), problems
// first. Meta's 131026 is "Couldn't deliver", with Try Again once the parent
// has updated WhatsApp.

const PROBLEM_LABEL: Record<Exclude<NumberProblem, null>, string> = {
  NO_CONSENT: "No consent yet",
  UNREADABLE: "Number can't be read",
  NOT_ON_WHATSAPP: "Couldn't deliver",
  STOPPED: "Parent asked to stop",
};

function NumberStatus({ row }: { row: WhatsAppNumber }) {
  if (!row.problem) return <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-black text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-200"><CheckCircle2 size={12} />Ready</span>;
  const tone = row.problem === "NO_CONSENT" ? "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200" : "bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-200";
  return <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-black ${tone}`}>{PROBLEM_LABEL[row.problem]}</span>;
}

const STUDENTS_PAGE_SIZE = 50;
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
  const recheck = useMutation({ mutationFn: recheckWhatsAppNumber, onSuccess: done });
  useEffect(() => { setChosen(new Set()); setPage(1); }, [filter, q]);

  const students = useMemo(() => {
    const rows = query.data?.items ?? [];
    const byStudent = new Map<string, WhatsAppNumber[]>();
    rows.forEach((row) => byStudent.set(row.studentId, [...(byStudent.get(row.studentId) ?? []), row]));
    const list = [...byStudent.values()].map((numbers) => ({ numbers: numbers.sort((a, b) => a.slot.localeCompare(b.slot)), first: numbers[0] }));
    // Students with a problem first, then by code.
    return list.sort((a, b) => Number(a.numbers.every((row) => !row.problem)) - Number(b.numbers.every((row) => !row.problem)) || a.first.studentCode.localeCompare(b.first.studentCode));
  }, [query.data]);
  const pages = Math.max(1, Math.ceil(students.length / STUDENTS_PAGE_SIZE));
  const shown = students.slice((page - 1) * STUDENTS_PAGE_SIZE, page * STUDENTS_PAGE_SIZE);
  const choosable = shown.flatMap((student) => student.numbers.filter((row) => row.number).map((row) => row.id));
  const allChosen = choosable.length > 0 && choosable.every((id) => chosen.has(id));
  const withoutNumber = useMemo(() => {
    const rows = query.data?.studentsWithoutNumber ?? [];
    const needle = q.toLowerCase();
    return needle ? rows.filter((row) => `${row.studentName} ${row.studentCode}`.toLowerCase().includes(needle)) : rows;
  }, [query.data, q]);

  if (!ready) return null;
  if (query.isLoading && !query.data) return <PaymentsLoading label="Loading parent numbers..." variant="cards" />;
  if (query.error || !query.data) return <ErrorState message="Parent numbers could not be loaded. Refresh the page to try again." />;
  const summary = query.data.summary;
  const toFix = summary.unreadable + summary.notOnWhatsApp + summary.studentsWithoutNumber;
  const chips: { key: string; label: string; count: number }[] = [
    { key: "", label: "All", count: summary.numbers },
    { key: "NO_CONSENT", label: "No consent", count: summary.noConsent },
    { key: "NOT_ON_WHATSAPP", label: "Couldn't deliver", count: summary.notOnWhatsApp },
    { key: "UNREADABLE", label: "Can't be read", count: summary.unreadable },
    { key: "STOPPED", label: "Stopped", count: summary.stopped },
    { key: NO_NUMBER, label: "No number", count: summary.studentsWithoutNumber },
  ];

  return (
    <>
      <Hero title="Parent Numbers" subtitle="Each student's father and mother numbers, from the student record. A message goes only to a number with consent.">
        <PaymentsMetric label="Ready" value={summary.ready} icon={<CheckCircle2 size={14} />} tone="emerald" />
        <PaymentsMetric label="No Consent" value={summary.noConsent} icon={<Users size={14} />} tone={summary.noConsent ? "amber" : "slate"} />
        <PaymentsMetric label="To Fix" value={toFix} icon={<AlertTriangle size={14} />} tone={toFix ? "amber" : "slate"} />
      </Hero>

      <Panel
        icon={<Phone size={14} />}
        kicker="Consent"
        title="Numbers And Consent"
        description="Tick the numbers whose parent agreed to WhatsApp updates, then press Consent Given. To fix a number, correct it on the student's record: changing a number clears its consent."
      >
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Show">
            {chips.map((chip) => (
              <button
                key={chip.key || "all"}
                type="button"
                aria-pressed={filter === chip.key}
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
        {filter === "NOT_ON_WHATSAPP" && summary.notOnWhatsApp ? (
          <div className="mt-4"><Notice tone="amber">WhatsApp could not deliver to these numbers: they may not be on WhatsApp, or the parent needs to update WhatsApp and accept its latest terms. Ask them by call or SMS, then press Try Again.</Notice></div>
        ) : null}
        <div className="mt-3"><InlineError error={consent.error || stop.error || recheck.error} /></div>

        {filter === NO_NUMBER ? (
          withoutNumber.length ? (
            <ul className="mt-4 divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white/80 dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-950/60">
              {withoutNumber.map((row) => (
                <li key={row.studentId} className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <span><span className="font-black text-slate-950 dark:text-white">{row.studentName}</span> <span className="text-xs font-bold text-slate-400">{row.studentCode}</span></span>
                  <span className="text-sm font-semibold text-slate-600 dark:text-slate-300">Add the father&apos;s or mother&apos;s mobile on the student&apos;s record.</span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="mt-4"><EmptyNote>Every student has at least one parent number{q ? " for this search" : ""}.</EmptyNote></div>
          )
        ) : !students.length ? (
          <div className="mt-4"><EmptyNote>Nothing here{filter || q ? " for this filter" : ""}.</EmptyNote></div>
        ) : (
          <>
            <label className="mt-4 inline-flex items-center gap-2 text-sm font-black text-slate-700 dark:text-slate-200">
              <input
                type="checkbox"
                className="h-4 w-4"
                checked={allChosen}
                onChange={() => {
                  const next = new Set(chosen);
                  choosable.forEach((id) => (allChosen ? next.delete(id) : next.add(id)));
                  setChosen(next);
                }}
              />
              Choose every number on this page
            </label>
            <ul className="mt-3 divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white/80 dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-950/60">
              {shown.map(({ numbers, first }) => (
                <li key={first.studentId} className="grid gap-3 px-4 py-3 lg:grid-cols-[14rem_minmax(0,1fr)] lg:items-center">
                  <div className="min-w-0">
                    <p className="truncate font-black text-slate-950 dark:text-white">{first.studentName}</p>
                    <p className="text-xs font-bold text-slate-400">{first.studentCode}</p>
                  </div>
                  <div className="grid gap-2 md:grid-cols-2">
                    {numbers.map((row) => (
                      <div key={row.id} className={`flex min-w-0 items-start gap-3 rounded-xl px-3 py-2 ${chosen.has(row.id) ? "bg-blue-50/80 dark:bg-blue-950/25" : "bg-slate-50 dark:bg-slate-900/60"}`}>
                        <input
                          type="checkbox"
                          className="mt-1 h-4 w-4 shrink-0"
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
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-bold text-slate-800 dark:text-slate-100">
                            {row.parentName || (row.slot === "FATHER" ? "Father" : "Mother")}
                            <span className="ml-1.5 text-xs font-semibold text-slate-400">{row.slot === "FATHER" ? "Father" : "Mother"}</span>
                          </p>
                          <p className="text-sm font-bold tabular-nums text-slate-700 dark:text-slate-200">{row.number ? formatPhone(row.number) : row.raw}</p>
                          <div className="mt-1.5 flex flex-wrap items-center gap-2">
                            <NumberStatus row={row} />
                            {row.problem === "NOT_ON_WHATSAPP" ? (
                              <button type="button" className="math-role-action-button h-8 px-2.5 text-xs" disabled={recheck.isPending} onClick={() => recheck.mutate(row.id)} title="The parent has updated WhatsApp: try this number again">
                                {recheck.isPending && recheck.variables === row.id ? <Loader2 size={13} className="animate-spin" /> : <RotateCcw size={13} />}Try Again
                              </button>
                            ) : null}
                            {row.number ? (
                              <button
                                type="button"
                                className="math-role-action-button h-8 px-2.5 text-xs"
                                disabled={stop.isPending}
                                onClick={() => stop.mutate({ id: row.id, on: !row.stopped })}
                                title={row.stopped ? row.stoppedReason ?? "" : "Stop every message to this number"}
                              >
                                {row.stopped ? <><Phone size={13} />Resume</> : <><Ban size={13} />Stop</>}
                              </button>
                            ) : null}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
            {pages > 1 ? <Pager page={page} pages={pages} total={students.length} noun="students" onPage={setPage} /> : null}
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
