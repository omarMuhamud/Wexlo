import { Copy, Pencil, Plus, X } from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Glass } from "../components/Glass";
import { CountUpMoney } from "../components/Money";
import { MonthSwitcher } from "../components/MonthSwitcher";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { Skeleton } from "../components/Skeleton";
import { api, type BudgetStatus } from "../lib/api";
import { categoryLabel, categoryTone } from "../lib/categories";
import { type Cents, currentMonth, fmt, monthLabel, pct, shiftMonth, toCents } from "../lib/money";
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

function AddBudget({ month, taken, onDone }: { month: string; taken: Set<string>; onDone: () => void }) {
  const { data: cats } = useApi<string[]>(`/transactions/categories?user_id=${DEMO_USER_ID}`);
  const [category, setCategory] = useState("");
  const [amount, setAmount] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const options = (cats ?? []).filter((c) => !["income", "transfer"].includes(c) && !taken.has(c));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const n = Number(amount);
    if (!category.trim()) return setError("Pick a category.");
    if (!Number.isFinite(n) || n <= 0) return setError("Enter a monthly limit above $0.");
    setSaving(true);
    setError(null);
    try {
      await api("/budgets/", {
        method: "POST",
        body: JSON.stringify({ user_id: DEMO_USER_ID, category: category.trim(), month, limit_amount: n }),
      });
      setCategory("");
      setAmount("");
      onDone();
    } catch (err) {
      setError((err as Error).message.startsWith("409") ? "That category already has a budget this month." : (err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Glass className="rise mb-4 animate-pop">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-48 flex-1 flex-col gap-1.5 text-xs text-muted">
          Category
          <input list="budget-cats" value={category} onChange={(e) => setCategory(e.target.value)} autoFocus
            placeholder="e.g. dining"
            className="rounded-xl border border-white/10 bg-midnight/60 px-3 py-2 text-sm text-ink placeholder:text-muted/60 focus:outline-none focus:ring-1 focus:ring-lime" />
          <datalist id="budget-cats">{options.map((c) => <option key={c} value={c}>{categoryLabel(c)}</option>)}</datalist>
        </label>
        <label className="flex w-40 flex-col gap-1.5 text-xs text-muted">
          Monthly limit
          <span className="flex items-center rounded-xl border border-white/10 bg-midnight/60 px-3 focus-within:ring-1 focus-within:ring-lime">
            <span className="text-muted">$</span>
            <input type="number" min="1" step="0.01" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)}
              className="w-full bg-transparent px-1 py-2 text-sm text-ink tabular-nums focus:outline-none" placeholder="300" />
          </span>
        </label>
        <button type="submit" disabled={saving}
          className="rounded-full bg-lime px-5 py-2 text-sm font-semibold text-midnight transition-transform hover:scale-[1.03] disabled:opacity-60">
          {saving ? "Saving…" : "Add budget"}
        </button>
      </form>
      {options.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {options.slice(0, 8).map((c) => (
            <button key={c} type="button" onClick={() => setCategory(c)}
              className="flex items-center gap-1.5 rounded-full border border-white/[0.08] px-2.5 py-1 text-xs text-muted hover:text-ink">
              <span className="h-1.5 w-1.5 rounded-full" style={{ background: categoryTone(c) }} />{categoryLabel(c)}
            </button>
          ))}
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-xs text-coral">{error}</p>}
    </Glass>
  );
}

export default function Budgets() {
  const [params, setParams] = useSearchParams();
  const month = params.get("month") ?? currentMonth();
  const { data, error, loading, reload } = useApi<BudgetStatus[]>(`/budgets/?user_id=${DEMO_USER_ID}&month=${month}`);
  const { pace, daysLeft } = monthPace(month);
  const [adding, setAdding] = useState(false);
  const [copying, setCopying] = useState(false);
  const prevMonth = shiftMonth(month, -1);

  async function copyLast() {
    setCopying(true);
    try {
      await api("/budgets/copy", { method: "POST", body: JSON.stringify({ user_id: DEMO_USER_ID, from_month: prevMonth, to_month: month }) });
      reload();
    } finally {
      setCopying(false);
    }
  }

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
        <button onClick={() => setAdding((a) => !a)} aria-expanded={adding}
          className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-2 text-sm font-medium hover:bg-white/[0.08]">
          {adding ? <X className="h-4 w-4" /> : <Plus className="h-4 w-4" />} {adding ? "Close" : "Add budget"}
        </button>
        <MonthSwitcher month={month} onChange={(m) => setParams({ month: m }, { replace: true })} />
      </PageHeader>

      {adding && <AddBudget month={month} taken={new Set(rows.map((r) => r.b.category.toLowerCase()))} onDone={reload} />}
      {error && <ErrorNote message={error} onRetry={reload} />}

      {loading && !data ? (
        <div className="space-y-4"><Skeleton className="h-44" /><div className="grid gap-4 md:grid-cols-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28" />)}</div></div>
      ) : rows.length === 0 && !error ? (
        <Glass className="py-14 text-center">
          <div className="font-display text-lg font-semibold">No budgets for {monthLabel(month)}</div>
          <p className="mt-1 text-sm text-muted">Set a monthly cap per category and Wexlo tracks your pace against it.</p>
          <div className="mt-5 flex flex-wrap justify-center gap-2">
            <button onClick={() => setAdding(true)} className="inline-flex items-center gap-1.5 rounded-full bg-lime px-4 py-2 text-sm font-semibold text-midnight">
              <Plus className="h-4 w-4" /> Add a budget
            </button>
            <button onClick={copyLast} disabled={copying} className="inline-flex items-center gap-1.5 rounded-full border border-white/10 px-4 py-2 text-sm hover:bg-white/[0.06] disabled:opacity-60">
              <Copy className="h-4 w-4" /> {copying ? "Copying…" : `Copy ${monthLabel(prevMonth).split(" ")[0]}'s budgets`}
            </button>
          </div>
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
              <div className="md:text-right">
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
