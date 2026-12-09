"use client";

// Enter (or, for an admin, correct) the marks of an assessment written on
// paper in class (2026-12-09, Shailesh). One row per section of the paper,
// in the order of its Marks & Progress Report page, each with its method,
// its questions and marks each, and its maximum. The total, the percentage
// and the outcome against the 70% benchmark show as the marks are typed,
// worked out exactly as the server will. Saving asks once more, because the
// marks count straight away.

import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileText, History, Loader2, PencilLine, ShieldAlert, X } from "lucide-react";
import { apiErrorMessage } from "@/lib/api";
import { getTeacherPaperMarks, teacherRecordPaperMarks } from "@/lib/api/teacher";
import { adminCorrectPaperMarks, adminRecordPaperMarks, getAdminPaperMarks } from "@/lib/api/admin";
import { FormatAssessmentSchedule } from "@/lib/assessmentSchedule";
import { formatMathPathDateTime } from "@/lib/date";
import {
  CheckPaperMarksDraft,
  DraftFromRecorded,
  PaperMarksEntries,
  ShowMarks,
  type PaperMarksDraft,
  type PaperMarksState,
} from "@/lib/paperMarks";
import { SectionMethodTag, SectionTitleWithoutMethod } from "@/components/common/SectionMethodTag";

export function PaperMarksDialog({
  AssignmentId,
  Role,
  Mode = "enter",
  OnClose,
  OnSaved,
}: {
  AssignmentId: string;
  Role: "teacher" | "admin";
  Mode?: "enter" | "correct" | "view";
  OnClose: () => void;
  OnSaved?: () => void;
}) {
  const Query = useQuery<PaperMarksState>({
    queryKey: ["paper-marks", Role, AssignmentId],
    queryFn: () => (Role === "teacher" ? getTeacherPaperMarks(AssignmentId) : getAdminPaperMarks(AssignmentId)),
  });
  const State = Query.data;
  const [Draft, SetDraft] = useState<PaperMarksDraft>({});
  const [Reason, SetReason] = useState("");
  const [Confirming, SetConfirming] = useState(false);
  const Seeded = useRef(false);
  useEffect(() => {
    if (!State || Seeded.current) return;
    Seeded.current = true;
    if (State.recorded) SetDraft(DraftFromRecorded(State.recorded.sections));
  }, [State]);
  useEffect(() => {
    const OnKey = (Event: KeyboardEvent) => {
      if (Event.key === "Escape") OnClose();
    };
    window.addEventListener("keydown", OnKey);
    return () => window.removeEventListener("keydown", OnKey);
  }, [OnClose]);

  const Check = useMemo(
    () => (State ? CheckPaperMarksDraft(State.sections, Draft, State.totalMarks, State.benchmarkPercentage) : null),
    [State, Draft],
  );
  const Recorded = State?.recorded || null;
  const Correcting = Mode === "correct" && Boolean(Recorded);
  const Editing = Correcting || (Mode === "enter" && Boolean(State?.canEnter));
  const Unchanged = Correcting && Recorded ? Recorded.sections.every((Row) => String(Row.marks) === String(Number(Draft[Row.sectionNumber]))) : false;
  const ReasonOk = !Correcting || Reason.trim().length >= 5;
  const CanReview = Boolean(Editing && Check?.complete && Check?.valid && ReasonOk && !Unchanged);

  const Save = useMutation({
    mutationFn: async () => {
      if (!Check) return;
      const Entries = PaperMarksEntries(Check);
      if (Correcting && Recorded) return adminCorrectPaperMarks(Recorded.attemptId, Entries, Reason.trim());
      return Role === "teacher" ? teacherRecordPaperMarks(AssignmentId, Entries) : adminRecordPaperMarks(AssignmentId, Entries);
    },
    onSuccess: () => {
      OnSaved?.();
      OnClose();
    },
    onError: () => SetConfirming(false),
  });

  const Heading = Correcting ? "Correct Paper Marks" : Mode === "view" || Recorded ? "Paper Marks" : "Enter Paper Marks";

  if (typeof document === "undefined") return null;
  // On the page body, so no card's stacking (or the top bar) can sit over it.
  return createPortal(
    <div className="math-dialog-overlay fixed inset-0 z-[99990] flex items-end justify-center bg-slate-900/45 p-0 backdrop-blur-sm sm:items-center sm:p-4" onClick={OnClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="paper-marks-title"
        className="mp-paper-dialog math-pop-in"
        onClick={(Event) => Event.stopPropagation()}
      >
        <header className="mp-paper-dialog-head">
          <div className="min-w-0">
            <p className="mp-paper-eyebrow">
              <FileText size={13} aria-hidden="true" /> Written on paper in class
            </p>
            <h2 id="paper-marks-title" className="mt-1 text-xl font-black text-slate-950 dark:text-white">{Heading}</h2>
            {State ? (
              <p className="mt-1 text-sm font-bold text-slate-600 dark:text-slate-300">
                {State.studentName} <span className="text-slate-400">({State.studentCode})</span>
                <span className="mx-1.5 text-slate-300 dark:text-slate-600">|</span>
                {State.title}
              </p>
            ) : null}
          </div>
          <button type="button" className="mp-paper-close" onClick={OnClose} aria-label="Close">
            <X size={18} />
          </button>
        </header>

        <div className="mp-paper-dialog-body">
          {Query.isLoading ? (
            <div className="flex items-center gap-2 py-10 text-sm font-bold text-slate-500"><Loader2 size={16} className="animate-spin" /> Loading the paper...</div>
          ) : Query.isError ? (
            <p className="mp-paper-alert">{apiErrorMessage(Query.error)}</p>
          ) : State && Check ? (
            <>
              <div className="mp-paper-facts">
                <span><b>Exam</b> {FormatAssessmentSchedule(State.examAt)}</span>
                <span><b>Level</b> {State.levelCode || "-"}</span>
                <span><b>Out of</b> {ShowMarks(State.totalMarks)}</span>
              </div>

              {!Editing && !Recorded && State.blockedReason ? (
                <p className="mp-paper-alert">{State.blockedReason}</p>
              ) : null}

              <div className="mp-paper-table" role="table" aria-label="Marks by section">
                <div className="mp-paper-row mp-paper-row-head" role="row">
                  <span role="columnheader">Section</span>
                  <span role="columnheader">Questions</span>
                  <span role="columnheader" className="text-right">Marks</span>
                </div>
                {Check.rows.map((Row) => (
                  <div key={Row.sectionNumber} className="mp-paper-row" role="row">
                    <span role="cell" className="min-w-0">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="mp-paper-section-no">{Row.sectionNumber}</span>
                        <span className="text-sm font-black text-slate-900 dark:text-white">{SectionTitleWithoutMethod(Row.title, Row.methods) || `Section ${Row.sectionNumber}`}</span>
                        <SectionMethodTag methods={Row.methods} />
                      </span>
                    </span>
                    <span role="cell" className="text-xs font-bold text-slate-500 dark:text-slate-400">
                      {Row.questionCount} x {ShowMarks(Row.marksEach)} {Row.marksEach === 1 ? "mark" : "marks"}
                    </span>
                    <span role="cell" className="mp-paper-mark-cell">
                      {Editing ? (
                        <input
                          inputMode="decimal"
                          aria-label={`Section ${Row.sectionNumber} marks out of ${ShowMarks(Row.maxMarks)}`}
                          aria-invalid={Boolean(Row.error)}
                          className={`mp-paper-input ${Row.error ? "is-invalid" : ""}`}
                          value={Draft[Row.sectionNumber] ?? ""}
                          onChange={(Event) => {
                            const Next = Event.target.value.replace(/[^0-9.]/g, "");
                            SetDraft((Current) => ({ ...Current, [Row.sectionNumber]: Next }));
                            SetConfirming(false);
                          }}
                        />
                      ) : (
                        <span className="mp-paper-mark-static">{Recorded ? ShowMarks(Recorded.sections.find((S) => S.sectionNumber === Row.sectionNumber)?.marks) : "-"}</span>
                      )}
                      <span className="mp-paper-out-of">/ {ShowMarks(Row.maxMarks)}</span>
                      {Row.error ? <span className="mp-paper-row-error">{Row.error}</span> : null}
                    </span>
                  </div>
                ))}
              </div>

              <div className={`mp-paper-summary ${Check.complete && Check.valid ? (Check.cleared ? "is-cleared" : "is-below") : ""}`}>
                <div>
                  <p className="mp-paper-summary-label">Total</p>
                  <p className="mp-paper-summary-value">
                    {Editing ? ShowMarks(Check.total) : ShowMarks(Recorded?.score)} <span>/ {ShowMarks(State.totalMarks)}</span>
                  </p>
                </div>
                <div>
                  <p className="mp-paper-summary-label">Percentage</p>
                  <p className="mp-paper-summary-value">{Editing ? (Check.complete && Check.valid ? `${Check.percentage}%` : "-") : `${ShowMarks(Recorded?.percentage)}%`}</p>
                </div>
                <div className="min-w-0">
                  <p className="mp-paper-summary-label">Outcome</p>
                  <p className="mp-paper-outcome">
                    {(Editing ? Check.complete && Check.valid : Boolean(Recorded))
                      ? (Editing ? Check.cleared : Recorded?.status === "CLEARED")
                        ? <><CheckCircle2 size={15} aria-hidden="true" /> Clears the level</>
                        : <><ShieldAlert size={15} aria-hidden="true" /> Below {State.benchmarkPercentage}%: re-attempt</>
                      : Editing && !Check.valid
                        ? "Check the marked section"
                        : "Enter every section"}
                  </p>
                </div>
              </div>

              {Correcting ? (
                <label className="mt-4 block">
                  <span className="te-mini-label">Reason for the correction</span>
                  <textarea
                    className="math-input mt-2 min-h-[70px]"
                    value={Reason}
                    maxLength={300}
                    placeholder="For example: section 3 was added up wrongly on the paper"
                    onChange={(Event) => {
                      SetReason(Event.target.value);
                      SetConfirming(false);
                    }}
                  />
                </label>
              ) : null}

              {Recorded ? (
                <div className="mp-paper-recorded">
                  <p>
                    <PencilLine size={13} aria-hidden="true" /> Entered by {Recorded.recordedByName || "-"}
                    {Recorded.recordedAt ? `, ${formatMathPathDateTime(Recorded.recordedAt)}` : ""}
                  </p>
                  {Recorded.corrections.length ? (
                    <ul>
                      {Recorded.corrections.map((Item, Index) => (
                        <li key={Index}>
                          <History size={13} aria-hidden="true" />
                          <span>
                            Corrected by {Item.byName || "Admin"}, {formatMathPathDateTime(Item.at)}: {ShowMarks(Item.before.score)} to {ShowMarks(Item.after.score)}. <i>{Item.reason}</i>
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              ) : null}

              {Save.isError ? <p className="mp-paper-alert mt-4">{apiErrorMessage(Save.error)}</p> : null}
            </>
          ) : null}
        </div>

        {Editing && State && Check ? (
          <footer className="mp-paper-dialog-foot">
            {Confirming ? (
              <>
                <p className="mr-auto text-xs font-bold text-slate-600 dark:text-slate-300">
                  {Correcting
                    ? "The score, result and outcome will be worked out again. The correction is kept with its reason."
                    : "These marks count straight away, like an online result. Only an admin can correct them later."}
                </p>
                <button type="button" className="math-button-secondary" onClick={() => SetConfirming(false)} disabled={Save.isPending}>Back</button>
                <button type="button" className="math-button-primary" onClick={() => Save.mutate()} disabled={Save.isPending}>
                  {Save.isPending ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />}
                  {Correcting ? "Save Correction" : "Save Marks"}
                </button>
              </>
            ) : (
              <>
                <p className="mr-auto text-xs font-bold text-slate-500 dark:text-slate-400">
                  {Unchanged ? "Change a section's marks to correct them." : "Copy each section's marks from the paper's Marks & Progress Report page."}
                </p>
                <button type="button" className="math-button-secondary" onClick={OnClose}>Cancel</button>
                <button type="button" className="math-button-primary" onClick={() => SetConfirming(true)} disabled={!CanReview}>
                  Review &amp; Save
                </button>
              </>
            )}
          </footer>
        ) : null}
      </div>
    </div>,
    document.body,
  );
}

// A row's "Marks" button with its dialog, for trackers that hold no dialog
// state of their own (the admin tracker).
export function PaperMarksButton({
  AssignmentId,
  Role,
  InvalidateKeys = [],
}: {
  AssignmentId: string;
  Role: "teacher" | "admin";
  InvalidateKeys?: Array<readonly unknown[]>;
}) {
  const QueryClient = useQueryClient();
  const [Open, SetOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="math-button-primary px-3 py-2 text-xs"
        onClick={() => SetOpen(true)}
        title="Enter the marks from the paper"
        aria-label="Enter the marks from the paper"
      >
        <PencilLine size={14} /> Marks
      </button>
      {Open ? (
        <PaperMarksDialog
          AssignmentId={AssignmentId}
          Role={Role}
          OnClose={() => SetOpen(false)}
          OnSaved={() => InvalidateKeys.forEach((Key) => QueryClient.invalidateQueries({ queryKey: Key as unknown[] }))}
        />
      ) : null}
    </>
  );
}
