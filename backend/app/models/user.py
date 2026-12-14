from datetime import datetime, timezone
from decimal import Decimal

from flask_login import UserMixin
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class Role(db.Model, TimestampMixin):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    users = relationship("User", back_populates="role", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
        }


class User(db.Model, UserMixin, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (
        Index("idx_users_role_id", "role_id"),
        Index("idx_users_is_active", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(Integer, ForeignKey("roles.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    account_type: Mapped[str] = mapped_column(String(50), nullable=False, default="personal")
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    role = relationship("Role", back_populates="users")
    settings = relationship("UserSetting", back_populates="user", uselist=False, cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    budgets = relationship("Budget", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    savings_goals = relationship("SavingsGoal", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    ai_insights = relationship("AIInsight", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    recurring_transactions = relationship("RecurringTransaction", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    reset_tokens = relationship("PasswordResetToken", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")

    @property
    def is_admin(self) -> bool:
        return bool(self.role and self.role.name == "admin")

    def get_id(self) -> str:
        return str(self.id)

    def to_dict(self, include_stats: bool = False) -> dict:
        data = {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role.name if self.role else "user",
            "account_type": self.account_type,
            "phone": self.phone,
            "is_active": self.is_active,
            "is_demo": self.is_demo,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "settings": self.settings.to_dict() if self.settings else None,
        }
        if include_stats:
            data["transaction_count"] = self.transactions.count()
        return data


class UserSetting(db.Model, TimestampMixin):
    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    currency_symbol: Mapped[str] = mapped_column(String(10), nullable=False, default="₹")
    theme: Mapped[str] = mapped_column(String(20), nullable=False, default="light")
    monthly_income_target: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False, default=Decimal("0.00"))
    email_alerts_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    budget_alerts_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ai_insights_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    user = relationship("User", back_populates="settings")

    def to_dict(self) -> dict:
        return {
            "currency_code": self.currency_code,
            "currency_symbol": self.currency_symbol,
            "theme": self.theme,
            "monthly_income_target": str(self.monthly_income_target or Decimal("0.00")),
            "email_alerts_enabled": self.email_alerts_enabled,
            "budget_alerts_enabled": self.budget_alerts_enabled,
            "ai_insights_enabled": self.ai_insights_enabled,
        }


class PasswordResetToken(db.Model, TimestampMixin):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        Index("idx_prt_user_id", "user_id"),
        Index("idx_prt_expires_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user = relationship("User", back_populates="reset_tokens")
