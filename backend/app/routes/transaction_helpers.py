from decimal import Decimal

from flask import request
from flask_login import current_user
from sqlalchemy import asc, desc, func

from app.extensions import db
from app.models import ExpenseCategory, IncomeCategory, Transaction
from app.services.auth_service import log_audit_event
from app.services.finance_service import (
    check_unusual_expense_alert,
    evaluate_budget_alerts_for_period,
    resolve_date_range,
)
from app.utils.responses import error_response, success_response
from app.utils.validators import (
    ALLOWED_PAYMENT_METHODS,
    parse_decimal_amount,
    parse_iso_date,
    parse_pagination,
    sanitize_text,
)


def _resolve_category(user_id: int, tx_type: str, category_name: str):
    clean = sanitize_text(category_name, max_length=100, required=True, field_name="category")
    if tx_type == "income":
        cat = IncomeCategory.query.filter(
            IncomeCategory.is_active.is_(True),
            func.lower(IncomeCategory.name) == clean.lower(),
            db.or_(IncomeCategory.user_id.is_(None), IncomeCategory.user_id == user_id),
        ).first()
        if cat:
            return cat.id, None, cat.name, False
        return None, None, clean, (clean.lower() == "business revenue")

    cat = ExpenseCategory.query.filter(
        ExpenseCategory.is_active.is_(True),
        func.lower(ExpenseCategory.name) == clean.lower(),
        db.or_(ExpenseCategory.user_id.is_(None), ExpenseCategory.user_id == user_id),
    ).first()
    if cat:
        return None, cat.id, cat.name, bool(cat.is_business_expense)
    return None, None, clean, (clean.lower() in {"business expenses", "rent", "electricity"})


def list_transactions_for_type(tx_type: str):
    page, per_page = parse_pagination(request.args, default_per_page=20, max_per_page=100)
    query = Transaction.query.filter_by(user_id=current_user.id, transaction_type=tx_type)

    search = (request.args.get("q") or "").strip()
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            db.or_(
                Transaction.title.ilike(like_term),
                Transaction.description.ilike(like_term),
                Transaction.category_name.ilike(like_term),
                Transaction.payment_method.ilike(like_term),
            )
        )

    category = (request.args.get("category") or "").strip()
    if category:
        query = query.filter(Transaction.category_name == category)

    payment_method = (request.args.get("payment_method") or "").strip()
    if payment_method:
        query = query.filter(Transaction.payment_method == payment_method)

    period = request.args.get("period")
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")
    if period or (start_str and end_str):
        try:
            start_d, end_d, _ = resolve_date_range(period or "custom", start_str, end_str)
            query = query.filter(
                Transaction.transaction_date >= start_d,
                Transaction.transaction_date <= end_d,
            )
        except ValueError as exc:
            return error_response(str(exc), 400)
    elif start_str:
        try:
            query = query.filter(Transaction.transaction_date >= parse_iso_date(start_str, "start_date"))
        except ValueError as exc:
            return error_response(str(exc), 400)
    elif end_str:
        try:
            query = query.filter(Transaction.transaction_date <= parse_iso_date(end_str, "end_date"))
        except ValueError as exc:
            return error_response(str(exc), 400)

    sort_by = (request.args.get("sort_by") or "date").strip().lower()
    sort_dir = (request.args.get("sort_dir") or "desc").strip().lower()
    sort_col_map = {
        "date": Transaction.transaction_date,
        "amount": Transaction.amount,
        "title": Transaction.title,
        "category": Transaction.category_name,
        "created_at": Transaction.created_at,
    }
    col = sort_col_map.get(sort_by, Transaction.transaction_date)
    order_expr = asc(col) if sort_dir == "asc" else desc(col)

    total_amount = query.with_entities(func.coalesce(func.sum(Transaction.amount), 0)).scalar()
    pagination = query.order_by(order_expr, desc(Transaction.id)).paginate(page=page, per_page=per_page, error_out=False)

    return success_response(
        {
            "items": [t.to_dict() for t in pagination.items],
            "total_amount": float(Decimal(str(total_amount or 0))),
        },
        f"{tx_type.title()} records retrieved.",
        200,
        meta={
            "page": page,
            "per_page": per_page,
            "total": pagination.total,
            "pages": pagination.pages,
        },
    )


def create_transaction_for_type(tx_type: str):
    payload = request.get_json(silent=True) or {}
    try:
        title = sanitize_text(payload.get("title"), max_length=160, required=True, field_name="title")
        amount = parse_decimal_amount(payload.get("amount"), field_name="amount")
        tx_date = parse_iso_date(payload.get("date") or payload.get("transaction_date"), field_name="date")
        inc_cat_id, exp_cat_id, cat_name, default_biz = _resolve_category(
            current_user.id, tx_type, payload.get("category", "")
        )
        method = sanitize_text(
            payload.get("payment_method") or "Bank Transfer",
            max_length=50,
            required=True,
            field_name="payment_method",
        )
        if method not in ALLOWED_PAYMENT_METHODS:
            method = "Other"
        description = sanitize_text(payload.get("description"), max_length=2000, required=False, field_name="description")
        is_biz = bool(payload.get("is_business", default_biz))
    except ValueError as exc:
        return error_response(str(exc), 400)

    tx = Transaction(
        user_id=current_user.id,
        transaction_type=tx_type,
        income_category_id=inc_cat_id,
        expense_category_id=exp_cat_id,
        category_name=cat_name,
        title=title,
        amount=amount,
        description=description or None,
        transaction_date=tx_date,
        payment_method=method,
        is_business=is_biz,
    )
    db.session.add(tx)
    db.session.flush()

    sym = current_user.settings.currency_symbol if current_user.settings else "₹"
    alerts = []
    if tx_type == "expense":
        alerts = evaluate_budget_alerts_for_period(current_user.id, tx_date.year, tx_date.month, sym)
        check_unusual_expense_alert(current_user.id, tx, sym)

    log_audit_event(
        f"transaction.{tx_type}_created",
        actor_user_id=current_user.id,
        target_user_id=current_user.id,
        entity_type="transaction",
        entity_id=tx.id,
    )
    db.session.commit()

    return success_response(
        {"transaction": tx.to_dict(), "triggered_alerts": alerts},
        f"{tx_type.title()} added successfully.",
        201,
    )


def update_transaction_for_type(tx_type: str, tx_id: int):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id, transaction_type=tx_type).first()
    if not tx:
        return error_response(f"{tx_type.title()} record not found.", 404)

    payload = request.get_json(silent=True) or {}
    old_year, old_month = tx.transaction_date.year, tx.transaction_date.month
    try:
        if "title" in payload:
            tx.title = sanitize_text(payload["title"], max_length=160, required=True, field_name="title")
        if "amount" in payload:
            tx.amount = parse_decimal_amount(payload["amount"], field_name="amount")
        if "date" in payload or "transaction_date" in payload:
            tx.transaction_date = parse_iso_date(payload.get("date") or payload.get("transaction_date"), field_name="date")
        if "category" in payload:
            inc_id, exp_id, cat_name, default_biz = _resolve_category(current_user.id, tx_type, payload["category"])
            tx.income_category_id = inc_id
            tx.expense_category_id = exp_id
            tx.category_name = cat_name
            if "is_business" not in payload:
                tx.is_business = default_biz
        if "payment_method" in payload:
            method = sanitize_text(payload["payment_method"], max_length=50, required=True, field_name="payment_method")
            tx.payment_method = method if method in ALLOWED_PAYMENT_METHODS else "Other"
        if "description" in payload:
            tx.description = sanitize_text(payload["description"], max_length=2000, required=False, field_name="description") or None
        if "is_business" in payload:
            tx.is_business = bool(payload["is_business"])
    except ValueError as exc:
        return error_response(str(exc), 400)

    sym = current_user.settings.currency_symbol if current_user.settings else "₹"
    alerts = []
    if tx_type == "expense":
        alerts = evaluate_budget_alerts_for_period(current_user.id, tx.transaction_date.year, tx.transaction_date.month, sym)
        if (old_year, old_month) != (tx.transaction_date.year, tx.transaction_date.month):
            evaluate_budget_alerts_for_period(current_user.id, old_year, old_month, sym)

    log_audit_event(
        f"transaction.{tx_type}_updated",
        actor_user_id=current_user.id,
        target_user_id=current_user.id,
        entity_type="transaction",
        entity_id=tx.id,
    )
    db.session.commit()

    return success_response(
        {"transaction": tx.to_dict(), "triggered_alerts": alerts},
        f"{tx_type.title()} updated successfully.",
    )


def delete_transaction_for_type(tx_type: str, tx_id: int):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id, transaction_type=tx_type).first()
    if not tx:
        return error_response(f"{tx_type.title()} record not found.", 404)

    db.session.delete(tx)
    log_audit_event(
        f"transaction.{tx_type}_deleted",
        actor_user_id=current_user.id,
        target_user_id=current_user.id,
        entity_type="transaction",
        entity_id=tx_id,
    )
    db.session.commit()
    return success_response({}, f"{tx_type.title()} deleted successfully.")
