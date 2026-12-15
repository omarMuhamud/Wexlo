import { BarChart3, Command, LayoutDashboard, ListOrdered, LogOut, PiggyBank, Sparkles, Store, Target } from "lucide-react";
import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { CURRENCY_KEY } from "../lib/api";
import { useAuth } from "../lib/auth";
import { CommandPalette } from "./CommandPalette";

const NAV = [
  { to: "/", label: "Dashboard", short: "Home", icon: LayoutDashboard },
  { to: "/transactions", label: "Transactions", short: "Activity", icon: ListOrdered },
  { to: "/budgets", label: "Budgets", icon: PiggyBank },
  { to: "/reports", label: "Report", icon: BarChart3 },
  { to: "/goals", label: "Goals", icon: Target },
  { to: "/ask", label: "Ask", icon: Sparkles },
  { to: "/business", label: "Business", icon: Store },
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

function UserMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const initials = (user?.name ?? "?").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  useEffect(() => {
    if (!open) return;
    const close = () => setOpen(false);
    window.addEventListener("click", close);
    return () => window.removeEventListener("click", close);
  }, [open]);
  return (
    <div className="relative">
      <button onClick={(e) => { e.stopPropagation(); setOpen((o) => !o); }} aria-haspopup="menu" aria-expanded={open}
        className="flex h-9 w-9 items-center justify-center rounded-full border border-white/10 bg-panel text-xs font-bold hover:border-white/25">
        {initials}
      </button>
      {open && (
        <div role="menu" className="glass absolute right-0 top-11 w-56 !p-2 animate-pop" onClick={(e) => e.stopPropagation()}>
          <div className="px-3 py-2">
            <div className="truncate text-sm font-medium">{user?.name}</div>
            <div className="truncate text-xs text-muted">{user?.email}</div>
          </div>
          <button role="menuitem" onClick={logout}
            className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm text-muted hover:bg-white/[0.06] hover:text-ink">
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
      )}
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const { currencies } = useAuth();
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

      <div className="safe-top relative mx-auto max-w-6xl px-5 pb-28 pt-6 md:px-6 md:pb-16">
        <header className="sticky top-4 z-40 flex items-center justify-between gap-4">
          <div aria-hidden className="pointer-events-none absolute -inset-x-6 -bottom-8 -top-10 -z-10 bg-gradient-to-b from-midnight from-55% via-midnight/85 via-75% to-transparent" />
          <NavLink to="/" className="flex items-center gap-2.5" aria-label="Wexlo home">
            <div className="logo-mark flex h-9 w-9 items-center justify-center rounded-xl font-display text-base font-bold text-midnight">W</div>
            <span className="font-display text-lg font-bold tracking-tight">Wexlo</span>
          </NavLink>
          <NavPill />
          <div className="flex items-center gap-2">
            {currencies.available.length > 1 && (
              <div role="group" aria-label="Show amounts in" className="flex rounded-full border border-white/10 bg-white/[0.03] p-0.5 text-xs">
                {currencies.available.map((c) => (
                  <button key={c} aria-pressed={c === currencies.currency}
                    onClick={() => { localStorage.setItem(CURRENCY_KEY, c); window.location.reload(); }}
                    className={`rounded-full px-2.5 py-1 font-medium ${c === currencies.currency ? "bg-white/[0.1] text-ink" : "text-muted hover:text-ink"}`}>
                    {c}
                  </button>
                ))}
              </div>
            )}
            <button onClick={() => setPaletteOpen(true)}
              className="flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-sm text-muted backdrop-blur transition-colors hover:text-ink"
              aria-label="Open command palette">
              <Command className="h-3.5 w-3.5" /> <span className="hidden sm:inline">K</span>
            </button>
            <UserMenu />
          </div>
        </header>


        <main id="main" key={location.pathname} className="page-enter mt-8">
          {children}
        </main>
      </div>

      {/* Mobile tab bar: thumb-reachable, app-like when installed to the home screen */}
      <nav aria-label="Main mobile"
        className="safe-bottom fixed inset-x-0 bottom-0 z-40 border-t border-white/10 bg-midnight/80 px-2 pt-2 backdrop-blur-xl md:hidden">
        <div className="mx-auto flex max-w-md justify-between">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"}
              className={({ isActive }) => `flex flex-1 flex-col items-center gap-1 rounded-xl py-1.5 text-[10px] font-medium transition-colors ${isActive ? "text-lime" : "text-muted"}`}>
              <n.icon className="h-5 w-5" aria-hidden />
              {"short" in n ? n.short : n.label}
            </NavLink>
          ))}
        </div>
      </nav>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
