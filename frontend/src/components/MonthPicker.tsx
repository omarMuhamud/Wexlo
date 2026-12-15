import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/**
 * Month calendar that works in every browser (Safari has no native month input).
 * value / onChange use "YYYY-MM". Months before `min` are disabled.
 */
export function MonthPicker({ value, onChange, min, label = "Pick a month" }: {
  value: string;
  onChange: (month: string) => void;
  min?: string;
  label?: string;
}) {
  const now = new Date();
  const [open, setOpen] = useState(false);
  const [year, setYear] = useState(value ? Number(value.slice(0, 4)) : now.getFullYear());
  const ref = useRef<HTMLDivElement>(null);
  const popRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);

  function toggle() {
    if (open) return setOpen(false);
    const r = ref.current!.getBoundingClientRect();
    const width = 256;
    setPos({ top: r.bottom + 8, left: Math.min(r.left, window.innerWidth - width - 12) });
    setOpen(true);
  }

  useEffect(() => {
    if (!open) return;
    const inside = (t: EventTarget | null) =>
      (ref.current?.contains(t as Node) ?? false) || (popRef.current?.contains(t as Node) ?? false);
    const onDoc = (e: MouseEvent) => !inside(e.target) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const close = () => setOpen(false);
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", close);
    window.addEventListener("scroll", close, true);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", close);
      window.removeEventListener("scroll", close, true);
    };
  }, [open]);

  const shown = value ? `${MONTHS[Number(value.slice(5, 7)) - 1]} ${value.slice(0, 4)}` : label;
  const minYear = min ? Number(min.slice(0, 4)) : -Infinity;

  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={toggle} aria-haspopup="dialog" aria-expanded={open}
        className={`flex w-full items-center justify-between gap-2 rounded-xl border border-white/10 bg-midnight/60 px-3 py-2.5 text-left text-sm focus:outline-none focus:ring-1 focus:ring-lime ${value ? "text-ink" : "text-muted/60"}`}>
        {shown} <CalendarDays className="h-4 w-4 text-muted" />
      </button>
      {open && pos && createPortal(
        <div ref={popRef} role="dialog" aria-label="Choose month" className="glass fixed z-[70] w-64 !p-3 animate-pop" style={{ top: pos.top, left: pos.left }}>
          <div className="mb-2 flex items-center justify-between">
            <button type="button" onClick={() => setYear((y) => y - 1)} disabled={year <= minYear} aria-label="Previous year"
              className="rounded-full p-1.5 text-muted hover:bg-white/10 hover:text-ink disabled:opacity-30"><ChevronLeft className="h-4 w-4" /></button>
            <span className="font-display font-semibold tabular-nums">{year}</span>
            <button type="button" onClick={() => setYear((y) => y + 1)} aria-label="Next year"
              className="rounded-full p-1.5 text-muted hover:bg-white/10 hover:text-ink"><ChevronRight className="h-4 w-4" /></button>
          </div>
          <div className="grid grid-cols-3 gap-1.5">
            {MONTHS.map((m, i) => {
              const key = `${year}-${String(i + 1).padStart(2, "0")}`;
              const disabled = !!min && key < min;
              const selected = key === value;
              return (
                <button key={m} type="button" disabled={disabled} aria-pressed={selected}
                  onClick={() => { onChange(key); setOpen(false); }}
                  className={`rounded-lg py-2 text-sm transition-colors ${selected ? "bg-lime font-semibold text-midnight" : "text-ink hover:bg-white/10"} disabled:text-muted/30 disabled:hover:bg-transparent`}>
                  {m}
                </button>
              );
            })}
          </div>
        </div>,
        document.body,
      )}
    </div>
  );
}
