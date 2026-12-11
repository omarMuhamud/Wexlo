import { ArrowDownLeft, Search, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Glass } from "../components/Glass";
import { MonthSwitcher } from "../components/MonthSwitcher";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { Skeleton } from "../components/Skeleton";
import type { Transaction } from "../lib/api";
import { categoryLabel, categoryTone } from "../lib/categories";
import { type Cents, currentMonth, fmt, toCents } from "../lib/money";
import { DEMO_USER_ID, useApi } from "../lib/useApi";

function dayLabel(iso: string) {
  const d = new Date(`${iso}T00:00:00`);
  const today = new Date();
  const yest = new Date();
  yest.setDate(today.getDate() - 1);
  const same = (a: Date, b: Date) => a.toDateString() === b.toDateString();
  if (same(d, today)) return "Today";
  if (same(d, yest)) return "Yesterday";
  return d.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric" });
}

export default function Transactions() {
  const [params, setParams] = useSearchParams();
  const month = params.get("month") ?? currentMonth();
  const category = params.get("category") ?? "";
  const urlQ = params.get("q") ?? "";
  const [q, setQ] = useState(urlQ);
  const [selected, setSelected] = useState(0);
  const searchRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  function setParam(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  }

  // Debounce typing into the URL (which drives the fetch).
  useEffect(() => {
    const id = setTimeout(() => q !== urlQ && setParam("q", q.trim()), 180);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);
  useEffect(() => setQ(urlQ), [urlQ]);

  const qs = new URLSearchParams({ user_id: String(DEMO_USER_ID), month });
  if (category) qs.set("category", category);
  if (urlQ) qs.set("q", urlQ);
  const { data, error, loading, reload } = useApi<Transaction[]>(`/transactions/?${qs}`);
  const { data: cats } = useApi<string[]>(`/transactions/categories?user_id=${DEMO_USER_ID}`);

  const rows = data ?? [];
  const totals = useMemo(() => {
    let inC: Cents = 0;
    let outC: Cents = 0;
    for (const t of rows) {
      const c = toCents(t.amount);
      if (c > 0) inC += c;
      else outC += -c;
    }
    return { inC, outC };
  }, [rows]);

  const groups = useMemo(() => {
    const map = new Map<string, { items: (Transaction & { idx: number })[]; net: Cents }>();
    rows.forEach((t, idx) => {
      const g = map.get(t.date) ?? { items: [], net: 0 };
      g.items.push({ ...t, idx });
      g.net += toCents(t.amount);
      map.set(t.date, g);
    });
    return [...map.entries()];
  }, [rows]);

  useEffect(() => setSelected(0), [month, category, urlQ]);

  // Keyboard: "/" search, j/k or arrows move, Esc clears search.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const typing = document.activeElement === searchRef.current;
      if (e.key === "/" && !typing) {
        e.preventDefault();
        searchRef.current?.focus();
      } else if (e.key === "Escape" && typing) {
        setQ("");
        searchRef.current?.blur();
      } else if (!typing && (e.key === "j" || e.key === "ArrowDown")) {
        e.preventDefault();
        setSelected((s) => Math.min(rows.length - 1, s + 1));
      } else if (!typing && (e.key === "k" || e.key === "ArrowUp")) {
        e.preventDefault();
        setSelected((s) => Math.max(0, s - 1));
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [rows.length]);

  useEffect(() => {
    listRef.current?.querySelector(`[data-idx="${selected}"]`)?.scrollIntoView({ block: "nearest" });
  }, [selected]);

  return (
    <div>
      <PageHeader eyebrow="Transactions" title="Every dollar, in motion">
        <MonthSwitcher month={month} onChange={(m) => setParam("month", m)} />
      </PageHeader>

      <div className="grid gap-4 md:grid-cols-3">
        <Glass className="rise md:col-span-2 !py-3" style={{ ["--i" as string]: 0 }}>
          <label className="flex items-center gap-3">
            <Search className="h-4 w-4 text-muted" aria-hidden />
            <input ref={searchRef} value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search transactions"
              placeholder="Search merchant, category or note"
              className="w-full bg-transparent py-1.5 text-[15px] placeholder:text-muted focus:outline-none" />
            {q ? (
              <button onClick={() => setQ("")} aria-label="Clear search" className="rounded-full p-1 text-muted hover:text-ink"><X className="h-4 w-4" /></button>
            ) : (
              <kbd className="kbd">/</kbd>
            )}
          </label>
        </Glass>
        <Glass className="rise flex items-center justify-between !py-3" style={{ ["--i" as string]: 1 }}>
          <div>
            <div className="text-[11px] uppercase tracking-wider text-muted">In</div>
            <div className="font-display font-semibold tabular-nums text-lime">{fmt(totals.inC, { sign: true })}</div>
          </div>
          <div className="text-right">
            <div className="text-[11px] uppercase tracking-wider text-muted">Out</div>
            <div className="font-display font-semibold tabular-nums">{fmt(-totals.outC)}</div>
          </div>
        </Glass>
      </div>

      <div className="rise mt-4 flex gap-2 overflow-x-auto pb-1" style={{ ["--i" as string]: 2 }} role="group" aria-label="Filter by category">
        {["", ...(cats ?? [])].map((c) => {
          const active = c === category;
          return (
            <button key={c || "all"} onClick={() => setParam("category", c)} aria-pressed={active}
              className={`flex shrink-0 items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm transition-all ${active ? "border-white/20 bg-white/10 text-ink" : "border-white/[0.06] text-muted hover:border-white/15 hover:text-ink"}`}>
              {c && <span className="h-2 w-2 rounded-full" style={{ background: categoryTone(c) }} />}
              {c ? categoryLabel(c) : "All"}
            </button>
          );
        })}
      </div>

      <div className="mt-6" ref={listRef}>
        {error && <ErrorNote message={error} onRetry={reload} />}
        {loading && !data && (
          <div className="space-y-3">
            {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-16" />)}
          </div>
        )}
        {!loading && !error && rows.length === 0 && (
          <Glass className="py-14 text-center">
            <div className="font-display text-lg font-semibold">Nothing here</div>
            <p className="mt-1 text-sm text-muted">No transactions match this month and filter.</p>
          </Glass>
        )}
        <div className={`space-y-6 transition-opacity ${loading && data ? "opacity-60" : ""}`}>
          {groups.map(([day, g], gi) => (
            <section key={day} className="rise" style={{ ["--i" as string]: Math.min(gi + 3, 10) }} aria-label={dayLabel(day)}>
              <div className="sticky top-20 z-10 mb-2 flex items-center justify-between px-2 text-xs">
                <span className="font-medium uppercase tracking-wider text-muted">{dayLabel(day)}</span>
                <span className={`tabular-nums ${g.net > 0 ? "text-lime" : "text-muted"}`}>{fmt(g.net, { sign: true })}</span>
              </div>
              <div className="glass !p-1.5">
                {g.items.map((t) => {
                  const cents = toCents(t.amount);
                  const isSel = t.idx === selected;
                  const tone = categoryTone(t.category);
                  return (
                    <div key={t.id} data-idx={t.idx} onClick={() => setSelected(t.idx)}
                      className={`group relative flex cursor-default items-center gap-4 rounded-2xl px-4 py-3 transition-colors ${isSel ? "bg-white/[0.06]" : "hover:bg-white/[0.03]"}`}>
                      {isSel && <span aria-hidden className="absolute left-0 top-3 bottom-3 w-0.5 rounded-full" style={{ background: tone }} />}
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl font-display text-sm font-bold"
                        style={{ background: `${tone}1f`, color: tone }}>
                        {cents > 0 ? <ArrowDownLeft className="h-4 w-4" /> : (t.merchant ?? "?").charAt(0)}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="truncate font-medium">{t.merchant ?? t.description ?? "Transaction"}</div>
                        <div className="truncate text-xs text-muted">{categoryLabel(t.category)} · {t.account_name}</div>
                      </div>
                      <div className={`font-display text-[15px] font-semibold tabular-nums ${cents > 0 ? "text-lime" : "text-ink"}`}>
                        {fmt(cents, { sign: true })}
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
        {rows.length > 0 && (
          <p className="mt-6 text-center text-xs text-muted/70">
            <kbd className="kbd">/</kbd> search · <kbd className="kbd">j</kbd> <kbd className="kbd">k</kbd> move · <kbd className="kbd">⌘K</kbd> jump
          </p>
        )}
      </div>
    </div>
  );
}
