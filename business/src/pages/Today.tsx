import { Calculator, ChevronDown, Copy, HandCoins, MessageCircle, Moon, PackageCheck, Sun, Wallet } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Glass } from "../components/Glass";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import type { Briefing, ForecastDay, Today as TodayData } from "../lib/api";
import { kesCents, useBusiness } from "../lib/business";
import { useApi } from "../lib/useApi";

function MathSteps({ steps }: { steps: string[] }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
        className="mt-3 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-xs font-medium hover:bg-white/[0.08]">
        <Calculator className="h-3.5 w-3.5 text-lime" aria-hidden /> Show the math
        <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
      </button>
      {open && (
        <ul className="mt-3 space-y-0.5 rounded-2xl border border-white/[0.06] bg-midnight/50 p-4 font-mono text-[12.5px] text-muted">
          {steps.map((m, k) => <li key={k}>{m}</li>)}
        </ul>
      )}
    </>
  );
}

const dayLabel = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

/** 30-day balance line with zero and the safety buffer marked. */
function ForecastChart({ days, start, buffer }: { days: ForecastDay[]; start: number; buffer: number }) {
  const W = 640, H = 180, P = 8;
  const values = [start, ...days.map((d) => d.balance_cents)];
  const lo = Math.min(0, ...values), hi = Math.max(buffer, ...values);
  const x = (i: number) => P + (i * (W - 2 * P)) / (values.length - 1);
  const y = (v: number) => H - P - ((v - lo) * (H - 2 * P)) / (hi - lo || 1);
  const line = values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const low = values.indexOf(Math.min(...values));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="mt-4 w-full" role="img"
      aria-label={`Balance goes from ${kesCents(start)} to ${kesCents(values[values.length - 1])}; lowest ${kesCents(values[low])}`}>
      <defs>
        <linearGradient id="fc" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="var(--color-lime)" stopOpacity="0.28" />
          <stop offset="1" stopColor="var(--color-lime)" stopOpacity="0" />
        </linearGradient>
      </defs>
      <line x1={P} x2={W - P} y1={y(0)} y2={y(0)} stroke="var(--color-coral)" strokeOpacity="0.5" strokeDasharray="4 4" />
      <line x1={P} x2={W - P} y1={y(buffer)} y2={y(buffer)} stroke="var(--color-gold)" strokeOpacity="0.45" strokeDasharray="2 5" />
      <path d={`${line} L${x(values.length - 1)},${H - P} L${x(0)},${H - P} Z`} fill="url(#fc)" />
      <path d={line} fill="none" stroke="var(--color-lime)" strokeWidth="2.5" strokeLinejoin="round" />
      <circle cx={x(low)} cy={y(values[low])} r="4.5" fill="var(--color-gold)" />
    </svg>
  );
}

function BriefingCard({ bizId, version }: { bizId: number; version: number }) {
  const b = useApi<Briefing>(`/business/${bizId}/briefing?v=${version}`);
  const [part, setPart] = useState<"morning" | "evening">(new Date().getHours() < 15 ? "morning" : "evening");
  const [copied, setCopied] = useState(false);
  if (!b.data) return null;
  const p = b.data[part];
  return (
    <Glass className="border-lime/20">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-xl font-semibold">{p.title}</h2>
        <div className="flex rounded-full border border-white/10 p-0.5 text-xs" role="tablist">
          {([["morning", "Morning", Sun], ["evening", "Closing", Moon]] as const).map(([k, label, Icon]) => (
            <button key={k} role="tab" aria-selected={part === k} onClick={() => setPart(k)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 ${part === k ? "bg-white/10 text-ink" : "text-muted"}`}>
              <Icon className="h-3.5 w-3.5" /> {label}
            </button>
          ))}
        </div>
      </div>
      <ul className="mt-3 space-y-2">
        {p.points.map((pt, i) => (
          <li key={i} className="flex flex-wrap items-start gap-x-3 gap-y-1 text-[15px]">
            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-lime" aria-hidden />
            <span className="min-w-0 flex-1">{pt.text}</span>
            {pt.link && (
              <a href={pt.link} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-lime">
                <MessageCircle className="h-3.5 w-3.5" /> Remind on WhatsApp
              </a>
            )}
            {!pt.link && pt.to && pt.to !== "/" && <Link to={pt.to} className="text-xs text-lime">Open</Link>}
          </li>
        ))}
      </ul>
      <button onClick={() => navigator.clipboard.writeText(p.message).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); })}
        className="mt-4 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-xs hover:bg-white/[0.08]">
        <Copy className="h-3.5 w-3.5 text-muted" /> {copied ? "Copied" : "Copy as a message"}
      </button>
    </Glass>
  );
}

export default function Today() {
  const { biz, version } = useBusiness();
  const t = useApi<TodayData>(biz ? `/business/${biz.id}/today?v=${version}` : null);
  if (!biz) return null;
  const header = <><PageHeader eyebrow="Today" title={biz.name} /><div className="mb-5"><BriefingCard bizId={biz.id} version={version} /></div></>;
  if (t.error) return <>{header}<ErrorNote message={t.error} onRetry={t.reload} /></>;
  if (!t.data) return <>{header}<Glass><div className="h-32 animate-pulse rounded-xl bg-white/[0.04]" /></Glass></>;
  const d = t.data;
  if (!d.has_data) {
    return (
      <>
        {header}
        <Glass className="max-w-xl">
          <p className="text-muted">The cash forecast and safe-to-take need M-Pesa history. {d.message}</p>
          <Link to="/upload" className="mt-4 inline-block rounded-full bg-white/10 px-5 py-2.5 font-semibold text-ink">Upload a statement</Link>
        </Glass>
      </>
    );
  }
  const safe = d.safe_to_take_cents!;
  return (
    <div className="space-y-5">
      {header}
      <Glass className="md:p-8">
        <div className="flex items-center gap-2 text-sm text-muted"><HandCoins className="h-4 w-4 text-lime" /> Safe to take for yourself today</div>
        <div className={`mt-2 font-display text-5xl font-bold tracking-tight tabular-nums md:text-6xl ${safe > 0 ? "text-ink" : "text-gold"}`}>
          {kesCents(safe)}
        </div>
        <p className="mt-3 max-w-2xl text-[15px] text-ink/85">
          {safe > 0
            ? `Taking up to this leaves enough for stock, rent, wages and tax over the next ${d.horizon_days} days, with a week of running costs to spare.`
            : `Don't take money out right now: the forecast dips to ${kesCents(d.low_cents!)} on ${dayLabel(d.low_date!)}.`}
        </p>
        <MathSteps steps={d.math!.safe} />
      </Glass>

      <div className="grid gap-5 md:grid-cols-2">
        <Glass>
          <div className="flex items-center gap-2 text-sm text-muted"><Wallet className="h-4 w-4" /> M-Pesa balance</div>
          <div className="mt-1 font-display text-3xl font-bold tabular-nums">{kesCents(d.cash_cents!)}</div>
          <p className="mt-1 text-sm text-muted">At the end of your last statement, {dayLabel(d.as_of!)}.</p>
          <MathSteps steps={d.math!.cash} />
        </Glass>
        <Glass>
          <div className="flex items-center gap-2 text-sm text-muted"><PackageCheck className="h-4 w-4" /> Restock fund</div>
          <div className="mt-1 font-display text-3xl font-bold tabular-nums">{kesCents(d.restock_cents!)}</div>
          <p className="mt-1 text-sm text-muted">Two weeks of stock money. Keep it aside so the shelves never go empty.</p>
          <MathSteps steps={d.math!.restock} />
        </Glass>
      </div>

      <Glass>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-display text-xl font-semibold">Next {d.horizon_days} days</h2>
          <span className="text-sm text-muted">
            Lowest <span className="font-semibold text-gold">{kesCents(d.low_cents!)}</span> on {dayLabel(d.low_date!)} ·
            ends at <span className="font-semibold text-ink">{kesCents(d.end_cents!)}</span>
          </span>
        </div>
        <ForecastChart days={d.forecast!} start={d.cash_cents!} buffer={d.buffer_cents!} />
        <div className="mt-2 flex flex-wrap gap-4 text-[11px] text-muted">
          <span><span className="mr-1 inline-block h-0.5 w-4 bg-lime align-middle" />Balance</span>
          <span><span className="mr-1 inline-block h-0.5 w-4 border-t border-dashed border-gold align-middle" />Week of running costs</span>
          <span><span className="mr-1 inline-block h-0.5 w-4 border-t border-dashed border-coral align-middle" />Zero</span>
        </div>
        {d.bills!.length > 0 && (
          <ul className="mt-4 grid gap-1.5 text-sm sm:grid-cols-2">
            {d.bills!.map((b, i) => (
              <li key={i} className="flex justify-between rounded-xl bg-white/[0.03] px-3 py-2">
                <span>{b.name} <span className="text-muted">· {dayLabel(b.date)}</span></span>
                <span className="tabular-nums">{kesCents(b.cents)}</span>
              </li>
            ))}
          </ul>
        )}
        <MathSteps steps={d.math!.forecast} />
      </Glass>
      <p className="text-xs text-muted">{d.note}</p>
    </div>
  );
}
