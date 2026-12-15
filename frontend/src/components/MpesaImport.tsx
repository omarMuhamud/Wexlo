import { CheckCircle2, ChevronDown, FileUp, Smartphone } from "lucide-react";
import { type FormEvent, useState } from "react";
import type { PersonalImport } from "../lib/api";
import { useAuth } from "../lib/auth";
import { getCurrency } from "../lib/money";
import { Glass } from "./Glass";

/** Add an M-Pesa statement (PDF from *334# with its SMS password, or CSV/Excel). Shared reader with Wexlo Business. */
export function MpesaImport({ onImported }: { onImported: () => void }) {
  const { refreshCurrency } = useAuth();
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<PersonalImport | null>(null);
  const isPdf = file?.name.toLowerCase().endsWith(".pdf") ?? true;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setErr(null);
    const form = new FormData();
    form.append("file", file);
    if (password) form.append("password", password);
    try {
      const res = await fetch("/api/accounts/mpesa", { method: "POST", body: form, credentials: "same-origin" });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : `Upload failed (${res.status})`);
      setDone(body as PersonalImport);
      setPassword("");
      setFile(null);
      const before = getCurrency();
      await refreshCurrency();
      if (getCurrency() !== before) window.location.reload(); // first M-Pesa upload switches the app to KES
      else onImported();
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Glass className="rise !py-4" style={{ ["--i" as string]: 1 }}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-lime/15 text-lime"><Smartphone className="h-5 w-5" /></div>
          <div>
            <div className="text-sm font-semibold">Add your M-Pesa statement</div>
            <div className="text-xs text-muted">
              {done
                ? `Added ${done.imported_count} transactions${done.duplicate_count ? `, ${done.duplicate_count} were already here` : ""}.`
                : "Dial *334#, My Account, M-Pesa Statement. Free, arrives by email."}
            </div>
          </div>
        </div>
        <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
          className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-4 py-2 text-sm font-medium hover:bg-white/[0.08]">
          {open ? "Close" : "Upload"} <ChevronDown className={`h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
        </button>
      </div>
      {open && (
        <form onSubmit={submit} className="mt-4 grid gap-3 animate-fade">
          <label className="flex cursor-pointer items-center gap-3 rounded-xl border border-dashed border-white/15 bg-midnight/40 px-4 py-2.5 text-sm hover:border-lime/50">
            <FileUp className="h-4 w-4 shrink-0 text-lime" aria-hidden />
            <span className="truncate">{file ? file.name : "Choose statement (PDF, CSV or Excel)"}</span>
            <input type="file" accept=".pdf,.csv,.xlsx" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <div className="flex items-end gap-3">
            {isPdf && (
              <label className="grid min-w-0 flex-1 gap-1 text-xs text-muted">
                Password from the SMS
                <input type="password" autoComplete="off" inputMode="numeric" value={password} onChange={(e) => setPassword(e.target.value)}
                  className="rounded-xl border border-white/10 bg-midnight/60 px-3 py-2 text-sm text-ink outline-none focus:border-lime/60" />
              </label>
            )}
            <button disabled={!file || busy} className="shrink-0 rounded-full bg-lime px-5 py-2.5 text-sm font-semibold text-midnight disabled:opacity-60">
              {busy ? "Reading…" : "Add"}
            </button>
          </div>
          {err && <p role="alert" className="text-sm text-coral">{err}</p>}
          {done && !err && (
            <p className="flex items-center gap-2 text-xs text-muted">
              <CheckCircle2 className="h-4 w-4 text-teal" aria-hidden /> The file itself is not kept, only the transactions read from it.
            </p>
          )}
        </form>
      )}
    </Glass>
  );
}
