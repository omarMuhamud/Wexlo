import { Pencil } from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Glass } from "../components/Glass";
import { CountUpMoney } from "../components/Money";
import { MonthSwitcher } from "../components/MonthSwitcher";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { Skeleton } from "../components/Skeleton";
import { api, type BudgetStatus } from "../lib/api";
import { categoryLabel, categoryTone } from "../lib/categories";
import { type Cents, currentMonth, fmt, pct, toCents } from "../lib/money";
import { DEMO_USER_ID, useApi } from "../lib/useApi";

/** How far through the month we are, 0–100. Past months are 100. */
function monthPace(month: string): { pace: number; daysLeft: number } {
  const now = new Date();
  if (month < currentMonth(now)) return { pace: 100, daysLeft: 0 };
  const [y, m] = month.split("-").map(Number);
  const days = new Date(y, m, 0).getDate();
  const day = now.getDate();
  return { pace: Math.floor((day * 100) / days), daysLeft: days - day + 1 };
}

/** Bills that land once a month: judge them against the cap, not the calendar. */
const FIXED = new Set(["rent", "subscriptions", "utilities"]);

function status(spentPct: number, pace: number, fixed = false) {
  if (spentPct > 100) return { label: "Over", tone: "#ff6b6b" };
  if (fixed) return { label: spentPct >= 100 ? "Paid" : "Within cap", tone: "#2dd4bf" };
  if (spentPct > pace + 10) return { label: "Running hot", tone: "#f5c518" };
  return { label: "On pace", tone: "#c6f135" };
}

function LimitEditor({ b, onSaved }: { b: BudgetStatus; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(String(b.limit_amount));
  const [saving, setSaving] = useState(false);

  async function save() {
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0) return setEditing(false);
    setSaving(true);
    try {
      await api(`/budgets/${b.id}`, { method: "PATCH", body: JSON.stringify({ limit_amount: n }) });
      onSaved();
    } finally {
      setSaving(false);
      setEditing(false);
    }
  }

  if (!editing) {
    return (
      <button onClick={() => setEditing(true)} className="group inline-flex items-center gap-1 tabular-nums text-muted hover:text-ink"
        aria-label={`Edit ${categoryLabel(b.category)} budget, currently ${fmt(toCents(b.limit_amount))}`}>
        of {fmt(toCents(b.limit_amount), { whole: true })}
        <Pencil className="h-3 w-3 opacity-0 transition-opacity group-hover:opacity-100" />
      </button>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-muted">
      of $
      <input autoFocus type="number" min="1" step="1" value={value} disabled={saving}
        onChange={(e) => setValue(e.target.value)} onBlur={save}
        onKeyDown={(e) => { if (e.key === "Enter") save(); if (e.key === "Escape") setEditing(false); }}
        aria-label="New monthly limit in dollars"
        className="w-20 rounded-md border border-white/15 bg-midnight/60 px-1.5 py-0.5 text-ink tabular-nums focus:outline-none focus:ring-1 focus:ring-lime" />
    </span>
  );
}

export default function Budgets() {
  const [params, setParams] = useSearchParams();
  const month = params.get("month") ?? currentMonth();
  const { data, error, loading, reload } = useApi<BudgetStatus[]>(`/budgets/?user_id=${DEMO_USER_ID}&month=${month}`);
  const { pace, daysLeft } = monthPace(month);

  const rows = useMemo(
    () =>
      (data ?? [])
        .map((b) => {
          const limit: Cents = toCents(b.limit_amount);
          const spent: Cents = toCents(b.spent_amount);
          return { b, limit, spent, spentPct: pct(spent, limit), fixed: FIXED.has(b.category.toLowerCase()) };
        })
        .sort((x, y) => y.spentPct - x.spentPct),
    [data],
  );
  const totalLimit = rows.reduce((s, r) => s + r.limit, 0);
  const totalSpent = rows.reduce((s, r) => s + r.spent, 0);
  const totalPct = pct(totalSpent, totalLimit);
  // Pace and "per day" use flexible categories only; fixed bills would skew them.
  const flex = rows.filter((r) => !r.fixed);
  const flexLimit = flex.reduce((s, r) => s + r.limit, 0);
  const flexSpent = flex.reduce((s, r) => s + r.spent, 0);
  const left = flexLimit - flexSpent;
  const perDay = daysLeft > 0 && left > 0 ? Math.floor(left / daysLeft) : 0;
  const flexPct = pct(flexSpent, flexLimit);
  const overall = status(flexPct, pace);

  return (
    <div>
      <PageHeader eyebrow="Budgets" title="Spend with intent">
        <MonthSwitcher month={month} onChange={(m) => setParams({ month: m }, { replace: true })} />
      </PageHeader>

      {error && <ErrorNote message={error} onRetry={reload} />}

      {loading && !data ? (
        <div className="space-y-4"><Skeleton className="h-44" /><div className="grid gap-4 md:grid-cols-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28" />)}</div></div>
      ) : rows.length === 0 && !error ? (
        <Glass className="py-14 text-center">
          <div className="font-display text-lg font-semibold">No budgets for this month</div>
          <p className="mt-1 text-sm text-muted">Run <code className="text-ink">python -m scripts.seed_demo</code> or add budgets through the API.</p>
        </Glass>
      ) : (
        <>
          <Glass className="rise md:p-8" style={{ ["--i" as string]: 0 }}>
            <div className="flex flex-wrap items-end justify-between gap-6">
              <div>
                <div className="text-sm text-muted">Spent this month</div>
                <div className="mt-1 flex items-baseline gap-3">
                  <CountUpMoney cents={totalSpent} whole className="font-display text-5xl font-bold tabular-nums" />
                  <span className="text-muted tabular-nums">of {fmt(totalLimit, { whole: true })}</span>
                </div>
              </div>
              <div className="text-right">
                <div className="inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-semibold" style={{ background: `${overall.tone}22`, color: overall.tone }}>
                  <span className="h-1.5 w-1.5 rounded-full" style={{ background: overall.tone }} /> {overall.label}
                </div>
                {daysLeft > 0 && (
                  <div className="mt-2 text-sm text-muted">
                    {left > 0 ? <>About <span className="text-ink tabular-nums">{fmt(perDay)}</span>/day of flexible spending for {daysLeft} days</> : <>Flexible spending over by <span className="text-coral">{fmt(-left)}</span></>}
                  </div>
                )}
                {daysLeft > 0 && left > 0 && (
                  <div className="mt-1 font-mono text-[11px] text-muted/80">
                    ({fmt(flexLimit)} − {fmt(flexSpent)}) ÷ {daysLeft} days
                  </div>
                )}
              </div>
            </div>
            <div className="mt-6 text-xs font-medium uppercase tracking-[0.14em] text-muted">Flexible spending · {fmt(flexSpent, { whole: true })} of {fmt(flexLimit, { whole: true })}</div>
            <div className="relative mt-2 h-3 rounded-full bg-white/[0.06]">
              <div className="bar-fill h-full rounded-full" style={{ width: `${Math.min(100, flexPct)}%`, background: `linear-gradient(90deg, #2dd4bf, ${overall.tone})` }} />
              {pace < 100 && <div className="pace-marker absolute -top-1 h-5 w-1 rounded-full bg-ink" style={{ left: `${pace}%` }} title="Where you'd be at an even pace" />}
            </div>
            <div className="mt-2 flex justify-between text-xs text-muted">
              <span>{flexPct}% used · all budgets {totalPct}%</span>
              {pace < 100 && <span>White marker: {pace}% of the month gone</span>}
            </div>
          </Glass>

          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {rows.map(({ b, limit, spent, spentPct, fixed }, i) => {
              const s = status(spentPct, pace, fixed);
              const tone = categoryTone(b.category);
              return (
                <Glass as="article" tilt key={b.id} className="rise" style={{ ["--i" as string]: i + 1 }}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <span className="h-8 w-8 rounded-xl" style={{ background: `${tone}26`, boxShadow: `inset 0 0 0 1px ${tone}55` }} aria-hidden />
                      <div>
                        <div className="font-semibold">{categoryLabel(b.category)}</div>
                        <div className="text-xs" style={{ color: s.tone }}>{s.label}</div>
                      </div>
                    </div>
                    <div className="text-right text-sm">
                      <div className="font-display text-lg font-semibold tabular-nums">{fmt(spent, { whole: true })}</div>
                      <LimitEditor b={b} onSaved={reload} />
                    </div>
                  </div>
                  <div className="relative mt-4 h-2 rounded-full bg-white/[0.06]">
                    <div className="bar-fill h-full rounded-full" style={{ width: `${Math.min(100, spentPct)}%`, background: spentPct > 100 ? "#ff6b6b" : tone, boxShadow: `0 0 12px ${spentPct > 100 ? "#ff6b6b" : tone}66` }} />
                    {pace < 100 && !fixed && <div className="pace-marker absolute -top-1 h-4 w-0.5 rounded-full bg-ink/80" style={{ left: `${pace}%` }} />}
                  </div>
                  <div className="mt-2 text-xs text-muted tabular-nums">
                    {spent > limit ? <span className="text-coral">{fmt(spent - limit)} over</span> : <>{fmt(limit - spent)} left</>}{fixed && <span className="text-muted/60"> · fixed bill</span>}
                  </div>
                </Glass>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
