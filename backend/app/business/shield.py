"""Wexlo Shield: which money coming in is really business income.

KRA now presumes unexplained M-Pesa and bank deposits are income, and the trader has to
show otherwise. A shop's M-Pesa carries much more than sales: family support, chama
payouts, loans, the owner's own transfers, refunds, customers paying off old credit.

Shield sorts every shilling in, asks the owner once about each sender it hasn't seen
(and only when the amounts matter), remembers the answer, and keeps a deposit
explanation with the original statement line beside the owner's label.

What each kind of money in means in the books (the other side of the M-Pesa line):

    sale          4000 Sales                 income
    debt_repaid   1100 Debtors               already counted when sold on credit
    own_transfer  1020 Bank (or till/savings) the owner's own money moving
    family        3200 Family and gifts      not income
    chama         3300 Chama payouts         not income
    loan          2100 Loans (2300 Fuliza)   borrowed, paid back later
    refund        5000 Stock purchases       money back from a supplier
    other_income  4100 Other income          income, not sales
    unsorted      4900 Money in to review

Every number here is computed from the books. Wexlo labels money; it never deletes a
statement line or changes an amount, so the report stays honest.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from app import models
from app.business.insights import kes
from app.business.ledger import MPESA, LedgerError, accounts_by_code
from app.imports.mpesa import classify

TOT_RATE_BP = 150  # turnover tax: 1.5% of gross sales (basis points)
ASK_SINGLE = 1_500_00  # a payment this big (and well above a usual sale) gets one question
ASK_TOTAL = 2_000_00  # so do one or two payments adding up to this much
TYPICAL_TIMES = 5  # "well above a usual sale": this many times the median payment in

KINDS: dict[str, dict] = {
    "sale": {"code": "4000", "label": "Sales", "income": True},
    "other_income": {"code": "4100", "label": "Other income", "income": True},
    "debt_repaid": {"code": "1100", "label": "Customers paying old credit", "income": False},
    "own_transfer": {"code": "1020", "label": "Your own money moving", "income": False},
    "family": {"code": "3200", "label": "Family and gifts", "income": False},
    "chama": {"code": "3300", "label": "Chama payouts", "income": False},
    "loan": {"code": "2100", "label": "Loans", "income": False},
    "refund": {"code": "5000", "label": "Refunds from suppliers", "income": False},
    "unsorted": {"code": "4900", "label": "Not sorted yet", "income": None},
}
# the other side's account -> kind (several accounts can mean the same kind)
CODE_KIND = {"4000": "sale", "4100": "other_income", "1100": "debt_repaid", "1000": "own_transfer",
             "1020": "own_transfer", "1030": "own_transfer", "3000": "family", "3200": "family",
             "3300": "chama", "2100": "loan", "2300": "loan", "2000": "refund", "5000": "refund",
             "4900": "unsorted"}
# who a sender is -> what their money is
SENDER_KIND = {"customer": "sale", "family": "family", "chama": "chama", "lender": "loan", "own": "own_transfer",
               "supplier": "refund", "other": "other_income"}
SENDER_TYPES = tuple(SENDER_KIND)

LENDERS = re.compile(r"\b(tala|branch|zenka|okash|hustler fund|m-?shwari loan|kcb m-?pesa loan|timiza|zash|"
                     r"fuliza|sacco|microfinance|faulu|kwft|letshego)\b", re.I)
BANKS = re.compile(r"\b(bank|equity|kcb|co-?op|ncba|absa|stanbic|dtb|i&m|family bank|standard chartered|"
                   r"sidian|kingdom|gulf african|first community|premier)\b", re.I)


def sender_key(details: str) -> str | None:
    """The sender's name as the statement writes it, lower case: how Wexlo recognises them next time."""
    kind, who, _ = classify(details or "")
    if kind != "receive_money" or not who:
        return None
    key = " ".join(who.lower().split())
    return key if len(key) >= 3 else None


def statement_kind(details: str) -> str:
    return classify(details or "")[0]


def auto_code(details: str, default_code: str) -> str:
    """Where an M-Pesa line *into* the business belongs when no rule or sender decides it."""
    kind = statement_kind(details)
    if kind == "business_payment":
        if LENDERS.search(details):
            return "2100"
        if BANKS.search(details):
            return "1020"
    return default_code


def senders(db: Session, business_id: int) -> dict[str, models.Counterparty]:
    rows = db.query(models.Counterparty).filter(models.Counterparty.business_id == business_id,
                                                models.Counterparty.match_key.isnot(None)).all()
    return {c.match_key: c for c in rows}


# ---------- reading the books ----------
@dataclass
class MoneyIn:
    entry: models.JournalEntry
    amount_cents: int
    code: str
    kind: str
    sender: str | None  # sender key
    source: str  # mpesa | pos | cash


def _money_in(db: Session, business_id: int, start: date | None = None, end: date | None = None) -> list[MoneyIn]:
    """Every shilling that came into M-Pesa, plus cash sales (which KRA's data doesn't show)."""
    accts = accounts_by_code(db, business_id)
    by_id = {a.id: a for a in accts.values()}
    mpesa, till = accts[MPESA].id, accts["1000"].id
    q = db.query(models.JournalEntry).filter(models.JournalEntry.business_id == business_id)
    if start:
        q = q.filter(models.JournalEntry.date >= start)
    if end:
        q = q.filter(models.JournalEntry.date <= end)
    out: list[MoneyIn] = []
    for e in q.order_by(models.JournalEntry.date, models.JournalEntry.id).all():
        into = next((ln for ln in e.lines if ln.account_id == mpesa and ln.debit_cents > 0), None)
        if into:
            others = [ln for ln in e.lines if ln.account_id != mpesa]
            code = by_id[others[0].account_id].code if len(others) == 1 else "4000"
            out.append(MoneyIn(e, into.debit_cents, code, CODE_KIND.get(code, "other_income"),
                               sender_key(e.memo or "") if e.source == "statement" else None,
                               "pos" if e.source == "pos" else "mpesa"))
            continue
        cash_sale = next((ln for ln in e.lines if ln.account_id == till and ln.debit_cents > 0), None)
        if cash_sale and any(by_id[ln.account_id].code == "4000" and ln.credit_cents > 0 for ln in e.lines):
            out.append(MoneyIn(e, cash_sale.debit_cents, "4000", "sale", None, "cash"))
    return out


# ---------- sorting ----------
def _move(db: Session, e: models.JournalEntry, mpesa_id: int, account: models.LedgerAccount) -> bool:
    others = [ln for ln in e.lines if ln.account_id != mpesa_id]
    if len(others) != 1:
        return False
    others[0].account_id = account.id
    return True


def sort_sender(db: Session, business: models.Business, key: str, sender_type: str, name: str | None = None,
                note: str | None = None) -> dict:
    """The owner's one answer about a sender: remembered, and applied to all their money in."""
    key = " ".join((key or "").lower().split())
    if not key:
        raise LedgerError("Pick the sender to sort.")
    if sender_type not in SENDER_KIND:
        raise LedgerError("Choose who this sender is.")
    cp = senders(db, business.id).get(key)
    if cp is None:
        cp = models.Counterparty(business_id=business.id, name=(name or key.title())[:80], kind=sender_type, match_key=key)
        db.add(cp)
        db.flush()
    else:
        cp.kind = sender_type
        if name:
            cp.name = name[:80]
    accts = accounts_by_code(db, business.id)
    account = accts[KINDS[SENDER_KIND[sender_type]]["code"]]
    moved = total = 0
    for m in _money_in(db, business.id):
        if m.sender != key or m.entry.sorted_by == "owner":  # a line the owner labelled by hand stays as they said
            continue
        if _move(db, m.entry, accts[MPESA].id, account):
            m.entry.sorted_by, m.entry.counterparty_id = "sender", cp.id
            if note:
                m.entry.owner_note = note[:200]
            moved += 1
            total += m.amount_cents
    db.commit()
    return {"sender": key, "type": sender_type, "kind": SENDER_KIND[sender_type], "entries": moved, "total_cents": total}


def label_entry(db: Session, business: models.Business, entry: models.JournalEntry, kind: str, note: str | None) -> dict:
    """The owner labels one line by hand (e.g. one payment from a customer was really a loan)."""
    if kind not in KINDS or kind == "unsorted":
        raise LedgerError("Choose what this money was.")
    accts = accounts_by_code(db, business.id)
    if not any(ln.account_id == accts[MPESA].id and ln.debit_cents > 0 for ln in entry.lines):
        raise LedgerError("Only money that came into M-Pesa can be labelled here.")
    if entry.source == "pos" and kind != "sale":
        raise LedgerError("This was rung up as a sale on Sell. Undo the sale there instead.")
    if not _move(db, entry, accts[MPESA].id, accts[KINDS[kind]["code"]]):
        raise LedgerError("This entry has more than two lines, so it can't be relabelled here.")
    entry.sorted_by = "owner"
    entry.owner_note = (note or "").strip()[:200] or None
    db.commit()
    return {"id": entry.id, "kind": kind}


def apply_known_senders(db: Session, business_id: int, entries: list[models.JournalEntry]) -> None:
    """At import: money from a sender the owner already told us about goes where they said."""
    known = senders(db, business_id)
    accts = accounts_by_code(db, business_id)
    for e in entries:
        key = sender_key(e.memo or "")
        cp = known.get(key) if key else None
        if cp and cp.kind in SENDER_KIND and _move(db, e, accts[MPESA].id, accts[KINDS[SENDER_KIND[cp.kind]]["code"]]):
            e.sorted_by, e.counterparty_id = "sender", cp.id


# ---------- the picture ----------
def _how(m: MoneyIn) -> str:
    if m.source in ("pos", "cash"):
        return "recorded"
    return m.entry.sorted_by or "auto"


def summary(db: Session, business: models.Business, start: date | None = None, end: date | None = None) -> dict:
    rows = _money_in(db, business.id, start, end)
    known = senders(db, business.id)
    if not rows:
        return {"has_data": False, "message": "Upload an M-Pesa statement or record sales, and Shield sorts the money that came in."}

    by_kind: dict[str, dict] = {k: {"kind": k, "label": v["label"], "income": v["income"], "count": 0, "total_cents": 0}
                                for k, v in KINDS.items()}
    mpesa_in = cash_sales = 0
    confirmed_sales = assumed_sales = 0
    for m in rows:
        if m.source == "cash":
            cash_sales += m.amount_cents
        else:
            mpesa_in += m.amount_cents
        b = by_kind[m.kind]
        b["count"] += 1
        b["total_cents"] += m.amount_cents
        if m.kind == "sale" and m.source != "cash":
            if _how(m) == "auto" and m.sender:
                assumed_sales += m.amount_cents
            else:
                confirmed_sales += m.amount_cents

    # senders worth one question: not known yet, sent person-to-person, and the amounts matter
    groups: dict[str, list[MoneyIn]] = defaultdict(list)
    for m in rows:
        if m.sender and m.sender not in known and _how(m) == "auto":
            groups[m.sender].append(m)
    # a regular customer pays small amounts often; family, chama and lenders send a few big ones
    p2p = sorted(m.amount_cents for m in rows if m.sender)
    typical = p2p[len(p2p) // 2] if p2p else 0
    big = max(ASK_SINGLE, typical * TYPICAL_TIMES)
    questions, small_senders, small_total = [], 0, 0
    for key, ms in groups.items():
        total = sum(m.amount_cents for m in ms)
        biggest = max(m.amount_cents for m in ms)
        if biggest >= big or (len(ms) <= 2 and total >= ASK_TOTAL):
            questions.append({"sender": key, "name": key.title(), "count": len(ms), "total_cents": total,
                              "biggest_cents": biggest, "first": min(m.entry.date for m in ms),
                              "last": max(m.entry.date for m in ms),
                              "examples": [{"date": m.entry.date, "amount_cents": m.amount_cents, "details": m.entry.memo}
                                           for m in sorted(ms, key=lambda m: -m.amount_cents)[:3]]})
        else:
            small_senders += 1
            small_total += total
    questions.sort(key=lambda q: -q["total_cents"])

    sales = by_kind["sale"]["total_cents"]
    not_income = sum(b["total_cents"] for b in by_kind.values() if b["income"] is False)
    unexplained = by_kind["unsorted"]["total_cents"] + sum(q["total_cents"] for q in questions)
    explained_share = 100 - (unexplained * 100 // mpesa_in) if mpesa_in else 100
    start_d = start or min(m.entry.date for m in rows)
    end_d = end or max(m.entry.date for m in rows)

    headline = (f"{kes(mpesa_in)} came into M-Pesa. {kes(sales - cash_sales)} of it is sales and "
                f"{kes(not_income)} is money that isn't income.")
    if questions:
        headline += f" {len(questions)} sender{'s' if len(questions) != 1 else ''} need one answer each."
    math = [f"Money into M-Pesa {start_d} to {end_d}: {kes(mpesa_in)}",
            f"Sales recorded on Sell or matched to a sale: {kes(confirmed_sales)}",
            f"Regular payments from {small_senders} people, treated as customers: {kes(assumed_sales)}" if assumed_sales else None,
            f"Not income (own transfers, family, chama, loans, refunds, old credit): {kes(not_income)}",
            f"Still to explain: {kes(unexplained)}",
            f"Cash sales (not in M-Pesa, still income): {kes(cash_sales)}" if cash_sales else None]
    return {
        "has_data": True, "start": start_d, "end": end_d, "headline": headline,
        "money_in_cents": mpesa_in, "cash_sales_cents": cash_sales, "sales_cents": sales,
        "confirmed_sales_cents": confirmed_sales, "assumed_sales_cents": assumed_sales,
        "not_income_cents": not_income, "unexplained_cents": unexplained, "explained_pct": max(0, explained_share),
        "small_senders": small_senders, "small_senders_cents": small_total,
        "kinds": [b for b in by_kind.values() if b["count"]],
        "questions": questions, "sender_types": list(SENDER_TYPES),
        "turnover": turnover(rows),
        "math": [x for x in math if x],
    }


def turnover(rows: list[MoneyIn]) -> list[dict]:
    """True turnover per month (sales only, M-Pesa and cash) and the 1.5% turnover tax on it."""
    months: dict[str, int] = defaultdict(int)
    for m in rows:
        if m.kind == "sale":
            months[m.entry.date.strftime("%Y-%m")] += m.amount_cents
    out = []
    for month in sorted(months):
        sales = months[month]
        tot = (sales * TOT_RATE_BP + 5_000) // 10_000
        y, mo = map(int, month.split("-"))
        due = date(y + (mo == 12), mo % 12 + 1, 20)
        out.append({"month": month, "sales_cents": sales, "tot_cents": tot, "due": due,
                    "math": f"{kes(sales)} x 1.5% = {kes(tot)}, due {due:%d %b %Y}"})
    return out


def report(db: Session, business: models.Business, start: date | None = None, end: date | None = None) -> dict:
    """The deposit explanation: every shilling in, and what it was. Ready to print for KRA or a tax agent."""
    s = summary(db, business, start, end)
    if not s["has_data"]:
        return s
    names = {c.id: c.name for c in db.query(models.Counterparty).filter_by(business_id=business.id)}
    lines = []
    for m in _money_in(db, business.id, s["start"], s["end"]):
        if m.kind == "sale" or m.source == "cash":
            continue
        lines.append({"id": m.entry.id, "date": m.entry.date, "receipt": (m.entry.source_ref or "").removeprefix("mpesa:"),
                      "amount_cents": m.amount_cents, "details": m.entry.memo, "kind": m.kind,
                      "label": KINDS[m.kind]["label"], "who": names.get(m.entry.counterparty_id),
                      "note": m.entry.owner_note, "how": {"owner": "You", "sender": "You (this sender)",
                                                         "auto": "Wexlo"}.get(_how(m), "Wexlo")})
    return {**s, "business": business.name, "kra_pin": business.kra_pin, "lines": lines,
            "note": ("Prepared by the business owner with Wexlo from their M-Pesa statement and sales records. "
                     "Each line keeps the statement text exactly as Safaricom printed it. "
                     "This is a record, not tax advice.")}
