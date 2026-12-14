from flask import Blueprint
from flask_login import current_user

from app.routes.transaction_helpers import (
    create_transaction_for_type,
    delete_transaction_for_type,
    list_transactions_for_type,
    update_transaction_for_type,
)
from app.services.finance_service import get_available_categories
from app.utils.decorators import active_user_required
from app.utils.responses import success_response

expense_api_bp = Blueprint("expense_api", __name__, url_prefix="/api/expenses")


@expense_api_bp.get("")
@active_user_required
def list_expenses():
    return list_transactions_for_type("expense")


@expense_api_bp.post("")
@active_user_required
def create_expense():
    return create_transaction_for_type("expense")


@expense_api_bp.put("/<int:expense_id>")
@active_user_required
def update_expense(expense_id: int):
    return update_transaction_for_type("expense", expense_id)


@expense_api_bp.delete("/<int:expense_id>")
@active_user_required
def delete_expense(expense_id: int):
    return delete_transaction_for_type("expense", expense_id)


@expense_api_bp.get("/categories")
@active_user_required
def expense_categories():
    return success_response({"categories": get_available_categories(current_user.id, "expense")}, "Expense categories loaded.")
