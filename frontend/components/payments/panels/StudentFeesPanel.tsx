"use client";

// Moved into a panel 2026-10-08 (Phase 4): shown as a tab of its Payments
// section; the page wrapper (menu, sub-tabs) is the section page.
// 2026-10-08 (Payments Phase 3): Student Fees -- one student's account: what
// is due and overdue, any held money, a statement with a running balance,
// their payments and invoices, and Record Payment.
// ?studentId=... opens a student; &pay=<invoiceId> also opens Record Payment
// with that invoice ticked.
import { DemoTag } from "@/components/common/DemoAccounts";
import { useSearchParams } from "next/navigation";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PaymentDetailDialog, PaymentStatusChip } from "@/components/payments/PaymentDetail";
import { PaymentForm } from "@/components/payments/PaymentForm";
import { RefundHeldDialog } from "@/components/payments/RefundHeldDialog";
import { PayLinkCard } from "@/components/payments/PayLinkCard";
import { WhatsAppStudentCard } from "@/components/payments/panels/WhatsAppPanels";
import { InlineError, PaymentsMetric, PaymentsLoading } from "@/components/payments/PaymentsUi";
import { ReplaceAddressKeepingTab } from "@/components/payments/PaymentsSection";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import {
  downloadInvoicePdf,
  downloadReceiptPdf,
  getStudentAccount,
  listInvoiceStudentOptions,
  saveBlob,
  type Invoice,
  type Payment,
} from "@/lib/api/payments";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  FilePlus2,
  HandCoins,
  Landmark,
  Loader2,
  PiggyBank,
  Search,
  Undo2,
  UserRound,
  Wallet,
  X,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

type Tab = "unpaid" | "statement" | "payments" | "invoices";

function FormatDate(isoDate: string | null | undefined): string {
  if (!isoDate) return "—";
  const [year, month, day] = isoDate.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day)).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

function InvoiceChip({ invoice }: { invoice: Invoice }) {
  const tone =
    invoice.status === "PAID"
      ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-200"
      : invoice.status === "CANCELLED"
        ? "bg-slate-100 text-slate-500 dark:bg-slate-900 dark:text-slate-400"
        : invoice.status === "PART_PAID"
          ? "bg-blue-100 text-blue-700 dark:bg-blue-950/40 dark:text-blue-200"
          : "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200";
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-black ${tone}`}>{invoice.statusLabel}</span>
      {invoice.isOverdue ? <span className="inline-flex whitespace-nowrap rounded-full bg-rose-100 px-2.5 py-1 text-xs font-black text-rose-700 dark:bg-rose-950/40 dark:text-rose-200">Overdue</span> : null}
    </span>
  );
}

export function StudentFeesPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const [studentId, setStudentId] = useState("");
  const [search, setSearch] = useState("");
  const [pickerOpen, setPickerOpen] = useState(false);
  const [tab, setTab] = useState<Tab>("unpaid");
  const [formOpen, setFormOpen] = useState(false);
  const [preselect, setPreselect] = useState<string[]>([]);
  const [editing, setEditing] = useState<Payment | null>(null);
  const [viewing, setViewing] = useState<string | null>(null);
  const [saved, setSaved] = useState<{ payment: Payment; wasEdit: boolean } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [refundOpen, setRefundOpen] = useState(false);
  const pendingPay = useRef<string | null>(null);

  // The address says which student to open and, with &pay=, to open Record
  // Payment straight away (an invoice id, or "new" for nothing ticked).
  // Watched, not just read once: the student side panel and ⌘K search link
  // here while this tab is already open.
  const searchParams = useSearchParams();
  const [payTick, setPayTick] = useState(0);
  const openStudent = useRef<string>("");
  useEffect(() => {
    const id = searchParams.get("studentId");
    if (id && id !== openStudent.current) {
      openStudent.current = id;
      setStudentId(id);
      // 2026-10-14: the open view (?view=) survives a refresh.
      const view = searchParams.get("view");
      setTab(view === "statement" || view === "payments" || view === "invoices" ? view : "unpaid");
      setSaved(null);
      setNotice(null);
    }
    const pay = searchParams.get("pay");
    if (pay) {
      pendingPay.current = pay;
      setPayTick((value) => value + 1);
    }
  }, [searchParams]);

  const optionsQuery = useQuery({ queryKey: ["admin", "payments", "invoice-students"], queryFn: listInvoiceStudentOptions, enabled: ready });
  const accountQuery = useQuery({ queryKey: ["admin", "payments", "account", studentId], queryFn: () => getStudentAccount(studentId), enabled: ready && Boolean(studentId) });
  const account = accountQuery.data;

  // Opened from an invoice's "Record Payment": open the form once loaded.
  useEffect(() => {
    if (account && pendingPay.current && account.student.studentId === studentId) {
      const invoiceId = pendingPay.current;
      pendingPay.current = null;
      // Take &pay= off the address, so the same link works again later.
      ReplaceAddressKeepingTab({ studentId: account.student.studentId });
      if (invoiceId === "new") {
        setPreselect(account.unpaidInvoices.length === 1 ? [account.unpaidInvoices[0].invoiceId] : []);
        setEditing(null);
        setFormOpen(true);
      } else if (account.unpaidInvoices.some((row) => row.invoiceId === invoiceId)) {
        setPreselect([invoiceId]);
        setEditing(null);
        setFormOpen(true);
      }
    }
  }, [account, payTick, studentId]);

  const matches = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return [];
    return (optionsQuery.data ?? [])
      .filter((row) => [row.studentName, row.studentCode, row.customId ?? ""].some((value) => value.toLowerCase().includes(needle)))
      .slice(0, 8);
  }, [optionsQuery.data, search]);

  const choose = (id: string) => {
    openStudent.current = id;
    setStudentId(id);
    setSearch("");
    setPickerOpen(false);
    setTab("unpaid");
    setSaved(null);
    setNotice(null);
    ReplaceAddressKeepingTab({ studentId: id });
  };

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "account", studentId] });
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "invoices"] });
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "receipts"] });
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "receipt"] });
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
    queryClient.invalidateQueries({ queryKey: ["admin", "payments", "settings"] });
  };

  const receiptPdf = useMutation({
    mutationFn: (payment: Payment) => downloadReceiptPdf(payment.paymentId),
    onSuccess: (blob, payment) => saveBlob(blob, `${payment.receiptNumber}.pdf`),
  });
  const invoicePdf = useMutation({
    mutationFn: (invoice: Invoice) => downloadInvoicePdf(invoice.invoiceId),
    onSuccess: (blob, invoice) => saveBlob(blob, `${invoice.invoiceNumber}.pdf`),
  });

  const openRecord = (invoiceIds: string[]) => {
    setPreselect(invoiceIds);
    setEditing(null);
    setSaved(null);
    setFormOpen(true);
  };

  if (!ready) return null;
  const totals = account?.totals;

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="relative z-10 flex flex-col gap-5">
          <div>
            <p className="math-block-header"><Wallet size={14} />Collections</p>
            <h1 className="math-title">Student Fees</h1>
            <p className="math-subtitle">One student&apos;s account: what is due, every invoice and payment, and Record Payment.</p>
          </div>
          {/* The results list sits in the flow (not floating): the hero clips overflow. */}
          <div className="max-w-2xl">
           <div className="relative">
            <Search size={18} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              className="math-input pl-11"
              value={search}
              onChange={(event) => { setSearch(event.target.value); setPickerOpen(true); }}
              onFocus={() => setPickerOpen(true)}
              onKeyDown={(event) => { if (event.key === "Enter" && matches[0]) choose(matches[0].studentId); if (event.key === "Escape") setPickerOpen(false); }}
              placeholder={account ? "Find another student by name or student ID" : "Find a student by name or student ID"}
              aria-label="Find A Student"
              role="combobox"
              aria-expanded={pickerOpen && matches.length > 0}
              aria-controls="student-fees-matches"
            />
           </div>
            {pickerOpen && matches.length ? (
              <ul id="student-fees-matches" role="listbox" className="mt-2 max-h-80 overflow-y-auto rounded-2xl border border-slate-200 bg-white p-1 shadow-lg dark:border-slate-800 dark:bg-slate-950">
                {matches.map((row) => (
                  <li key={row.studentId} role="option" aria-selected={false}>
                    <button type="button" className="flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-900" onClick={() => choose(row.studentId)}>
                      <span className="min-w-0">
                        <span className="block truncate font-black text-slate-900 dark:text-white">{row.studentName}{row.isActive ? "" : " (inactive)"}<DemoTag studentId={row.studentId} /></span>
                        <span className="block truncate text-xs font-semibold text-slate-500">{[row.studentCode, row.levelCode, row.centreName].filter(Boolean).join(" · ")}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
            {pickerOpen && search.trim() && !matches.length && optionsQuery.data ? (
              <p className="mt-2 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm font-semibold text-slate-500 dark:border-slate-800 dark:bg-slate-950">No student matches “{search.trim()}”.</p>
            ) : null}
          </div>
        </div>
      </section>

      {!studentId ? (
        <div className="mt-6"><EmptyState title="Choose A Student" description="Search above by name or student ID. You can also open a student from the Invoices list or the Students page." /></div>
      ) : accountQuery.isLoading ? (
        <div className="mt-6"><PaymentsLoading label="Loading the student's account..." variant="cards" /></div>
      ) : accountQuery.error || !account || !totals ? (
        <div className="mt-6"><ErrorState message="This student's account could not be loaded. Refresh the page or choose the student again." /></div>
      ) : (
        <>
          <section className="mt-6 math-card p-5 sm:p-6">
            <div className="flex flex-col gap-5 xl:flex-row xl:items-start xl:justify-between">
              <div className="flex min-w-0 items-start gap-3">
                <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-cyan-50 text-cyan-700 dark:bg-cyan-950/40 dark:text-cyan-200"><UserRound size={22} /></span>
                <div className="min-w-0">
                  <h2 className="text-2xl font-black text-slate-950 dark:text-white">{account.student.name}{account.student.isActive ? "" : " (inactive)"}</h2>
                  <p className="mt-0.5 text-sm font-semibold text-slate-600 dark:text-slate-300">
                    {[account.student.studentCode, account.student.levelCode, account.student.centreName ?? "No centre", account.student.parentName, account.student.mobile].filter(Boolean).join(" · ")}
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="math-button-primary whitespace-nowrap" onClick={() => openRecord(account.unpaidInvoices.length === 1 ? [account.unpaidInvoices[0].invoiceId] : [])}><HandCoins size={17} />Record Payment</button>
                {totals.duePaise > 0 ? (
                  <Link href={`/admin/payments/collections?tab=upi-bank&search=${encodeURIComponent(account.student.studentCode)}${account.unpaidInvoices.length === 1 ? `&tick=${encodeURIComponent(account.unpaidInvoices[0].invoiceId)}` : ""}`} className="math-button-secondary whitespace-nowrap"><Landmark size={17} />Paid By UPI / Bank</Link>
                ) : null}
                <Link href={`/admin/payments/invoices?tab=generate&studentId=${encodeURIComponent(account.student.studentId)}`} className="math-button-secondary whitespace-nowrap"><FilePlus2 size={17} />Create Invoice</Link>
                {totals.advancePaise > 0 ? (
                  <button type="button" className="math-button-secondary whitespace-nowrap" onClick={() => setRefundOpen(true)}><Undo2 size={17} />Give Back Held Money</button>
                ) : null}
              </div>
            </div>
            {totals.advancePaise > 0 ? (
              <p className="mt-5 rounded-2xl border border-violet-200 bg-violet-50 px-4 py-3 text-sm font-semibold text-violet-900 dark:border-violet-900/60 dark:bg-violet-950/30 dark:text-violet-100">
                <span className="font-black">{totals.advanceDisplay} is held for {account.student.name}</span>: money received that is on no invoice (an invoice paid and then cancelled, or a payment made twice).
                {totals.duePaise > 0 ? " Record Payment uses it first on the invoices you tick." : " It pays their next invoice it covers in full."} Or give it back.
              </p>
            ) : null}
            <div className={`mp-fees-tiles mt-5 grid gap-3 ${totals.advancePaise > 0 ? "" : "mp-fees-tiles--four"}`}>
              <PaymentsMetric label="Due" value={<span className="text-lg sm:text-xl">{totals.dueDisplay}</span>} icon={<Wallet size={14} />} tone={totals.duePaise ? "amber" : "emerald"} />
              <PaymentsMetric label="Overdue" value={<span className="text-lg sm:text-xl">{totals.overdueDisplay}</span>} icon={<AlertTriangle size={14} />} tone={totals.overduePaise ? "amber" : "slate"} />
              {totals.advancePaise > 0 ? <PaymentsMetric label="Held Money" value={<span className="text-lg sm:text-xl">{totals.advanceDisplay}</span>} icon={<PiggyBank size={14} />} tone="cyan" /> : null}
              <PaymentsMetric label="Received" value={<span className="text-lg sm:text-xl">{totals.receivedDisplay}</span>} icon={<HandCoins size={14} />} tone="emerald" />
              <PaymentsMetric label="Invoiced" value={<span className="text-lg sm:text-xl">{totals.invoicedDisplay}</span>} icon={<FilePlus2 size={14} />} />
            </div>

            <PayLinkCard studentId={account.student.studentId} studentName={account.student.name} />
            <WhatsAppStudentCard studentId={account.student.studentId} />

            {saved ? (
              <div role="status" className="mt-5 flex flex-col gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-bold text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200 sm:flex-row sm:items-center sm:justify-between">
                <span className="flex items-start gap-2">
                  <CheckCircle2 size={18} className="mt-0.5 shrink-0" />
                  {saved.wasEdit
                    ? `${saved.payment.receiptNumber} saved.`
                    : `${saved.payment.amountDisplay} received · receipt ${saved.payment.receiptNumber}${saved.payment.advancePaise ? ` · ${saved.payment.advanceDisplay} held` : ""}.`}
                </span>
                <span className="flex flex-wrap gap-2">
                  <button type="button" className="math-button-secondary h-10 whitespace-nowrap" disabled={receiptPdf.isPending} onClick={() => receiptPdf.mutate(saved.payment)}>
                    {receiptPdf.isPending ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}Download Receipt
                  </button>
                  <button type="button" className="math-focus-ring rounded-full p-2" onClick={() => setSaved(null)} aria-label="Dismiss"><X size={16} /></button>
                </span>
              </div>
            ) : null}
            {notice ? (
              <div role="status" className="mt-5 flex items-start justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-bold text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200">
                <span>{notice}</span>
                <button type="button" className="text-xs font-black underline" onClick={() => setNotice(null)}>Dismiss</button>
              </div>
            ) : null}
            {receiptPdf.error || invoicePdf.error ? <div className="mt-4"><InlineError error={receiptPdf.error || invoicePdf.error} /></div> : null}
          </section>

          <section className="mt-6 math-card p-5 sm:p-6">
            <div role="tablist" aria-label="Account Sections" className="flex flex-wrap gap-2">
              {([
                ["unpaid", `Unpaid (${account.unpaidInvoices.length})`],
                ["statement", "Statement"],
                ["payments", `Payments (${account.payments.length})`],
                ["invoices", `All invoices (${account.invoices.length})`],
              ] as [Tab, string][]).map(([key, label]) => (
                <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => { setTab(key); ReplaceAddressKeepingTab({ studentId, view: key === "unpaid" ? null : key }); }} className={`math-role-tab-button math-admin-tab-force rounded-2xl px-4 py-2 text-sm font-black transition ${tab === key ? "is-active math-admin-tab-force-selected" : ""}`}>
                  {label}
                </button>
              ))}
            </div>

            <div className="mt-5" role="tabpanel">
              {tab === "unpaid" ? (
                account.unpaidInvoices.length ? (
                  <ul className="grid gap-3">
                    {account.unpaidInvoices.map((invoice) => (
                      <li key={invoice.invoiceId} className="flex flex-col gap-3 rounded-3xl border border-slate-200 bg-white/70 p-4 dark:border-slate-800 dark:bg-slate-950/50 sm:flex-row sm:items-center sm:justify-between">
                        <div className="min-w-0">
                          <p className="font-black text-slate-900 dark:text-white">{invoice.feeName}{invoice.periodLabel ? ` · ${invoice.periodLabel}` : ""}</p>
                          <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">{invoice.invoiceNumber} · {FormatDate(invoice.invoiceDate)} · due by {FormatDate(invoice.dueDate)}</p>
                          <div className="mt-1.5"><InvoiceChip invoice={invoice} /></div>
                        </div>
                        <div className="flex flex-wrap items-center gap-3 sm:justify-end">
                          <div className="text-right">
                            <p className="text-lg font-black tabular-nums text-slate-950 dark:text-white">{invoice.balanceDisplay}</p>
                            {invoice.balancePaise !== invoice.amountPaise ? <p className="text-xs font-semibold text-slate-500">of {invoice.amountDisplay}</p> : null}
                          </div>
                          <button type="button" className="math-role-action-button h-9 px-3 text-xs" onClick={() => openRecord([invoice.invoiceId])}><HandCoins size={13} />Record Payment</button>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <EmptyState title="Nothing Due" description={totals.advancePaise ? `All paid. ${totals.advanceDisplay} is held as advance for the next invoices.` : "All of this student's invoices are paid."} />
                )
              ) : null}

              {tab === "statement" ? (
                account.statement.length ? (
                  <div className="overflow-x-auto">
                    <table className="ad-cards w-full min-w-[720px] text-left text-sm">
                      <thead>
                        <tr className="text-xs font-black uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">
                          <th className="px-2 py-2">Date</th>
                          <th className="px-2 py-2">Document</th>
                          <th className="px-2 py-2">Details</th>
                          <th className="px-2 py-2 text-right">Charged</th>
                          <th className="px-2 py-2 text-right">Paid</th>
                          <th className="px-2 py-2 text-right">Balance</th>
                        </tr>
                      </thead>
                      <tbody>
                        {account.statement.map((entry) => (
                          <tr key={`${entry.type}-${entry.id}`} className={`border-t border-slate-100 dark:border-slate-800 ${entry.cancelled ? "opacity-50" : ""}`}>
                            <td data-label="Date" className="whitespace-nowrap px-2 py-3 text-xs font-semibold text-slate-600 dark:text-slate-300">{FormatDate(entry.date)}</td>
                            <td className="ad-card-title whitespace-nowrap px-2 py-3 font-black tabular-nums text-slate-900 dark:text-white">
                              {entry.number}
                              <span className="block text-xs font-semibold text-slate-500">{entry.type === "INVOICE" ? "Invoice" : entry.type === "REFUND" ? "Held money given back" : "Payment"}{entry.cancelled ? " · cancelled" : ""}</span>
                            </td>
                            <td data-label="Details" className="max-w-[280px] px-2 py-3 text-sm font-semibold text-slate-700 dark:text-slate-200">{entry.description}</td>
                            <td data-label="Charged" className="whitespace-nowrap px-2 py-3 text-right font-bold tabular-nums">{entry.cancelled ? <span className="line-through">{entry.type === "INVOICE" ? entry.amountDisplay : ""}</span> : entry.chargeDisplay ?? ""}</td>
                            <td data-label="Paid" className="whitespace-nowrap px-2 py-3 text-right font-bold tabular-nums text-emerald-700 dark:text-emerald-300">{entry.cancelled ? <span className="line-through">{entry.type === "PAYMENT" ? entry.amountDisplay : ""}</span> : entry.creditDisplay ?? ""}</td>
                            <td data-label="Balance" className={`whitespace-nowrap px-2 py-3 text-right font-black tabular-nums ${entry.balancePaise < 0 ? "text-violet-700 dark:text-violet-300" : "text-slate-950 dark:text-white"}`}>{entry.balanceDisplay}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <p className="mt-3 text-xs font-semibold text-slate-500">Newest first. Balance is what the student owes after each entry; “held” means money received that is on no invoice. Discounts count as paid.</p>
                  </div>
                ) : (
                  <EmptyState title="No Activity Yet" description="Invoices and payments for this student will appear here." />
                )
              ) : null}

              {tab === "payments" ? (
                account.payments.length ? (
                  <ul className="grid gap-3">
                    {account.payments.map((payment) => (
                      <li key={payment.paymentId} className={`flex flex-col gap-3 rounded-3xl border border-slate-200 bg-white/70 p-4 dark:border-slate-800 dark:bg-slate-950/50 sm:flex-row sm:items-center sm:justify-between ${payment.status === "CANCELLED" ? "opacity-70" : ""}`}>
                        <div className="min-w-0">
                          <p className="font-black text-slate-900 dark:text-white">{payment.receiptNumber} · {FormatDate(payment.paymentDate)}</p>
                          <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">{payment.methodSummary}{payment.invoiceNumbers.length ? ` · ${payment.invoiceNumbers.join(", ")}` : ""}</p>
                          <div className="mt-1.5"><PaymentStatusChip payment={payment} /></div>
                        </div>
                        <div className="flex flex-wrap items-center gap-3 sm:justify-end">
                          <div className="text-right">
                            <p className="text-lg font-black tabular-nums text-slate-950 dark:text-white">{payment.amountDisplay}</p>
                            {payment.advancePaise ? <p className="text-xs font-semibold text-violet-700 dark:text-violet-300">{payment.advanceDisplay} advance left</p> : null}
                          </div>
                          <button type="button" className="math-role-action-button h-9 px-3 text-xs" disabled={receiptPdf.isPending && receiptPdf.variables?.paymentId === payment.paymentId} onClick={() => receiptPdf.mutate(payment)}><Download size={13} />Receipt</button>
                          <button type="button" className="math-role-action-button h-9 px-3 text-xs" onClick={() => setViewing(payment.paymentId)}><Eye size={13} />View</button>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <EmptyState title="No Payments Yet" description="Use Record Payment when this student pays." />
                )
              ) : null}

              {tab === "invoices" ? (
                account.invoices.length ? (
                  <ul className="grid gap-3">
                    {account.invoices.map((invoice) => (
                      <li key={invoice.invoiceId} className={`flex flex-col gap-3 rounded-3xl border border-slate-200 bg-white/70 p-4 dark:border-slate-800 dark:bg-slate-950/50 sm:flex-row sm:items-center sm:justify-between ${invoice.status === "CANCELLED" ? "opacity-70" : ""}`}>
                        <div className="min-w-0">
                          <p className="font-black text-slate-900 dark:text-white">{invoice.feeName}{invoice.periodLabel ? ` · ${invoice.periodLabel}` : ""}</p>
                          <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">{invoice.invoiceNumber} · {FormatDate(invoice.invoiceDate)}{invoice.discountPaise ? ` · discount ${invoice.discountDisplay}` : ""}</p>
                          <div className="mt-1.5"><InvoiceChip invoice={invoice} /></div>
                        </div>
                        <div className="flex flex-wrap items-center gap-3 sm:justify-end">
                          <div className="text-right">
                            <p className="text-lg font-black tabular-nums text-slate-950 dark:text-white">{invoice.amountDisplay}</p>
                            {invoice.status !== "CANCELLED" ? <p className="text-xs font-semibold text-slate-500">paid {invoice.paidDisplay} · due {invoice.balanceDisplay}</p> : null}
                          </div>
                          <button type="button" className="math-role-action-button h-9 px-3 text-xs" disabled={invoicePdf.isPending && invoicePdf.variables?.invoiceId === invoice.invoiceId} onClick={() => invoicePdf.mutate(invoice)}><Download size={13} />PDF</button>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <EmptyState title="No Invoices Yet" description="Use Create Invoice to invoice this student." />
                )
              ) : null}
            </div>
          </section>

          <PaymentForm
            open={formOpen}
            onClose={() => setFormOpen(false)}
            account={account}
            editing={editing}
            preselectInvoiceIds={preselect}
            onSaved={(payment, wasEdit) => {
              setFormOpen(false);
              setEditing(null);
              setViewing(null);
              setSaved({ payment, wasEdit });
              setNotice(null);
              refresh();
            }}
            onHeldUsed={(result) => {
              setFormOpen(false);
              setSaved(null);
              setNotice(`${result.appliedDisplay} of held money paid ${result.invoiceNumbers.join(", ")} in full.${result.heldLeftPaise ? ` ${result.heldLeftDisplay} is still held.` : ""}`);
              refresh();
            }}
          />
          <RefundHeldDialog
            open={refundOpen}
            onClose={() => setRefundOpen(false)}
            studentId={account.student.studentId}
            studentName={account.student.name}
            heldPaise={totals.advancePaise}
            onDone={(text) => {
              setRefundOpen(false);
              setSaved(null);
              setNotice(text);
              refresh();
            }}
          />
        </>
      )}

      <PaymentDetailDialog
        paymentId={viewing}
        onClose={() => setViewing(null)}
        onEdit={(payment) => {
          setViewing(null);
          setEditing(payment);
          setFormOpen(true);
        }}
        onChanged={(message) => {
          setNotice(message);
          setSaved(null);
          refresh();
        }}
      />
    </>
  );
}
