"""Check that Wexlo reads YOUR M-Pesa statement correctly, entirely on your
own computer. Nothing is uploaded or saved, and no names are printed.

Run from backend/:
  python -m scripts.mpesa_check ~/Downloads/statement.pdf
It asks for the statement code (the one Safaricom sent by SMS) without showing it.
"""

import getpass
import re
import sys
from collections import defaultdict
from pathlib import Path

from app.imports.mpesa import StatementError, parse_statement


def ksh(cents: int) -> str:
    return f"KES {cents / 100:,.2f}"


def main(path: str) -> None:
    data = Path(path).expanduser().read_bytes()
    password = None
    if data[:5] == b"%PDF-":
        password = getpass.getpass("Statement code (hidden, press Enter if none): ") or None
    try:
        s = parse_statement(data, path, password)
    except StatementError as e:
        sys.exit(f"Couldn't read it: {e}")
    by_kind = defaultdict(lambda: [0, 0])
    for t in s.transactions:
        by_kind[t.kind][0] += 1
        by_kind[t.kind][1] += t.amount_cents
    money_in = sum(t.amount_cents for t in s.transactions if t.amount_cents > 0)
    money_out = -sum(t.amount_cents for t in s.transactions if t.amount_cents < 0)
    print(f"\nFormat: {s.format}   Period: {s.first:%d %b %Y} to {s.last:%d %b %Y}")
    print(f"Transactions read: {len(s.transactions)}   Left out (failed/reversed/unreadable): {s.skipped}")
    print(f"Money in: {ksh(money_in)}   Money out: {ksh(money_out)}")
    print(f"Balance check: {'all rows reconcile' if s.balance_breaks == 0 else str(s.balance_breaks) + ' rows do NOT reconcile'}")
    print("\nBy type:")
    for kind, (n, total) in sorted(by_kind.items(), key=lambda kv: kv[1][1]):
        print(f"  {kind:<18} {n:>5} rows   {ksh(total)}")
    other = [t for t in s.transactions if t.kind == "other"]
    if other:
        print(f"\n{len(other)} rows not recognised. Their wording (names removed) helps improve Wexlo:")
        for t in other[:10]:
            print("  -", re.sub(r"\b(to|from|at)\b.*", r"\1 …", t.details, flags=re.I))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
