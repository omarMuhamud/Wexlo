"""Pydantic shapes. Amounts cross the API in dollars (float) for readability;
the database stores integer cents. Conversion happens in the routers."""

from datetime import date

from pydantic import BaseModel, ConfigDict


class GoalCreate(BaseModel):
    user_id: int
    name: str
    kind: str = "savings"
    target_amount: float
    target_date: date


class GoalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    kind: str
    target_amount: float
    saved_amount: float
    target_date: date
    monthly_amount: float | None


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    amount: float
    category: str | None
    merchant: str | None
    date: date
    description: str | None
