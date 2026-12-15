"use client";

// 2026-12-01: two of the five Payments > WhatsApp tabs.
//   Automatic Messages -- the payment messages (10) and, since 2 Dec, the
//                         learning messages (9 since 3 Dec) that go on their
//                         own, as compact rows in groups; open a row for its
//                         preview, wording and test. 2026-12-03: two
//                         sub-tabs, Payments and Learning, instead of six
//                         stacked cards, with Meta's review in the header.
//   Send To Parents    -- your own templates, sent by hand, and every send
//                         made so far.
// Editing and sending dialogs live in WhatsAppTemplateTools.tsx.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, Award, BadgeCheck, BellRing, BookOpenCheck, CheckCircle2, ClipboardCheck, ChevronDown, Clock3, FileText, GraduationCap, History, Link2, Loader2, Moon,
  PencilLine, Plus, RefreshCw, RotateCcw, Send, Smartphone, Trash2, Wallet,
} from "lucide-react";
import { useState, type ReactNode } from "react";

import { ErrorState } from "@/components/common/ErrorState";
import { SendTemplateDialog, TemplateEditorDialog } from "@/components/payments/panels/WhatsAppTemplateTools";
import {
  Bubble, EmptyNote, Hero, KEY, Notice, Panel, SubTabs, Switch, TemplateStatusPill, formatPhone, useSubTab, useWhatsAppSettings,
} from "@/components/payments/panels/WhatsAppShared";
import { FieldLabel, InlineError, PaymentsDialog, PaymentsLoading, PaymentsMetric } from "@/components/payments/PaymentsUi";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { formatMathPathDateTime } from "@/lib/date";
import {
  deleteWhatsAppTemplate, getWhatsAppTemplates, listWhatsAppBroadcasts, resetWhatsAppTemplate, sendWhatsAppTest, submitWhatsAppTemplates,
  syncWhatsAppTemplates, updateWhatsAppSettings, type WhatsAppSettings, type WhatsAppTemplate, type WhatsAppTemplates,
} from "@/lib/api/whatsapp";

// ---------------------------------------------------------------------------
// Shared by both tabs
// ---------------------------------------------------------------------------

function editBlockedReason(item: WhatsAppTemplate): string | null {
  if (item.editable) return null;
  if (item.status === "PENDING" || item.status === "IN_APPEAL") return "Meta is reviewing it: the wording can be changed once the review is over.";
  if (item.status === "DISABLED") return "Meta has disabled this template.";
  if (item.nextEditAt) return `Meta allows one edit a day and 10 in 30 days: it can be edited again from ${formatMathPathDateTime(item.nextEditAt)}.`;
  return null;
}

function Tag({ tone, icon, children }: { tone: "sky" | "blue" | "violet" | "slate"; icon?: ReactNode; children: ReactNode }) {
  const style = {
    sky: "bg-sky-100 text-sky-700 dark:bg-sky-950/40 dark:text-sky-200",
    blue: "bg-blue-100 text-blue-700 dark:bg-blue-950/40 dark:text-blue-200",
    violet: "bg-violet-100 text-violet-700 dark:bg-violet-950/40 dark:text-violet-200",
    slate: "bg-slate-100 text-slate-600 dark:bg-slate-900 dark:text-slate-300",
  }[tone];
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-black ${style}`}>{icon}{children}</span>;
}

/** One template as a compact row; opening it shows the preview and its buttons. */
function TemplateRow({
  item, open, onToggleOpen, trailing, note, actions,
}: {
  item: WhatsAppTemplate;
  open: boolean;
  onToggleOpen: () => void;
  trailing: ReactNode;
  note?: ReactNode;
  actions: ReactNode;
}) {
  const blocked = editBlockedReason(item);
  const panelId = `wa-template-${item.name}`;
  return (
    <li className="min-w-0">
      <div className="flex items-center gap-3 px-4 py-3.5 sm:px-5">
        <button type="button" className="flex min-w-0 flex-1 items-start gap-3 text-left" aria-expanded={open} aria-controls={panelId} onClick={onToggleOpen}>
          <ChevronDown size={18} className={`mt-0.5 shrink-0 text-slate-400 transition ${open ? "rotate-180" : ""}`} />
          <span className="min-w-0">
            <span className="flex flex-wrap items-center gap-2">
              <span className="font-black text-slate-950 dark:text-white">{item.title}</span>
              <TemplateStatusPill status={item.status} />
              {item.category === "MARKETING" ? <Tag tone="violet">Marketing</Tag> : item.custom && item.category === "UTILITY" ? <Tag tone="slate">Utility</Tag> : null}
              {item.edited ? <Tag tone="blue">Wording edited</Tag> : null}
              {item.quietHoursExempt ? <Tag tone="sky" icon={<Moon size={12} />}>Sent in quiet hours too</Tag> : null}
              {item.holdMinutes ? <Tag tone="slate" icon={<Clock3 size={12} />}>Waits {item.holdMinutes} minutes</Tag> : null}
              {item.button ? <Tag tone="slate" icon={<Link2 size={12} />}>{item.button} button</Tag> : null}
            </span>
            <span className="mt-0.5 block text-sm font-semibold text-slate-600 dark:text-slate-300">{item.when}</span>
            {item.reason ? <span className="mt-1 block text-sm font-bold text-rose-700 dark:text-rose-300">Meta: {item.reason}</span> : null}
            {note}
          </span>
        </button>
        <div className="flex shrink-0 items-center">{trailing}</div>
      </div>
      {open ? (
        <div id={panelId} className="grid gap-5 border-t border-slate-100 bg-slate-50/60 px-4 py-5 dark:border-slate-800 dark:bg-slate-900/30 sm:px-5 lg:grid-cols-[minmax(0,1fr)_15rem]">
          <div className="min-w-0"><Bubble item={item} /></div>
          <div className="flex min-w-0 flex-col gap-2">
            {actions}
            {blocked ? <p className="flex items-start gap-1.5 text-xs font-bold text-slate-500"><Clock3 size={13} className="mt-0.5 shrink-0" />{blocked}</p> : null}
            {item.status === "REJECTED" ? <p className="text-xs font-bold text-slate-500">Change the wording with Edit Wording: it goes back to Meta for review.</p> : null}
            <p className="mt-auto pt-2 text-xs font-bold text-slate-400">
              Name at Meta: {item.name}
              {item.sentThisMonth ? ` · ${item.sentThisMonth} sent this month` : ""}
            </p>
          </div>
        </div>
      ) : null}
    </li>
  );
}

function RowList({ children }: { children: ReactNode }) {
  return <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white/80 dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-950/60">{children}</ul>;
}

const actionClass = "math-role-action-button h-10 w-full justify-center whitespace-nowrap px-3 text-xs";

type TemplateConfirm = { kind: "reset" | "delete"; item: WhatsAppTemplate };

/** Templates data plus the test, reset and delete dialogs both tabs use. */
function useTemplateWorkspace(ready: boolean) {
  const queryClient = useQueryClient();
  const settings = useWhatsAppSettings(ready);
  const query = useQuery({ queryKey: [...KEY, "templates"], queryFn: getWhatsAppTemplates, enabled: ready });
  const [note, setNote] = useState<string | null>(null);
  const [editing, setEditing] = useState<WhatsAppTemplate | "new" | null>(null);
  const [testing, setTesting] = useState<WhatsAppTemplate | null>(null);
  const [testTo, setTestTo] = useState("");
  const [confirm, setConfirm] = useState<TemplateConfirm | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  const refresh = (data?: WhatsAppTemplates) => {
    if (data) {
      const { templates, custom, autoFields, ratePerMessage, marketingRatePerMessage } = data;
      queryClient.setQueryData([...KEY, "templates"], { templates, custom, autoFields, ratePerMessage, marketingRatePerMessage });
    }
    queryClient.invalidateQueries({ queryKey: [...KEY, "settings"] });
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
  };
  const test = useMutation({
    mutationFn: () => sendWhatsAppTest(testing?.name ?? "", testTo),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [...KEY, "messages"] }),
  });
  const confirmAction = useMutation({
    mutationFn: (value: TemplateConfirm) => (value.kind === "reset" ? resetWhatsAppTemplate(value.item.name) : deleteWhatsAppTemplate(value.item.name)),
    onSuccess: (data, value) => {
      refresh(data);
      setConfirm(null);
      if (value.kind === "delete") setOpen(null);
      setNote(value.kind === "reset" ? `“${value.item.title}” is back to the original wording${value.item.status === "NOT_SUBMITTED" ? "" : " and went to Meta for review"}.` : `“${value.item.title}” was deleted.`);
    },
  });

  const startTest = (item: WhatsAppTemplate) => {
    test.reset();
    setTestTo(settings.data?.testNumbers[0] ?? "");
    setTesting(item);
  };
  const ask = (value: TemplateConfirm) => {
    confirmAction.reset();
    setConfirm(value);
  };

  const dialogs = query.data && settings.data ? (
    <>
      <TemplateEditorDialog
        open={editing !== null}
        item={editing === "new" ? null : editing}
        data={query.data}
        onClose={() => setEditing(null)}
        onSaved={(data, message) => { refresh(data); setEditing(null); setNote(message); }}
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
              {settings.data.testNumbers.map((number) => <option key={number} value={number}>{formatPhone(number)}</option>)}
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
  ) : null;

  const testButton = (item: WhatsAppTemplate, settingsData: WhatsAppSettings) => (
    <button
      type="button"
      className={actionClass}
      disabled={item.status !== "APPROVED" || !settingsData.testNumbers.length}
      title={!settingsData.testNumbers.length ? "Add a test phone on Settings first" : item.status !== "APPROVED" ? "Can be tested once Meta approves it" : undefined}
      onClick={() => startTest(item)}
    >
      <Smartphone size={14} />Send A Test
    </button>
  );
  const editButton = (item: WhatsAppTemplate) => (
    <button type="button" className={actionClass} disabled={!item.editable} onClick={() => setEditing(item)} title={editBlockedReason(item) ?? undefined}>
      <PencilLine size={14} />Edit Wording
    </button>
  );

  return {
    queryClient, settings, query, note, setNote, setEditing, refresh, ask, dialogs, testButton, editButton, open,
    toggleOpen: (name: string) => setOpen((current) => (current === name ? null : name)),
  };
}

// ---------------------------------------------------------------------------
// Automatic Messages
// ---------------------------------------------------------------------------

type Area = "payments" | "learning";
const AREAS = ["payments", "learning"] as const;

const GROUPS: { key: string; area: Area; title: string; kicker: string; icon: ReactNode; description: string; names: string[] }[] = [
  {
    key: "documents",
    area: "payments",
    kicker: "Invoices & Receipts",
    title: "Invoices And Receipts",
    icon: <FileText size={14} />,
    description: "Sent with the PDF when an invoice or receipt is made, cancelled or corrected.",
    names: ["invoice_issued", "payment_receipt", "receipt_corrected", "invoice_cancelled", "receipt_cancelled"],
  },
  {
    key: "reminders",
    area: "payments",
    kicker: "Reminders",
    title: "Fee Reminders",
    icon: <BellRing size={14} />,
    description: "Fees are due on the 15th. Families who still owe get a reminder on the 16th and a final one on the 25th, both at 5 pm. The list is ready at 10 am on Payments Home, and each message is checked again as it goes.",
    names: ["fee_overdue_first", "fee_overdue_final"],
  },
  {
    key: "problems",
    area: "payments",
    kicker: "Online Payments",
    title: "Payment Problems",
    icon: <AlertTriangle size={14} />,
    description: "Sent when a parent's online payment does not go through.",
    names: ["online_payment_failed"],
  },
  {
    key: "practice",
    area: "learning",
    kicker: "Practice Sheets",
    title: "Practice Sheets",
    icon: <BookOpenCheck size={14} />,
    description: "Sent at 9 pm when today's scheduled sheet is not submitted, when a sheet is not cleared and a new try opens, and when every try is used up.",
    names: ["practice_sheet_not_submitted", "practice_sheet_not_cleared", "practice_sheet_tries_used"],
  },
  {
    key: "assessments",
    area: "learning",
    kicker: "Assessments",
    title: "Assessments",
    icon: <ClipboardCheck size={14} />,
    description: "Sent when an assessment or a re-attempt is assigned, and with the result once it is submitted.",
    names: ["assessment_assigned", "assessment_reattempt_assigned", "assessment_cleared", "assessment_not_cleared"],
  },
  {
    key: "progress",
    area: "learning",
    kicker: "Mocks & Promotions",
    title: "Mocks And Promotions",
    icon: <Award size={14} />,
    description: "Sent when a mock score is below the benchmark set under Settings, and when a student moves up a level. With the new level's book invoiced, the promotion goes as one message with the invoice and Pay Online; until Meta approves that one (it switches itself on then), the promotion and the invoice go as two messages.",
    names: ["mock_below_benchmark", "level_promoted", "level_promoted_invoice"],
  },
];

export function WhatsAppAutomaticPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const work = useTemplateWorkspace(ready);
  const { queryClient, settings, query, note, setNote, refresh } = work;
  const [area, setArea] = useSubTab<Area>(AREAS, "payments");

  const submit = useMutation({
    mutationFn: (names?: string[]) => submitWhatsAppTemplates(names),
    onSuccess: (data) => {
      refresh(data);
      const failed = data.results.filter((row) => row.error);
      const sent = data.results.filter((row) => !row.error && !row.skipped).length;
      setNote(failed.length ? `${sent} sent for review; ${failed.length} refused by Meta (the reason shows on each one).` : `${sent} sent to Meta for review. Approval usually takes from a few minutes to a day.`);
    },
  });
  const sync = useMutation({
    mutationFn: syncWhatsAppTemplates,
    onSuccess: (data) => {
      refresh(data);
      setNote(data.turnedOff.length ? `Meta moved ${data.turnedOff.join(", ")} to Marketing, so it was switched off. Check it before switching it on again.` : data.turnedOn?.length ? `Approved by Meta and switched on: ${data.turnedOn.join(", ")}.` : "Statuses updated from Meta.");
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

  if (!ready) return null;
  if (query.isLoading || settings.isLoading) return <PaymentsLoading label="Loading automatic messages..." variant="cards" />;
  if (query.error || !query.data || !settings.data) return <ErrorState message="The messages could not be loaded. Refresh the page to try again." />;
  const settingsData = settings.data;
  const items = query.data.templates;
  const approved = items.filter((item) => item.status === "APPROVED").length;
  const unsent = items.filter((item) => item.status === "NOT_SUBMITTED").map((item) => item.name);
  const keysReady = settingsData.keysReady;
  const waitingForOnline = !settingsData.onlinePaymentsLive && items.some((item) => item.button && !item.switchedOn);
  const grouped = GROUPS.map((group) => ({ ...group, items: group.names.map((name) => items.find((item) => item.name === name)).filter((item): item is WhatsAppTemplate => Boolean(item)) }));
  const placed = new Set(GROUPS.flatMap((group) => group.names));
  const others = items.filter((item) => !placed.has(item.name));
  if (others.length) grouped.push({ key: "other", area: "learning", kicker: "Other", title: "Other Messages", icon: <FileText size={14} />, description: "", names: [], items: others });
  const inArea = (key: Area) => grouped.filter((group) => group.area === key).flatMap((group) => group.items);
  const areaCount = (key: Area) => `${inArea(key).filter((item) => item.switchedOn).length}/${inArea(key).length} on`;
  const waitingReview = (key: Area) => inArea(key).some((item) => item.status !== "APPROVED");

  return (
    <>
      <Hero title="Automatic Messages" subtitle="Messages that go to parents on their own. Each one goes to Meta for review first, and can be switched on once approved.">
        <PaymentsMetric label="Approved" value={`${approved} / ${items.length}`} icon={<BadgeCheck size={14} />} tone={approved === items.length ? "emerald" : "amber"} />
        <PaymentsMetric label="Switched On" value={items.filter((item) => item.switchedOn).length} icon={<CheckCircle2 size={14} />} tone="cyan" />
        <PaymentsMetric label="This Month" value={items.reduce((sum, item) => sum + item.sentThisMonth, 0)} icon={<Send size={14} />} />
      </Hero>

      <SubTabs<Area>
        label="Kinds of automatic message"
        value={area}
        onChange={setArea}
        tabs={[
          { key: "payments", label: "Payments", icon: <Wallet size={15} />, count: areaCount("payments"), flag: waitingReview("payments") },
          { key: "learning", label: "Learning", icon: <GraduationCap size={15} />, count: areaCount("learning"), flag: waitingReview("learning") },
        ]}
      />

      <section className="mt-4 math-card p-5 sm:p-6">
        <div className="flex flex-col gap-3 rounded-2xl bg-slate-50 px-4 py-3 dark:bg-slate-900/60 md:flex-row md:items-center md:justify-between">
          <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">
            <span className="font-black text-slate-800 dark:text-slate-100">Meta review: </span>
            {approved === items.length ? "every message is approved." : `${items.length - approved} waiting or not approved. Approval usually takes from a few minutes to a day.`}
          </p>
          <div className="flex shrink-0 flex-wrap gap-2">
            <button type="button" className="math-button-secondary h-10" disabled={!keysReady || sync.isPending} onClick={() => { setNote(null); sync.mutate(); }}>
              {sync.isPending ? <Loader2 size={16} className="animate-spin" /> : <RefreshCw size={16} />}Check Status With Meta
            </button>
            {unsent.length ? (
              <button type="button" className="math-button-primary h-10" disabled={!keysReady || submit.isPending} onClick={() => { setNote(null); submit.mutate(unsent); }}>
                {submit.isPending ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}Send {unsent.length} For Review
              </button>
            ) : null}
          </div>
        </div>
        {!keysReady || waitingForOnline || note || submit.error || sync.error ? (
          <div className="mt-3 grid gap-2">
            {!keysReady ? <Notice tone="amber">WhatsApp is not connected to Meta yet: see Meta Connection on the Settings tab.</Notice> : null}
            {waitingForOnline ? <Notice tone="amber">Messages with a Pay Online or Try Again button can be switched on once online payments are live.</Notice> : null}
            {note ? <Notice>{note}</Notice> : null}
            <InlineError error={submit.error || sync.error} />
          </div>
        ) : null}

        {grouped.filter((group) => group.area === area).map((group) => (
          <div key={group.key} className="mt-6">
            <div className="mb-3">
              <h2 className="flex items-center gap-2 text-lg font-black text-slate-950 dark:text-white"><span className="text-slate-400">{group.icon}</span>{group.title}</h2>
              {group.description ? <p className="mt-0.5 text-sm font-semibold text-slate-600 dark:text-slate-300">{group.description}</p> : null}
            </div>
            <RowList>
              {group.items.map((item) => {
                const needsOnline = Boolean(item.button) && !settingsData.onlinePaymentsLive;
                const rowError = toggle.error && toggle.variables?.name === item.name ? toggle.error : null;
                return (
                  <TemplateRow
                    key={item.name}
                    item={item}
                    open={work.open === item.name}
                    onToggleOpen={() => work.toggleOpen(item.name)}
                    note={rowError ? <span className="mt-2 block"><InlineError error={rowError} /></span> : null}
                    trailing={
                      <Switch
                        label={`Send “${item.title}” automatically`}
                        on={item.switchedOn}
                        disabled={!item.switchedOn && (item.status !== "APPROVED" || needsOnline)}
                        busy={toggle.isPending && toggle.variables?.name === item.name}
                        onToggle={() => toggle.mutate({ name: item.name, on: !item.switchedOn })}
                      />
                    }
                    actions={
                      <>
                        {work.editButton(item)}
                        {item.edited ? (
                          <button type="button" className={actionClass} disabled={!item.editable} onClick={() => work.ask({ kind: "reset", item })}>
                            <RotateCcw size={14} />Reset To Original
                          </button>
                        ) : null}
                        {work.testButton(item, settingsData)}
                      </>
                    }
                  />
                );
              })}
            </RowList>
          </div>
        ))}
      </section>

      {work.dialogs}
    </>
  );
}

// ---------------------------------------------------------------------------
// Send To Parents
// ---------------------------------------------------------------------------

export function WhatsAppSendPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const work = useTemplateWorkspace(ready);
  const { queryClient, settings, query, note, setNote } = work;
  const [sending, setSending] = useState<WhatsAppTemplate | null>(null);
  const history = useQuery({ queryKey: [...KEY, "broadcasts"], queryFn: listWhatsAppBroadcasts, enabled: ready });

  if (!ready) return null;
  if (query.isLoading || settings.isLoading) return <PaymentsLoading label="Loading your templates..." variant="cards" />;
  if (query.error || !query.data || !settings.data) return <ErrorState message="Your templates could not be loaded. Refresh the page to try again." />;
  const settingsData = settings.data;
  const custom = query.data.custom ?? [];
  const keysReady = settingsData.keysReady;

  return (
    <>
      <Hero title="Send To Parents" subtitle="Your own messages, such as a holiday, a change of timing or an event. Write one, Meta approves it, then send it to everyone, a centre, a batch or chosen students. Only parents with consent get it.">
        <PaymentsMetric label="Templates" value={custom.length} icon={<FileText size={14} />} />
        <PaymentsMetric label="Approved" value={custom.filter((item) => item.status === "APPROVED").length} icon={<BadgeCheck size={14} />} tone="emerald" />
        <PaymentsMetric label="This Month" value={custom.reduce((sum, item) => sum + item.sentThisMonth, 0)} icon={<Send size={14} />} tone="cyan" />
      </Hero>

      <Panel
        icon={<PencilLine size={14} />}
        kicker="Your Templates"
        title="Messages You Send By Hand"
        description="Each new template goes to Meta for review as soon as it is made, and can be sent once approved."
        actions={<button type="button" className="math-button-primary" disabled={!keysReady} onClick={() => work.setEditing("new")}><Plus size={16} />New Template</button>}
      >
        <div className="grid gap-3">
          {!keysReady ? <Notice tone="amber">WhatsApp is not connected to Meta yet: see Meta Connection on the Settings tab.</Notice> : null}
          {note ? <Notice>{note}</Notice> : null}
          {custom.length ? (
            <RowList>
              {custom.map((item) => (
                <TemplateRow
                  key={item.name}
                  item={item}
                  open={work.open === item.name}
                  onToggleOpen={() => work.toggleOpen(item.name)}
                  trailing={
                    <button type="button" className="math-button-primary h-10 whitespace-nowrap px-4 text-sm" disabled={item.status !== "APPROVED"} onClick={() => setSending(item)}
                      title={item.status !== "APPROVED" ? "Can be sent once Meta approves it" : undefined}>
                      <Send size={15} />Send
                    </button>
                  }
                  actions={
                    <>
                      {work.editButton(item)}
                      {work.testButton(item, settingsData)}
                      <button type="button" className={`${actionClass} text-rose-700 dark:text-rose-300`} onClick={() => work.ask({ kind: "delete", item })}>
                        <Trash2 size={14} />Delete
                      </button>
                    </>
                  }
                />
              ))}
            </RowList>
          ) : (
            <EmptyNote>No messages of your own yet. New Template makes one: a holiday, a change of timing or an event. Once Meta approves it, send it to everyone, a centre, a batch or chosen students.</EmptyNote>
          )}
        </div>
      </Panel>

      {history.error ? <div className="mt-6"><InlineError error={history.error} /></div> : null}
      {history.data?.items.length ? (
      <Panel icon={<History size={14} />} kicker="History" title="Past Sends" description="Every message sent by hand: to whom, how many, and whether it went to the test phones or to parents. Each message's ticks are on the Message Log, under Sent By Hand.">
        {history.data?.items.length ? (
          <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-slate-50 text-xs font-black uppercase tracking-[0.08em] text-slate-500 dark:bg-slate-900 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3">Sent</th>
                  <th className="px-4 py-3">Message</th>
                  <th className="px-4 py-3">To</th>
                  <th className="px-4 py-3 text-right">Students</th>
                  <th className="px-4 py-3 text-right">Messages</th>
                  <th className="px-4 py-3">Went To</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {history.data.items.map((row) => (
                  <tr key={row.id} className="bg-white/80 dark:bg-slate-950/60">
                    <td className="px-4 py-3">
                      <p className="font-bold tabular-nums text-slate-800 dark:text-slate-100">{formatMathPathDateTime(row.createdAt)}</p>
                      {row.createdBy ? <p className="text-xs font-bold text-slate-400">{row.createdBy}</p> : null}
                    </td>
                    <td className="px-4 py-3 font-black text-slate-950 dark:text-white">{row.templateTitle}</td>
                    <td className="px-4 py-3 font-semibold text-slate-700 dark:text-slate-200">{row.audienceLabel}</td>
                    <td className="px-4 py-3 text-right font-bold tabular-nums text-slate-800 dark:text-slate-100">{row.students}</td>
                    <td className="px-4 py-3 text-right font-bold tabular-nums text-slate-800 dark:text-slate-100">{row.messages}</td>
                    <td className="px-4 py-3">
                      {row.testMode ? <Tag tone="slate">Test phones</Tag> : <Tag tone="sky">Parents</Tag>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </Panel>
      ) : null}

      <SendTemplateDialog
        item={sending}
        onClose={() => setSending(null)}
        onSent={(message) => {
          setSending(null);
          setNote(message);
          queryClient.invalidateQueries({ queryKey: [...KEY, "messages"] });
          queryClient.invalidateQueries({ queryKey: [...KEY, "broadcasts"] });
          queryClient.invalidateQueries({ queryKey: [...KEY, "templates"] });
        }}
      />
      {work.dialogs}
    </>
  );
}
