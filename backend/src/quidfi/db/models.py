from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from quidfi.db.base import Base, HouseholdScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


# ── Enums ─────────────────────────────────────────────────────────────────────

class HouseholdRole(str, enum.Enum):
    owner = "owner"
    member = "member"
    viewer = "viewer"


class AccountType(str, enum.Enum):
    checking = "checking"
    savings = "savings"
    credit_card = "credit_card"
    loan = "loan"
    mortgage = "mortgage"
    investment = "investment"
    cash = "cash"
    other = "other"


class CategoryType(str, enum.Enum):
    income = "income"
    expense = "expense"
    transfer = "transfer"


class RolloverBehavior(str, enum.Enum):
    carry_positive = "carry_positive"
    carry_negative = "carry_negative"
    reset = "reset"


class CategorySource(str, enum.Enum):
    rule = "rule"
    history = "history"
    ai = "ai"
    ai_web = "ai_web"
    manual = "manual"


class AuditAction(str, enum.Enum):
    create = "create"
    update = "update"
    delete = "delete"


# ── Phase 0: Auth & Household ─────────────────────────────────────────────────

class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    totp_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    memberships: Mapped[list[HouseholdMember]] = relationship(
        "HouseholdMember", back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<User {self.email}>"


class Household(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "households"

    name: Mapped[str] = mapped_column(String(255), nullable=False)

    members: Mapped[list[HouseholdMember]] = relationship(
        "HouseholdMember", back_populates="household", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Household {self.name}>"


class HouseholdMember(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "household_members"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    role: Mapped[HouseholdRole] = mapped_column(
        Enum(HouseholdRole, name="household_role"),
        nullable=False, default=HouseholdRole.member,
    )

    household: Mapped[Household] = relationship("Household", back_populates="members")
    user: Mapped[User] = relationship("User", back_populates="memberships")

    def __repr__(self) -> str:
        return f"<HouseholdMember user={self.user_id} household={self.household_id}>"


class PasswordResetToken(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "password_reset_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False,
    )


# ── Phase 1: Accounts & Transactions ─────────────────────────────────────────

class Account(HouseholdScopedMixin, Base):
    __tablename__ = "accounts"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[AccountType] = mapped_column(
        Enum(AccountType, name="account_type"), nullable=False,
    )
    subtype: Mapped[str | None] = mapped_column(String(100), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    institution: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    include_in_net_worth: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    plaid_account_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reconciled_balance: Mapped[object | None] = mapped_column(Numeric(19, 4), nullable=True)

    transactions: Mapped[list[Transaction]] = relationship(
        "Transaction", back_populates="account",
    )

    def __repr__(self) -> str:
        return f"<Account {self.name}>"


class Category(HouseholdScopedMixin, Base):
    __tablename__ = "categories"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    group_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    type: Mapped[CategoryType] = mapped_column(
        Enum(CategoryType, name="category_type"), nullable=False, default=CategoryType.expense,
    )
    rollover_behavior: Mapped[RolloverBehavior] = mapped_column(
        Enum(RolloverBehavior, name="rollover_behavior"),
        nullable=False, default=RolloverBehavior.reset,
    )
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    def __repr__(self) -> str:
        return f"<Category {self.name}>"


class ImportBatch(HouseholdScopedMixin, Base):
    __tablename__ = "import_batches"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False,
    )
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    account: Mapped[Account] = relationship("Account")
    transactions: Mapped[list[Transaction]] = relationship(
        "Transaction", back_populates="import_batch",
    )

    def __repr__(self) -> str:
        return f"<ImportBatch {self.filename}>"


class Transaction(HouseholdScopedMixin, Base):
    __tablename__ = "transactions"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount: Mapped[object] = mapped_column(Numeric(19, 4), nullable=False)
    payee: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    memo: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    cleared: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reconciled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    category_source: Mapped[str | None] = mapped_column(
        Enum(CategorySource, name="category_source"), nullable=True,
    )
    import_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    transfer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )

    account: Mapped[Account] = relationship("Account", back_populates="transactions")
    category: Mapped[Category | None] = relationship("Category")
    splits: Mapped[list[Split]] = relationship(
        "Split", back_populates="transaction", cascade="all, delete-orphan",
    )
    import_batch: Mapped[ImportBatch | None] = relationship(
        "ImportBatch", back_populates="transactions",
    )

    __table_args__ = (
        Index("ix_transactions_household_date", "household_id", "date"),
        Index("ix_transactions_import_hash", "import_hash"),
    )

    def __repr__(self) -> str:
        return f"<Transaction {self.date} {self.amount} {self.payee}>"


class Split(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "splits"

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("transactions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    amount: Mapped[object] = mapped_column(Numeric(19, 4), nullable=False)
    memo: Mapped[str] = mapped_column(Text, nullable=False, default="")

    transaction: Mapped[Transaction] = relationship("Transaction", back_populates="splits")
    category: Mapped[Category | None] = relationship("Category")

    def __repr__(self) -> str:
        return f"<Split {self.amount}>"


class BudgetEntry(HouseholdScopedMixin, Base):
    __tablename__ = "budget_entries"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("categories.id", ondelete="CASCADE"),
        nullable=False,
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    budgeted_amount: Mapped[object] = mapped_column(Numeric(19, 4), nullable=False, default=0)

    category: Mapped[Category] = relationship("Category")

    __table_args__ = (
        UniqueConstraint("household_id", "category_id", "year", "month",
                         name="uq_budget_entries_hh_cat_period"),
    )

    def __repr__(self) -> str:
        return f"<BudgetEntry {self.year}-{self.month} cat={self.category_id}>"


class Rule(HouseholdScopedMixin, Base):
    __tablename__ = "rules"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    match_payee_regex: Mapped[str | None] = mapped_column(Text, nullable=True)
    match_amount_min: Mapped[object | None] = mapped_column(Numeric(19, 4), nullable=True)
    match_amount_max: Mapped[object | None] = mapped_column(Numeric(19, 4), nullable=True)
    match_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True,
    )
    action_category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True,
    )
    action_payee: Mapped[str | None] = mapped_column(String(255), nullable=True)
    action_tags: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default=text("'{}'"),
    )

    def __repr__(self) -> str:
        return f"<Rule {self.name}>"


class DismissedSubscription(HouseholdScopedMixin, Base):
    __tablename__ = "dismissed_subscriptions"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    payee: Mapped[str] = mapped_column(String(255), nullable=False)

    __table_args__ = (
        UniqueConstraint("household_id", "payee", name="uq_dismissed_subscriptions_hh_payee"),
    )

    def __repr__(self) -> str:
        return f"<DismissedSubscription {self.payee}>"


class SavingsGoal(HouseholdScopedMixin, Base):
    __tablename__ = "savings_goals"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    target_amount: Mapped[object] = mapped_column(Numeric(19, 4), nullable=False)
    current_amount: Mapped[object] = mapped_column(Numeric(19, 4), nullable=False, default=0)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#6366f1")
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"),
        nullable=True,
    )

    def __repr__(self) -> str:
        return f"<SavingsGoal {self.name}>"


class AuditLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "audit_logs"

    household_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("households.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    table_name: Mapped[str] = mapped_column(String(100), nullable=False)
    row_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    action: Mapped[AuditAction] = mapped_column(
        Enum(AuditAction, name="audit_action"), nullable=False,
    )
    old_values: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    new_values: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
        nullable=False, index=True,
    )

    __table_args__ = (
        Index("ix_audit_logs_household_at", "household_id", "at"),
    )

    def __repr__(self) -> str:
        return f"<AuditLog {self.table_name} {self.action}>"
