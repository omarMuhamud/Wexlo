import { ArrowUp, Calculator, ChevronDown, ShieldCheck, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { MathList } from "../components/MathList";
import { ErrorNote, PageHeader } from "../components/PageHeader";
import { api, type AssistantStatus, type ChatMessage } from "../lib/api";
import { getCurrency } from "../lib/money";
import { useApi } from "../lib/useApi";

const amt = (usd: number, kes: number) => (getCurrency() === "USD" ? `$${usd}` : `KES ${kes.toLocaleString("en-US")}`);
const suggestions = () => [
  "How did I do last month?",
  `Can I afford a ${amt(900, 25000)} phone?`,
  "Am I on track for my goals?",
  "How much did I spend on dining this month?",
  "What were my biggest expenses this month?",
  `What if I invest ${amt(200, 5000)} a month for 10 years?`,
];

function sourceNote(m: ChatMessage): string {
  if (m.source === "model") return `Worded by ${m.model}; every number checked against your data`;
  if (m.source === "rules_after_check") return "Computed answer shown; the model's wording didn't pass the number check";
  return "Computed from your data";
}

function AssistantBubble({ m }: { m: ChatMessage }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="max-w-[46rem] animate-fade">
      <div className="mb-1.5 flex items-center gap-2 text-xs font-medium text-lime">
        <Sparkles className="h-3.5 w-3.5" aria-hidden /> Wexlo
      </div>
      <div className="glass !rounded-2xl !p-4 text-[15px] leading-relaxed text-ink">
        <p>{m.content}</p>
        {m.math.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
              className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-xs font-medium text-ink transition-colors hover:bg-white/[0.08]">
              <Calculator className="h-3.5 w-3.5 text-lime" aria-hidden /> Show the math
              <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
            </button>
            <span className="inline-flex items-center gap-1.5 text-[11px] text-muted">
              <ShieldCheck className="h-3.5 w-3.5 text-teal" aria-hidden /> {sourceNote(m)}
            </span>
          </div>
        )}
        {open && <div className="mt-3 animate-fade"><MathList steps={m.math} /></div>}
      </div>
    </div>
  );
}

function UserBubble({ m }: { m: ChatMessage }) {
  return (
    <div className="flex justify-end animate-fade">
      <div className="max-w-[36rem] rounded-2xl rounded-br-md bg-lime px-4 py-2.5 text-[15px] font-medium text-midnight">{m.content}</div>
    </div>
  );
}

function Thinking() {
  return (
    <div className="flex items-center gap-2 text-sm text-muted" role="status" aria-label="Wexlo is working it out">
      <Sparkles className="h-4 w-4 animate-pulse text-lime" aria-hidden />
      <span className="flex gap-1">
        {[0, 1, 2].map((i) => (
          <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-lime/70" style={{ animationDelay: `${i * 120}ms` }} />
        ))}
      </span>
      Running your numbers…
    </div>
  );
}

export default function Ask() {
  const history = useApi<ChatMessage[]>("/assistant/messages");
  const status = useApi<AssistantStatus>("/assistant/status");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const sentFromUrl = useRef(false);

  useEffect(() => {
    if (history.data) setMessages(history.data);
  }, [history.data]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, busy]);

  async function send(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    setError(null);
    setQ("");
    const temp: ChatMessage = { id: -Date.now(), role: "user", content: question, created_at: null, tool: null,
      source: null, model: null, math: [], disclaimer: null };
    setMessages((ms) => [...ms, temp]);
    setBusy(true);
    try {
      const reply = await api<ChatMessage>("/assistant/ask", { method: "POST", body: JSON.stringify({ question }) });
      setMessages((ms) => [...ms, reply]);
    } catch {
      setMessages((ms) => ms.filter((m) => m.id !== temp.id));
      setQ(question);
      setError("I couldn't get an answer. Check that the backend is running, then try again.");
    } finally {
      setBusy(false);
      inputRef.current?.focus();
    }
  }

  // ⌘K "Ask Wexlo: …" lands here with ?q=
  useEffect(() => {
    const fromUrl = params.get("q");
    if (fromUrl && !sentFromUrl.current && !history.loading) {
      sentFromUrl.current = true;
      setParams({}, { replace: true });
      send(fromUrl);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params, history.loading]);

  async function clear() {
    await api("/assistant/messages", { method: "DELETE" });
    setMessages([]);
  }

  const empty = !history.loading && messages.length === 0 && !busy;
  const disclaimer = status.data?.disclaimer;

  return (
    <div className="flex min-h-[calc(100dvh-11rem)] flex-col pb-28 md:pb-6">
      <PageHeader eyebrow="Your accountant" title="Ask about your money">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs text-muted">
          <span className={`h-1.5 w-1.5 rounded-full ${status.data?.mode === "model" ? "bg-lime" : "bg-teal"}`} aria-hidden />
          {status.data ? (status.data.mode === "model" ? `AI model: ${status.data.model}` : "Built-in answers (no AI model running)") : "Checking…"}
        </span>
        {messages.length > 0 && (
          <button onClick={clear} className="inline-flex items-center gap-1.5 rounded-full border border-white/10 px-3 py-1.5 text-xs text-muted transition-colors hover:bg-white/[0.06] hover:text-ink">
            <Trash2 className="h-3.5 w-3.5" aria-hidden /> Clear chat
          </button>
        )}
      </PageHeader>

      {history.error && <ErrorNote message={history.error} onRetry={history.reload} />}

      <div className="flex-1 space-y-5" aria-live="polite">
        {empty && (
          <div className="glass !p-6 animate-fade">
            <p className="font-display text-xl font-semibold">I answer from your own transactions, budgets and goals.</p>
            <p className="mt-1 text-sm text-muted">Every number is computed by Wexlo, never guessed, and you can open the math on any answer.</p>
            <div className="mt-5 flex flex-wrap gap-2">
              {suggestions().map((s) => (
                <button key={s} onClick={() => send(s)}
                  className="rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-2 text-sm text-ink transition-colors hover:border-lime/40 hover:bg-lime/10">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m) => (m.role === "user" ? <UserBubble key={m.id} m={m} /> : <AssistantBubble key={m.id} m={m} />))}
        {busy && <Thinking />}
        <div ref={endRef} />
      </div>

      <form onSubmit={(e) => { e.preventDefault(); send(q); }}
        className="sticky bottom-[calc(4.6rem+env(safe-area-inset-bottom))] z-30 -mx-2 mt-6 bg-gradient-to-t from-midnight via-midnight/95 to-transparent px-2 pb-2 pt-8 md:bottom-0">
        {error && <p role="alert" className="mb-2 text-sm text-coral">{error}</p>}
        <div className="glass flex items-end gap-2 !rounded-2xl !bg-[#111a2b] !p-2 shadow-2xl shadow-black/40">
          <label htmlFor="ask-input" className="sr-only">Ask a question</label>
          <textarea id="ask-input" ref={inputRef} rows={1} value={q} maxLength={500} autoFocus
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(q); } }}
            placeholder="Ask anything about your money…"
            className="max-h-32 min-h-[2.75rem] flex-1 resize-none bg-transparent px-3 py-2.5 text-[15px] text-ink placeholder:text-muted focus:outline-none" />
          <button type="submit" disabled={!q.trim() || busy} aria-label="Send"
            className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-lime text-midnight transition-opacity disabled:opacity-40">
            <ArrowUp className="h-5 w-5" aria-hidden />
          </button>
        </div>
        {disclaimer && <p className="mt-2 text-center text-[11px] text-muted">{disclaimer}</p>}
      </form>
    </div>
  );
}
