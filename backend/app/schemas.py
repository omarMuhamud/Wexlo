"""Pydantic shapes. Amounts cross the API in dollars (float) for readability;
the database stores integer cents. Conversion happens in the routers."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: str = "savings"
    target_amount: float = Field(gt=0)
    target_date: date
    saved_amount: float = Field(0, ge=0)  # already saved; logged as a "Starting balance" contribution

    @field_validator("target_date", mode="before")
    @classmethod
    def month_means_first_day(cls, v):
        """Accept "2028-01" (a month) as the 1st of that month."""
        if isinstance(v, str) and len(v) == 7 and v[4] == "-":
            return f"{v}-01"
        return v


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


class TransactionCreate(BaseModel):
    account_id: int
    amount: float  # dollars; negative = money out
    date: date
    merchant: str | None = None
    category: str | None = None
    description: str | None = None


class TransactionWithAccount(TransactionRead):
    account_name: str | None = None


class BudgetCreate(BaseModel):
    category: str
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    limit_amount: float = Field(gt=0)


class BudgetUpdate(BaseModel):
    limit_amount: float = Field(gt=0)


class BudgetRead(BaseModel):
    id: int
    user_id: int
    category: str
    month: str
    limit_amount: float
    spent_amount: float  # money out in this category this month, as a positive number


class CategoryTotal(BaseModel):
    category: str
    spent_amount: float
    previous_amount: float


class MonthlyReport(BaseModel):
    month: str
    income_amount: float
    spent_amount: float
    previous_spent_amount: float
    transaction_count: int
    categories: list[CategoryTotal]
