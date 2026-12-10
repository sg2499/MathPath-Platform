"""The method of every level-assessment section: ABACUS or VISUAL (2026-12-09).

Shailesh: "all the sections throughout the question paper must mention the
method whether abacus or visual, same goes for the answer keys ... we need to
make sure that both the platform and the question papers hard copies along
with answer keys must have all the methods attached to them."

Only the Add/Less sections carried a method (in their titles). This is the one
list for every other section, keyed by level and section key, and read by:
- the printed paper, answer key and Marks & Progress Report
  (assessment_paper_pdf);
- the online paper: the brief, the section slides and the admin preview
  (AssessmentVersionSections and the preview groups in
  assessment_engine_service).

It is looked up when a paper is shown, never stored on the questions, so
papers published before this list existed show their methods too, and a change
here shows everywhere at once.

The values are the proposal of 9 Dec 2026. Sources, in order: MathPath's old
printed papers (IM-2, IM-3, IM-4), the Annual Competition gist, then the
lessons. Shailesh will confirm or change them; change them here only.

A section whose parts use different methods (IM-L4 Skill Stacker VISUAL,
Concept Drill ABACUS) maps each concept family to its own method.
"""
from __future__ import annotations

import re
from typing import Any

ABACUS = "ABACUS"
VISUAL = "VISUAL"

SECTION_METHODS: dict[tuple[str, str], str | dict[str, str]] = {
    # YLM and PM-L1: bead work on the abacus (Annual Competition gist).
    ("YLM-L1", "YLM_ADDITION"): ABACUS,
    ("YLM-L1", "YLM_SUBTRACTION"): ABACUS,
    ("YLM-L1", "YLM_ADD_LESS"): ABACUS,
    ("PM-L1", "PM_ADDITION"): ABACUS,
    ("PM-L1", "PM_SUBTRACTION"): ABACUS,
    ("PM-L1", "PM_ADD_LESS"): ABACUS,
    # PM-L2 to PM-L4.
    ("PM-L2", "PM_L2_CONCEPT_DRILL"): ABACUS,
    ("PM-L3", "PM_L3_MULTIPLICATION"): ABACUS,
    ("PM-L3", "PM_L3_DIVISION_BODMAS"): ABACUS,
    ("PM-L3", "PM_L3_CONCEPT_DRILL"): ABACUS,
    ("PM-L4", "PM_L4_MULTIPLICATION"): VISUAL,
    ("PM-L4", "PM_L4_DIVISION"): VISUAL,
    ("PM-L4", "PM_L4_BODMAS"): ABACUS,
    ("PM-L4", "PM_L4_CONCEPT_DRILL"): ABACUS,
    # BM-L1.
    ("BM-L1", "BM_MULTIPLICATION"): ABACUS,
    ("BM-L1", "BM_DIVISION"): ABACUS,
    ("BM-L1", "BM_BODMAS"): ABACUS,
    ("BM-L1", "BM_CONCEPT_DRILL"): ABACUS,
    # IM-L1 to IM-L4 (IM-L4's section keys carry no level).
    ("IM-L1", "IM_L1_MULTIPLICATION"): VISUAL,
    ("IM-L1", "IM_L1_DIVISION"): VISUAL,
    ("IM-L1", "IM_L1_BODMAS"): VISUAL,
    ("IM-L1", "IM_L1_SKILL_DRILL"): ABACUS,
    ("IM-L2", "IM_L2_MULTIPLICATION"): VISUAL,
    ("IM-L2", "IM_L2_DIVISION"): VISUAL,
    ("IM-L2", "IM_L2_BODMAS"): VISUAL,
    ("IM-L2", "IM_L2_SKILL_DRILL"): ABACUS,
    ("IM-L3", "IM_L3_MULTIPLICATION"): ABACUS,
    ("IM-L3", "IM_L3_DIVISION"): ABACUS,
    ("IM-L3", "IM_L3_SQUARES"): ABACUS,
    ("IM-L3", "IM_L3_BODMAS"): VISUAL,
    ("IM-L3", "IM_L3_POSITIONAL_PLACEMENT"): VISUAL,
    ("IM-L3", "IM_L3_SKILL_DRILL"): ABACUS,
    ("IM-L4", "IM_MULTIPLICATION"): VISUAL,
    ("IM-L4", "IM_DIVISION"): VISUAL,
    ("IM-L4", "IM_SQUARES"): VISUAL,
    ("IM-L4", "IM_BODMAS_SOLVE_EQUATION"): VISUAL,
    ("IM-L4", "IM_POSITIONAL_PLACEMENT"): VISUAL,
    ("IM-L4", "IM_SKILL_DRILL"): {"SKILL_STACKER": VISUAL, "CONCEPT_DRILL": ABACUS},
    # MM-L1: everything after the abacus Add/Less is visual.
    ("MM-L1", "MM_MULTIPLICATION"): VISUAL,
    ("MM-L1", "MM_DIVISION"): VISUAL,
    ("MM-L1", "MM_POSITIONAL_PLACEMENT"): VISUAL,
    ("MM-L1", "MM_SQUARES_ROOTS"): VISUAL,
    ("MM-L1", "MM_CUBES_ROOTS"): VISUAL,
    ("MM-L1", "MM_BODMAS_PERCENTAGE"): VISUAL,
    ("MM-L1", "MM_FINANCIAL"): VISUAL,
    ("MM-L1", "MM_SKILL_DRILL"): VISUAL,
}

_TITLE_METHOD = re.compile(r"\((abacus|visual)\)\s*$", re.I)


def _Family(Question: dict[str, Any] | None) -> str:
    Metadata = (Question or {}).get("metadata") or {}
    return str(Metadata.get("concept_family") or Metadata.get("conceptFamily") or "").upper()


def SectionTitleMethod(Title: str | None) -> str | None:
    Match = _TITLE_METHOD.search(str(Title or ""))
    return Match.group(1).upper() if Match else None


def QuestionMethod(LevelCode: str | None, SectionKey: str | None, Title: str | None, Question: dict[str, Any] | None = None) -> str | None:
    """The method for one question: the section title's own "(Abacus)" or
    "(Visual)" first, then this list (by concept family where the section's
    parts differ)."""
    FromTitle = SectionTitleMethod(Title)
    if FromTitle:
        return FromTitle
    Entry = SECTION_METHODS.get((str(LevelCode or ""), str(SectionKey or "")))
    if isinstance(Entry, dict):
        return Entry.get(_Family(Question)) if Question is not None else None
    return Entry


def SectionMethods(LevelCode: str | None, SectionKey: str | None, Title: str | None, Questions: list[dict[str, Any]] | None = None) -> list[str]:
    """Every method used in a section, in question order (one for nearly every
    section; two for a section whose parts differ)."""
    FromTitle = SectionTitleMethod(Title)
    if FromTitle:
        return [FromTitle]
    Entry = SECTION_METHODS.get((str(LevelCode or ""), str(SectionKey or "")))
    if Entry is None:
        return []
    if isinstance(Entry, str):
        return [Entry]
    Seen: list[str] = []
    for Question in Questions or []:
        Method = Entry.get(_Family(Question))
        if Method and Method not in Seen:
            Seen.append(Method)
    if not Seen:
        for Method in Entry.values():
            if Method not in Seen:
                Seen.append(Method)
    return Seen


def MethodLabel(Methods: list[str]) -> str:
    """"Abacus", "Visual" or "Visual + Abacus"."""
    return " + ".join(Method.title() for Method in Methods)
