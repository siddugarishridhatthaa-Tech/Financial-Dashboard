from flask import Blueprint, request
from flask_login import current_user

from app.extensions import limiter
from app.models import AIInsight
from app.services.ai_service import (
    answer_chat_question,
    generate_monthly_summary,
    predict_expenses_and_revenue,
)
from app.utils.decorators import active_user_required
from app.utils.responses import error_response, success_response

ai_api_bp = Blueprint("ai_api", __name__, url_prefix="/api/ai")


@ai_api_bp.get("/insights")
@active_user_required
def get_insights():
    result = generate_monthly_summary(current_user.id, persist=True)
    history = [
        i.to_dict()
        for i in AIInsight.query.filter_by(user_id=current_user.id)
        .order_by(AIInsight.created_at.desc())
        .limit(10)
        .all()
    ]
    result["history"] = history
    return success_response(result, "AI financial insights generated.")


@ai_api_bp.post("/predict")
@active_user_required
@limiter.limit("30 per minute")
def predict():
    payload = request.get_json(silent=True) or {}
    horizon = payload.get("horizon_months", 3)
    try:
        forecast = predict_expenses_and_revenue(current_user.id, horizon_months=int(horizon))
    except (ValueError, TypeError):
        return error_response("horizon_months must be an integer between 1 and 6.", 400)
    return success_response(forecast, "Forecast computed.")


@ai_api_bp.post("/chat")
@active_user_required
@limiter.limit("30 per minute")
def chat():
    payload = request.get_json(silent=True) or {}
    try:
        reply = answer_chat_question(current_user.id, payload.get("question", ""))
    except ValueError as exc:
        return error_response(str(exc), 400)
    return success_response(reply, "AI response generated.")
