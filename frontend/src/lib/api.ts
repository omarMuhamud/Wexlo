/** Thin fetch wrapper for the FastAPI backend (proxied at /api by Vite). */
/** Fired when the session is missing or expired, so the app can show sign-in. */
export const UNAUTHORIZED_EVENT = "wexlo:unauthorized";

export const CURRENCY_KEY = "wexlo.currency";

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const chosen = localStorage.getItem(CURRENCY_KEY); // which currency's totals to show, if the user has several
  const res = await fetch(`/api${path}`, {
    credentials: "same-origin", // session lives in an httpOnly cookie
    headers: { "Content-Type": "application/json", ...(chosen ? { "X-Wexlo-Currency": chosen } : {}) },
    ...init,
  });
  if (res.status === 401 && !path.startsWith("/auth/")) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  if (res.status === 204) return undefined as T;
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${text || res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export type Transaction = {
  id: number;
  account_id: number;
  account_name: string | null;
  amount: number;
  category: string | null;
  merchant: string | null;
  date: string;
  description: string | null;
};

export type BudgetStatus = {
  id: number;
  user_id: number;
  category: string;
  month: string;
  limit_amount: number;
  spent_amount: number;
};

export type CategoryTotal = { category: string; spent_amount: number; previous_amount: number };

export type MonthlyReport = {
  month: string;
  income_amount: number;
  spent_amount: number;
  previous_spent_amount: number;
  categories: CategoryTotal[];
  transaction_count: number;
};

export type Account = { id: number; name: string; type: string; balance: number; linked: boolean; currency: string };
export type CurrencyInfo = { currency: string; available: string[] };
export type PersonalImport = { imported_count: number; duplicate_count: number; skipped_count: number; period_start: string | null; period_end: string | null };
export type PlaidItemStatus = { id: number; institution_name: string | null; last_synced_at: string | null; accounts: number };
export type SyncResult = { items: number; accounts: number; added: number; modified: number; removed: number };

export type Me = { id: number; name: string; email: string };

export type Step = { label: string; amount: number | null; value: string | null };
export type GoalStatus = "on_track" | "at_risk" | "done" | "overdue";
export type GoalPlan = {
  id: number;
  name: string;
  target_amount: number;
  saved_amount: number;
  target_date: string;
  remaining_amount: number;
  months_left: number;
  required_monthly: number;
  allocated_monthly: number;
  status: GoalStatus;
  pace_amount: number;
  projected_date: string | null;
  math: Step[];
};
export type Plan = {
  capacity_monthly: number | null;
  capacity_months: number;
  total_required_monthly: number;
  shortfall_monthly: number;
  goals: GoalPlan[];
  math: Step[];
};
export type WhatIf = {
  monthly: number;
  months: number | null;
  finish: string | null;
  on_time: boolean | null;
  projection: [string, number][];
  category_avg_monthly: number | null;
  math: Step[];
};
export type Contribution = { id: number; amount: number; date: string; note: string | null };

export type ChatMessage = {
  id: number;
  role: "user" | "assistant";
  content: string;
  created_at: string | null;
  tool: string | null;
  source: "model" | "rules" | "rules_after_check" | null;
  model: string | null;
  math: Step[];
  disclaimer: string | null;
};

export type AssistantStatus = { mode: "model" | "rules"; model: string | null; disclaimer: string };

// ---------- Wexlo Business ----------
export type Business = { id: number; name: string; kra_pin: string | null; currency: string; role: string };
export type BizAccount = { code: string; name: string; type: string; balance: number };
export type BizEntry = {
  id: number; date: string; memo: string | null; source: string; amount: number;
  account_code: string; account_name: string; needs_review: boolean;
};
export type BizImport = {
  id: number; format: string; period_start: string | null; period_end: string | null;
  row_count: number; imported_count: number; duplicate_count: number; skipped_count: number; created_at: string | null;
};
export type AuditInsight = { key: string; title: string; text: string; level: "info" | "good" | "watch"; math: string[]; data: Record<string, unknown> };
export type Audit = {
  business: string; has_data: boolean; message?: string; start?: string; end?: string; days?: number;
  insights: AuditInsight[]; note?: string;
};
