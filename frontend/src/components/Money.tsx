import { type Cents, fmt } from "../lib/money";
import { useCountUp } from "../lib/motion";

/** A money figure that counts up on first render. */
export function CountUpMoney({ cents, whole, className }: { cents: Cents; whole?: boolean; className?: string }) {
  const v = useCountUp(cents);
  return (
    <span className={className} aria-label={fmt(cents, { whole })}>
      <span aria-hidden>{fmt(v, { whole })}</span>
    </span>
  );
}
