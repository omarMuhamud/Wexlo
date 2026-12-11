import { Command } from "lucide-react";
import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { CommandPalette } from "./CommandPalette";

const NAV = [
  { to: "/", label: "Dashboard" },
  { to: "/transactions", label: "Transactions" },
  { to: "/budgets", label: "Budgets" },
  { to: "/reports", label: "Report" },
  { to: "/goals", label: "Goals" },
];

function NavPill() {
  const { pathname } = useLocation();
  const navRef = useRef<HTMLElement>(null);
  const [pill, setPill] = useState<{ left: number; width: number } | null>(null);

  useLayoutEffect(() => {
    const el = navRef.current?.querySelector<HTMLElement>("a.active");
    if (!el) return setPill(null);
    setPill({ left: el.offsetLeft, width: el.offsetWidth });
  }, [pathname]);

  return (
    <nav ref={navRef} aria-label="Main" className="relative hidden items-center rounded-full border border-white/10 bg-white/[0.03] p-1 backdrop-blur md:flex">
      {pill && (
        <span aria-hidden className="nav-pill absolute top-1 bottom-1 rounded-full bg-white/[0.09] shadow-[inset_0_1px_0_rgb(255_255_255/0.08)]"
          style={{ left: pill.left, width: pill.width }} />
      )}
      {NAV.map((n) => (
        <NavLink key={n.to} to={n.to} end={n.to === "/"}
          className={({ isActive }) => `relative z-10 rounded-full px-4 py-1.5 text-sm transition-colors ${isActive ? "text-ink" : "text-muted hover:text-ink"}`}>
          {n.label}
        </NavLink>
      ))}
    </nav>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="min-h-screen bg-midnight font-body text-ink">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-lime focus:px-3 focus:py-2 focus:text-midnight">
        Skip to content
      </a>
      <div aria-hidden className="aurora">
        <div className="aurora-blob aurora-a" />
        <div className="aurora-blob aurora-b" />
        <div className="aurora-blob aurora-c" />
        <div className="grid-fade" />
        <div className="grain" />
      </div>

      <div className="relative mx-auto max-w-6xl px-5 pb-16 pt-6 md:px-6">
        <header className="sticky top-4 z-40 flex items-center justify-between gap-4">
          <NavLink to="/" className="flex items-center gap-2.5" aria-label="Wexlo home">
            <div className="logo-mark flex h-9 w-9 items-center justify-center rounded-xl font-display text-base font-bold text-midnight">W</div>
            <span className="font-display text-lg font-bold tracking-tight">Wexlo</span>
          </NavLink>
          <NavPill />
          <div className="flex items-center gap-2">
            <button onClick={() => setPaletteOpen(true)}
              className="flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-sm text-muted backdrop-blur transition-colors hover:text-ink"
              aria-label="Open command palette">
              <Command className="h-3.5 w-3.5" /> <span className="hidden sm:inline">K</span>
            </button>
            <div className="flex h-9 w-9 items-center justify-center rounded-full border border-white/10 bg-panel text-xs font-bold">OM</div>
          </div>
        </header>

        {/* Mobile nav */}
        <nav aria-label="Main mobile" className="mt-4 flex gap-1 overflow-x-auto md:hidden">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"}
              className={({ isActive }) => `shrink-0 rounded-full px-3 py-1.5 text-sm ${isActive ? "bg-white/10 text-ink" : "text-muted"}`}>
              {n.label}
            </NavLink>
          ))}
        </nav>

        <main id="main" key={location.pathname} className="page-enter mt-8">
          {children}
        </main>
      </div>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
