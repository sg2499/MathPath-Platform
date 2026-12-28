"use client";

// 2026-12-28 (Shailesh: students and teachers had to dig for the pending
// re-attempts, so they were not getting done). The red strip under the header
// of both dashboards, and the pieces the two Re-Attempts pages share.

import "./reattempts.css";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import type { ReattemptRow, ReattemptTotals } from "@/lib/api/reattempts";
import { NaturalCompare } from "@/components/common/DetailWorkspaceViews";

export function plural(Count: number, One: string, Many: string) {
  return `${Count} ${Count === 1 ? One : Many}`;
}

/** The blinking blip. Steady for anyone who has asked for less motion. */
export function ReattemptDot() {
  return <span className="ra-dot" aria-hidden="true" />;
}

/** Nothing at all is drawn while there is nothing to do. */
export function ReattemptAlert({ Role, Totals }: { Role: "student" | "teacher"; Totals: ReattemptTotals | undefined }) {
  if (!Totals || Totals.doNow < 1) return null;
  const Teacher = Role === "teacher";
  const Title = plural(Totals.doNow, "Re-Attempt Pending", "Re-Attempts Pending");
  const Note = Teacher
    ? `${plural(Totals.students, "student", "students")}${Totals.overAWeek ? ` · ${Totals.overAWeek} waiting over a week` : ""}`
    : Totals.doNow === 1 ? "Try this sheet again and clear it." : "Try these sheets again and clear them.";
  return (
    <Link href={Teacher ? "/teacher/re-attempts" : "/student/re-attempts"} className="ra-alert" data-role={Role}>
      <ReattemptDot />
      <span className="ra-alert-copy">
        <span className="ra-alert-title">{Title}</span>
        <span className="ra-alert-note">{Note}</span>
      </span>
      <span className="ra-alert-go">
        <span className="ra-alert-go-text">{Teacher ? "See Who" : Totals.doNow === 1 ? "Do It Now" : "Do Them Now"}</span>
        <ArrowRight size={18} aria-hidden="true" />
      </span>
    </Link>
  );
}

export type LevelGroup = { levelCode: string; rows: ReattemptRow[] };
export type ModuleGroup = { moduleCode: string; moduleName: string; count: number; levels: LevelGroup[] };

/** Module, then level. The rows arrive in curriculum order and keep it. */
export function groupByModuleAndLevel(Rows: ReattemptRow[]): ModuleGroup[] {
  const Modules = new Map<string, ModuleGroup>();
  Rows.forEach((Row) => {
    const Code = Row.moduleCode || "Other";
    let Module = Modules.get(Code);
    if (!Module) {
      Module = { moduleCode: Code, moduleName: Row.moduleName || Code, count: 0, levels: [] };
      Modules.set(Code, Module);
    }
    Module.count += 1;
    const LevelCode = Row.levelCode || "Other";
    let Level = Module.levels.find((Item) => Item.levelCode === LevelCode);
    if (!Level) {
      Level = { levelCode: LevelCode, rows: [] };
      Module.levels.push(Level);
    }
    Level.rows.push(Row);
  });
  return [...Modules.values()];
}

export function levelCodesOf(Rows: Array<{ levelCode: string | null }>) {
  return [...new Set(Rows.map((Row) => Row.levelCode || "").filter(Boolean))].sort(NaturalCompare);
}

export function sheetName(Row: Pick<ReattemptRow, "lessonNumber" | "dpsNumber">) {
  return `Lesson ${Row.lessonNumber ?? "–"} · DPS ${Row.dpsNumber ?? "–"}`;
}

export function waitingText(Days: number) {
  return Days < 1 ? "Today" : plural(Days, "day", "days");
}

export function ModuleHeading({ Module, children }: { Module: ModuleGroup; children?: ReactNode }) {
  return (
    <div className="ra-module-head">
      <h2 className="ra-module-title">
        {Module.moduleName}
        {Module.moduleName !== Module.moduleCode ? <span className="ra-module-code">{Module.moduleCode}</span> : null}
      </h2>
      <span className="ra-count">{plural(Module.count, "Sheet", "Sheets")}</span>
      {children}
    </div>
  );
}

export function EarlierLevelChip() {
  return <span className="ra-earlier">Earlier Level</span>;
}
