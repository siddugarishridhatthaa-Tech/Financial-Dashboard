from datetime import date
from decimal import Decimal

from flask import Blueprint, request
from flask_login import current_user

from app.extensions import db
from app.models import Notification, SavingsContribution, SavingsGoal
from app.services.auth_service import log_audit_event
from app.utils.decorators import active_user_required
from app.utils.responses import error_response, success_response
from app.utils.validators import parse_decimal_amount, parse_iso_date, sanitize_text

savings_api_bp = Blueprint("savings_api", __name__, url_prefix="/api/savings")


@savings_api_bp.get("")
@active_user_required
def list_goals():
    goals = (
        SavingsGoal.query.filter_by(user_id=current_user.id)
        .order_by(SavingsGoal.status.asc(), SavingsGoal.created_at.desc())
        .all()
    )
    items = [g.to_dict(include_contributions=True) for g in goals]
    total_target = sum((Decimal(g.target_amount) for g in goals), Decimal("0.00"))
    total_saved = sum((Decimal(g.saved_amount) for g in goals), Decimal("0.00"))
    total_remaining = max(Decimal("0.00"), total_target - total_saved)

    return success_response(
        {
            "items": items,
            "summary": {
                "total_target": float(total_target),
                "total_saved": float(total_saved),
                "total_remaining": float(total_remaining),
                "goal_count": len(items),
            },
        },
        "Savings goals loaded.",
    )


@savings_api_bp.post("")
@active_user_required
def create_goal():
    payload = request.get_json(silent=True) or {}
    try:
        title = sanitize_text(payload.get("title"), max_length=160, required=True, field_name="title")
        target_amount = parse_decimal_amount(payload.get("target_amount"), field_name="target_amount")
        saved_amount = parse_decimal_amount(payload.get("saved_amount", 0), field_name="saved_amount", allow_zero=True)
        target_date = parse_iso_date(payload["target_date"], "target_date") if payload.get("target_date") else None
        category = sanitize_text(payload.get("category") or "General", max_length=80, required=True, field_name="category")
        notes = sanitize_text(payload.get("notes"), max_length=1000, required=False, field_name="notes")
    except ValueError as exc:
        return error_response(str(exc), 400)

    status = "completed" if saved_amount >= target_amount else "active"
    goal = SavingsGoal(
        user_id=current_user.id,
        title=title,
        target_amount=target_amount,
        saved_amount=saved_amount,
        target_date=target_date,
        category=category,
        status=status,
        notes=notes or None,
    )
    db.session.add(goal)
    db.session.flush()

    if saved_amount > Decimal("0.00"):
        db.session.add(
            SavingsContribution(
                goal_id=goal.id,
                user_id=current_user.id,
                amount=saved_amount,
                contribution_date=date.today(),
                note="Initial goal deposit",
            )
        )

    log_audit_event("savings.goal_created", actor_user_id=current_user.id, target_user_id=current_user.id, entity_type="savings_goal", entity_id=goal.id)
    db.session.commit()
    return success_response({"goal": goal.to_dict(include_contributions=True)}, "Savings goal created.", 201)


@savings_api_bp.put("/<int:goal_id>")
@active_user_required
def update_goal(goal_id: int):
    goal = SavingsGoal.query.filter_by(id=goal_id, user_id=current_user.id).first()
    if not goal:
        return error_response("Savings goal not found.", 404)

    payload = request.get_json(silent=True) or {}
    try:
        if "title" in payload:
            goal.title = sanitize_text(payload["title"], max_length=160, required=True, field_name="title")
        if "target_amount" in payload:
            goal.target_amount = parse_decimal_amount(payload["target_amount"], field_name="target_amount")
        if "target_date" in payload:
            goal.target_date = parse_iso_date(payload["target_date"], "target_date") if payload["target_date"] else None
        if "category" in payload:
            goal.category = sanitize_text(payload["category"], max_length=80, required=True, field_name="category")
        if "notes" in payload:
            goal.notes = sanitize_text(payload["notes"], max_length=1000, required=False, field_name="notes") or None
        if "status" in payload:
            st = (payload["status"] or "").strip().lower()
            if st in {"active", "completed", "paused"}:
                goal.status = st
        if Decimal(goal.saved_amount) >= Decimal(goal.target_amount):
            goal.status = "completed"
    except ValueError as exc:
        return error_response(str(exc), 400)

    log_audit_event("savings.goal_updated", actor_user_id=current_user.id, target_user_id=current_user.id, entity_type="savings_goal", entity_id=goal.id)
    db.session.commit()
    return success_response({"goal": goal.to_dict(include_contributions=True)}, "Savings goal updated.")


@savings_api_bp.delete("/<int:goal_id>")
@active_user_required
def delete_goal(goal_id: int):
    goal = SavingsGoal.query.filter_by(id=goal_id, user_id=current_user.id).first()
    if not goal:
        return error_response("Savings goal not found.", 404)
    db.session.delete(goal)
    log_audit_event("savings.goal_deleted", actor_user_id=current_user.id, target_user_id=current_user.id, entity_type="savings_goal", entity_id=goal_id)
    db.session.commit()
    return success_response({}, "Savings goal deleted.")


@savings_api_bp.post("/<int:goal_id>/contribute")
@active_user_required
def add_contribution(goal_id: int):
    goal = SavingsGoal.query.filter_by(id=goal_id, user_id=current_user.id).first()
    if not goal:
        return error_response("Savings goal not found.", 404)

    payload = request.get_json(silent=True) or {}
    try:
        amount = parse_decimal_amount(payload.get("amount"), field_name="amount")
        contrib_date = (
            parse_iso_date(payload["contribution_date"], "contribution_date")
            if payload.get("contribution_date")
            else date.today()
        )
        note = sanitize_text(payload.get("note"), max_length=255, required=False, field_name="note")
    except ValueError as exc:
        return error_response(str(exc), 400)

    contrib = SavingsContribution(
        goal_id=goal.id,
        user_id=current_user.id,
        amount=amount,
        contribution_date=contrib_date,
        note=note or None,
    )
    db.session.add(contrib)

    goal.saved_amount = Decimal(goal.saved_amount) + amount
    sym = current_user.settings.currency_symbol if current_user.settings else "₹"
    if Decimal(goal.saved_amount) >= Decimal(goal.target_amount) and goal.status != "completed":
        goal.status = "completed"
        dedup = f"savings:completed:{goal.id}"
        if not Notification.query.filter_by(user_id=current_user.id, dedup_key=dedup).first():
            db.session.add(
                Notification(
                    user_id=current_user.id,
                    notification_type="savings_goal",
                    title=f"Goal Achieved: {goal.title}!",
                    message=f"Congratulations! You reached your savings target of {sym}{Decimal(goal.target_amount):,.2f} for '{goal.title}'.",
                    severity="success",
                    dedup_key=dedup,
                )
            )

    log_audit_event("savings.contribution_added", actor_user_id=current_user.id, target_user_id=current_user.id, entity_type="savings_goal", entity_id=goal.id)
    db.session.commit()
    return success_response({"goal": goal.to_dict(include_contributions=True), "contribution": contrib.to_dict()}, "Contribution recorded.", 201)
