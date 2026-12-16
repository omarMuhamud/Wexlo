import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, type Me, UNAUTHORIZED_EVENT } from "./api";

type AuthState = {
  user: Me | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  staffLogin: (phone: string, pin: string) => Promise<void>;
  signup: (name: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    api<Me>("/auth/me")
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setReady(true));
    const onUnauthorized = () => setUser(null);
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api<{ user: Me }>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
    setUser(r.user);
  }, []);
  const staffLogin = useCallback(async (phone: string, pin: string) => {
    const r = await api<{ user: Me }>("/auth/staff-login", { method: "POST", body: JSON.stringify({ phone, pin }) });
    setUser(r.user);
  }, []);
  const signup = useCallback(async (name: string, email: string, password: string) => {
    const r = await api<{ user: Me }>("/auth/signup", { method: "POST", body: JSON.stringify({ name, email, password }) });
    setUser(r.user);
  }, []);
  const logout = useCallback(async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => undefined);
    setUser(null);
  }, []);

  return <AuthContext.Provider value={{ user, ready, login, staffLogin, signup, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
