// Every assessment section names its method, ABACUS or VISUAL (Shailesh,
// 2026-12-09), on the platform as on the printed paper. The method comes from
// the server (assessment_section_methods.py); this only draws it: ABACUS in
// blue and VISUAL in pink, as on the paper.

const METHOD_RE = /\s*\((abacus|visual)\)\s*$/i;

// "Add/Less (Abacus)" -> "Add/Less": the tag already says the method.
export function SectionTitleWithoutMethod(Title: string | null | undefined, Methods?: string[] | null): string {
  const Text = String(Title || "");
  return Methods && Methods.length ? Text.replace(METHOD_RE, "").trim() : Text;
}

export function SectionMethodTag({ methods, size = "sm" }: { methods?: string[] | null; size?: "sm" | "md" }) {
  if (!methods || !methods.length) return null;
  const Pad = size === "md" ? "px-2.5 py-1 text-xs" : "px-2 py-0.5 text-[11px]";
  // colours live in globals.css (.mp-method-*) so a role theme cannot repaint them
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      {methods.map((Method) => {
        const Abacus = Method.toUpperCase() === "ABACUS";
        return (
          <span key={Method} className={`mp-method-tag ${Abacus ? "mp-method-abacus" : "mp-method-visual"} ${Pad}`}>
            {Method.toUpperCase()}
          </span>
        );
      })}
    </span>
  );
}
