from functools import wraps

from flask import redirect, render_template, request, url_for
from flask_login import current_user

from app.utils.responses import error_response


def _is_api_request() -> bool:
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def active_user_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            if _is_api_request():
                return error_response("Authentication required.", 401)
            return redirect(url_for("pages.login_page", next=request.path))
        if not current_user.is_active:
            if _is_api_request():
                return error_response("Account is deactivated. Contact an administrator.", 403)
            return render_template("errors/403.html", message="Account is deactivated."), 403
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            if _is_api_request():
                return error_response("Authentication required.", 401)
            return redirect(url_for("pages.login_page", next=request.path))
        if not current_user.is_active or not current_user.is_admin:
            if _is_api_request():
                return error_response("Administrator privileges required.", 403)
            return render_template("errors/403.html", message="Administrator privileges required."), 403
        return fn(*args, **kwargs)

    return wrapper
