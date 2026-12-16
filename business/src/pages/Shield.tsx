import { Check, FileText, Printer, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Glass } from "../components/Glass";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { api, type SenderType, type ShieldQuestion, type ShieldReport, type ShieldSummary } from "../lib/api";
import { kesCents, useBusiness } from "../lib/business";
import { useApi } from "../lib/useApi";

/** Who a sender can be, in the words an owner would use. Order = how often it comes up. */
const WHO: { type: SenderType; label: string; hint: string }[] = [
  { type: "customer", label: "A customer", hint: "sales" },
  { type: "family", label: "Family or a friend", hint: "not income" },
  { type: "own", label: "Me, from another account", hint: "not income" },
  { type: "chama", label: "My chama", hint: "not income" },
  { type: "lender", label: "A lender", hint: "a loan" },
  { type: "supplier", label: "A supplier (refund)", hint: "not income" },
  { type: "other", label: "Other income", hint: "income" },
];

const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-KE", { day: "numeric", month: "short" });

/** One bar, three parts: what KRA would see coming in, split by what it really is. */
function MoneyInBar({ s }: { s: ShieldSummary }) {
  // senders still being asked about count as "still to explain", not as sales, until the owner answers
  const asked = s.questions.reduce((a, q) => a + q.total_cents, 0);
  const sales = Math.max(0, s.sales_cents - s.cash_sales_cents - asked);
  const parts = [
    { key: "sales", label: "Sales", cents: sales, cls: "bg-lime" },
    { key: "not", label: "Not income", cents: s.not_income_cents, cls: "bg-teal" },
    { key: "open", label: "Still to explain", cents: s.unexplained_cents, cls: "bg-gold" },
  ].filter((p) => p.cents > 0);
  const total = parts.reduce((a, p) => a + p.cents, 0) || 1;
  return (
    <div>
      <div className="flex h-4 w-full overflow-hidden rounded-full bg-white/[0.06]" role="img"
        aria-label={parts.map((p) => `${p.label} ${kesCents(p.cents)}`).join(", ")}>
        {parts.map((p) => <div key={p.key} className={`${p.cls} h-full`} style={{ width: `${(p.cents / total) * 100}%` }} />)}
      </div>
      <dl className="mt-4 grid grid-cols-3 gap-2 sm:gap-3">
        {[
          { label: "Sales", cents: sales, dot: "bg-lime" },
          { label: "Not income", cents: s.not_income_cents, dot: "bg-teal" },
          { label: "Still to explain", cents: s.unexplained_cents, dot: "bg-gold" },
        ].map((p) => (
          <div key={p.label}>
            <dt className="flex items-center gap-1.5 text-xs text-muted"><span className={`h-2 w-2 rounded-full ${p.dot}`} />{p.label}</dt>
            <dd className="mt-0.5 whitespace-nowrap font-display text-base font-semibold tabular-nums sm:text-lg md:text-xl">{kesCents(p.cents)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Question({ q, bizId, onDone }: { q: ShieldQuestion; bizId: number; onDone: () => void }) {
  const [busy, setBusy] = useState<SenderType | null>(null);
  const [error, setError] = useState<string | null>(null);
  const answer = async (type: SenderType) => {
    setBusy(type);
    setError(null);
    try {
      await api(`/business/${bizId}/shield/senders`, { method: "POST", body: JSON.stringify({ sender: q.sender, type, name: q.name }) });
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save that");
      setBusy(null);
    }
  };
  return (
    <li className="py-5 first:pt-0 last:pb-0">
      <p className="text-[15px] leading-relaxed">
        <span className="font-semibold">{q.name}</span> sent you <span className="font-semibold tabular-nums">{kesCents(q.total_cents)}</span>
        {q.count > 1 ? ` in ${q.count} payments, ${day(q.first)} to ${day(q.last)}.` : ` on ${day(q.first)}.`} Who is this?
      </p>
      <ul className="mt-2 space-y-0.5 font-mono text-[12px] text-muted">
        {q.examples.slice(0, 2).map((e, i) => (
          <li key={i} className="truncate">{e.date} · {kesCents(e.amount_cents)} · {e.details}</li>
        ))}
      </ul>
      <div className="mt-3 flex flex-wrap gap-2">
        {WHO.map((w) => (
          <button key={w.type} disabled={busy !== null} onClick={() => answer(w.type)}
            className="rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-sm hover:border-lime/50 hover:bg-lime/10 disabled:opacity-50">
            {busy === w.type ? "Saving…" : w.label}
          </button>
        ))}
      </div>
      {error && <p className="mt-2 text-sm text-coral">{error}</p>}
    </li>
  );
}

export default function Shield() {
  const { biz } = useBusiness();
  const [v, setV] = useState(0);
  const sh = useApi<ShieldSummary>(biz ? `/business/${biz.id}/shield?v=${v}` : null);
  if (!biz) return null;
  const header = (
    <PageHeader eyebrow="Shield" title="What KRA would see">
      {sh.data?.has_data && (
        <Link to="/shield/report" className="inline-flex items-center gap-2 rounded-full bg-white/10 px-4 py-2 text-sm hover:bg-white/15">
          <FileText className="h-4 w-4" aria-hidden /> Deposit explanation
        </Link>
      )}
    </PageHeader>
  );
  if (sh.error) return <>{header}<ErrorNote message={sh.error} onRetry={sh.reload} /></>;
  if (!sh.data) return <>{header}<Glass><div className="h-32 animate-pulse rounded-xl bg-white/[0.04]" /></Glass></>;
  const s = sh.data;
  if (!s.has_data) {
    return (
      <>
        {header}
        <Glass className="max-w-xl">
          <p className="text-muted">{s.message}</p>
          <Link to="/upload" className="mt-4 inline-block rounded-full bg-lime px-5 py-2.5 font-semibold text-midnight">Upload an M-Pesa statement</Link>
        </Glass>
      </>
    );
  }
  const done = s.questions.length === 0 && s.unexplained_cents === 0;
  return (
    <div>
      {header}
      <p className="mb-6 max-w-2xl text-muted">
        KRA treats money it can't explain as income. Wexlo sorts what came into your M-Pesa so family money, loans and your own
        transfers aren't taxed as sales. {s.start} to {s.end}.
      </p>

      <Glass className="mb-4">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-display text-lg font-semibold">{kesCents(s.money_in_cents)} came into M-Pesa</h2>
          <span className={`text-sm ${done ? "text-teal" : "text-gold"}`}>{s.explained_pct}% explained</span>
        </div>
        <div className="mt-4"><MoneyInBar s={s} /></div>
        {s.cash_sales_cents > 0 && (
          <p className="mt-4 text-sm text-muted">Plus {kesCents(s.cash_sales_cents)} in cash sales. KRA's data doesn't show cash, but it's still income.</p>
        )}
      </Glass>

      <div className="grid gap-4 lg:grid-cols-5">
        <Glass className="min-w-0 lg:col-span-3">
          {done ? (
            <div className="flex items-start gap-3">
              <ShieldCheck className="mt-0.5 h-6 w-6 shrink-0 text-teal" aria-hidden />
              <div>
                <h2 className="font-display text-lg font-semibold">Every shilling is explained</h2>
                <p className="mt-1 text-sm text-muted">New senders will show up here after your next statement. Wexlo remembers the ones you've named.</p>
              </div>
            </div>
          ) : (
            <>
              <h2 className="font-display text-lg font-semibold">
                {s.questions.length} {s.questions.length === 1 ? "sender needs" : "senders need"} one answer
              </h2>
              <p className="mt-1 text-sm text-muted">Wexlo remembers each answer and sorts their money the same way from now on.</p>
              <ul className="mt-5 divide-y divide-white/[0.06]">
                {s.questions.map((q) => <Question key={q.sender} q={q} bizId={biz.id} onDone={() => setV((x) => x + 1)} />)}
              </ul>
              {s.small_senders > 0 && (
                <p className="mt-5 border-t border-white/[0.06] pt-4 text-sm text-muted">
                  {s.small_senders} people paid you regular, sale-sized amounts ({kesCents(s.small_senders_cents)} in total). Wexlo treats them as customers.
                </p>
              )}
            </>
          )}
        </Glass>

        <div className="min-w-0 space-y-4 lg:col-span-2">
          <Glass>
            <h2 className="font-display text-lg font-semibold">Where it came from</h2>
            <ul className="mt-3 divide-y divide-white/[0.06] text-sm">
              {s.kinds.map((k) => (
                <li key={k.kind} className="flex items-center justify-between gap-3 py-2">
                  <span className="min-w-0">
                    {k.label}
                    <span className="ml-2 text-xs text-muted">{k.income === false ? "not income" : k.income ? "income" : ""}</span>
                  </span>
                  <span className="whitespace-nowrap tabular-nums">{kesCents(k.total_cents)}</span>
                </li>
              ))}
            </ul>
          </Glass>
          {s.turnover.length > 0 && (
            <Glass>
              <h2 className="font-display text-lg font-semibold">Turnover tax on real sales</h2>
              <p className="mt-1 text-sm text-muted">1.5% of sales each month, due by the 20th of the next month.</p>
              <ul className="mt-3 divide-y divide-white/[0.06] text-sm">
                {s.turnover.slice(-3).reverse().map((t) => (
                  <li key={t.month} className="flex items-center justify-between gap-3 py-2">
                    <span>{new Date(`${t.month}-01T00:00:00`).toLocaleDateString("en-KE", { month: "long", year: "numeric" })}</span>
                    <span className="text-right">
                      <span className="block tabular-nums">{kesCents(t.tot_cents)}</span>
                      <span className="block text-xs text-muted">on {kesCents(t.sales_cents)} sales</span>
                    </span>
                  </li>
                ))}
              </ul>
            </Glass>
          )}
        </div>
      </div>
      <p className="mt-6 text-xs text-muted">Wexlo keeps the records and shows the math. This isn't tax advice: for a dispute with KRA, take the deposit explanation to a tax agent.</p>
    </div>
  );
}

const KIND_OPTIONS = [
  ["sale", "Sale"], ["debt_repaid", "Customer paying old credit"], ["own_transfer", "My own money moving"],
  ["family", "Family or gift"], ["chama", "Chama payout"], ["loan", "Loan"], ["refund", "Refund from a supplier"],
  ["other_income", "Other income"],
] as const;

export function ShieldReportPage() {
  const { biz } = useBusiness();
  const [v, setV] = useState(0);
  const r = useApi<ShieldReport>(biz ? `/business/${biz.id}/shield/report?v=${v}` : null);
  const [saved, setSaved] = useState<number | null>(null);
  if (!biz) return null;
  const header = (
    <PageHeader eyebrow="Shield" title="Deposit explanation">
      <Link to="/shield" className="no-print rounded-full px-3 py-1.5 text-sm text-muted hover:text-ink">Back to Shield</Link>
      <button onClick={() => window.print()} className="no-print inline-flex items-center gap-2 rounded-full bg-white/10 px-4 py-2 text-sm hover:bg-white/15">
        <Printer className="h-4 w-4" aria-hidden /> Print or save PDF
      </button>
    </PageHeader>
  );
  if (r.error) return <>{header}<ErrorNote message={r.error} onRetry={r.reload} /></>;
  if (!r.data) return <>{header}<Glass><div className="h-40 animate-pulse rounded-xl bg-white/[0.04]" /></Glass></>;
  const d = r.data;
  if (!d.has_data) return <>{header}<Glass><p className="text-muted">{d.message}</p></Glass></>;
  const relabel = async (id: number, kind: string) => {
    await api(`/business/${biz.id}/shield/entries/${id}`, { method: "PATCH", body: JSON.stringify({ kind }) });
    setSaved(id);
    setV((x) => x + 1);
  };
  return (
    <div>
      {header}
      <Glass>
        <div className="flex flex-wrap justify-between gap-4 text-sm">
          <div>
            <div className="font-display text-xl font-semibold">{d.business}</div>
            <div className="text-muted">KRA PIN {d.kra_pin ?? "not set"} · M-Pesa, {d.start} to {d.end}</div>
          </div>
          <dl className="grid grid-cols-3 gap-x-6 gap-y-1 text-right">
            <dt className="text-muted">Money in</dt><dt className="text-muted">Sales</dt><dt className="text-muted">Not income</dt>
            <dd className="tabular-nums">{kesCents(d.money_in_cents)}</dd>
            <dd className="tabular-nums">{kesCents(d.sales_cents - d.cash_sales_cents)}</dd>
            <dd className="tabular-nums">{kesCents(d.not_income_cents)}</dd>
          </dl>
        </div>
        <ul className="mt-4 space-y-0.5 border-t border-white/[0.06] pt-4 font-mono text-[12px] text-muted">
          {d.math.map((m) => <li key={m}>{m}</li>)}
        </ul>

        <h2 className="mt-6 font-display text-base font-semibold">Money in that isn't sales, line by line</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="text-xs text-muted">
              <tr className="border-b border-white/[0.08]">
                <th className="py-2 pr-3 font-medium">Date</th>
                <th className="py-2 pr-3 font-medium">Receipt</th>
                <th className="py-2 pr-3 text-right font-medium">Amount</th>
                <th className="py-2 pr-3 font-medium">Statement says</th>
                <th className="py-2 pr-3 font-medium">What it was</th>
                <th className="py-2 font-medium">Sorted by</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05] align-top">
              {d.lines.map((ln) => (
                <tr key={ln.id}>
                  <td className="whitespace-nowrap py-2 pr-3 tabular-nums">{ln.date}</td>
                  <td className="py-2 pr-3 font-mono text-xs">{ln.receipt}</td>
                  <td className="whitespace-nowrap py-2 pr-3 text-right tabular-nums">{kesCents(ln.amount_cents)}</td>
                  <td className="max-w-[260px] py-2 pr-3 font-mono text-xs text-muted">{ln.details}</td>
                  <td className="py-2 pr-3">
                    <span className="print:inline hidden">{ln.label}</span>
                    <select aria-label={`What ${ln.receipt} was`} value={ln.kind} onChange={(e) => relabel(ln.id, e.target.value)}
                      className="no-print rounded-lg border border-white/10 bg-midnight px-2 py-1 text-sm">
                      {KIND_OPTIONS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                    </select>
                    {(ln.who || ln.note) && <div className="mt-1 text-xs text-muted">{[ln.who, ln.note].filter(Boolean).join(" · ")}</div>}
                    {saved === ln.id && <Check className="no-print ml-1 inline h-4 w-4 text-teal" aria-label="Saved" />}
                  </td>
                  <td className="py-2 text-xs text-muted">{ln.how}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-6 text-xs text-muted">{d.note}</p>
      </Glass>
    </div>
  );
}
