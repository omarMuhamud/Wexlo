import { ArrowDownRight, ArrowUpRight, Sparkles, Target, TrendingUp, Wallet } from "lucide-react";

/**
 * Dashboard shell — M0 mock with the Midnight Ledger look.
 * Real data arrives in M1 (transactions + accounts from the API).
 * This file is the visual target: if a new screen doesn't feel like this, it doesn't ship.
 */

const GOALS = [
  { name: "Emergency fund", saved: 3400, target: 5000, pct: 68, tone: "#c6f135" },
  { name: "New car", saved: 5250, target: 12500, pct: 42, tone: "#2dd4bf" },
  { name: "Kenya trip fund", saved: 1800, target: 2000, pct: 90, tone: "#f5c518" },
];

function GoalRing({ pct, tone }: { pct: number; tone: string }) {
  return (
    <div
      className="relative h-20 w-20 shrink-0 rounded-full"
      style={{ background: `conic-gradient(${tone} ${pct * 3.6}deg, #1c2536 0deg)` }}
    >
      <div className="absolute inset-[7px] flex items-center justify-center rounded-full bg-panel">
        <span className="font-display text-sm font-bold text-ink">{pct}%</span>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <div className="min-h-screen bg-midnight font-body text-ink">
      {/* Ambient glow — the "alive" background */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute -top-40 left-1/4 h-96 w-96 rounded-full bg-lime/10 blur-[120px]" />
        <div className="absolute right-0 top-1/3 h-80 w-80 rounded-full bg-teal/10 blur-[120px]" />
      </div>

      <div className="relative mx-auto max-w-6xl px-6 py-8">
        <header className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-lime font-display text-lg font-bold text-midnight">
              W
            </div>
            <span className="font-display text-xl font-bold tracking-tight">Wexlo</span>
          </div>
          <nav className="hidden items-center gap-6 text-sm text-muted md:flex">
            <span className="text-ink">Dashboard</span>
            <span>Goals</span>
            <span>AI</span>
            <span>Transactions</span>
            <span>Reports</span>
          </nav>
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-panel text-sm font-bold">
            OM
          </div>
        </header>

        {/* AI accountant briefing — the signature moment */}
        <section className="mt-10 rounded-3xl border border-white/10 bg-panel/80 p-6 backdrop-blur">
          <div className="flex items-center gap-2 text-sm font-semibold text-lime">
            <Sparkles className="h-4 w-4" />
            Your accountant
          </div>
          <p className="mt-3 font-display text-2xl font-semibold leading-snug md:text-3xl">
            Good morning, Omar. You're <span className="text-lime">$340 ahead of plan</span> this
            month — and your car goal is 3 weeks ahead of schedule.
          </p>
          <p className="mt-2 text-sm text-muted">
            Dining out is $86 over budget. Move it to your car goal and you hit it by June 12.
          </p>
        </section>

        {/* Net worth hero */}
        <section className="mt-6 grid gap-6 md:grid-cols-3">
          <div className="rounded-3xl border border-white/10 bg-panel/80 p-6 backdrop-blur md:col-span-2">
            <div className="flex items-center gap-2 text-sm text-muted">
              <Wallet className="h-4 w-4" /> Net worth
            </div>
            <div className="mt-2 font-display text-5xl font-bold tabular-nums md:text-6xl">
              $12,480
            </div>
            <div className="mt-3 flex items-center gap-2 text-sm">
              <span className="flex items-center gap-1 rounded-full bg-lime/15 px-2.5 py-1 font-semibold text-lime">
                <ArrowUpRight className="h-3.5 w-3.5" /> +$1,240 this month
              </span>
              <span className="text-muted">vs. +$980 last month</span>
            </div>
            {/* Money flow strip */}
            <div className="mt-6">
              <div className="flex h-3 overflow-hidden rounded-full">
                <div className="bg-lime" style={{ width: "52%" }} />
                <div className="bg-teal" style={{ width: "28%" }} />
                <div className="bg-white/20" style={{ width: "20%" }} />
              </div>
              <div className="mt-2 flex justify-between text-xs text-muted">
                <span>$2,180 to goals</span>
                <span>$1,175 invested</span>
                <span>$845 spending</span>
              </div>
            </div>
          </div>

          <div className="rounded-3xl border border-white/10 bg-panel/80 p-6 backdrop-blur">
            <div className="flex items-center gap-2 text-sm text-muted">
              <TrendingUp className="h-4 w-4" /> Investments
            </div>
            <div className="mt-2 font-display text-4xl font-bold tabular-nums">$4,860</div>
            <div className="mt-2 flex items-center gap-1 text-sm font-semibold text-lime">
              <ArrowUpRight className="h-4 w-4" /> +8.4% this year
            </div>
            <p className="mt-3 text-sm text-muted">
              Your index funds beat the S&amp;P by 1.2% this quarter. No action needed.
            </p>
          </div>
        </section>

        {/* Goals */}
        <section className="mt-6 rounded-3xl border border-white/10 bg-panel/80 p-6 backdrop-blur">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-display text-lg font-bold">
              <Target className="h-5 w-5 text-lime" /> Goals
            </div>
            <span className="text-sm text-muted">3 active</span>
          </div>
          <div className="mt-5 grid gap-4 md:grid-cols-3">
            {GOALS.map((g) => (
              <div key={g.name} className="flex items-center gap-4 rounded-2xl bg-midnight/60 p-4">
                <GoalRing pct={g.pct} tone={g.tone} />
                <div>
                  <div className="font-semibold">{g.name}</div>
                  <div className="text-sm tabular-nums text-muted">
                    ${g.saved.toLocaleString()} of ${g.target.toLocaleString()}
                  </div>
                  <div className="mt-1 flex items-center gap-1 text-xs font-semibold text-lime">
                    <ArrowDownRight className="h-3 w-3" /> on track
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>

        <p className="mt-8 text-center text-xs text-muted">
          M0 mock — real data connects in M1. Design direction: files/design-direction.md
        </p>
      </div>
    </div>
  );
}
