import { AlertTriangle, Calculator, CheckCircle2, ChevronDown, Info, PiggyBank, Printer, TrendingDown, Zap } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Glass } from "../components/Glass";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import type { Audit as AuditData, AuditAction, AuditActions, AuditInsight } from "../lib/api";
import { kesCents, useBusiness } from "../lib/business";
import { useApi } from "../lib/useApi";

const LEVEL = {
  watch: { icon: AlertTriangle, ring: "border-gold/30", text: "text-gold", label: "Worth a look" },
  good: { icon: CheckCircle2, ring: "border-teal/30", text: "text-teal", label: "Good" },
  info: { icon: Info, ring: "border-white/10", text: "text-lime", label: "" },
} as const;

function InsightCard({ i }: { i: AuditInsight }) {
  const [open, setOpen] = useState(false);
  const L = LEVEL[i.level] ?? LEVEL.info;
  return (
    <Glass as="article" className={`break-inside-avoid ${L.ring}`}>
      <div className="flex items-center gap-2">
        <L.icon className={`h-4 w-4 ${L.text}`} aria-hidden />
        <h3 className="font-display text-lg font-semibold">{i.title}</h3>
        {L.label && <span className={`ml-auto text-[11px] font-medium uppercase tracking-wider ${L.text}`}>{L.label}</span>}
      </div>
      <p className="mt-2 text-[15px] leading-relaxed text-ink/90">{i.text}</p>
      {i.math.length > 0 && (
        <>
          <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
            className="no-print mt-3 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-xs font-medium hover:bg-white/[0.08]">
            <Calculator className="h-3.5 w-3.5 text-lime" aria-hidden /> Show the math
            <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
          </button>
          <ul className={`${open ? "" : "hidden print:block"} mt-3 space-y-0.5 rounded-2xl border border-white/[0.06] bg-midnight/50 p-4 font-mono text-[12.5px] text-muted`}>
            {i.math.map((m, k) => <li key={k}>{m}</li>)}
          </ul>
        </>
      )}
    </Glass>
  );
}

const KIND = {
  save: { icon: PiggyBank, text: "text-lime", label: "Save" },
  warn: { icon: TrendingDown, text: "text-gold", label: "Warning" },
  edge: { icon: Zap, text: "text-teal", label: "Your edge" },
} as const;

function MathList({ math }: { math: string[] }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
        className="no-print mt-3 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-xs font-medium hover:bg-white/[0.08]">
        <Calculator className="h-3.5 w-3.5 text-lime" aria-hidden /> Show the math
        <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
      </button>
      <ul className={`${open ? "" : "hidden print:block"} mt-3 space-y-0.5 rounded-2xl border border-white/[0.06] bg-midnight/50 p-4 font-mono text-[12.5px] text-muted`}>
        {math.map((m, k) => <li key={k}>{m}</li>)}
      </ul>
    </>
  );
}

function ActionRow({ a }: { a: AuditAction }) {
  const K = KIND[a.kind];
  return (
    <li className="break-inside-avoid border-b border-white/[0.06] py-4 last:border-0">
      <div className="flex flex-wrap items-center gap-2">
        <K.icon className={`h-4 w-4 ${K.text}`} aria-hidden />
        <span className={`text-[11px] font-medium uppercase tracking-wider ${K.text}`}>{K.label}</span>
        <h3 className="font-semibold">{a.title}</h3>
        {a.monthly_cents > 0 && (
          <span className={`ml-auto tabular-nums text-sm font-semibold ${K.text}`}>
            {a.kind === "save" ? "+" : ""}{kesCents(a.monthly_cents)}/month{a.kind === "warn" ? " at stake" : ""}
          </span>
        )}
      </div>
      <p className="mt-1.5 text-[15px] leading-relaxed text-ink/90">{a.text}</p>
      {a.math.length > 0 && <MathList math={a.math} />}
    </li>
  );
}

function WhatToDo({ actions }: { actions: AuditActions }) {
  return (
    <Glass className="mb-5 border-lime/20">
      <div className="text-xs uppercase tracking-wider text-muted">What to do</div>
      <p className={`mt-1 font-display font-bold ${actions.monthly_saving_cents > 0 ? "text-2xl text-lime" : "text-lg"}`}>{actions.headline}</p>
      {actions.items.length > 0 && <ul className="mt-2">{actions.items.map((a) => <ActionRow key={a.key} a={a} />)}</ul>}
    </Glass>
  );
}

export default function Audit() {
  const { biz, version, toSort } = useBusiness();
  const audit = useApi<AuditData>(biz ? `/business/${biz.id}/audit?v=${version}` : null);
  if (!biz) return null;

  const header = <PageHeader eyebrow="Gap audit" title={biz.name} />;
  if (audit.error) return <>{header}<ErrorNote message={audit.error} onRetry={audit.reload} /></>;
  if (!audit.data) return <>{header}<Glass><div className="h-24 animate-pulse rounded-xl bg-white/[0.04]" /></Glass></>;
  const a = audit.data;
  if (!a.has_data) {
    return (
      <>
        {header}
        <Glass className="max-w-xl">
          <p className="text-muted">{a.message}</p>
          <Link to="/upload" className="mt-4 inline-block rounded-full bg-lime px-5 py-2.5 font-semibold text-midnight">Upload a statement</Link>
        </Glass>
      </>
    );
  }
  return (
    <div>
      {header}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 text-sm text-muted">
        <span>{a.start} to {a.end} · {a.days} days</span>
        <div className="no-print flex items-center gap-2">
          {toSort > 0 && (
            <Link to="/sort" className="rounded-full border border-gold/30 px-3 py-1.5 text-gold hover:bg-gold/10">
              Sort {toSort} payments for a sharper audit
            </Link>
          )}
          <button onClick={() => window.print()} className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 text-ink hover:bg-white/15">
            <Printer className="h-4 w-4" aria-hidden /> Print or save PDF
          </button>
        </div>
      </div>
      {a.actions && <WhatToDo actions={a.actions} />}
      <div className="grid gap-4 md:grid-cols-2">
        {a.insights.map((i) => <InsightCard key={i.key} i={i} />)}
      </div>
      <p className="mt-6 text-xs text-muted">{a.note} Tax figures are estimates to plan with, not tax advice.</p>
    </div>
  );
}
