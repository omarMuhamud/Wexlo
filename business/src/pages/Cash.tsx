import { AlertTriangle, CheckCircle2, Plus, Trash2 } from "lucide-react";
import { type FormEvent, useMemo, useState } from "react";
import { Glass } from "../components/Glass";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { api, type BizAccount, type CashDay, type CashHistory, type PosDay } from "../lib/api";
import { kesCents, useBusiness } from "../lib/business";
import { useApi } from "../lib/useApi";

const input = "w-full rounded-xl border border-white/10 bg-midnight/60 px-3 py-2 text-sm text-ink outline-none focus:border-lime/60";
const today = () => new Date().toLocaleDateString("en-CA");
type Out = { amount: string; account_code: string; note: string };

function Result({ d }: { d: CashDay }) {
  if (d.gap_cents === null) {
    return <p className="text-sm text-muted">{d.math[0] ?? "Saved."}</p>;
  }
  const ok = d.level === "good";
  return (
    <div>
      <div className={`flex items-center gap-2 font-semibold ${ok ? "text-teal" : "text-gold"}`}>
        {ok ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
        {ok ? "The till matches the books." : d.gap_cents! < 0
          ? `The till is ${kesCents(-d.gap_cents!)} short. Worth a look.`
          : `The till has ${kesCents(d.gap_cents!)} more than expected.`}
      </div>
      {!ok && <p className="mt-1 text-sm text-muted">First check for a cash sale or payment that wasn't entered.</p>}
      <ul className="mt-3 space-y-0.5 rounded-2xl border border-white/[0.06] bg-midnight/50 p-4 font-mono text-[12.5px] text-muted">
        {d.math.map((m, i) => <li key={i}>{m}</li>)}
      </ul>
    </div>
  );
}

export default function Cash() {
  const { biz, touched, version } = useBusiness();
  const accounts = useApi<BizAccount[]>(biz ? `/business/${biz.id}/accounts` : null);
  const hist = useApi<CashHistory>(biz && biz.role === "owner" ? `/business/${biz.id}/cashups?v=${version}` : null);
  const [day, setDay] = useState(today());
  const [sales, setSales] = useState("");
  const posDay = useApi<PosDay>(biz && biz.sales_mode !== "close" ? `/business/${biz.id}/sales?day=${day}&v=${version}` : null);
  const posCash = posDay.data?.by_method_cents.cash ?? 0;
  const [outs, setOuts] = useState<Out[]>([]);
  const [deposit, setDeposit] = useState("");
  const [counted, setCounted] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [saved, setSaved] = useState<CashDay | null>(null);
  const options = useMemo(
    () => (accounts.data ?? []).filter((a) => (a.type === "expense" && a.code !== "6900") || a.code === "3100"),
    [accounts.data],
  );

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!biz) return;
    setBusy(true);
    setErr(null);
    try {
      const body = {
        date: day, cash_sales: Number(sales) || 0, deposited_to_bank: Number(deposit) || 0, counted: Number(counted) || 0,
        paid_out: outs.filter((o) => Number(o.amount) > 0).map((o) => ({ amount: Number(o.amount), account_code: o.account_code, note: o.note || null })),
      };
      setSaved(await api<CashDay>(`/business/${biz.id}/cashups`, { method: "POST", body: JSON.stringify(body) }));
      touched();
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!biz) return null;
  return (
    <div className="space-y-5">
      <PageHeader eyebrow={biz.name} title="Cash-up" />
      <p className="max-w-2xl text-sm text-muted">
        At closing, enter today's cash. Wexlo checks the till against the books, adding M-Pesa withdrawals and subtracting bank deposits,
        so you can spot gaps early.
      </p>
      <div className="grid gap-5 lg:grid-cols-5">
        <Glass className="lg:col-span-3">
          <form onSubmit={submit} className="grid gap-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="grid gap-1 text-xs text-muted">Day
                <input type="date" required value={day} onChange={(e) => setDay(e.target.value)} className={input} />
              </label>
              <label className="grid gap-1 text-xs text-muted">{posCash > 0 ? "Other cash sales, not entered in Sell (KES)" : "Cash sales today (KES)"}
                <input type="number" min="0" inputMode="numeric" value={sales} onChange={(e) => setSales(e.target.value)} className={input} placeholder="0" />
                {posCash > 0 && <span className="text-[11px] text-teal">{kesCents(posCash)} of cash sales from Sell is already counted.</span>}
              </label>
            </div>

            <div>
              <div className="mb-2 text-xs text-muted">Cash paid out</div>
              {outs.map((o, i) => (
                <div key={i} className="mb-2 grid grid-cols-[6rem_1fr_auto] gap-2 sm:grid-cols-[7rem_1fr_1fr_auto]">
                  <input type="number" min="1" inputMode="numeric" aria-label="Amount" placeholder="KES" value={o.amount}
                    onChange={(e) => setOuts(outs.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)))} className={input} />
                  <select aria-label="For" value={o.account_code} onChange={(e) => setOuts(outs.map((x, j) => (j === i ? { ...x, account_code: e.target.value } : x)))} className={input}>
                    {options.map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}
                  </select>
                  <input aria-label="Note" placeholder="Note (optional)" value={o.note} className={`${input} hidden sm:block`}
                    onChange={(e) => setOuts(outs.map((x, j) => (j === i ? { ...x, note: e.target.value } : x)))} />
                  <button type="button" aria-label="Remove" onClick={() => setOuts(outs.filter((_, j) => j !== i))} className="px-2 text-muted hover:text-coral">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
              <button type="button" onClick={() => setOuts([...outs, { amount: "", account_code: options[0]?.code ?? "6500", note: "" }])}
                className="inline-flex items-center gap-1.5 rounded-full border border-white/10 px-3 py-1 text-xs text-muted hover:text-ink">
                <Plus className="h-3.5 w-3.5" /> Add a cash payment
              </button>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="grid gap-1 text-xs text-muted">Cash taken to the bank (KES)
                <input type="number" min="0" inputMode="numeric" value={deposit} onChange={(e) => setDeposit(e.target.value)} className={input} placeholder="0" />
              </label>
              <label className="grid gap-1 text-xs text-muted">Cash counted in the till now (KES)
                <input type="number" min="0" required inputMode="numeric" value={counted} onChange={(e) => setCounted(e.target.value)} className={input} />
              </label>
            </div>
            {err && <p role="alert" className="text-sm text-coral">{err}</p>}
            <button disabled={busy || counted === ""} className="justify-self-start rounded-full bg-lime px-5 py-2.5 text-sm font-semibold text-midnight disabled:opacity-60">
              {busy ? "Checking…" : "Save cash-up"}
            </button>
          </form>
          {saved && <div className="mt-5 border-t border-white/[0.06] pt-5"><Result d={saved} /></div>}
        </Glass>

        <Glass className="lg:col-span-2">
          <h2 className="font-display text-lg font-semibold">Cash-leak check</h2>
          {hist.error && <ErrorNote message={hist.error} onRetry={hist.reload} />}
          {hist.data && (
            <>
              <p className="mt-1 text-sm text-muted">{hist.data.summary}</p>
              <ul className="mt-4 divide-y divide-white/[0.06] text-sm">
                {hist.data.days.map((d) => (
                  <li key={d.date} className="flex items-center justify-between gap-3 py-2">
                    <span className="min-w-0 text-muted"><span className="whitespace-nowrap">{d.date}</span>{d.by && <span className="block text-xs text-muted/70 sm:ml-2 sm:inline">{d.by}</span>}</span>
                    <span className="whitespace-nowrap tabular-nums">{d.counted_cents != null ? kesCents(d.counted_cents) : "-"}</span>
                    <span className={`w-28 shrink-0 whitespace-nowrap text-right tabular-nums ${d.gap_cents == null ? "text-muted" : d.level === "good" ? "text-teal" : "text-gold"}`}>
                      {d.gap_cents == null ? "first count" : d.level === "good" ? "matches" : `${d.gap_cents > 0 ? "+" : "-"}${kesCents(Math.abs(d.gap_cents))}`}
                    </span>
                  </li>
                ))}
              </ul>
              {hist.data.by_person && hist.data.by_person.people.length > 1 && <ByPerson data={hist.data.by_person} />}
            </>
          )}
        </Glass>
      </div>
    </div>
  );
}

function ByPerson({ data }: { data: NonNullable<CashHistory["by_person"]> }) {
  return (
    <div className="mt-6 border-t border-white/[0.06] pt-5">
      <h3 className="font-display text-base font-semibold">By person</h3>
      <p className="mt-1 text-sm text-muted">{data.summary}</p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        {data.people.map((p) => (
          <div key={p.user_id ?? "none"} className={`rounded-xl border p-3 ${p.short_days ? "border-gold/30 bg-gold/[0.04]" : "border-white/[0.06]"}`}>
            <div className="flex items-center justify-between gap-2">
              <span className="truncate font-medium">{p.name}</span>
              {p.days_checked > 0 && (p.short_days
                ? <AlertTriangle size={15} className="shrink-0 text-gold" />
                : <CheckCircle2 size={15} className="shrink-0 text-teal" />)}
            </div>
            <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
              <dt className="text-muted">Tills closed</dt><dd className="text-right tabular-nums">{p.days_closed}</dd>
              <dt className="text-muted">Short days</dt><dd className="text-right tabular-nums">{p.short_days} of {p.days_checked}</dd>
              <dt className="text-muted">Short in total</dt>
              <dd className={`text-right tabular-nums ${p.short_cents ? "text-gold" : ""}`}>{kesCents(p.short_cents)}</dd>
              <dt className="text-muted">Sold ({data.sales_days} days)</dt>
              <dd className="text-right tabular-nums">{kesCents(p.sales_cents)}</dd>
            </dl>
            <p className="mt-2 text-xs text-muted">{p.note}</p>
          </div>
        ))}
      </div>
      <p className="mt-3 text-xs text-muted/80">{data.note}</p>
    </div>
  );
}
