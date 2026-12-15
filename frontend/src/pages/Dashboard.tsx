import { ArrowDownRight, ArrowUpRight, Calculator, ChevronDown, Sparkles, Target, TrendingUp, Wallet } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { BankConnect } from "../components/BankConnect";
import { MpesaImport } from "../components/MpesaImport";
import { Glass } from "../components/Glass";
import { GoalRing } from "../components/GoalRing";
import { CountUpMoney } from "../components/Money";
import { type FlowOut, MoneyFlow } from "../components/MoneyFlow";
import type { Account, BudgetStatus, MonthlyReport, Plan } from "../lib/api";
import { categoryLabel, categoryTone } from "../lib/categories";
import { type Cents, currentMonth, fmt, pct, shiftMonth, toCents } from "../lib/money";
import { computeDashboard, SAMPLE_ACCOUNTS, SAMPLE_GOALS } from "../lib/sample";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/useApi";

type MathBlock = { title: string; rows: { label: string; cents: Cents; strong?: boolean; sign?: boolean }[] };
type GoalView = { name: string; saved: Cents; target: Cents; pct: number; tone: string; detail: ReactNode };
type View = {
  live: boolean;
  headline: ReactNode;
  sub: ReactNode | null;
  math: MathBlock[];
  netWorth: Cents;
  netChange: Cents;
  netChangePrev: Cents | null;
  investments: Cents;
  investedNote: string;
  income: Cents;
  flow: FlowOut[];
  accounts: { name: string; balance: Cents }[];
  goals: GoalView[];
};

const FIXED = new Set(["rent", "subscriptions", "utilities"]);
const GOAL_TONES = ["#c6f135", "#2dd4bf", "#f5c518", "#a78bfa", "#ff8a5c"];

function greeting(d = new Date()) {
  const h = d.getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

function sampleView(name: string): View {
  const d = computeDashboard();
  const top = d.overBudget[0];
  const ahead = d.aheadOfPlan >= 0;
  return {
    live: false,
    headline: (
      <>
        {greeting()}, {name}. You've put{" "}
        <span className={ahead ? "text-lime" : "text-coral"}>{fmt(Math.abs(d.aheadOfPlan), { whole: true })} {ahead ? "more" : "less"}</span>{" "}
        toward your goals than planned this month.
      </>
    ),
    sub: top ? <>{categoryLabel(top.category)} is <span className="text-ink">{fmt(top.over, { whole: true })} over</span> its {fmt(top.budget, { whole: true })} budget.</> : null,
    math: [
      {
        title: "Goals vs plan",
        rows: [
          ...SAMPLE_GOALS.map((g) => ({ label: `${g.name} plan`, cents: g.monthlyPlan })),
          { label: "Planned total", cents: d.planned },
          { label: "Sent to goals", cents: d.month.toGoals },
          { label: "Difference", cents: d.aheadOfPlan, strong: true, sign: true },
        ],
      },
      ...(top ? [{ title: `${categoryLabel(top.category)} budget`, rows: [
        { label: "Spent", cents: top.spent }, { label: "Budget", cents: top.budget }, { label: "Over by", cents: top.over, strong: true },
      ] }] : []),
    ],
    netWorth: d.netWorth,
    netChange: d.netChange,
    netChangePrev: d.month.netChangeLastMonth,
    investments: d.investments,
    investedNote: `${fmt(d.month.invested, { whole: true })} added this month.`,
    income: d.month.income,
    flow: [
      { label: "Goals", cents: d.month.toGoals, tone: "#c6f135" },
      { label: "Investing", cents: d.month.invested, tone: "#2dd4bf" },
      { label: "Spending", cents: d.month.spending, tone: "#ff8a5c" },
    ],
    accounts: SAMPLE_ACCOUNTS,
    goals: d.goals.map((g) => ({
      name: g.name, saved: g.saved, target: g.target, pct: g.pct, tone: g.tone,
      detail: <><span className="text-ink">{g.monthsLeft} mo</span> to go at {fmt(g.monthlyPlan, { whole: true })}/mo</>,
    })),
  };
}

function liveView(name: string, accounts: Account[], rep: MonthlyReport, prev: MonthlyReport | null, budgets: BudgetStatus[], plan: Plan | null): View {
  const goals = plan?.goals ?? [];
  const income = toCents(rep.income_amount);
  const spent = toCents(rep.spent_amount);
  const kept = income - spent;
  const cats = rep.categories.map((c) => ({ category: c.category, cents: toCents(c.spent_amount) })).filter((c) => c.cents > 0);

  // Budget status: flexible categories only, judged against how far through the month we are.
  const now = new Date();
  const daysInMonth = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();
  const daysLeft = daysInMonth - now.getDate() + 1;
  const b = budgets.map((x) => ({ category: x.category, limit: toCents(x.limit_amount), spent: toCents(x.spent_amount) }));
  const over = b.filter((x) => x.spent > x.limit).sort((x, y) => (y.spent - y.limit) - (x.spent - x.limit))[0];
  const flex = b.filter((x) => !FIXED.has(x.category));
  const flexLeft = flex.reduce((s, x) => s + x.limit - x.spent, 0);
  const perDay = flexLeft > 0 ? Math.floor(flexLeft / daysLeft) : 0;

  const math: MathBlock[] = [
    { title: "This month so far", rows: [
      { label: "Came in", cents: income },
      { label: "Spent", cents: spent },
      { label: "Kept", cents: kept, strong: true, sign: true },
    ] },
  ];
  let sub: ReactNode = null;
  const risky = goals.find((g) => g.status === "at_risk");
  const fmtMonth = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", { month: "short", year: "numeric" });
  if (risky && plan) {
    sub = risky.projected_date ? (
      <>Your <span className="text-ink">{risky.name}</span> goal is at risk: at the pace you can afford it lands in <span className="text-gold">{fmtMonth(risky.projected_date)}</span>, not {fmtMonth(risky.target_date)}.</>
    ) : (
      <>Your <span className="text-ink">{risky.name}</span> goal isn't funded yet: earlier goals use up what you've been keeping each month.</>
    );
    math.push({ title: `${risky.name} goal`, rows: [
      ...(plan.capacity_monthly != null ? [{ label: "You keep per month (avg)", cents: toCents(plan.capacity_monthly) }] : []),
      { label: "All goals need per month", cents: toCents(plan.total_required_monthly) },
      { label: `${risky.name} needs`, cents: toCents(risky.required_monthly) },
      { label: `${risky.name} gets`, cents: toCents(risky.allocated_monthly), strong: true },
    ] });
  } else if (over) {
    sub = <>{categoryLabel(over.category)} is <span className="text-ink">{fmt(over.spent - over.limit, { whole: true })} over</span> its {fmt(over.limit, { whole: true })} budget.</>;
    math.push({ title: `${categoryLabel(over.category)} budget`, rows: [
      { label: "Spent", cents: over.spent }, { label: "Budget", cents: over.limit }, { label: "Over by", cents: over.spent - over.limit, strong: true },
    ] });
  } else if (flex.length > 0 && flexLeft > 0) {
    sub = <>You can spend about <span className="text-ink">{fmt(perDay)}/day</span> on flexible categories for the next {daysLeft} days.</>;
    math.push({ title: "Flexible budget left", rows: [
      { label: "Caps (flexible)", cents: flex.reduce((s, x) => s + x.limit, 0) },
      { label: "Spent (flexible)", cents: flex.reduce((s, x) => s + x.spent, 0) },
      { label: "Left", cents: flexLeft },
      { label: `÷ ${daysLeft} days`, cents: perDay, strong: true },
    ] });
  } else if (cats[0]) {
    sub = <>{categoryLabel(cats[0].category)} is your biggest category at <span className="text-ink">{fmt(cats[0].cents, { whole: true })}</span>, {pct(cats[0].cents, spent)}% of spending.</>;
  }

  const headline = income > 0 ? (
    <>
      {greeting()}, {name}. You've kept{" "}
      <span className={kept >= 0 ? "text-lime" : "text-coral"}>{fmt(kept, { whole: true })}</span>{" "}
      of the {fmt(income, { whole: true })} that came in this month{kept >= 0 ? <> ({pct(kept, income)}%)</> : null}.
    </>
  ) : (
    <>{greeting()}, {name}. You've spent <span className="text-lime">{fmt(spent, { whole: true })}</span> so far this month, and no income has landed yet.</>
  );

  // Flow: income splits into the top spending categories, other spending, and what was kept.
  const top = cats.slice(0, 3);
  const rest = cats.slice(3).reduce((s, c) => s + c.cents, 0);
  const flow: FlowOut[] = [
    ...(kept > 0 ? [{ label: "Kept", cents: kept, tone: "#c6f135" }] : []),
    ...top.map((c) => ({ label: categoryLabel(c.category), cents: c.cents, tone: categoryTone(c.category) })),
    ...(rest > 0 ? [{ label: "Other spending", cents: rest, tone: "#8a94a6" }] : []),
  ];

  const views = accounts.map((a) => ({ name: a.name, type: a.type, balance: toCents(a.balance) }));
  const investments = views.filter((a) => a.type === "investment").reduce((s, a) => s + a.balance, 0);
  return {
    live: true,
    headline,
    sub,
    math,
    netWorth: views.reduce((s, a) => s + a.balance, 0),
    netChange: kept,
    netChangePrev: prev ? toCents(prev.income_amount) - toCents(prev.spent_amount) : null,
    investments,
    investedNote: investments ? `Across ${views.filter((a) => a.type === "investment").length} linked investment accounts.` : "No investment accounts linked yet.",
    income,
    flow,
    accounts: views,
    goals: goals.map((g, i) => {
      const saved = toCents(g.saved_amount);
      const target = toCents(g.target_amount);
      const monthly = toCents(g.required_monthly);
      return {
        name: g.name, saved, target, pct: pct(saved, target), tone: GOAL_TONES[i % GOAL_TONES.length],
        detail: g.status === "done" ? <span className="text-teal">Done</span>
          : g.status === "at_risk" ? <span className="text-gold">At risk{g.projected_date ? ` · ${fmtMonth(g.projected_date)}` : ""}</span>
          : g.status === "overdue" ? <span className="text-coral">Past due</span>
          : <><span className="text-ink">{fmt(monthly, { whole: true })}/mo</span> · on track</>,
      };
    }),
  };
}

function Briefing({ v }: { v: View }) {
  const [showMath, setShowMath] = useState(false);
  return (
    <Glass className="rise overflow-hidden md:p-8" style={{ ["--i" as string]: 0 }}>
      <div aria-hidden className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-lime/10 blur-3xl" />
      <div className="flex items-center gap-2 text-sm font-semibold text-lime">
        <Sparkles className="h-4 w-4" /> Your accountant
        <span className={`ml-2 rounded-full px-2 py-0.5 text-[11px] font-medium ${v.live ? "bg-teal/15 text-teal" : "border border-white/10 text-muted"}`}>
          {v.live ? "live" : "sample data"}
        </span>
      </div>
      <p className="mt-4 max-w-3xl font-display text-2xl font-semibold leading-snug tracking-tight md:text-[34px] md:leading-[1.2]">{v.headline}</p>
      {v.sub && <p className="mt-3 text-[15px] text-muted">{v.sub}</p>}
      <button onClick={() => setShowMath((s) => !s)} aria-expanded={showMath}
        className="mt-5 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-1.5 text-xs font-medium text-ink transition-colors hover:bg-white/[0.08]">
        <Calculator className="h-3.5 w-3.5 text-lime" /> Show the math
        <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showMath ? "rotate-180" : ""}`} />
      </button>
      {showMath && (
        <div className="mt-4 grid gap-4 rounded-2xl border border-white/[0.06] bg-midnight/50 p-4 font-mono text-[13px] text-muted animate-fade md:grid-cols-2">
          {v.math.map((m) => (
            <div key={m.title}>
              <div className="mb-1 text-ink">{m.title}</div>
              {m.rows.map((r) => (
                <div key={r.label} className={`flex justify-between ${r.strong ? "mt-1 border-t border-white/10 pt-1 text-ink" : ""}`}>
                  <span>{r.label}</span><span className="tabular-nums">{fmt(r.cents, { sign: r.sign })}</span>
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
    </Glass>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const firstName = (user?.name ?? "there").split(" ")[0];
  const month = currentMonth();
  const { data: apiAccounts, reload: reloadAccounts } = useApi<Account[]>("/accounts/");
  const linked = apiAccounts ?? []; // Plaid-linked banks and M-Pesa statement accounts
  const live = linked.length > 0;
  const rep = useApi<MonthlyReport>(live ? `/reports/monthly?month=${month}` : null);
  const prev = useApi<MonthlyReport>(live ? `/reports/monthly?month=${shiftMonth(month, -1)}` : null);
  const budgets = useApi<BudgetStatus[]>(live ? `/budgets/?month=${month}` : null);
  const plan = useApi<Plan>(live ? "/goals/plan" : null);

  function reloadAll() {
    reloadAccounts();
    rep.reload();
    prev.reload();
    budgets.reload();
    plan.reload();
  }

  const v: View = live && rep.data
    ? liveView(firstName, linked, rep.data, prev.data, budgets.data ?? [], plan.data)
    : sampleView(firstName);
  const diff = v.netChangePrev != null ? v.netChange - v.netChangePrev : null;
  const up = v.netChange >= 0;

  return (
    <div className="space-y-6">
      <Briefing key={String(v.live)} v={v} />
      <div className="grid gap-4 lg:grid-cols-2">
        <BankConnect onSynced={reloadAll} />
        <MpesaImport onImported={reloadAll} />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Glass className="rise lg:col-span-3 md:p-8" style={{ ["--i" as string]: 2 }}>
          <div className="flex items-center gap-2 text-sm text-muted"><Wallet className="h-4 w-4" /> Net worth</div>
          <CountUpMoney key={v.netWorth} cents={v.netWorth} whole className="mt-2 block font-display text-5xl font-bold tracking-tight tabular-nums md:text-[64px] md:leading-none" />
          <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
            <span className={`flex items-center gap-1 rounded-full px-2.5 py-1 font-semibold ${up ? "bg-lime/15 text-lime" : "bg-coral/15 text-coral"}`}>
              {up ? <ArrowUpRight className="h-3.5 w-3.5" /> : <ArrowDownRight className="h-3.5 w-3.5" />}
              {fmt(v.netChange, { whole: true, sign: true })} this month{v.live ? " so far" : ""}
            </span>
            {diff != null && !v.live && <span className="text-muted">{fmt(diff, { whole: true, sign: true })} vs last month</span>}
            {v.live && v.netChangePrev != null && <span className="text-muted">last month {fmt(v.netChangePrev, { whole: true, sign: true })}</span>}
          </div>
          <div className="mt-8">
            <div className="mb-3 text-xs font-medium uppercase tracking-[0.14em] text-muted">Where this month's money went</div>
            {v.income > 0 && v.flow.length > 0 ? (
              <MoneyFlow key={v.flow.map((f) => f.cents).join()} income={v.income} outs={v.flow} />
            ) : (
              <p className="py-8 text-sm text-muted">No income has landed this month yet, so there's nothing to split. Check Transactions for spending.</p>
            )}
          </div>
        </Glass>

        <div className="grid gap-6 lg:col-span-2">
          <Glass tilt className="rise" style={{ ["--i" as string]: 3 }}>
            <div className="flex items-center gap-2 text-sm text-muted"><TrendingUp className="h-4 w-4" /> Investments</div>
            <CountUpMoney key={v.investments} cents={v.investments} whole className="mt-2 block font-display text-4xl font-bold tabular-nums" />
            <p className="mt-2 text-sm text-muted">{v.investedNote}</p>
          </Glass>
          <Glass tilt className="rise" style={{ ["--i" as string]: 4 }}>
            <div className="text-sm text-muted">Accounts{!v.live && " · sample"}</div>
            <ul className="mt-3 space-y-2.5">
              {v.accounts.map((a, i) => (
                <li key={`${a.name}-${i}`} className="flex items-center justify-between gap-3 text-sm">
                  <span className="truncate text-ink/90">{a.name}</span>
                  <span className={`shrink-0 tabular-nums font-medium ${a.balance < 0 ? "text-coral" : "text-ink"}`}>{fmt(a.balance)}</span>
                </li>
              ))}
            </ul>
          </Glass>
        </div>
      </div>

      <Glass className="rise" style={{ ["--i" as string]: 5 }}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-display text-lg font-bold"><Target className="h-5 w-5 text-gold" /> Goals</div>
          <Link to="/goals" className="text-sm text-muted hover:text-ink">All goals →</Link>
        </div>
        {v.goals.length === 0 ? (
          <p className="mt-4 text-sm text-muted">No goals yet. <Link to="/goals" className="text-ink underline-offset-4 hover:underline">Set your first one</Link> and Wexlo builds the monthly plan.</p>
        ) : (
          <div className="mt-5 grid gap-4 md:grid-cols-3">
            {v.goals.map((g, i) => (
              <Glass as="article" tilt key={`${g.name}-${i}`} className="flex items-center gap-4 !rounded-2xl !p-4">
                <GoalRing pct={g.pct} tone={g.tone} />
                <div className="min-w-0">
                  <div className="truncate font-semibold">{g.name}</div>
                  <div className="text-sm tabular-nums text-muted">{fmt(g.saved, { whole: true })} of {fmt(g.target, { whole: true })}</div>
                  <div className="mt-1 text-xs text-muted">{g.detail}</div>
                </div>
              </Glass>
            ))}
          </div>
        )}
      </Glass>

      <p className="text-center text-xs text-muted/70">
        {v.live ? "Every number here is computed from your own accounts." : "Dashboard uses sample data until you add an M-Pesa statement or link a bank."} Press <kbd className="kbd">⌘</kbd> <kbd className="kbd">K</kbd> to jump anywhere.
      </p>
    </div>
  );
}
