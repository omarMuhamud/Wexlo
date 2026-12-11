"""Money helpers shared by every router. Integer cents only; dollars exist
only at the API edge."""

import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def dollars_to_cents(amount: float) -> int:
    """Convert an API dollar amount to integer cents without float math."""
    return int((Decimal(str(amount)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def cents_to_dollars(cents: int) -> float:
    """For API responses only. Never feed the result back into math."""
    return float(Decimal(cents) / 100)


def month_bounds(month: str) -> tuple[date, date]:
    """'2027-01' -> (2027-01-01, 2027-01-31)."""
    year, mon = (int(p) for p in month.split("-"))
    return date(year, mon, 1), date(year, mon, calendar.monthrange(year, mon)[1])


def previous_month(month: str) -> str:
    year, mon = (int(p) for p in month.split("-"))
    year, mon = (year - 1, 12) if mon == 1 else (year, mon - 1)
    return f"{year:04d}-{mon:02d}"
