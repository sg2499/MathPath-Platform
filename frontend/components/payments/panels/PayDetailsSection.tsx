"use client";

// 2026-12-02: Payment Settings > Business Details > UPI And Bank Details.
// The business's own UPI ID and bank account. While switched on, every unpaid
// invoice carries a UPI QR with its balance and invoice number filled in,
// and the student Fees page and parent pay links show the same details. The
// office confirms each payment in Collections > UPI And Bank Payments.

import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, Landmark, Loader2, QrCode, Save } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Switch } from "@/components/payments/panels/OnlineSettingsPanel";
import { FieldError, FieldLabel, InlineError, PaymentsDialog } from "@/components/payments/PaymentsUi";
import { updateBusinessProfile, type BusinessProfile } from "@/lib/api/payments";

type PayForm = Record<"upiId" | "bankAccountName" | "bankAccountNumber" | "bankIfsc" | "bankBranch", string>;

const UPI_PATTERN = /^[a-z0-9][a-z0-9._-]{1,99}@[a-z][a-z0-9.]{1,30}$/;
const IFSC_PATTERN = /^[A-Z]{4}0[A-Z0-9]{6}$/;

function ToForm(business: BusinessProfile): PayForm {
  return {
    upiId: business.upiId ?? "",
    bankAccountName: business.bankAccountName ?? "",
    bankAccountNumber: business.bankAccountNumber ?? "",
    bankIfsc: business.bankIfsc ?? "",
    bankBranch: business.bankBranch ?? "",
  };
}

function Problems(form: PayForm) {
  const upi = form.upiId.replace(/\s+/g, "").toLowerCase();
  const number = form.bankAccountNumber.replace(/[\s-]+/g, "");
  const ifsc = form.bankIfsc.replace(/\s+/g, "").toUpperCase();
  const bank = [form.bankAccountName.trim(), number, ifsc];
  return {
    upiId: upi && !UPI_PATTERN.test(upi) ? "Written like name@bank, for example mathpath@ybl." : null,
    bankAccountNumber: number && !/^\d{9,18}$/.test(number) ? "9 to 18 digits." : null,
    bankIfsc: ifsc && !IFSC_PATTERN.test(ifsc) ? "11 characters, for example SBIN0009985." : null,
    bank: bank.some(Boolean) && !bank.every(Boolean) ? "Enter the account name, number and IFSC together." : null,
    hasSomething: Boolean(upi) || bank.every(Boolean),
  };
}

export function PayDetailsSection({ business, previewQr, onSaved }: { business: BusinessProfile; previewQr: string | null; onSaved: () => void }) {
  const [form, setForm] = useState<PayForm>(() => ToForm(business));
  const [savedNote, setSavedNote] = useState(false);
  const [confirmOn, setConfirmOn] = useState(false);
  useEffect(() => setForm(ToForm(business)), [business]);
  const original = ToForm(business);
  const dirty = (Object.keys(form) as (keyof PayForm)[]).some((key) => form[key].trim() !== original[key].trim());
  const problems = Problems(form);
  const blocked = Boolean(problems.upiId || problems.bankAccountNumber || problems.bankIfsc || problems.bank);
  const savedProblems = Problems(original);

  const save = useMutation({
    mutationFn: () => updateBusinessProfile(form),
    onSuccess: () => {
      setSavedNote(true);
      onSaved();
    },
  });
  const toggle = useMutation({
    mutationFn: (on: boolean) => updateBusinessProfile({ payDetailsEnabled: on }),
    onSuccess: () => {
      setConfirmOn(false);
      onSaved();
    },
  });
  const set = (key: keyof PayForm, value: string) => {
    setSavedNote(false);
    setForm((current) => ({ ...current, [key]: value }));
  };
  const enabled = business.payDetailsEnabled;

  return (
    <section className="mt-6 math-card p-5 sm:p-6" aria-labelledby="pay-details-title">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="math-block-header"><Landmark size={14} />UPI And Bank Details</p>
          <h2 id="pay-details-title" className="text-2xl font-black text-slate-950 dark:text-white">Pay By UPI Or Bank Transfer</h2>
          <p className="mt-1 max-w-3xl text-sm font-semibold text-slate-600 dark:text-slate-300">
            Printed on every unpaid invoice with a UPI QR for its balance and invoice number, and shown on the Fees page and pay links. When a parent pays this way, confirm it in{" "}
            <Link href="/admin/payments/collections?tab=upi-bank" className="font-black text-blue-700 underline-offset-2 hover:underline dark:text-blue-300">Collections › UPI And Bank Payments</Link>.
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-3 rounded-2xl border border-slate-200 px-4 py-3 dark:border-slate-800">
          <div>
            <p className="text-sm font-black text-slate-900 dark:text-white">Show On Invoices</p>
            <p className={`text-xs font-bold ${enabled ? "text-emerald-700 dark:text-emerald-300" : "text-slate-500 dark:text-slate-400"}`}>{enabled ? "On" : "Off"}</p>
          </div>
          <Switch
            on={enabled}
            label="Show UPI and bank details on invoices"
            busy={toggle.isPending}
            disabled={!enabled && (dirty || !savedProblems.hasSomething)}
            onToggle={() => (enabled ? toggle.mutate(false) : setConfirmOn(true))}
          />
        </div>
      </div>
      {!enabled && !savedProblems.hasSomething ? (
        <p className="mt-3 text-xs font-bold text-slate-500 dark:text-slate-400">Save the UPI ID or the bank account first, then switch this on.</p>
      ) : null}
      {toggle.error && !confirmOn ? <div className="mt-3"><InlineError error={toggle.error} /></div> : null}

      <div className="mt-5 grid gap-6 xl:grid-cols-[minmax(0,1fr)_300px]">
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={(event) => { event.preventDefault(); if (!blocked) save.mutate(); }}>
          <label className="block sm:col-span-2">
            <FieldLabel hint="as on your PhonePe or bank QR">UPI ID</FieldLabel>
            <input className="math-input lowercase" autoComplete="off" spellCheck={false} placeholder="name@ybl" value={form.upiId} onChange={(event) => set("upiId", event.target.value)} />
            <FieldError message={problems.upiId} />
          </label>
          <label className="block">
            <FieldLabel>Account Name</FieldLabel>
            <input className="math-input" autoComplete="off" value={form.bankAccountName} onChange={(event) => set("bankAccountName", event.target.value)} />
          </label>
          <label className="block">
            <FieldLabel>Account Number</FieldLabel>
            <input className="math-input tabular-nums" inputMode="numeric" autoComplete="off" value={form.bankAccountNumber} onChange={(event) => set("bankAccountNumber", event.target.value)} />
            <FieldError message={problems.bankAccountNumber} />
          </label>
          <label className="block">
            <FieldLabel>IFSC</FieldLabel>
            <input className="math-input uppercase tracking-wider" maxLength={11} autoComplete="off" value={form.bankIfsc} onChange={(event) => set("bankIfsc", event.target.value.toUpperCase())} />
            <FieldError message={problems.bankIfsc} />
          </label>
          <label className="block">
            <FieldLabel hint="optional">Bank And Branch</FieldLabel>
            <input className="math-input" autoComplete="off" placeholder="State Bank of India, Salt Lake, Kolkata" value={form.bankBranch} onChange={(event) => set("bankBranch", event.target.value)} />
          </label>
          {problems.bank ? <div className="sm:col-span-2"><FieldError message={problems.bank} /></div> : null}
          <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
            <button type="submit" className="math-button-primary" disabled={!dirty || save.isPending || blocked}>
              <Save size={16} /> {save.isPending ? "Saving..." : "Save UPI And Bank Details"}
            </button>
            {dirty ? (
              <button type="button" className="math-button-secondary" onClick={() => setForm(original)}>Undo Changes</button>
            ) : savedNote ? (
              <span role="status" className="flex items-center gap-1 text-sm font-bold text-emerald-700 dark:text-emerald-300"><CheckCircle2 size={15} />Saved</span>
            ) : null}
          </div>
          <div className="sm:col-span-2"><InlineError error={save.error} /></div>
        </form>

        <aside aria-label="Check The QR" className="self-start rounded-3xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950">
          <p className="flex items-center gap-1.5 text-sm font-black text-slate-900 dark:text-white"><QrCode size={15} />Check The QR</p>
          {previewQr && !dirty ? (
            <>
              {/* eslint-disable-next-line @next/next/no-img-element -- a data: URI made by the server */}
              <img src={previewQr} alt="Test UPI QR for ₹1" width={168} height={168} className="mx-auto mt-3 rounded-2xl border border-slate-200 bg-white p-2 dark:border-slate-700" />
              <p className="mt-3 text-xs font-semibold leading-5 text-slate-600 dark:text-slate-300">
                Scan it with your phone. It should open your account with ₹1 filled in. Check the name, then go back without paying.
              </p>
            </>
          ) : (
            <p className="mt-2 text-xs font-semibold leading-5 text-slate-600 dark:text-slate-300">
              {dirty ? "Save first, then scan the test QR here to check it opens your account." : "Save a UPI ID to see a test QR here."}
            </p>
          )}
        </aside>
      </div>

      <PaymentsDialog
        open={confirmOn}
        title="Show UPI and bank details on invoices?"
        onClose={() => setConfirmOn(false)}
        footer={
          <>
            <button type="button" className="math-button-secondary" onClick={() => setConfirmOn(false)}>Cancel</button>
            <button type="button" className="math-button-primary" disabled={toggle.isPending} onClick={() => toggle.mutate(true)}>
              {toggle.isPending ? <Loader2 size={17} className="animate-spin" /> : null}Switch On
            </button>
          </>
        }
      >
        <div className="grid gap-3 text-sm font-semibold text-slate-700 dark:text-slate-200">
          <p>Every unpaid invoice PDF, the student Fees page and pay links will show these details straight away:</p>
          <ul className="grid gap-1 rounded-2xl bg-slate-50 px-4 py-3 font-bold dark:bg-slate-900">
            {business.upiId ? <li>UPI ID: {business.upiId}</li> : null}
            {business.bankAccountNumber ? <li>Account: {business.bankAccountName}, {business.bankAccountNumber}, {business.bankIfsc}</li> : null}
          </ul>
          <p>Payments made this way are not recorded by themselves. Confirm them in Collections › UPI And Bank Payments.</p>
          <InlineError error={toggle.error} />
        </div>
      </PaymentsDialog>
    </section>
  );
}
