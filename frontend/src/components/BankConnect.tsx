import { Landmark, Loader2, RefreshCw } from "lucide-react";
import { useState } from "react";
import { api, type PlaidItemStatus, type SyncResult } from "../lib/api";
import { DEMO_USER_ID, useApi } from "../lib/useApi";
import { Glass } from "./Glass";

type PlaidHandler = { open: () => void; destroy: () => void };
declare global {
  interface Window {
    Plaid?: {
      create: (cfg: {
        token: string;
        onSuccess: (publicToken: string, metadata: { institution?: { name?: string } | null }) => void;
        onExit: (err: unknown) => void;
      }) => PlaidHandler;
    };
  }
}

const LINK_SRC = "https://cdn.plaid.com/link/v2/stable/link-initialize.js";

function loadPlaidLink(): Promise<void> {
  if (window.Plaid) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = LINK_SRC;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error("Couldn't load Plaid Link"));
    document.head.appendChild(s);
  });
}

function ago(iso: string | null) {
  if (!iso) return "never";
  const mins = Math.round((Date.now() - new Date(`${iso}Z`).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const h = Math.round(mins / 60);
  return h < 24 ? `${h}h ago` : `${Math.round(h / 24)}d ago`;
}

/** Link a Plaid sandbox bank, or show linked banks with a sync button. */
export function BankConnect({ onSynced }: { onSynced?: () => void }) {
  const { data: items, reload } = useApi<PlaidItemStatus[]>(`/plaid/status?user_id=${DEMO_USER_ID}`);
  const [busy, setBusy] = useState<"link" | "sync" | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function done(r: SyncResult) {
    setNote(`Synced ${r.accounts} accounts · ${r.added} new transactions`);
    reload();
    onSynced?.();
  }

  async function link() {
    setBusy("link");
    setError(null);
    try {
      const { link_token } = await api<{ link_token: string }>("/plaid/link-token", {
        method: "POST",
        body: JSON.stringify({ user_id: DEMO_USER_ID }),
      });
      await loadPlaidLink();
      const handler = window.Plaid!.create({
        token: link_token,
        onSuccess: async (publicToken, metadata) => {
          setBusy("sync");
          try {
            done(await api<SyncResult>("/plaid/exchange", {
              method: "POST",
              body: JSON.stringify({ user_id: DEMO_USER_ID, public_token: publicToken, institution_name: metadata.institution?.name }),
            }));
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setBusy(null);
            handler.destroy();
          }
        },
        onExit: () => setBusy(null),
      });
      handler.open();
    } catch (e) {
      setError((e as Error).message);
      setBusy(null);
    }
  }

  async function sync() {
    setBusy("sync");
    setError(null);
    try {
      done(await api<SyncResult>("/plaid/sync", { method: "POST", body: JSON.stringify({ user_id: DEMO_USER_ID }) }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const linked = (items ?? []).length > 0;
  return (
    <Glass className="rise flex flex-wrap items-center justify-between gap-4 !py-4" style={{ ["--i" as string]: 1 }}>
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal/15 text-teal"><Landmark className="h-5 w-5" /></div>
        <div>
          {linked ? (
            <>
              <div className="text-sm font-semibold">{items!.map((i) => i.institution_name ?? "Bank").join(", ")} <span className="ml-1 rounded-full bg-white/[0.06] px-2 py-0.5 text-[11px] font-medium text-muted">sandbox</span></div>
              <div className="text-xs text-muted">{items![0].accounts} accounts · synced {ago(items![0].last_synced_at)}{note ? ` · ${note}` : ""}</div>
            </>
          ) : (
            <>
              <div className="text-sm font-semibold">Link a sandbox bank</div>
              <div className="text-xs text-muted">Test login <code className="text-ink">user_good</code> / <code className="text-ink">pass_good</code>. Fake money only.</div>
            </>
          )}
          {error && (
            <div role="alert" className="mt-1 text-xs text-coral">
              {error.includes("503") ? "Plaid keys missing: add PLAID_CLIENT_ID and PLAID_SECRET to backend/.env, then restart the API." : error}
            </div>
          )}
        </div>
      </div>
      {linked ? (
        <button onClick={sync} disabled={busy !== null}
          className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-4 py-2 text-sm font-medium transition-colors hover:bg-white/[0.08] disabled:opacity-60">
          <RefreshCw className={`h-4 w-4 ${busy === "sync" ? "animate-spin" : ""}`} /> {busy === "sync" ? "Syncing…" : "Sync now"}
        </button>
      ) : (
        <button onClick={link} disabled={busy !== null}
          className="inline-flex items-center gap-2 rounded-full bg-lime px-4 py-2 text-sm font-semibold text-midnight shadow-[0_0_24px_rgb(198_241_53/0.35)] transition-transform hover:scale-[1.03] disabled:opacity-60">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Landmark className="h-4 w-4" />} {busy === "sync" ? "Importing…" : "Connect bank"}
        </button>
      )}
    </Glass>
  );
}
