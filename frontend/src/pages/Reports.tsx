import { ArrowDownRight, ArrowUpRight, Calculator } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { Glass } from "../components/Glass";
import { CountUpMoney } from "../components/Money";
import { MonthSwitcher } from "../components/MonthSwitcher";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { Skeleton } from "../components/Skeleton";
import type { MonthlyReport } from "../lib/api";
import { categoryLabel, categoryTone } from "../lib/categories";
import { currentMonth, fmt, monthLabel, pct, shiftMonth, toCents } from "../lib/money";
import { DEMO_USER_ID, useApi } from "../lib/useApi";

function Delta({ now, before, invert = true }: { now: number; before: number; invert?: boolean }) {
  const diff = now - before;
  if (diff === 0) return <span className="text-xs text-muted">no change</span>;
  const good = invert ? diff < 0 : diff > 0;
  const Icon = diff > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ${good ? "bg-lime/15 text-lime" : "bg-coral/15 text-coral"}`}>
      <Icon className="h-3 w-3" /> {fmt(Math.abs(diff), { whole: true })}
    </span>
  );
}

export default function Reports() {
  const [params, setParams] = useSearchParams();
  const month = params.get("month") ?? currentMonth();
  const { data, error, loading, reload } = useApi<MonthlyReport>(`/reports/monthly?user_id=${DEMO_USER_ID}&month=${month}`);
  const partial = month === currentMonth();

  const income = data ? toCents(data.income_amount) : 0;
  const spent = data ? toCents(data.spent_amount) : 0;
  const prevSpent = data ? toCents(data.previous_spent_amount) : 0;
  const kept = income - spent;
  const cats = (data?.categories ?? []).map((c) => ({ ...c, now: toCents(c.spent_amount), before: toCents(c.previous_amount) }));
  const maxBar = Math.max(1, ...cats.map((c) => Math.max(c.now, c.before)));
  const top = cats[0];

  return (
    <div>
      <PageHeader eyebrow="Monthly report" title={monthLabel(month)}>
        <MonthSwitcher month={month} onChange={(m) => setParams({ month: m }, { replace: true })} />
      </PageHeader>

      {error && <ErrorNote message={error} onRetry={reload} />}
      {loading && !data ? (
        <div className="space-y-4"><div className="grid gap-4 md:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-32" />)}</div><Skeleton className="h-96" /></div>
      ) : data && (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <Glass tilt className="rise" style={{ ["--i" as string]: 0 }}>
              <div className="text-sm text-muted">Spent{partial ? " so far" : ""}</div>
              <CountUpMoney cents={spent} whole className="mt-1 block font-display text-4xl font-bold tabular-nums" />
              <div className="mt-2 flex items-center gap-2 text-xs text-muted">
                {partial ? (
                  <>Month in progress · {monthLabel(shiftMonth(month, -1)).split(" ")[0]} total {fmt(prevSpent, { whole: true })}</>
                ) : (
                  <><Delta now={spent} before={prevSpent} /> vs {monthLabel(shiftMonth(month, -1)).split(" ")[0]}</>
                )}
              </div>
            </Glass>
            <Glass tilt className="rise" style={{ ["--i" as string]: 1 }}>
              <div className="text-sm text-muted">Came in</div>
              <CountUpMoney cents={income} whole className="mt-1 block font-display text-4xl font-bold tabular-nums text-lime" />
              <div className="mt-2 text-xs text-muted">{data.transaction_count} transactions this month</div>
            </Glass>
            <Glass tilt className="rise" style={{ ["--i" as string]: 2 }}>
              <div className="text-sm text-muted">Kept</div>
              <CountUpMoney cents={kept} whole className={`mt-1 block font-display text-4xl font-bold tabular-nums ${kept < 0 ? "text-coral" : ""}`} />
              <div className="mt-2 flex items-center gap-1.5 font-mono text-[11px] text-muted">
                <Calculator className="h-3 w-3 text-lime" /> {fmt(income, { whole: true })} in − {fmt(spent, { whole: true })} out
                {income > 0 && <> = {pct(kept, income)}%</>}
              </div>
            </Glass>
          </div>

          <Glass className="rise mt-4 md:p-8" style={{ ["--i" as string]: 3 }}>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="font-display text-xl font-bold">Where it went</h2>
              <div className="flex items-center gap-4 text-xs text-muted">
                <span className="flex items-center gap-1.5"><span className="h-2 w-4 rounded-full bg-lime" /> {monthLabel(month).split(" ")[0]}</span>
                <span className="flex items-center gap-1.5"><span className="h-2 w-4 rounded-full bg-white/15" /> {monthLabel(shiftMonth(month, -1)).split(" ")[0]}</span>
              </div>
            </div>
            {top && top.now > 0 && (
              <p className="mt-2 text-sm text-muted">
                {categoryLabel(top.category)} was your biggest category at <span className="text-ink">{fmt(top.now, { whole: true })}</span>, {pct(top.now, spent)}% of spending.
              </p>
            )}
            {cats.length === 0 ? (
              <p className="py-10 text-center text-sm text-muted">No spending recorded for this month.</p>
            ) : (
              <ul className="mt-6 space-y-4">
                {cats.map((c, i) => {
                  const tone = categoryTone(c.category);
                  return (
                    <li key={c.category} className="rise grid grid-cols-[7.5rem_1fr_auto] items-center gap-4" style={{ ["--i" as string]: i + 4 }}>
                      <span className="flex items-center gap-2 text-sm">
                        <span className="h-2 w-2 rounded-full" style={{ background: tone }} />{categoryLabel(c.category)}
                      </span>
                      <div className="space-y-1">
                        <div className="h-2.5 rounded-full bg-white/[0.04]">
                          <div className="bar-fill h-full rounded-full" style={{ width: `${(c.now * 100) / maxBar}%`, background: tone, boxShadow: `0 0 10px ${tone}55` }} />
                        </div>
                        <div className="h-1 rounded-full">
                          <div className="bar-fill h-full rounded-full bg-white/15" style={{ width: `${(c.before * 100) / maxBar}%` }} />
                        </div>
                      </div>
                      <div className={`flex ${partial ? "w-24" : "w-36"} items-center justify-end gap-2`}>
                        <span className="font-display font-semibold tabular-nums">{fmt(c.now, { whole: true })}</span>
                        {!partial && <Delta now={c.now} before={c.before} />}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </Glass>
        </>
      )}
    </div>
  );
}
