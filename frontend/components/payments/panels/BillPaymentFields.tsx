"use client";

// 2026-12-29: how an internal bill was paid -- one method, in full.
import { FieldLabel } from "@/components/payments/PaymentsUi";
import { COUNTER_METHODS } from "@/lib/api/payments";
import { TodayInIndia } from "@/lib/paymentsDates";

export type BillPaymentState = { method: string; reference: string; date: string };

const NeedsReference = (method: string) => Boolean(COUNTER_METHODS.find((row) => row.value === method)?.needsReference);

export function billPaymentReady(value: BillPaymentState, notBefore: string): boolean {
  return Boolean(value.method && value.date >= notBefore && (!NeedsReference(value.method) || value.reference.trim()));
}

export function BillPaymentFields({ value, notBefore, onChange }: { value: BillPaymentState; notBefore: string; onChange: (next: BillPaymentState) => void }) {
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <label className="block">
        <FieldLabel>Paid With</FieldLabel>
        <select className="math-input" value={value.method} onChange={(event) => onChange({ ...value, method: event.target.value })}>
          {COUNTER_METHODS.map((row) => <option key={row.value} value={row.value}>{row.label}</option>)}
        </select>
      </label>
      <label className="block">
        <FieldLabel hint={NeedsReference(value.method) ? "required" : "optional"}>Reference</FieldLabel>
        <input className="math-input" value={value.reference} maxLength={120} onChange={(event) => onChange({ ...value, reference: event.target.value })} />
      </label>
      <label className="block">
        <FieldLabel>Paid On</FieldLabel>
        <input type="date" className="math-input" value={value.date} min={notBefore} max={TodayInIndia()} onChange={(event) => onChange({ ...value, date: event.target.value || TodayInIndia() })} />
      </label>
    </div>
  );
}
