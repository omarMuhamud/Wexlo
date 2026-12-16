/** Sales saved on the phone when the network drops, sent when it comes back.
 * Each sale carries a client_ref, so a sale sent twice is still rung up once. */
import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "./api";

const KEY = "wexlo.pos.queue";
type Queued = { bizId: number; body: Record<string, unknown> & { client_ref: string } };

const read = (): Queued[] => JSON.parse(localStorage.getItem(KEY) || "[]");
const write = (q: Queued[]) => localStorage.setItem(KEY, JSON.stringify(q));
const EVENT = "wexlo:queue";

function newRef(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`; // http on a LAN has no randomUUID
}

const offline = (e: unknown) => e instanceof TypeError || (e instanceof ApiError && e.status === 0);

/** Ring up a sale; if the network is down, keep it on the phone. Returns "sent" or "saved". */
export async function sendSale(bizId: number, body: Record<string, unknown>): Promise<"sent" | "saved"> {
  const withRef = { ...body, client_ref: newRef() };
  try {
    await api(`/business/${bizId}/sales`, { method: "POST", body: JSON.stringify(withRef) });
    return "sent";
  } catch (e) {
    if (!offline(e)) throw e;
    write([...read(), { bizId, body: withRef }]);
    window.dispatchEvent(new Event(EVENT));
    return "saved";
  }
}

/** Send what is waiting. Stops at the first network failure; drops sales the server refuses. */
export async function flush(): Promise<{ sent: number; refused: string[] }> {
  let sent = 0;
  const refused: string[] = [];
  for (const q of read()) {
    try {
      await api(`/business/${q.bizId}/sales`, { method: "POST", body: JSON.stringify(q.body) });
      sent++;
    } catch (e) {
      if (offline(e)) break;
      refused.push((e as Error).message);
    }
    write(read().filter((x) => x.body.client_ref !== q.body.client_ref));
  }
  window.dispatchEvent(new Event(EVENT));
  return { sent, refused };
}

/** How many sales are waiting, and a sync that runs when the phone comes back online. */
export function usePendingSales(onSynced: () => void) {
  const [pending, setPending] = useState(() => read().length);
  const sync = useCallback(async () => {
    if (read().length === 0) return;
    const r = await flush();
    if (r.sent || r.refused.length) onSynced();
    if (r.refused.length) window.alert(`Some saved sales couldn't be sent: ${r.refused.join("; ")}`);
  }, [onSynced]);
  useEffect(() => {
    const count = () => setPending(read().length);
    window.addEventListener(EVENT, count);
    window.addEventListener("online", sync);
    const t = window.setInterval(sync, 30_000);
    void sync();
    return () => {
      window.removeEventListener(EVENT, count);
      window.removeEventListener("online", sync);
      window.clearInterval(t);
    };
  }, [sync]);
  return pending;
}
