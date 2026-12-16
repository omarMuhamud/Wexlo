"""The daily rhythm: an evening close and a morning to-do, built from the books.

Each point is a short sentence with its figure, and the whole briefing is also one
plain-text message, ready for WhatsApp once it is connected. Every number is computed
here or in the module it comes from; nothing is estimated by an AI.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import models
from app.business import cash, debtors, forecast, pos
from app.business.insights import EXPENSES, INCOME, _rows, kes
from app.business.ledger import REVIEW_CODES, accounts_by_code

CHASE_AFTER_DAYS = 14  # remind customers whose oldest unpaid sale is at least this old
MAX_POINTS = 3


def _point(kind: str, text: str, cents: int | None = None, link: str | None = None, to: str | None = None) -> dict:
    return {"kind": kind, "text": text, "cents": cents, "link": link, "to": to}


def _day_money(db: Session, business_id: int, day: date) -> tuple[int, int]:
    rows = _rows(db, business_id, day, day)
    money_in = sum(r.net for r in rows if r.code in INCOME)
    spent = sum(r.net for r in rows if r.code in EXPENSES)
    return money_in, spent


def _made_on_items(db: Session, business_id: int, day: date) -> tuple[int, int]:
    """Profit on items sold today whose cost Wexlo knows: (profit cents, sales cents covered)."""
    lines = (db.query(models.SaleLine, models.Item.cost_cents)
             .join(models.Sale, models.Sale.id == models.SaleLine.sale_id)
             .join(models.Item, models.Item.id == models.SaleLine.item_id)
             .filter(models.Sale.business_id == business_id, models.Sale.date == day,
                     models.Item.cost_cents.isnot(None)).all())
    sales = sum(int(ln.total_cents) for ln, _ in lines)
    cost = sum((int(ln.qty_milli) * int(c) + 500) // 1000 for ln, c in lines)
    return sales - cost, sales


def evening(db: Session, business: models.Business, day: date) -> dict:
    pts: list[dict] = []
    money_in, spent = _day_money(db, business.id, day)
    till_day = pos.day(db, business.id, day)
    if money_in or spent:
        pts.append(_point("money", f"Money in today {kes(money_in)}, spent {kes(spent)}: "
                          f"{'up' if money_in >= spent else 'down'} {kes(abs(money_in - spent))} on the day.",
                          money_in - spent))
    made, covered = _made_on_items(db, business.id, day)
    if covered:
        pts.append(_point("profit", f"The items you sold made you {kes(made)} over what they cost.", made))
    credit = till_day["by_method_cents"]["credit"]
    if credit:
        pts.append(_point("credit", f"{kes(credit)} went out on credit today. It's in Owed.", credit, to="/debtors"))

    t = cash.day_summary(db, business.id, day)
    if t["counted_cents"] is None:
        pts.append(_point("till", "Count the till before you close, so Wexlo can check it.", None, to="/cash"))
    elif t["gap_cents"] is not None:
        if t["level"] == "good":
            pts.append(_point("till", "The till matched the books.", 0, to="/cash"))
        elif t["gap_cents"] < 0:
            pts.append(_point("till", f"The till is {kes(-t['gap_cents'])} short. Check for a sale or payment "
                              "that wasn't entered.", t["gap_cents"], to="/cash"))
        else:
            pts.append(_point("till", f"The till has {kes(t['gap_cents'])} more than expected.", t["gap_cents"], to="/cash"))

    adv = forecast.advisor(db, business)
    if adv.get("has_data"):
        safe = adv["safe_to_take_cents"]
        pts.append(_point("safe", f"Safe to take home today: {kes(safe)}." if safe else
                          "Don't take money out today: the business needs all of it this month.", safe, to="/"))

    if not pts:
        pts.append(_point("start", "Nothing recorded today yet. Ring up sales on Sell, or do the cash-up at closing.",
                          to="/sell"))
    return {"title": f"Closing, {day.strftime('%a %d %b')}", "points": pts}


def morning(db: Session, business: models.Business, day: date) -> dict:
    pts: list[dict] = []
    y_in, y_spent = _day_money(db, business.id, day - timedelta(days=1))
    if y_in or y_spent:
        pts.append(_point("yesterday", f"Yesterday: {kes(y_in)} in, {kes(y_spent)} spent.", y_in - y_spent))

    book = debtors.book(db, business, day)
    chase = [c for c in book["customers"] if c["owed_cents"] > 0 and c["days_outstanding"] >= CHASE_AFTER_DAYS]
    chase.sort(key=lambda c: (-c["days_outstanding"], -c["owed_cents"]))
    for c in chase[:MAX_POINTS]:
        pts.append(_point("chase", f"Remind {c['name']}: {kes(c['owed_cents'])}, owing for {c['days_outstanding']} days.",
                          c["owed_cents"], link=c["reminder"]["whatsapp_sw"] or c["reminder"]["whatsapp_en"], to="/debtors"))
    if len(chase) > MAX_POINTS:
        rest = sum(c["owed_cents"] for c in chase[MAX_POINTS:])
        pts.append(_point("chase", f"{len(chase) - MAX_POINTS} more customers owe {kes(rest)}.", rest, to="/debtors"))

    low = [i for i in pos.catalog(db, business.id, day) if i["low"]]
    if low:
        names = ", ".join(i["name"] for i in low[:4]) + (f" and {len(low) - 4} more" if len(low) > 4 else "")
        pts.append(_point("restock", f"Restock soon: {names}.", None, to="/sell"))

    owe = debtors.supplier_book(db, business, day)
    old = [s for s in owe["suppliers"] if s["owed_cents"] > 0 and s["days_outstanding"] >= 30]
    if old:
        s = old[0]
        pts.append(_point("supplier", f"You've owed {s['name']} {kes(s['owed_cents'])} for {s['days_outstanding']} days.",
                          s["owed_cents"], to="/debtors"))

    adv = forecast.advisor(db, business)
    if adv.get("has_data"):
        week = [b for b in adv["bills"] if b["date"] <= day + timedelta(days=7)]
        for b in week[:MAX_POINTS]:
            pts.append(_point("bill", f"{b['name']} due {b['date'].strftime('%a %d %b')}: {kes(b['cents'])}.",
                              b["cents"], to="/"))

    a = accounts_by_code(db, business.id)
    review_ids = [a[c].id for c in REVIEW_CODES]
    unsorted = (db.query(models.JournalEntry.id).join(models.JournalLine)
                .filter(models.JournalEntry.business_id == business.id,
                        models.JournalLine.account_id.in_(review_ids)).distinct().count())
    if unsorted:
        pts.append(_point("sort", f"{unsorted} payments to sort. It takes a minute, and the advice gets sharper.",
                          None, to="/sort"))

    if not pts:
        pts.append(_point("clear", "Nothing urgent this morning. Have a good day of sales.", None))
    return {"title": f"Good morning, {day.strftime('%a %d %b')}", "points": pts}


def as_message(business: models.Business, part: dict) -> str:
    """One plain-text message (WhatsApp-ready)."""
    lines = [f"*{business.name}*: {part['title']}"]
    lines += [f"- {p['text']}" for p in part["points"]]
    lines.append("Wexlo")
    return "\n".join(lines)


def briefing(db: Session, business: models.Business, day: date) -> dict:
    ev, mo = evening(db, business, day), morning(db, business, day)
    return {"date": day, "evening": ev | {"message": as_message(business, ev)},
            "morning": mo | {"message": as_message(business, mo)}}
