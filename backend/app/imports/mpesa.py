"""Read Safaricom M-Pesa statements into transactions (integer cents, KES).

Shared by the personal app and the business app. Pure: bytes in, rows out;
nothing is stored here, and the uploaded file is never written to disk.

Accepts:
- the full statement PDF people get from *334# / the M-PESA app (usually
  password-protected with a code Safaricom texts them),
- the CSV or Excel export from the M-PESA business (org) portal.

Amount signs come from the Paid In / Withdrawn columns when the layout keeps
them apart, and otherwise from the running balance, which never lies.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

MAX_BYTES = 10 * 1024 * 1024  # a 2-year statement is well under this

RECEIPT = re.compile(r"^[A-Z0-9]{10}$")
ROW_START = re.compile(r"^([A-Z0-9]{10})\s+(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+(.*)$")
MONEY = re.compile(r"^-?[\d,]+\.\d{2}$")
STATUSES = ("COMPLETED", "FAILED", "CANCELLED", "REVERSED", "PENDING", "EXPIRED", "DECLINED")
TIME_FORMATS = ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M")


class StatementError(ValueError):
    """Message is safe to show the user."""


@dataclass
class MpesaTxn:
    receipt: str
    completed_at: datetime
    details: str
    status: str
    amount_cents: int  # + money in, - money out
    balance_cents: int | None
    kind: str = "other"
    counterparty: str | None = None
    is_charge: bool = False
    source_ref: str = field(default="")  # unique per real transaction, for de-duplicating re-uploads


@dataclass
class Statement:
    format: str  # pdf | csv | xlsx
    transactions: list[MpesaTxn]
    skipped: int  # failed / reversed / unreadable rows left out
    file_hash: str
    first: datetime | None
    last: datetime | None
    balance_breaks: int = 0  # rows whose amount doesn't match the running balance (0 = fully consistent)

    @property
    def closing_cents(self) -> int | None:
        """Balance after the last transaction (transactions are oldest first)."""
        return next((t.balance_cents for t in reversed(self.transactions) if t.balance_cents is not None), None)

    @property
    def opening_cents(self) -> int | None:
        """Balance before the first transaction."""
        t = next((t for t in self.transactions if t.balance_cents is not None), None)
        return t.balance_cents - t.amount_cents if t else None


# ---------- small parsers ----------
def _cents(text: str | None) -> int | None:
    if text is None:
        return None
    t = str(text).replace(",", "").replace("KES", "").replace("Ksh", "").strip()
    if t in ("", "-", "—"):
        return None
    try:
        return int((Decimal(t) * 100).to_integral_value())
    except InvalidOperation:
        return None


def _time(text: str) -> datetime | None:
    t = " ".join(str(text).split())
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(t, fmt)
        except ValueError:
            continue
    return None


# ---------- what kind of transaction ----------
# Order matters: charges and the more specific phrases first.
KIND_RULES: list[tuple[str, str]] = [
    (r"charge", "fee"),
    (r"od loan repayment|fuliza.*repay|overdraw.*repay", "fuliza_repay"),
    (r"overdraft of credit|od loan|fuliza", "fuliza_borrow"),
    (r"m-?shwari|lock savings|kcb m-?pesa", "savings"),
    (r"funds received from|received from", "receive_money"),
    (r"customer transfer to|customer send money|transfer of funds to|send money", "send_money"),
    (r"customer payment to small business|pochi", "send_money"),
    (r"pay ?bill", "paybill"),
    (r"withdrawal|withdraw", "withdrawal"),
    (r"deposit of funds|deposit at agent|cash deposit", "deposit"),
    (r"merchant payment|buy goods", "buy_goods"),
    (r"airtime|recharge for customer|bundle purchase", "airtime"),
    (r"business payment from|salary|b2c|promotion payment", "business_payment"),
    (r"reversal", "reversal"),
]
INCOMING = {"receive_money", "deposit", "business_payment", "fuliza_borrow", "reversal"}


def classify(details: str) -> tuple[str, str | None, bool]:
    """(kind, counterparty, is_charge) from the Details text."""
    d = " ".join(details.split())
    low = d.lower()
    kind = next((k for pat, k in KIND_RULES if re.search(pat, low)), "other")
    is_charge = kind == "fee"
    who = None
    m = re.search(r"(?:to|from)\s+(?:\d{5,7}\s*-\s*)?(?:0?7\d{2}\*+\d{3}\s+|254\d{3}\*+\d{3}\s+|\d{9,12}\s*-?\s*)?(.+?)(?:\s+acc\.?.*)?$", d, re.I)
    if m and not is_charge:
        who = m.group(1).strip(" -") or None
        if who and len(who) > 60:
            who = who[:60]
    return kind, who, is_charge


# ---------- PDF ----------
def _open_pdf(data: bytes, password: str | None):
    import pdfplumber

    try:
        pdf = pdfplumber.open(io.BytesIO(data), password=password or "")
        _ = pdf.pages  # forces decryption, so a wrong code fails here
        return pdf
    except Exception as e:
        if "PasswordIncorrect" in repr(e) or "PasswordIncorrect" in type(e).__name__:
            if password:
                raise StatementError("That code didn't open the statement. Use the code Safaricom sent by SMS "
                                     "(older statements use your ID number).")
            raise StatementError("This statement is locked. Enter the code Safaricom sent you by SMS.")
        raise StatementError("This file isn't a readable PDF.")


def _rows_from_tables(pdf) -> list[dict]:
    """Bordered tables (how Safaricom draws statements): keeps columns apart."""
    rows: list[dict] = []
    header = None  # long statements carry on over many pages without repeating the header
    for page in pdf.pages:
        for table in page.extract_tables():
            for raw in table:
                cells = [" ".join((c or "").split()) for c in raw]
                if header and len(cells) != len(header) and not any(c.startswith("receipt") for c in (x.lower() for x in cells)):
                    continue  # some other table (summary box), not a continuation
                low = [c.lower() for c in cells]
                if any(c.startswith("receipt") for c in low):
                    header = low
                    continue
                if not header or not cells or not RECEIPT.match(cells[0] or ""):
                    if rows and header and cells and not cells[0] and any(cells):  # wrapped details row
                        di = next((i for i, h in enumerate(header) if h.startswith("details")), None)
                        if di is not None and di < len(cells) and cells[di]:
                            rows[-1]["details"] += " " + cells[di]
                    continue
                rec = dict(zip(header, cells))
                rows.append({
                    "receipt": cells[0],
                    "time": next((v for k, v in rec.items() if "completion" in k or k == "date"), ""),
                    "details": next((v for k, v in rec.items() if k.startswith("details")), ""),
                    "status": next((v for k, v in rec.items() if "status" in k), "COMPLETED"),
                    "paid_in": next((v for k, v in rec.items() if "paid in" in k), None),
                    "withdrawn": next((v for k, v in rec.items() if "withdraw" in k), None),
                    "balance": next((v for k, v in rec.items() if k.startswith("balance")), None),
                })
    return rows


def _rows_from_text(pdf) -> list[dict]:
    """Fallback when no table borders: read lines, signs come from the balance."""
    rows: list[dict] = []
    for page in pdf.pages:
        for line in (page.extract_text() or "").splitlines():
            line = line.strip()
            m = ROW_START.match(line)
            if not m:
                if rows and line and not re.match(r"^(page \d|receipt no|disclaimer|statement|\d+ of \d+)", line, re.I) \
                        and not any(MONEY.match(t) for t in line.split()):
                    rows[-1]["details"] += " " + line
                continue
            receipt, when, rest = m.groups()
            toks = rest.split()
            money_idx = [i for i, t in enumerate(toks) if MONEY.match(t)]
            status_idx = next((i for i, t in enumerate(toks) if t.upper() in STATUSES), None)
            cut = status_idx if status_idx is not None else (money_idx[0] if money_idx else len(toks))
            amounts = [toks[i] for i in money_idx if i >= cut]
            rows.append({
                "receipt": receipt, "time": when, "details": " ".join(toks[:cut]),
                "status": toks[status_idx].upper() if status_idx is not None else "COMPLETED",
                "amounts": amounts,
            })
    return rows


# ---------- CSV / Excel (org portal export) ----------
def _rows_from_grid(grid: list[list[str]]) -> list[dict]:
    rows: list[dict] = []
    header = None
    for raw in grid:
        cells = [" ".join(str(c if c is not None else "").split()) for c in raw]
        low = [c.lower() for c in cells]
        if header is None:
            if any(c.startswith("receipt") for c in low):
                header = low
            continue
        rec = dict(zip(header, cells))
        receipt = next((v for k, v in rec.items() if k.startswith("receipt")), "")
        if not RECEIPT.match(receipt):
            continue
        rows.append({
            "receipt": receipt,
            "time": next((v for k, v in rec.items() if "completion" in k), ""),
            "details": next((v for k, v in rec.items() if k.startswith("details")), ""),
            "status": next((v for k, v in rec.items() if "status" in k), "COMPLETED"),
            "paid_in": next((v for k, v in rec.items() if "paid in" in k), None),
            "withdrawn": next((v for k, v in rec.items() if "withdraw" in k), None),
            "balance": next((v for k, v in rec.items() if k == "balance"), None),
            "other": next((v for k, v in rec.items() if "other party" in k), None),
        })
    if header is None:
        raise StatementError("This doesn't look like an M-Pesa statement: no \"Receipt No.\" column found.")
    return rows


# ---------- assemble ----------
def _build(rows: list[dict]) -> tuple[list[MpesaTxn], int, int]:
    parsed: list[tuple[dict, datetime]] = []
    skipped = 0
    for r in rows:
        t = _time(r["time"])
        if t is None:
            skipped += 1
            continue
        parsed.append((r, t))
    # oldest first so each balance can be checked against the previous one;
    # statements list newest first, so flip before sorting to keep same-second rows in true order
    if len(parsed) > 1 and parsed[0][1] > parsed[-1][1]:
        parsed.reverse()
    parsed.sort(key=lambda p: p[1])

    out: list[MpesaTxn] = []
    breaks = 0
    prev_balance: int | None = None
    seen: dict[str, int] = {}
    for r, t in parsed:
        status = (r.get("status") or "COMPLETED").upper()
        kind, who, is_charge = classify(r["details"])
        balance = amount = None
        if "amounts" in r:  # text layout: [amount, balance], amount maybe unsigned
            vals = [v for v in (_cents(a) for a in r["amounts"]) if v is not None]
            if len(vals) >= 2:
                amount, balance = vals[0], vals[-1]
            elif vals:
                amount = vals[0]
            if amount is not None and amount > 0:
                if prev_balance is not None and balance is not None and prev_balance - amount == balance:
                    amount = -amount
                elif prev_balance is not None and balance is not None and prev_balance + amount == balance:
                    pass
                elif kind not in INCOMING:
                    amount = -amount
        else:
            pin, wout = _cents(r.get("paid_in")), _cents(r.get("withdrawn"))
            balance = _cents(r.get("balance"))
            if pin:
                amount = abs(pin)
            elif wout:
                amount = -abs(wout)
        if status != "COMPLETED" or amount in (None, 0):
            skipped += 1
            continue
        if balance is not None:
            if prev_balance is not None and prev_balance + amount != balance:
                breaks += 1
            prev_balance = balance
        key = f"{r['receipt']}:{'C' if is_charge else 'T'}"
        n = seen.get(key, 0)
        seen[key] = n + 1
        out.append(MpesaTxn(
            receipt=r["receipt"], completed_at=t, details=" ".join(r["details"].split()), status=status,
            amount_cents=amount, balance_cents=balance, kind=kind, counterparty=r.get("other") or who,
            is_charge=is_charge, source_ref=f"{key}{n if n else ''}",
        ))
    return out, skipped, breaks


def parse_statement(data: bytes, filename: str = "", password: str | None = None) -> Statement:
    if not data:
        raise StatementError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise StatementError("That file is too big. M-Pesa statements are usually under 2 MB.")
    file_hash = hashlib.sha256(data).hexdigest()
    name = filename.lower()

    if data[:5] == b"%PDF-":
        fmt = "pdf"
        with _open_pdf(data, password) as pdf:
            rows = _rows_from_tables(pdf) or _rows_from_text(pdf)
    elif data[:2] == b"PK" or name.endswith((".xlsx", ".xlsm")):
        fmt = "xlsx"
        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            grid = [list(r) for ws in wb.worksheets for r in ws.iter_rows(values_only=True)]
        except Exception:
            raise StatementError("This Excel file couldn't be read.")
        rows = _rows_from_grid(grid)
    else:
        fmt = "csv"
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        rows = _rows_from_grid(list(csv.reader(io.StringIO(text))))

    txns, skipped, breaks = _build(rows)
    if not txns:
        raise StatementError("No completed M-Pesa transactions found in this file.")
    return Statement(fmt, txns, skipped, file_hash, txns[0].completed_at, txns[-1].completed_at, breaks)
