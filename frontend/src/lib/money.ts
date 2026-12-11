/**
 * Money helpers. Rule: all money math happens in integer cents.
 * The API sends dollars (2 decimals); convert once at the edge with toCents.
 */
export type Cents = number;

export function toCents(dollars: number): Cents {
  return Math.round(dollars * 100);
}

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const usdWhole = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

/** Format integer cents for display. Division here is display-only. */
export function fmt(cents: Cents, opts: { whole?: boolean; sign?: boolean } = {}): string {
  const f = opts.whole ? usdWhole : usd;
  const s = f.format(Math.abs(cents) / 100);
  if (cents < 0) return `−${s}`;
  if (opts.sign && cents > 0) return `+${s}`;
  return s;
}

/** Integer percentage (0–100+) of part over whole, rounded half up. */
export function pct(part: Cents, whole: Cents): number {
  if (whole <= 0) return 0;
  return Math.floor((part * 100 + Math.floor(whole / 2)) / whole);
}

/** Months needed to cover remaining at monthly, rounded up. */
export function monthsToGo(remaining: Cents, monthly: Cents): number {
  if (monthly <= 0) return Infinity;
  return Math.ceil(remaining / monthly);
}

export function currentMonth(d = new Date()): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export function monthLabel(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("en-US", { month: "long", year: "numeric" });
}

export function shiftMonth(month: string, delta: number): string {
  const [y, m] = month.split("-").map(Number);
  return currentMonth(new Date(y, m - 1 + delta, 1));
}
