"use client";

// 2026-12-03: Give Back Held Money. Held money is money already received that
// is on no invoice (an invoice paid and then cancelled, or a parent paying the
// same invoice twice). Giving it back records how it was returned; the
// receipts it came from stay as they were received.
import { FieldLabel, InlineError, PaymentsDialog } from "@/components/payments/PaymentsUi";
import { REFUND_METHODS, refundHeldMoney } from "@/lib/api/payments";
import { FormatRupees } from "@/lib/paymentsMoney";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";

function TodayInIndia(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date());
}

function ParsePaise(raw: string): number | null {
  const text = raw.replace(/[,₹\s]/g, "");
  if (!text) return 0;
  if (!/^\d+(\.\d{1,2})?$/.test(text)) return null;
  const [whole, fraction = ""] = text.split(".");
  return Number(whole) * 100 + Number((fraction + "00").slice(0, 2));
}

export function RefundHeldDialog({
  open,
  onClose,
  studentId,
  studentName,
  heldPaise,
  onDone,
}: {
  open: boolean;
  onClose: () => void;
  studentId: string;
  studentName: string;
  heldPaise: number;
  onDone: (text: string) => void;
}) {
  const today = TodayInIndia();
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState("UPI");
  const [reference, setReference] = useState("");
  const [reason, setReason] = useState("");
  const [day, setDay] = useState(today);
  const [tried, setTried] = useState(false);

  useEffect(() => {
    if (!open) return;
    setAmount(heldPaise % 100 ? (heldPaise / 100).toFixed(2) : String(heldPaise / 100));
    setMethod("UPI");
    setReference("");
    setReason("");
    setDay(today);
    setTried(false);
    save.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, heldPaise]);

  const paise = ParsePaise(amount);
  const info = REFUND_METHODS.find((item) => item.value === method);
  const problems: string[] = [];
  if (paise === null || !paise) problems.push("Enter the amount given back.");
  else if (paise > heldPaise) problems.push(`Only ${FormatRupees(heldPaise)} is held for ${studentName}.`);
  if (info?.needsReference && !reference.trim()) problems.push(`Enter the ${info.label} reference of the refund.`);
  if (!reason.trim()) problems.push("Say why the money is given back.");
  if (!day || day > today) problems.push("The refund date cannot be in the future.");

  const save = useMutation({
    mutationFn: () => refundHeldMoney(studentId, { amountPaise: paise ?? 0, method, reference: reference.trim() || null, reason: reason.trim(), refundDate: day }),
    onSuccess: (result) => onDone(`${result.refundedDisplay} given back to ${studentName}.${result.heldLeftPaise ? ` ${result.heldLeftDisplay} is still held.` : ""}`),
  });

  return (
    <PaymentsDialog
      open={open}
      kicker="Give Back Held Money"
      title={studentName}
      onClose={() => { if (!save.isPending) onClose(); }}
      footer={
        <>
          <button type="button" className="math-button-secondary" disabled={save.isPending} onClick={onClose}>Cancel</button>
          <button
            type="button"
            className="math-button-primary"
            disabled={save.isPending}
            onClick={() => { setTried(true); if (!problems.length) save.mutate(); }}
          >
            {save.isPending ? <Loader2 size={17} className="animate-spin" /> : <CheckCircle2 size={17} />}
            {paise ? `Record Refund Of ${FormatRupees(paise)}` : "Record Refund"}
          </button>
        </>
      }
    >
      <div className="grid gap-4">
        <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">
          {FormatRupees(heldPaise)} is held for {studentName}: money received that is on no invoice. Record here how it was given back. The receipts stay as they were received.
        </p>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <FieldLabel>Amount Given Back (₹)</FieldLabel>
            <input className="math-input text-right tabular-nums" inputMode="decimal" value={amount} onChange={(event) => setAmount(event.target.value)} />
          </label>
          <label className="block">
            <FieldLabel>Refund Date</FieldLabel>
            <input type="date" className="math-input" value={day} max={today} onChange={(event) => setDay(event.target.value)} />
          </label>
          <label className="block">
            <FieldLabel>How</FieldLabel>
            <select className="math-input" value={method} onChange={(event) => setMethod(event.target.value)}>
              {REFUND_METHODS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
          </label>
          <label className="block">
            <FieldLabel hint={info?.needsReference ? "required" : "optional"}>Reference</FieldLabel>
            <input className="math-input" value={reference} onChange={(event) => setReference(event.target.value)} placeholder={method === "RAZORPAY" ? "Razorpay refund ID (rfnd_...)" : method === "CHEQUE" ? "Cheque number" : "UTR / transaction ID"} />
          </label>
          <label className="block sm:col-span-2">
            <FieldLabel hint="required, kept in the history">Why</FieldLabel>
            <input className="math-input" value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. paid twice, online and at the centre" />
          </label>
        </div>
        {tried && problems.length ? (
          <div role="alert" className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-bold text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-200">
            <ul className="grid gap-1">{problems.map((problem) => <li key={problem}>{problem}</li>)}</ul>
          </div>
        ) : null}
        <InlineError error={save.error} />
      </div>
    </PaymentsDialog>
  );
}
