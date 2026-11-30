"use client";

// 2026-11-30 (Shailesh: templates "can be changed later or new templates ...
// added later ... this functionality also has to be there on the platform").
// Payments > WhatsApp > Templates:
//   * TemplateEditorDialog: Edit Wording of any template, or write a New
//     Template (Utility / Marketing). Meta reviews every change; an approved
//     template may be edited once a day and 10 times in 30 days.
//   * SendTemplateDialog: send a template made here, by hand, to everyone,
//     a centre, a batch or chosen students (only parents with consent).

import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertTriangle, Check, Clock3, FileText, Link2, Loader2, Plus, Search, Send, Users, X } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { FieldLabel, InlineError, PaymentsDialog } from "@/components/payments/PaymentsUi";
import { listInvoiceStudentOptions } from "@/lib/api/payments";
import {
  createWhatsAppTemplate, editWhatsAppTemplate, getWhatsAppAudience, previewWhatsAppSend, sendWhatsAppTemplate,
  type Audience, type WhatsAppTemplate, type WhatsAppTemplates,
} from "@/lib/api/whatsapp";
import { formatMathPathDateTime } from "@/lib/date";

const FIELD = /\{\{(\w+)\}\}/g;
const FIELD_NAME = /^[a-z][a-z0-9_]{0,39}$/;
const MAX_BODY = 1024;

function bodyFields(body: string): string[] {
  return Array.from(new Set(Array.from(body.matchAll(FIELD), (match) => match[1])));
}

function render(body: string, values: Record<string, string>): string {
  return body.replace(FIELD, (_, name: string) => values[name] || `[${name}]`);
}

/** The same checks the server makes (it has the last word), shown while typing. */
function wordingProblems(body: string, allowed: string[] | null, examples: Record<string, string>): string[] {
  const problems: string[] = [];
  if (!body.trim()) return ["Write the message."];
  if (body.length > MAX_BODY) problems.push(`The message is ${body.length.toLocaleString("en-IN")} characters; WhatsApp allows ${MAX_BODY.toLocaleString("en-IN")}.`);
  if (body.includes("\n\n\n")) problems.push("Leave at most one empty line between paragraphs.");
  const stray = body.replace(FIELD, "");
  if (stray.includes("{{") || stray.includes("}}")) problems.push("A field is written wrongly: use two curly brackets around a name, like {{student_name}}.");
  const fields = bodyFields(body);
  for (const name of fields) {
    if (!FIELD_NAME.test(name)) problems.push(`{{${name}}}: field names are small letters, digits and underscores, starting with a letter.`);
    else if (allowed && !allowed.includes(name)) problems.push(`{{${name}}} is not a detail the platform fills in for this message.`);
    else if (!(examples[name] ?? "").trim()) problems.push(`Give an example for {{${name}}}: Meta reviews the message with it.`);
  }
  const matches = Array.from(body.matchAll(FIELD));
  if (matches.length) {
    const before = body.slice(0, matches[0].index ?? 0);
    const last = matches[matches.length - 1];
    const after = body.slice((last.index ?? 0) + last[0].length);
    if (!/[A-Za-z0-9]/.test(before) || !/[A-Za-z0-9]/.test(after)) {
      problems.push("Meta refuses a message that starts or ends with a field: add words before the first field and after the last one.");
    }
  }
  return problems;
}

function PreviewBubble({ text, footer, document, button }: { text: string; footer: string; document?: string | null; button?: string | null }) {
  return (
    <div className="max-w-xl rounded-2xl rounded-tl-md border border-emerald-100 bg-[#e7fbe0] p-3 text-[13px] leading-relaxed text-slate-900 shadow-sm dark:border-emerald-900/50 dark:bg-emerald-950/40 dark:text-emerald-50">
      {document ? <div className="mb-2 flex items-center gap-2 rounded-xl bg-white/80 px-3 py-2 text-xs font-black text-slate-700 dark:bg-slate-900/60 dark:text-slate-200"><FileText size={15} className="text-rose-600" />{document}</div> : null}
      <p className="whitespace-pre-line break-words font-medium">{text}</p>
      {footer ? <p className="mt-2 text-[11px] font-semibold text-slate-500 dark:text-emerald-200/70">{footer}</p> : null}
      {button ? <div className="mt-2 flex items-center justify-center gap-1.5 border-t border-emerald-200/80 pt-2 text-sm font-black text-sky-700 dark:border-emerald-900/60 dark:text-sky-300"><Link2 size={14} />{button}</div> : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Edit wording / new template
// ---------------------------------------------------------------------------

export function TemplateEditorDialog({
  open, item, data, onClose, onSaved,
}: {
  open: boolean;
  item: WhatsAppTemplate | null; // null: a new template
  data: WhatsAppTemplates;
  onClose: () => void;
  onSaved: (data: WhatsAppTemplates, message: string) => void;
}) {
  const isNew = item === null;
  const builtIn = Boolean(item && !item.custom);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<"UTILITY" | "MARKETING">("UTILITY");
  const [body, setBody] = useState("");
  const [footer, setFooter] = useState("");
  const [button, setButton] = useState("");
  const [examples, setExamples] = useState<Record<string, string>>({});
  const [newField, setNewField] = useState("");
  const textRef = useRef<HTMLTextAreaElement>(null);
  // Where the cursor goes after a field is put in: set right after React
  // writes the new text, so typing carries on in the right place.
  const pendingCursor = useRef<number | null>(null);
  useLayoutEffect(() => {
    const element = textRef.current;
    if (element && pendingCursor.current !== null) {
      element.focus();
      element.setSelectionRange(pendingCursor.current, pendingCursor.current);
      pendingCursor.current = null;
    }
  }, [body]);

  useEffect(() => {
    if (!open) return;
    setTitle(item?.title ?? "");
    setCategory(item?.category === "MARKETING" ? "MARKETING" : "UTILITY");
    setBody(item?.body ?? "Dear Parent,\n");
    setFooter(item ? item.footer : "MathPath · Ace with Abacus");
    setButton(item?.button ?? "");
    setExamples(Object.fromEntries((item?.fields ?? []).map((field) => [field.name, field.example])));
    setNewField("");
  }, [open, item]);

  const autoFields = data.autoFields;
  const chips = builtIn
    ? item!.fields
    : [...autoFields.map((field) => ({ ...field, auto: true })), ...bodyFields(body).filter((name) => !autoFields.some((field) => field.name === name)).map((name) => ({ name, label: name.replace(/_/g, " "), example: examples[name] ?? "", auto: false }))];
  const allExamples: Record<string, string> = {
    ...Object.fromEntries(autoFields.map((field) => [field.name, field.example])),
    ...(builtIn ? Object.fromEntries(item!.fields.map((field) => [field.name, field.example])) : {}),
    ...examples,
  };
  const ownFields = builtIn ? [] : bodyFields(body).filter((name) => !autoFields.some((field) => field.name === name));
  const problems = wordingProblems(body, builtIn ? item!.allowedFields : null, allExamples);
  if (isNew && !title.trim()) problems.unshift("Give the template a name.");
  if (footer.length > 60) problems.push(`The footer is ${footer.length} characters; WhatsApp allows 60.`);
  if (item?.button && !button.trim()) problems.push("Write the button text.");
  if (button.length > 25) problems.push(`The button text is ${button.length} characters; WhatsApp allows 25.`);
  const unchanged = Boolean(item) && body === item!.body && footer === item!.footer && (!item!.button || button === item!.button)
    && (builtIn || ownFields.every((name) => (examples[name] ?? "") === (item!.fields.find((field) => field.name === name)?.example ?? "")));
  const goesToMeta = Boolean(item) && ["APPROVED", "REJECTED", "PAUSED"].includes(item!.status);

  const save = useMutation({
    mutationFn: async () => {
      const ownExamples = Object.fromEntries(ownFields.map((name) => [name, (examples[name] ?? "").trim()]));
      if (isNew) {
        const result = await createWhatsAppTemplate({ title: title.trim(), category, body, footer, examples: ownExamples });
        return { result, message: `“${title.trim()}” went to Meta for review. Once approved, send it from Your Own Templates.` };
      }
      const result = await editWhatsAppTemplate(item!.name, { body, footer, buttonText: item!.button ? button : null, examples: builtIn ? undefined : ownExamples });
      return { result, message: goesToMeta ? `The new wording of “${item!.title}” went to Meta for review. Its messages wait until Meta approves it (usually minutes).` : `The wording of “${item!.title}” is saved.` };
    },
    onSuccess: ({ result, message }) => onSaved(result, message),
  });

  const insert = (name: string) => {
    const element = textRef.current;
    const token = `{{${name}}}`;
    const start = element?.selectionStart ?? body.length;
    const end = element?.selectionEnd ?? body.length;
    pendingCursor.current = start + token.length;
    setBody(body.slice(0, start) + token + body.slice(end));
  };

  const addField = () => {
    const name = newField.trim().toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/^_+|_+$/g, "");
    if (!FIELD_NAME.test(name)) return;
    insert(name);
    setNewField("");
  };

  const rate = category === "MARKETING" ? data.marketingRatePerMessage : data.ratePerMessage;

  return (
    <PaymentsDialog
      open={open}
      title={isNew ? "New Template" : `Edit Wording: ${item?.title ?? ""}`}
      kicker={isNew ? "Meta reviews it before it can be sent" : goesToMeta ? "Meta reviews the new wording" : "Saved here until it is sent for review"}
      onClose={onClose}
      wide
      footer={
        <>
          <button type="button" className="math-button-secondary" onClick={onClose}>Cancel</button>
          <button type="button" className="math-button-primary" disabled={save.isPending || problems.length > 0 || unchanged} onClick={() => save.mutate()}>
            {save.isPending ? <Loader2 size={17} className="animate-spin" /> : isNew || goesToMeta ? <Send size={17} /> : <Check size={17} />}
            {isNew ? "Send For Review" : goesToMeta ? "Send New Wording For Review" : "Save Wording"}
          </button>
        </>
      }
    >
      <div className="grid gap-5 text-sm font-semibold text-slate-700 dark:text-slate-200 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.9fr)]">
        <div className="grid min-w-0 content-start gap-4">
          {isNew ? (
            <>
              <label className="min-w-0">
                <FieldLabel hint="For you; parents don't see it">Template Name</FieldLabel>
                <input className="math-input" value={title} maxLength={80} onChange={(event) => setTitle(event.target.value)} placeholder="Holiday notice" />
              </label>
              <fieldset className="grid gap-2">
                <legend className="mb-1.5 text-sm font-black text-slate-700 dark:text-slate-200">Kind Of Message</legend>
                {(["UTILITY", "MARKETING"] as const).map((value) => (
                  <label key={value} className={`flex cursor-pointer items-start gap-3 rounded-2xl border p-3 ${category === value ? "border-blue-400 bg-blue-50/60 dark:border-blue-700 dark:bg-blue-950/30" : "border-slate-200 dark:border-slate-800"}`}>
                    <input type="radio" name="category" className="mt-1" checked={category === value} onChange={() => setCategory(value)} />
                    <span>
                      <span className="block font-black text-slate-900 dark:text-white">{value === "UTILITY" ? "Utility" : "Marketing"} <span className="font-bold text-slate-500">· ₹{value === "UTILITY" ? data.ratePerMessage : data.marketingRatePerMessage} a message + GST</span></span>
                      <span className="block text-xs font-semibold text-slate-500">
                        {value === "UTILITY" ? "Information about the student's classes, fees or schedule (holidays, timing changes). Meta may move it to Marketing if it reads like a promotion." : "Offers, new courses, events and anything promotional. Parents can turn these off in WhatsApp."}
                      </span>
                    </span>
                  </label>
                ))}
              </fieldset>
            </>
          ) : null}

          <label className="min-w-0">
            <FieldLabel hint={`${body.length.toLocaleString("en-IN")} / ${MAX_BODY.toLocaleString("en-IN")}`}>Message</FieldLabel>
            <textarea ref={textRef} className="math-input min-h-[220px] font-medium leading-relaxed" value={body} onChange={(event) => setBody(event.target.value)} />
          </label>

          <div>
            <p className="mb-1.5 text-sm font-black text-slate-700 dark:text-slate-200">{builtIn ? "Details The Platform Fills In" : "Fields"}</p>
            <div className="flex flex-wrap gap-1.5">
              {chips.map((field) => (
                <button key={field.name} type="button" onClick={() => insert(field.name)} title={`Insert {{${field.name}}} (e.g. ${allExamples[field.name] || "…"})`}
                  className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-black text-slate-700 hover:bg-slate-200 dark:bg-slate-900 dark:text-slate-200">
                  <Plus size={11} />{field.label}
                </button>
              ))}
            </div>
            {!builtIn ? (
              <div className="mt-2 flex gap-2">
                <input className="math-input h-10 min-w-0 flex-1 text-sm" value={newField} onChange={(event) => setNewField(event.target.value)} placeholder="Your own field, e.g. holiday_date"
                  onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); addField(); } }} aria-label="Your own field name" />
                <button type="button" className="math-button-secondary h-10" onClick={addField} disabled={!newField.trim()}><Plus size={15} />Add Field</button>
              </div>
            ) : null}
            <p className="mt-1.5 text-xs font-semibold text-slate-500">
              {builtIn ? "Click a detail to put it where the cursor is." : "Student's name, ID and the centre phone are filled in for each student. Your own fields are typed once when you send."}
            </p>
          </div>

          {ownFields.length ? (
            <div className="grid gap-2">
              <p className="text-sm font-black text-slate-700 dark:text-slate-200">Examples For Meta&apos;s Review</p>
              {ownFields.map((name) => (
                <label key={name} className="grid gap-1 sm:grid-cols-[10rem_minmax(0,1fr)] sm:items-center">
                  <span className="text-xs font-black text-slate-500">{`{{${name}}}`}</span>
                  <input className="math-input h-10 text-sm" value={examples[name] ?? ""} onChange={(event) => setExamples({ ...examples, [name]: event.target.value })} placeholder="e.g. 25 Dec 2026" />
                </label>
              ))}
            </div>
          ) : null}

          <div className={`grid gap-4 ${item?.button ? "sm:grid-cols-2" : ""}`}>
            <label className="min-w-0">
              <FieldLabel hint={`${footer.length} / 60`}>Footer</FieldLabel>
              <input className="math-input" value={footer} onChange={(event) => setFooter(event.target.value)} />
            </label>
            {item?.button ? (
              <label className="min-w-0">
                <FieldLabel hint={`${button.length} / 25`}>Button Text</FieldLabel>
                <input className="math-input" value={button} onChange={(event) => setButton(event.target.value)} />
              </label>
            ) : null}
          </div>
        </div>

        <div className="grid min-w-0 content-start gap-3 self-start lg:sticky lg:top-0">
          <p className="text-sm font-black text-slate-700 dark:text-slate-200">Preview</p>
          <PreviewBubble text={render(body, allExamples)} footer={footer} document={item?.document} button={item?.button ? button : null} />
          {problems.length ? (
            <ul className="grid gap-1.5 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">
              {problems.map((problem) => <li key={problem} className="flex gap-1.5"><AlertTriangle size={13} className="mt-0.5 shrink-0" />{problem}</li>)}
            </ul>
          ) : null}
          {item && item.limited ? (
            <p className="text-xs font-semibold text-slate-500">Meta allows an approved template to be edited once a day and 10 times in 30 days: {item.editsUsed} of {item.editsAllowed} used.</p>
          ) : null}
          {builtIn && item?.edited ? <p className="text-xs font-semibold text-slate-500">This wording differs from the one MathPath approved. Reset To Original on the card brings that back.</p> : null}
          <InlineError error={save.error} />
        </div>
      </div>
    </PaymentsDialog>
  );
}

// ---------------------------------------------------------------------------
// Send a template made here, by hand
// ---------------------------------------------------------------------------

type AudienceKind = Audience["kind"];

function newRequestId(): string {
  try {
    return crypto.randomUUID();
  } catch {
    return `${Date.now().toString(16)}-0000-4000-8000-${Math.random().toString(16).slice(2, 14).padEnd(12, "0")}`;
  }
}

export function SendTemplateDialog({ item, onClose, onSent }: { item: WhatsAppTemplate | null; onClose: () => void; onSent: (message: string) => void }) {
  const open = Boolean(item);
  const [kind, setKind] = useState<AudienceKind>("ALL");
  const [centreId, setCentreId] = useState("");
  const [batchId, setBatchId] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [confirming, setConfirming] = useState(false);
  const [requestId, setRequestId] = useState(newRequestId);

  useEffect(() => {
    if (!open) return;
    setKind("ALL"); setCentreId(""); setBatchId(""); setPicked([]); setSearch(""); setValues({}); setConfirming(false); setRequestId(newRequestId());
  }, [open, item?.name]);

  const options = useQuery({ queryKey: ["admin", "payments", "whatsapp", "audience"], queryFn: getWhatsAppAudience, enabled: open });
  const students = useQuery({ queryKey: ["admin", "payments", "invoice-students"], queryFn: listInvoiceStudentOptions, enabled: open && kind === "STUDENTS" });
  const ownFields = item ? item.fields.filter((field) => !field.auto).map((field) => field.name) : [];
  const audience: Audience | null = kind === "ALL" ? { kind } : kind === "CENTRE" ? (centreId ? { kind, centreId } : null)
    : kind === "BATCH" ? (batchId ? { kind, batchId } : null) : (picked.length ? { kind, studentIds: picked } : null);
  const audienceKey = JSON.stringify(audience);
  const valuesKey = JSON.stringify(values);
  const [debounced, setDebounced] = useState({ audienceKey, valuesKey });
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced({ audienceKey, valuesKey }), 350);
    return () => window.clearTimeout(timer);
  }, [audienceKey, valuesKey]);
  const preview = useQuery({
    queryKey: ["admin", "payments", "whatsapp", "send-preview", item?.name, debounced.audienceKey, debounced.valuesKey],
    queryFn: () => previewWhatsAppSend(item!.name, JSON.parse(debounced.audienceKey) as Audience, JSON.parse(debounced.valuesKey) as Record<string, string>),
    enabled: open && Boolean(item) && debounced.audienceKey !== "null",
  });
  const missing = ownFields.filter((name) => !(values[name] ?? "").trim());
  const multiline = ownFields.filter((name) => /[\n\t]/.test(values[name] ?? ""));
  const send = useMutation({
    mutationFn: () => sendWhatsAppTemplate(item!.name, audience!, values, requestId),
    onSuccess: (result) => {
      onSent(result.testMode
        ? `Test mode: one sample went to the test phone${result.messages === 1 ? "" : "s"} (${result.messages} message${result.messages === 1 ? "" : "s"}).`
        : `“${item!.title}” is going to ${result.students} student${result.students === 1 ? "" : "s"}: ${result.messages} message${result.messages === 1 ? "" : "s"}. Follow them on the Messages tab.`);
    },
  });

  const activeStudents = useMemo(() => (students.data ?? []).filter((row) => row.isActive), [students.data]);
  const matches = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return [];
    return activeStudents.filter((row) => !picked.includes(row.studentId) && (row.studentName.toLowerCase().includes(q) || row.studentCode.toLowerCase().includes(q))).slice(0, 8);
  }, [search, activeStudents, picked]);
  const names = useMemo(() => Object.fromEntries(activeStudents.map((row) => [row.studentId, `${row.studentName} (${row.studentCode})`])), [activeStudents]);

  const ready = Boolean(audience) && !missing.length && !multiline.length && preview.data && preview.data.enabled && preview.data.messages > 0;

  return (
    <PaymentsDialog
      open={open}
      title={`Send: ${item?.title ?? ""}`}
      kicker="Only to parents with consent"
      onClose={onClose}
      wide
      footer={
        confirming ? (
          <>
            <button type="button" className="math-button-secondary" onClick={() => setConfirming(false)} disabled={send.isPending}>Back</button>
            <button type="button" className="math-button-primary" disabled={send.isPending} onClick={() => send.mutate()}>
              {send.isPending ? <Loader2 size={17} className="animate-spin" /> : <Send size={17} />}Yes, Send {preview.data?.messages ?? ""} Message{preview.data?.messages === 1 ? "" : "s"}
            </button>
          </>
        ) : (
          <>
            <button type="button" className="math-button-secondary" onClick={onClose}>Cancel</button>
            <button type="button" className="math-button-primary" disabled={!ready} onClick={() => setConfirming(true)}><Send size={17} />Send</button>
          </>
        )
      }
    >
      <div className="grid gap-5 text-sm font-semibold text-slate-700 dark:text-slate-200 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.9fr)]">
        <div className="grid min-w-0 content-start gap-4">
          <fieldset className="grid gap-2" disabled={confirming}>
            <legend className="mb-1.5 text-sm font-black text-slate-700 dark:text-slate-200">Who It Goes To</legend>
            {([
              ["ALL", `Every active student${options.data ? ` (${options.data.allStudents})` : ""}`],
              ["CENTRE", "Students of one centre"],
              ["BATCH", "Students of one batch"],
              ["STUDENTS", "Students I choose"],
            ] as [AudienceKind, string][]).map(([value, label]) => (
              <label key={value} className="flex cursor-pointer items-center gap-2.5">
                <input type="radio" name="audience" checked={kind === value} onChange={() => setKind(value)} />{label}
              </label>
            ))}
          </fieldset>
          {kind === "CENTRE" ? (
            <select className="math-input" aria-label="Centre" value={centreId} onChange={(event) => setCentreId(event.target.value)} disabled={confirming}>
              <option value="">Choose a centre</option>
              {(options.data?.centres ?? []).map((row) => <option key={row.id} value={row.id}>{row.name} ({row.students})</option>)}
            </select>
          ) : null}
          {kind === "BATCH" ? (
            <select className="math-input" aria-label="Batch" value={batchId} onChange={(event) => setBatchId(event.target.value)} disabled={confirming}>
              <option value="">Choose a batch</option>
              {(options.data?.batches ?? []).map((row) => <option key={row.id} value={row.id}>{row.name}{row.code ? ` · ${row.code}` : ""} ({row.students})</option>)}
            </select>
          ) : null}
          {kind === "STUDENTS" ? (
            <div className="grid gap-2">
              <label className="relative min-w-0">
                <span className="sr-only">Find a student</span>
                <Search size={16} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
                <input className="math-input pl-11" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Find by name or student ID" disabled={confirming} />
              </label>
              {matches.length ? (
                <ul className="max-h-56 overflow-y-auto rounded-2xl border border-slate-200 bg-white p-1 dark:border-slate-800 dark:bg-slate-950">
                  {matches.map((row) => (
                    <li key={row.studentId}>
                      <button type="button" className="flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left hover:bg-slate-50 dark:hover:bg-slate-900"
                        onClick={() => { setPicked([...picked, row.studentId]); setSearch(""); }}>
                        <span className="min-w-0 truncate font-bold">{row.studentName} <span className="text-xs text-slate-400">{row.studentCode}</span></span>
                        <Plus size={14} />
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
              {picked.length ? (
                <ul className="flex flex-wrap gap-1.5">
                  {picked.map((id) => (
                    <li key={id} className="inline-flex items-center gap-1 rounded-full bg-slate-100 py-1 pl-3 pr-1 text-xs font-black text-slate-700 dark:bg-slate-900 dark:text-slate-200">
                      {names[id] ?? id}
                      <button type="button" aria-label={`Remove ${names[id] ?? id}`} className="grid h-5 w-5 place-items-center rounded-full hover:bg-slate-200 dark:hover:bg-slate-800" onClick={() => setPicked(picked.filter((value) => value !== id))} disabled={confirming}><X size={12} /></button>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-xs font-semibold text-slate-500">No student chosen yet.</p>}
            </div>
          ) : null}

          {ownFields.length ? (
            <div className="grid gap-2">
              <p className="text-sm font-black text-slate-700 dark:text-slate-200">Fill In</p>
              {ownFields.map((name) => (
                <label key={name} className="grid gap-1 sm:grid-cols-[10rem_minmax(0,1fr)] sm:items-center">
                  <span className="text-xs font-black text-slate-500">{`{{${name}}}`}</span>
                  <input className="math-input h-10 text-sm" maxLength={200} value={values[name] ?? ""} onChange={(event) => setValues({ ...values, [name]: event.target.value })}
                    placeholder={item?.fields.find((field) => field.name === name)?.example || ""} disabled={confirming} />
                </label>
              ))}
              <p className="text-xs font-semibold text-slate-500">The same for every student. One line each.</p>
            </div>
          ) : null}
        </div>

        <div className="grid min-w-0 content-start gap-3 self-start lg:sticky lg:top-0">
          <p className="text-sm font-black text-slate-700 dark:text-slate-200">Preview{preview.data?.sampleStudent ? ` for ${preview.data.sampleStudent}` : ""}</p>
          <PreviewBubble text={preview.data?.sample ?? render(item?.body ?? "", Object.fromEntries((item?.fields ?? []).map((field) => [field.name, values[field.name] || field.example])))} footer={item?.footer ?? ""} />
          {preview.isFetching ? <p className="flex items-center gap-2 text-xs font-bold text-slate-500"><Loader2 size={13} className="animate-spin" />Counting…</p> : null}
          {preview.data ? (
            <div className="grid gap-1.5 rounded-2xl border border-slate-200 bg-white/80 px-4 py-3 text-sm dark:border-slate-800 dark:bg-slate-950/60">
              <p className="flex items-center gap-2 font-black text-slate-900 dark:text-white"><Users size={15} />{preview.data.students} student{preview.data.students === 1 ? "" : "s"} · {preview.data.messages} message{preview.data.messages === 1 ? "" : "s"}</p>
              {preview.data.testMode ? <p className="text-xs font-bold text-amber-700 dark:text-amber-300">Test mode: only one sample goes, to the test phone{preview.data.testNumbers.length === 1 ? "" : "s"}, not to parents.</p> : null}
              {!preview.data.testMode && preview.data.studentsWithoutNumber ? <p className="text-xs font-semibold text-slate-500">{preview.data.studentsWithoutNumber} of them have no parent number with consent, so they get nothing.</p> : null}
              <p className="text-xs font-semibold text-slate-500">About ₹{preview.data.estimatedCost} with GST ({preview.data.category === "MARKETING" ? "Marketing" : "Utility"} price).</p>
              {preview.data.quietUntil ? <p className="flex items-center gap-1.5 text-xs font-bold text-sky-700 dark:text-sky-300"><Clock3 size={13} />Quiet hours now: they go at {formatMathPathDateTime(preview.data.quietUntil)}.</p> : null}
              {!preview.data.enabled ? <p className="text-xs font-bold text-rose-700 dark:text-rose-300">WhatsApp messages are switched off in Settings.</p> : null}
            </div>
          ) : null}
          {missing.length && audience ? <p className="text-xs font-bold text-amber-700 dark:text-amber-300">Fill in {missing.map((name) => `{{${name}}}`).join(", ")}.</p> : null}
          {confirming ? <p className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-bold text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">Messages can&apos;t be called back once they go. Send {preview.data?.messages} message{preview.data?.messages === 1 ? "" : "s"}?</p> : null}
          <InlineError error={preview.error || send.error} />
        </div>
      </div>
    </PaymentsDialog>
  );
}
