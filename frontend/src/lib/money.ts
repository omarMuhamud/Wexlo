/**
 * Money helpers. Rule: all money math happens in integer cents.
 * The API sends dollars (2 decimals); convert once at the edge with toCents.
 */
export type Cents = number;

export function toCents(dollars: number): Cents {
  return Math.round(dollars * 100);
}

/**
 * The currency totals are shown in (KES by default; the API picks it per user,
 * see backend app/currency.py). Set at sign-in by the auth provider.
 */
let currency = "KES";
export function setCurrency(code: string) {
  currency = code;
}
export function getCurrency(): string {
  return currency;
}
/** "$" or "KES": for input prefixes. */
export function currencySymbol(): string {
  return currency === "USD" ? "$" : currency;
}

const digits = (whole: boolean) =>
  new Intl.NumberFormat("en-US", { minimumFractionDigits: whole ? 0 : 2, maximumFractionDigits: whole ? 0 : 2 });

/** Format integer cents for display. Division here is display-only. Shillings drop ".00". */
export function fmt(cents: Cents, opts: { whole?: boolean; sign?: boolean } = {}): string {
  const whole = opts.whole || (currency !== "USD" && Math.abs(cents) % 100 === 0);
  const n = digits(!!whole).format(Math.abs(cents) / 100);
  const s = currency === "USD" ? `$${n}` : `${currency} ${n}`;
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
