"use client";

// 2026-12-29 (Shailesh: "teachers coming in for abacus training ... or any
// other internal reasons"): stock given out without a student invoice, free
// or billed to the person ("even if its free or billed").
import { BillPaymentFields, billPaymentReady, type BillPaymentState } from "@/components/payments/panels/BillPaymentFields";
import { FieldLabel, InlineError, PaymentsDialog } from "@/components/payments/PaymentsUi";
import { INTERNAL_PURPOSE_LABELS, previewInternalBill, recordInternalUse, type InternalBillDiscount, type InternalPurpose, type InternalUseEntry, type StockItemRow } from "@/lib/api/billing";
import { MonthStart, NewKey, TodayInIndia } from "@/lib/paymentsDates";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Loader2, Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

type Line = { key: number; feeItemId: string; quantity: string };

export function InternalUseDialog({ items, centres, threshold, onClose, onDone }: { items: StockItemRow[]; centres: { centreId: string; name: string }[]; threshold: number; onClose: () => void; onDone: (entry: InternalUseEntry) => void }) {
  const queryClient = useQueryClient();
  const [key] = useState(NewKey);
  const [givenTo, setGivenTo] = useState("");
  const [purpose, setPurpose] = useState<InternalPurpose>("TEACHER_TRAINING");
  const [centreId, setCentreId] = useState(centres[0]?.centreId ?? "");
  const [day, setDay] = useState(TodayInIndia());
  const [note, setNote] = useState("");
  const [lines, setLines] = useState<Line[]>([{ key: 1, feeItemId: "", quantity: "1" }]);
  const [billed, setBilled] = useState(false);
  const [phone, setPhone] = useState("");
  const [discountType, setDiscountType] = useState<"" | "FIXED" | "PERCENT">("");
  const [discountValue, setDiscountValue] = useState("");
  const [discountReason, setDiscountReason] = useState("");
  const [paidNow, setPaidNow] = useState(true);
  const [payment, setPayment] = useState<BillPaymentState>({ method: "CASH", reference: "", date: TodayInIndia() });
  const change = (lineKey: number, patch: Partial<Line>) => setLines((rows) => rows.map((row) => (row.key === lineKey ? { ...row, ...patch } : row)));

  const changeDay = (next: string) => {
    setDay(next);
    // The money cannot come in before the bill.
    if (payment.date < next) setPayment({ ...payment, date: next });
  };

  const centreName = centres.find((centre) => centre.centreId === centreId)?.name ?? "this centre";
  const held = (feeItemId: string) => items.find((item) => item.feeItemId === feeItemId)?.centres.find((centre) => centre.centreId === centreId)?.quantity ?? 0;
  const chosen = lines.filter((line) => line.feeItemId && Number(line.quantity) > 0);
  // One item typed on two rows is counted together, as the server does.
  const wanted = new Map<string, number>();
  chosen.forEach((line) => wanted.set(line.feeItemId, (wanted.get(line.feeItemId) ?? 0) + Number(line.quantity)));
  const left = [...wanted].map(([feeItemId, quantity]) => ({ feeItemId, name: items.find((item) => item.feeItemId === feeItemId)?.name ?? "", now: held(feeItemId), after: held(feeItemId) - quantity }));
  const short = left.filter((row) => row.after < 0);
  const low = left.filter((row) => row.after >= 0 && row.after <= threshold);
  const noteNeeded = purpose === "OTHER";

  // The bill's figures come from the server, by the invoices' own rules.
  const sendLines = [...wanted].map(([feeItemId, quantity]) => ({ feeItemId, quantity }));
  const discount: InternalBillDiscount = discountType && discountValue.trim() ? { discountType, discountValue: discountValue.trim() } : {};
  const asked = JSON.stringify({ date: day, lines: sendLines, ...discount });
  const [settled, setSettled] = useState(asked);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(asked), 250);
    return () => window.clearTimeout(timer);
  }, [asked]);
  const priced = useQuery({
    queryKey: ["admin", "payments", "inventory", "internal-bill", settled],
    queryFn: () => previewInternalBill(JSON.parse(settled)),
    enabled: billed && (JSON.parse(settled).lines as unknown[]).length > 0,
    placeholderData: keepPreviousData,
    retry: false,
  });
  const bill = billed && sendLines.length && !priced.error ? priced.data : undefined;
  const billReady = Boolean(bill && settled === asked && !priced.isFetching && bill.totalPaise > 0 && (!bill.invoiceDiscountPaise || discountReason.trim()) && (!paidNow || billPaymentReady(payment, day)));
  const ready = Boolean(givenTo.trim() && centreId && chosen.length && !short.length && (!noteNeeded || note.trim()) && (!billed || billReady));

  const mutation = useMutation({
    mutationFn: () =>
      recordInternalUse({
        idempotencyKey: key,
        givenTo: givenTo.trim(),
        purpose,
        centreId,
        date: day,
        note: note.trim() || undefined,
        lines: sendLines,
        ...(billed
          ? { billed: true, expectedTotalPaise: bill?.totalPaise, phone: phone.trim() || undefined, ...discount, discountReason: discountReason.trim() || undefined, payment: paidNow ? { method: payment.method, reference: payment.reference.trim() || undefined, date: payment.date } : null }
          : {}),
      }),
    // A changed price is shown before the next press.
    onError: () => { void priced.refetch(); },
    onSuccess: (entry) => {
      // A bill also changes the money screens.
      queryClient.invalidateQueries({ queryKey: ["admin", "payments"] });
      onDone(entry);
    },
  });

  return (
    <PaymentsDialog
      open
      wide
      kicker="Internal Use"
      title="Give out stock without a student invoice"
      onClose={() => { if (!mutation.isPending) onClose(); }}
      footer={
        <>
          <button type="button" className="math-button-secondary" disabled={mutation.isPending} onClick={onClose}>Cancel</button>
          <button type="button" className="math-button-primary" disabled={!ready || mutation.isPending} onClick={() => mutation.mutate()}>
            {mutation.isPending ? <Loader2 size={17} className="animate-spin" /> : <CheckCircle2 size={17} />}{billed ? `Take Out And Bill${bill ? ` ${bill.totalDisplay}` : ""}` : "Take Out Of Stock"}
          </button>
        </>
      }
    >
      <div className="grid gap-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <FieldLabel>Given To</FieldLabel>
            <input className="math-input" value={givenTo} maxLength={150} onChange={(event) => setGivenTo(event.target.value)} placeholder="e.g. Rina Das, trainee teacher" />
          </label>
          <label className="block">
            <FieldLabel>Purpose</FieldLabel>
            <select className="math-input" value={purpose} onChange={(event) => setPurpose(event.target.value as InternalPurpose)}>
              {Object.entries(INTERNAL_PURPOSE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label className="block">
            <FieldLabel>From Centre</FieldLabel>
            <select className="math-input" value={centreId} onChange={(event) => setCentreId(event.target.value)}>
              {centres.map((centre) => <option key={centre.centreId} value={centre.centreId}>{centre.name}</option>)}
            </select>
          </label>
          <label className="block">
            <FieldLabel>Date</FieldLabel>
            <input type="date" className="math-input" value={day} min={billed ? MonthStart(TodayInIndia()) : undefined} max={TodayInIndia()} onChange={(event) => changeDay(event.target.value || TodayInIndia())} />
          </label>
          <label className={`block ${billed ? "" : "sm:col-span-2"}`}>
            <FieldLabel>Free Or Billed</FieldLabel>
            <select className="math-input" value={billed ? "BILLED" : "FREE"} onChange={(event) => setBilled(event.target.value === "BILLED")}>
              <option value="FREE">Free, No Bill</option>
              <option value="BILLED">Billed To The Person</option>
            </select>
          </label>
          {billed ? (
            <label className="block">
              <FieldLabel hint="optional, printed on the bill">Phone</FieldLabel>
              <input className="math-input" inputMode="tel" value={phone} maxLength={30} onChange={(event) => setPhone(event.target.value)} />
            </label>
          ) : null}
        </div>
        <ul className="grid gap-2">
          {lines.map((line) => (
            <li key={line.key} className="grid grid-cols-[minmax(0,1fr)_auto] items-end gap-2 sm:grid-cols-[minmax(0,1fr)_120px_auto]">
              <label className="col-span-2 block min-w-0 sm:col-span-1">
                <FieldLabel hint={line.feeItemId ? `${held(line.feeItemId)} now` : undefined}>Item</FieldLabel>
                <select className="math-input" value={line.feeItemId} onChange={(event) => change(line.key, { feeItemId: event.target.value })}>
                  <option value="">Choose an item</option>
                  {items.filter((item) => item.isActive).map((item) => <option key={item.feeItemId} value={item.feeItemId}>{item.name}{item.sku ? ` (${item.sku})` : ""}</option>)}
                </select>
              </label>
              <label className="block">
                <FieldLabel>Quantity</FieldLabel>
                <input className="math-input tabular-nums" inputMode="numeric" value={line.quantity} onChange={(event) => change(line.key, { quantity: event.target.value.replace(/\D/g, "").slice(0, 6) })} />
              </label>
              <button type="button" className="math-role-action-button h-10 w-10 justify-center px-0" disabled={lines.length === 1} onClick={() => setLines((rows) => rows.filter((row) => row.key !== line.key))} aria-label="Remove this item"><Trash2 size={15} /></button>
            </li>
          ))}
        </ul>
        <button type="button" className="math-button-secondary w-fit" onClick={() => setLines((rows) => [...rows, { key: Date.now(), feeItemId: "", quantity: "1" }])}><Plus size={16} />Add Item</button>
        {short.length ? (
          <p role="alert" className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-bold text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-200">
            {short.map((row) => `${centreName} has only ${row.now} of ${row.name}.`).join(" ")}
          </p>
        ) : null}
        {low.length ? (
          <p data-internal-low className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">
            <AlertTriangle size={18} className="mt-0.5 shrink-0" />
            <span>{low.map((row) => (row.after ? `After this, ${centreName} has only ${row.after} of ${row.name} left for students.` : `This is the last ${row.name} at ${centreName}.`)).join(" ")}</span>
          </p>
        ) : null}
        {billed ? (
          <section data-internal-bill className="grid gap-4 rounded-3xl border border-slate-200 p-4 dark:border-slate-800">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <FieldLabel hint="optional">Discount</FieldLabel>
                <div className="flex gap-2">
                  <select className="math-input w-24 shrink-0" value={discountType} onChange={(event) => setDiscountType(event.target.value as typeof discountType)} aria-label="Discount type">
                    <option value="">None</option>
                    <option value="FIXED">₹</option>
                    <option value="PERCENT">%</option>
                  </select>
                  <input className="math-input min-w-0 tabular-nums" inputMode="decimal" disabled={!discountType} value={discountValue} onChange={(event) => setDiscountValue(event.target.value)} aria-label="Discount amount" />
                </div>
              </div>
              <label className="block">
                <FieldLabel hint={bill?.invoiceDiscountPaise ? "required" : undefined}>Discount Reason</FieldLabel>
                <input className="math-input" disabled={!discountType} value={discountReason} maxLength={300} onChange={(event) => setDiscountReason(event.target.value)} placeholder={discountType ? "e.g. staff price" : ""} />
              </label>
            </div>
            {priced.error ? <InlineError error={priced.error} /> : bill ? (
              <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1.5 text-sm">
                {bill.lines.map((line) => (
                  <div key={line.feeItemId} className="contents">
                    <dt className="min-w-0 font-semibold text-slate-600 dark:text-slate-300">{line.quantity} × {items.find((item) => item.feeItemId === line.feeItemId)?.name} at {line.unitDisplay}</dt>
                    <dd className="text-right font-bold tabular-nums">{line.netDisplay}</dd>
                  </div>
                ))}
                {bill.invoiceDiscountPaise ? <><dt className="font-semibold text-slate-600 dark:text-slate-300">Discount</dt><dd className="text-right font-bold tabular-nums">− {bill.invoiceDiscountDisplay}</dd></> : null}
                <div className="col-span-2 flex items-baseline justify-between gap-4 border-t border-slate-200 pt-2 dark:border-slate-800">
                  <dt className="font-black text-slate-950 dark:text-white">Bill Total</dt>
                  <dd data-bill-total className="text-base font-black tabular-nums text-slate-950 dark:text-white">{bill.totalDisplay}</dd>
                </div>
                {bill.gstRatePercent ? <dt className="col-span-2 text-xs font-semibold text-slate-500 dark:text-slate-400">Includes {bill.gstRatePercent}% GST: taxable {bill.taxableDisplay}, CGST {bill.cgstDisplay}, SGST {bill.sgstDisplay}.</dt> : null}
              </dl>
            ) : <p className="text-sm font-semibold text-slate-500 dark:text-slate-400">Choose the items to see the bill.</p>}
            {bill && bill.totalPaise <= 0 ? <p role="alert" className="text-sm font-bold text-rose-700 dark:text-rose-300">The bill comes to zero. Choose Free instead, or lower the discount.</p> : null}
            <label className="block">
              <FieldLabel>Payment</FieldLabel>
              <select className="math-input" value={paidNow ? "NOW" : "LATER"} onChange={(event) => setPaidNow(event.target.value === "NOW")}>
                <option value="NOW">Paid Now, In Full</option>
                <option value="LATER">Pay Later</option>
              </select>
            </label>
            {paidNow ? <BillPaymentFields value={payment} notBefore={day} onChange={setPayment} /> : null}
          </section>
        ) : null}
        <label className="block">
          <FieldLabel hint={noteNeeded ? "required" : "optional"}>Note</FieldLabel>
          <input className="math-input" value={note} maxLength={300} onChange={(event) => setNote(event.target.value)} placeholder={noteNeeded ? "What is it for?" : "e.g. January training batch"} />
        </label>
        <InlineError error={mutation.error} />
      </div>
    </PaymentsDialog>
  );
}
