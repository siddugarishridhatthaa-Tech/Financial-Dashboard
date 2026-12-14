from flask import Blueprint, redirect, render_template, request, url_for
from flask_login import current_user

from app.utils.decorators import active_user_required, admin_required

pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def home():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("pages.admin_dashboard_page"))
        return redirect(url_for("pages.dashboard_page"))
    return redirect(url_for("pages.login_page"))


@pages_bp.get("/login")
def login_page():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard_page"))
    return render_template("auth/login.html")


@pages_bp.get("/register")
def register_page():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard_page"))
    return render_template("auth/register.html")


@pages_bp.get("/forgot-password")
def forgot_password_page():
    return render_template("auth/forgot_password.html")


@pages_bp.get("/reset-password")
def reset_password_page():
    token = request.args.get("token", "")
    return render_template("auth/reset_password.html", token=token)


@pages_bp.get("/dashboard")
@active_user_required
def dashboard_page():
    return render_template("dashboard/index.html", active_page="dashboard")


@pages_bp.get("/income")
@active_user_required
def income_page():
    return render_template("dashboard/income.html", active_page="income")


@pages_bp.get("/expenses")
@active_user_required
def expenses_page():
    return render_template("dashboard/expenses.html", active_page="expenses")


@pages_bp.get("/budgets")
@active_user_required
def budgets_page():
    return render_template("dashboard/budgets.html", active_page="budgets")


@pages_bp.get("/savings")
@active_user_required
def savings_page():
    return render_template("dashboard/savings.html", active_page="savings")


@pages_bp.get("/reports")
@active_user_required
def reports_page():
    return render_template("dashboard/reports.html", active_page="reports")


@pages_bp.get("/ai-assistant")
@active_user_required
def ai_assistant_page():
    return render_template("dashboard/ai_assistant.html", active_page="ai")


@pages_bp.get("/notifications")
@active_user_required
def notifications_page():
    return render_template("dashboard/notifications.html", active_page="notifications")


@pages_bp.get("/profile")
@active_user_required
def profile_page():
    return render_template("auth/profile.html", active_page="profile")


@pages_bp.get("/admin")
@admin_required
def admin_dashboard_page():
    return render_template("admin/dashboard.html", active_page="admin_dashboard")


@pages_bp.get("/admin/users")
@admin_required
def admin_users_page():
    return render_template("admin/users.html", active_page="admin_users")


@pages_bp.get("/admin/categories")
@admin_required
def admin_categories_page():
    return render_template("admin/categories.html", active_page="admin_categories")


@pages_bp.get("/admin/logs")
@admin_required
def admin_logs_page():
    return render_template("admin/logs.html", active_page="admin_logs")
