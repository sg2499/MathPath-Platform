"use client";

// 2026-12-02: the student's own bank account and UPI ID on Collections >
// Student Fees, so the office can read them out to a parent. Payments into
// them are recorded by themselves as Bank Transfer.

import { Landmark } from "lucide-react";

import type { BankTransferAccount } from "@/lib/api/payments";

export function BankTransferAccountCard({ account }: { account: BankTransferAccount | null }) {
  if (!account) return null;
  const rows: [string, string | null][] = [
    ["UPI ID", account.upiId],
    ["Account number", account.accountNumber],
    ["IFSC", account.ifsc ? `${account.ifsc}${account.bankName ? ` · ${account.bankName}` : ""}` : null],
    ["Account name", account.accountName],
  ];
  return (
    <div className="mt-5 min-w-0 rounded-2xl border border-slate-200 bg-white/70 p-4 dark:border-slate-800 dark:bg-slate-950/50">
      <div className="flex min-w-0 items-start gap-3">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-indigo-50 text-indigo-700 dark:bg-indigo-950/40 dark:text-indigo-200"><Landmark size={18} /></span>
        <div className="min-w-0 flex-1">
          <p className="font-black text-slate-950 dark:text-white">UPI And Bank Transfer</p>
          <p className="text-sm font-semibold text-slate-600 dark:text-slate-300">
            This student&apos;s own account. Payments into it are recorded by themselves as Bank Transfer.{account.keyMode === "TEST" ? " Test account: no real money." : ""}
          </p>
          <dl className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {rows.filter(([, value]) => value).map(([label, value]) => (
              <div key={label} className="min-w-0">
                <dt className="text-xs font-bold text-slate-500 dark:text-slate-400">{label}</dt>
                <dd className="break-all text-sm font-black tabular-nums text-slate-900 dark:text-white">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </div>
  );
}
