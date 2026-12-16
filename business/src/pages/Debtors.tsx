import { BookUser, Copy, HandCoins, MessageCircle, Plus, ReceiptText } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Glass } from "../components/Glass";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { api, type CreditorsBook, type Debtor, type DebtorsBook, type Receipt, type SupplierOwed } from "../lib/api";
import { kesCents, useBusiness } from "../lib/business";
import { useApi } from "../lib/useApi";

const today = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD in local time
const input = "w-full min-w-0 rounded-xl border border-white/10 bg-midnight/60 px-3 py-2 text-sm text-ink outline-none focus:border-lime/60";
const chip = "inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-sm hover:bg-white/[0.08]";
const BUCKET_TONE: Record<string, string> = {
  "0-30 days": "bg-lime", "31-60 days": "bg-gold", "61-90 days": "bg-coral/70", "Over 90 days": "bg-coral",
};

function AddCustomer({ bizId, onAdded }: { bizId: number; onAdded: () => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [err, setErr] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    try {
      await api(`/business/${bizId}/customers`, { method: "POST", body: JSON.stringify({ name, phone: phone || null }) });
      setName("");
      setPhone("");
      setOpen(false);
      onAdded();
    } catch (x) {
      setErr((x as Error).message);
    }
  }

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} className="inline-flex items-center gap-2 rounded-full bg-lime px-4 py-2 text-sm font-semibold text-midnight">
        <Plus className="h-4 w-4" /> Add customer
      </button>
    );
  }
  return (
    <Glass className="max-w-2xl">
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-xs text-muted">Name
          <input required value={name} onChange={(e) => setName(e.target.value)} className={input} />
        </label>
        <label className="grid gap-1 text-xs text-muted">WhatsApp number (optional)
          <input value={phone} inputMode="tel" placeholder="0712 345 678" onChange={(e) => setPhone(e.target.value)} className={input} />
        </label>
        {err && <p role="alert" className="text-sm text-coral sm:col-span-2">{err}</p>}
        <div className="flex gap-2 sm:col-span-2">
          <button className="rounded-full bg-lime px-5 py-2 text-sm font-semibold text-midnight">Save</button>
          <button type="button" onClick={() => setOpen(false)} className="rounded-full px-4 py-2 text-sm text-muted hover:text-ink">Cancel</button>
        </div>
      </form>
    </Glass>
  );
}

function MoneyForm({ bizId, c, kind, onDone }: { bizId: number; c: Debtor; kind: "sale" | "payment"; onDone: () => void }) {
  const [amount, setAmount] = useState(kind === "payment" && c.owed_cents > 0 ? String(c.owed_cents / 100) : "");
  const [date, setDate] = useState(today());
  const [note, setNote] = useState("");
  const [method, setMethod] = useState<"mpesa" | "cash" | "statement">("mpesa");
  const [receipt, setReceipt] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const receipts = useApi<Receipt[]>(kind === "payment" && method === "statement" ? `/business/${bizId}/receipts` : null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      if (kind === "sale") {
        await api(`/business/${bizId}/customers/${c.id}/credit-sales`, {
          method: "POST", body: JSON.stringify({ amount: Number(amount), date, note: note || null }),
        });
      } else {
        const r = receipts.data?.find((x) => x.id === receipt);
        await api(`/business/${bizId}/customers/${c.id}/payments`, {
          method: "POST",
          body: JSON.stringify(method === "statement"
            ? { amount: (r?.amount_cents ?? 0) / 100, date: r?.date, method, statement_entry_id: receipt }
            : { amount: Number(amount), date, method }),
        });
      }
      onDone();
    } catch (x) {
      setErr((x as Error).message);
      setBusy(false);
    }
  }

  const fromStatement = kind === "payment" && method === "statement";
  return (
    <form onSubmit={submit} className="mt-4 grid gap-3 rounded-2xl border border-white/[0.06] bg-midnight/40 p-4 sm:grid-cols-3">
      {kind === "payment" && (
        <label className="grid gap-1 text-xs text-muted">Paid by
          <select value={method} onChange={(e) => setMethod(e.target.value as typeof method)} className={input}>
            <option value="mpesa">M-Pesa</option>
            <option value="cash">Cash</option>
            <option value="statement">M-Pesa, already in a statement</option>
          </select>
        </label>
      )}
      {!fromStatement && (
        <>
          <label className="grid gap-1 text-xs text-muted">{kind === "sale" ? "Sold on credit (KES)" : "Amount paid (KES)"}
            <input required type="number" min="1" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} className={input} />
          </label>
          <label className="grid gap-1 text-xs text-muted">Date
            <input type="date" required value={date} onChange={(e) => setDate(e.target.value)} className={input} />
          </label>
        </>
      )}
      {kind === "sale" && (
        <label className="grid gap-1 text-xs text-muted">What they took (optional)
          <input value={note} maxLength={80} placeholder="10 bags cement" onChange={(e) => setNote(e.target.value)} className={input} />
        </label>
      )}
      {fromStatement && (
        <label className="grid gap-1 text-xs text-muted sm:col-span-2">Which M-Pesa receipt
          <select required value={receipt ?? ""} onChange={(e) => setReceipt(Number(e.target.value) || null)} className={input}>
            <option value="">{receipts.data?.length === 0 ? "No unlinked receipts. Upload a statement first." : "Pick the payment"}</option>
            {(receipts.data ?? []).map((r) => (
              <option key={r.id} value={r.id}>{r.date} · {kesCents(r.amount_cents)} · {r.memo ?? ""}</option>
            ))}
          </select>
        </label>
      )}
      {fromStatement && (
        <p className="text-xs text-muted sm:col-span-3">
          That money is already in your books as a sale. Linking it here moves it to this customer's debt, so it isn't counted as a sale twice.
        </p>
      )}
      {err && <p role="alert" className="text-sm text-coral sm:col-span-3">{err}</p>}
      <button disabled={busy || (fromStatement ? !receipt : !Number(amount))}
        className="rounded-full bg-lime px-5 py-2 text-sm font-semibold text-midnight disabled:opacity-60 sm:col-span-3 sm:justify-self-start">
        {busy ? "Saving…" : kind === "sale" ? "Record credit sale" : "Record payment"}
      </button>
    </form>
  );
}

function Reminder({ c }: { c: Debtor }) {
  const [lang, setLang] = useState<"en" | "sw">("sw");
  const [copied, setCopied] = useState(false);
  const text = c.reminder[lang];
  const link = lang === "en" ? c.reminder.whatsapp_en : c.reminder.whatsapp_sw;
  return (
    <div className="mt-4 rounded-2xl border border-white/[0.06] bg-midnight/40 p-4">
      <div className="mb-2 flex items-center justify-between gap-3">
        <span className="text-xs uppercase tracking-wider text-muted">Reminder draft</span>
        <div className="flex rounded-full border border-white/10 p-0.5 text-xs">
          {(["sw", "en"] as const).map((l) => (
            <button key={l} type="button" onClick={() => setLang(l)}
              className={`rounded-full px-2.5 py-1 ${lang === l ? "bg-white/10 text-ink" : "text-muted"}`}>
              {l === "sw" ? "Kiswahili" : "English"}
            </button>
          ))}
        </div>
      </div>
      <p className="text-sm">{text}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {link ? (
          <a href={link} target="_blank" rel="noreferrer" className={chip}>
            <MessageCircle className="h-4 w-4 text-lime" /> Open in WhatsApp
          </a>
        ) : (
          <span className="text-xs text-muted">Add a phone number to open this in WhatsApp.</span>
        )}
        <button type="button" className={chip}
          onClick={() => navigator.clipboard.writeText(text).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); })}>
          <Copy className="h-4 w-4 text-muted" /> {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <p className="mt-2 text-xs text-muted">Wexlo never sends messages. WhatsApp opens with the text ready, and you press send.</p>
    </div>
  );
}

function DebtorCard({ c, bizId, onChanged }: { c: Debtor; bizId: number; onChanged: () => void }) {
  const [form, setForm] = useState<"sale" | "payment" | "remind" | null>(null);
  const owes = c.owed_cents > 0;
  return (
    <Glass>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="font-semibold">{c.name}</div>
          <div className="text-sm text-muted">
            {owes ? `Owing for ${c.days_outstanding} days` : c.owed_cents < 0 ? "Paid ahead" : "Nothing owed"}
            {c.last_paid ? ` · last paid ${c.last_paid}` : ""}
          </div>
        </div>
        <div className={`font-display text-xl font-bold tabular-nums ${c.level === "watch" ? "text-gold" : owes ? "text-ink" : "text-muted"}`}>
          {kesCents(Math.abs(c.owed_cents))}
        </div>
      </div>
      {owes && (
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          {Object.entries(c.buckets).filter(([, v]) => v > 0).map(([k, v]) => (
            <span key={k} className="inline-flex items-center gap-1.5">
              <span className={`h-2 w-2 rounded-full ${BUCKET_TONE[k]}`} />{k}: {kesCents(v)}
            </span>
          ))}
        </div>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        <button onClick={() => setForm(form === "sale" ? null : "sale")} className={chip}>
          <ReceiptText className="h-4 w-4 text-gold" /> Sold on credit
        </button>
        <button onClick={() => setForm(form === "payment" ? null : "payment")} className={chip}>
          <HandCoins className="h-4 w-4 text-lime" /> They paid
        </button>
        {owes && (
          <button onClick={() => setForm(form === "remind" ? null : "remind")} className={chip}>
            <MessageCircle className="h-4 w-4 text-lime" /> Remind
          </button>
        )}
      </div>
      {form === "remind" && <Reminder c={c} />}
      {(form === "sale" || form === "payment") && (
        <MoneyForm key={form} bizId={bizId} c={c} kind={form} onDone={() => { setForm(null); onChanged(); }} />
      )}
    </Glass>
  );
}

function PaySupplier({ bizId, s, onDone }: { bizId: number; s: SupplierOwed; onDone: () => void }) {
  const [amount, setAmount] = useState(String(Math.max(s.owed_cents, 0) / 100));
  const [date, setDate] = useState(today());
  const [method, setMethod] = useState<"mpesa" | "cash" | "bank" | "statement">("mpesa");
  const [pick, setPick] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const outs = useApi<Receipt[]>(method === "statement" ? `/business/${bizId}/payments-out` : null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    const r = outs.data?.find((x) => x.id === pick);
    try {
      await api(`/business/${bizId}/suppliers/${s.id}/payments`, {
        method: "POST",
        body: JSON.stringify(method === "statement"
          ? { amount: (r?.amount_cents ?? 0) / 100, date: r?.date, method, statement_entry_id: pick }
          : { amount: Number(amount), date, method }),
      });
      onDone();
    } catch (x) {
      setErr((x as Error).message);
    }
  }
  return (
    <form onSubmit={submit} className="mt-4 grid gap-3 rounded-2xl border border-white/[0.06] bg-midnight/40 p-4 sm:grid-cols-3">
      <label className="grid gap-1 text-xs text-muted">Paid by
        <select value={method} onChange={(e) => setMethod(e.target.value as typeof method)} className={input}>
          <option value="mpesa">M-Pesa</option><option value="cash">Cash</option><option value="bank">Bank</option>
          <option value="statement">M-Pesa, already in a statement</option>
        </select>
      </label>
      {method === "statement" ? (
        <label className="grid gap-1 text-xs text-muted sm:col-span-2">Which M-Pesa payment
          <select required value={pick ?? ""} onChange={(e) => setPick(Number(e.target.value) || null)} className={input}>
            <option value="">{outs.data?.length === 0 ? "No payments to link. Upload a statement first." : "Pick the payment"}</option>
            {(outs.data ?? []).map((r) => <option key={r.id} value={r.id}>{r.date} · {kesCents(r.amount_cents)} · {r.memo ?? ""}</option>)}
          </select>
        </label>
      ) : (
        <>
          <label className="grid gap-1 text-xs text-muted">Amount paid (KES)
            <input required type="number" min="1" value={amount} onChange={(e) => setAmount(e.target.value)} className={input} />
          </label>
          <label className="grid gap-1 text-xs text-muted">Date
            <input type="date" required value={date} onChange={(e) => setDate(e.target.value)} className={input} />
          </label>
        </>
      )}
      {err && <p role="alert" className="text-sm text-coral sm:col-span-3">{err}</p>}
      <button className="rounded-full bg-lime px-5 py-2 text-sm font-semibold text-midnight sm:col-span-3 sm:justify-self-start">Record payment</button>
    </form>
  );
}

function YouOwe({ bizId, onChanged, version }: { bizId: number; onChanged: () => void; version: number }) {
  const book = useApi<CreditorsBook>(`/business/${bizId}/creditors?v=${version}`);
  const [open, setOpen] = useState<number | null>(null);
  const d = book.data;
  return (
    <div className="space-y-4">
      {book.error && <ErrorNote message={book.error} onRetry={book.reload} />}
      {d && (
        <Glass className="max-w-3xl">
          <div className="text-xs uppercase tracking-wider text-muted">You owe suppliers</div>
          <div className="font-display text-3xl font-bold tabular-nums">{kesCents(d.total_cents)}</div>
          <p className="mt-1 text-sm text-muted">{d.summary} Deliveries marked "Not paid yet" on the Sell page land here.</p>
        </Glass>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        {(d?.suppliers ?? []).map((s) => (
          <Glass key={s.id}>
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="font-semibold">{s.name}</div>
                <div className="text-sm text-muted">
                  {s.owed_cents > 0 ? `Unpaid for ${s.days_outstanding} days` : "All paid"}{s.last_paid ? ` · last paid ${s.last_paid}` : ""}
                </div>
              </div>
              <div className={`font-display text-xl font-bold tabular-nums ${s.owed_cents > 0 ? "text-ink" : "text-muted"}`}>{kesCents(Math.max(s.owed_cents, 0))}</div>
            </div>
            {s.owed_cents > 0 && (
              <button onClick={() => setOpen(open === s.id ? null : s.id)} className={`${chip} mt-4`}>
                <HandCoins className="h-4 w-4 text-lime" /> I paid them
              </button>
            )}
            {open === s.id && <PaySupplier bizId={bizId} s={s} onDone={() => { setOpen(null); book.reload(); onChanged(); }} />}
          </Glass>
        ))}
      </div>
    </div>
  );
}

export default function Debtors() {
  const { biz, touched, version } = useBusiness();
  const [side, setSide] = useState<"in" | "out">("in");
  const book = useApi<DebtorsBook>(biz ? `/business/${biz.id}/debtors` : null);
  if (!biz) return null;
  const changed = () => { book.reload(); touched(); };
  const d = book.data;
  const total = d?.total_cents ?? 0;
  return (
    <div className="space-y-5">
      <PageHeader eyebrow={biz.name} title="Owed">
        {side === "in" && <AddCustomer bizId={biz.id} onAdded={changed} />}
      </PageHeader>
      <div className="inline-flex rounded-full border border-white/10 p-1 text-sm" role="tablist">
        {([["in", "Owed to you"], ["out", "You owe"]] as const).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={side === k} onClick={() => setSide(k)}
            className={`rounded-full px-4 py-1.5 ${side === k ? "bg-white/10 font-semibold text-ink" : "text-muted"}`}>{label}</button>
        ))}
      </div>
      {side === "out" ? <YouOwe bizId={biz.id} onChanged={touched} version={version} /> : <>
      {book.error && <ErrorNote message={book.error} onRetry={book.reload} />}
      {d && (
        <Glass className="max-w-3xl">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <div className="text-xs uppercase tracking-wider text-muted">Customers owe you</div>
              <div className="font-display text-3xl font-bold tabular-nums">{kesCents(total)}</div>
            </div>
            <p className="max-w-sm text-sm text-muted">{d.summary}</p>
          </div>
          {total > 0 && (
            <>
              <div className="mt-4 flex h-2.5 overflow-hidden rounded-full bg-white/[0.06]" role="img"
                aria-label={d.math.join(", ")}>
                {Object.entries(d.buckets).filter(([, v]) => v > 0).map(([k, v]) => (
                  <div key={k} className={BUCKET_TONE[k]} style={{ width: `${(v / total) * 100}%` }} />
                ))}
              </div>
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
                {Object.entries(d.buckets).map(([k, v]) => (
                  <span key={k} className="inline-flex items-center gap-1.5">
                    <span className={`h-2 w-2 rounded-full ${BUCKET_TONE[k]}`} />{k}: <span className="tabular-nums text-ink">{kesCents(v)}</span>
                  </span>
                ))}
              </div>
            </>
          )}
        </Glass>
      )}
      {d?.customers.length === 0 && (
        <Glass className="max-w-xl text-sm text-muted">
          <BookUser className="mb-2 h-5 w-5" />
          No customers yet. Add the people who buy on credit ("deni"), then record what they take and what they pay back.
        </Glass>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        {(d?.customers ?? []).map((c) => <DebtorCard key={c.id} c={c} bizId={biz.id} onChanged={changed} />)}
      </div>
      <p className="text-xs text-muted">Payments clear the oldest debt first. Credit sales count as sales on the day you sell, not the day you're paid.</p>
      </>}
    </div>
  );
}
