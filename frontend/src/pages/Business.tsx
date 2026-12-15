import { AlertTriangle, Calculator, CheckCircle2, ChevronDown, FileUp, Info, Printer, Store } from "lucide-react";
import { type FormEvent, useEffect, useMemo, useState } from "react";
import { Glass } from "../components/Glass";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import {
  api,
  type Audit,
  type AuditInsight,
  type BizAccount,
  type BizEntry,
  type BizImport,
  type Business as Biz,
} from "../lib/api";
import { useApi } from "../lib/useApi";

type Tab = "audit" | "review" | "upload";

const kes = (amount: number) =>
  `${amount < 0 ? "-" : ""}KES ${Math.abs(amount).toLocaleString("en-KE", { maximumFractionDigits: 0 })}`;

/** "Merchant Payment to 512345 - NAIVAS WESTLANDS" -> "NAIVAS WESTLANDS" (same idea as the backend). */
function guessPayee(memo: string | null): string {
  if (!memo) return "";
  const m = memo.trim().match(/(?:-\s*|\*{2,}\d*\s+)([A-Za-z][A-Za-z0-9 .&'/-]{2,})$/);
  return m && !/original conversation/i.test(m[1]) ? m[1].trim() : "";
}

function CreateBusiness({ onCreated }: { onCreated: () => void }) {
  const [name, setName] = useState("");
  const [pin, setPin] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api("/business", { method: "POST", body: JSON.stringify({ name, kra_pin: pin || null }) });
      onCreated();
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Glass className="max-w-xl">
      <div className="flex items-center gap-3">
        <Store className="h-6 w-6 text-lime" aria-hidden />
        <h2 className="font-display text-xl font-semibold">Add your business</h2>
      </div>
      <p className="mt-2 text-sm text-muted">
        Upload an M-Pesa statement and Wexlo shows what the business really makes, where money leaks, and what tax applies.
      </p>
      <form onSubmit={submit} className="mt-5 grid gap-3">
        <label className="grid gap-1 text-sm">
          <span className="text-muted">Business name</span>
          <input required maxLength={80} value={name} onChange={(e) => setName(e.target.value)}
            className="rounded-xl border border-white/10 bg-midnight/60 px-3 py-2.5 text-ink outline-none focus:border-lime/60" />
        </label>
        <label className="grid gap-1 text-sm">
          <span className="text-muted">KRA PIN (optional)</span>
          <input maxLength={20} value={pin} onChange={(e) => setPin(e.target.value)}
            className="rounded-xl border border-white/10 bg-midnight/60 px-3 py-2.5 uppercase text-ink outline-none focus:border-lime/60" />
        </label>
        {err && <p role="alert" className="text-sm text-coral">{err}</p>}
        <button disabled={busy} className="mt-1 rounded-full bg-lime px-5 py-2.5 font-semibold text-midnight disabled:opacity-60">
          {busy ? "Creating…" : "Create business"}
        </button>
      </form>
    </Glass>
  );
}

function Upload({ bizId, onDone }: { bizId: number; onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [result, setResult] = useState<BizImport | null>(null);
  const isPdf = file?.name.toLowerCase().endsWith(".pdf") ?? true;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setErr(null);
    setResult(null);
    const form = new FormData();
    form.append("file", file);
    if (password) form.append("password", password);
    try {
      const res = await fetch(`/api/business/${bizId}/imports`, { method: "POST", body: form, credentials: "same-origin" });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : `Upload failed (${res.status})`);
      setResult(body as BizImport);
      setPassword("");
      onDone();
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Glass className="max-w-xl">
      <h2 className="font-display text-xl font-semibold">Upload an M-Pesa statement</h2>
      <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-muted">
        <li>Dial *334#, choose My Account, then M-Pesa Statement, and request a full statement by email (free).</li>
        <li>Safaricom sends the PDF plus an SMS with its password.</li>
        <li>Upload the PDF here with that password. Business till CSV or Excel exports work too.</li>
      </ol>
      <form onSubmit={submit} className="mt-5 grid gap-3">
        <label className="flex cursor-pointer items-center gap-3 rounded-xl border border-dashed border-white/15 bg-midnight/40 px-4 py-4 text-sm hover:border-lime/50">
          <FileUp className="h-5 w-5 text-lime" aria-hidden />
          <span className="truncate">{file ? file.name : "Choose statement (PDF, CSV or Excel)"}</span>
          <input type="file" accept=".pdf,.csv,.xlsx" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </label>
        {isPdf && (
          <label className="grid gap-1 text-sm">
            <span className="text-muted">Statement password (from the SMS)</span>
            <input type="password" autoComplete="off" inputMode="numeric" value={password} onChange={(e) => setPassword(e.target.value)}
              className="rounded-xl border border-white/10 bg-midnight/60 px-3 py-2.5 text-ink outline-none focus:border-lime/60" />
          </label>
        )}
        {err && <p role="alert" className="text-sm text-coral">{err}</p>}
        {result && (
          <p className="flex items-start gap-2 text-sm text-teal">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            Added {result.imported_count} transactions
            {result.duplicate_count > 0 && `, ${result.duplicate_count} already in the books`}
            {result.period_start && ` (${result.period_start} to ${result.period_end})`}. The file itself is not kept.
          </p>
        )}
        <button disabled={!file || busy} className="rounded-full bg-lime px-5 py-2.5 font-semibold text-midnight disabled:opacity-60">
          {busy ? "Reading statement…" : "Upload"}
        </button>
      </form>
    </Glass>
  );
}

function ReviewRow({ e, options, bizId, onSaved }: { e: BizEntry; options: BizAccount[]; bizId: number; onSaved: () => void }) {
  const [code, setCode] = useState("");
  const [remember, setRemember] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const payee = guessPayee(e.memo);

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
          className="rounded-xl border border-white/10 bg-midnight px-2 py-1.5 text-sm text-ink">
          <option value="">Choose…</option>
          {options.map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}
        </select>
        {payee && (
          <label className="flex items-center gap-1.5 text-xs text-muted">
            <input type="checkbox" checked={remember} onChange={(ev) => setRemember(ev.target.checked)} className="accent-lime" />
            Always for {payee}
          </label>
        )}
      </div>
      {err && <p role="alert" className="text-xs text-coral sm:col-span-2">{err}</p>}
    </li>
  );
}

function Review({ bizId, onChanged }: { bizId: number; onChanged: () => void }) {
  const entries = useApi<BizEntry[]>(`/business/${bizId}/entries?needs_review=true&limit=200`);
  const accounts = useApi<BizAccount[]>(`/business/${bizId}/accounts`);
  const opts = useMemo(() => {
    const all = accounts.data ?? [];
    return {
      out: all.filter((a) => (a.type === "expense" && a.code !== "6900") || ["3100", "1100", "2000", "2100", "1500", "1200"].includes(a.code)),
      in: all.filter((a) => (a.type === "income" && a.code !== "4900") || ["3000", "1100", "2100"].includes(a.code)),
    };
  }, [accounts.data]);

  if (entries.error) return <ErrorNote message={entries.error} onRetry={entries.reload} />;
  const list = entries.data ?? [];
  return (
    <Glass>
      <h2 className="font-display text-xl font-semibold">Sort these once</h2>
      <p className="mt-1 text-sm text-muted">
        Tell Wexlo what each payment was. With "Always" ticked, every past and future payment to that name is sorted the same way.
        Personal spending goes under Owner drawings, so the business profit stays honest.
      </p>
      {list.length === 0 && !entries.loading && (
        <p className="mt-6 flex items-center gap-2 text-sm text-teal"><CheckCircle2 className="h-4 w-4" aria-hidden /> Everything is sorted.</p>
      )}
      <ul className="mt-4">
        {list.map((e) => (
          <ReviewRow key={e.id} e={e} bizId={bizId} options={e.amount < 0 ? opts.out : opts.in}
            onSaved={() => { entries.reload(); onChanged(); }} />
        ))}
      </ul>
    </Glass>
  );
}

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

function AuditView({ bizId, refresh, onUpload }: { bizId: number; refresh: number; onUpload: () => void }) {
  const audit = useApi<Audit>(`/business/${bizId}/audit?r=${refresh}`);
  if (audit.error) return <ErrorNote message={audit.error} onRetry={audit.reload} />;
  if (!audit.data) return <Glass><div className="h-24 animate-pulse rounded-xl bg-white/[0.04]" /></Glass>;
  const a = audit.data;
  if (!a.has_data) {
    return (
      <Glass className="max-w-xl">
        <p className="text-muted">{a.message}</p>
        <button onClick={onUpload} className="mt-4 rounded-full bg-lime px-5 py-2.5 font-semibold text-midnight">Upload a statement</button>
      </Glass>
    );
  }
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 text-sm text-muted">
        <span>{a.start} to {a.end} · {a.days} days</span>
        <button onClick={() => window.print()} className="no-print inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 text-ink hover:bg-white/15">
          <Printer className="h-4 w-4" aria-hidden /> Print or save PDF
        </button>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {a.insights.map((i) => <InsightCard key={i.key} i={i} />)}
      </div>
      <p className="mt-6 text-xs text-muted">{a.note} Tax figures are estimates to plan with, not tax advice.</p>
    </div>
  );
}

export default function Business() {
  const list = useApi<Biz[]>("/business");
  const [bizId, setBizId] = useState<number | null>(null);
  const [tab, setTab] = useState<Tab>("audit");
  const [refresh, setRefresh] = useState(0);
  const review = useApi<BizEntry[]>(bizId ? `/business/${bizId}/entries?needs_review=true&limit=200&r=${refresh}` : null);

  useEffect(() => {
    if (list.data?.length && !list.data.some((b) => b.id === bizId)) setBizId(list.data[0].id);
  }, [list.data, bizId]);

  if (list.error) return <ErrorNote message={list.error} onRetry={list.reload} />;
  const biz = list.data?.find((b) => b.id === bizId);
  const reviewCount = review.data?.length ?? 0;
  const bump = () => setRefresh((r) => r + 1);

  return (
    <div>
      <PageHeader eyebrow="Wexlo Business" title={biz ? biz.name : "Your business"}>
        {list.data && list.data.length > 1 && (
          <select aria-label="Business" value={bizId ?? ""} onChange={(e) => setBizId(Number(e.target.value))}
            className="rounded-full border border-white/10 bg-midnight px-3 py-1.5 text-sm">
            {list.data.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
        )}
      </PageHeader>

      {list.data && list.data.length === 0 && <CreateBusiness onCreated={list.reload} />}

      {biz && (
        <>
          <div role="tablist" className="no-print mb-5 inline-flex rounded-full border border-white/10 bg-white/[0.03] p-1 text-sm">
            {([["audit", "Audit"], ["review", `To sort${reviewCount ? ` (${reviewCount})` : ""}`], ["upload", "Upload"]] as const).map(([k, label]) => (
              <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                className={`rounded-full px-4 py-1.5 font-medium transition-colors ${tab === k ? "bg-white/[0.1] text-ink" : "text-muted hover:text-ink"}`}>
                {label}
              </button>
            ))}
          </div>
          {tab === "audit" && <AuditView bizId={biz.id} refresh={refresh} onUpload={() => setTab("upload")} />}
          {tab === "review" && <Review bizId={biz.id} onChanged={bump} />}
          {tab === "upload" && <Upload bizId={biz.id} onDone={bump} />}
        </>
      )}
    </div>
  );
}
