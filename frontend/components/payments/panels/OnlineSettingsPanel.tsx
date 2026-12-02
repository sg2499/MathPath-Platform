"use client";

// 2026-10-09 (Payments Phase 5): Payment Settings > Online Payments.
// The two switches (fees shown to students; payments taken online), what
// is still missing before online payments can work, and the webhook
// address to add in the Razorpay dashboard. The Razorpay keys themselves
// live only on the server (backend/.env) and are never shown here.
// 2026-12-02: a third switch, UPI and bank transfer on invoices (each
// student's own account, Razorpay Smart Collect), and setting those up.

import { HeroSearch } from "@/components/payments/CommandPalette";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Copy, CreditCard, Eye, KeyRound, Landmark, Link2, Loader2, ShieldCheck, Webhook, XCircle } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { ErrorState } from "@/components/common/ErrorState";
import { InlineError, PaymentsDialog, PaymentsMetric, PaymentsLoading } from "@/components/payments/PaymentsUi";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { getOnlineSettings, setUpBankTransferAccounts, updateOnlineSettings, type OnlineSettings } from "@/lib/api/payments";

type SwitchKey = "studentFeesEnabled" | "onlinePaymentsEnabled" | "bankTransferEnabled";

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

function Check({ ok, title, children }: { ok: boolean; title: string; children: ReactNode }) {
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

export function OnlineSettingsPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["admin", "payments", "online-settings"], queryFn: getOnlineSettings, enabled: ready });
  const [confirming, setConfirming] = useState<{ key: SwitchKey; on: boolean } | null>(null);
  const mutation = useMutation({
    mutationFn: (change: { key: SwitchKey; on: boolean }) => updateOnlineSettings({ [change.key]: change.on }),
    onSuccess: (data) => {
      queryClient.setQueryData(["admin", "payments", "online-settings"], data);
      queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "payments", "online-orders"] });
      setConfirming(null);
    },
  });
  const [origin, setOrigin] = useState("");
  useEffect(() => setOrigin(window.location.origin), []);
  // Set Up Accounts makes them in batches; keep asking while some remain.
  const [setupNote, setSetupNote] = useState<{ tone: "good" | "bad"; text: string } | null>(null);
  const setup = useMutation({
    mutationFn: async () => {
      let created = 0;
      for (let round = 0; round < 40; round += 1) {
        const result = await setUpBankTransferAccounts();
        created += result.created;
        queryClient.setQueryData<OnlineSettings>(["admin", "payments", "online-settings"], (old) => (old ? { ...old, bankTransfer: result.status } : old));
        if (result.failed.length) return { created, result };
        if (!result.remaining || !result.created) return { created, result };
      }
      return { created, result: null };
    },
    onSuccess: ({ created, result }) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "payments", "online-settings"] });
      if (result?.failed.length) {
        setSetupNote({ tone: "bad", text: `${created} made. Razorpay refused the next one (${result.failed[0].studentCode}): ${result.failed[0].error}` });
      } else {
        setSetupNote({ tone: "good", text: created ? `${created} account${created === 1 ? "" : "s"} made. Every active student has one.` : "Every active student already has one." });
      }
    },
  });

  if (!ready) return null;
  if (query.isLoading) return <PaymentsLoading label="Loading online payment settings..." variant="cards" />;
  if (query.error || !query.data) return <ErrorState message="Online payment settings could not be loaded. Refresh the page to try again." />;
  const settings: OnlineSettings = query.data;
  const webhookUrl = `${origin}${settings.webhookPath}`;
  const canTurnOnline = settings.problems.length === 0;
  const bank = settings.bankTransfer;
  const canTurnBank = bank.problems.length === 0;

  const ask = (key: SwitchKey, on: boolean) => {
    mutation.reset();
    // Switching off is immediate; switching on is confirmed first, because
    // every student (or every parent with a link) sees it at once.
    if (!on) mutation.mutate({ key, on });
    else setConfirming({ key, on });
  };

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="relative z-10 flex flex-col gap-6 xl:flex-row xl:items-end xl:justify-between">
          <div>
            <p className="math-block-header"><CreditCard size={14} />Payment Settings</p>
            <h1 className="math-title">Online Payments</h1>
            <p className="math-subtitle">Fees for students in their login, and payments by Razorpay from the student login or a pay link sent to a parent.</p>
            <HeroSearch />
          </div>
          <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-3 xl:shrink-0">
            <PaymentsMetric label="Online" value={settings.onlinePaymentsLive ? "Live" : "Off"} icon={<CreditCard size={14} />} tone={settings.onlinePaymentsLive ? "emerald" : "slate"} />
            <PaymentsMetric label="Razorpay" value={settings.keyMode === "LIVE" ? "Live Keys" : settings.keyMode === "TEST" ? "Test Keys" : "No Keys"} icon={<KeyRound size={14} />} tone={settings.keyMode === "LIVE" ? "emerald" : settings.keyMode === "TEST" ? "amber" : "slate"} />
            <PaymentsMetric label="Webhook" value={settings.webhookSecretSet ? "Ready" : "Not Set"} icon={<Webhook size={14} />} tone={settings.webhookSecretSet ? "emerald" : "amber"} />
          </div>
        </div>
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <p className="math-block-header"><Eye size={14} />Switches</p>
        <h2 className="text-2xl font-black text-slate-950 dark:text-white">What Students And Parents See</h2>
        <div className="mt-5 grid gap-3">
          <div className="ad-switch-row flex items-start justify-between gap-4 rounded-3xl border border-slate-200 bg-white/80 p-5 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="min-w-0">
              <h3 className="text-lg font-black text-slate-950 dark:text-white">Show Fees To Students</h3>
              <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">
                A Fees item in the student menu with their invoices, receipts and PDFs, a line on their dashboard while something is due, and a notification for each new invoice and payment.
              </p>
            </div>
            <Switch label="Show Fees To Students" on={settings.studentFeesEnabled} busy={mutation.isPending && mutation.variables?.key === "studentFeesEnabled"} onToggle={() => ask("studentFeesEnabled", !settings.studentFeesEnabled)} />
          </div>
          <div className="ad-switch-row flex items-start justify-between gap-4 rounded-3xl border border-slate-200 bg-white/80 p-5 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="min-w-0">
              <h3 className="text-lg font-black text-slate-950 dark:text-white">Take Payments Online</h3>
              <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">
                Pay now on the student&apos;s Fees page, and pay links for parents (Collections &gt; Student Fees). Each payment gets its receipt straight away.
              </p>
              {!canTurnOnline && !settings.onlinePaymentsEnabled ? (
                <p className="mt-2 text-sm font-bold text-amber-700 dark:text-amber-300">Can be switched on once the checks below are all ticked.</p>
              ) : null}
              {settings.onlinePaymentsEnabled && !settings.onlinePaymentsLive ? (
                <p className="mt-2 text-sm font-bold text-rose-700 dark:text-rose-300">Switched on, but not working: {settings.problems.join(" ")}</p>
              ) : null}
            </div>
            <Switch
              label="Take Payments Online"
              on={settings.onlinePaymentsEnabled}
              disabled={!settings.onlinePaymentsEnabled && !canTurnOnline}
              busy={mutation.isPending && mutation.variables?.key === "onlinePaymentsEnabled"}
              onToggle={() => ask("onlinePaymentsEnabled", !settings.onlinePaymentsEnabled)}
            />
          </div>
          <div className="ad-switch-row flex items-start justify-between gap-4 rounded-3xl border border-slate-200 bg-white/80 p-5 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="min-w-0">
              <h3 className="text-lg font-black text-slate-950 dark:text-white">UPI And Bank Transfer On Invoices</h3>
              <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">
                Every unpaid invoice, the Fees page and pay links show the student&apos;s own UPI ID and bank account, with a UPI QR for the amount due. Each payment is recorded by itself as Bank Transfer, with its receipt.
              </p>
              {!canTurnBank && !bank.enabled ? (
                <p className="mt-2 text-sm font-bold text-amber-700 dark:text-amber-300">Can be switched on once the Razorpay keys, webhook secret and receipt numbering are all set.</p>
              ) : null}
              {bank.enabled && !bank.live ? (
                <p className="mt-2 text-sm font-bold text-rose-700 dark:text-rose-300">Switched on, but not working: {bank.problems.join(" ")}</p>
              ) : null}
            </div>
            <Switch
              label="UPI And Bank Transfer On Invoices"
              on={bank.enabled}
              disabled={!bank.enabled && !canTurnBank}
              busy={mutation.isPending && mutation.variables?.key === "bankTransferEnabled"}
              onToggle={() => ask("bankTransferEnabled", !bank.enabled)}
            />
          </div>
        </div>
        {!confirming ? <div className="mt-3"><InlineError error={mutation.error} /></div> : null}
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <p className="math-block-header"><ShieldCheck size={14} />Checks</p>
        <h2 className="text-2xl font-black text-slate-950 dark:text-white">Ready For Online Payments?</h2>
        <ul className="mt-5 grid gap-3 lg:grid-cols-3">
          <Check ok={settings.keysReady} title="Razorpay Keys On The Server">
            {settings.keysReady ? (
              <>
                <span className="font-black tabular-nums">{settings.keyIdMasked}</span> ({settings.keyMode === "LIVE" ? "live: real money" : "test: no real money"})
              </>
            ) : (
              <>Add RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET to the backend&apos;s .env on the server, then restart the backend.</>
            )}
          </Check>
          <Check ok={settings.webhookSecretSet} title="Webhook Secret On The Server">
            {settings.webhookSecretSet ? (
              <>Set. Payments are recorded even if a parent closes the page straight after paying.</>
            ) : (
              <>Add RAZORPAY_WEBHOOK_SECRET to the .env. It is needed so a payment is recorded even if the page is closed straight after paying.</>
            )}
          </Check>
          <Check ok={settings.receiptNumberingReady} title="Receipt Numbering">
            {settings.receiptNumberingReady ? <>Set. Online payments get the next money receipt number.</> : <>Set the starting receipt number in Document Numbering first.</>}
          </Check>
        </ul>
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <p className="math-block-header"><Landmark size={14} />UPI And Bank Transfer</p>
        <h2 className="text-2xl font-black text-slate-950 dark:text-white">Students&apos; Own Accounts</h2>
        <p className="mt-1 max-w-3xl text-sm font-semibold text-slate-600 dark:text-slate-300">
          Razorpay gives each student a bank account number and UPI ID of their own. Money paid into them settles to the bank account registered with Razorpay, and Razorpay tells this site which student it came from. Smart Collect must be enabled on the Razorpay account first.
        </p>
        <div className="mt-5 grid gap-3 sm:grid-cols-3">
          <PaymentsMetric label="Accounts Ready" value={`${bank.accountsReady} / ${bank.activeStudents}`} icon={<CheckCircle2 size={14} />} tone={bank.accountsMissing ? "amber" : "emerald"} />
          <PaymentsMetric label="Recorded By Themselves" value={bank.recordedCount} icon={<Landmark size={14} />} tone="cyan" />
          <PaymentsMetric label="To Check" value={bank.unmatched.length} icon={<AlertTriangle size={14} />} tone={bank.unmatched.length ? "amber" : "slate"} />
        </div>
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button type="button" className="math-button-primary" disabled={setup.isPending || !settings.keysReady || bank.accountsMissing === 0} onClick={() => { setSetupNote(null); setup.mutate(); }}>
            {setup.isPending ? <Loader2 size={17} className="animate-spin" /> : <Landmark size={17} />}
            {setup.isPending ? "Making Accounts…" : bank.accountsMissing ? `Set Up ${bank.accountsMissing} Account${bank.accountsMissing === 1 ? "" : "s"}` : "All Set Up"}
          </button>
          {bank.keyMode === "TEST" ? <span className="text-sm font-bold text-amber-700 dark:text-amber-300">Test keys: these accounts are for checking only. Live keys make new, real ones.</span> : null}
        </div>
        <p className="mt-2 text-xs font-semibold text-slate-500 dark:text-slate-400">A new student gets theirs automatically the first time an invoice or their Fees page is opened.</p>
        {setupNote ? (
          <p className={`mt-3 text-sm font-bold ${setupNote.tone === "good" ? "text-emerald-700 dark:text-emerald-300" : "text-rose-700 dark:text-rose-300"}`} role="status">{setupNote.text}</p>
        ) : null}
        <InlineError error={setup.error} />
        {bank.unmatched.length ? (
          <div className="mt-5">
            <p className="mb-2 text-sm font-black text-slate-700 dark:text-slate-200">Payments To Check In Razorpay</p>
            <ul className="grid gap-2">
              {bank.unmatched.map((item, index) => (
                <li key={`${item.razorpayPaymentId ?? "x"}-${index}`} className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-100">
                  {item.detail}{item.razorpayPaymentId ? <span className="ml-1 font-black tabular-nums">({item.razorpayPaymentId})</span> : null}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <p className="math-block-header"><Link2 size={14} />Razorpay Webhook</p>
        <h2 className="text-2xl font-black text-slate-950 dark:text-white">This Site&apos;s Webhook</h2>
        <p className="mt-1 max-w-3xl text-sm font-semibold text-slate-600 dark:text-slate-300">
          In the Razorpay dashboard, Settings &gt; Webhooks &gt; Add New Webhook. Keep the old platform&apos;s webhook as it is: this is a second one, with its own secret. Payments the old platform starts are ignored here.
        </p>
        <div className="mt-5 grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div className="min-w-0">
            <p className="mb-1.5 text-sm font-black text-slate-700 dark:text-slate-200">Webhook URL</p>
            <CopyField value={webhookUrl} label="Copy the webhook URL" />
          </div>
          <div className="min-w-0">
            <p className="mb-1.5 text-sm font-black text-slate-700 dark:text-slate-200">Active Events To Tick</p>
            <div className="flex flex-wrap gap-2">
              {settings.webhookEvents.map((event) => (
                <code key={event} className="rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs font-black text-slate-700 dark:bg-slate-900 dark:text-slate-200">{event}</code>
              ))}
            </div>
          </div>
        </div>
      </section>

      <PaymentsDialog
        open={Boolean(confirming)}
        title={confirming?.key === "studentFeesEnabled" ? "Show fees to every student?" : confirming?.key === "bankTransferEnabled" ? "Show UPI and bank transfer on invoices?" : "Take payments online?"}
        onClose={() => setConfirming(null)}
        footer={
          <>
            <button type="button" className="math-button-secondary" onClick={() => setConfirming(null)}>Cancel</button>
            <button type="button" className="math-button-primary" disabled={mutation.isPending} onClick={() => confirming && mutation.mutate(confirming)}>
              {mutation.isPending ? <Loader2 size={17} className="animate-spin" /> : null}Switch On
            </button>
          </>
        }
      >
        <div className="grid gap-3 text-sm font-semibold text-slate-700 dark:text-slate-200">
          {confirming?.key === "studentFeesEnabled" ? (
            <p>Every student sees a Fees item in their menu straight away, with all their invoices and receipts. Check that invoices and payments are correct (for example after the history import) before switching this on.</p>
          ) : confirming?.key === "bankTransferEnabled" ? (
            <>
              <p>Every unpaid invoice PDF, the Fees page and pay links show the student&apos;s own UPI ID and bank account, with a QR for the amount due. Payments into them are recorded by themselves.</p>
              {bank.accountsMissing ? <p>{bank.accountsMissing} student{bank.accountsMissing === 1 ? " has" : "s have"} no account yet: use Set Up Accounts below, or each is made the first time it is needed.</p> : null}
              {settings.keyMode === "TEST" ? (
                <p className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">The server has Razorpay test keys: these accounts do not take real money. Use this for checking only.</p>
              ) : null}
            </>
          ) : (
            <>
              <p>Students see Pay now on their Fees page, and pay links start working.</p>
              {settings.keyMode === "TEST" ? (
                <p className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">The server has Razorpay test keys: no real money moves, and real cards and UPI do not work. Use this for checking only.</p>
              ) : (
                <p className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 font-bold text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200">Live keys: payments are real money into the Math Path Razorpay account.</p>
              )}
            </>
          )}
          <InlineError error={mutation.error} />
        </div>
      </PaymentsDialog>
    </>
  );
}
