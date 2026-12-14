from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db
from app.models.user import TimestampMixin


class IncomeCategory(db.Model, TimestampMixin):
    __tablename__ = "income_categories"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_income_cat_user_name"),
        Index("idx_income_cat_active", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    icon: Mapped[str] = mapped_column(String(50), nullable=False, default="bi-cash-stack")
    color: Mapped[str] = mapped_column(String(20), nullable=False, default="#10B981")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "icon": self.icon,
            "color": self.color,
            "is_default": self.is_default,
            "is_active": self.is_active,
            "type": "income",
        }


class ExpenseCategory(db.Model, TimestampMixin):
    __tablename__ = "expense_categories"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_expense_cat_user_name"),
        Index("idx_expense_cat_active", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    icon: Mapped[str] = mapped_column(String(50), nullable=False, default="bi-receipt")
    color: Mapped[str] = mapped_column(String(20), nullable=False, default="#EF4444")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_business_expense: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "icon": self.icon,
            "color": self.color,
            "is_default": self.is_default,
            "is_business_expense": self.is_business_expense,
            "is_active": self.is_active,
            "type": "expense",
        }
