from datetime import date

from flask import Blueprint, request
from flask_login import current_user

from app.models import Budget, Notification, SavingsGoal, Transaction
from app.services.ai_service import analyze_spending_and_anomalies, generate_monthly_summary
from app.services.finance_service import (
    build_dashboard_charts,
    calculate_financial_summary,
    get_budget_spent,
    get_upcoming_bills,
    process_due_recurring_transactions,
    resolve_date_range,
)
from app.utils.decorators import active_user_required
from app.utils.responses import error_response, success_response

dashboard_api_bp = Blueprint("dashboard_api", __name__, url_prefix="/api/dashboard")


@dashboard_api_bp.get("/summary")
@active_user_required
def get_summary():
    period = request.args.get("period", "this_month")
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")
    try:
        start_date, end_date, resolved_period = resolve_date_range(period, start_str, end_str)
    except ValueError as exc:
        return error_response(str(exc), 400)

    sym = current_user.settings.currency_symbol if current_user.settings else "₹"
    process_due_recurring_transactions(current_user.id, currency_symbol=sym)

    summary = calculate_financial_summary(current_user.id, start_date, end_date)
    summary["period"]["filter"] = resolved_period

    recent_transactions = [
        t.to_dict()
        for t in Transaction.query.filter_by(user_id=current_user.id)
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .limit(8)
        .all()
    ]

    ref = date.today() if end_date.year >= 2099 else end_date
    budgets = Budget.query.filter_by(user_id=current_user.id, year=ref.year, month=ref.month).all()
    budget_items = [b.to_dict(spent=get_budget_spent(current_user.id, b)) for b in budgets]

    goals = [
        g.to_dict()
        for g in SavingsGoal.query.filter_by(user_id=current_user.id)
        .order_by(SavingsGoal.created_at.desc())
        .limit(5)
        .all()
    ]

    upcoming_bills = get_upcoming_bills(current_user.id, limit=5)
    unread_notifications = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()

    # Quick AI insights without creating duplicate DB rows on every dashboard load
    ai_preview = generate_monthly_summary(current_user.id, persist=False)
    anomalies = analyze_spending_and_anomalies(current_user.id)

    return success_response(
        {
            "summary": summary,
            "recent_transactions": recent_transactions,
            "upcoming_bills": upcoming_bills,
            "budgets": budget_items,
            "savings_goals": goals,
            "unread_notifications": unread_notifications,
            "ai_insights": {
                "summary_text": ai_preview["monthly_summary"],
                "provider": ai_preview["provider"],
                "top_categories": anomalies["top_categories"][:4],
                "recommendations": anomalies["savings_recommendations"][:3],
                "unusual_transactions": anomalies["unusual_transactions"][:2],
                "forecast": ai_preview["forecast"],
            },
        },
        "Dashboard summary loaded.",
    )


@dashboard_api_bp.get("/charts")
@active_user_required
def get_charts():
    period = request.args.get("period", "this_month")
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")
    try:
        start_date, end_date, resolved_period = resolve_date_range(period, start_str, end_str)
    except ValueError as exc:
        return error_response(str(exc), 400)

    charts = build_dashboard_charts(current_user.id, start_date, end_date)
    charts["period"] = {
        "filter": resolved_period,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
    }
    return success_response(charts, "Dashboard charts loaded.")
