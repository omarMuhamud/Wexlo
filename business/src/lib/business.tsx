import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, type BizEntry, type Business } from "./api";

const KEY = "wexlo.business";

type BizState = {
  list: Business[] | null;
  biz: Business | null;
  error: string | null;
  select: (id: number) => void;
  reload: () => void;
  /** bumps whenever the books change (upload, sorting) so pages refetch */
  version: number;
  touched: () => void;
  toSort: number;
};

const Ctx = createContext<BizState | null>(null);

export function BusinessProvider({ children }: { children: ReactNode }) {
  const [list, setList] = useState<Business[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(() => Number(localStorage.getItem(KEY)) || null);
  const [version, setVersion] = useState(0);
  const [toSort, setToSort] = useState(0);

  const reload = useCallback(() => {
    api<Business[]>("/business").then(setList).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(reload, [reload]);

  const biz = list?.find((b) => b.id === selected) ?? list?.[0] ?? null;

  useEffect(() => {
    if (!biz || biz.role !== "owner") return;
    api<BizEntry[]>(`/business/${biz.id}/entries?needs_review=true&limit=500`)
      .then((e) => setToSort(e.length))
      .catch(() => setToSort(0));
  }, [biz, version]);

  const select = useCallback((id: number) => {
    localStorage.setItem(KEY, String(id));
    setSelected(id);
  }, []);
  const touched = useCallback(() => setVersion((v) => v + 1), []);

  return (
    <Ctx.Provider value={{ list, biz, error, select, reload, version, touched, toSort }}>{children}</Ctx.Provider>
  );
}

export function useBusiness(): BizState {
  const c = useContext(Ctx);
  if (!c) throw new Error("useBusiness outside BusinessProvider");
  return c;
}

export const kes = (amount: number) =>
  `${amount < 0 ? "-" : ""}KES ${Math.abs(amount).toLocaleString("en-KE", { maximumFractionDigits: 0 })}`;

/** Integer cents (KES) for display, whole shillings. */
export const kesCents = (cents: number) => kes(Math.round(cents) / 100);
