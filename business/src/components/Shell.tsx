import { Banknote, BookUser, ShoppingBasket, FileUp, LayoutGrid, ListChecks, LogOut, ShieldCheck, Sun, Users } from "lucide-react";
import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { useBusiness } from "../lib/business";

function useNav() {
  const { toSort, biz } = useBusiness();
  if (biz?.role === "staff") {
    return [
      { to: "/", label: "Sell", icon: ShoppingBasket },
      { to: "/cash", label: "Cash-up", short: "Cash", icon: Banknote },
    ];
  }
  return [
    { to: "/", label: "Today", icon: Sun },
    { to: "/shield", label: "Shield", icon: ShieldCheck },
    { to: "/sell", label: "Sell", icon: ShoppingBasket },
    { to: "/cash", label: "Cash-up", short: "Cash", icon: Banknote },
    { to: "/debtors", label: "Owed", icon: BookUser },
    { to: "/audit", label: "Audit", icon: LayoutGrid },
    { to: "/sort", label: toSort ? `To sort (${toSort})` : "To sort", short: "To sort", icon: ListChecks },
    { to: "/staff", label: "Staff", icon: Users },
    { to: "/upload", label: "Upload", icon: FileUp, desktopOnly: true },
  ];
}

function NavPill() {
  const nav = useNav();
  const { pathname } = useLocation();
  const navRef = useRef<HTMLElement>(null);
  const [pill, setPill] = useState<{ left: number; width: number } | null>(null);
  const labels = nav.map((n) => n.label).join();

  useLayoutEffect(() => {
    const el = navRef.current?.querySelector<HTMLElement>("a.active");
    setPill(el ? { left: el.offsetLeft, width: el.offsetWidth } : null);
  }, [pathname, labels]);

  return (
    <nav ref={navRef} aria-label="Main" className="relative hidden items-center rounded-full border border-white/10 bg-white/[0.03] p-1 backdrop-blur md:flex">
      {pill && (
        <span aria-hidden className="nav-pill absolute top-1 bottom-1 rounded-full bg-white/[0.09] shadow-[inset_0_1px_0_rgb(255_255_255/0.08)]"
          style={{ left: pill.left, width: pill.width }} />
      )}
      {nav.map((n) => (
        <NavLink key={n.to} to={n.to} end={n.to === "/"}
          className={({ isActive }) => `relative z-10 rounded-full px-4 py-1.5 text-sm transition-colors ${isActive ? "text-ink" : "text-muted hover:text-ink"}`}>
          {n.label}
        </NavLink>
      ))}
    </nav>
  );
}

function BusinessPicker() {
  const { list, biz, select } = useBusiness();
  if (!list || list.length < 2 || !biz) return null;
  return (
    <select aria-label="Business" value={biz.id} onChange={(e) => select(Number(e.target.value))}
      className="max-w-40 truncate rounded-full border border-white/10 bg-midnight px-3 py-1.5 text-sm">
      {list.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
    </select>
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
        <div role="menu" className="glass absolute right-0 top-11 z-50 w-56 !p-2 animate-pop" onClick={(e) => e.stopPropagation()}>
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
  const location = useLocation();
  const nav = useNav();
  return (
    <div className="min-h-screen bg-midnight font-body text-ink">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-lime focus:px-3 focus:py-2 focus:text-midnight">
        Skip to content
      </a>
      <div aria-hidden className="aurora no-print">
        <div className="aurora-blob aurora-a" />
        <div className="aurora-blob aurora-b" />
        <div className="aurora-blob aurora-c" />
        <div className="grid-fade" />
        <div className="grain" />
      </div>
      <div className="safe-top relative mx-auto max-w-6xl px-5 pb-28 pt-6 md:px-6 md:pb-16">
        <header className="no-print sticky top-4 z-40 flex items-center justify-between gap-4">
          <div aria-hidden className="pointer-events-none absolute -inset-x-6 -bottom-8 -top-10 -z-10 bg-gradient-to-b from-midnight from-55% via-midnight/85 via-75% to-transparent" />
          <NavLink to="/" className="flex items-center gap-2.5" aria-label="Wexlo Business home">
            <div className="logo-mark flex h-9 w-9 items-center justify-center rounded-xl font-display text-base font-bold text-midnight">W</div>
            <span className="font-display text-lg font-bold tracking-tight">Wexlo <span className="text-lime">Business</span></span>
          </NavLink>
          <NavPill />
          <div className="flex items-center gap-2">
            <BusinessPicker />
            <UserMenu />
          </div>
        </header>
        <main id="main" key={location.pathname} className="page-enter mt-8">
          {children}
        </main>
      </div>

      <nav aria-label="Main mobile"
        className="no-print safe-bottom fixed inset-x-0 bottom-0 z-40 border-t border-white/10 bg-midnight/80 px-2 pt-2 backdrop-blur-xl md:hidden">
        <div className="mx-auto flex max-w-md justify-between">
          {nav.filter((n) => !("desktopOnly" in n)).map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"}
              className={({ isActive }) => `flex flex-1 flex-col items-center gap-1 rounded-xl py-1.5 text-[11px] font-medium transition-colors ${isActive ? "text-lime" : "text-muted"}`}>
              <n.icon className="h-5 w-5" aria-hidden />
              {n.short ?? n.label}
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  );
}
