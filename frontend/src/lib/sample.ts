/**
 * Sample dashboard data (integer cents). Clearly labeled as sample in the UI
 * until accounts sync from Plaid sandbox in M1. Every derived number the
 * briefing shows is computed below, never typed in by hand.
 */
import { type Cents, monthsToGo, pct } from "./money";

export const SAMPLE_ACCOUNTS: { name: string; type: string; balance: Cents }[] = [
  { name: "Everyday checking", type: "checking", balance: 421240 },
  { name: "High-yield savings", type: "savings", balance: 695000 },
  { name: "Index brokerage", type: "investment", balance: 486000 },
  { name: "Credit card", type: "credit", balance: -354240 },
];

export const SAMPLE_MONTH = {
  income: 420000,
  toGoals: 218000,
  invested: 117500,
  spending: 84500,
  netChangeLastMonth: 298000,
  spendingByCategory: [
    { category: "dining", spent: 38600, budget: 30000 },
    { category: "groceries", spent: 29000, budget: 40000 },
    { category: "transport", spent: 12000, budget: 15000 },
    { category: "subscriptions", spent: 4900, budget: 6000 },
  ],
};

export const SAMPLE_GOALS = [
  { name: "Emergency fund", saved: 340000, target: 500000, monthlyPlan: 40000, tone: "#c6f135" },
  { name: "New car", saved: 525000, target: 1250000, monthlyPlan: 90000, tone: "#2dd4bf" },
  { name: "Kenya trip fund", saved: 180000, target: 200000, monthlyPlan: 20000, tone: "#f5c518" },
];

export function computeDashboard() {
  const netWorth = SAMPLE_ACCOUNTS.reduce((s, a) => s + a.balance, 0);
  const investments = SAMPLE_ACCOUNTS.filter((a) => a.type === "investment").reduce((s, a) => s + a.balance, 0);
  const m = SAMPLE_MONTH;
  // Money sent to goals and investing stays in your net worth; only spending leaves it.
  const netChange = m.income - m.spending;
  const planned = SAMPLE_GOALS.reduce((s, g) => s + g.monthlyPlan, 0);
  const aheadOfPlan = m.toGoals - planned;
  const overBudget = m.spendingByCategory
    .map((c) => ({ ...c, over: c.spent - c.budget }))
    .filter((c) => c.over > 0)
    .sort((a, b) => b.over - a.over);
  const goals = SAMPLE_GOALS.map((g) => ({
    ...g,
    pct: pct(g.saved, g.target),
    monthsLeft: monthsToGo(g.target - g.saved, g.monthlyPlan),
  }));
  return { netWorth, investments, netChange, planned, aheadOfPlan, overBudget, goals, month: m };
}
