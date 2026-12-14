"use client";

/* 2026-12-14: the pieces every view of the admin Brain Smart page is built
   from, in the platform's own admin style (the same classes as Performance
   Reports): a section card with an eyebrow, title and one line; a KPI tile;
   and a row of choices that scrolls sideways on a phone instead of wrapping.
   Styles: the "brain smart" block in app/admin/admin-elevate.css. */

import type { ReactNode } from "react";

/** A section card, as on the platform's other admin pages: eyebrow, title, one line, then the body. */
export function Section({ icon, kicker, title, text, action, children, className = "" }: { icon: ReactNode; kicker: string; title: ReactNode; text?: ReactNode; action?: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <section className={`math-card ad-bs-section ${className}`}>
      <div className="ad-bs-section-head">
        <div className="min-w-0">
          <p className="math-block-header">{icon}{kicker}</p>
          <h2 className="pr-ov-section-title">{title}</h2>
          {text ? <p className="pr-ov-section-text">{text}</p> : null}
        </div>
        {action ? <div className="ad-bs-section-act">{action}</div> : null}
      </div>
      {children ? <div className="ad-bs-section-body">{children}</div> : null}
    </section>
  );
}

/** A KPI tile, the same as Performance Reports'. */
export function Tile({ icon, label, value, note }: { icon: ReactNode; label: string; value: ReactNode; note?: ReactNode }) {
  return (
    <div className="pr-ov-tile">
      <div className="pr-ov-tile-head">
        <span className="math-teacher-icon-chip">{icon}</span>
        <p className="pr-ov-tile-label">{label}</p>
      </div>
      <p className="pr-ov-tile-value">{value}</p>
      {note ? <p className="pr-ov-tile-note">{note}</p> : null}
    </div>
  );
}

/** A row of choices (content levels, views): one line that scrolls sideways on a phone. */
export function Choices<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { value: T; label: ReactNode }[]; onChange: (Next: T) => void }) {
  return (
    <div className="ad-bs-choices" role="radiogroup" aria-label={label}>
      {options.map((Option) => (
        <button key={Option.value} type="button" role="radio" aria-checked={value === Option.value} className={`ad-rw-quick ${value === Option.value ? "is-on" : ""}`} onClick={() => onChange(Option.value)}>
          {Option.label}
        </button>
      ))}
    </div>
  );
}

