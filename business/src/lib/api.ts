/** Thin fetch wrapper for the shared Wexlo API (proxied at /api by Vite; the hosted server in the phone apps). */
import { API_BASE, apiInit } from "./platform";

export const UNAUTHORIZED_EVENT = "wexlo:unauthorized";

/** An error the API answered with: `message` is its readable detail, `status` the HTTP code. */
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    // browser: httpOnly session cookie; phone apps: bearer token (see platform.ts)
    res = await fetch(`${API_BASE}/api${path}`, apiInit(init));
  } catch {
    throw new ApiError(0, "API not reachable");
  }
  if (res.status === 401 && !path.startsWith("/auth/")) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  if (res.status === 204) return undefined as T;
  if (!res.ok) {
    const text = await res.text();
    // The Vite dev proxy answers an empty 5xx when the API on :8000 is not running.
    if (res.status >= 500 && !text) throw new ApiError(0, "API not reachable");
    let detail = text;
    try {
      const j = JSON.parse(text);
      if (typeof j.detail === "string") detail = j.detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail || res.statusText);
  }
  return res.json() as Promise<T>;
}

/** Multipart upload (statements). Returns the JSON body or throws the API's message. */
export async function upload<T>(path: string, form: FormData): Promise<T> {
  const res = await fetch(`${API_BASE}/api${path}`, apiInit({ method: "POST", body: form }, false));
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : `Upload failed (${res.status})`);
  return body as T;
}

export type Me = { id: number; name: string; email: string };

export type Business = { id: number; name: string; kra_pin: string | null; currency: string; role: string; sales_mode: SalesMode };
export type SalesMode = "close" | "quick" | "stock";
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
  insights: AuditInsight[]; note?: string; actions?: AuditActions;
};
export type AuditAction = { key: string; kind: "save" | "warn" | "edge"; title: string; text: string; monthly_cents: number; math: string[] };
export type AuditActions = { headline: string; monthly_saving_cents: number; items: AuditAction[] };

export type ForecastDay = { date: string; balance_cents: number; in_cents: number; out_cents: number };
export type Today = {
  has_data: boolean; message?: string; as_of?: string; cash_cents?: number; horizon_days?: number;
  forecast?: ForecastDay[]; bills?: { date: string; name: string; cents: number }[];
  low_cents?: number; low_date?: string; end_cents?: number;
  safe_to_take_cents?: number; restock_cents?: number; buffer_cents?: number;
  math?: { cash: string[]; forecast: string[]; safe: string[]; restock: string[] };
  note?: string;
};
export type Staff = {
  id: number; name: string; phone: string | null; pay: number; pay_period: "monthly" | "weekly" | "daily";
  pay_day: number | null; active: boolean; advances_owed: number; last_paid: string | null; login_phone: string | null;
};
export type PayRecord = {
  id: number; staff_id: number; date: string; kind: "salary" | "advance"; amount: number;
  advance_deducted: number; paid_out: number; method: string; note: string | null;
};
export type CashDay = {
  date: string; cash_sales_cents: number; cash_spent_cents: number; deposited_cents: number;
  counted_cents: number | null; expected_cents: number | null; gap_cents: number | null;
  level: "info" | "good" | "watch"; math: string[]; by?: string | null;
};
export type TillPerson = {
  user_id: number | null; name: string; days_closed: number; days_checked: number; short_days: number;
  short_cents: number; over_cents: number; sales_count: number; sales_cents: number; cash_sales_cents: number; note: string;
};
export type CashHistory = {
  days: CashDay[]; summary: string; short_days: number; checked_days: number; short_total_cents: number;
  by_person?: { people: TillPerson[]; summary: string; sales_days: number; note: string };
};

export type Debtor = {
  id: number; name: string; phone: string | null; owed_cents: number; oldest_unpaid: string | null;
  days_outstanding: number; buckets: Record<string, number>; last_paid: string | null; level: "watch" | "info";
  reminder: { en: string; sw: string; whatsapp_en: string | null; whatsapp_sw: string | null };
};
export type DebtorsBook = {
  customers: Debtor[]; total_cents: number; buckets: Record<string, number>; summary: string; math: string[];
};
export type Receipt = { id: number; date: string; memo: string | null; amount_cents: number };

export type PosItem = {
  id: number; name: string; unit: string; price_cents: number | null; cost_cents: number | null; margin_cents: number | null;
  pack_name: string | null; pack_size: number | null; pack_price_cents: number | null; track_stock: boolean;
  stock_milli: number | null; sold_per_day_milli: number; times_sold: number; days_left: number | null; low: boolean; ask_count: boolean;
};
export type PosSale = {
  id: number; by: string | null; method: "mpesa" | "cash" | "credit" | "bank"; total_cents: number; customer_id: number | null; time: string | null;
  lines: { name: string; qty_milli: number; unit_price_cents: number; total_cents: number }[];
};
export type PosDay = {
  date: string; count: number; total_cents: number; by_method_cents: Record<"mpesa" | "cash" | "credit" | "bank", number>; sales: PosSale[];
};

export type SupplierOwed = {
  id: number; name: string; phone: string | null; owed_cents: number; oldest_unpaid: string | null; days_outstanding: number; last_paid: string | null;
};
export type CreditorsBook = { suppliers: SupplierOwed[]; total_cents: number; summary: string };

export type BriefPoint = { kind: string; text: string; cents: number | null; link: string | null; to: string | null };
export type BriefPart = { title: string; points: BriefPoint[]; message: string };
export type Briefing = { date: string; evening: BriefPart; morning: BriefPart };

// ---------- Wexlo Shield ----------
export type ShieldKind = "sale" | "other_income" | "debt_repaid" | "own_transfer" | "family" | "chama" | "loan" | "refund" | "unsorted";
export type SenderType = "customer" | "family" | "chama" | "lender" | "own" | "supplier" | "other";
export type ShieldQuestion = {
  sender: string; name: string; count: number; total_cents: number; biggest_cents: number; first: string; last: string;
  examples: { date: string; amount_cents: number; details: string }[];
};
export type ShieldSummary = {
  has_data: boolean; message?: string; start: string; end: string; headline: string;
  money_in_cents: number; cash_sales_cents: number; sales_cents: number; confirmed_sales_cents: number; assumed_sales_cents: number;
  not_income_cents: number; unexplained_cents: number; explained_pct: number; small_senders: number; small_senders_cents: number;
  kinds: { kind: ShieldKind; label: string; income: boolean | null; count: number; total_cents: number }[];
  questions: ShieldQuestion[];
  turnover: { month: string; sales_cents: number; tot_cents: number; due: string; math: string }[];
  math: string[];
};
export type ShieldLine = {
  id: number; date: string; receipt: string; amount_cents: number; details: string; kind: ShieldKind; label: string;
  who: string | null; note: string | null; how: string;
};
export type ShieldReport = ShieldSummary & { business: string; kra_pin: string | null; lines: ShieldLine[]; note: string };
