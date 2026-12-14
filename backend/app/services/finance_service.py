import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (
    Budget,
    ExpenseCategory,
    IncomeCategory,
    Notification,
    RecurringTransaction,
    SavingsContribution,
    SavingsGoal,
    Transaction,
)
from app.utils.validators import parse_iso_date


def _q(val: Decimal | int | float | None) -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def resolve_date_range(
    period: str = "this_month",
    start_date_str: str | None = None,
    end_date_str: str | None = None,
    today: date | None = None,
) -> tuple[date, date, str]:
    ref = today or date.today()
    p = (period or "this_month").strip().lower()

    if p == "today":
        return ref, ref, "today"
    if p == "this_week":
        start = ref - timedelta(days=ref.weekday())
        return start, ref, "this_week"
    if p == "last_month":
        first_this = ref.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        first_prev = last_prev.replace(day=1)
        return first_prev, last_prev, "last_month"
    if p == "this_year":
        return date(ref.year, 1, 1), date(ref.year, 12, 31), "this_year"
    if p == "all":
        return date(2000, 1, 1), date(2099, 12, 31), "all"
    if p == "custom" and start_date_str and end_date_str:
        start = parse_iso_date(start_date_str, "start_date")
        end = parse_iso_date(end_date_str, "end_date")
        if start > end:
            raise ValueError("start_date cannot be after end_date.")
        return start, end, "custom"

    # Default: this_month
    last_day = calendar.monthrange(ref.year, ref.month)[1]
    return date(ref.year, ref.month, 1), date(ref.year, ref.month, last_day), "this_month"


def _create_notification_once(
    user_id: int,
    notification_type: str,
    title: str,
    message: str,
    severity: str,
    dedup_key: str,
) -> bool:
    existing = Notification.query.filter_by(user_id=user_id, dedup_key=dedup_key).first()
    if existing:
        return False
    notif = Notification(
        user_id=user_id,
        notification_type=notification_type,
        title=title,
        message=message,
        severity=severity,
        dedup_key=dedup_key,
    )
    db.session.add(notif)
    try:
        db.session.flush()
        return True
    except IntegrityError:
        db.session.rollback()
        return False


def get_budget_spent(user_id: int, budget: Budget) -> Decimal:
    last_day = calendar.monthrange(budget.year, budget.month)[1]
    start = date(budget.year, budget.month, 1)
    end = date(budget.year, budget.month, last_day)

    query = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.transaction_type == "expense",
        Transaction.transaction_date >= start,
        Transaction.transaction_date <= end,
    )
    if not budget.is_overall:
        query = query.filter(Transaction.category_name == budget.category_name)
    total = query.scalar()
    return _q(total)


def evaluate_budget_alerts_for_period(user_id: int, year: int, month: int, currency_symbol: str = "₹") -> list[dict]:
    budgets = Budget.query.filter_by(user_id=user_id, year=year, month=month).all()
    triggered = []

    for budget in budgets:
        budget_amount = _q(budget.amount)
        if budget_amount <= Decimal("0.00"):
            continue
        spent = get_budget_spent(user_id, budget)
        pct = (spent / budget_amount) * Decimal("100")
        label = "Monthly Overall Budget" if budget.is_overall else f"{budget.category_name} Budget"

        thresholds = [
            (
                Decimal("50"),
                "alert_50_sent",
                "50",
                "info",
                f"50% of {label} Used",
                f"You have spent {currency_symbol}{spent:,.2f} of your {currency_symbol}{budget_amount:,.2f} {label.lower()} ({pct:.1f}%).",
            ),
            (
                Decimal("80"),
                "alert_80_sent",
                "80",
                "warning",
                f"80% of {label} Used",
                f"Heads up: spending reached {currency_symbol}{spent:,.2f} ({pct:.1f}%) of your {currency_symbol}{budget_amount:,.2f} {label.lower()}.",
            ),
            (
                Decimal("100"),
                "alert_100_sent",
                "100",
                "warning",
                f"100% of {label} Reached",
                f"You have reached 100% of your {currency_symbol}{budget_amount:,.2f} {label.lower()} (spent {currency_symbol}{spent:,.2f}).",
            ),
        ]

        for limit_pct, flag_attr, key_suffix, severity, title, msg in thresholds:
            if pct >= limit_pct and not getattr(budget, flag_attr):
                dedup = f"budget:{budget.id}:{year}-{month:02d}:t{key_suffix}"
                if _create_notification_once(user_id, "budget_alert", title, msg, severity, dedup):
                    triggered.append({"budget_id": budget.id, "threshold": key_suffix, "title": title})
                setattr(budget, flag_attr, True)

        if pct > Decimal("100") and not budget.alert_exceeded_sent:
            over = spent - budget_amount
            dedup = f"budget:{budget.id}:{year}-{month:02d}:exceeded"
            title = f"{label} Exceeded!"
            msg = (
                f"Budget exceeded by {currency_symbol}{over:,.2f}. "
                f"Spent {currency_symbol}{spent:,.2f} against {currency_symbol}{budget_amount:,.2f} ({pct:.1f}%)."
            )
            if _create_notification_once(user_id, "budget_alert", title, msg, "danger", dedup):
                triggered.append({"budget_id": budget.id, "threshold": "exceeded", "title": title})
            budget.alert_exceeded_sent = True

    return triggered


def check_unusual_expense_alert(user_id: int, transaction: Transaction, currency_symbol: str = "₹") -> None:
    if transaction.transaction_type != "expense":
        return
    prior = (
        Transaction.query.filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.category_name == transaction.category_name,
            Transaction.id != transaction.id,
        )
        .order_by(Transaction.transaction_date.desc())
        .limit(30)
        .all()
    )
    if len(prior) < 3:
        return
    avg_amt = sum((_q(t.amount) for t in prior), Decimal("0.00")) / Decimal(len(prior))
    tx_amt = _q(transaction.amount)
    if avg_amt > Decimal("0.00") and tx_amt >= avg_amt * Decimal("2.0"):
        dedup = f"unusual:{transaction.id}"
        _create_notification_once(
            user_id=user_id,
            notification_type="unusual_spending",
            title=f"Unusual {transaction.category_name} Expense Detected",
            message=(
                f"'{transaction.title}' ({currency_symbol}{tx_amt:,.2f}) is "
                f"{(tx_amt / avg_amt):.1f}x higher than your historical average of "
                f"{currency_symbol}{avg_amt:,.2f} for {transaction.category_name}."
            ),
            severity="warning",
            dedup_key=dedup,
        )


def calculate_financial_summary(user_id: int, start_date: date, end_date: date) -> dict:
    income_sum = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.transaction_type == "income",
        Transaction.transaction_date >= start_date,
        Transaction.transaction_date <= end_date,
    ).scalar()

    expense_sum = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.transaction_type == "expense",
        Transaction.transaction_date >= start_date,
        Transaction.transaction_date <= end_date,
    ).scalar()

    business_income_sum = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.transaction_type == "income",
        Transaction.transaction_date >= start_date,
        Transaction.transaction_date <= end_date,
        db.or_(Transaction.is_business.is_(True), Transaction.category_name == "Business Revenue"),
    ).scalar()

    business_expense_sum = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.transaction_type == "expense",
        Transaction.transaction_date >= start_date,
        Transaction.transaction_date <= end_date,
        db.or_(
            Transaction.is_business.is_(True),
            Transaction.category_name.in_(["Business Expenses", "Rent", "Electricity"]),
        ),
    ).scalar()

    total_income = _q(income_sum)
    total_expenses = _q(expense_sum)
    net_balance = total_income - total_expenses

    business_revenue = _q(business_income_sum)
    business_expenses = _q(business_expense_sum)
    business_profit = business_revenue - business_expenses

    if total_income > Decimal("0.00"):
        savings_rate = ((net_balance / total_income) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    else:
        savings_rate = Decimal("0.00")

    # Goal savings (all-time goal balances + period contributions)
    total_goal_savings = _q(
        db.session.query(func.coalesce(func.sum(SavingsGoal.saved_amount), 0))
        .filter(SavingsGoal.user_id == user_id)
        .scalar()
    )
    period_goal_contributions = _q(
        db.session.query(func.coalesce(func.sum(SavingsContribution.amount), 0))
        .filter(
            SavingsContribution.user_id == user_id,
            SavingsContribution.contribution_date >= start_date,
            SavingsContribution.contribution_date <= end_date,
        )
        .scalar()
    )

    # Monthly budget for reference month (end_date month/year, or current month if 'all')
    ref_date = date.today() if end_date.year >= 2099 else end_date
    month_budgets = Budget.query.filter_by(user_id=user_id, year=ref_date.year, month=ref_date.month).all()
    overall_budget = next((b for b in month_budgets if b.is_overall), None)

    if overall_budget:
        monthly_budget = _q(overall_budget.amount)
        eligible_spent = get_budget_spent(user_id, overall_budget)
    elif month_budgets:
        monthly_budget = sum((_q(b.amount) for b in month_budgets), Decimal("0.00"))
        cat_names = [b.category_name for b in month_budgets]
        m_start = date(ref_date.year, ref_date.month, 1)
        m_end = date(ref_date.year, ref_date.month, calendar.monthrange(ref_date.year, ref_date.month)[1])
        eligible_spent = _q(
            db.session.query(func.coalesce(func.sum(Transaction.amount), 0))
            .filter(
                Transaction.user_id == user_id,
                Transaction.transaction_type == "expense",
                Transaction.transaction_date >= m_start,
                Transaction.transaction_date <= m_end,
                Transaction.category_name.in_(cat_names),
            )
            .scalar()
        )
    else:
        monthly_budget = Decimal("0.00")
        eligible_spent = Decimal("0.00")

    budget_remaining = monthly_budget - eligible_spent
    budget_utilization = (
        ((eligible_spent / monthly_budget) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if monthly_budget > Decimal("0.00")
        else Decimal("0.00")
    )

    tx_count = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.transaction_date >= start_date,
        Transaction.transaction_date <= end_date,
    ).count()

    return {
        "period": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "budget_month": ref_date.month,
            "budget_year": ref_date.year,
        },
        "total_income": float(total_income),
        "total_income_decimal": f"{total_income:.2f}",
        "total_expenses": float(total_expenses),
        "total_expenses_decimal": f"{total_expenses:.2f}",
        "net_balance": float(net_balance),
        "net_balance_decimal": f"{net_balance:.2f}",
        "remaining_balance": float(net_balance),
        "savings_rate": float(savings_rate),
        "total_savings": float(total_goal_savings),
        "total_savings_decimal": f"{total_goal_savings:.2f}",
        "period_goal_contributions": float(period_goal_contributions),
        "monthly_budget": float(monthly_budget),
        "monthly_budget_decimal": f"{monthly_budget:.2f}",
        "budget_spent": float(eligible_spent),
        "budget_remaining": float(budget_remaining),
        "budget_remaining_decimal": f"{budget_remaining:.2f}",
        "budget_utilization_percent": float(budget_utilization),
        "business_revenue": float(business_revenue),
        "business_expenses": float(business_expenses),
        "business_profit": float(business_profit),
        "transaction_count": tx_count,
    }


def build_dashboard_charts(user_id: int, start_date: date, end_date: date) -> dict:
    # 1. Category-wise expenses in selected range
    cat_rows = (
        db.session.query(Transaction.category_name, func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )
        .group_by(Transaction.category_name)
        .order_by(func.sum(Transaction.amount).desc())
        .all()
    )
    expense_by_category = [
        {"category": row[0], "amount": float(_q(row[1]))}
        for row in cat_rows
    ]

    # Category-wise income in selected range
    inc_cat_rows = (
        db.session.query(Transaction.category_name, func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "income",
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )
        .group_by(Transaction.category_name)
        .order_by(func.sum(Transaction.amount).desc())
        .all()
    )
    income_by_category = [
        {"category": row[0], "amount": float(_q(row[1]))}
        for row in inc_cat_rows
    ]

    # 2. Monthly trends for last 6 months ending at ref_date (or end_date)
    ref = date.today() if end_date.year >= 2099 else end_date
    months = []
    y, m = ref.year, ref.month
    for _ in range(6):
        months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()

    first_month_start = date(months[0][0], months[0][1], 1)
    last_month_end = date(months[-1][0], months[-1][1], calendar.monthrange(months[-1][0], months[-1][1])[1])

    trend_txs = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.transaction_date >= first_month_start,
        Transaction.transaction_date <= last_month_end,
    ).all()

    monthly_buckets = {(yr, mo): {"income": Decimal("0.00"), "expense": Decimal("0.00")} for yr, mo in months}
    for tx in trend_txs:
        key = (tx.transaction_date.year, tx.transaction_date.month)
        if key in monthly_buckets:
            monthly_buckets[key][tx.transaction_type] += _q(tx.amount)

    # Savings growth cumulative over those 6 months
    prior_savings = _q(
        db.session.query(func.coalesce(func.sum(SavingsContribution.amount), 0))
        .filter(
            SavingsContribution.user_id == user_id,
            SavingsContribution.contribution_date < first_month_start,
        )
        .scalar()
    )
    contrib_txs = SavingsContribution.query.filter(
        SavingsContribution.user_id == user_id,
        SavingsContribution.contribution_date >= first_month_start,
        SavingsContribution.contribution_date <= last_month_end,
    ).all()
    contrib_by_month = defaultdict(Decimal)
    for c in contrib_txs:
        contrib_by_month[(c.contribution_date.year, c.contribution_date.month)] += _q(c.amount)

    labels = []
    income_series = []
    expense_series = []
    cash_flow_series = []
    savings_growth_series = []
    running_savings = prior_savings

    for yr, mo in months:
        labels.append(f"{calendar.month_abbr[mo]} {yr}")
        inc = monthly_buckets[(yr, mo)]["income"]
        exp = monthly_buckets[(yr, mo)]["expense"]
        net = inc - exp
        running_savings += contrib_by_month[(yr, mo)]
        income_series.append(float(inc))
        expense_series.append(float(exp))
        cash_flow_series.append(float(net))
        savings_growth_series.append(float(running_savings))

    # If user has savings goals with initial saved_amount without contribution rows, ensure chart reflects current total
    total_goal_saved = _q(
        db.session.query(func.coalesce(func.sum(SavingsGoal.saved_amount), 0))
        .filter(SavingsGoal.user_id == user_id)
        .scalar()
    )
    if savings_growth_series and total_goal_saved > Decimal(str(savings_growth_series[-1])):
        savings_growth_series[-1] = float(total_goal_saved)

    return {
        "monthly_trends": {
            "labels": labels,
            "income": income_series,
            "expenses": expense_series,
            "net_cash_flow": cash_flow_series,
            "savings_growth": savings_growth_series,
        },
        "expense_by_category": expense_by_category,
        "income_by_category": income_by_category,
    }


def get_available_categories(user_id: int, category_type: str) -> list[dict]:
    if category_type == "income":
        rows = (
            IncomeCategory.query.filter(
                IncomeCategory.is_active.is_(True),
                db.or_(IncomeCategory.user_id.is_(None), IncomeCategory.user_id == user_id),
            )
            .order_by(IncomeCategory.is_default.desc(), IncomeCategory.name.asc())
            .all()
        )
    else:
        rows = (
            ExpenseCategory.query.filter(
                ExpenseCategory.is_active.is_(True),
                db.or_(ExpenseCategory.user_id.is_(None), ExpenseCategory.user_id == user_id),
            )
            .order_by(ExpenseCategory.is_default.desc(), ExpenseCategory.name.asc())
            .all()
        )
    return [r.to_dict() for r in rows]


def get_upcoming_bills(user_id: int, limit: int = 5) -> list[dict]:
    items = (
        RecurringTransaction.query.filter_by(user_id=user_id, is_active=True)
        .order_by(RecurringTransaction.next_due_date.asc())
        .limit(limit)
        .all()
    )
    return [item.to_dict() for item in items]


def _advance_due_date(current_due: date, frequency: str) -> date:
    freq = (frequency or "monthly").lower()
    if freq == "daily":
        return current_due + timedelta(days=1)
    if freq == "weekly":
        return current_due + timedelta(days=7)
    if freq == "quarterly":
        m = current_due.month + 3
        y = current_due.year + (m - 1) // 12
        m = ((m - 1) % 12) + 1
        return date(y, m, min(current_due.day, calendar.monthrange(y, m)[1]))
    if freq == "yearly":
        y = current_due.year + 1
        return date(y, current_due.month, min(current_due.day, calendar.monthrange(y, current_due.month)[1]))
    # monthly
    m = current_due.month + 1
    y = current_due.year + (m - 1) // 12
    m = ((m - 1) % 12) + 1
    return date(y, m, min(current_due.day, calendar.monthrange(y, m)[1]))


def process_due_recurring_transactions(user_id: int, today: date | None = None, currency_symbol: str = "₹") -> list[dict]:
    ref = today or date.today()
    due_items = RecurringTransaction.query.filter(
        RecurringTransaction.user_id == user_id,
        RecurringTransaction.is_active.is_(True),
        RecurringTransaction.next_due_date <= ref,
    ).all()

    posted = []
    for item in due_items:
        safety_counter = 0
        while item.next_due_date <= ref and safety_counter < 12:
            safety_counter += 1
            due_dt = item.next_due_date
            ref_code = f"rec:{item.id}:{due_dt.isoformat()}"
            exists = Transaction.query.filter_by(user_id=user_id, reference_code=ref_code).first()
            if not exists:
                is_biz = item.category_name.lower() in {"business revenue", "business expenses", "rent", "electricity"}
                tx = Transaction(
                    user_id=user_id,
                    transaction_type=item.transaction_type,
                    category_name=item.category_name,
                    title=item.title,
                    amount=_q(item.amount),
                    description=item.notes or f"Auto-posted recurring {item.frequency} entry",
                    transaction_date=due_dt,
                    payment_method=item.payment_method,
                    is_business=is_biz,
                    reference_code=ref_code,
                )
                db.session.add(tx)
                db.session.flush()
                if item.transaction_type == "expense":
                    evaluate_budget_alerts_for_period(user_id, due_dt.year, due_dt.month, currency_symbol)
                posted.append(tx.to_dict())
            item.next_due_date = _advance_due_date(due_dt, item.frequency)

    if posted:
        db.session.commit()
    return posted
