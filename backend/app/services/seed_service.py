import calendar
import os
from datetime import date, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import (
    Budget,
    ExpenseCategory,
    IncomeCategory,
    RecurringTransaction,
    Role,
    SavingsContribution,
    SavingsGoal,
    Transaction,
    User,
    UserSetting,
)
from app.services.auth_service import ensure_default_roles, hash_password
from app.services.finance_service import evaluate_budget_alerts_for_period


DEFAULT_INCOME_CATEGORIES = [
    ("Salary", "bi-briefcase", "#0F766E"),
    ("Business Revenue", "bi-shop", "#1D4ED8"),
    ("Freelancing", "bi-laptop", "#0284C7"),
    ("Investments", "bi-graph-up-arrow", "#16A34A"),
    ("Other Income", "bi-cash-coin", "#65A30D"),
]

DEFAULT_EXPENSE_CATEGORIES = [
    ("Food", "bi-cup-hot", "#F59E0B", False),
    ("Shopping", "bi-bag", "#EC4899", False),
    ("Transportation", "bi-car-front", "#6366F1", False),
    ("Rent", "bi-house-door", "#0EA5E9", True),
    ("Electricity", "bi-lightning-charge", "#EAB308", True),
    ("Education", "bi-mortarboard", "#8B5CF6", False),
    ("Healthcare", "bi-heart-pulse", "#EF4444", False),
    ("Entertainment", "bi-film", "#F97316", False),
    ("Business Expenses", "bi-building", "#1E3A8A", True),
    ("Other", "bi-three-dots", "#64748B", False),
]


def seed_reference_data() -> None:
    ensure_default_roles()

    for name, icon, color in DEFAULT_INCOME_CATEGORIES:
        exists = IncomeCategory.query.filter(IncomeCategory.user_id.is_(None), IncomeCategory.name == name).first()
        if not exists:
            db.session.add(
                IncomeCategory(user_id=None, name=name, icon=icon, color=color, is_default=True, is_active=True)
            )

    for name, icon, color, is_biz in DEFAULT_EXPENSE_CATEGORIES:
        exists = ExpenseCategory.query.filter(ExpenseCategory.user_id.is_(None), ExpenseCategory.name == name).first()
        if not exists:
            db.session.add(
                ExpenseCategory(
                    user_id=None,
                    name=name,
                    icon=icon,
                    color=color,
                    is_default=True,
                    is_business_expense=is_biz,
                    is_active=True,
                )
            )

    db.session.commit()


def ensure_admin_account(
    email: str | None = None,
    password: str | None = None,
    full_name: str | None = None,
) -> User | None:
    admin_email = (email or os.getenv("ADMIN_EMAIL", "admin@finpulse.app")).strip().lower()
    admin_password = password or os.getenv("ADMIN_PASSWORD", "")
    admin_name = (full_name or os.getenv("ADMIN_NAME", "Platform Administrator")).strip()

    if not admin_password:
        return None

    roles = ensure_default_roles()
    existing = User.query.filter(db.func.lower(User.email) == admin_email).first()
    if existing:
        return existing

    admin = User(
        role_id=roles["admin"].id,
        full_name=admin_name,
        email=admin_email,
        password_hash=hash_password(admin_password),
        account_type="business_owner",
        is_active=True,
        is_demo=False,
    )
    db.session.add(admin)
    db.session.flush()
    db.session.add(UserSetting(user_id=admin.id))
    db.session.commit()
    return admin


def _prev_month(year: int, month: int, offset: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) - offset
    return total // 12, (total % 12) + 1


def seed_demo_business_owner(demo_password: str | None = None) -> User:
    seed_reference_data()
    roles = ensure_default_roles()
    demo_email = "demo@finpulse.app"

    existing = User.query.filter_by(email=demo_email).first()
    if existing:
        return existing

    pwd = demo_password or os.getenv("DEMO_USER_PASSWORD", "DemoOwner!2026")
    user = User(
        role_id=roles["user"].id,
        full_name="Demo Business Owner",
        email=demo_email,
        password_hash=hash_password(pwd),
        account_type="business_owner",
        phone="+91-9876543210",
        is_active=True,
        is_demo=True,
    )
    db.session.add(user)
    db.session.flush()
    db.session.add(
        UserSetting(
            user_id=user.id,
            currency_code="INR",
            currency_symbol="₹",
            theme="light",
            monthly_income_target=Decimal("50000.00"),
        )
    )

    today = date.today()
    cur_y, cur_m = today.year, today.month

    inc_cats = {c.name: c.id for c in IncomeCategory.query.filter(IncomeCategory.user_id.is_(None)).all()}
    exp_cats = {c.name: c.id for c in ExpenseCategory.query.filter(ExpenseCategory.user_id.is_(None)).all()}

    def safe_day(yr: int, mo: int, d: int) -> date:
        max_d = calendar.monthrange(yr, mo)[1]
        return date(yr, mo, min(d, max_d))

    # Current month exact specification:
    # Income: Sales ₹40,000 + Other income ₹10,000 = ₹50,000
    # Expenses: Rent ₹10,000 + Electricity ₹3,000 + Food ₹5,000 + Transportation ₹2,000 + Other ₹10,000 = ₹30,000
    # Net Balance = ₹20,000 | Savings Rate = 40%
    current_month_txs = [
        ("income", "Business Revenue", "Monthly Store & Online Sales", Decimal("40000.00"), safe_day(cur_y, cur_m, 2), "Bank Transfer", True),
        ("income", "Other Income", "Consulting & Affiliate Commission", Decimal("10000.00"), safe_day(cur_y, cur_m, 4), "UPI", False),
        ("expense", "Rent", "Shop & Office Monthly Rent", Decimal("10000.00"), safe_day(cur_y, cur_m, 1), "Bank Transfer", True),
        ("expense", "Electricity", "Commercial & Home Electricity Bill", Decimal("3000.00"), safe_day(cur_y, cur_m, 3), "Auto Debit", True),
        ("expense", "Food", "Groceries & Team Lunches", Decimal("5000.00"), safe_day(cur_y, cur_m, 5), "UPI", False),
        ("expense", "Transportation", "Fuel & Local Logistics", Decimal("2000.00"), safe_day(cur_y, cur_m, 6), "Debit Card", False),
        ("expense", "Other", "Inventory Packaging & Miscellaneous", Decimal("10000.00"), safe_day(cur_y, cur_m, 7), "Bank Transfer", True),
    ]

    # Prior 3 months realistic history for trends & AI forecasting
    historical_templates = [
        (1, "income", "Business Revenue", "Store Sales - Prior Month", Decimal("38000.00"), "Bank Transfer", True),
        (1, "income", "Other Income", "Vendor Rebate", Decimal("7000.00"), "Bank Transfer", False),
        (1, "expense", "Rent", "Shop & Office Rent", Decimal("10000.00"), "Bank Transfer", True),
        (1, "expense", "Electricity", "Electricity Utility", Decimal("2800.00"), "Auto Debit", True),
        (1, "expense", "Food", "Groceries & Meals", Decimal("4600.00"), "UPI", False),
        (1, "expense", "Transportation", "Fuel & Delivery", Decimal("2100.00"), "UPI", False),
        (1, "expense", "Other", "Supplies & Maintenance", Decimal("8500.00"), "Debit Card", True),
        (2, "income", "Business Revenue", "Store Sales - 2 Months Ago", Decimal("36000.00"), "Bank Transfer", True),
        (2, "income", "Freelancing", "Weekend Advisory", Decimal("6000.00"), "UPI", False),
        (2, "expense", "Rent", "Shop & Office Rent", Decimal("10000.00"), "Bank Transfer", True),
        (2, "expense", "Electricity", "Electricity Utility", Decimal("2600.00"), "Auto Debit", True),
        (2, "expense", "Food", "Groceries & Meals", Decimal("4300.00"), "UPI", False),
        (2, "expense", "Transportation", "Commute & Fuel", Decimal("1900.00"), "Cash", False),
        (2, "expense", "Shopping", "Office Furniture", Decimal("7200.00"), "Credit Card", True),
        (3, "income", "Business Revenue", "Store Sales - 3 Months Ago", Decimal("34000.00"), "Bank Transfer", True),
        (3, "expense", "Rent", "Shop & Office Rent", Decimal("10000.00"), "Bank Transfer", True),
        (3, "expense", "Electricity", "Electricity Utility", Decimal("2500.00"), "Auto Debit", True),
        (3, "expense", "Food", "Groceries & Meals", Decimal("4100.00"), "UPI", False),
        (3, "expense", "Other", "General Supplies", Decimal("6400.00"), "Cash", False),
    ]

    for ttype, cat, title, amt, tx_date, method, is_biz in current_month_txs:
        db.session.add(
            Transaction(
                user_id=user.id,
                transaction_type=ttype,
                income_category_id=inc_cats.get(cat) if ttype == "income" else None,
                expense_category_id=exp_cats.get(cat) if ttype == "expense" else None,
                category_name=cat,
                title=title,
                amount=amt,
                description=f"Sample {ttype} record: {title}",
                transaction_date=tx_date,
                payment_method=method,
                is_business=is_biz,
            )
        )

    for offset, ttype, cat, title, amt, method, is_biz in historical_templates:
        yr, mo = _prev_month(cur_y, cur_m, offset)
        db.session.add(
            Transaction(
                user_id=user.id,
                transaction_type=ttype,
                income_category_id=inc_cats.get(cat) if ttype == "income" else None,
                expense_category_id=exp_cats.get(cat) if ttype == "expense" else None,
                category_name=cat,
                title=title,
                amount=amt,
                description="Historical sample record",
                transaction_date=safe_day(yr, mo, 10),
                payment_method=method,
                is_business=is_biz,
            )
        )

    # Budgets for current month
    db.session.add(
        Budget(
            user_id=user.id,
            category_name="ALL",
            is_overall=True,
            month=cur_m,
            year=cur_y,
            amount=Decimal("35000.00"),
        )
    )
    db.session.add(
        Budget(
            user_id=user.id,
            expense_category_id=exp_cats.get("Food"),
            category_name="Food",
            is_overall=False,
            month=cur_m,
            year=cur_y,
            amount=Decimal("6000.00"),
        )
    )

    # Savings Goal: Buy a Laptop (Target ₹60,000, Saved ₹25,000, Remaining ₹35,000)
    goal = SavingsGoal(
        user_id=user.id,
        title="Buy a Laptop",
        target_amount=Decimal("60000.00"),
        saved_amount=Decimal("25000.00"),
        target_date=today + timedelta(days=120),
        category="Equipment",
        status="active",
        notes="Business workstation upgrade",
    )
    db.session.add(goal)
    db.session.flush()

    for offset, amt, note in [(2, Decimal("10000.00"), "Initial reserve"), (1, Decimal("8000.00"), "Monthly transfer"), (0, Decimal("7000.00"), "Current month deposit")]:
        yr, mo = _prev_month(cur_y, cur_m, offset)
        db.session.add(
            SavingsContribution(
                goal_id=goal.id,
                user_id=user.id,
                amount=amt,
                contribution_date=safe_day(yr, mo, 12),
                note=note,
            )
        )

    # Upcoming Bills (Recurring)
    db.session.add(
        RecurringTransaction(
            user_id=user.id,
            transaction_type="expense",
            title="Shop Internet & Fiber",
            category_name="Business Expenses",
            amount=Decimal("1200.00"),
            frequency="monthly",
            next_due_date=today + timedelta(days=5),
            payment_method="Auto Debit",
        )
    )
    db.session.add(
        RecurringTransaction(
            user_id=user.id,
            transaction_type="expense",
            title="Cloud Accounting Subscription",
            category_name="Business Expenses",
            amount=Decimal("899.00"),
            frequency="monthly",
            next_due_date=today + timedelta(days=12),
            payment_method="Credit Card",
        )
    )

    db.session.flush()
    evaluate_budget_alerts_for_period(user.id, cur_y, cur_m, "₹")
    db.session.commit()
    return user
