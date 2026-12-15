import type { Step } from "../lib/api";
import { fmt, toCents } from "../lib/money";

/** Renders engine math steps: label on the left, amount or value on the right. */
export function MathList({ steps, title }: { steps: Step[]; title?: string }) {
  if (!steps.length) return null;
  return (
    <div className="rounded-2xl border border-white/[0.06] bg-midnight/50 p-4 font-mono text-[12.5px] text-muted">
      {title && <div className="mb-1.5 text-ink">{title}</div>}
      {steps.map((s, i) => (
        <div key={i} className="flex justify-between gap-4 py-0.5">
          <span>{s.label}</span>
          <span className="shrink-0 tabular-nums text-ink/90">{s.amount != null ? fmt(toCents(s.amount)) : s.value}</span>
        </div>
      ))}
    </div>
  );
}
