from decimal import Decimal
import re

from flask import Blueprint, request
from flask_login import current_user
from sqlalchemy import func

from app.extensions import db
from app.models import (
    AIInsight,
    AuditLog,
    ExpenseCategory,
    IncomeCategory,
    Role,
    Transaction,
    User,
)
from app.services.auth_service import log_audit_event
from app.utils.decorators import admin_required
from app.utils.responses import error_response, success_response
from app.utils.validators import parse_pagination, sanitize_text

admin_api_bp = Blueprint("admin_api", __name__, url_prefix="/api/admin")


@admin_api_bp.get("/dashboard")
@admin_required
def admin_dashboard():
    total_users = User.query.count()
    active_users = User.query.filter_by(is_active=True).count()
    demo_users = User.query.filter_by(is_demo=True).count()
    total_transactions = Transaction.query.count()

    income_vol = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.transaction_type == "income"
    ).scalar()
    expense_vol = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.transaction_type == "expense"
    ).scalar()

    ai_requests_total = AIInsight.query.count()
    ai_tokens_total = db.session.query(func.coalesce(func.sum(AIInsight.tokens_used), 0)).scalar()

    recent_logs = [
        log.to_dict()
        for log in AuditLog.query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(15).all()
    ]

    return success_response(
        {
            "stats": {
                "total_users": total_users,
                "active_users": active_users,
                "inactive_users": total_users - active_users,
                "demo_users": demo_users,
                "total_transactions": total_transactions,
                "platform_income_volume": float(Decimal(str(income_vol or 0))),
                "platform_expense_volume": float(Decimal(str(expense_vol or 0))),
                "ai_requests_total": ai_requests_total,
                "ai_tokens_total": int(ai_tokens_total or 0),
            },
            "recent_logs": recent_logs,
        },
        "Admin dashboard metrics loaded.",
    )


@admin_api_bp.get("/users")
@admin_required
def list_users():
    page, per_page = parse_pagination(request.args, default_per_page=20, max_per_page=100)
    search = (request.args.get("q") or "").strip()
    status_filter = (request.args.get("status") or "").strip().lower()

    query = User.query
    if search:
        like_term = f"%{search}%"
        query = query.filter(db.or_(User.full_name.ilike(like_term), User.email.ilike(like_term)))
    if status_filter == "active":
        query = query.filter_by(is_active=True)
    elif status_filter == "inactive":
        query = query.filter_by(is_active=False)

    pagination = query.order_by(User.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)
    items = [u.to_dict(include_stats=True) for u in pagination.items]

    return success_response(
        {"items": items},
        "Users retrieved.",
        200,
        meta={
            "page": page,
            "per_page": per_page,
            "total": pagination.total,
            "pages": pagination.pages,
        },
    )


@admin_api_bp.put("/users/<int:user_id>")
@admin_required
def update_user(user_id: int):
    target = db.session.get(User, user_id)
    if not target:
        return error_response("User not found.", 404)

    payload = request.get_json(silent=True) or {}
    changes = {}

    if "is_active" in payload:
        new_active = bool(payload["is_active"])
        if target.id == current_user.id and not new_active:
            return error_response("You cannot deactivate your own administrator account.", 400)
        target.is_active = new_active
        changes["is_active"] = new_active

    if "role" in payload:
        role_name = (payload["role"] or "").strip().lower()
        role = Role.query.filter_by(name=role_name).first()
        if not role:
            return error_response("Invalid role specified.", 400)
        if target.id == current_user.id and role.name != "admin":
            return error_response("You cannot remove your own administrator role.", 400)
        target.role_id = role.id
        changes["role"] = role.name

    log_audit_event(
        "admin.user_updated",
        actor_user_id=current_user.id,
        target_user_id=target.id,
        entity_type="user",
        entity_id=target.id,
        metadata={"changes": changes},
    )
    db.session.commit()
    return success_response({"user": target.to_dict(include_stats=True)}, "User updated.")


@admin_api_bp.get("/analytics")
@admin_required
def platform_analytics():
    # Account type distribution
    acct_rows = db.session.query(User.account_type, func.count(User.id)).group_by(User.account_type).all()
    account_types = [{"account_type": r[0], "count": r[1]} for r in acct_rows]

    # Top categories across platform (aggregate only, no user PII)
    cat_rows = (
        db.session.query(Transaction.category_name, func.count(Transaction.id), func.coalesce(func.sum(Transaction.amount), 0))
        .filter(Transaction.transaction_type == "expense")
        .group_by(Transaction.category_name)
        .order_by(func.sum(Transaction.amount).desc())
        .limit(8)
        .all()
    )
    top_expense_categories = [
        {"category": r[0], "tx_count": r[1], "total_amount": float(Decimal(str(r[2] or 0)))}
        for r in cat_rows
    ]

    # AI usage by provider
    ai_rows = (
        db.session.query(AIInsight.provider, func.count(AIInsight.id), func.coalesce(func.sum(AIInsight.tokens_used), 0))
        .group_by(AIInsight.provider)
        .all()
    )
    ai_usage = [
        {"provider": r[0], "calls": r[1], "tokens_used": int(r[2] or 0)}
        for r in ai_rows
    ]

    return success_response(
        {
            "account_types": account_types,
            "top_expense_categories": top_expense_categories,
            "ai_usage": ai_usage,
        },
        "Platform analytics loaded.",
    )


@admin_api_bp.get("/logs")
@admin_required
def list_logs():
    page, per_page = parse_pagination(request.args, default_per_page=30, max_per_page=100)
    action_filter = (request.args.get("action") or "").strip()
    query = AuditLog.query
    if action_filter:
        query = query.filter(AuditLog.action.ilike(f"%{action_filter}%"))
    pagination = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return success_response(
        {"items": [l.to_dict() for l in pagination.items]},
        "Audit logs loaded.",
        200,
        meta={"page": page, "per_page": per_page, "total": pagination.total, "pages": pagination.pages},
    )


@admin_api_bp.get("/categories")
@admin_required
def list_default_categories():
    income_cats = [c.to_dict() for c in IncomeCategory.query.filter(IncomeCategory.user_id.is_(None)).order_by(IncomeCategory.name.asc()).all()]
    expense_cats = [c.to_dict() for c in ExpenseCategory.query.filter(ExpenseCategory.user_id.is_(None)).order_by(ExpenseCategory.name.asc()).all()]
    return success_response({"income": income_cats, "expense": expense_cats}, "Default categories loaded.")


@admin_api_bp.post("/categories")
@admin_required
def create_default_category():
    payload = request.get_json(silent=True) or {}
    try:
        kind = (payload.get("type") or "").strip().lower()
        if kind not in {"income", "expense"}:
            raise ValueError("type must be 'income' or 'expense'.")
        name = sanitize_text(payload.get("name"), max_length=100, required=True, field_name="name")
        icon = sanitize_text(payload.get("icon") or "bi-tag", max_length=50, required=True, field_name="icon")
        color = sanitize_text(payload.get("color") or "#1D4ED8", max_length=20, required=True, field_name="color")
        if not re.match(r"^[a-zA-Z0-9_-]{1,50}$", icon):
            raise ValueError("Invalid icon identifier.")
        if not re.match(r"^#[0-9A-Fa-f]{6}$", color):
            raise ValueError("color must be a valid 6-digit hex code (e.g. #1D4ED8).")
    except ValueError as exc:
        return error_response(str(exc), 400)

    if kind == "income":
        if IncomeCategory.query.filter(IncomeCategory.user_id.is_(None), func.lower(IncomeCategory.name) == name.lower()).first():
            return error_response("Income category already exists.", 409)
        cat = IncomeCategory(user_id=None, name=name, icon=icon, color=color, is_default=True, is_active=True)
    else:
        if ExpenseCategory.query.filter(ExpenseCategory.user_id.is_(None), func.lower(ExpenseCategory.name) == name.lower()).first():
            return error_response("Expense category already exists.", 409)
        cat = ExpenseCategory(
            user_id=None,
            name=name,
            icon=icon,
            color=color,
            is_default=True,
            is_business_expense=bool(payload.get("is_business_expense", False)),
            is_active=True,
        )

    db.session.add(cat)
    db.session.flush()
    log_audit_event("admin.category_created", actor_user_id=current_user.id, entity_type=f"{kind}_category", entity_id=cat.id, metadata={"name": name})
    db.session.commit()
    return success_response({"category": cat.to_dict()}, "Default category created.", 201)


@admin_api_bp.put("/categories/<string:kind>/<int:cat_id>")
@admin_required
def toggle_default_category(kind: str, cat_id: int):
    if kind == "income":
        cat = IncomeCategory.query.filter(IncomeCategory.id == cat_id, IncomeCategory.user_id.is_(None)).first()
    elif kind == "expense":
        cat = ExpenseCategory.query.filter(ExpenseCategory.id == cat_id, ExpenseCategory.user_id.is_(None)).first()
    else:
        return error_response("Invalid category type.", 400)

    if not cat:
        return error_response("Category not found.", 404)

    payload = request.get_json(silent=True) or {}
    if "is_active" in payload:
        cat.is_active = bool(payload["is_active"])
    if "name" in payload:
        cat.name = sanitize_text(payload["name"], max_length=100, required=True, field_name="name")
    log_audit_event("admin.category_updated", actor_user_id=current_user.id, entity_type=f"{kind}_category", entity_id=cat.id)
    db.session.commit()
    return success_response({"category": cat.to_dict()}, "Category updated.")


@admin_api_bp.delete("/categories/<string:kind>/<int:cat_id>")
@admin_required
def delete_default_category(kind: str, cat_id: int):
    if kind == "income":
        cat = IncomeCategory.query.filter(IncomeCategory.id == cat_id, IncomeCategory.user_id.is_(None)).first()
    elif kind == "expense":
        cat = ExpenseCategory.query.filter(ExpenseCategory.id == cat_id, ExpenseCategory.user_id.is_(None)).first()
    else:
        return error_response("Invalid category type.", 400)

    if not cat:
        return error_response("Category not found.", 404)

    cat.is_active = False
    log_audit_event("admin.category_deactivated", actor_user_id=current_user.id, entity_type=f"{kind}_category", entity_id=cat.id)
    db.session.commit()
    return success_response({}, "Category deactivated.")
