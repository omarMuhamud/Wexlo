import type { ReactNode } from "react";

export function PageHeader({ eyebrow, title, children }: { eyebrow: string; title: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <div className="text-xs font-medium uppercase tracking-[0.16em] text-lime">{eyebrow}</div>
        <h1 className="mt-1 font-display text-3xl font-bold tracking-tight md:text-4xl">{title}</h1>
      </div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}

export function ErrorNote({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="glass flex flex-wrap items-center justify-between gap-3 border-coral/30 text-sm">
      <span><span className="font-semibold text-coral">Couldn't load this.</span> <span className="text-muted">{import.meta.env.DEV ? `Is the API running on :8000? (${message})` : message === "API not reachable" ? "Check your internet connection." : message}</span></span>
      {onRetry && <button onClick={onRetry} className="rounded-full bg-white/10 px-3 py-1.5 text-ink hover:bg-white/15">Try again</button>}
    </div>
  );
}
