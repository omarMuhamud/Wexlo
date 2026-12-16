"""Data model — v0.1 (M0 scaffold).

Money rules baked in from the start:
- All amounts are stored as integer cents (no float rounding on money), as
  BIGINT so Postgres never overflows past $21M.
- Every transaction belongs to an account; every account belongs to a user.
- Goals drive the monthly plan; budgets cap spending by category.
"""

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=True)  # bcrypt; null for pre-login dev users
    # staff logins: Kenyan mobile number (2547XXXXXXXX) + a PIN (bcrypt in password_hash)
    phone = Column(String, unique=True, nullable=True, index=True)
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
    # ISO code. KES by default (most users are in Kenya); Plaid accounts take Plaid's code (USD).
    currency = Column(String(3), nullable=False, default="KES", server_default="KES")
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


# ============================================================================
# Wexlo Business (Phase 2). Approved by Omar 2026-12-15.
# A double-entry ledger per business: every shilling sits in an account, and
# every journal entry balances (debits == credits), so profit, cash flow and
# "what the business is worth" are computed, never guessed.
# ============================================================================


class Business(Base):
    __tablename__ = "businesses"

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    kra_pin = Column(String, nullable=True)
    currency = Column(String, nullable=False, default="KES")
    # how the shop records sales: close (one count at closing) | quick (tap each sale) | stock (sales + stock)
    sales_mode = Column(String, nullable=False, server_default="close", default="close")
    created_at = Column(DateTime, server_default=func.now())


class BusinessMember(Base):
    """Who can use a business: the owner, and staff who record cash counts."""

    __tablename__ = "business_members"
    __table_args__ = (UniqueConstraint("business_id", "user_id"),)

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String, nullable=False, default="staff")  # owner | staff
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)  # the pay record it belongs to
    created_at = Column(DateTime, server_default=func.now())


class LedgerAccount(Base):
    """Chart of accounts. Seeded with a Kenyan small-business chart."""

    __tablename__ = "ledger_accounts"
    __table_args__ = (UniqueConstraint("business_id", "code"),)

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    code = Column(String, nullable=False)  # "1010"
    name = Column(String, nullable=False)  # "M-Pesa Till"
    type = Column(String, nullable=False)  # asset | liability | equity | income | expense
    is_system = Column(Boolean, nullable=False, default=False)  # seeded; can't be deleted
    created_at = Column(DateTime, server_default=func.now())


class Counterparty(Base):
    """A customer, supplier or staff member the business deals with."""

    __tablename__ = "counterparties"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    # customer | supplier | staff | family | chama | lender | own | other
    kind = Column(String, nullable=False, default="other")
    kra_pin = Column(String, nullable=True)
    # Wexlo Shield: the sender's name as M-Pesa writes it (lower case), so money from them is sorted the same way next time
    match_key = Column(String, nullable=True, index=True)
    created_at = Column(DateTime, server_default=func.now())


class StatementImport(Base):
    """One uploaded statement (shared by the personal and business apps).
    The file itself is never stored; only what was read from it."""

    __tablename__ = "statement_imports"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    provider = Column(String, nullable=False, default="mpesa")
    format = Column(String, nullable=False)  # pdf | csv | xlsx
    file_hash = Column(String, nullable=False)  # sha256, to spot the same file twice
    period_start = Column(Date, nullable=True)
    period_end = Column(Date, nullable=True)
    row_count = Column(Integer, nullable=False, default=0)
    imported_count = Column(Integer, nullable=False, default=0)
    duplicate_count = Column(Integer, nullable=False, default=0)
    skipped_count = Column(Integer, nullable=False, default=0)
    # the real M-Pesa balance before the first and after the last row (from the statement itself)
    opening_balance_cents = Column(BigInteger, nullable=True)
    closing_balance_cents = Column(BigInteger, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class JournalEntry(Base):
    __tablename__ = "journal_entries"
    __table_args__ = (UniqueConstraint("business_id", "source_ref"),)

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    memo = Column(Text, nullable=True)
    source = Column(String, nullable=False, default="manual")  # manual | statement | invoice | bill | cash_count
    source_ref = Column(String, nullable=True)  # e.g. M-Pesa receipt "TLF9K2M4QZ:T"; unique per business
    import_id = Column(Integer, ForeignKey("statement_imports.id"), nullable=True, index=True)
    counterparty_id = Column(Integer, ForeignKey("counterparties.id"), nullable=True)
    # Wexlo Shield: who decided what money in was (pos | auto | sender | owner), and the owner's own words.
    # The statement line itself stays in memo, untouched, so the label and the original sit side by side.
    sorted_by = Column(String, nullable=True)
    owner_note = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    lines = relationship("JournalLine", back_populates="entry", cascade="all, delete-orphan")


class JournalLine(Base):
    __tablename__ = "journal_lines"
    __table_args__ = (
        CheckConstraint("debit_cents >= 0 AND credit_cents >= 0", name="ck_line_non_negative"),
        CheckConstraint("(debit_cents = 0) <> (credit_cents = 0)", name="ck_line_one_side"),
    )

    id = Column(Integer, primary_key=True)
    entry_id = Column(Integer, ForeignKey("journal_entries.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(Integer, ForeignKey("ledger_accounts.id"), nullable=False, index=True)
    debit_cents = Column(BigInteger, nullable=False, default=0)
    credit_cents = Column(BigInteger, nullable=False, default=0)

    entry = relationship("JournalEntry", back_populates="lines")


class CategoryRule(Base):
    """'Details containing NAIVAS go to Stock purchases': learned from the owner's corrections."""

    __tablename__ = "category_rules"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    match_text = Column(String, nullable=False)  # case-insensitive substring of the statement details
    account_id = Column(Integer, ForeignKey("ledger_accounts.id"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class Staff(Base):
    """Someone the business pays. Basic pay tracking only (statutory payroll comes later)."""

    __tablename__ = "staff"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    pay_cents = Column(BigInteger, nullable=False)  # agreed pay per period
    pay_period = Column(String, nullable=False, default="monthly")  # monthly | weekly | daily
    pay_day = Column(Integer, nullable=True)  # day of month (monthly) or weekday 0-6 (weekly)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, server_default=func.now())


class PayRecord(Base):
    """A salary payment or a salary advance. Each one is also a journal entry, so the books
    and the pay history always agree. Advances are owed back and come off the next salary."""

    __tablename__ = "pay_records"
    __table_args__ = (CheckConstraint("amount_cents > 0", name="ck_pay_positive"),)

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(Date, nullable=False)
    kind = Column(String, nullable=False)  # salary | advance
    amount_cents = Column(BigInteger, nullable=False)  # salary: gross for the period; advance: amount given
    advance_deducted_cents = Column(BigInteger, nullable=False, default=0)  # salary only: advances taken back
    method = Column(String, nullable=False, default="mpesa")  # mpesa | cash | statement (already in an upload)
    entry_id = Column(Integer, ForeignKey("journal_entries.id", ondelete="SET NULL"), nullable=True)
    note = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class CashCount(Base):
    """Cash physically counted at the end of a shift, compared with expected cash
    to surface gaps worth a look (never presented as an accusation)."""

    __tablename__ = "cash_counts"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    shift = Column(String, nullable=True)  # "morning", "evening", ...
    staff_member_id = Column(Integer, ForeignKey("business_members.id"), nullable=True)
    counted_cents = Column(BigInteger, nullable=False)
    note = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class Asset(Base):
    """Assets and debts register: stock, equipment, supplier credit, loans.
    Debt kinds (loan, supplier_credit) count against the business's worth."""

    __tablename__ = "assets"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String, nullable=False)  # stock | equipment | vehicle | property | other | loan | supplier_credit
    description = Column(String, nullable=False)
    value_cents = Column(BigInteger, nullable=False)
    as_of = Column(Date, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class Item(Base):
    """Something the shop sells. Learned as it is used: the last selling price and the latest
    cost per unit (landed cost for imports) are remembered so nobody types them twice.
    Stock is not stored here: it is the sum of the item's stock moves."""

    __tablename__ = "items"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    unit = Column(String, nullable=False, default="piece")  # piece | kg | litre | bag | ...
    price_cents = Column(BigInteger, nullable=True)  # selling price per unit, last used
    cost_cents = Column(BigInteger, nullable=True)  # cost per unit, latest restock (landed)
    pack_name = Column(String, nullable=True)  # carton, bale, crate ...
    pack_size = Column(Integer, nullable=True)  # units in one pack
    pack_price_cents = Column(BigInteger, nullable=True)  # selling price for a whole pack
    track_stock = Column(Boolean, nullable=False, default=False)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, server_default=func.now())


class Sale(Base):
    """One sale from the POS (or a day's total). Its money is a journal entry; credit sales
    are tagged with the customer so they land in the debtors book."""

    __tablename__ = "sales"
    __table_args__ = (CheckConstraint("total_cents > 0", name="ck_sale_positive"),)

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    method = Column(String, nullable=False)  # mpesa | cash | credit | bank
    total_cents = Column(BigInteger, nullable=False)
    customer_id = Column(Integer, ForeignKey("counterparties.id"), nullable=True)
    entry_id = Column(Integer, ForeignKey("journal_entries.id", ondelete="SET NULL"), nullable=True)
    note = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    lines = relationship("SaleLine", cascade="all, delete-orphan", order_by="SaleLine.id")


class SaleLine(Base):
    __tablename__ = "sale_lines"

    id = Column(Integer, primary_key=True)
    sale_id = Column(Integer, ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=True)
    name = Column(String, nullable=False)
    qty_milli = Column(BigInteger, nullable=False)  # quantity x 1000 (half a kilo = 500)
    unit_price_cents = Column(BigInteger, nullable=False)
    total_cents = Column(BigInteger, nullable=False)


class StockMove(Base):
    """Stock in or out of one item: restock (+), sale (-), count correction (+/-), loss (-).
    The current stock of an item is the sum of its moves."""

    __tablename__ = "stock_moves"

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(Date, nullable=False)
    kind = Column(String, nullable=False)  # restock | sale | count | loss
    qty_milli = Column(BigInteger, nullable=False)  # signed, quantity x 1000
    unit_cost_cents = Column(BigInteger, nullable=True)  # restocks: cost per unit
    sale_id = Column(Integer, ForeignKey("sales.id", ondelete="CASCADE"), nullable=True)
    entry_id = Column(Integer, ForeignKey("journal_entries.id", ondelete="SET NULL"), nullable=True)
    supplier_id = Column(Integer, ForeignKey("counterparties.id"), nullable=True)
    note = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
