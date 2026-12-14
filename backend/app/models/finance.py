from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, Numeric, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.user import TimestampMixin


class Transaction(db.Model, TimestampMixin):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount > 0", name="chk_tx_amount_positive"),
        CheckConstraint("transaction_type IN ('income', 'expense')", name="chk_tx_type_valid"),
        Index("idx_tx_user_date", "user_id", "transaction_date"),
        Index("idx_tx_user_type", "user_id", "transaction_type"),
        Index("idx_tx_user_type_cat", "user_id", "transaction_type", "category_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    income_category_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("income_categories.id", ondelete="SET NULL"), nullable=True)
    expense_category_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("expense_categories.id", ondelete="SET NULL"), nullable=True)
    category_name: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(50), nullable=False, default="Bank Transfer")
    is_business: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reference_code: Mapped[str | None] = mapped_column(String(64), nullable=True)

    user = relationship("User", back_populates="transactions")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "transaction_type": self.transaction_type,
            "income_category_id": self.income_category_id,
            "expense_category_id": self.expense_category_id,
            "category": self.category_name,
            "title": self.title,
            "amount": float(self.amount),
            "amount_decimal": f"{Decimal(self.amount):.2f}",
            "description": self.description or "",
            "date": self.transaction_date.isoformat(),
            "payment_method": self.payment_method,
            "is_business": self.is_business,
            "reference_code": self.reference_code,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Budget(db.Model, TimestampMixin):
    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("amount > 0", name="chk_budget_amount_positive"),
        CheckConstraint("month >= 1 AND month <= 12", name="chk_budget_month"),
        UniqueConstraint("user_id", "category_name", "month", "year", name="uq_budget_user_cat_period"),
        Index("idx_budgets_user_period", "user_id", "year", "month"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expense_category_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("expense_categories.id", ondelete="SET NULL"), nullable=True)
    category_name: Mapped[str] = mapped_column(String(100), nullable=False, default="ALL")
    is_overall: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    alert_50_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    alert_80_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    alert_100_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    alert_exceeded_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    user = relationship("User", back_populates="budgets")

    def to_dict(self, spent: Decimal | None = None) -> dict:
        budget_amt = Decimal(self.amount)
        spent_amt = Decimal(spent) if spent is not None else Decimal("0.00")
        remaining = budget_amt - spent_amt
        pct = float((spent_amt / budget_amt) * Decimal("100")) if budget_amt > 0 else 0.0
        return {
            "id": self.id,
            "user_id": self.user_id,
            "expense_category_id": self.expense_category_id,
            "category": "Monthly Overall" if self.is_overall else self.category_name,
            "category_name": self.category_name,
            "is_overall": self.is_overall,
            "month": self.month,
            "year": self.year,
            "amount": float(budget_amt),
            "amount_decimal": f"{budget_amt:.2f}",
            "spent": float(spent_amt),
            "spent_decimal": f"{spent_amt:.2f}",
            "remaining": float(remaining),
            "remaining_decimal": f"{remaining:.2f}",
            "utilization_percent": round(pct, 2),
            "status": (
                "exceeded" if pct > 100 else
                "limit_reached" if pct >= 100 else
                "warning" if pct >= 80 else
                "notice" if pct >= 50 else
                "healthy"
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class SavingsGoal(db.Model, TimestampMixin):
    __tablename__ = "savings_goals"
    __table_args__ = (
        CheckConstraint("target_amount > 0", name="chk_goal_target_positive"),
        CheckConstraint("saved_amount >= 0", name="chk_goal_saved_non_negative"),
        Index("idx_savings_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    target_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    saved_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False, default=Decimal("0.00"))
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="General")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user = relationship("User", back_populates="savings_goals")
    contributions = relationship("SavingsContribution", back_populates="goal", cascade="all, delete-orphan", order_by="desc(SavingsContribution.contribution_date)")

    def to_dict(self, include_contributions: bool = False) -> dict:
        target = Decimal(self.target_amount)
        saved = Decimal(self.saved_amount)
        remaining = max(Decimal("0.00"), target - saved)
        progress = min(100.0, float((saved / target) * Decimal("100"))) if target > 0 else 0.0
        data = {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "target_amount": float(target),
            "target_amount_decimal": f"{target:.2f}",
            "saved_amount": float(saved),
            "saved_amount_decimal": f"{saved:.2f}",
            "remaining_amount": float(remaining),
            "remaining_amount_decimal": f"{remaining:.2f}",
            "progress_percent": round(progress, 2),
            "target_date": self.target_date.isoformat() if self.target_date else None,
            "category": self.category,
            "status": self.status,
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_contributions:
            data["contributions"] = [c.to_dict() for c in self.contributions]
        return data


class SavingsContribution(db.Model, TimestampMixin):
    __tablename__ = "savings_contributions"
    __table_args__ = (
        CheckConstraint("amount > 0", name="chk_contrib_amount_positive"),
        Index("idx_contrib_goal", "goal_id"),
        Index("idx_contrib_user_date", "user_id", "contribution_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    goal_id: Mapped[int] = mapped_column(Integer, ForeignKey("savings_goals.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    contribution_date: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    goal = relationship("SavingsGoal", back_populates="contributions")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "goal_id": self.goal_id,
            "user_id": self.user_id,
            "amount": float(self.amount),
            "amount_decimal": f"{Decimal(self.amount):.2f}",
            "contribution_date": self.contribution_date.isoformat(),
            "note": self.note or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class RecurringTransaction(db.Model, TimestampMixin):
    __tablename__ = "recurring_transactions"
    __table_args__ = (
        CheckConstraint("amount > 0", name="chk_rec_amount_positive"),
        Index("idx_recurring_user_due", "user_id", "is_active", "next_due_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    category_name: Mapped[str] = mapped_column(String(100), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    frequency: Mapped[str] = mapped_column(String(30), nullable=False, default="monthly")
    next_due_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(50), nullable=False, default="Auto Debit")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    user = relationship("User", back_populates="recurring_transactions")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "transaction_type": self.transaction_type,
            "title": self.title,
            "category": self.category_name,
            "amount": float(self.amount),
            "amount_decimal": f"{Decimal(self.amount):.2f}",
            "frequency": self.frequency,
            "next_due_date": self.next_due_date.isoformat(),
            "payment_method": self.payment_method,
            "is_active": self.is_active,
            "notes": self.notes or "",
        }
