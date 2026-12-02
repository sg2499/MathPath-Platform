"use client";

// 2026-12-02: "Pay by UPI or bank transfer" on the student Fees tab and the
// parent pay link. The student's own UPI ID and bank account (Razorpay Smart
// Collect) with a QR for everything due. Money paid into them is recorded by
// itself, with a receipt, so there is nothing to send to the office.

import { Check, Copy, Landmark, QrCode } from "lucide-react";
import { useState } from "react";

import type { BankTransferBox } from "@/lib/api/fees";

function CopyValue({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div className="flex items-center justify-between gap-3 border-b border-slate-100 py-2 last:border-b-0 dark:border-slate-800">
      <div className="min-w-0">
        <p className="text-xs font-bold text-slate-500 dark:text-slate-400">{label}</p>
        <p className="break-all text-[13px] font-black tabular-nums text-slate-900 dark:text-white sm:text-sm">{value}</p>
      </div>
      {/* Icon only on a phone, so a long UPI ID keeps to one line. */}
      <button type="button" className="fees-btn fees-btn-quiet fees-btn-small shrink-0" onClick={() => void copy()} aria-label={`Copy ${label}`}>
        {copied ? <Check size={15} /> : <Copy size={15} />}
        <span className="hidden sm:inline">{copied ? "Copied" : "Copy"}</span>
      </button>
    </div>
  );
}

export function BankTransferCard({ box, studentName }: { box: BankTransferBox; studentName: string }) {
  return (
    <section className="rounded-[24px] border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-950/60 sm:p-5" aria-labelledby="bank-transfer-heading">
      <h3 id="bank-transfer-heading" className="flex items-center gap-2 text-base font-black text-slate-950 dark:text-white">
        <Landmark size={18} className="fees-accent-text" />Pay by UPI or bank transfer
      </h3>
      <p className="mt-1 text-sm font-semibold text-slate-600 dark:text-slate-300">
        Your payment is recorded by itself within a few minutes and the receipt shows here. No need to send a screenshot.
      </p>
      <div className="mt-4 grid gap-5 md:grid-cols-[auto_minmax(0,1fr)] md:items-start">
        {box.qr ? (
          <figure className="mx-auto grid justify-items-center gap-2 md:mx-0">
            {/* eslint-disable-next-line @next/next/no-img-element -- a data: URI made by the server */}
            <img src={box.qr} alt={`UPI QR code to pay ${box.dueDisplay}`} width={176} height={176} className="rounded-2xl border border-slate-200 bg-white p-2 dark:border-slate-700" />
            <figcaption className="flex items-center justify-center gap-1.5 text-center text-xs font-bold text-slate-500 dark:text-slate-400">
              <QrCode size={13} className="shrink-0" />Scan with any UPI app: {box.dueDisplay} filled in
            </figcaption>
          </figure>
        ) : null}
        <div className="min-w-0">
          {box.upiId ? <CopyValue label="UPI ID" value={box.upiId} /> : null}
          {box.accountNumber ? (
            <>
              {box.accountName ? <CopyValue label="Account name" value={box.accountName} /> : null}
              <CopyValue label="Account number" value={box.accountNumber} />
              {box.ifsc ? <CopyValue label={box.bankName ? `IFSC (${box.bankName})` : "IFSC"} value={box.ifsc} /> : null}
              <p className="mt-2 text-xs font-semibold text-slate-500 dark:text-slate-400">For NEFT, IMPS or RTGS from any bank.</p>
            </>
          ) : null}
        </div>
      </div>
      <p className="mt-4 rounded-2xl bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-600 dark:bg-slate-900 dark:text-slate-300">
        These details are only for {studentName}. Please do not use them for another child.
      </p>
    </section>
  );
}
