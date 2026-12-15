"""Grounding guard: the model may reword an answer, but every number in its
wording must already exist in the computed facts. Anything else is treated
as made up, and the user gets the deterministic answer instead."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.goal_engine import MathStep

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str | None) -> set[Decimal]:
    out: set[Decimal] = set()
    for raw in _NUM.findall(text or ""):
        try:
            out.add(Decimal(raw.replace(",", "").rstrip(".")).normalize())
        except InvalidOperation:
            continue
    return out


def allowed_numbers(draft: str, facts: list[MathStep], question: str) -> set[Decimal]:
    allowed = numbers_in(draft) | numbers_in(question)
    for f in facts:
        allowed |= numbers_in(f.label) | numbers_in(f.value)
        if f.cents is not None:
            dollars = Decimal(abs(f.cents)) / 100
            allowed.add(dollars.normalize())
            allowed.add(dollars.quantize(Decimal("1"), rounding=ROUND_HALF_UP).normalize())
    return allowed


def unsupported_numbers(text: str, allowed: set[Decimal]) -> list[str]:
    """Numbers in `text` that no computed fact supports (empty list = grounded)."""
    return sorted({str(n) for n in numbers_in(text) if n not in allowed})
