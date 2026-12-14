from flask import Blueprint, request
from flask_login import current_user

from app.extensions import db
from app.models import RecurringTransaction
from app.services.finance_service import process_due_recurring_transactions
from app.utils.decorators import active_user_required
from app.utils.responses import error_response, success_response
from app.utils.validators import parse_decimal_amount, parse_iso_date, sanitize_text

recurring_api_bp = Blueprint("recurring_api", __name__, url_prefix="/api/recurring")

ALLOWED_FREQUENCIES = {"daily", "weekly", "monthly", "quarterly", "yearly"}


@recurring_api_bp.get("")
@active_user_required
def list_recurring():
    items = (
        RecurringTransaction.query.filter_by(user_id=current_user.id)
        .order_by(RecurringTransaction.next_due_date.asc())
        .all()
    )
    return success_response({"items": [i.to_dict() for i in items]}, "Recurring bills loaded.")


@recurring_api_bp.post("")
@active_user_required
def create_recurring():
    payload = request.get_json(silent=True) or {}
    try:
        tx_type = (payload.get("transaction_type") or "expense").strip().lower()
        if tx_type not in {"income", "expense"}:
            raise ValueError("transaction_type must be 'income' or 'expense'.")
        title = sanitize_text(payload.get("title"), max_length=160, required=True, field_name="title")
        category = sanitize_text(payload.get("category") or "Other", max_length=100, required=True, field_name="category")
        amount = parse_decimal_amount(payload.get("amount"), field_name="amount")
        freq = (payload.get("frequency") or "monthly").strip().lower()
        if freq not in ALLOWED_FREQUENCIES:
            raise ValueError("Invalid frequency.")
        next_due = parse_iso_date(payload.get("next_due_date"), "next_due_date")
        method = sanitize_text(payload.get("payment_method") or "Auto Debit", max_length=50, required=True, field_name="payment_method")
        notes = sanitize_text(payload.get("notes"), max_length=255, required=False, field_name="notes")
    except ValueError as exc:
        return error_response(str(exc), 400)

    item = RecurringTransaction(
        user_id=current_user.id,
        transaction_type=tx_type,
        title=title,
        category_name=category,
        amount=amount,
        frequency=freq,
        next_due_date=next_due,
        payment_method=method,
        is_active=True,
        notes=notes or None,
    )
    db.session.add(item)
    db.session.commit()
    return success_response({"item": item.to_dict()}, "Recurring bill scheduled.", 201)


@recurring_api_bp.post("/process")
@active_user_required
def process_due():
    sym = current_user.settings.currency_symbol if current_user.settings else "₹"
    posted = process_due_recurring_transactions(current_user.id, currency_symbol=sym)
    return success_response({"posted": posted, "count": len(posted)}, f"Processed {len(posted)} due recurring transaction(s).")


@recurring_api_bp.delete("/<int:item_id>")
@active_user_required
def delete_recurring(item_id: int):
    item = RecurringTransaction.query.filter_by(id=item_id, user_id=current_user.id).first()
    if not item:
        return error_response("Recurring transaction not found.", 404)
    db.session.delete(item)
    db.session.commit()
    return success_response({}, "Recurring transaction deleted.")
