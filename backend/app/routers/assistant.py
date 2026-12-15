"""AI accountant API (M3). Read-only: the assistant never moves money or
changes data; it only answers from numbers the finance tools computed."""

import json
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import models
from app.assistant.llm import get_llm
from app.assistant.service import DISCLAIMER, answer_question
from app.database import get_db
from app.money import cents_to_dollars
from app.routers.goals import Step
from app.security import current_user

router = APIRouter()


class AskIn(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)


class MessageRead(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime | None
    tool: str | None = None
    source: str | None = None
    model: str | None = None
    math: list[Step] = []
    disclaimer: str | None = None


class StatusRead(BaseModel):
    mode: str  # model | rules
    model: str | None
    disclaimer: str


def _read(m: models.ChatMessage) -> MessageRead:
    steps = []
    for s in json.loads(m.math_json or "[]"):
        steps.append(Step(label=s["label"], amount=cents_to_dollars(s["cents"]) if s.get("cents") is not None else None, value=s.get("value")))
    return MessageRead(
        id=m.id, role=m.role, content=m.content, created_at=m.created_at, tool=m.tool, source=m.source,
        model=m.model, math=steps, disclaimer=DISCLAIMER if m.role == "assistant" else None,
    )


@router.get("/status", response_model=StatusRead)
def status(user: models.User = Depends(current_user)):
    llm = get_llm()
    on = llm is not None and llm.available()
    return StatusRead(mode="model" if on else "rules", model=llm.model if on else None, disclaimer=DISCLAIMER)


@router.get("/messages", response_model=list[MessageRead])
def list_messages(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    rows = (
        db.query(models.ChatMessage).filter_by(user_id=user.id)
        .order_by(models.ChatMessage.id.desc()).limit(limit).all()
    )
    return [_read(m) for m in reversed(rows)]


@router.delete("/messages", status_code=204)
def clear_messages(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    db.query(models.ChatMessage).filter_by(user_id=user.id).delete()
    db.commit()


@router.post("/ask", response_model=MessageRead)
def ask(body: AskIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    question = body.question.strip()
    a = answer_question(db, user, question, date.today(), get_llm())
    db.add(models.ChatMessage(user_id=user.id, role="user", content=question))
    reply = models.ChatMessage(
        user_id=user.id, role="assistant", content=a.content, tool=a.tool,
        tool_args=json.dumps(a.args, default=str) if a.args else None,
        math_json=json.dumps([{"label": f.label, "cents": f.cents, "value": f.value} for f in a.facts]),
        source=a.source, model=a.model, grounded=1 if a.grounded else 0,
    )
    db.add(reply)
    db.commit()
    db.refresh(reply)
    return _read(reply)
