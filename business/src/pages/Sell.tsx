import { Banknote, Boxes, CreditCard, Landmark, Minus, PackagePlus, Plus, Search, Smartphone, Trash2, X } from "lucide-react";
import { type FormEvent, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Glass } from "../components/Glass";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { sendSale, usePendingSales } from "../lib/offline";
import { api, type PosDay, type PosItem, type SalesMode } from "../lib/api";
import { kesCents, useBusiness } from "../lib/business";
import { useApi } from "../lib/useApi";

const today = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD in local time
const input = "rounded-xl border border-white/10 bg-midnight/60 px-3 py-2 text-sm text-ink outline-none focus:border-lime/60";
const qtyText = (milli: number) => (milli / 1000).toLocaleString("en-KE", { maximumFractionDigits: 3 });
const SKIP_KEY = "wexlo.pos.skipCount";

const MODES: { id: SalesMode; label: string; hint: string }[] = [
  { id: "close", label: "Close the day only", hint: "One cash-up at closing. M-Pesa comes from your statements." },
  { id: "quick", label: "Quick sale", hint: "Tap items as you sell. Prices are remembered." },
  { id: "stock", label: "Sales + stock", hint: "Quick sale, plus deliveries and stock that warns before you run out." },
];
const PAY = [
  { id: "mpesa", label: "M-Pesa", icon: Smartphone },
  { id: "cash", label: "Cash", icon: Banknote },
  { id: "credit", label: "Credit", icon: CreditCard },
  { id: "bank", label: "Bank", icon: Landmark },
] as const;

type CartLine = { key: string; item_id: number | null; name: string; qty: number; price: number };

function ModeSwitch({ bizId, mode, onChanged }: { bizId: number; mode: SalesMode; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  async function pick(m: SalesMode) {
    if (m === mode) return;
    setBusy(true);
    await api(`/business/${bizId}`, { method: "PATCH", body: JSON.stringify({ sales_mode: m }) }).catch(() => undefined);
    setBusy(false);
    onChanged();
  }
  return (
    <div className="grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label="How this shop records sales">
      {MODES.map((m) => (
        <button key={m.id} role="radio" aria-checked={mode === m.id} disabled={busy} onClick={() => pick(m.id)}
          className={`rounded-2xl border p-3 text-left transition-colors ${mode === m.id ? "border-lime/50 bg-lime/10" : "border-white/10 bg-white/[0.03] hover:bg-white/[0.06]"}`}>
          <div className={`text-sm font-semibold ${mode === m.id ? "text-lime" : "text-ink"}`}>{m.label}</div>
          <div className="mt-0.5 text-xs text-muted">{m.hint}</div>
        </button>
      ))}
    </div>
  );
}

function QuickSale({ bizId, items, onSold }: { bizId: number; items: PosItem[]; onSold: (soldIds: number[]) => void }) {
  const [savedNote, setSavedNote] = useState(false);
  const [cart, setCart] = useState<CartLine[]>([]);
  const [q, setQ] = useState("");
  const [newPrice, setNewPrice] = useState("");
  const [customer, setCustomer] = useState<number | "">("");
  const [creditOpen, setCreditOpen] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const debtors = useApi<{ id: number; name: string }[]>(creditOpen ? `/business/${bizId}/customers` : null);

  const top = items.filter((i) => i.price_cents).slice(0, 12);
  const matches = q.trim() ? items.filter((i) => i.name.toLowerCase().includes(q.trim().toLowerCase())).slice(0, 6) : [];
  const exact = items.some((i) => i.name.toLowerCase() === q.trim().toLowerCase());
  const total = cart.reduce((t, l) => t + Math.round(l.qty * l.price), 0);

  function add(it: PosItem) {
    setCart((c) => {
      const found = c.find((l) => l.item_id === it.id);
      if (found) return c.map((l) => (l === found ? { ...l, qty: l.qty + 1 } : l));
      return [...c, { key: `i${it.id}`, item_id: it.id, name: it.name, qty: 1, price: (it.price_cents ?? 0) / 100 }];
    });
    setQ("");
  }
  function addNew(e: FormEvent) {
    e.preventDefault();
    const name = q.trim();
    if (!name || !Number(newPrice)) return;
    setCart((c) => [...c, { key: `n${Date.now()}`, item_id: null, name, qty: 1, price: Number(newPrice) }]);
    setQ("");
    setNewPrice("");
  }
  const setLine = (key: string, patch: Partial<CartLine>) =>
    setCart((c) => c.map((l) => (l.key === key ? { ...l, ...patch } : l)).filter((l) => l.qty > 0));

  async function pay(method: string) {
    if (method === "credit" && !customer) {
      setCreditOpen(true);
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      const how = await sendSale(bizId, {
        date: today(), method, customer_id: method === "credit" ? customer : null,
        lines: cart.map((l) => ({ item_id: l.item_id, name: l.item_id ? null : l.name, qty: l.qty, price: l.price })),
      });
      setSavedNote(how === "saved");
      const ids = cart.map((l) => l.item_id).filter((x): x is number => x !== null);
      setCart([]);
      setCustomer("");
      setCreditOpen(false);
      onSold(ids);
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Glass>
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" aria-hidden />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type an item: sukari, cement, airtime…"
          aria-label="Find or add an item" className={`${input} w-full pl-9`} />
      </div>
      {q.trim() && (
        <div className="mt-2 space-y-1">
          {matches.map((it) => (
            <button key={it.id} onClick={() => add(it)} className="flex w-full justify-between rounded-xl px-3 py-2 text-left text-sm hover:bg-white/[0.06]">
              <span>{it.name}</span><span className="tabular-nums text-muted">{it.price_cents ? kesCents(it.price_cents) : "set price"}</span>
            </button>
          ))}
          {!exact && (
            <form onSubmit={addNew} className="flex flex-wrap items-center gap-2 rounded-xl border border-dashed border-white/15 p-2">
              <span className="text-sm">New: <span className="font-semibold">{q.trim()}</span> at</span>
              <input required type="number" min="1" inputMode="decimal" placeholder="KES" value={newPrice}
                onChange={(e) => setNewPrice(e.target.value)} aria-label="Price" className={`${input} w-28`} />
              <button className="rounded-full bg-lime px-3 py-1.5 text-sm font-semibold text-midnight">Add</button>
              <span className="text-xs text-muted">Wexlo remembers the price next time.</span>
            </form>
          )}
        </div>
      )}
      {!q.trim() && top.length > 0 && (
        <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {top.map((it) => (
            <button key={it.id} onClick={() => add(it)}
              className="rounded-2xl border border-white/10 bg-white/[0.04] px-3 py-2.5 text-left hover:border-lime/40 hover:bg-white/[0.07]">
              <div className="truncate text-sm font-semibold">{it.name}</div>
              <div className="text-xs tabular-nums text-muted">{kesCents(it.price_cents ?? 0)}{it.low ? " · low" : ""}</div>
            </button>
          ))}
        </div>
      )}
      {savedNote && (
        <p className="mt-3 rounded-xl border border-gold/30 px-3 py-2 text-sm text-gold">
          No network: the sale is saved on this phone and will be sent when you're back online.
        </p>
      )}
      {!q.trim() && top.length === 0 && (
        <p className="mt-3 text-sm text-muted">Type what you sold above. Your most-sold items will show up here as buttons.</p>
      )}

      {cart.length > 0 && (
        <div className="mt-4 rounded-2xl border border-white/[0.06] bg-midnight/40 p-3">
          <ul className="divide-y divide-white/[0.06]">
            {cart.map((l) => (
              <li key={l.key} className="flex flex-wrap items-center gap-2 py-2">
                <span className="min-w-0 basis-full truncate text-sm sm:basis-auto sm:flex-1">{l.name}</span>
                <div className="flex items-center gap-1">
                  <button aria-label="One less" onClick={() => setLine(l.key, { qty: l.qty - 1 })} className="rounded-full p-1 hover:bg-white/10"><Minus className="h-4 w-4" /></button>
                  <input aria-label="Quantity" type="number" min="0" step="any" inputMode="decimal" value={l.qty}
                    onChange={(e) => setLine(l.key, { qty: Number(e.target.value) })} className={`${input} w-16 px-2 py-1 text-center`} />
                  <button aria-label="One more" onClick={() => setLine(l.key, { qty: l.qty + 1 })} className="rounded-full p-1 hover:bg-white/10"><Plus className="h-4 w-4" /></button>
                </div>
                <span className="text-xs text-muted">x</span>
                <input aria-label="Price" type="number" min="1" inputMode="decimal" value={l.price}
                  onChange={(e) => setLine(l.key, { price: Number(e.target.value) })} className={`${input} w-24 px-2 py-1`} />
                <span className="ml-auto w-24 text-right text-sm font-semibold tabular-nums">{kesCents(Math.round(l.qty * l.price * 100))}</span>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex items-center justify-between">
            <button onClick={() => setCart([])} className="text-xs text-muted hover:text-coral">Clear</button>
            <div className="font-display text-2xl font-bold tabular-nums">{kesCents(Math.round(total * 100))}</div>
          </div>
          {creditOpen && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <select aria-label="Customer" value={customer} onChange={(e) => setCustomer(Number(e.target.value) || "")} className={input}>
                <option value="">Who is buying on credit?</option>
                {(debtors.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
              {/* staff can't open Owed; the owner adds customers there */}
              <Link to="/debtors" className="text-xs text-lime">Add a customer</Link>
              <button onClick={() => setCreditOpen(false)} aria-label="Cancel credit" className="p-1 text-muted"><X className="h-4 w-4" /></button>
            </div>
          )}
          {err && <p role="alert" className="mt-2 text-sm text-coral">{err}</p>}
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {PAY.map((p) => (
              <button key={p.id} disabled={busy || total <= 0} onClick={() => pay(p.id)}
                className={`inline-flex items-center justify-center gap-2 rounded-full px-4 py-2.5 text-sm font-semibold disabled:opacity-50 ${p.id === "mpesa" ? "bg-lime text-midnight" : "border border-white/10 bg-white/[0.05] text-ink hover:bg-white/[0.1]"}`}>
                <p.icon className="h-4 w-4" aria-hidden /> {p.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </Glass>
  );
}

function AskCount({ bizId, item, onDone }: { bizId: number; item: PosItem; onDone: () => void }) {
  const [qty, setQty] = useState("");
  async function save(e: FormEvent) {
    e.preventDefault();
    await api(`/business/${bizId}/items/${item.id}/count`, { method: "POST", body: JSON.stringify({ qty: Number(qty), date: today() }) }).catch(() => undefined);
    onDone();
  }
  function skip() {
    const s = new Set<number>(JSON.parse(localStorage.getItem(SKIP_KEY) || "[]"));
    s.add(item.id);
    localStorage.setItem(SKIP_KEY, JSON.stringify([...s]));
    onDone();
  }
  return (
    <Glass className="border-gold/30">
      <form onSubmit={save} className="flex flex-wrap items-center gap-2 text-sm">
        <Boxes className="h-4 w-4 text-gold" aria-hidden />
        <span>About how many <span className="font-semibold">{item.name}</span> are left?</span>
        <input required type="number" min="0" step="any" inputMode="decimal" value={qty} onChange={(e) => setQty(e.target.value)}
          aria-label="How many are left" className={`${input} w-24`} />
        <button className="rounded-full bg-lime px-3 py-1.5 font-semibold text-midnight">Save</button>
        <button type="button" onClick={skip} className="px-2 text-muted hover:text-ink">Skip</button>
        <span className="w-full text-xs text-muted">A rough number is fine. Wexlo keeps it up to date from your sales and deliveries.</span>
      </form>
    </Glass>
  );
}

function Delivery({ bizId, onSaved }: { bizId: number; onSaved: () => void }) {
  const [open, setOpen] = useState(false);
  const [supplier, setSupplier] = useState("");
  const [method, setMethod] = useState("mpesa");
  const [lines, setLines] = useState([{ name: "", qty: "", total: "" }]);
  const [err, setErr] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    try {
      await api(`/business/${bizId}/restocks`, {
        method: "POST",
        body: JSON.stringify({
          date: today(), method, supplier: supplier || null,
          lines: lines.filter((l) => l.name.trim()).map((l) => ({ name: l.name, qty: Number(l.qty), total: Number(l.total) })),
        }),
      });
      setOpen(false);
      setSupplier("");
      setLines([{ name: "", qty: "", total: "" }]);
      onSaved();
    } catch (x) {
      setErr((x as Error).message);
    }
  }
  if (!open) {
    return (
      <button onClick={() => setOpen(true)} className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.05] px-4 py-2 text-sm hover:bg-white/[0.1]">
        <PackagePlus className="h-4 w-4 text-lime" /> Record a delivery
      </button>
    );
  }
  return (
    <Glass>
      <form onSubmit={submit} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-xs text-muted">{method === "unpaid" ? "Supplier (needed to track what you owe)" : "Supplier (optional)"}
            <input required={method === "unpaid"} value={supplier} onChange={(e) => setSupplier(e.target.value)} className={input} />
          </label>
          <label className="grid gap-1 text-xs text-muted">Paid by
            <select value={method} onChange={(e) => setMethod(e.target.value)} className={input}>
              <option value="mpesa">M-Pesa</option><option value="cash">Cash</option><option value="bank">Bank</option>
              <option value="unpaid">Not paid yet (owe the supplier)</option>
            </select>
          </label>
        </div>
        {lines.map((l, i) => (
          <div key={i} className="grid grid-cols-[1fr_5rem_7rem] gap-2">
            <input aria-label="Item" placeholder="Item" value={l.name} className={input}
              onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
            <input aria-label="Quantity" placeholder="Qty" type="number" min="0" step="any" value={l.qty} className={input}
              onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, qty: e.target.value } : x)))} />
            <input aria-label="Total cost" placeholder="Total KES" type="number" min="0" value={l.total} className={input}
              onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, total: e.target.value } : x)))} />
          </div>
        ))}
        <button type="button" onClick={() => setLines([...lines, { name: "", qty: "", total: "" }])} className="text-xs text-lime">+ Another item</button>
        <p className="text-xs text-muted">Wexlo works out the cost of each one and starts counting the stock from here.</p>
        {err && <p role="alert" className="text-sm text-coral">{err}</p>}
        <div className="flex gap-2">
          <button className="rounded-full bg-lime px-5 py-2 text-sm font-semibold text-midnight">Save delivery</button>
          <button type="button" onClick={() => setOpen(false)} className="px-3 text-sm text-muted">Cancel</button>
        </div>
      </form>
    </Glass>
  );
}

function StockList({ items, bizId, onChanged }: { items: PosItem[]; bizId: number; onChanged: () => void }) {
  const tracked = items.filter((i) => i.track_stock).sort((a, b) => (a.days_left ?? 9999) - (b.days_left ?? 9999));
  const [counting, setCounting] = useState<number | null>(null);
  const [qty, setQty] = useState("");
  if (tracked.length === 0) return <p className="text-sm text-muted">Record a delivery and Wexlo starts counting stock from there. No need to count the whole shop.</p>;
  return (
    <ul className="divide-y divide-white/[0.06]">
      {tracked.map((it) => (
        <li key={it.id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
          <span className="min-w-0 basis-full truncate font-medium sm:basis-auto sm:flex-1">{it.name}</span>
          <span className="tabular-nums">{qtyText(it.stock_milli ?? 0)} left</span>
          <span className={`text-xs sm:w-28 sm:text-right ${it.low ? "text-gold" : "text-muted"}`}>
            {it.days_left !== null ? (it.low ? `Runs out in ${it.days_left} days` : `About ${it.days_left} days`) : "No sales yet"}
          </span>
          {it.margin_cents !== null && <span className="text-xs text-muted sm:w-28 sm:text-right">Makes {kesCents(it.margin_cents)} each</span>}
          {counting === it.id ? (
            <form className="flex gap-1" onSubmit={async (e) => {
              e.preventDefault();
              await api(`/business/${bizId}/items/${it.id}/count`, { method: "POST", body: JSON.stringify({ qty: Number(qty), date: today() }) }).catch(() => undefined);
              setCounting(null); setQty(""); onChanged();
            }}>
              <input autoFocus required type="number" min="0" step="any" value={qty} onChange={(e) => setQty(e.target.value)} aria-label="Counted" className={`${input} w-20 px-2 py-1`} />
              <button className="rounded-full bg-lime px-3 text-xs font-semibold text-midnight">Save</button>
            </form>
          ) : (
            <button onClick={() => setCounting(it.id)} className="ml-auto text-xs text-lime sm:ml-0">Count</button>
          )}
        </li>
      ))}
    </ul>
  );
}

export default function Sell() {
  const { biz, reload, touched, version } = useBusiness();
  const pending = usePendingSales(touched);
  const items = useApi<PosItem[]>(biz ? `/business/${biz.id}/items?v=${version}` : null);
  const day = useApi<PosDay>(biz ? `/business/${biz.id}/sales?v=${version}` : null);
  const [asked, setAsked] = useState<number[]>([]);
  const skipped = useMemo<number[]>(() => JSON.parse(localStorage.getItem(SKIP_KEY) || "[]"), [asked]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!biz) return null;
  const mode = biz.role === "owner" ? biz.sales_mode ?? "close" : biz.sales_mode === "stock" ? "stock" : "quick";
  const changed = () => { touched(); };
  const ask = mode === "stock" ? (items.data ?? []).find((i) => i.ask_count && !skipped.includes(i.id) && !asked.includes(i.id)) : undefined;
  const d = day.data;

  async function voidSale(id: number) {
    if (!biz || !window.confirm("Remove this sale? Its money and stock go back.")) return;
    await api(`/business/${biz.id}/sales/${id}`, { method: "DELETE" }).catch((e: Error) => window.alert(e.message));
    changed();
  }

  return (
    <div className="space-y-5">
      <PageHeader eyebrow={biz.name} title="Sell" />
      {biz.role === "owner" && <ModeSwitch bizId={biz.id} mode={mode} onChanged={reload} />}
      {pending > 0 && (
        <p className="rounded-xl border border-gold/30 px-3 py-2 text-sm text-gold">
          {pending} {pending === 1 ? "sale is" : "sales are"} saved on this phone, waiting for the network. They send by themselves.
        </p>
      )}
      {items.error && <ErrorNote message={items.error} onRetry={items.reload} />}

      {mode === "close" ? (
        <Glass className="max-w-2xl text-sm text-muted">
          You close the day once: count the till on the <Link to="/cash" className="text-lime">Cash-up</Link> page. M-Pesa comes from your statements, and
          credit sales go in <Link to="/debtors" className="text-lime">Debtors</Link>. Switch to Quick sale any time to record sales as they happen.
        </Glass>
      ) : (
        <>
          {ask && <AskCount bizId={biz.id} item={ask} onDone={() => { setAsked([...asked, ask.id]); changed(); }} />}
          <QuickSale bizId={biz.id} items={items.data ?? []} onSold={changed} />
        </>
      )}

      {d && d.count > 0 && (
        <Glass>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <div className="text-xs uppercase tracking-wider text-muted">Sold today</div>
              <div className="font-display text-3xl font-bold tabular-nums">{kesCents(d.total_cents)}</div>
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
              {PAY.filter((p) => d.by_method_cents[p.id] > 0).map((p) => (
                <span key={p.id}>{p.label}: <span className="tabular-nums text-ink">{kesCents(d.by_method_cents[p.id])}</span></span>
              ))}
            </div>
          </div>
          <ul className="mt-3 divide-y divide-white/[0.06] text-sm">
            {d.sales.slice(0, 8).map((s) => (
              <li key={s.id} className="flex items-center gap-3 py-2">
                <span className="hidden w-12 text-xs text-muted sm:inline">{s.time}</span>
                <span className="min-w-0 flex-1 truncate">{s.lines.map((l) => `${qtyText(l.qty_milli)} ${l.name}`).join(", ")}</span>
                <span className="hidden text-xs text-muted sm:inline">{PAY.find((p) => p.id === s.method)?.label}{s.by && biz.role === "owner" ? ` · ${s.by}` : ""}</span>
                <span className="w-24 text-right tabular-nums">{kesCents(s.total_cents)}</span>
                <button aria-label="Remove sale" onClick={() => voidSale(s.id)} className="p-1 text-muted hover:text-coral"><Trash2 className="h-3.5 w-3.5" /></button>
              </li>
            ))}
          </ul>
          {d.by_method_cents.cash > 0 && (
            <p className="mt-2 text-xs text-muted">Cash sales are already in the till check: at closing you only count the till.</p>
          )}
        </Glass>
      )}

      {mode === "stock" && (
        <Glass>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-display text-lg font-semibold">Stock</h2>
          </div>
          <div className="mb-4"><Delivery bizId={biz.id} onSaved={changed} /></div>
          <StockList items={items.data ?? []} bizId={biz.id} onChanged={changed} />
        </Glass>
      )}
    </div>
  );
}
