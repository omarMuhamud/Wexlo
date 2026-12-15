import { ArrowRight, CornerDownLeft, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

type Command = { id: string; label: string; hint: string; run: (q: string) => void };

/** ⌘K / Ctrl+K palette: jump anywhere, or search transactions by typing. */
export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const commands: Command[] = useMemo(
    () => [
      { id: "dash", label: "Go to Dashboard", hint: "Overview", run: () => navigate("/") },
      { id: "tx", label: "Go to Transactions", hint: "Every dollar in and out", run: () => navigate("/transactions") },
      { id: "budgets", label: "Go to Budgets", hint: "Monthly caps", run: () => navigate("/budgets") },
      { id: "report", label: "Go to Monthly report", hint: "Spending by category", run: () => navigate("/reports") },
      { id: "goals", label: "Go to Goals", hint: "What you're saving for", run: () => navigate("/goals") },
      { id: "ask", label: "Go to Ask Wexlo", hint: "Your AI accountant", run: () => navigate("/ask") },
    ],
    [navigate],
  );

  const results = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const matched = needle ? commands.filter((c) => c.label.toLowerCase().includes(needle)) : commands;
    const looksLikeQuestion = /\?$|^(how|what|can|am|is|did|do|should|where|why|when|which)\b/i.test(q.trim());
    const ask: Command[] = needle
      ? [{
          id: "ask-q",
          label: `Ask Wexlo: “${q.trim()}”`,
          hint: "Answered from your own numbers",
          run: (term) => navigate(`/ask?q=${encodeURIComponent(term.trim())}`),
        }]
      : [];
    const search: Command[] = needle
      ? [{
          id: "search",
          label: `Search transactions for “${q.trim()}”`,
          hint: "Merchant, category or note",
          run: (term) => navigate(`/transactions?q=${encodeURIComponent(term.trim())}`),
        }]
      : [];
    return looksLikeQuestion ? [...ask, ...matched, ...search] : [...matched, ...search, ...ask];
  }, [q, commands, navigate]);

  useEffect(() => {
    if (open) {
      setQ("");
      setActive(0);
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [open]);
  useEffect(() => setActive(0), [q]);

  if (!open) return null;

  function onKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(results.length - 1, a + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(0, a - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const cmd = results[active];
      if (cmd) {
        cmd.run(q);
        onClose();
      }
    } else if (e.key === "Escape") {
      onClose();
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-midnight/70 px-4 pt-[14vh] backdrop-blur-sm animate-fade"
      onMouseDown={onClose} role="presentation">
      <div role="dialog" aria-modal="true" aria-label="Command palette"
        className="glass w-full max-w-xl overflow-hidden p-0 animate-pop" onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-3 border-b border-white/10 px-5 py-4">
          <Search className="h-5 w-5 text-muted" aria-hidden />
          <input ref={inputRef} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={onKey}
            placeholder="Jump to, search, or ask a question…" aria-label="Command"
            className="w-full bg-transparent text-base text-ink placeholder:text-muted focus:outline-none" />
          <kbd className="kbd">esc</kbd>
        </div>
        <ul className="max-h-80 overflow-y-auto p-2" role="listbox">
          {results.map((c, i) => (
            <li key={c.id} role="option" aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onClick={() => { c.run(q); onClose(); }}
              className={`flex cursor-pointer items-center justify-between rounded-xl px-4 py-3 transition-colors ${i === active ? "bg-white/[0.07]" : ""}`}>
              <div>
                <div className="text-sm font-medium text-ink">{c.label}</div>
                <div className="text-xs text-muted">{c.hint}</div>
              </div>
              {i === active ? <CornerDownLeft className="h-4 w-4 text-lime" /> : <ArrowRight className="h-4 w-4 text-muted/50" />}
            </li>
          ))}
          {results.length === 0 && <li className="px-4 py-6 text-center text-sm text-muted">Nothing matches.</li>}
        </ul>
      </div>
    </div>
  );
}
