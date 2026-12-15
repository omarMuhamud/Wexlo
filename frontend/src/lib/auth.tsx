import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, type CurrencyInfo, type Me, UNAUTHORIZED_EVENT } from "./api";
import { setCurrency } from "./money";

type AuthState = {
  user: Me | null;
  ready: boolean;
  currencies: CurrencyInfo;
  refreshCurrency: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  signup: (name: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  const [currencies, setCurrencies] = useState<CurrencyInfo>({ currency: "KES", available: [] });

  const refreshCurrency = useCallback(async () => {
    const c = await api<CurrencyInfo>("/accounts/currency").catch(() => null);
    if (c) {
      setCurrency(c.currency);
      setCurrencies(c);
    }
  }, []);

  useEffect(() => {
    api<Me>("/auth/me")
      .then(async (u) => {
        await refreshCurrency(); // before the first screen renders, so amounts show in the right currency
        setUser(u);
      })
      .catch(() => setUser(null))
      .finally(() => setReady(true));
    const onUnauthorized = () => setUser(null);
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api<{ user: Me }>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
    await refreshCurrency();
    setUser(r.user);
  }, [refreshCurrency]);
  const signup = useCallback(async (name: string, email: string, password: string) => {
    const r = await api<{ user: Me }>("/auth/signup", { method: "POST", body: JSON.stringify({ name, email, password }) });
    await refreshCurrency();
    setUser(r.user);
  }, [refreshCurrency]);
  const logout = useCallback(async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => undefined);
    setUser(null);
  }, []);

  return <AuthContext.Provider value={{ user, ready, currencies, refreshCurrency, login, signup, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
