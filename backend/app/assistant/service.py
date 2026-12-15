"""The AI accountant: route the question to a finance tool, compute the answer
from the user's data, optionally let the model reword it, and only keep the
model's wording if every number in it traces back to the computed facts."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from app import models
from app.assistant import intent
from app.assistant.guard import allowed_numbers, unsupported_numbers
from app.assistant.llm import LLMError, OllamaClient
from app.assistant.tools import TOOL_SPECS, ToolError, ToolResult, _goals, _user_categories, run_tool
from app.goal_engine import MathStep

log = logging.getLogger("wexlo.assistant")

DISCLAIMER = "General education based on your own numbers, not financial, tax or investment advice."

HELP = ("I'm your Wexlo accountant. Ask me about your money, for example: "
        "\"How much did I spend on groceries last month?\", \"Can I afford a 9,000 phone?\", "
        "\"Am I on track for my goals?\" or \"What if I invest 2,000 a month?\"")

_FINANCE_WORDS = re.compile(
    r"spen[dt]|money|income|earn|save|saving|budget|goal|afford|cost|buy|invest|pay|bill|rent|month|"
    r"week|year|expens|categor|cash|balance|account|\$|kes|ksh|shilling|\d|on track|how much|kept|left|over",
    re.I,
)

ROUTER_SYSTEM = (
    "You route questions for Wexlo, a personal finance app. Today is {today}. "
    "Call exactly one tool that answers the user's latest question, filling its arguments from the question "
    "(money amounts as plain numbers, months as YYYY-MM). Never answer with your own numbers. "
    "If the question is not about the user's money, reply with the single word NONE."
)

PHRASE_SYSTEM = (
    "You are Wexlo's AI accountant. Rewrite DRAFT as a warm, plain-language reply to the user's question in "
    "1 to 4 short sentences. Rules: only use numbers that appear in DRAFT or FACTS, written exactly the same way "
    "(for example KES 1,450 or $1,450). Never calculate, round, estimate or add a number, percentage or date. Keep every "
    "warning from DRAFT. Do not add financial, tax or investment advice. Reply with the answer text only."
)


@dataclass
class Answer:
    content: str
    tool: str | None = None
    args: dict = field(default_factory=dict)
    facts: list[MathStep] = field(default_factory=list)
    source: str = "rules"  # model | rules | rules_after_check
    model: str | None = None
    grounded: bool = True  # False = the model's wording was rejected (computed answer shown instead)


def _history(db: Session, user_id: int, limit: int = 6) -> list[dict]:
    rows = (
        db.query(models.ChatMessage).filter_by(user_id=user_id)
        .order_by(models.ChatMessage.id.desc()).limit(limit).all()
    )
    return [{"role": r.role, "content": r.content} for r in reversed(rows)]


def _route_with_model(llm: OllamaClient, question: str, history: list[dict], today: date) -> tuple[str, dict] | None:
    msgs = [{"role": "system", "content": ROUTER_SYSTEM.format(today=today.isoformat())}, *history,
            {"role": "user", "content": question}]
    msg = llm.chat(msgs, tools=TOOL_SPECS)
    calls = msg.get("tool_calls") or []
    if not calls:
        return None
    fn = calls[0].get("function", {})
    args = fn.get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    return fn.get("name", ""), args if isinstance(args, dict) else {}


def _facts_text(facts: list[MathStep]) -> str:
    from app.assistant.tools import say
    lines = []
    for f in facts:
        v = say(f.cents) if f.cents is not None else f.value
        lines.append(f"- {f.label}: {v}")
    return "\n".join(lines)


def _phrase(llm: OllamaClient, question: str, result: ToolResult) -> str | None:
    msgs = [
        {"role": "system", "content": PHRASE_SYSTEM},
        {"role": "user", "content": f"QUESTION: {question}\n\nDRAFT: {result.answer}\n\nFACTS:\n{_facts_text(result.facts)}"},
    ]
    text = (llm.chat(msgs).get("content") or "").strip()
    return text[:1200] or None


def answer_question(db: Session, user: models.User, question: str, today: date, llm: OllamaClient | None) -> Answer:
    use_model = llm is not None and llm.available()
    model_name = llm.model if use_model else None
    categories = _user_categories(db, user.id)
    goal_names = [g.name for g in _goals(db, user.id)]

    routed = None
    if use_model:
        try:
            routed = _route_with_model(llm, question, _history(db, user.id), today)
        except LLMError as e:
            log.warning("model routing failed, using rules: %s", e)
            use_model = False
    if routed is None:
        if not _FINANCE_WORDS.search(question) and not intent.find_month(question, today):
            return Answer(HELP, model=model_name)
        routed = intent.route(question, today, categories, goal_names)

    name, args = routed
    try:
        result = run_tool(name, args, db, user, today)
    except ToolError as e:
        return Answer(str(e), tool=name, args=args, model=model_name)
    except TypeError:  # model passed arguments the tool doesn't take
        name, args = intent.route(question, today, categories, goal_names)
        try:
            result = run_tool(name, args, db, user, today)
        except ToolError as e:
            return Answer(str(e), tool=name, args=args, model=model_name)

    out = Answer(result.answer, result.tool, result.args, result.facts, "rules", model_name)
    if not use_model or not result.facts:
        return out
    try:
        worded = _phrase(llm, question, result)
    except LLMError as e:
        log.warning("model wording failed, using computed answer: %s", e)
        out.source = "rules_after_check"
        return out
    if not worded:
        out.source = "rules_after_check"
        return out
    bad = unsupported_numbers(worded, allowed_numbers(result.answer, result.facts, question))
    if bad:
        log.info("rejected model wording with unsupported numbers %s", bad)
        out.source, out.grounded = "rules_after_check", False
        return out
    if result.tool == "invest_what_if" and "advice" not in worded.lower():
        worded += " These rates are examples, not predictions, and this isn't investment advice."
    out.content, out.source = worded, "model"
    return out
