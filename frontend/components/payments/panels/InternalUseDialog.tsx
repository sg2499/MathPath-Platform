"use client";

// 2026-12-29 (Shailesh: "teachers coming in for abacus training ... or any
// other internal reasons"): stock given out without a student invoice.
import { FieldLabel, InlineError, PaymentsDialog } from "@/components/payments/PaymentsUi";
import { INTERNAL_PURPOSE_LABELS, recordInternalUse, type InternalPurpose, type InternalUseEntry, type StockItemRow } from "@/lib/api/billing";
import { NewKey, TodayInIndia } from "@/lib/paymentsDates";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Loader2, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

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
  const change = (lineKey: number, patch: Partial<Line>) => setLines((rows) => rows.map((row) => (row.key === lineKey ? { ...row, ...patch } : row)));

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
  const ready = Boolean(givenTo.trim() && centreId && chosen.length && !short.length && (!noteNeeded || note.trim()));

  const mutation = useMutation({
    mutationFn: () =>
      recordInternalUse({
        idempotencyKey: key,
        givenTo: givenTo.trim(),
        purpose,
        centreId,
        date: day,
        note: note.trim() || undefined,
        lines: chosen.map((line) => ({ feeItemId: line.feeItemId, quantity: Number(line.quantity) })),
      }),
    onSuccess: (entry) => {
      queryClient.invalidateQueries({ queryKey: ["admin", "payments", "inventory"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "payments", "audit"] });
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
            {mutation.isPending ? <Loader2 size={17} className="animate-spin" /> : <CheckCircle2 size={17} />}Take Out Of Stock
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
            <input type="date" className="math-input" value={day} max={TodayInIndia()} onChange={(event) => setDay(event.target.value || TodayInIndia())} />
          </label>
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
        <label className="block">
          <FieldLabel hint={noteNeeded ? "required" : "optional"}>Note</FieldLabel>
          <input className="math-input" value={note} maxLength={300} onChange={(event) => setNote(event.target.value)} placeholder={noteNeeded ? "What is it for?" : "e.g. January training batch"} />
        </label>
        <InlineError error={mutation.error} />
      </div>
    </PaymentsDialog>
  );
}
