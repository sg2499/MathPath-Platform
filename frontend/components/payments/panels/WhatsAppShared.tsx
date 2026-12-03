"use client";

// 2026-12-01: pieces shared by the five Payments > WhatsApp tabs
// (WhatsAppPanels.tsx and WhatsAppTemplatePanels.tsx). 2026-12-03: sub-tabs
// inside a tab (Settings, Automatic Messages, Message Log).

import { useQuery } from "@tanstack/react-query";
import { FileText, Link2, Loader2, MessageCircle } from "lucide-react";
import { useCallback, useState, type ReactNode } from "react";

import { getWhatsAppSettings, type WhatsAppTemplate } from "@/lib/api/whatsapp";

export const KEY = ["admin", "payments", "whatsapp"] as const;

export function useWhatsAppSettings(enabled = true) {
  return useQuery({ queryKey: [...KEY, "settings"], queryFn: getWhatsAppSettings, enabled });
}

export function formatPhone(value: string | null | undefined): string {
  if (!value) return "—";
  const match = /^\+91(\d{5})(\d{5})$/.exec(value);
  return match ? `+91 ${match[1]} ${match[2]}` : value;
}

export function Switch({ on, disabled, label, onToggle, busy }: { on: boolean; disabled?: boolean; label: string; onToggle: () => void; busy?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      disabled={disabled || busy}
      onClick={onToggle}
      className={`relative inline-flex h-8 w-14 shrink-0 items-center rounded-full transition focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-200 disabled:cursor-not-allowed disabled:opacity-50 dark:focus-visible:ring-blue-900 ${
        on ? "bg-emerald-600" : "bg-slate-300 dark:bg-slate-700"
      }`}
    >
      <span className={`inline-grid h-6 w-6 place-items-center rounded-full bg-white shadow transition ${on ? "translate-x-7" : "translate-x-1"}`}>
        {busy ? <Loader2 size={13} className="animate-spin text-slate-500" /> : null}
      </span>
    </button>
  );
}

/** The page heading of each WhatsApp tab, with up to three numbers. */
export function Hero({ title, subtitle, children }: { title: string; subtitle: string; children?: ReactNode }) {
  return (
    <section className="math-hero math-slide-up">
      <div className="relative z-10 flex flex-col gap-6 xl:flex-row xl:items-end xl:justify-between">
        <div className="min-w-0">
          <p className="math-block-header"><MessageCircle size={14} />WhatsApp</p>
          <h1 className="math-title">{title}</h1>
          <p className="math-subtitle max-w-3xl">{subtitle}</p>
        </div>
        {children ? <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-3 xl:shrink-0">{children}</div> : null}
      </div>
    </section>
  );
}

/** One card of a tab: a heading, a line on what it is for, optional buttons, then its content. */
export function Panel({
  icon, kicker, title, description, actions, children, id,
}: {
  icon: ReactNode;
  kicker: string;
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  id?: string;
}) {
  return (
    <section id={id} className="mt-6 math-card p-5 sm:p-6">
      <header className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="min-w-0">
          <p className="math-block-header">{icon}{kicker}</p>
          <h2 className="text-xl font-black text-slate-950 dark:text-white sm:text-2xl">{title}</h2>
          {description ? <p className="mt-1 max-w-3xl text-sm font-semibold text-slate-600 dark:text-slate-300">{description}</p> : null}
        </div>
        {actions ? <div className="flex shrink-0 flex-wrap gap-2">{actions}</div> : null}
      </header>
      {children ? <div className="mt-5">{children}</div> : null}
    </section>
  );
}

export type SubTab<T extends string> = { key: T; label: string; icon: ReactNode; count?: number | string; flag?: boolean };

/** The sub-tab inside a WhatsApp tab, kept in the address as ?view= so a
 * link can open it (for example the Message Log's failed messages). */
export function useSubTab<T extends string>(keys: readonly T[], fallback: T): [T, (key: T) => void] {
  const [value, setValue] = useState<T>(() => {
    if (typeof window === "undefined") return fallback;
    const fromUrl = new URLSearchParams(window.location.search).get("view");
    return (keys as readonly string[]).includes(fromUrl ?? "") ? (fromUrl as T) : fallback;
  });
  const choose = useCallback((key: T) => {
    setValue(key);
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    params.set("view", key);
    window.history.replaceState(null, "", `${window.location.pathname}?${params.toString()}`);
  }, []);
  return [value, choose];
}

/** A row of sub-tabs: icon, name and, where useful, a count. Wraps to a grid on a phone. */
export function SubTabs<T extends string>({ label, tabs, value, onChange }: { label: string; tabs: SubTab<T>[]; value: T; onChange: (key: T) => void }) {
  return (
    <div role="tablist" aria-label={label} className="mt-6 flex flex-wrap gap-2 rounded-3xl border border-slate-200 bg-white/70 p-1.5 dark:border-slate-800 dark:bg-slate-950/50">
      {tabs.map((tab) => {
        const active = tab.key === value;
        return (
          <button
            key={tab.key}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(tab.key)}
            className={`inline-flex min-h-[2.5rem] flex-1 basis-[9.5rem] items-center justify-center gap-2 whitespace-nowrap rounded-2xl px-3.5 py-2 text-sm font-black transition focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-200 dark:focus-visible:ring-blue-900 sm:flex-none sm:basis-auto ${
              active
                ? "bg-slate-900 text-white shadow-sm dark:bg-white dark:text-slate-950"
                : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-900"
            }`}
          >
            <span className="shrink-0">{tab.icon}</span>
            <span>{tab.label}</span>
            {tab.count !== undefined ? (
              <span className={`rounded-full px-2 py-0.5 text-xs tabular-nums ${active ? "bg-white/20 dark:bg-slate-900/10" : "bg-slate-100 text-slate-500 dark:bg-slate-900 dark:text-slate-400"}`}>{tab.count}</span>
            ) : null}
            {tab.flag ? <span className="h-2 w-2 shrink-0 rounded-full bg-amber-500" aria-label="needs attention" /> : null}
          </button>
        );
      })}
    </div>
  );
}

export function EmptyNote({ children }: { children: ReactNode }) {
  return <p className="rounded-2xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm font-semibold text-slate-500 dark:border-slate-800 dark:text-slate-400">{children}</p>;
}

export function Notice({ tone = "emerald", children }: { tone?: "emerald" | "amber"; children: ReactNode }) {
  const style = tone === "amber"
    ? "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200"
    : "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200";
  return <p role="status" className={`rounded-2xl border px-4 py-3 text-sm font-bold ${style}`}>{children}</p>;
}

const STATUS_STYLE: Record<string, { label: string; className: string }> = {
  APPROVED: { label: "Approved", className: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-200" },
  PENDING: { label: "In Review", className: "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200" },
  IN_APPEAL: { label: "In Appeal", className: "bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200" },
  REJECTED: { label: "Rejected", className: "bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-200" },
  PAUSED: { label: "Paused By Meta", className: "bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-200" },
  DISABLED: { label: "Disabled By Meta", className: "bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-200" },
  NOT_SUBMITTED: { label: "Not Sent For Review", className: "bg-slate-100 text-slate-600 dark:bg-slate-900 dark:text-slate-300" },
};

export function TemplateStatusPill({ status }: { status: string }) {
  const style = STATUS_STYLE[status] ?? { label: status, className: STATUS_STYLE.NOT_SUBMITTED.className };
  return <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-black ${style.className}`}>{style.label}</span>;
}

/** The message as a parent sees it in WhatsApp. */
export function Bubble({ item }: { item: Pick<WhatsAppTemplate, "document" | "preview" | "footer" | "button"> }) {
  return (
    <div className="max-w-xl rounded-2xl rounded-tl-md border border-emerald-100 bg-[#e7fbe0] p-3 text-[13px] leading-relaxed text-slate-900 shadow-sm dark:border-emerald-900/50 dark:bg-emerald-950/40 dark:text-emerald-50">
      {item.document ? (
        <div className="mb-2 flex items-center gap-2 rounded-xl bg-white/80 px-3 py-2 text-xs font-black text-slate-700 dark:bg-slate-900/60 dark:text-slate-200"><FileText size={15} className="text-rose-600" />{item.document}</div>
      ) : null}
      <p className="whitespace-pre-line font-medium">{item.preview}</p>
      {item.footer ? <p className="mt-2 text-[11px] font-semibold text-slate-500 dark:text-emerald-200/70">{item.footer}</p> : null}
      {item.button ? (
        <div className="mt-2 flex items-center justify-center gap-1.5 border-t border-emerald-200/80 pt-2 text-sm font-black text-sky-700 dark:border-emerald-900/60 dark:text-sky-300"><Link2 size={14} />{item.button}</div>
      ) : null}
    </div>
  );
}
