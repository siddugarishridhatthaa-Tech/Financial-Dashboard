from flask import Blueprint, current_app, request
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf.csrf import generate_csrf

from app.extensions import db, limiter
from app.models import UserSetting
from app.services.auth_service import (
    authenticate_user,
    change_user_password,
    create_password_reset_token,
    log_audit_event,
    register_user,
    reset_password_with_token,
)
from app.services.email_service import send_password_reset_email
from app.utils.decorators import active_user_required
from app.utils.responses import error_response, success_response
from app.utils.validators import ALLOWED_ACCOUNT_TYPES, parse_decimal_amount, sanitize_text

auth_api_bp = Blueprint("auth_api", __name__, url_prefix="/api/auth")


@auth_api_bp.get("/csrf-token")
def get_csrf_token():
    return success_response({"csrf_token": generate_csrf()}, "CSRF token issued.")


@auth_api_bp.post("/register")
@limiter.limit("10 per minute")
def register():
    payload = request.get_json(silent=True) or {}
    if payload.get("website"):
        return error_response("Request rejected by bot protection.", 403)
    try:
        user = register_user(
            full_name=payload.get("full_name", ""),
            email=payload.get("email", ""),
            password=payload.get("password", ""),
            account_type=payload.get("account_type", "personal"),
            phone=payload.get("phone"),
        )
    except ValueError as exc:
        return error_response(str(exc), 400)

    login_user(user, remember=False)
    return success_response({"user": user.to_dict()}, "Account registered successfully.", 201)


@auth_api_bp.post("/login")
@limiter.limit("15 per minute")
def login():
    payload = request.get_json(silent=True) or {}
    if payload.get("website"):
        return error_response("Request rejected by bot protection.", 403)
    email = payload.get("email", "")
    password = payload.get("password", "")
    remember = bool(payload.get("remember", False))
    try:
        user = authenticate_user(email=email, password=password)
    except PermissionError as exc:
        return error_response(str(exc), 403)
    except ValueError as exc:
        return error_response(str(exc), 401)

    login_user(user, remember=remember)
    return success_response(
        {
            "user": user.to_dict(),
            "redirect_url": "/admin" if user.is_admin else "/dashboard",
        },
        "Logged in successfully.",
        200,
    )


@auth_api_bp.post("/logout")
@login_required
def logout():
    uid = current_user.id
    log_audit_event("user.logout", actor_user_id=uid, target_user_id=uid, entity_type="user", entity_id=uid)
    db.session.commit()
    logout_user()
    return success_response({}, "Logged out successfully.", 200)


@auth_api_bp.post("/forgot-password")
@limiter.limit("5 per minute")
def forgot_password():
    payload = request.get_json(silent=True) or {}
    try:
        user, raw_token = create_password_reset_token(payload.get("email", ""))
    except ValueError as exc:
        return error_response(str(exc), 400)

    response_data = {}
    email_sent = False
    if user and raw_token:
        email_sent = send_password_reset_email(user.email, user.full_name, raw_token)
        # Only expose reset token in local development/testing mode when SMTP is not configured
        if not email_sent and (current_app.debug or current_app.testing):
            response_data["reset_token"] = raw_token
            response_data["reset_url"] = f"/reset-password?token={raw_token}"

    return success_response(
        response_data,
        "If an active account exists for that email, password reset instructions have been issued.",
        200,
    )


@auth_api_bp.post("/reset-password")
@limiter.limit("10 per minute")
def reset_password():
    payload = request.get_json(silent=True) or {}
    try:
        reset_password_with_token(
            raw_token=payload.get("token", ""),
            new_password=payload.get("new_password", ""),
        )
    except ValueError as exc:
        return error_response(str(exc), 400)
    return success_response({}, "Password has been reset successfully. You can now log in.", 200)


@auth_api_bp.get("/profile")
@active_user_required
def get_profile():
    return success_response({"user": current_user.to_dict()}, "Profile retrieved.")


@auth_api_bp.put("/profile")
@active_user_required
def update_profile():
    payload = request.get_json(silent=True) or {}
    try:
        if "full_name" in payload:
            current_user.full_name = sanitize_text(
                payload["full_name"], max_length=120, required=True, field_name="full_name"
            )
        if "phone" in payload:
            current_user.phone = sanitize_text(payload["phone"], max_length=30, required=False, field_name="phone") or None
        if "account_type" in payload:
            acct = (payload["account_type"] or "").strip().lower()
            if acct not in ALLOWED_ACCOUNT_TYPES:
                raise ValueError("Invalid account_type.")
            current_user.account_type = acct

        settings = current_user.settings
        if not settings:
            settings = UserSetting(user_id=current_user.id)
            db.session.add(settings)
            db.session.flush()
        if settings:
            if "currency_code" in payload:
                code = sanitize_text(payload["currency_code"], max_length=10, required=True, field_name="currency_code").upper()
                settings.currency_code = code
            if "currency_symbol" in payload:
                sym = sanitize_text(payload["currency_symbol"], max_length=10, required=True, field_name="currency_symbol")
                settings.currency_symbol = sym
            if "theme" in payload:
                theme = (payload["theme"] or "light").strip().lower()
                if theme not in {"light", "dark"}:
                    raise ValueError("Theme must be 'light' or 'dark'.")
                settings.theme = theme
            if "monthly_income_target" in payload:
                settings.monthly_income_target = parse_decimal_amount(
                    payload["monthly_income_target"], field_name="monthly_income_target", allow_zero=True
                )
            for bool_field in ("email_alerts_enabled", "budget_alerts_enabled", "ai_insights_enabled"):
                if bool_field in payload:
                    setattr(settings, bool_field, bool(payload[bool_field]))

        log_audit_event("user.profile_updated", actor_user_id=current_user.id, target_user_id=current_user.id)
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return error_response(str(exc), 400)

    return success_response({"user": current_user.to_dict()}, "Profile updated successfully.")


@auth_api_bp.put("/change-password")
@active_user_required
def change_password():
    payload = request.get_json(silent=True) or {}
    try:
        change_user_password(
            current_user,
            current_password=payload.get("current_password", ""),
            new_password=payload.get("new_password", ""),
        )
    except ValueError as exc:
        return error_response(str(exc), 400)
    return success_response({}, "Password updated successfully.")
