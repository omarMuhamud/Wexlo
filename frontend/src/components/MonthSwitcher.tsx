import { ChevronLeft, ChevronRight } from "lucide-react";
import { currentMonth, monthLabel, shiftMonth } from "../lib/money";

export function MonthSwitcher({ month, onChange }: { month: string; onChange: (m: string) => void }) {
  const atCurrent = month >= currentMonth();
  return (
    <div className="flex items-center gap-1 rounded-full border border-white/10 bg-white/[0.03] p-1 backdrop-blur">
      <button onClick={() => onChange(shiftMonth(month, -1))} aria-label="Previous month"
        className="rounded-full p-1.5 text-muted transition-colors hover:bg-white/10 hover:text-ink">
        <ChevronLeft className="h-4 w-4" />
      </button>
      <span className="min-w-32 text-center text-sm font-medium tabular-nums" aria-live="polite">{monthLabel(month)}</span>
      <button onClick={() => onChange(shiftMonth(month, 1))} aria-label="Next month" disabled={atCurrent}
        className="rounded-full p-1.5 text-muted transition-colors hover:bg-white/10 hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent">
        <ChevronRight className="h-4 w-4" />
      </button>
    </div>
  );
}
