import { CalendarClock, Calculator, ChevronDown, Plus, Sparkles, Target, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { Celebrate } from "../components/Celebrate";
import { Glass } from "../components/Glass";
import { GoalRing } from "../components/GoalRing";
import { MathList } from "../components/MathList";
import { MonthPicker } from "../components/MonthPicker";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { ProjectionChart } from "../components/ProjectionChart";
import { Skeleton } from "../components/Skeleton";
import { api, type Contribution, type GoalPlan, type GoalStatus, type Plan, type WhatIf } from "../lib/api";
import { categoryLabel } from "../lib/categories";
import { currencySymbol, currentMonth, fmt, pct, toCents } from "../lib/money";
import { useApi } from "../lib/useApi";

const TONES = ["#c6f135", "#2dd4bf", "#f5c518", "#a78bfa", "#ff8a5c"];
const STATUS: Record<GoalStatus, { label: string; tone: string }> = {
  on_track: { label: "On track", tone: "#c6f135" },
  at_risk: { label: "At risk", tone: "#f5c518" },
  done: { label: "Done", tone: "#2dd4bf" },
  overdue: { label: "Past due", tone: "#ff6b6b" },
};
const MILESTONES = [25, 50, 75, 100];
const monthYear = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", { month: "short", year: "numeric" });

function StatusChip({ s }: { s: GoalStatus }) {
  const v = STATUS[s];
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold" style={{ background: `${v.tone}1f`, color: v.tone }}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: v.tone }} /> {v.label}
    </span>
  );
}

function NewGoal({ onCreated, onClose }: { onCreated: () => void; onClose: () => void }) {
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [saved, setSaved] = useState("");
  const [due, setDue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const input = "rounded-xl border border-white/10 bg-midnight/60 px-3 py-2.5 text-sm text-ink placeholder:text-muted/60 focus:outline-none focus:ring-1 focus:ring-lime";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim() || !(Number(target) > 0) || !/^\d{4}-\d{2}$/.test(due)) return setError("Add a name, a target amount and a month.");
    setBusy(true);
    setError(null);
    try {
      await api("/goals/", { method: "POST", body: JSON.stringify({
        name: name.trim(), target_amount: Number(target), saved_amount: Number(saved) || 0, target_date: `${due}-01`,
      }) });
      onCreated();
      onClose();
    } catch (err) {
      const m = (err as Error).message;
      setError(m.includes("past") ? "Pick a month in the future." : m.startsWith("422") ? "Check the amount and month, then try again." : "Couldn't save the goal. Is the API running?");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Glass className="mb-6 animate-pop">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="font-display text-lg font-bold">New goal</h2>
        <button onClick={onClose} aria-label="Close" className="rounded-full p-1 text-muted hover:text-ink"><X className="h-4 w-4" /></button>
      </div>
      <form onSubmit={submit} className="grid gap-3 md:grid-cols-[2fr_1fr_1fr_1fr_auto] md:items-end">
        <label className="flex flex-col gap-1.5 text-xs text-muted">What for?
          <input className={input} value={name} onChange={(e) => setName(e.target.value)} placeholder="New car" autoFocus />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-muted">Target ($)
          <input className={input} type="number" min="1" step="0.01" inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} placeholder="12500" />
        </label>
        <div className="flex flex-col gap-1.5 text-xs text-muted">By
          <MonthPicker value={due} onChange={setDue} min={currentMonth()} label="Choose month" />
        </div>
        <label className="flex flex-col gap-1.5 text-xs text-muted">Already saved ($)
          <input className={input} type="number" min="0" step="0.01" inputMode="decimal" value={saved} onChange={(e) => setSaved(e.target.value)} placeholder="0" />
        </label>
        <button disabled={busy} className="rounded-full bg-lime px-5 py-2.5 text-sm font-semibold text-midnight disabled:opacity-60">{busy ? "Saving…" : "Create"}</button>
      </form>
      {error && <p role="alert" className="mt-2 text-xs text-coral">{error}</p>}
    </Glass>
  );
}

function WhatIfPanel({ g, tone, capacity }: { g: GoalPlan; tone: string; capacity: number | null }) {
  const required = toCents(g.required_monthly);
  const max = Math.max(required * 2, toCents(capacity ?? 0), 10000);
  const [monthly, setMonthly] = useState(Math.max(required, 0));
  const [cat, setCat] = useState("");
  const [cut, setCut] = useState(0);
  const [result, setResult] = useState<WhatIf | null>(null);
  const [showMath, setShowMath] = useState(false);
  const { data: cats } = useApi<string[]>("/transactions/categories");
  const cutOptions = (cats ?? []).filter((c) => !["income", "transfer", "rent"].includes(c));

  useEffect(() => {
    const qs = new URLSearchParams({ monthly: (monthly / 100).toFixed(2) });
    if (cat && cut > 0) {
      qs.set("cut_category", cat);
      qs.set("cut_amount", (cut / 100).toFixed(2));
    }
    const id = setTimeout(() => api<WhatIf>(`/goals/${g.id}/what-if?${qs}`).then(setResult).catch(() => undefined), 90);
    return () => clearTimeout(id);
  }, [g.id, monthly, cat, cut]);

  const avg = result?.category_avg_monthly != null ? toCents(result.category_avg_monthly) : null;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-display text-lg font-bold">What if…</h3>
        {result && (
          <div className="text-right">
            <div className={`font-display text-2xl font-bold ${result.on_time ? "text-lime" : "text-gold"}`} aria-live="polite">
              {result.finish ? monthYear(result.finish) : "Never"}
            </div>
            <div className="text-xs text-muted">
              {result.finish ? (result.on_time ? "on time" : `after your ${monthYear(g.target_date)} target`) : "at $0 a month"}
            </div>
          </div>
        )}
      </div>

      <label className="block">
        <span className="flex justify-between text-sm"><span className="text-muted">I put in each month</span>
          <span className="font-display font-semibold tabular-nums">{fmt(monthly, { whole: true })}</span></span>
        <input className="wx-range w-full" type="range" min={0} max={max} step={500} value={monthly}
          onChange={(e) => setMonthly(Number(e.target.value))} aria-label="Monthly amount" />
        <span className="flex justify-between text-[11px] text-muted"><span>{fmt(0)}</span>
          <button type="button" onClick={() => setMonthly(required)} className="text-ink/80 underline-offset-2 hover:underline">needed: {fmt(required, { whole: true })}</button>
          <span>{fmt(max, { whole: true })}</span></span>
      </label>

      <div className="grid gap-3 sm:grid-cols-[1fr_2fr] sm:items-end">
        <label className="flex flex-col gap-1.5 text-xs text-muted">And cut back on
          <select value={cat} onChange={(e) => { setCat(e.target.value); setCut(0); }}
            className="rounded-xl border border-white/10 bg-midnight/60 px-3 py-2 text-sm text-ink focus:outline-none focus:ring-1 focus:ring-lime">
            <option value="">Nothing</option>
            {cutOptions.map((c) => <option key={c} value={c}>{categoryLabel(c)}</option>)}
          </select>
        </label>
        {cat && (
          <label className="block">
            <span className="flex justify-between text-sm"><span className="text-muted">by</span>
              <span className="font-display font-semibold tabular-nums">{fmt(cut, { whole: true })}/mo</span></span>
            <input className="wx-range w-full" type="range" min={0} max={Math.max(avg ?? 0, 5000)} step={500} value={cut}
              onChange={(e) => setCut(Number(e.target.value))} aria-label={`Monthly cut to ${cat}`} />
            {avg != null && <span className="text-[11px] text-muted">You average {fmt(avg, { whole: true })}/mo on {categoryLabel(cat).toLowerCase()}</span>}
          </label>
        )}
      </div>

      {result && <ProjectionChart points={result.projection} target={g.target_amount} targetDate={g.target_date} tone={tone} />}
      {result && (
        <>
          <button onClick={() => setShowMath((s) => !s)} aria-expanded={showMath}
            className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs font-medium hover:bg-white/[0.08]">
            <Calculator className="h-3.5 w-3.5 text-lime" /> Show the math <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showMath ? "rotate-180" : ""}`} />
          </button>
          {showMath && <MathList steps={result.math} />}
        </>
      )}
      <p className="text-[11px] text-muted/70">A projection, not advice. Wexlo never moves money; you decide what to set aside.</p>
    </div>
  );
}

function GoalSheet({ g, tone, capacity, onClose, onChanged, onMilestone }: {
  g: GoalPlan; tone: string; capacity: number | null; onClose: () => void; onChanged: () => void; onMilestone: (m: string) => void;
}) {
  const contributions = useApi<Contribution[]>(`/goals/${g.id}/contributions`);
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const target = toCents(g.target_amount);
  const saved = toCents(g.saved_amount);
  const p = pct(saved, target);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    const n = Number(amount);
    if (!n) return setError("Enter an amount (negative to take money out).");
    setBusy(true);
    setError(null);
    try {
      const updated = await api<{ saved_amount: number }>(`/goals/${g.id}/contributions`, {
        method: "POST", body: JSON.stringify({ amount: n, note: note.trim() || null }),
      });
      const after = pct(toCents(updated.saved_amount), target);
      const hit = MILESTONES.filter((m) => p < m && after >= m).at(-1);
      if (hit) onMilestone(hit === 100 ? `${g.name}: done! 🎉` : `${g.name}: ${hit}% there!`);
      setAmount("");
      setNote("");
      contributions.reload();
      onChanged();
    } catch (err) {
      setError((err as Error).message.includes("below") ? "That would take the goal below $0." : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm(`Delete "${g.name}" and its history?`)) return;
    await api(`/goals/${g.id}`, { method: "DELETE" });
    onChanged();
    onClose();
  }

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-midnight/70 backdrop-blur-sm md:items-center md:p-6 animate-fade" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label={g.name} onMouseDown={(e) => e.stopPropagation()}
        className="glass sheet-enter safe-bottom max-h-[92vh] w-full max-w-3xl overflow-y-auto !rounded-b-none md:!rounded-3xl md:!p-8">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-5">
            <GoalRing pct={p} tone={tone} size={104} />
            <div>
              <h2 className="font-display text-2xl font-bold">{g.name}</h2>
              <div className="mt-0.5 tabular-nums text-muted">{fmt(saved)} of {fmt(target)}</div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
                <StatusChip s={g.status} />
                <span className="inline-flex items-center gap-1"><CalendarClock className="h-3.5 w-3.5" /> by {monthYear(g.target_date)}</span>
              </div>
            </div>
          </div>
          <button onClick={onClose} aria-label="Close" className="rounded-full p-1.5 text-muted hover:bg-white/10 hover:text-ink"><X className="h-5 w-5" /></button>
        </div>

        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <MathList title="The plan" steps={g.math} />
          <div className="space-y-3">
            <form onSubmit={add} className="rounded-2xl border border-white/[0.06] p-4">
              <div className="mb-2 text-sm font-medium">Log money set aside</div>
              <div className="flex gap-2">
                <span className="flex flex-1 items-center rounded-xl border border-white/10 bg-midnight/60 px-3 focus-within:ring-1 focus-within:ring-lime">
                  <span className="text-muted">{currencySymbol()}</span>
                  <input type="number" step="0.01" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="200"
                    aria-label="Amount" className="w-full bg-transparent px-1 py-2 text-sm tabular-nums focus:outline-none" />
                </span>
                <button disabled={busy} className="rounded-full bg-lime px-4 text-sm font-semibold text-midnight disabled:opacity-60"><Plus className="h-4 w-4" /></button>
              </div>
              <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note (optional)" aria-label="Note" maxLength={140}
                className="mt-2 w-full rounded-xl border border-white/10 bg-midnight/60 px-3 py-2 text-sm placeholder:text-muted/60 focus:outline-none focus:ring-1 focus:ring-lime" />
              {error && <p role="alert" className="mt-2 text-xs text-coral">{error}</p>}
            </form>
            <ul className="max-h-40 space-y-1 overflow-y-auto text-sm">
              {(contributions.data ?? []).map((c) => (
                <li key={c.id} className="flex justify-between rounded-lg px-2 py-1 hover:bg-white/[0.03]">
                  <span className="text-muted">{new Date(`${c.date}T00:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" })}{c.note ? ` · ${c.note}` : ""}</span>
                  <span className={`tabular-nums ${c.amount < 0 ? "text-coral" : "text-ink"}`}>{fmt(toCents(c.amount), { sign: true })}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {g.status !== "done" && <div className="mt-8"><WhatIfPanel g={g} tone={tone} capacity={capacity} /></div>}

        <div className="mt-8 flex justify-end">
          <button onClick={remove} className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-coral"><Trash2 className="h-3.5 w-3.5" /> Delete goal</button>
        </div>
      </div>
    </div>,
    document.body,
  );
}

export default function Goals() {
  const { data, error, loading, reload } = useApi<Plan>("/goals/plan");
  const [adding, setAdding] = useState(false);
  const [openId, setOpenId] = useState<number | null>(null);
  const [celebration, setCelebration] = useState<string | null>(null);
  const [showMath, setShowMath] = useState(false);
  const goals = data?.goals ?? [];
  const toneOf = useMemo(() => new Map(goals.map((g, i) => [g.id, TONES[i % TONES.length]])), [goals]);
  const open = goals.find((g) => g.id === openId) ?? null;
  const clearCelebration = useCallback(() => setCelebration(null), []);

  const cap = data?.capacity_monthly != null ? toCents(data.capacity_monthly) : null;
  const need = data ? toCents(data.total_required_monthly) : 0;
  const short = data ? toCents(data.shortfall_monthly) : 0;

  return (
    <div>
      <PageHeader eyebrow="Goals" title="What you're building toward">
        <button onClick={() => setAdding((a) => !a)} aria-expanded={adding}
          className="inline-flex items-center gap-1.5 rounded-full bg-lime px-4 py-2 text-sm font-semibold text-midnight shadow-[0_0_24px_rgb(198_241_53/0.3)]">
          <Plus className="h-4 w-4" /> New goal
        </button>
      </PageHeader>

      {adding && <NewGoal onCreated={reload} onClose={() => setAdding(false)} />}
      {error && <ErrorNote message={error} onRetry={reload} />}

      {loading && !data ? (
        <div className="space-y-4"><Skeleton className="h-32" /><div className="grid gap-4 md:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-44" />)}</div></div>
      ) : goals.length === 0 ? (
        <Glass className="py-14 text-center">
          <Target className="mx-auto h-8 w-8 text-gold" />
          <div className="mt-3 font-display text-lg font-semibold">What are you saving for?</div>
          <p className="mt-1 text-sm text-muted">A car, a trip home, a safety net. Set a target and a month, and Wexlo works out the monthly plan.</p>
          <button onClick={() => setAdding(true)} className="mt-5 inline-flex items-center gap-1.5 rounded-full bg-lime px-4 py-2 text-sm font-semibold text-midnight"><Plus className="h-4 w-4" /> New goal</button>
        </Glass>
      ) : (
        <>
          <Glass className="rise mb-6 md:p-8" style={{ ["--i" as string]: 0 }}>
            <div className="flex items-center gap-2 text-sm font-semibold text-lime"><Sparkles className="h-4 w-4" /> Your plan</div>
            <p className="mt-3 max-w-3xl font-display text-xl font-semibold leading-snug md:text-2xl">
              {cap == null ? (
                <>Your goals need <span className="text-lime">{fmt(need, { whole: true })}/month</span>. Link a bank so Wexlo can check that against what you actually save.</>
              ) : short > 0 ? (
                <>Your goals need <span className="text-gold">{fmt(need, { whole: true })}/month</span>, but you've been keeping about {fmt(cap, { whole: true })}. That's <span className="text-gold">{fmt(short, { whole: true })} short</span>, so the earliest goals come first.</>
              ) : (
                <>Your goals need <span className="text-lime">{fmt(need, { whole: true })}/month</span>, and you've been keeping about {fmt(cap, { whole: true })}. <span className="text-lime">Everything fits.</span></>
              )}
            </p>
            {data!.math.length > 0 && (
              <>
                <button onClick={() => setShowMath((s) => !s)} aria-expanded={showMath}
                  className="mt-4 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs font-medium hover:bg-white/[0.08]">
                  <Calculator className="h-3.5 w-3.5 text-lime" /> Show the math <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showMath ? "rotate-180" : ""}`} />
                </button>
                {showMath && <div className="mt-3 max-w-md"><MathList steps={data!.math} /></div>}
              </>
            )}
          </Glass>

          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {goals.map((g, i) => {
              const tone = toneOf.get(g.id)!;
              const saved = toCents(g.saved_amount);
              const target = toCents(g.target_amount);
              const pace = toCents(g.pace_amount);
              return (
                <Glass as="article" tilt key={g.id} className="rise cursor-pointer" style={{ ["--i" as string]: i + 1 }}>
                  <button className="w-full text-left" onClick={() => setOpenId(g.id)} aria-label={`Open ${g.name}`}>
                    <div className="flex items-center gap-4">
                      <GoalRing pct={pct(saved, target)} tone={tone} size={92} />
                      <div className="min-w-0">
                        <div className="truncate font-display text-lg font-semibold">{g.name}</div>
                        <div className="text-sm tabular-nums text-muted">{fmt(saved, { whole: true })} of {fmt(target, { whole: true })}</div>
                        <div className="mt-1.5"><StatusChip s={g.status} /></div>
                      </div>
                    </div>
                    <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
                      <div className="rounded-xl bg-white/[0.03] px-3 py-2">
                        <div className="text-muted">Needs</div>
                        <div className="font-display text-sm font-semibold tabular-nums">{g.status === "done" ? "—" : `${fmt(toCents(g.required_monthly), { whole: true })}/mo`}</div>
                      </div>
                      <div className="rounded-xl bg-white/[0.03] px-3 py-2">
                        <div className="text-muted">{g.status === "at_risk" ? "At your pace" : "By"}</div>
                        <div className={`font-display text-sm font-semibold ${g.status === "at_risk" ? "text-gold" : ""}`}>
                          {g.status === "at_risk" ? (g.projected_date ? monthYear(g.projected_date) : "Not funded") : monthYear(g.target_date)}
                        </div>
                      </div>
                    </div>
                    {g.status !== "done" && pace !== 0 && (
                      <div className={`mt-2 text-xs ${pace > 0 ? "text-lime" : "text-muted"}`}>
                        {fmt(Math.abs(pace), { whole: true })} {pace > 0 ? "ahead of" : "behind"} a steady pace
                      </div>
                    )}
                  </button>
                </Glass>
              );
            })}
          </div>
        </>
      )}

      {open && (
        <GoalSheet g={open} tone={toneOf.get(open.id)!} capacity={data?.capacity_monthly ?? null}
          onClose={() => setOpenId(null)} onChanged={reload} onMilestone={setCelebration} />
      )}
      {celebration && <Celebrate message={celebration} onDone={clearCelebration} />}
    </div>
  );
}
