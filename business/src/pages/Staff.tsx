import { HandCoins, KeyRound, Plus, UserRound, Wallet } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Glass } from "../components/Glass";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { api, type PayRecord, type Staff as StaffT } from "../lib/api";
import { kes, useBusiness } from "../lib/business";
import { useApi } from "../lib/useApi";

const today = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD in local time
const input = "rounded-xl border border-white/10 bg-midnight/60 px-3 py-2 text-sm text-ink outline-none focus:border-lime/60";
const PERIOD = { monthly: "a month", weekly: "a week", daily: "a day" } as const;

function AddStaff({ bizId, onAdded }: { bizId: number; onAdded: () => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [pay, setPay] = useState("");
  const [period, setPeriod] = useState<"monthly" | "weekly" | "daily">("monthly");
  const [day, setDay] = useState("30");
  const [err, setErr] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    try {
      await api(`/business/${bizId}/staff`, {
        method: "POST",
        body: JSON.stringify({ name, pay: Number(pay), pay_period: period, pay_day: period === "daily" ? null : Number(day) }),
      });
      setName("");
      setPay("");
      setOpen(false);
      onAdded();
    } catch (x) {
      setErr((x as Error).message);
    }
  }

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} className="inline-flex items-center gap-2 rounded-full bg-lime px-4 py-2 text-sm font-semibold text-midnight">
        <Plus className="h-4 w-4" /> Add staff
      </button>
    );
  }
  return (
    <Glass className="max-w-2xl">
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-xs text-muted">Name
          <input required value={name} onChange={(e) => setName(e.target.value)} className={input} />
        </label>
        <label className="grid gap-1 text-xs text-muted">Pay (KES)
          <input required type="number" min="1" inputMode="numeric" value={pay} onChange={(e) => setPay(e.target.value)} className={input} />
        </label>
        <label className="grid gap-1 text-xs text-muted">Paid
          <select value={period} onChange={(e) => { const p = e.target.value as typeof period; setPeriod(p); setDay(p === "weekly" ? "5" : "30"); }} className={input}>
            <option value="monthly">Monthly</option>
            <option value="weekly">Weekly</option>
            <option value="daily">Daily</option>
          </select>
        </label>
        {period === "monthly" && (
          <label className="grid gap-1 text-xs text-muted">Pay day (day of month)
            <input type="number" min="1" max="31" value={day} onChange={(e) => setDay(e.target.value)} className={input} />
          </label>
        )}
        {period === "weekly" && (
          <label className="grid gap-1 text-xs text-muted">Pay day
            <select value={day} onChange={(e) => setDay(e.target.value)} className={input}>
              {["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map((d, i) => <option key={d} value={i}>{d}</option>)}
            </select>
          </label>
        )}
        {err && <p role="alert" className="text-sm text-coral sm:col-span-2">{err}</p>}
        <div className="flex gap-2 sm:col-span-2">
          <button className="rounded-full bg-lime px-5 py-2 text-sm font-semibold text-midnight">Save</button>
          <button type="button" onClick={() => setOpen(false)} className="rounded-full px-4 py-2 text-sm text-muted hover:text-ink">Cancel</button>
        </div>
      </form>
    </Glass>
  );
}

function PayForm({ bizId, s, kind, onDone }: { bizId: number; s: StaffT; kind: "salary" | "advance"; onDone: () => void }) {
  const [amount, setAmount] = useState(kind === "salary" ? String(s.pay) : "");
  const [date, setDate] = useState(today());
  const [method, setMethod] = useState<"mpesa" | "cash">("mpesa");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const gross = Number(amount) || 0;
  const back = kind === "salary" ? Math.min(s.advances_owed, gross) : 0;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api(`/business/${bizId}/staff/${s.id}/pay`, { method: "POST", body: JSON.stringify({ kind, amount: gross, date, method }) });
      onDone();
    } catch (x) {
      setErr((x as Error).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="mt-4 grid gap-3 rounded-2xl border border-white/[0.06] bg-midnight/40 p-4 sm:grid-cols-3">
      <label className="grid gap-1 text-xs text-muted">{kind === "salary" ? "Salary (KES)" : "Advance (KES)"}
        <input required type="number" min="1" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} className={input} />
      </label>
      <label className="grid gap-1 text-xs text-muted">Date
        <input type="date" required value={date} onChange={(e) => setDate(e.target.value)} className={input} />
      </label>
      <label className="grid gap-1 text-xs text-muted">Paid by
        <select value={method} onChange={(e) => setMethod(e.target.value as "mpesa" | "cash")} className={input}>
          <option value="mpesa">M-Pesa</option>
          <option value="cash">Cash</option>
        </select>
      </label>
      {kind === "salary" && back > 0 && (
        <p className="text-sm text-muted sm:col-span-3">
          {kes(back)} of advances comes back off this salary, so you pay <span className="font-semibold text-ink">{kes(gross - back)}</span>.
        </p>
      )}
      {err && <p role="alert" className="text-sm text-coral sm:col-span-3">{err}</p>}
      <button disabled={busy || !gross} className="rounded-full bg-lime px-5 py-2 text-sm font-semibold text-midnight disabled:opacity-60 sm:col-span-3 sm:justify-self-start">
        {busy ? "Saving…" : kind === "salary" ? "Record salary" : "Record advance"}
      </button>
    </form>
  );
}

function LoginForm({ bizId, s, onDone }: { bizId: number; s: StaffT; onDone: () => void }) {
  const [phone, setPhone] = useState(s.phone ?? "");
  const [pin, setPin] = useState("");
  const [err, setErr] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    try {
      await api(`/business/${bizId}/staff/${s.id}/login`, { method: "POST", body: JSON.stringify({ phone, pin }) });
      onDone();
    } catch (x) {
      setErr((x as Error).message);
    }
  }
  async function remove() {
    if (!window.confirm(`Stop ${s.name} signing in?`)) return;
    await api(`/business/${bizId}/staff/${s.id}/login`, { method: "DELETE" }).catch(() => undefined);
    onDone();
  }
  return (
    <form onSubmit={submit} className="mt-4 grid gap-3 rounded-2xl border border-white/[0.06] bg-midnight/40 p-4 sm:grid-cols-2">
      <label className="grid gap-1 text-xs text-muted">Their phone number
        <input required inputMode="tel" placeholder="0712 345 678" value={phone} onChange={(e) => setPhone(e.target.value)} className={input} />
      </label>
      <label className="grid gap-1 text-xs text-muted">A 6-digit PIN for them
        <input required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))} className={input} />
      </label>
      <p className="text-xs text-muted sm:col-span-2">
        They sign in with "staff sign in". They only see Sell and Cash-up: no profit, debts or other staff. Every sale shows who made it.
      </p>
      {err && <p role="alert" className="text-sm text-coral sm:col-span-2">{err}</p>}
      <div className="flex gap-2 sm:col-span-2">
        <button className="rounded-full bg-lime px-5 py-2 text-sm font-semibold text-midnight">{s.login_phone ? "Change PIN" : "Give login"}</button>
        {s.login_phone && <button type="button" onClick={remove} className="px-3 text-sm text-coral">Remove login</button>}
      </div>
    </form>
  );
}

function StaffCard({ s, bizId, onChanged }: { s: StaffT; bizId: number; onChanged: () => void }) {
  const [form, setForm] = useState<"salary" | "advance" | "login" | null>(null);
  const history = useApi<PayRecord[]>(`/business/${bizId}/staff/${s.id}/pay?n=${s.last_paid}-${s.advances_owed}`);
  return (
    <Glass>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/[0.06]"><UserRound className="h-5 w-5 text-muted" /></div>
          <div>
            <div className="font-semibold">{s.name}</div>
            <div className="text-sm text-muted">{kes(s.pay)} {PERIOD[s.pay_period]}{s.last_paid ? ` · last paid ${s.last_paid}` : ""}</div>
          </div>
        </div>
        {s.advances_owed > 0 && (
          <span className="rounded-full border border-gold/30 px-3 py-1 text-xs text-gold">Owes {kes(s.advances_owed)} in advances</span>
        )}
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <button onClick={() => setForm(form === "salary" ? null : "salary")}
          className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-sm hover:bg-white/[0.08]">
          <Wallet className="h-4 w-4 text-lime" /> Pay salary
        </button>
        <button onClick={() => setForm(form === "advance" ? null : "advance")}
          className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-sm hover:bg-white/[0.08]">
          <HandCoins className="h-4 w-4 text-gold" /> Give advance
        </button>
        <button onClick={() => setForm(form === "login" ? null : "login")}
          className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-sm hover:bg-white/[0.08]">
          <KeyRound className="h-4 w-4 text-muted" /> {s.login_phone ? "Login: on" : "Give login"}
        </button>
      </div>
      {form === "login" && <LoginForm bizId={bizId} s={s} onDone={() => { setForm(null); onChanged(); }} />}
      {(form === "salary" || form === "advance") && <PayForm key={form} bizId={bizId} s={s} kind={form} onDone={() => { setForm(null); onChanged(); }} />}
      {history.data && history.data.length > 0 && (
        <ul className="mt-4 divide-y divide-white/[0.06] text-sm">
          {history.data.slice(0, 5).map((r) => (
            <li key={r.id} className="flex justify-between gap-3 py-2">
              <span className="text-muted">{r.date} · {r.kind === "salary" ? "Salary" : "Advance"} · {r.method === "cash" ? "cash" : "M-Pesa"}</span>
              <span className="tabular-nums">
                {kes(r.paid_out)}
                {r.advance_deducted > 0 && <span className="text-muted"> (+{kes(r.advance_deducted)} advance back)</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Glass>
  );
}

export default function Staff() {
  const { biz, touched } = useBusiness();
  const staff = useApi<StaffT[]>(biz ? `/business/${biz.id}/staff` : null);
  if (!biz) return null;
  const changed = () => { staff.reload(); touched(); };
  const owed = (staff.data ?? []).reduce((t, s) => t + s.advances_owed, 0);
  return (
    <div className="space-y-5">
      <PageHeader eyebrow={biz.name} title="Staff and pay">
        <AddStaff bizId={biz.id} onAdded={changed} />
      </PageHeader>
      <p className="max-w-2xl text-sm text-muted">
        Record wages and salary advances here. Advances come off the next salary automatically, and the forecast plans for each pay day.
        {owed > 0 && <> Staff owe <span className="text-gold">{kes(owed)}</span> in advances.</>}
      </p>
      {staff.error && <ErrorNote message={staff.error} onRetry={staff.reload} />}
      {staff.data?.length === 0 && <Glass className="max-w-xl text-sm text-muted">No staff yet. Add the people you pay to plan for wages.</Glass>}
      <div className="grid gap-4 md:grid-cols-2">
        {(staff.data ?? []).filter((s) => s.active).map((s) => <StaffCard key={s.id} s={s} bizId={biz.id} onChanged={changed} />)}
      </div>
      <p className="text-xs text-muted">Basic pay tracking only. PAYE, SHIF, NSSF and the housing levy are not worked out here yet.</p>
    </div>
  );
}
