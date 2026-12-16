/**
 * Where the app runs. In a browser (or the desktop app, which opens the hosted site) the
 * API is on the same address and the session is an httpOnly cookie. In the Android/iPhone
 * apps (Capacitor) the pages are bundled on the phone, so the API is the hosted server
 * (VITE_API_URL at build time) and the session is a token kept on the phone.
 */
import { Capacitor } from "@capacitor/core";

export const isNative = (): boolean => Capacitor.isNativePlatform();

export const API_BASE = ((import.meta.env.VITE_API_URL as string | undefined) ?? "").replace(/\/+$/, "");

const TOKEN_KEY = "wexlo.session";

export const session = {
  get: (): string | null => (isNative() ? localStorage.getItem(TOKEN_KEY) : null),
  set: (token: string | undefined) => {
    if (isNative() && token) localStorage.setItem(TOKEN_KEY, token);
  },
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

/** Headers and credentials for a request to the API from this platform. */
export function apiInit(init?: RequestInit, json = true): RequestInit {
  const headers = new Headers(init?.headers);
  if (json && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const token = session.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return { ...init, headers, credentials: isNative() ? "omit" : "same-origin" };
}
