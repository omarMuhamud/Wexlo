import { CheckCircle2 } from "lucide-react";
import { useMemo, useState } from "react";
import { Glass } from "../components/Glass";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { api, type BizAccount, type BizEntry } from "../lib/api";
import { kes, useBusiness } from "../lib/business";
import { useApi } from "../lib/useApi";

/** "Merchant Payment to 512345 - NAIVAS WESTLANDS" -> "NAIVAS WESTLANDS" (same idea as the backend). */
function guessPayee(memo: string | null): string {
  if (!memo) return "";
  const m = memo.trim().match(/(?:-\s*|\*{2,}\d*\s+)([A-Za-z][A-Za-z0-9 .&'/-]{2,})$/);
  return m && !/original conversation/i.test(m[1]) ? m[1].trim() : "";
}

/** M-Pesa paybills of Kenyan banks (paybillke.com, Aug 2026): paying one is often a move to the owner's own account. */
const BANK_PAYBILLS: Record<string, string> = {
  "247247": "Equity Bank", "522522": "KCB", "400200": "Co-op Bank", "880100": "NCBA", "329329": "Standard Chartered",
  "303030": "Absa", "222111": "Family Bank", "600100": "Stanbic", "542542": "I&M Bank", "516600": "DTB",
};
const OWN_MONEY: Record<string, { out: string; in: string }> = {
  "1020": { out: "Moved to my bank account", in: "Moved from my bank account" },
  "1000": { out: "Withdrawn to the till (cash)", in: "Cash from the till deposited" },
};

function bankHint(memo: string | null): string | null {
  const m = memo?.match(/\b(\d{6})\b/);
  return m && BANK_PAYBILLS[m[1]] ? BANK_PAYBILLS[m[1]] : null;
}

function Row({ e, options, bizId, onSaved }: { e: BizEntry; options: BizAccount[]; bizId: number; onSaved: () => void }) {
  const [code, setCode] = useState("");
  const [remember, setRemember] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const payee = guessPayee(e.memo);
  const bank = e.amount < 0 ? bankHint(e.memo) : null;
  const own = options.filter((a) => a.code in OWN_MONEY);
  const rest = options.filter((a) => !(a.code in OWN_MONEY));

  async function save(next: string) {
    setCode(next);
    if (!next) return;
    setBusy(true);
    setErr(null);
    try {
      await api(`/business/${bizId}/entries/${e.id}`, {
        method: "PATCH",
        body: JSON.stringify({ account_code: next, remember: remember && payee ? payee : null }),
      });
      onSaved();
    } catch (x) {
      setErr((x as Error).message);
      setBusy(false);
    }
  }

  return (
    <li className="grid gap-2 border-b border-white/[0.06] py-3 last:border-0 sm:grid-cols-[1fr_auto] sm:items-center">
      <div className="min-w-0">
        <div className="truncate text-sm text-ink">{e.memo}</div>
        <div className="text-xs text-muted">{e.date}</div>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <span className={`tabular-nums text-sm font-semibold ${e.amount < 0 ? "text-ink" : "text-teal"}`}>{kes(e.amount)}</span>
        <select aria-label="Category" disabled={busy} value={code} onChange={(ev) => save(ev.target.value)}
          className="max-w-56 rounded-xl border border-white/10 bg-midnight px-2 py-1.5 text-sm text-ink">
          <option value="">Choose…</option>
          {rest.map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}
          {own.length > 0 && (
            <optgroup label="Your own money moving (not a cost)">
              {own.map((a) => <option key={a.code} value={a.code}>{OWN_MONEY[a.code][e.amount < 0 ? "out" : "in"]}</option>)}
            </optgroup>
          )}
        </select>
        {payee && (
          <label className="flex items-center gap-1.5 text-xs text-muted">
            <input type="checkbox" checked={remember} onChange={(ev) => setRemember(ev.target.checked)} className="accent-lime" />
            Always for {payee}
          </label>
        )}
      </div>
      {bank && (
        <p className="text-xs text-gold sm:col-span-2">
          This is the {bank} paybill. If you deposited into your own account, pick "Moved to my bank account". If it paid someone
          (like the landlord), pick what it was for.
        </p>
      )}
      {err && <p role="alert" className="text-xs text-coral sm:col-span-2">{err}</p>}
    </li>
  );
}

export default function Sort() {
  const { biz, touched, version } = useBusiness();
  const entries = useApi<BizEntry[]>(biz ? `/business/${biz.id}/entries?needs_review=true&limit=200&v=${version}` : null);
  const accounts = useApi<BizAccount[]>(biz ? `/business/${biz.id}/accounts` : null);
  const opts = useMemo(() => {
    const all = accounts.data ?? [];
    return {
      out: all.filter((a) => (a.type === "expense" && a.code !== "6900") || ["3100", "1100", "2000", "2100", "1500", "1200", "1020", "1000"].includes(a.code)),
      in: all.filter((a) => (a.type === "income" && a.code !== "4900") || ["3000", "1100", "2100", "1020", "1000"].includes(a.code)),
    };
  }, [accounts.data]);

  if (!biz) return null;
  if (entries.error) return <ErrorNote message={entries.error} onRetry={entries.reload} />;
  const list = entries.data ?? [];
  return (
    <div>
      <PageHeader eyebrow={biz.name} title="Sort these once" />
      <Glass>
        <p className="text-sm text-muted">
          Tell Wexlo what each payment was. With "Always" ticked, every past and future payment to that name is sorted the same way.
          Money you took for yourself goes under Owner drawings, so the business profit stays honest.
        </p>
        {list.length === 0 && !entries.loading && (
          <p className="mt-6 flex items-center gap-2 text-sm text-teal"><CheckCircle2 className="h-4 w-4" aria-hidden /> Everything is sorted.</p>
        )}
        <ul className="mt-4">
          {list.map((e) => (
            <Row key={e.id} e={e} bizId={biz.id} options={e.amount < 0 ? opts.out : opts.in} onSaved={touched} />
          ))}
        </ul>
      </Glass>
    </div>
  );
}
