import { ArrowUpRight, Calculator, ChevronDown, Sparkles, Target, TrendingUp, Wallet } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { BankConnect } from "../components/BankConnect";
import { Glass } from "../components/Glass";
import { GoalRing } from "../components/GoalRing";
import { CountUpMoney } from "../components/Money";
import { MoneyFlow } from "../components/MoneyFlow";
import { categoryLabel } from "../lib/categories";
import type { Account } from "../lib/api";
import { fmt, toCents } from "../lib/money";
import { DEMO_USER_ID, useApi } from "../lib/useApi";
import { computeDashboard, SAMPLE_ACCOUNTS, SAMPLE_GOALS } from "../lib/sample";

function greeting(d = new Date()) {
  const h = d.getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

function Briefing({ data }: { data: ReturnType<typeof computeDashboard> }) {
  const [showMath, setShowMath] = useState(false);
  const top = data.overBudget[0];
  const ahead = data.aheadOfPlan >= 0;
  return (
    <Glass className="rise overflow-hidden md:p-8" style={{ ["--i" as string]: 0 }}>
      <div aria-hidden className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-lime/10 blur-3xl" />
      <div className="flex items-center gap-2 text-sm font-semibold text-lime">
        <Sparkles className="h-4 w-4" /> Your accountant
        <span className="ml-2 rounded-full border border-white/10 px-2 py-0.5 text-[11px] font-medium text-muted">sample data</span>
      </div>
      <p className="mt-4 max-w-3xl font-display text-2xl font-semibold leading-snug tracking-tight md:text-[34px] md:leading-[1.2]">
        {greeting()}, Omar. You've put{" "}
        <span className={ahead ? "text-lime" : "text-coral"}>
          {fmt(Math.abs(data.aheadOfPlan), { whole: true })} {ahead ? "more" : "less"}
        </span>{" "}
        toward your goals than planned this month.
      </p>
      {top && (
        <p className="mt-3 text-[15px] text-muted">
          {categoryLabel(top.category)} is <span className="text-ink">{fmt(top.over, { whole: true })} over</span> its{" "}
          {fmt(top.budget, { whole: true })} budget.
        </p>
      )}

      <button onClick={() => setShowMath((s) => !s)} aria-expanded={showMath}
        className="mt-5 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-1.5 text-xs font-medium text-ink transition-colors hover:bg-white/[0.08]">
        <Calculator className="h-3.5 w-3.5 text-lime" /> Show the math
        <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showMath ? "rotate-180" : ""}`} />
      </button>
      {showMath && (
        <div className="mt-4 grid gap-3 rounded-2xl border border-white/[0.06] bg-midnight/50 p-4 font-mono text-[13px] text-muted animate-fade md:grid-cols-2">
          <div>
            <div className="mb-1 text-ink">Goals vs plan</div>
            {SAMPLE_GOALS.map((g) => (
              <div key={g.name} className="flex justify-between"><span>{g.name} plan</span><span className="tabular-nums">{fmt(g.monthlyPlan)}</span></div>
            ))}
            <div className="mt-1 flex justify-between border-t border-white/10 pt-1"><span>Planned total</span><span className="tabular-nums">{fmt(data.planned)}</span></div>
            <div className="flex justify-between"><span>Sent to goals</span><span className="tabular-nums">{fmt(data.month.toGoals)}</span></div>
            <div className="flex justify-between text-ink"><span>Difference</span><span className="tabular-nums">{fmt(data.aheadOfPlan, { sign: true })}</span></div>
          </div>
          {top && (
            <div>
              <div className="mb-1 text-ink">{categoryLabel(top.category)} budget</div>
              <div className="flex justify-between"><span>Spent</span><span className="tabular-nums">{fmt(top.spent)}</span></div>
              <div className="flex justify-between"><span>Budget</span><span className="tabular-nums">{fmt(top.budget)}</span></div>
              <div className="flex justify-between border-t border-white/10 pt-1 text-ink"><span>Over by</span><span className="tabular-nums">{fmt(top.over)}</span></div>
            </div>
          )}
        </div>
      )}
    </Glass>
  );
}

export default function Dashboard() {
  const data = computeDashboard();
  const changeUp = data.netChange - data.month.netChangeLastMonth;
  const { data: apiAccounts, reload } = useApi<Account[]>(`/accounts/?user_id=${DEMO_USER_ID}`);
  // Once a sandbox bank is linked, balances come from real (sandbox) accounts.
  const linked = (apiAccounts ?? []).filter((a) => a.linked);
  const live = linked.length > 0;
  const accounts = live
    ? linked.map((a) => ({ name: a.name, type: a.type, balance: toCents(a.balance) }))
    : SAMPLE_ACCOUNTS;
  const netWorth = accounts.reduce((s, a) => s + a.balance, 0);
  const investments = accounts.filter((a) => a.type === "investment").reduce((s, a) => s + a.balance, 0);

  return (
    <div className="space-y-6">
      <Briefing data={data} />
      <BankConnect onSynced={reload} />

      <div className="grid gap-6 lg:grid-cols-5">
        <Glass className="rise lg:col-span-3 md:p-8" style={{ ["--i" as string]: 1 }}>
          <div className="flex items-center gap-2 text-sm text-muted"><Wallet className="h-4 w-4" /> Net worth
            {live && <span className="rounded-full bg-teal/15 px-2 py-0.5 text-[11px] font-medium text-teal">live · sandbox</span>}</div>
          <CountUpMoney key={netWorth} cents={netWorth} whole className="mt-2 block font-display text-5xl font-bold tracking-tight tabular-nums md:text-[64px] md:leading-none" />
          <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
            <span className="flex items-center gap-1 rounded-full bg-lime/15 px-2.5 py-1 font-semibold text-lime">
              <ArrowUpRight className="h-3.5 w-3.5" /> {fmt(data.netChange, { whole: true, sign: true })} this month
            </span>
            <span className="text-muted">{fmt(changeUp, { whole: true, sign: true })} vs last month</span>
          </div>
          <div className="mt-8">
            <div className="mb-3 text-xs font-medium uppercase tracking-[0.14em] text-muted">Where this month's money went</div>
            <MoneyFlow income={data.month.income} outs={[
              { label: "Goals", cents: data.month.toGoals, tone: "#c6f135" },
              { label: "Investing", cents: data.month.invested, tone: "#2dd4bf" },
              { label: "Spending", cents: data.month.spending, tone: "#ff8a5c" },
            ]} />
          </div>
        </Glass>

        <div className="grid gap-6 lg:col-span-2">
          <Glass tilt className="rise" style={{ ["--i" as string]: 2 }}>
            <div className="flex items-center gap-2 text-sm text-muted"><TrendingUp className="h-4 w-4" /> Investments</div>
            <CountUpMoney key={investments} cents={investments} whole className="mt-2 block font-display text-4xl font-bold tabular-nums" />
            <p className="mt-2 text-sm text-muted">{fmt(data.month.invested, { whole: true })} added this month.</p>
          </Glass>
          <Glass tilt className="rise" style={{ ["--i" as string]: 3 }}>
            <div className="text-sm text-muted">Accounts{!live && " · sample"}</div>
            <ul className="mt-3 space-y-2.5">
              {accounts.map((a) => (
                <li key={a.name} className="flex items-center justify-between text-sm">
                  <span className="text-ink/90">{a.name}</span>
                  <span className={`tabular-nums font-medium ${a.balance < 0 ? "text-coral" : "text-ink"}`}>{fmt(a.balance)}</span>
                </li>
              ))}
            </ul>
          </Glass>
        </div>
      </div>

      <Glass className="rise" style={{ ["--i" as string]: 4 }}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-display text-lg font-bold"><Target className="h-5 w-5 text-gold" /> Goals</div>
          <Link to="/goals" className="text-sm text-muted hover:text-ink">All goals →</Link>
        </div>
        <div className="mt-5 grid gap-4 md:grid-cols-3">
          {data.goals.map((g) => (
            <Glass as="article" tilt key={g.name} className="flex items-center gap-4 !rounded-2xl !p-4">
              <GoalRing pct={g.pct} tone={g.tone} />
              <div className="min-w-0">
                <div className="truncate font-semibold">{g.name}</div>
                <div className="text-sm tabular-nums text-muted">{fmt(g.saved, { whole: true })} of {fmt(g.target, { whole: true })}</div>
                <div className="mt-1 text-xs text-muted">
                  <span className="text-ink">{g.monthsLeft} mo</span> to go at {fmt(g.monthlyPlan, { whole: true })}/mo
                </div>
              </div>
            </Glass>
          ))}
        </div>
      </Glass>

      <p className="text-center text-xs text-muted/70">
        {live ? "Balances are live from your sandbox bank; the briefing and money flow still use sample data." : "Dashboard uses sample data until your sandbox bank is linked."} Press <kbd className="kbd">⌘</kbd> <kbd className="kbd">K</kbd> to jump anywhere.
      </p>
    </div>
  );
}
