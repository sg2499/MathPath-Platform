"use client";

// 2026-12-29 (Shailesh): every time stock was given out without a student
// invoice -- who, why, what, and what came back -- free, or billed and paid.
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { HeroSearch } from "@/components/payments/CommandPalette";
import { BillPaymentFields, billPaymentReady, type BillPaymentState } from "@/components/payments/panels/BillPaymentFields";
import { FieldLabel, InlineError, PaymentsDialog, PaymentsLoading, PaymentsMetric } from "@/components/payments/PaymentsUi";
import { InternalUseDialog } from "@/components/payments/panels/InternalUseDialog";
import { useProtectedPage } from "@/hooks/useProtectedPage";
import { useUrlParamState } from "@/hooks/useUrlTabState";
import { cancelInternalUse, downloadInternalBill, getStockSummary, INTERNAL_PURPOSE_LABELS, listInternalUses, payInternalBill, takeBackInternalUse, type InternalUseEntry, type InternalUseFilters } from "@/lib/api/billing";
import { saveBlob } from "@/lib/api/payments";
import { FormatDate, TodayInIndia } from "@/lib/paymentsDates";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Boxes, CheckCircle2, ChevronLeft, ChevronRight, ClipboardList, Download, HandCoins, Loader2, PackageOpen, PackagePlus, RotateCcw, Search, XCircle } from "lucide-react";
import { useEffect, useState } from "react";

const KEY = ["admin", "payments", "inventory"] as const;
const FILTER_LABEL = "mb-1 block text-xs font-black text-slate-500 dark:text-slate-400";

function useRefresh() {
  const queryClient = useQueryClient();
  return () => {
    // A bill also changes the money screens.
    queryClient.invalidateQueries({ queryKey: ["admin", "payments"] });
  };
}

function TakeBackDialog({ entry, onClose, onDone }: { entry: InternalUseEntry; onClose: () => void; onDone: (text: string) => void }) {
  const refresh = useRefresh();
  const out = entry.items.filter((item) => item.stillOut > 0);
  const [counts, setCounts] = useState<Record<string, string>>({});
  const [day, setDay] = useState(TodayInIndia());
  const [note, setNote] = useState("");
  const lines = out.map((item) => ({ feeItemId: item.feeItemId, quantity: Number(counts[item.feeItemId] || 0), most: item.stillOut })).filter((line) => line.quantity > 0);
  const mutation = useMutation({
    mutationFn: () => takeBackInternalUse(entry.entryId, { date: day, note: note.trim() || undefined, lines: lines.map(({ feeItemId, quantity }) => ({ feeItemId, quantity })) }),
    onSuccess: () => {
      const count = lines.reduce((sum, line) => sum + line.quantity, 0);
      refresh();
      onDone(`${count} item${count === 1 ? "" : "s"} back in stock at ${entry.centreName} from ${entry.givenTo}.`);
    },
  });
  return (
    <PaymentsDialog
      open
      kicker={entry.entryNumber}
      title={`Take back from ${entry.givenTo}`}
      onClose={() => { if (!mutation.isPending) onClose(); }}
      footer={
        <>
          <button type="button" className="math-button-secondary" disabled={mutation.isPending} onClick={onClose}>Close</button>
          <button type="button" className="math-button-primary" disabled={!lines.length || lines.some((line) => line.quantity > line.most) || mutation.isPending} onClick={() => mutation.mutate()}>
            {mutation.isPending ? <Loader2 size={17} className="animate-spin" /> : <CheckCircle2 size={17} />}Put Back In Stock
          </button>
        </>
      }
    >
      <div className="grid gap-4">
        <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">Enter only what came back in good condition. It goes back to {entry.centreName}.</p>
        <ul className="grid gap-2">
          {out.map((item) => (
            <li key={item.feeItemId} className="grid grid-cols-[minmax(0,1fr)_96px] items-center gap-3">
              <span className="min-w-0">
                <span className="block text-sm font-black text-slate-900 dark:text-white">{item.name}</span>
                <span className="block text-xs font-semibold text-slate-500 dark:text-slate-400">{item.stillOut} not back</span>
              </span>
              <input className="math-input tabular-nums" inputMode="numeric" placeholder="0" aria-label={`${item.name} back`} aria-invalid={Number(counts[item.feeItemId] || 0) > item.stillOut} value={counts[item.feeItemId] ?? ""} onChange={(event) => setCounts((rows) => ({ ...rows, [item.feeItemId]: event.target.value.replace(/\D/g, "").slice(0, 6) }))} />
            </li>
          ))}
        </ul>
        {lines.some((line) => line.quantity > line.most) ? <p role="alert" className="text-sm font-bold text-rose-700 dark:text-rose-300">That is more than was given.</p> : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block"><FieldLabel>Date</FieldLabel><input type="date" className="math-input" value={day} min={entry.date} max={TodayInIndia()} onChange={(event) => setDay(event.target.value || TodayInIndia())} /></label>
          <label className="block"><FieldLabel hint="optional">Note</FieldLabel><input className="math-input" value={note} maxLength={300} onChange={(event) => setNote(event.target.value)} /></label>
        </div>
        <InlineError error={mutation.error} />
      </div>
    </PaymentsDialog>
  );
}

function PayDialog({ entry, onClose, onDone }: { entry: InternalUseEntry; onClose: () => void; onDone: (text: string) => void }) {
  const refresh = useRefresh();
  const [payment, setPayment] = useState<BillPaymentState>({ method: "CASH", reference: "", date: TodayInIndia() });
  const mutation = useMutation({
    mutationFn: () => payInternalBill(entry.entryId, { method: payment.method, reference: payment.reference.trim() || undefined, date: payment.date }),
    onSuccess: () => { refresh(); onDone(`${entry.bill?.amountDisplay} received from ${entry.givenTo} on ${entry.bill?.billNumber}.`); },
  });
  return (
    <PaymentsDialog
      open
      kicker={entry.bill?.billNumber}
      title={`Receive ${entry.bill?.amountDisplay} from ${entry.givenTo}`}
      onClose={() => { if (!mutation.isPending) onClose(); }}
      footer={
        <>
          <button type="button" className="math-button-secondary" disabled={mutation.isPending} onClick={onClose}>Close</button>
          <button type="button" className="math-button-primary" disabled={!billPaymentReady(payment, entry.date) || mutation.isPending} onClick={() => mutation.mutate()}>{mutation.isPending ? <Loader2 size={17} className="animate-spin" /> : <CheckCircle2 size={17} />}Record Payment</button>
        </>
      }
    >
      <div className="grid gap-4">
        <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">The bill is paid in full. The money counts in Collections on the date below.</p>
        <BillPaymentFields value={payment} notBefore={entry.date} onChange={setPayment} />
        <InlineError error={mutation.error} />
      </div>
    </PaymentsDialog>
  );
}

const REFUND_METHODS = [
  { value: "CASH", label: "Cash", needsReference: false },
  { value: "UPI", label: "UPI", needsReference: true },
  { value: "BANK_TRANSFER", label: "Bank Transfer", needsReference: true },
  { value: "CHEQUE", label: "Cheque", needsReference: true },
  { value: "OTHERS", label: "Others", needsReference: false },
  { value: "NOT_RECEIVED", label: "Money Was Never Received", needsReference: false },
];

function CancelDialog({ entry, onClose, onDone }: { entry: InternalUseEntry; onClose: () => void; onDone: (text: string) => void }) {
  const refresh = useRefresh();
  const [reason, setReason] = useState("");
  const paid = entry.bill?.status === "PAID";
  const [refund, setRefund] = useState({ method: "", reference: "", date: TodayInIndia() });
  const refundMethod = REFUND_METHODS.find((row) => row.value === refund.method);
  const refundReady = !paid || Boolean(refundMethod && (!refundMethod.needsReference || refund.reference.trim()));
  const mutation = useMutation({
    mutationFn: () => cancelInternalUse(entry.entryId, reason.trim(), paid ? { method: refund.method, reference: refund.reference.trim() || undefined, date: refund.date } : undefined),
    onSuccess: () => { refresh(); onDone(`${entry.entryNumber} cancelled.${entry.stillOut ? ` ${entry.stillOut} item${entry.stillOut === 1 ? "" : "s"} back in stock at ${entry.centreName}.` : ""}`); },
  });
  return (
    <PaymentsDialog
      open
      kicker={entry.entryNumber}
      title="Cancel this entry?"
      onClose={() => { if (!mutation.isPending) onClose(); }}
      footer={
        <>
          <button type="button" className="math-button-secondary" disabled={mutation.isPending} onClick={onClose}>Keep It</button>
          <button type="button" className="math-button-primary !bg-rose-600 hover:!bg-rose-700" disabled={!reason.trim() || !refundReady || mutation.isPending} onClick={() => mutation.mutate()}>{mutation.isPending ? <Loader2 size={17} className="animate-spin" /> : <XCircle size={17} />}Cancel Entry</button>
        </>
      }
    >
      <div className="grid gap-4">
        <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">
          For an entry made by mistake. {entry.stillOut ? `${entry.stillOut} item${entry.stillOut === 1 ? " goes" : "s go"} back into stock at ${entry.centreName}.` : "Everything is already back in stock."} The entry{entry.bill ? ` and its bill ${entry.bill.billNumber} stay` : " stays"} in the list, marked Cancelled.
        </p>
        {paid ? (
          <div className="grid gap-3 rounded-3xl border border-amber-200 bg-amber-50/70 p-4 dark:border-amber-900/60 dark:bg-amber-950/20 sm:grid-cols-2">
            <label className="block sm:col-span-2">
              <FieldLabel hint="required">How Was The {entry.bill?.amountDisplay} Given Back?</FieldLabel>
              <select className="math-input" value={refund.method} onChange={(event) => setRefund((row) => ({ ...row, method: event.target.value }))}>
                <option value="">Choose</option>
                {REFUND_METHODS.map((row) => <option key={row.value} value={row.value}>{row.label}</option>)}
              </select>
            </label>
            {refundMethod && refundMethod.value !== "NOT_RECEIVED" ? (
              <>
                <label className="block"><FieldLabel>Date Given Back</FieldLabel><input type="date" className="math-input" value={refund.date} min={entry.bill?.paymentDate ?? undefined} max={TodayInIndia()} onChange={(event) => setRefund((row) => ({ ...row, date: event.target.value || TodayInIndia() }))} /></label>
                <label className="block"><FieldLabel hint={refundMethod.needsReference ? "required" : "optional"}>Reference</FieldLabel><input className="math-input" value={refund.reference} maxLength={120} onChange={(event) => setRefund((row) => ({ ...row, reference: event.target.value }))} /></label>
              </>
            ) : null}
          </div>
        ) : null}
        <label className="block"><FieldLabel hint="required, kept in the history">Why</FieldLabel><input className="math-input" value={reason} maxLength={300} onChange={(event) => setReason(event.target.value)} placeholder="e.g. entered twice" /></label>
        <InlineError error={mutation.error} />
      </div>
    </PaymentsDialog>
  );
}

export function InternalUsePanel() {
  const ready = useProtectedPage(["ADMIN", "SUPER_ADMIN"]);
  const [search, setSearch] = useUrlParamState("search", "");
  const [settled, setSettled] = useState(search);
  // Payments Home links here with ?status=TO_COLLECT.
  const [status, setStatus] = useUrlParamState("status", "");
  const [filters, setFilters] = useState<InternalUseFilters>({});
  const [page, setPage] = useState(1);
  const [making, setMaking] = useState(false);
  const [paying, setPaying] = useState<InternalUseEntry | null>(null);
  const [taking, setTaking] = useState<InternalUseEntry | null>(null);
  const [cancelling, setCancelling] = useState<InternalUseEntry | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  useEffect(() => {
    const timer = window.setTimeout(() => { setSettled(search); setPage(1); }, 300);
    return () => window.clearTimeout(timer);
  }, [search]);
  const pdf = useMutation({ mutationFn: (entry: InternalUseEntry) => downloadInternalBill(entry.entryId), onSuccess: (blob, entry) => saveBlob(blob, `${entry.bill?.billNumber}.pdf`) });
  const summary = useQuery({ queryKey: [...KEY, "summary"], queryFn: getStockSummary, enabled: ready });
  const query = useQuery({ queryKey: [...KEY, "internal", settled, status, filters, page], queryFn: () => listInternalUses({ ...filters, status, search: settled.trim() }, page), enabled: ready, placeholderData: keepPreviousData });
  if (!ready) return null;
  const data = query.data;
  const pages = data ? Math.max(1, Math.ceil(data.totalCount / data.pageSize)) : 1;
  const set = (patch: Partial<InternalUseFilters>) => { setFilters((current) => ({ ...current, ...patch })); setPage(1); };
  const filtered = Boolean(settled.trim() || status || Object.values(filters).some(Boolean));
  const done = (text: string) => { setNotice(text); setMaking(false); setPaying(null); setTaking(null); setCancelling(null); };

  return (
    <>
      <section className="math-hero math-slide-up">
        <div className="relative z-10 flex flex-col gap-6 xl:flex-row xl:items-end xl:justify-between">
          <div>
            <p className="math-block-header"><PackageOpen size={14} />Inventory</p>
            <h1 className="math-title">Internal Use</h1>
            <p className="math-subtitle">Books and kit given out for teacher training, the office, samples or events. Free, or billed to the person. Stock goes down at once, and no student is billed.</p>
            <HeroSearch />
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:shrink-0">
            <PaymentsMetric label="Entries" value={data?.totalCount ?? "—"} icon={<ClipboardList size={14} />} tone="cyan" />
            <PaymentsMetric label="Given" value={data?.taken ?? "—"} icon={<Boxes size={14} />} tone="amber" />
            <PaymentsMetric label="Back" value={data?.returned ?? "—"} icon={<RotateCcw size={14} />} tone="emerald" />
            <PaymentsMetric label="To Collect" value={<span className="text-lg sm:text-xl">{data?.toCollect.display ?? "—"}</span>} icon={<HandCoins size={14} />} />
          </div>
        </div>
      </section>

      <section className="mt-6 math-card p-5 sm:p-6">
        <div className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,1.5fr)_repeat(3,minmax(0,1fr))_minmax(0,1.6fr)]">
          <label className="block">
            <span className={FILTER_LABEL}>Search</span>
            <span className="relative block">
              <Search size={16} aria-hidden="true" className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
              <input className="math-input !pl-10" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name, number, item or note" />
            </span>
          </label>
          <label className="block">
            <span className={FILTER_LABEL}>Purpose</span>
            <select className="math-input" value={filters.purpose ?? ""} onChange={(event) => set({ purpose: event.target.value })}>
              <option value="">All Purposes</option>
              {Object.entries(INTERNAL_PURPOSE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label className="block">
            <span className={FILTER_LABEL}>Centre</span>
            <select className="math-input" value={filters.centreId ?? ""} onChange={(event) => set({ centreId: event.target.value })}>
              <option value="">All Centres</option>
              {(summary.data?.centres ?? []).map((centre) => <option key={centre.centreId} value={centre.centreId}>{centre.name}</option>)}
            </select>
          </label>
          <label className="block">
            <span className={FILTER_LABEL}>Status</span>
            <select className="math-input" value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
              <option value="">All Entries</option>
              <option value="FREE">Free</option>
              <option value="BILLED">Billed</option>
              <option value="TO_COLLECT">To Collect</option>
              <option value="CANCELLED">Cancelled</option>
            </select>
          </label>
          <fieldset className="grid grid-cols-2 gap-2">
            <legend className={FILTER_LABEL}>From / To</legend>
            <input type="date" className="math-input px-3" value={filters.dateFrom ?? ""} onChange={(event) => set({ dateFrom: event.target.value })} aria-label="From" />
            <input type="date" className="math-input px-3" value={filters.dateTo ?? ""} onChange={(event) => set({ dateTo: event.target.value })} aria-label="To" />
          </fieldset>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button type="button" className="math-button-primary" disabled={!summary.data} onClick={() => setMaking(true)}><PackagePlus size={17} />New Entry</button>
          {filtered ? <button type="button" className="math-button-secondary" onClick={() => { setSearch(""); setStatus(""); setFilters({}); setPage(1); }}>Clear Filters</button> : null}
        </div>
        {notice ? (
          <div role="status" className="mt-4 flex items-start justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-bold text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200">
            <span>{notice}</span>
            <button type="button" className="text-xs font-black underline" onClick={() => setNotice(null)}>Dismiss</button>
          </div>
        ) : null}
        {pdf.error ? <div className="mt-4"><InlineError error={pdf.error} /></div> : null}
        <div className="mt-5">
          {query.isLoading ? (
            <PaymentsLoading label="Loading internal use…" />
          ) : query.error ? (
            <ErrorState message="Internal use could not be loaded. Refresh the page to try again." />
          ) : !data?.entries.length ? (
            <EmptyState title={filtered ? "No Entry Matches" : "Nothing Given Out Yet"} description={filtered ? "Change or clear the filters to see more." : "Press New Entry when a book or kit goes out without a student invoice."} />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[1120px] text-left text-sm">
                  <thead>
                    <tr className="text-xs font-black uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">
                      <th className="px-2 py-2">Date</th>
                      <th className="px-2 py-2">Given To</th>
                      <th className="px-2 py-2">Purpose</th>
                      <th className="px-2 py-2">Items</th>
                      <th className="px-2 py-2">Bill</th>
                      <th className="px-2 py-2">Centre</th>
                      <th className="px-2 py-2">Recorded By</th>
                      <th className="px-2 py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.entries.map((entry) => {
                      const cancelled = entry.status === "CANCELLED";
                      const billButton = entry.bill ? <button type="button" className="math-role-action-button h-9 whitespace-nowrap px-3 text-xs" disabled={pdf.isPending} onClick={() => pdf.mutate(entry)}>{pdf.isPending && pdf.variables?.entryId === entry.entryId ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />}Bill</button> : null;
                      return (
                        <tr key={entry.entryId} data-internal-entry={entry.entryNumber} className="border-t border-slate-100 align-top dark:border-slate-800">
                          <td className="whitespace-nowrap px-2 py-3 font-semibold">{FormatDate(entry.date)}<div className="mt-0.5 text-xs font-semibold text-slate-500 dark:text-slate-400">{entry.entryNumber}</div></td>
                          <td className="px-2 py-3 font-black text-slate-900 dark:text-white">{entry.givenTo}</td>
                          <td className="px-2 py-3"><span className="whitespace-nowrap font-semibold">{entry.purposeLabel}</span>{entry.note ? <div className="mt-0.5 max-w-[16rem] break-words text-xs font-semibold text-slate-500 dark:text-slate-400">{entry.note}</div> : null}</td>
                          <td className="px-2 py-3">
                            <ul className="grid gap-1">
                              {entry.items.map((item) => (
                                <li key={item.feeItemId}>
                                  <span className={cancelled ? "text-slate-500 line-through dark:text-slate-400" : ""}><b className="tabular-nums">{item.taken}</b> × {item.name}</span>
                                  {!cancelled && item.returned ? <span className="ml-2 whitespace-nowrap text-xs font-black text-emerald-700 dark:text-emerald-300">{item.returned} back</span> : null}
                                </li>
                              ))}
                            </ul>
                          </td>
                          <td className="whitespace-nowrap px-2 py-3">
                            {entry.bill ? (
                              <>
                                <span className={`font-black tabular-nums ${cancelled ? "text-slate-500 line-through dark:text-slate-400" : "text-slate-900 dark:text-white"}`}>{entry.bill.amountDisplay}</span>
                                {!cancelled ? <span className={`ml-2 inline-flex rounded-full px-2 py-0.5 text-xs font-black ${entry.bill.status === "PAID" ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-200" : "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200"}`}>{entry.bill.statusLabel}</span> : null}
                                <div className="mt-0.5 text-xs font-semibold text-slate-500 dark:text-slate-400">{entry.bill.billNumber}{entry.bill.methodLabel ? ` · ${entry.bill.methodLabel}` : ""}</div>
                              </>
                            ) : <span className="font-semibold text-slate-500 dark:text-slate-400">Free</span>}
                          </td>
                          <td className="whitespace-nowrap px-2 py-3">{entry.centreName}</td>
                          <td className="whitespace-nowrap px-2 py-3 font-semibold text-slate-500 dark:text-slate-400">{entry.createdByName ?? "—"}</td>
                          <td className="px-2 py-3">
                            {cancelled ? (
                              <div className="ml-auto max-w-[15rem] text-right">
                                <span className="inline-flex rounded-full bg-rose-50 px-2.5 py-1 text-xs font-black text-rose-700 dark:bg-rose-950/30 dark:text-rose-200">Cancelled</span>
                                <div className="mt-1 break-words text-xs font-semibold text-slate-500 dark:text-slate-400">{entry.cancelReason}{entry.cancelledByName ? ` · ${entry.cancelledByName}` : ""}{entry.bill?.refundLabel ? ` · ${entry.bill.refundLabel}` : ""}</div>
                                {billButton ? <div className="mt-2 flex justify-end">{billButton}</div> : null}
                              </div>
                            ) : (
                              <div className="flex justify-end gap-2">
                                {entry.bill?.status === "PENDING" ? <button type="button" className="math-role-action-button h-9 whitespace-nowrap px-3 text-xs" onClick={() => setPaying(entry)}><HandCoins size={13} />Record Payment</button> : null}
                                {billButton}
                                {entry.stillOut && !entry.bill ? <button type="button" className="math-role-action-button h-9 whitespace-nowrap px-3 text-xs" onClick={() => setTaking(entry)}><RotateCcw size={13} />Take Back</button> : null}
                                <button type="button" className="math-role-action-button h-9 whitespace-nowrap px-3 text-xs" onClick={() => setCancelling(entry)}><XCircle size={13} />Cancel</button>
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {pages > 1 ? (
                <div className="mt-4 flex items-center justify-end gap-2 text-sm font-bold">
                  <button type="button" className="math-role-action-button h-9 w-9 justify-center px-0" disabled={page <= 1} onClick={() => setPage((value) => value - 1)} aria-label="Previous page"><ChevronLeft size={15} /></button>
                  <span>Page {page} of {pages}</span>
                  <button type="button" className="math-role-action-button h-9 w-9 justify-center px-0" disabled={page >= pages} onClick={() => setPage((value) => value + 1)} aria-label="Next page"><ChevronRight size={15} /></button>
                </div>
              ) : null}
            </>
          )}
        </div>
      </section>
      {making && summary.data ? (
        <InternalUseDialog
          items={summary.data.items}
          centres={summary.data.centres}
          threshold={summary.data.lowStockThreshold}
          onClose={() => setMaking(false)}
          onDone={(entry) => done(`${entry.entryNumber}: ${entry.taken} item${entry.taken === 1 ? "" : "s"} given to ${entry.givenTo}${entry.bill ? `, billed on ${entry.bill.billNumber} (${entry.bill.amountDisplay}, ${entry.bill.statusLabel})` : ""}.`)}
        />
      ) : null}
      {paying ? <PayDialog key={paying.entryId} entry={paying} onClose={() => setPaying(null)} onDone={done} /> : null}
      {taking ? <TakeBackDialog key={taking.entryId} entry={taking} onClose={() => setTaking(null)} onDone={done} /> : null}
      {cancelling ? <CancelDialog key={cancelling.entryId} entry={cancelling} onClose={() => setCancelling(null)} onDone={done} /> : null}
    </>
  );
}
