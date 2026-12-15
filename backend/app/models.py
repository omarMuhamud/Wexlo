"""Data model — v0.1 (M0 scaffold).

Money rules baked in from the start:
- All amounts are stored as integer cents (no float rounding on money), as
  BIGINT so Postgres never overflows past $21M.
- Every transaction belongs to an account; every account belongs to a user.
- Goals drive the monthly plan; budgets cap spending by category.
"""

from sqlalchemy import BigInteger, Column, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=True)  # bcrypt; null for pre-login dev users
    currency = Column(String, default="USD")  # USD now; KES support is a Phase 1 extension
    created_at = Column(DateTime, server_default=func.now())

    accounts = relationship("Account", back_populates="user")
    goals = relationship("Goal", back_populates="user")
    budgets = relationship("Budget", back_populates="user")


class Account(Base):
    """A bank/card/loan account, linked via Plaid (sandbox in M0–M3)."""

    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    plaid_account_id = Column(String, nullable=True, unique=True)
    name = Column(String, nullable=False)  # e.g. "Chase Checking"
    type = Column(String, nullable=False)  # checking | savings | credit | investment | loan
    balance_cents = Column(BigInteger, default=0)
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="accounts")
    transactions = relationship("Transaction", back_populates="account")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    plaid_transaction_id = Column(String, nullable=True, unique=True)
    amount_cents = Column(BigInteger, nullable=False)  # negative = money out
    category = Column(String, nullable=True)  # groceries, rent, subscriptions...
    merchant = Column(String, nullable=True)
    date = Column(Date, nullable=False)
    description = Column(Text, nullable=True)
    is_anomaly = Column(Integer, default=0)  # flagged by the anomaly detector
    created_at = Column(DateTime, server_default=func.now())

    account = relationship("Account", back_populates="transactions")


class Goal(Base):
    """A savings/investing goal. The goal engine turns these into a monthly plan."""

    __tablename__ = "goals"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String, nullable=False)  # e.g. "New car"
    kind = Column(String, nullable=False, default="savings")  # savings | investing | debt
    target_cents = Column(BigInteger, nullable=False)
    saved_cents = Column(BigInteger, default=0)
    target_date = Column(Date, nullable=False)
    monthly_cents = Column(BigInteger, nullable=True)  # computed by the goal engine
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="goals")


class Budget(Base):
    __tablename__ = "budgets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    category = Column(String, nullable=False)
    limit_cents = Column(BigInteger, nullable=False)
    month = Column(String, nullable=False)  # "2027-01"
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="budgets")


class InvestmentHolding(Base):
    __tablename__ = "investment_holdings"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    symbol = Column(String, nullable=False)  # e.g. VTI
    shares_cents = Column(BigInteger, nullable=False)  # shares * 100 (fixed-point)
    cost_basis_cents = Column(BigInteger, nullable=False)
    current_value_cents = Column(BigInteger, nullable=True)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class PlaidItem(Base):
    """One linked bank login (a Plaid "Item"). The access token is stored
    encrypted (see app/crypto.py) and never leaves the backend."""

    __tablename__ = "plaid_items"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    item_id = Column(String, nullable=False, unique=True)
    access_token_encrypted = Column(Text, nullable=False)
    institution_name = Column(String, nullable=True)
    transactions_cursor = Column(Text, nullable=True)  # /transactions/sync cursor
    last_synced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class GoalContribution(Base):
    """Money set aside toward a goal (approved by Omar, M2). Wexlo only records
    it; it never moves money. Negative amounts are withdrawals."""

    __tablename__ = "goal_contributions"

    id = Column(Integer, primary_key=True)
    goal_id = Column(Integer, ForeignKey("goals.id", ondelete="CASCADE"), nullable=False, index=True)
    amount_cents = Column(BigInteger, nullable=False)
    date = Column(Date, nullable=False)
    note = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class ChatMessage(Base):
    """AI accountant chat history (approved by Omar, M3). Doubles as the audit
    log of every AI answer: which tool computed the numbers, the math shown,
    whether a model or the rule-based fallback wrote it, and whether the
    grounding check passed."""

    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String, nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    tool = Column(String, nullable=True)  # finance tool that produced the numbers
    tool_args = Column(Text, nullable=True)  # JSON
    math_json = Column(Text, nullable=True)  # JSON list of {label, cents, value}
    source = Column(String, nullable=True)  # model | rules | rules_after_check
    model = Column(String, nullable=True)  # e.g. qwen2.5:7b
    grounded = Column(Integer, nullable=True)  # 0 = model wording had an untraced number and was replaced
    created_at = Column(DateTime, server_default=func.now())
