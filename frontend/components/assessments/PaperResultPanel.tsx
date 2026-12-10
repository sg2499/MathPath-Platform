"use client";

// The result of an assessment written on paper in class (2026-12-09): when it
// was written, who entered the marks, the marks by section with each
// section's method, and every correction with its reason. On a paper there
// is no question-by-question review on the portal; the paper itself has it.
// An admin can correct the marks from here.

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { FileText, History, PencilLine } from "lucide-react";
import { formatMathPathDateTime } from "@/lib/date";
import { ShowMarks, type PaperCorrection, type PaperSectionMarks } from "@/lib/paperMarks";
import { SectionMethodTag, SectionTitleWithoutMethod } from "@/components/common/SectionMethodTag";
import { PaperMarksDialog } from "@/components/assessments/PaperMarksDialog";

export type PaperResultFields = {
  sittingMode?: string | null;
  assignmentId?: string | null;
  attemptDate?: string | null;
  paperSections?: PaperSectionMarks[] | null;
  recordedByName?: string | null;
  recordedAt?: string | null;
  paperCorrections?: PaperCorrection[] | null;
};

export function IsPaperResult(Result?: PaperResultFields | null) {
  return String(Result?.sittingMode || "").toUpperCase() === "PAPER";
}

export function PaperResultPanel({
  Result,
  CanCorrect = false,
  InvalidateKeys = [],
}: {
  Result: PaperResultFields;
  CanCorrect?: boolean;
  InvalidateKeys?: Array<readonly unknown[]>;
}) {
  const QueryClient = useQueryClient();
  const [Correcting, SetCorrecting] = useState(false);
  if (!IsPaperResult(Result)) return null;
  const Sections = Result.paperSections || [];
  const Corrections = Result.paperCorrections || [];
  return (
    <section className="mp-paper-result" aria-labelledby="paper-result-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="mp-paper-eyebrow">
            <FileText size={13} aria-hidden="true" /> Written on paper in class
          </p>
          <h2 id="paper-result-title" className="mt-1 text-lg font-black text-slate-950 dark:text-white">Marks by Section</h2>
          <p className="mt-1 text-xs font-bold text-slate-600 dark:text-slate-300">
            {Result.attemptDate ? `Exam ${formatMathPathDateTime(Result.attemptDate)}` : null}
            {Result.recordedByName ? ` · marks entered by ${Result.recordedByName}` : null}
          </p>
        </div>
        {CanCorrect && Result.assignmentId ? (
          <button type="button" className="math-role-action-button px-3 py-2 text-xs" onClick={() => SetCorrecting(true)}>
            <PencilLine size={14} /> Correct Marks
          </button>
        ) : null}
      </div>

      <div className="mp-paper-table bg-white dark:bg-slate-950" role="table" aria-label="Marks by section">
        <div className="mp-paper-row mp-paper-row-head" role="row">
          <span role="columnheader">Section</span>
          <span role="columnheader">Correct</span>
          <span role="columnheader" className="text-right">Marks</span>
        </div>
        {Sections.map((Row) => (
          <div key={Row.sectionNumber} className="mp-paper-row" role="row">
            <span role="cell" className="min-w-0">
              <span className="flex flex-wrap items-center gap-2">
                <span className="mp-paper-section-no">{Row.sectionNumber}</span>
                <span className="text-sm font-black text-slate-900 dark:text-white">{SectionTitleWithoutMethod(Row.title, Row.methods) || `Section ${Row.sectionNumber}`}</span>
                <SectionMethodTag methods={Row.methods} />
              </span>
            </span>
            <span role="cell" className="text-xs font-bold text-slate-500 dark:text-slate-400">
              {Row.correct} of {Row.questionCount}
            </span>
            <span role="cell" className="mp-paper-mark-cell">
              <span className="mp-paper-mark-static">{ShowMarks(Row.marks)}</span>
              <span className="mp-paper-out-of">/ {ShowMarks(Row.maxMarks)}</span>
            </span>
          </div>
        ))}
      </div>

      {Corrections.length ? (
        <ul className="mp-paper-recorded">
          {Corrections.map((Item, Index) => (
            <li key={Index}>
              <History size={13} aria-hidden="true" />
              <span>
                Corrected by {Item.byName || "Admin"}, {formatMathPathDateTime(Item.at)}: {ShowMarks(Item.before.score)} to {ShowMarks(Item.after.score)}. <i>{Item.reason}</i>
              </span>
            </li>
          ))}
        </ul>
      ) : null}

      {Correcting && Result.assignmentId ? (
        <PaperMarksDialog
          AssignmentId={Result.assignmentId}
          Role="admin"
          Mode="correct"
          OnClose={() => SetCorrecting(false)}
          OnSaved={() => {
            QueryClient.invalidateQueries({ queryKey: ["paper-marks"] });
            InvalidateKeys.forEach((Key) => QueryClient.invalidateQueries({ queryKey: Key as unknown[] }));
          }}
        />
      ) : null}
    </section>
  );
}
