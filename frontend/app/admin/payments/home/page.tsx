"use client";

// 2026-10-09 (Payments revamp R1): Payments Home, the office's daily desk.
// Today's money, what is due, what needs someone to look, quick actions and
// the latest payments. Student names open the side panel; ⌘K searches.
// R6: this month's collection rate, unusual activity to review, and the
// latest activity (who did what).

import { DemoTag } from "@/components/common/DemoAccounts";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  BellRing,
  CalendarCheck,
  CheckCircle2,
  CreditCard,
  FilePlus2,
  GraduationCap,
  HandCoins,
  History,
  Link2,
  PackageOpen,
  PhoneCall,
  ReceiptText,
  ShieldAlert,
  TrendingUp,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { Suspense, useState, type CSSProperties, type ReactNode } from "react";

import { AppShell } from "@/components/common/AppShell";
import { ErrorState } from "@/components/common/ErrorState";
import { PaymentsLoading } from "@/components/payments/PaymentsUi";
import { ActivityRow } from "@/components/payments/Activity";
import { PaymentStatusChip } from "@/components/payments/PaymentDetail";
import { HeroSearch } from "@/components/payments/CommandPalette";
import { PaymentsChrome } from "@/components/payments/PaymentsSection";
import { useQuickPay } from "@/components/payments/QuickPay";
import { OnlineStatusChip } from "@/components/payments/panels/OnlinePaymentsPanel";
import { StudentLink } from "@/components/payments/StudentPanel";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { applyAdvanceForAll, getPaymentsHome, type PaymentsHome } from "@/lib/api/payments";
import { apiErrorMessage } from "@/lib/api";
import { usePaymentsToast } from "@/components/payments/PaymentsToast";
import { FormatDate } from "@/lib/paymentsDates";

function Greeting(): string {
  const hour = Number(new Intl.DateTimeFormat("en-IN", { hour: "numeric", hour12: false, timeZone: "Asia/Kolkata" }).format(new Date()));
  return hour < 12 ? "Good Morning" : hour < 17 ? "Good Afternoon" : "Good Evening";
}

function LongDate(iso: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day)).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

function Stat({ label, value, sub, icon, tone, href }: { label: string; value: string; sub: ReactNode; icon: ReactNode; tone: "emerald" | "cyan" | "amber" | "rose"; href: string }) {
  const toneClass = {
    emerald: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300",
    cyan: "bg-cyan-50 text-cyan-700 dark:bg-cyan-950/40 dark:text-cyan-300",
    amber: "bg-amber-50 text-amber-700 dark:bg-amber-950/40 dark:text-amber-300",
    rose: "bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300",
  }[tone];
  return (
    <Link href={href} className="group flex h-full min-w-0 flex-col gap-2 rounded-3xl border border-slate-200 bg-white/90 p-4 shadow-sm sm:gap-3 sm:p-5 transition hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-md dark:border-slate-800 dark:bg-slate-950/70 dark:hover:border-slate-700">
      <div className="flex items-start justify-between gap-2">
        <span className="min-w-0 text-sm font-black leading-tight text-slate-600 dark:text-slate-300">{label}</span>
        <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl ${toneClass}`}>{icon}</span>
      </div>
      <p className="truncate text-xl font-black leading-none tabular-nums text-slate-950 dark:text-white sm:text-[1.7rem]">{value}</p>
      <div className="min-h-[1.25rem] text-xs font-bold text-slate-500 dark:text-slate-400">{sub}</div>
    </Link>
  );
}

function Card({ title, action, children, icon }: { title: string; action?: ReactNode; children: ReactNode; icon: ReactNode }) {
  return (
    <section className="math-card flex h-full min-w-0 flex-col p-5 sm:p-6">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-lg font-black text-slate-950 dark:text-white">{icon}{title}</h2>
        {action}
      </div>
      <div className="min-w-0 flex-1">{children}</div>
    </section>
  );
}

// 2026-12-03: money held for students (an invoice paid and then cancelled, a
// parent paying twice). Where it can pay a whole unpaid invoice, one confirmed
// press uses it; otherwise each student is opened to use it at Record Payment
// or give it back.
function HeldItem({ held }: { held: NonNullable<PaymentsHome["attention"]["advance"]> }) {
  const queryClient = useQueryClient();
  const toast = usePaymentsToast();
  const [confirming, setConfirming] = useState(false);
  const apply = useMutation({
    mutationFn: applyAdvanceForAll,
    onSuccess: (result) => {
      setConfirming(false);
      queryClient.invalidateQueries({ queryKey: ["admin", "payments"] });
      toast?.({ text: `${result.appliedDisplay} of held money paid dues in full for ${result.students} student${result.students === 1 ? "" : "s"}.` });
    },
  });
  return (
    <li className="rounded-2xl border border-violet-200 bg-violet-50/80 px-4 py-3 text-sm font-bold text-violet-900 dark:border-violet-900/60 dark:bg-violet-950/30 dark:text-violet-100">
      <div className="flex flex-wrap items-center gap-3">
        <Wallet size={16} className="shrink-0" />
        <span className="min-w-0 flex-1">
          {held.held.display} held for {held.students} student{held.students === 1 ? "" : "s"}: money received that is on no invoice. Use it on their dues, or give it back.
        </span>
        {held.usable.paise ? (
          !confirming ? (
            <button type="button" className="math-button-secondary !min-h-0 !px-3 !py-1.5 text-xs" onClick={() => setConfirming(true)}>Pay Dues With {held.usable.display}</button>
          ) : (
            <span className="flex items-center gap-2">
              <button type="button" className="math-button-primary !min-h-0 !px-3 !py-1.5 text-xs" disabled={apply.isPending} onClick={() => apply.mutate()}>{apply.isPending ? "Paying…" : `Pay ${held.usable.display}`}</button>
              <button type="button" className="math-button-secondary !min-h-0 !px-3 !py-1.5 text-xs" disabled={apply.isPending} onClick={() => setConfirming(false)}>Cancel</button>
            </span>
          )
        ) : null}
      </div>
      <ul className="mt-2 flex flex-wrap gap-2">
        {held.rows.slice(0, 8).map((row) => (
          <li key={row.studentId}>
            <Link href={`/admin/payments/collections?tab=student-fees&studentId=${encodeURIComponent(row.studentId)}`} className="inline-flex items-center gap-1.5 rounded-full bg-white/80 px-2.5 py-1 text-xs font-black text-violet-900 hover:underline dark:bg-violet-950/60 dark:text-violet-100">
              {row.studentName || row.studentCode} · {row.held.display}
            </Link>
          </li>
        ))}
        {held.rows.length > 8 ? <li className="self-center text-xs font-bold">and {held.rows.length - 8} more</li> : null}
      </ul>
      {apply.error ? <p className="mt-2 text-xs font-bold text-rose-700 dark:text-rose-300">{apiErrorMessage(apply.error)}</p> : null}
    </li>
  );
}

// 2026-12-09: today's fee reminders wait until 5 pm, so the office can record
// the day's UPI, bank and cash payments, or take off a family it knows has paid.
function RemindersItem({ item }: { item: NonNullable<PaymentsHome["attention"]["reminders"]> }) {
  const at = new Date(item.goesAt).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" });
  return (
    <li className="rounded-2xl border border-sky-200 bg-sky-50/80 px-4 py-3 text-sm font-bold text-sky-950 dark:border-sky-900/60 dark:bg-sky-950/30 dark:text-sky-100">
      <div className="flex flex-wrap items-center gap-3">
        <BellRing size={16} className="shrink-0" />
        <span className="min-w-0 flex-1">
          {item.title} goes at {at} to {item.families} {item.families === 1 ? "family" : "families"} ({item.amountDisplay} owed). Record today&apos;s UPI, bank and cash payments before then, or take off a family you know has paid.
        </span>
        <Link href="/admin/payments/whatsapp?tab=messages&view=REMINDERS&status=QUEUED" className="math-button-secondary !min-h-0 !px-3 !py-1.5 text-xs">See The List</Link>
      </div>
    </li>
  );
}

// 2026-12-03: the payments check (run by itself every few minutes) found
// something the rules say cannot happen.
function CheckItem({ item }: { item: PaymentsHome["attention"]["checks"][number] }) {
  return (
    <li className="rounded-2xl border border-rose-200 bg-rose-50/80 px-4 py-3 text-sm font-bold text-rose-900 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-100">
      <div className="flex items-center gap-3"><ShieldAlert size={16} className="shrink-0" /><span className="min-w-0 flex-1">Payments check: {item.text}.</span></div>
      <p className="mt-1 pl-7 text-xs font-semibold">{item.examples.join(" · ")}{item.count > item.examples.length ? ` · and ${item.count - item.examples.length} more` : ""}</p>
    </li>
  );
}

function HomeBody({ data }: { data: PaymentsHome }) {
  const quickPay = useQuickPay();
  const billing = data.billing;
  const billingItems: { key: string; text: string }[] = [];
  if (!billing.feesReady) billingItems.push({ key: "fees", text: "Choose the monthly fee for India and International students before the next billing month." });
  if (billing.waiting) billingItems.push({ key: "waiting", text: `${billing.periodLabel}: ${billing.waiting} fee draft${billing.waiting === 1 ? "" : "s"} waiting to be released.` });
  // 2026-12-03: students held back from the month's draft (unpaid or missing earlier months).
  if (billing.held) billingItems.push({ key: "held", text: `${billing.periodLabel}: ${billing.held} student${billing.held === 1 ? "" : "s"} held back (fees unpaid or not billed last month). Check and bill or skip.` });
  if (billing.notBilled) billingItems.push({ key: "not-billed", text: `${billing.periodLabel} not billed for ${billing.notBilled} active student${billing.notBilled === 1 ? "" : "s"}.` });
  const follow = data.followUps;
  const followItems: { key: string; text: string; view: string }[] = [];
  if (follow.promisedToday) followItems.push({ key: "today", view: "today", text: `${follow.promisedToday} promised payment${follow.promisedToday === 1 ? "" : "s"} due today (${follow.promisedTodayAmount.display}).` });
  if (follow.promiseMissed) followItems.push({ key: "missed", view: "missed", text: `${follow.promiseMissed} promise${follow.promiseMissed === 1 ? "" : "s"} to pay missed.` });
  const unusualOpen = data.insights.unusualOpen;
  const attentionCount = (unusualOpen ? 1 : 0) + followItems.length + data.attention.online.length + data.attention.setup.length + (data.attention.failedToday ? 1 : 0) + billingItems.length + (data.attention.advance ? 1 : 0) + (data.attention.checks ?? []).length + (data.attention.reminders ? 1 : 0) + (data.attention.internalBills ? 1 : 0);
  const monthUp = data.lastMonthToDateCollected.paise > 0 ? Math.round(((data.thisMonthCollected.paise - data.lastMonthToDateCollected.paise) / data.lastMonthToDateCollected.paise) * 100) : null;

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="relative z-10 flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="min-w-0">
            <p className="math-block-header"><Wallet size={14} />Payments</p>
            <h1 className="math-title">{Greeting()}</h1>
            <p className="math-subtitle">{LongDate(data.today)}. {data.todayPaymentCount ? `${data.todayPaymentCount} payment${data.todayPaymentCount === 1 ? "" : "s"} so far today${data.todayInternalBills ? `, including ${data.todayInternalBills.display} for internal use` : ""}.` : "No payments yet today."}</p>
            <HeroSearch />
          </div>
          <div className="flex flex-wrap gap-2 lg:justify-end">
            {quickPay ? (
              <button type="button" onClick={() => quickPay.open()} className="math-button-primary whitespace-nowrap"><HandCoins size={17} />Record Payment</button>
            ) : (
              <Link href="/admin/payments/collections?tab=student-fees" className="math-button-primary whitespace-nowrap"><HandCoins size={17} />Record Payment</Link>
            )}
            {/* 2026-11-27 (billing Release 2). */}
            <Link href="/admin/payments/invoices?tab=admission" className="math-button-secondary whitespace-nowrap"><GraduationCap size={17} />New Admission</Link>
            <Link href="/admin/payments/invoices?tab=new" className="math-button-secondary whitespace-nowrap"><FilePlus2 size={17} />New Invoice</Link>
            <Link href="/admin/payments/invoices?tab=monthly" className="math-button-secondary whitespace-nowrap"><FilePlus2 size={17} />{billing.waiting ? `Bill ${billing.periodLabel.split(" ")[0]} (${billing.waiting})` : "Monthly Billing"}</Link>
          </div>
        </div>
      </section>

      <div className="mt-6 grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat
          label="Received Today"
          value={data.todayCollected.display}
          icon={<HandCoins size={17} />}
          tone="emerald"
          href="/admin/payments/reports?tab=collections"
          sub={data.todayByMethod.length ? data.todayByMethod.map((row) => `${row.methodLabel} ${row.display}`).join(" · ") : "Nothing yet"}
        />
        <Stat
          label={`Received In ${data.thisMonthLabel}`}
          value={data.thisMonthCollected.display}
          icon={<TrendingUp size={17} />}
          tone="cyan"
          href="/admin/payments/reports?tab=overview"
          sub={<>{data.lastMonthToDateLabel}: {data.lastMonthToDateCollected.display}{monthUp !== null ? <span className={monthUp >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-slate-500"}> ({monthUp >= 0 ? "+" : ""}{monthUp}% vs the same days)</span> : null}{data.insights.rate !== null ? <span className="block text-cyan-700 dark:text-cyan-300">{data.insights.rate}% of this month&apos;s billing paid</span> : null}</>}
        />
        <Stat
          label="Due"
          value={data.due.display}
          icon={<Wallet size={17} />}
          tone="amber"
          href="/admin/payments/reports?tab=dues"
          sub={<>{data.studentsWithDues} student{data.studentsWithDues === 1 ? "" : "s"} · {data.unpaidInvoices} invoice{data.unpaidInvoices === 1 ? "" : "s"}{data.advanceHeld.paise ? <span className="block text-violet-700 dark:text-violet-300">{data.advanceHeld.display} held</span> : null}</>}
        />
        <Stat
          label="Overdue"
          value={data.overdue.display}
          icon={<AlertTriangle size={17} />}
          tone="rose"
          href="/admin/payments/reports?tab=dues"
          sub={data.studentsOverdue ? `${data.studentsOverdue} student${data.studentsOverdue === 1 ? "" : "s"} past the due date` : "Nobody is overdue"}
        />
      </div>

      {/* Two equal columns, rows line up: attention | overdue, then latest | online. */}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <Card
            title="Needs Attention"
            icon={attentionCount ? <AlertTriangle size={18} className="text-amber-600" /> : <CheckCircle2 size={18} className="text-emerald-600" />}
          >
            {attentionCount === 0 ? (
              <p className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-bold text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200">All clear: nothing unusual to review, no promises due or missed, billing is up to date, no online payments are waiting, and nothing needs setting up.</p>
            ) : (
              <ul className="grid gap-2">
                {unusualOpen ? (
                  <li>
                    <Link href="/admin/payments/reports?tab=insights#unusual" className="flex items-center gap-3 rounded-2xl border border-violet-200 bg-violet-50/80 px-4 py-3 text-sm font-bold text-violet-900 transition hover:border-violet-300 dark:border-violet-900/60 dark:bg-violet-950/30 dark:text-violet-100">
                      <ShieldAlert size={16} className="shrink-0" /><span className="min-w-0 flex-1">{unusualOpen} unusual item{unusualOpen === 1 ? "" : "s"} to review (large discounts, cancellations or backdated payments in the last {data.insights.unusualDays} days).</span><ArrowRight size={15} className="shrink-0" />
                    </Link>
                  </li>
                ) : null}
                {followItems.map((item) => (
                  <li key={item.key}>
                    <Link href={`/admin/payments/collections?tab=follow-ups&view=${item.view}`} className="flex items-center gap-3 rounded-2xl border border-violet-200 bg-violet-50/80 px-4 py-3 text-sm font-bold text-violet-900 transition hover:border-violet-300 dark:border-violet-900/60 dark:bg-violet-950/30 dark:text-violet-100">
                      <PhoneCall size={16} className="shrink-0" /><span className="min-w-0 flex-1">{item.text}</span><ArrowRight size={15} className="shrink-0" />
                    </Link>
                  </li>
                ))}
                {billingItems.map((item) => (
                  <li key={item.key}>
                    <Link href={item.key === "fees" ? "/admin/payments/settings?tab=billing" : "/admin/payments/invoices?tab=monthly"} className="flex items-center gap-3 rounded-2xl border border-cyan-200 bg-cyan-50/80 px-4 py-3 text-sm font-bold text-cyan-900 transition hover:border-cyan-300 dark:border-cyan-900/60 dark:bg-cyan-950/30 dark:text-cyan-100">
                      <FilePlus2 size={16} className="shrink-0" /><span className="min-w-0 flex-1">{item.text}</span><ArrowRight size={15} className="shrink-0" />
                    </Link>
                  </li>
                ))}
                {data.attention.reminders ? <RemindersItem item={data.attention.reminders} /> : null}
                {(data.attention.checks ?? []).map((item) => <CheckItem key={item.key} item={item} />)}
                {data.attention.advance ? <HeldItem held={data.attention.advance} /> : null}
                {data.attention.internalBills ? (
                  <li>
                    <Link href="/admin/payments/inventory?tab=internal&status=TO_COLLECT" className="flex items-center gap-3 rounded-2xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-sm font-bold text-amber-900 transition hover:border-amber-300 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-100">
                      <PackageOpen size={16} className="shrink-0" /><span className="min-w-0 flex-1">{data.attention.internalBills.count} internal use bill{data.attention.internalBills.count === 1 ? "" : "s"} to collect ({data.attention.internalBills.display}).</span><ArrowRight size={15} className="shrink-0" />
                    </Link>
                  </li>
                ) : null}
                {data.attention.setup.map((item) => (
                  <li key={item.key}>
                    <Link href={item.href} className="flex items-center gap-3 rounded-2xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-sm font-bold text-amber-900 transition hover:border-amber-300 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-100">
                      <AlertTriangle size={16} className="shrink-0" /><span className="min-w-0 flex-1">{item.text}</span><ArrowRight size={15} className="shrink-0" />
                    </Link>
                  </li>
                ))}
                {data.attention.online.map((order) => (
                  <li key={order.orderRef}>
                    <Link href={`/admin/payments/collections?tab=online&order=${encodeURIComponent(order.orderRef)}`} className="flex items-center gap-3 rounded-2xl border border-rose-200 bg-rose-50/70 px-4 py-3 text-sm transition hover:border-rose-300 dark:border-rose-900/60 dark:bg-rose-950/25">
                      <CreditCard size={16} className="shrink-0 text-rose-600 dark:text-rose-300" />
                      <span className="min-w-0 flex-1">
                        <span className="block font-black text-slate-900 dark:text-white">{order.studentName} · {order.amountDisplay} online</span>
                        <span className="block truncate text-xs font-semibold text-slate-600 dark:text-slate-300">{order.status === "ATTENTION" ? order.lastError ?? "Money received, not recorded yet" : "Razorpay has the payment; still confirming"}</span>
                      </span>
                      <OnlineStatusChip status={order.status} label={order.statusLabel} />
                    </Link>
                  </li>
                ))}
                {data.attention.failedToday ? (
                  <li>
                    <Link href="/admin/payments/collections?tab=online" className="flex items-center gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm font-bold text-slate-700 transition hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-200">
                      <CreditCard size={16} className="shrink-0 text-slate-400" /><span className="min-w-0 flex-1">{data.attention.failedToday} online payment{data.attention.failedToday === 1 ? "" : "s"} failed today (nothing was recorded)</span><ArrowRight size={15} className="shrink-0" />
                    </Link>
                  </li>
                ) : null}
              </ul>
            )}
          </Card>

          <Card title="Biggest Overdue" icon={<Wallet size={18} className="text-rose-600 dark:text-rose-400" />} action={<Link href="/admin/payments/reports?tab=dues" className="inline-flex items-center gap-1 text-sm font-black text-cyan-700 hover:underline dark:text-cyan-300">All Dues<ArrowRight size={14} /></Link>}>
            {data.attention.overdueStudents.length ? (
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.attention.overdueStudents.map((row) => (
                  <li key={row.studentId} className="flex items-center gap-3 py-2.5">
                    <span className="min-w-0 flex-1">
                      <StudentLink studentId={row.studentId} className="block truncate font-black text-slate-900 hover:underline dark:text-white">{row.studentName}<DemoTag studentId={row.studentId} /></StudentLink>
                      <span className="block truncate text-xs font-semibold text-slate-500 dark:text-slate-400">{[row.studentCode, row.mobile, `${row.maxDaysOverdue} day${row.maxDaysOverdue === 1 ? "" : "s"} overdue`].filter(Boolean).join(" · ")}</span>
                    </span>
                    <span className="shrink-0 text-right">
                      <span className="block font-black tabular-nums text-rose-700 dark:text-rose-300">{row.overdue.display}</span>
                      {row.due.paise !== row.overdue.paise ? <span className="block text-xs font-semibold tabular-nums text-slate-500">{row.due.display} due</span> : null}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="grid h-full min-h-[96px] place-items-center rounded-2xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm font-semibold text-slate-500 dark:border-slate-800 dark:text-slate-400">Nobody is past their due date.</p>
            )}
          </Card>

          <Card title="Latest Payments" icon={<ReceiptText size={18} className="text-emerald-600 dark:text-emerald-400" />} action={<Link href="/admin/payments/collections?tab=payments" className="inline-flex items-center gap-1 text-sm font-black text-cyan-700 hover:underline dark:text-cyan-300">All Payments<ArrowRight size={14} /></Link>}>
            {data.recentPayments.length ? (
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.recentPayments.map((payment) => (
                  <li key={payment.paymentId} className="flex items-center gap-3 py-2.5">
                    <span className="min-w-0 flex-1">
                      <StudentLink studentId={payment.studentId} className="block truncate font-black text-slate-900 hover:underline dark:text-white">{payment.studentName}<DemoTag studentId={payment.studentId} /></StudentLink>
                      <span className="block truncate text-xs font-semibold text-slate-500 dark:text-slate-400">{payment.receiptNumber} · {FormatDate(payment.paymentDate)} · {payment.methodSummary}</span>
                    </span>
                    <span className="shrink-0 text-right">
                      <span className="block font-black tabular-nums text-slate-950 dark:text-white">{payment.amountDisplay}</span>
                      {payment.status === "CANCELLED" ? <PaymentStatusChip payment={payment} /> : null}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="grid h-full min-h-[96px] place-items-center rounded-2xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm font-semibold text-slate-500 dark:border-slate-800 dark:text-slate-400">No payments yet. Record one from Student Fees.</p>
            )}
          </Card>

          <Card
            title="Online Payments"
            icon={<CreditCard size={18} className="text-cyan-600 dark:text-cyan-400" />}
            action={<Link href="/admin/payments/collections?tab=online" className="inline-flex items-center gap-1 text-sm font-black text-cyan-700 hover:underline dark:text-cyan-300">Log<ArrowRight size={14} /></Link>}
          >
            <p className="mb-3 flex items-center gap-2 text-xs font-bold text-slate-500 dark:text-slate-400">
              <span className={`h-2 w-2 rounded-full ${data.online.live ? "bg-emerald-500" : "bg-slate-300 dark:bg-slate-600"}`} aria-hidden />
              {data.online.live ? `Taking payments online${data.online.keyMode === "TEST" ? " (Razorpay test mode)" : ""}` : data.online.enabled ? "Switched on but not working" : "Online payments are off"}
              <Link href="/admin/payments/settings?tab=online" className="ml-auto inline-flex shrink-0 items-center gap-1 whitespace-nowrap text-cyan-700 hover:underline dark:text-cyan-300"><Link2 size={12} />Settings</Link>
            </p>
            {data.online.recent.length ? (
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.online.recent.map((order) => (
                  <li key={order.orderRef}>
                    <Link href={`/admin/payments/collections?tab=online&order=${encodeURIComponent(order.orderRef)}`} className="flex items-center gap-3 py-2.5">
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-black text-slate-900 dark:text-white">{order.studentName}</span>
                        <span className="block truncate text-xs font-semibold text-slate-500 dark:text-slate-400">{order.sourceLabel}{order.receiptNumber ? ` · ${order.receiptNumber}` : ""}</span>
                      </span>
                      <span className="shrink-0 font-black tabular-nums text-slate-950 dark:text-white">{order.amountDisplay}</span>
                      <OnlineStatusChip status={order.status} label={order.statusLabel} />
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="grid h-full min-h-[96px] place-items-center rounded-2xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm font-semibold text-slate-500 dark:border-slate-800 dark:text-slate-400">No online payments yet.</p>
            )}
          </Card>

      </div>

      {/* Revamp R6: who did what, latest first. One full-width card. */}
      <div className="mt-6">
        <Card
          title="Recent Activity"
          icon={<History size={18} className="text-indigo-600 dark:text-indigo-400" />}
          action={<Link href="/admin/payments/reports?tab=activity" className="inline-flex items-center gap-1 text-sm font-black text-cyan-700 hover:underline dark:text-cyan-300">All Activity<ArrowRight size={14} /></Link>}
        >
          {data.activity.length ? (
            // Newest first, down the left column then the right.
            <ul className="grid grid-cols-[minmax(0,1fr)] gap-x-8 xl:grid-flow-col xl:grid-cols-2 xl:[grid-template-rows:repeat(var(--rows),auto)]" style={{ "--rows": Math.ceil(data.activity.length / 2) } as CSSProperties}>
              {data.activity.map((item) => <li key={item.id} className="border-b border-slate-100 dark:border-slate-800"><ActivityRow item={item} withDay /></li>)}
            </ul>
          ) : (
            <p className="grid min-h-[96px] place-items-center rounded-2xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm font-semibold text-slate-500 dark:border-slate-800 dark:text-slate-400">Nothing has happened in Payments yet.</p>
          )}
        </Card>
      </div>
    </>
  );
}

function HomeInner() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const query = useQuery({ queryKey: ["admin", "payments", "home"], queryFn: getPaymentsHome, enabled: ready, refetchInterval: 60_000 });
  if (!ready) return null;
  return (
    <PaymentsChrome>
      {query.isLoading ? <PaymentsLoading label="Loading payments…" variant="page" /> : query.error || !query.data ? <ErrorState message="Payments Home could not be loaded. Refresh the page to try again." /> : <HomeBody data={query.data} />}
    </PaymentsChrome>
  );
}

export default function PaymentsHomePage() {
  return (
    <AppShell title="Payments">
      <Suspense fallback={<PaymentsLoading label="Loading payments…" variant="page" />}>
        <HomeInner />
      </Suspense>
    </AppShell>
  );
}
