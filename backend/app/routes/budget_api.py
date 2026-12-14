from datetime import date
from decimal import Decimal

from flask import Blueprint, request
from flask_login import current_user
from sqlalchemy import func

from app.extensions import db
from app.models import Budget, ExpenseCategory
from app.services.auth_service import log_audit_event
from app.services.finance_service import evaluate_budget_alerts_for_period, get_budget_spent
from app.utils.decorators import active_user_required
from app.utils.responses import error_response, success_response
from app.utils.validators import parse_decimal_amount, sanitize_text

budget_api_bp = Blueprint("budget_api", __name__, url_prefix="/api/budgets")


@budget_api_bp.get("")
@active_user_required
def list_budgets():
    today = date.today()
    try:
        month = int(request.args.get("month", today.month))
        year = int(request.args.get("year", today.year))
    except (TypeError, ValueError):
        return error_response("Invalid month or year parameter.", 400)

    if month < 1 or month > 12:
        return error_response("Month must be between 1 and 12.", 400)

    budgets = (
        Budget.query.filter_by(user_id=current_user.id, month=month, year=year)
        .order_by(Budget.is_overall.desc(), Budget.category_name.asc())
        .all()
    )
    items = [b.to_dict(spent=get_budget_spent(current_user.id, b)) for b in budgets]
    return success_response({"items": items, "month": month, "year": year}, "Budgets loaded.")


@budget_api_bp.post("")
@active_user_required
def create_budget():
    payload = request.get_json(silent=True) or {}
    today = date.today()
    try:
        amount = parse_decimal_amount(payload.get("amount"), field_name="amount")
        month = int(payload.get("month", today.month))
        year = int(payload.get("year", today.year))
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12.")
        if year < 2000 or year > 2100:
            raise ValueError("Year must be between 2000 and 2100.")

        is_overall = bool(payload.get("is_overall", False))
        raw_cat = (payload.get("category") or "").strip()
        if not raw_cat or raw_cat.upper() in {"ALL", "MONTHLY OVERALL", "OVERALL"}:
            is_overall = True
            cat_name = "ALL"
            exp_cat_id = None
        else:
            cat_name = sanitize_text(raw_cat, max_length=100, required=True, field_name="category")
            cat_obj = ExpenseCategory.query.filter(
                ExpenseCategory.is_active.is_(True),
                func.lower(ExpenseCategory.name) == cat_name.lower(),
                db.or_(ExpenseCategory.user_id.is_(None), ExpenseCategory.user_id == current_user.id),
            ).first()
            if cat_obj:
                cat_name = cat_obj.name
                exp_cat_id = cat_obj.id
            else:
                exp_cat_id = None
    except (ValueError, TypeError) as exc:
        return error_response(str(exc), 400)

    existing = Budget.query.filter_by(
        user_id=current_user.id, category_name=cat_name, month=month, year=year
    ).first()
    if existing:
        return error_response("A budget for this category and period already exists.", 409)

    budget = Budget(
        user_id=current_user.id,
        expense_category_id=exp_cat_id,
        category_name=cat_name,
        is_overall=is_overall,
        month=month,
        year=year,
        amount=amount,
    )
    db.session.add(budget)
    db.session.flush()

    sym = current_user.settings.currency_symbol if current_user.settings else "₹"
    alerts = evaluate_budget_alerts_for_period(current_user.id, year, month, sym)
    log_audit_event("budget.created", actor_user_id=current_user.id, target_user_id=current_user.id, entity_type="budget", entity_id=budget.id)
    db.session.commit()

    spent = get_budget_spent(current_user.id, budget)
    return success_response({"budget": budget.to_dict(spent=spent), "triggered_alerts": alerts}, "Budget created.", 201)


@budget_api_bp.put("/<int:budget_id>")
@active_user_required
def update_budget(budget_id: int):
    budget = Budget.query.filter_by(id=budget_id, user_id=current_user.id).first()
    if not budget:
        return error_response("Budget not found.", 404)

    payload = request.get_json(silent=True) or {}
    try:
        if "amount" in payload:
            new_amt = parse_decimal_amount(payload["amount"], field_name="amount")
            if new_amt > Decimal(budget.amount):
                # Reset alert flags above current utilization if budget was increased
                spent = get_budget_spent(current_user.id, budget)
                pct = (spent / new_amt) * Decimal("100")
                budget.alert_50_sent = pct >= Decimal("50")
                budget.alert_80_sent = pct >= Decimal("80")
                budget.alert_100_sent = pct >= Decimal("100")
                budget.alert_exceeded_sent = pct > Decimal("100")
            budget.amount = new_amt
    except ValueError as exc:
        return error_response(str(exc), 400)

    sym = current_user.settings.currency_symbol if current_user.settings else "₹"
    alerts = evaluate_budget_alerts_for_period(current_user.id, budget.year, budget.month, sym)
    log_audit_event("budget.updated", actor_user_id=current_user.id, target_user_id=current_user.id, entity_type="budget", entity_id=budget.id)
    db.session.commit()

    spent = get_budget_spent(current_user.id, budget)
    return success_response({"budget": budget.to_dict(spent=spent), "triggered_alerts": alerts}, "Budget updated.")


@budget_api_bp.delete("/<int:budget_id>")
@active_user_required
def delete_budget(budget_id: int):
    budget = Budget.query.filter_by(id=budget_id, user_id=current_user.id).first()
    if not budget:
        return error_response("Budget not found.", 404)
    db.session.delete(budget)
    log_audit_event("budget.deleted", actor_user_id=current_user.id, target_user_id=current_user.id, entity_type="budget", entity_id=budget_id)
    db.session.commit()
    return success_response({}, "Budget deleted.")
