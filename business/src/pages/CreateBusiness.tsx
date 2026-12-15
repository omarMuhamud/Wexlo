import { Store } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Glass } from "../components/Glass";
import { PageHeader } from "../components/PageHeader";
import { api, type Business } from "../lib/api";
import { useBusiness } from "../lib/business";

export default function CreateBusiness() {
  const { reload, select } = useBusiness();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [pin, setPin] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const b = await api<Business>("/business", { method: "POST", body: JSON.stringify({ name, kra_pin: pin || null }) });
      select(b.id);
      reload();
      navigate("/upload");
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader eyebrow="Get started" title="Add your business" />
      <Glass className="max-w-xl">
        <div className="flex items-center gap-3">
          <Store className="h-6 w-6 text-lime" aria-hidden />
          <p className="text-sm text-muted">
            Upload one M-Pesa statement and Wexlo shows what the business really makes, where money leaks, and what tax applies.
          </p>
        </div>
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
    </div>
  );
}
