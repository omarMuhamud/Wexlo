import { Target } from "lucide-react";
import { Glass } from "../components/Glass";
import { GoalRing } from "../components/GoalRing";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { Skeleton } from "../components/Skeleton";
import { fmt, pct, toCents } from "../lib/money";
import { useApi } from "../lib/useApi";

type Goal = {
  id: number;
  name: string;
  kind: string;
  target_amount: number;
  saved_amount: number;
  target_date: string;
  monthly_amount: number | null;
};

const TONES = ["#c6f135", "#2dd4bf", "#f5c518", "#a78bfa", "#ff8a5c"];

export default function Goals() {
  const { data, error, loading, reload } = useApi<Goal[]>("/goals/");
  return (
    <div>
      <PageHeader eyebrow="Goals" title="What you're building toward" />
      {error && <ErrorNote message={error} onRetry={reload} />}
      {loading && !data ? (
        <div className="grid gap-4 md:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-40" />)}</div>
      ) : data && data.length === 0 ? (
        <Glass className="py-14 text-center">
          <Target className="mx-auto h-8 w-8 text-gold" />
          <div className="mt-3 font-display text-lg font-semibold">No goals yet</div>
          <p className="mt-1 text-sm text-muted">Create one with <code className="text-ink">POST /api/goals</code>. The goal planner arrives in M2.</p>
        </Glass>
      ) : (
        <div className="grid gap-4 md:grid-cols-3">
          {(data ?? []).map((g, i) => {
            const saved = toCents(g.saved_amount);
            const target = toCents(g.target_amount);
            return (
              <Glass as="article" tilt key={g.id} className="rise" style={{ ["--i" as string]: i }}>
                <div className="flex items-center gap-4">
                  <GoalRing pct={pct(saved, target)} tone={TONES[i % TONES.length]} size={96} />
                  <div className="min-w-0">
                    <div className="truncate font-display text-lg font-semibold">{g.name}</div>
                    <div className="text-sm tabular-nums text-muted">{fmt(saved, { whole: true })} of {fmt(target, { whole: true })}</div>
                    <div className="mt-1 text-xs text-muted">
                      by {new Date(`${g.target_date}T00:00:00`).toLocaleDateString("en-US", { month: "short", year: "numeric" })}
                      {g.monthly_amount != null && <> · {fmt(toCents(g.monthly_amount), { whole: true })}/mo</>}
                    </div>
                  </div>
                </div>
              </Glass>
            );
          })}
        </div>
      )}
    </div>
  );
}
