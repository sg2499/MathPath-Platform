"use client";

// 2026-12-02: Collections > UPI And Bank Payments.
//
// Parents who pay with the UPI QR or the bank details on an invoice (not
// Razorpay) show up in the PhonePe Business app or the bank statement, with
// the invoice number or student code in the note. Here the office finds those
// invoices, ticks them, adds the UPI or bank reference and records them all in
// one go. Each becomes an ordinary receipt (receipt number and PDF, WhatsApp
// receipt, notification, audit entry), exactly as Record Payment makes it.
//
// Ticks are kept while searching, so one invoice can be found, ticked and
// filled in, then the next. ?search=<invoice number>&tick=<invoice id> (from
// an invoice's "Paid By UPI / Bank") arrives with that invoice ticked.

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ChevronLeft, ChevronRight, Download, Landmark, Loader2, Search, Smartphone, Wallet, X, XCircle } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { DemoTag } from "@/components/common/DemoAccounts";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { HeroSearch } from "@/components/payments/CommandPalette";
import { ReplaceAddressKeepingTab } from "@/components/payments/PaymentsSection";
import { InlineError, PaymentsDialog, PaymentsLoading, PaymentsMetric } from "@/components/payments/PaymentsUi";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import {
  confirmPayments,
  downloadReceiptPdf,
  getPaymentSettings,
  listInvoices,
  saveBlob,
  type ConfirmPaymentResult,
  type Invoice,
} from "@/lib/api/payments";
import { FormatDate, NewKey, TodayInIndia, ToRupees } from "@/lib/paymentsDates";
import { CheckRupeeAmount, FormatRupees } from "@/lib/paymentsMoney";

const PAGE_SIZE = 50;
const MAX_ROWS = 50;
type Method = "UPI" | "BANK_TRANSFER";
const METHOD_LABELS: Record<Method, string> = { UPI: "UPI", BANK_TRANSFER: "Bank Transfer" };

type Ticked = {
  invoice: Invoice;
  amount: string;
  method: Method;
  reference: string;
  paidOn: string;
  key: string;
  error: string | null;
};

function useDebounced<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

function RowProblem(row: Ticked, today: string): string | null {
  const amount = CheckRupeeAmount(row.amount);
  if (!amount.ok) return amount.message;
  if (!row.reference.trim()) return "Add the reference number (UTR).";
  if (!row.paidOn || row.paidOn > today) return "The date paid cannot be in the future.";
  return null;
}

function AmountNote({ row }: { row: Ticked }) {
  const amount = CheckRupeeAmount(row.amount);
  if (!amount.ok || amount.paise === row.invoice.balancePaise) return null;
  return (
    <p className="mt-1 text-xs font-bold text-slate-500 dark:text-slate-400">
      {amount.paise < row.invoice.balancePaise
        ? `Part payment: ${FormatRupees(row.invoice.balancePaise - amount.paise)} stays due.`
        : `${FormatRupees(amount.paise - row.invoice.balancePaise)} more pays their other dues, then advance.`}
    </p>
  );
}

function MethodPicker({ value, onChange, label }: { value: Method; onChange: (method: Method) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-2xl border border-slate-200 bg-white p-1 dark:border-slate-700 dark:bg-slate-950">
      {(["UPI", "BANK_TRANSFER"] as Method[]).map((method) => (
        <button
          key={method}
          type="button"
          role="radio"
          aria-checked={value === method}
          onClick={() => onChange(method)}
          className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-xl px-3 py-1.5 text-xs font-black transition ${
            value === method ? "bg-blue-600 text-white shadow-sm" : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-900"
          }`}
        >
          {method === "UPI" ? <Smartphone size={13} /> : <Landmark size={13} />}
          {METHOD_LABELS[method]}
        </button>
      ))}
    </div>
  );
}

export function UpiBankPaymentsPanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const queryClient = useQueryClient();
  const today = TodayInIndia();
  const [search, setSearch] = useState("");
  const [centreId, setCentreId] = useState("");
  const [page, setPage] = useState(1);
  const [ticked, setTicked] = useState<Record<string, Ticked>>({});
  const [lastMethod, setLastMethod] = useState<Method>("UPI");
  const [reviewing, setReviewing] = useState(false);
  const [results, setResults] = useState<{ result: ConfirmPaymentResult; row: Ticked }[] | null>(null);
  const [wantTick, setWantTick] = useState<string | null>(null);
  const debouncedSearch = useDebounced(search);

  const searchParams = useSearchParams();
  useEffect(() => {
    const wanted = searchParams.get("search");
    if (wanted) setSearch(wanted);
    setWantTick(searchParams.get("tick"));
  }, [searchParams]);

  const filters = useMemo(() => ({ status: "UNPAID", centreId, search: debouncedSearch.trim() }), [centreId, debouncedSearch]);
  useEffect(() => setPage(1), [filters]);
  const listQuery = useQuery({
    queryKey: ["admin", "payments", "invoices", filters, page],
    queryFn: () => listInvoices(filters, page, PAGE_SIZE),
    enabled: ready,
    placeholderData: keepPreviousData,
  });
  const settingsQuery = useQuery({ queryKey: ["admin", "payments", "settings"], queryFn: getPaymentSettings, enabled: ready });
  const invoices = useMemo(() => listQuery.data?.invoices ?? [], [listQuery.data]);
  const pageCount = listQuery.data ? Math.max(1, Math.ceil(listQuery.data.totalCount / listQuery.data.pageSize)) : 1;

  const tick = (invoice: Invoice) =>
    setTicked((current) => {
      if (current[invoice.invoiceId]) {
        const next = { ...current };
        delete next[invoice.invoiceId];
        return next;
      }
      if (Object.keys(current).length >= MAX_ROWS) return current;
      return {
        ...current,
        [invoice.invoiceId]: { invoice, amount: ToRupees(invoice.balancePaise), method: lastMethod, reference: "", paidOn: today, key: NewKey(), error: null },
      };
    });

  // Arriving from an invoice's "Paid By UPI / Bank": tick it once it shows.
  useEffect(() => {
    if (!wantTick) return;
    const invoice = invoices.find((row) => row.invoiceId === wantTick);
    if (!invoice) return;
    setWantTick(null);
    setTicked((current) => (current[invoice.invoiceId] ? current : { ...current, [invoice.invoiceId]: { invoice, amount: ToRupees(invoice.balancePaise), method: "UPI", reference: "", paidOn: today, key: NewKey(), error: null } }));
  }, [wantTick, invoices, today]);

  const update = (invoiceId: string, patch: Partial<Ticked>) => {
    if (patch.method) setLastMethod(patch.method);
    setTicked((current) => (current[invoiceId] ? { ...current, [invoiceId]: { ...current[invoiceId], ...patch, error: null } } : current));
  };

  const rows = Object.values(ticked);
  const problems = rows.map((row) => RowProblem(row, today));
  const referenceCounts = rows.reduce<Record<string, number>>((counts, row) => {
    const key = row.reference.replace(/\s+/g, "").toUpperCase();
    if (key) counts[key] = (counts[key] ?? 0) + 1;
    return counts;
  }, {});
  const repeated = (row: Ticked) => (referenceCounts[row.reference.replace(/\s+/g, "").toUpperCase()] ?? 0) > 1;
  const canRecord = rows.length > 0 && problems.every((problem) => !problem) && !rows.some(repeated);
  const total = rows.reduce((sum, row) => {
    const amount = CheckRupeeAmount(row.amount);
    return sum + (amount.ok ? amount.paise : 0);
  }, 0);

  const record = useMutation({
    mutationFn: () =>
      confirmPayments(
        rows.map((row) => {
          const amount = CheckRupeeAmount(row.amount);
          return {
            invoiceId: row.invoice.invoiceId,
            amountPaise: amount.ok ? amount.paise : 0,
            method: row.method,
            reference: row.reference.trim(),
            paymentDate: row.paidOn,
            idempotencyKey: row.key,
          };
        })
      ),
    onSuccess: (data) => {
      const byId = Object.fromEntries(rows.map((row) => [row.invoice.invoiceId, row]));
      setResults(data.results.map((result) => ({ result, row: byId[result.invoiceId] })));
      setTicked((current) => {
        const next = { ...current };
        data.results.forEach((result) => {
          if (result.ok) delete next[result.invoiceId];
          else if (next[result.invoiceId]) next[result.invoiceId] = { ...next[result.invoiceId], error: result.message ?? "This one was not recorded." };
        });
        return next;
      });
      queryClient.invalidateQueries({ queryKey: ["admin", "payments"] });
    },
  });

  const pdf = useMutation({
    mutationFn: (result: { paymentId: string; receiptNumber: string }) => downloadReceiptPdf(result.paymentId),
    onSuccess: (blob, result) => saveBlob(blob, `${result.receiptNumber}.pdf`),
  });

  if (!ready) return null;
  const centres = settingsQuery.data?.centres ?? [];
  const payDetailsOn = settingsQuery.data?.business.payDetailsEnabled;

  const closeReview = () => {
    setReviewing(false);
    setResults(null);
    record.reset();
    pdf.reset();
  };

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="relative z-10 flex flex-col gap-6 xl:flex-row xl:items-end xl:justify-between">
          <div>
            <p className="math-block-header"><Landmark size={14} />Collections</p>
            <h1 className="math-title">UPI And Bank Payments</h1>
            <p className="math-subtitle">
              Payments made with the UPI QR or bank details on an invoice. Find the invoice from the note on the payment, tick it, add the reference and record. Each one gets its own receipt, sent to the parent like any other.
            </p>
            <HeroSearch />
          </div>
          <div className="grid grid-cols-2 gap-3 xl:shrink-0">
            <PaymentsMetric label={search.trim() || centreId ? "Matching" : "Unpaid Invoices"} value={listQuery.data ? listQuery.data.totalCount.toLocaleString("en-IN") : "—"} icon={<Wallet size={14} />} tone="amber" />
            <PaymentsMetric label="Ticked" value={rows.length ? <span className="text-lg sm:text-xl">{rows.length} · {FormatRupees(total)}</span> : "0"} icon={<CheckCircle2 size={14} />} tone="emerald" />
          </div>
        </div>
      </section>

      {settingsQuery.data && !payDetailsOn ? (
        <div className="mt-6 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">
          Invoices don&apos;t show your UPI and bank details yet.{" "}
          <Link href="/admin/payments/settings?tab=business" className="underline">Add them in Payment Settings › Business Details</Link>. You can still record payments here.
        </div>
      ) : null}

      <section className="mt-6 math-card p-5 pb-28 sm:p-6 sm:pb-28">
        <div className="grid items-end gap-3 sm:grid-cols-[minmax(0,1fr)_220px]">
          <div className="relative">
            <Search size={17} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              className="math-input pl-11"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                ReplaceAddressKeepingTab({});
              }}
              placeholder="Invoice number, student or student ID from the payment note"
              aria-label="Search Unpaid Invoices"
            />
          </div>
          <label className="block">
            <span className="mb-1 block text-xs font-black text-slate-500 dark:text-slate-400">Centre</span>
            <select className="math-input" value={centreId} onChange={(event) => setCentreId(event.target.value)}>
              <option value="">All Centres</option>
              {centres.map((centre) => <option key={centre.centreId} value={centre.centreId}>{centre.name}</option>)}
            </select>
          </label>
        </div>
        {search.trim() ? (
          <button type="button" className="mt-2 inline-flex items-center gap-1 text-xs font-bold text-slate-500 underline" onClick={() => setSearch("")}><X size={12} />Clear Search</button>
        ) : null}

        <div className="mt-5">
          {listQuery.isLoading ? (
            <PaymentsLoading label="Loading unpaid invoices..." />
          ) : listQuery.error ? (
            <ErrorState message="Unpaid invoices could not be loaded. Refresh the page to try again." />
          ) : !invoices.length ? (
            search.trim() || centreId ? (
              <EmptyState title="No Unpaid Invoice Matches" description="Check the invoice number or name on the payment, or clear the search. It may already be paid." />
            ) : (
              <EmptyState title="Nothing Is Unpaid" description="Every invoice is paid. Payments that arrive with nothing due can be recorded as advance from Student Fees." />
            )
          ) : (
            <ul className="grid gap-3">
              {invoices.map((invoice) => {
                const row = ticked[invoice.invoiceId];
                const problem = row ? RowProblem(row, today) : null;
                const id = `upi-row-${invoice.invoiceId}`;
                return (
                  <li
                    key={invoice.invoiceId}
                    className={`rounded-3xl border p-4 transition ${row ? "border-blue-300 bg-blue-50/60 dark:border-blue-800 dark:bg-blue-950/20" : "border-slate-200 bg-white/80 dark:border-slate-800 dark:bg-slate-950/60"}`}
                  >
                    <label htmlFor={id} className="flex cursor-pointer items-start gap-3">
                      <input
                        id={id}
                        type="checkbox"
                        className="mt-1 h-5 w-5 shrink-0 accent-blue-600"
                        checked={Boolean(row)}
                        disabled={!row && rows.length >= MAX_ROWS}
                        onChange={() => tick(invoice)}
                      />
                      <span className="grid min-w-0 flex-1 gap-1 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_auto] sm:items-center sm:gap-4">
                        <span className="min-w-0">
                          <span className="flex flex-wrap items-center gap-1.5 font-black text-slate-900 dark:text-white">
                            <span className="truncate">{invoice.studentName}</span>
                            <DemoTag studentId={invoice.studentId} studentCode={invoice.studentCode} />
                          </span>
                          <span className="block text-xs font-semibold text-slate-500 dark:text-slate-400">{invoice.studentCode}{invoice.centreName ? ` · ${invoice.centreName}` : ""}</span>
                        </span>
                        <span className="min-w-0 text-sm font-bold text-slate-700 dark:text-slate-200">
                          {invoice.invoiceNumber}
                          <span className="block text-xs font-semibold text-slate-500 dark:text-slate-400">{invoice.feeName} · {FormatDate(invoice.invoiceDate)}{invoice.isOverdue ? " · overdue" : ""}</span>
                        </span>
                        <span className="text-left sm:text-right">
                          <span className="block text-xs font-bold text-slate-500 dark:text-slate-400">Due</span>
                          <span className="font-black tabular-nums text-slate-900 dark:text-white">{invoice.balanceDisplay}</span>
                        </span>
                      </span>
                    </label>
                    {row ? (
                      <div className="mt-4 grid gap-3 border-t border-blue-200/70 pt-4 dark:border-blue-900/60 sm:pl-8 lg:grid-cols-[150px_auto_minmax(0,1fr)_160px] lg:items-start">
                        <label className="block">
                          <span className="mb-1 block text-xs font-black text-slate-500 dark:text-slate-400">Amount (₹)</span>
                          <input className="math-input tabular-nums" inputMode="decimal" value={row.amount} onChange={(event) => update(invoice.invoiceId, { amount: event.target.value })} />
                          <AmountNote row={row} />
                        </label>
                        <div>
                          <span className="mb-1 block text-xs font-black text-slate-500 dark:text-slate-400">Paid By</span>
                          <MethodPicker value={row.method} label={`How ${invoice.invoiceNumber} was paid`} onChange={(method) => update(invoice.invoiceId, { method })} />
                        </div>
                        <label className="block min-w-0">
                          <span className="mb-1 block text-xs font-black text-slate-500 dark:text-slate-400">{row.method === "UPI" ? "UPI Reference (UTR)" : "Bank Reference (UTR)"}</span>
                          <input
                            className="math-input"
                            autoComplete="off"
                            spellCheck={false}
                            autoFocus={!row.reference}
                            placeholder={row.method === "UPI" ? "12-digit UPI reference" : "UTR from the bank statement"}
                            value={row.reference}
                            onChange={(event) => update(invoice.invoiceId, { reference: event.target.value })}
                          />
                          {repeated(row) ? <p className="mt-1 text-xs font-bold text-rose-700 dark:text-rose-300">The same reference is on another ticked invoice.</p> : null}
                        </label>
                        <label className="block">
                          <span className="mb-1 block text-xs font-black text-slate-500 dark:text-slate-400">Date Paid</span>
                          <input type="date" className="math-input px-3" max={today} value={row.paidOn} onChange={(event) => update(invoice.invoiceId, { paidOn: event.target.value })} />
                        </label>
                        {row.error ? <p role="alert" className="text-sm font-bold text-rose-700 dark:text-rose-300 lg:col-span-4">{row.error}</p> : null}
                        {!row.error && problem && row.reference ? <p className="text-xs font-bold text-amber-700 dark:text-amber-300 lg:col-span-4">{problem}</p> : null}
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {pageCount > 1 ? (
          <div className="mt-5 flex items-center justify-between gap-3 text-sm font-bold text-slate-600 dark:text-slate-300">
            <button type="button" className="math-button-secondary" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}><ChevronLeft size={16} />Previous</button>
            <span>Page {page} of {pageCount}</span>
            <button type="button" className="math-button-secondary" disabled={page >= pageCount} onClick={() => setPage((value) => value + 1)}>Next<ChevronRight size={16} /></button>
          </div>
        ) : null}
      </section>

      {rows.length ? (
        <div className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 backdrop-blur dark:border-slate-800 dark:bg-slate-950/95" style={{ paddingBottom: "env(safe-area-inset-bottom, 0px)" }}>
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
            <p className="text-sm font-black text-slate-900 dark:text-white">
              {rows.length} ticked · {FormatRupees(total)}
              {!canRecord ? <span className="block text-xs font-bold text-amber-700 dark:text-amber-300">Add the amount, reference and date for each ticked invoice.</span> : null}
            </p>
            <div className="flex gap-2">
              <button type="button" className="math-button-secondary" onClick={() => setTicked({})}>Untick All</button>
              <button type="button" className="math-button-primary" disabled={!canRecord} onClick={() => setReviewing(true)}>
                <CheckCircle2 size={17} />Review And Record
              </button>
            </div>
          </div>
        </div>
      ) : null}

      <PaymentsDialog
        open={reviewing}
        wide
        kicker="UPI And Bank Payments"
        title={results ? (results.every((item) => item.result.ok) ? "Recorded" : "Some were not recorded") : `Record ${rows.length} payment${rows.length === 1 ? "" : "s"}?`}
        onClose={closeReview}
        footer={
          results ? (
            <button type="button" className="math-button-primary" onClick={closeReview}>Done</button>
          ) : (
            <>
              <button type="button" className="math-button-secondary" onClick={closeReview}>Back</button>
              <button type="button" className="math-button-primary" disabled={!canRecord || record.isPending} onClick={() => record.mutate()}>
                {record.isPending ? <Loader2 size={17} className="animate-spin" /> : <CheckCircle2 size={17} />}
                Record {FormatRupees(total)}
              </button>
            </>
          )
        }
      >
        {results ? (
          <ul className="grid gap-2">
            {results.map(({ result, row }) => (
              <li key={result.invoiceId} className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border px-4 py-3 ${result.ok ? "border-emerald-200 bg-emerald-50 dark:border-emerald-900/60 dark:bg-emerald-950/30" : "border-rose-200 bg-rose-50 dark:border-rose-900/60 dark:bg-rose-950/30"}`}>
                <div className="flex min-w-0 items-start gap-2">
                  {result.ok ? <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-600" /> : <XCircle size={18} className="mt-0.5 shrink-0 text-rose-600" />}
                  <div className="min-w-0 text-sm">
                    <p className="font-black text-slate-900 dark:text-white">{row?.invoice.studentName} · {row?.invoice.invoiceNumber}</p>
                    {result.ok ? (
                      <p className="font-semibold text-slate-600 dark:text-slate-300">
                        {result.receiptNumber}: {result.amountDisplay} by {row ? METHOD_LABELS[row.method] : ""}
                        {result.advanceDisplay ? ` · ${result.advanceDisplay} kept as advance` : ""}
                        {result.replayed ? " · already recorded" : ""}
                      </p>
                    ) : (
                      <p className="font-bold text-rose-700 dark:text-rose-300">{result.message}</p>
                    )}
                  </div>
                </div>
                {result.ok ? (
                  <button type="button" className="math-button-secondary h-9 px-3 text-xs" disabled={pdf.isPending} onClick={() => pdf.mutate(result)}>
                    <Download size={14} />Receipt
                  </button>
                ) : null}
              </li>
            ))}
            {results.some((item) => !item.result.ok) ? <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">The ones not recorded are still ticked. Fix them and record again.</p> : null}
            <InlineError error={pdf.error} />
          </ul>
        ) : (
          <div className="grid gap-3">
            <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800">
              <table className="w-full min-w-[560px] text-left text-sm">
                <thead className="bg-slate-50 text-xs font-black text-slate-500 dark:bg-slate-900 dark:text-slate-400">
                  <tr>
                    <th className="px-3 py-2">Student · Invoice</th>
                    <th className="px-3 py-2 text-right">Amount</th>
                    <th className="px-3 py-2">Paid By</th>
                    <th className="px-3 py-2">Reference</th>
                    <th className="px-3 py-2">Date</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => {
                    const amount = CheckRupeeAmount(row.amount);
                    return (
                      <tr key={row.invoice.invoiceId} className="border-t border-slate-100 dark:border-slate-800">
                        <td className="px-3 py-2 font-bold text-slate-900 dark:text-white">{row.invoice.studentName}<span className="block text-xs font-semibold text-slate-500">{row.invoice.invoiceNumber}</span></td>
                        <td className="px-3 py-2 text-right font-black tabular-nums">{amount.ok ? FormatRupees(amount.paise) : "—"}</td>
                        <td className="px-3 py-2 font-semibold">{METHOD_LABELS[row.method]}</td>
                        <td className="px-3 py-2 font-semibold break-all">{row.reference.trim()}</td>
                        <td className="px-3 py-2 font-semibold whitespace-nowrap">{FormatDate(row.paidOn)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">
              Each payment gets its own receipt, sent to the parent like any other. Check the amounts and references against the PhonePe Business app or the bank statement first.
            </p>
            <InlineError error={record.error} />
          </div>
        )}
      </PaymentsDialog>
    </>
  );
}
