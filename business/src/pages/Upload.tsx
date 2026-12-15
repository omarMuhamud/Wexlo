import { CheckCircle2, FileUp } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { Glass } from "../components/Glass";
import { PageHeader } from "../components/PageHeader";
import { type BizImport, upload } from "../lib/api";
import { useBusiness } from "../lib/business";

export default function Upload() {
  const { biz, touched } = useBusiness();
  const [file, setFile] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [result, setResult] = useState<BizImport | null>(null);
  const isPdf = file?.name.toLowerCase().endsWith(".pdf") ?? true;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file || !biz) return;
    setBusy(true);
    setErr(null);
    setResult(null);
    const form = new FormData();
    form.append("file", file);
    if (password) form.append("password", password);
    try {
      setResult(await upload<BizImport>(`/business/${biz.id}/imports`, form));
      setPassword("");
      touched();
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader eyebrow={biz?.name ?? "Upload"} title="Upload an M-Pesa statement" />
      <Glass className="max-w-xl">
        <ol className="list-decimal space-y-1 pl-5 text-sm text-muted">
          <li>Dial *334#, choose My Account, then M-Pesa Statement, and request a full statement by email (free).</li>
          <li>Safaricom sends the PDF plus an SMS with its password.</li>
          <li>Upload the PDF here with that password. Till or paybill CSV and Excel exports work too.</li>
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
              <span>
                Added {result.imported_count} transactions
                {result.duplicate_count > 0 && `, ${result.duplicate_count} already in the books`}
                {result.period_start && ` (${result.period_start} to ${result.period_end})`}. The file itself is not kept.{" "}
                <Link to="/audit" className="underline underline-offset-2">See the audit</Link>
              </span>
            </p>
          )}
          <button disabled={!file || busy} className="rounded-full bg-lime px-5 py-2.5 font-semibold text-midnight disabled:opacity-60">
            {busy ? "Reading statement…" : "Upload"}
          </button>
        </form>
      </Glass>
    </div>
  );
}
