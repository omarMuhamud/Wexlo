"""Rule-based question routing: the fallback when no model is running, and
the safety net when a model doesn't pick a tool. Deterministic and cheap."""

from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Any

from app.money import previous_month

MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS.update({name.lower(): i for i, name in enumerate(calendar.month_abbr) if name})

_AMOUNT = re.compile(
    r"(?:\$|\bkes\.?|\bksh\.?|\bsh\.?)\s?(\d[\d,]*(?:\.\d{1,2})?)\s*(k\b)?"
    r"|(\d[\d,]*(?:\.\d{1,2})?)\s*(k\b|dollars|bucks|bob|shillings?|kes\b|ksh\b|/=)", re.I)
_YEARS = re.compile(r"(\d{1,2})\s*(?:years?|yrs?)", re.I)


def find_amount(text: str) -> float | None:
    m = _AMOUNT.search(text)
    if not m:  # a bare amount: "a 9,000 phone", "invest 2000 a month" (not years, months or dates)
        bare = re.search(r"(?<![\d/-])(\d{1,3}(?:,\d{3})+|\d{3,})(?:\.\d{1,2})?(?![\d/-])(?!\s*(?:years?|yrs?|months?))", text, re.I)
        if not bare or re.fullmatch(r"(19|20)\d\d", bare.group(1)):
            return None
        return float(bare.group(0).replace(",", ""))
    raw = (m.group(1) or m.group(3)).replace(",", "")
    val = float(raw)
    if (m.group(2) or (m.group(4) or "")).lower() == "k":
        val *= 1000
    return val


def find_month(text: str, today: date) -> str | None:
    t = text.lower()
    this = f"{today.year:04d}-{today.month:02d}"
    if "last month" in t or "previous month" in t:
        return previous_month(this)
    if "this month" in t:
        return this
    for word in re.findall(r"[a-z]+", t):
        if word not in MONTHS:
            continue
        if word == "may" and not re.search(r"\b(in|for|during|since|of) may\b|\bmay\s+\d{4}", t):
            continue  # "may I..." is not a month
        mo = MONTHS[word]
        y = re.search(rf"\b{word}\s+(\d{{4}})", t)
        year = int(y.group(1)) if y else (today.year if mo <= today.month else today.year - 1)
        return f"{year:04d}-{mo:02d}"
    return None


def route(question: str, today: date, categories: list[str], goal_names: list[str]) -> tuple[str, dict[str, Any]]:
    from app.assistant.tools import SYNONYMS, match_goal_name

    q = question.lower()
    amount = find_amount(question)
    month = find_month(question, today)
    goal = match_goal_name(q, goal_names)
    cat = next((c for c in categories if re.search(rf"\b{re.escape(c.rstrip('s'))}", q)), None)
    if not cat:
        cat = next((v for k, v in SYNONYMS.items() if re.search(rf"\b{re.escape(k)}\b", q) and v in categories), None)

    if "invest" in q:
        y = _YEARS.search(question)
        return "invest_what_if", {"monthly": amount, "years": int(y.group(1)) if y else 10}
    if "afford" in q or re.search(r"\bcan i (buy|get|spend)\b", q) or "should i buy" in q:
        item = re.search(r"(?:a|an|the)\s+(?:\$[\d,.]+k?\s+)?([a-z][a-z ]{1,30}?)(?:\s+for|\?|$)", q)
        return "can_afford", {"amount": amount, "item": item.group(1).strip() if item else None}
    if goal and amount is not None:
        return "goal_what_if", {"goal": goal, "monthly": amount}
    if goal or re.search(r"\bgoals?\b|on track|saving for", q):
        return "goal_status", {"goal": goal}
    if "budget" in q or "over " in q and "limit" in q:
        return "budgets_status", {"month": month}
    if re.search(r"biggest|largest|most expensive|top (purchases|expenses)", q):
        return "largest_expenses", {"month": month, "category": cat}
    if cat:
        return "category_spending", {"category": cat, "month": month}
    return "month_summary", {"month": month}
