"""POS for Wexlo Business: sales, restocks and stock, learned from use.

A sale is one journal entry:   Dr M-Pesa / Cash / Bank / Debtors   Cr Sales (4000)
A restock (stock bought) is:   Dr Stock purchases (5000)   Cr M-Pesa / Cash / Bank / Suppliers you owe (2000)
or an M-Pesa payment already in a statement, linked so it is not counted twice.

Items are learned: a new name typed in a sale becomes an item, and the last price used and
the latest cost per unit are remembered. Stock is the sum of an item's moves, so nobody has to
count the whole shop: it builds from restocks, with spot counts to correct it.
Quantities are stored x 1000 (milli-units) so half a kilo is exact.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models
from app.business.ledger import MPESA, LedgerError, Line, accounts_by_code, post_entry

SALES, STOCK_BOUGHT, DEBTORS, SUPPLIERS = "4000", "5000", "1100", "2000"
PAID_TO = {"mpesa": MPESA, "cash": "1000", "bank": "1020", "credit": DEBTORS}
PAID_FROM = {"mpesa": MPESA, "cash": "1000", "bank": "1020", "unpaid": SUPPLIERS}
MODES = ("close", "quick", "stock")
WINDOW = 28  # days of sales used to learn sell rates and the quick-sale buttons
LOW_DAYS = 3  # warn when an item will run out within this many days


@dataclass
class LineIn:
    qty_milli: int
    item_id: int | None = None
    name: str | None = None
    unit_price_cents: int | None = None  # sales: price per unit (else the learned price)
    total_cents: int | None = None  # restocks: what the whole line cost


def _clean(name: str) -> str:
    return " ".join(name.split())[:80]


def find_or_learn_item(db: Session, business_id: int, item_id: int | None, name: str | None) -> models.Item:
    if item_id:
        item = db.get(models.Item, item_id)
        if not item or item.business_id != business_id:
            raise LedgerError("That item wasn't found.")
        return item
    name = _clean(name or "")
    if not name:
        raise LedgerError("Each line needs an item.")
    item = (db.query(models.Item).filter(models.Item.business_id == business_id,
                                         func.lower(models.Item.name) == name.lower()).first())
    if not item:
        item = models.Item(business_id=business_id, name=name, unit="piece", track_stock=False, active=True)
        db.add(item)
        db.flush()
    return item


def _line_total(qty_milli: int, unit_price_cents: int) -> int:
    return (qty_milli * unit_price_cents + 500) // 1000  # rounded half up, to the cent


def record_sale(db: Session, user: models.User, business: models.Business, when: date, method: str,
                lines: list[LineIn], customer: models.Counterparty | None = None,
                note: str | None = None, client_ref: str | None = None) -> models.Sale:
    if client_ref:  # a phone re-sending a sale it saved offline: never ring it up twice
        e = db.query(models.JournalEntry).filter_by(business_id=business.id, source_ref=f"pos:{client_ref}").first()
        sale = db.query(models.Sale).filter_by(entry_id=e.id).first() if e else None
        if sale:
            return sale
    if method not in PAID_TO:
        raise LedgerError("Paid by M-Pesa, cash, bank or on credit.")
    if method == "credit" and customer is None:
        raise LedgerError("A credit sale needs the customer, so it goes into the debtors book.")
    if not lines:
        raise LedgerError("Add at least one item.")
    sale = models.Sale(business_id=business.id, date=when, method=method, total_cents=0, note=note,
                       customer_id=customer.id if customer else None, created_by=user.id)
    total = 0
    moves = []
    for ln in lines:
        if ln.qty_milli <= 0:
            raise LedgerError("Quantities must be above zero.")
        item = find_or_learn_item(db, business.id, ln.item_id, ln.name)
        price = ln.unit_price_cents if ln.unit_price_cents is not None else item.price_cents
        if price is None or price <= 0:
            raise LedgerError(f"What does {item.name} sell for?")
        item.price_cents = price  # remember the last price used
        line_total = _line_total(ln.qty_milli, price)
        total += line_total
        sale.lines.append(models.SaleLine(item_id=item.id, name=item.name, qty_milli=ln.qty_milli,
                                          unit_price_cents=price, total_cents=line_total))
        if item.track_stock:
            moves.append((item, ln.qty_milli))
    if total <= 0:
        raise LedgerError("The sale total must be above zero.")
    sale.total_cents = total
    a = accounts_by_code(db, business.id)
    what = ", ".join(sl.name for sl in sale.lines[:3]) + ("..." if len(sale.lines) > 3 else "")
    entry = post_entry(db, business.id, when, [Line(a[PAID_TO[method]].id, debit_cents=total),
                                               Line(a[SALES].id, credit_cents=total)],
                       memo=f"Sale: {what}" + (f" (credit to {customer.name})" if customer else ""),
                       source="pos", source_ref=f"pos:{client_ref}" if client_ref else None, created_by=user.id)
    if customer:
        entry.counterparty_id = customer.id
    db.add(sale)
    db.flush()
    sale.entry_id = entry.id
    for item, qty in moves:
        db.add(models.StockMove(business_id=business.id, item_id=item.id, date=when, kind="sale", qty_milli=-qty,
                                sale_id=sale.id, created_by=user.id))
    db.commit()
    db.refresh(sale)
    return sale


def void_sale(db: Session, sale: models.Sale) -> None:
    """Undo a mistaken sale: its journal entry and stock moves go with it."""
    if sale.entry_id:
        e = db.get(models.JournalEntry, sale.entry_id)
        if e and e.source_ref and e.source_ref.startswith("mpesa:"):
            raise LedgerError("This sale is matched to an M-Pesa statement payment, so it stays.")
        if e:
            db.delete(e)
    db.query(models.StockMove).filter_by(sale_id=sale.id).delete()
    db.delete(sale)
    db.commit()


def record_restock(db: Session, user: models.User, business: models.Business, when: date, method: str,
                   lines: list[LineIn], supplier_name: str | None = None,
                   statement_entry_id: int | None = None) -> list[models.StockMove]:
    """Stock bought: learns the cost per unit and starts tracking stock for those items."""
    if not lines:
        raise LedgerError("Add at least one item.")
    supplier = None
    if method == "unpaid" and not (supplier_name and _clean(supplier_name)):
        raise LedgerError("Who is the supplier? Wexlo needs the name to track what you owe them.")
    if supplier_name and _clean(supplier_name):
        name = _clean(supplier_name)
        supplier = (db.query(models.Counterparty)
                    .filter(models.Counterparty.business_id == business.id, models.Counterparty.kind == "supplier",
                            func.lower(models.Counterparty.name) == name.lower()).first())
        if not supplier:
            supplier = models.Counterparty(business_id=business.id, name=name, kind="supplier")
            db.add(supplier)
            db.flush()
    total = 0
    parsed = []
    for ln in lines:
        if ln.qty_milli <= 0 or not ln.total_cents or ln.total_cents <= 0:
            raise LedgerError("Each line needs a quantity and what it cost.")
        item = find_or_learn_item(db, business.id, ln.item_id, ln.name)
        unit_cost = (ln.total_cents * 1000 + ln.qty_milli // 2) // ln.qty_milli
        item.cost_cents = unit_cost
        item.track_stock = True
        total += ln.total_cents
        parsed.append((item, ln.qty_milli, unit_cost))
    a = accounts_by_code(db, business.id)
    memo = "Stock bought" + (f" from {supplier.name}" if supplier else "")
    if method == "statement":
        entry = db.get(models.JournalEntry, statement_entry_id) if statement_entry_id else None
        if not entry or entry.business_id != business.id or entry.source != "statement":
            raise LedgerError("That M-Pesa payment wasn't found.")
        mp = [ln for ln in entry.lines if ln.account_id == a[MPESA].id and ln.credit_cents > 0]
        other = [ln for ln in entry.lines if ln.account_id != a[MPESA].id]
        if len(mp) != 1 or len(other) != 1 or mp[0].credit_cents != total:
            raise LedgerError("Pick a money-out payment for exactly this total.")
        if db.query(models.StockMove).filter_by(entry_id=entry.id).first():
            raise LedgerError("That payment is already linked to a restock.")
        other[0].account_id = a[STOCK_BOUGHT].id
        if supplier:
            entry.counterparty_id = supplier.id
    elif method in PAID_FROM:
        entry = post_entry(db, business.id, when, [Line(a[STOCK_BOUGHT].id, debit_cents=total),
                                                   Line(a[PAID_FROM[method]].id, credit_cents=total)],
                           memo=memo, source="restock", created_by=user.id)
        if supplier:
            entry.counterparty_id = supplier.id
        db.flush()
    else:
        raise LedgerError("Paid by M-Pesa, cash, bank, not yet paid, or a payment already in a statement.")
    moves = [models.StockMove(business_id=business.id, item_id=item.id, date=when, kind="restock", qty_milli=qty,
                              unit_cost_cents=cost, entry_id=entry.id, supplier_id=supplier.id if supplier else None,
                              created_by=user.id) for item, qty, cost in parsed]
    db.add_all(moves)
    db.commit()
    return moves


def stock_of(db: Session, item_id: int) -> int:
    return int(db.query(func.coalesce(func.sum(models.StockMove.qty_milli), 0)).filter_by(item_id=item_id).scalar())


def count_item(db: Session, user: models.User, item: models.Item, counted_milli: int, when: date) -> models.StockMove | None:
    """A spot count: the difference from what Wexlo expected becomes a correction."""
    if counted_milli < 0:
        raise LedgerError("A count can't be below zero.")
    expected = stock_of(db, item.id)
    item.track_stock = True
    move = None
    if counted_milli != expected:
        move = models.StockMove(business_id=item.business_id, item_id=item.id, date=when, kind="count",
                                qty_milli=counted_milli - expected, note=f"Counted {counted_milli / 1000:g}",
                                created_by=user.id)
        db.add(move)
    db.commit()
    return move


def catalog(db: Session, business_id: int, today: date) -> list[dict]:
    """Items with their stock, how fast they sell and their rank for the quick-sale buttons."""
    since = today - timedelta(days=WINDOW - 1)
    sold = dict(db.query(models.SaleLine.item_id, func.sum(models.SaleLine.qty_milli))
                .join(models.Sale, models.Sale.id == models.SaleLine.sale_id)
                .filter(models.Sale.business_id == business_id, models.Sale.date >= since)
                .group_by(models.SaleLine.item_id).all())
    times = dict(db.query(models.SaleLine.item_id, func.count(models.SaleLine.id))
                 .join(models.Sale, models.Sale.id == models.SaleLine.sale_id)
                 .filter(models.Sale.business_id == business_id, models.Sale.date >= since)
                 .group_by(models.SaleLine.item_id).all())
    stock = dict(db.query(models.StockMove.item_id, func.sum(models.StockMove.qty_milli))
                 .filter(models.StockMove.business_id == business_id).group_by(models.StockMove.item_id).all())
    counted = {i for (i,) in db.query(models.StockMove.item_id)
               .filter(models.StockMove.business_id == business_id, models.StockMove.kind == "count").distinct()}
    items = db.query(models.Item).filter_by(business_id=business_id, active=True).all()
    out = []
    for it in items:
        per_day = int(sold.get(it.id) or 0) // WINDOW  # milli-units a day
        on_hand = int(stock.get(it.id) or 0) if it.track_stock else None
        days_left = (on_hand // per_day if per_day else None) if on_hand is not None else None
        margin = (it.price_cents - it.cost_cents) if it.price_cents and it.cost_cents else None
        out.append({
            "id": it.id, "name": it.name, "unit": it.unit, "price_cents": it.price_cents, "cost_cents": it.cost_cents,
            "margin_cents": margin, "pack_name": it.pack_name, "pack_size": it.pack_size,
            "pack_price_cents": it.pack_price_cents, "track_stock": it.track_stock, "stock_milli": on_hand,
            "sold_per_day_milli": per_day, "times_sold": int(times.get(it.id) or 0), "days_left": days_left,
            "low": days_left is not None and days_left <= LOW_DAYS,
            # ask once "about how many are left?" for items that sell but have no stock figure yet
            "ask_count": int(times.get(it.id) or 0) > 0 and not it.track_stock and it.id not in counted,
        })
    out.sort(key=lambda r: (-r["times_sold"], r["name"].lower()))
    return out


def day(db: Session, business_id: int, when: date, created_by: int | None = None) -> dict:
    """One day's sales; with created_by, only that person's (what a staff member sees)."""
    q = db.query(models.Sale).filter_by(business_id=business_id, date=when)
    if created_by is not None:
        q = q.filter_by(created_by=created_by)
    sales = q.order_by(models.Sale.created_at.desc(), models.Sale.id.desc()).all()
    names = {u.id: u.name for u in db.query(models.User).filter(models.User.id.in_({s.created_by for s in sales if s.created_by}))}
    by = {m: 0 for m in PAID_TO}
    for s in sales:
        by[s.method] += int(s.total_cents)
    return {"date": when, "count": len(sales), "total_cents": sum(by.values()), "by_method_cents": by,
            "sales": [{"id": s.id, "by": names.get(s.created_by), "method": s.method, "total_cents": int(s.total_cents), "customer_id": s.customer_id,
                       "time": s.created_at.strftime("%H:%M") if s.created_at else None,
                       "lines": [{"name": ln.name, "qty_milli": int(ln.qty_milli),
                                  "unit_price_cents": int(ln.unit_price_cents), "total_cents": int(ln.total_cents)}
                                 for ln in s.lines]} for s in sales]}
