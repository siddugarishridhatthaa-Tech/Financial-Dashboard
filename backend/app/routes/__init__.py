from app.routes.admin_api import admin_api_bp
from app.routes.ai_api import ai_api_bp
from app.routes.auth_api import auth_api_bp
from app.routes.budget_api import budget_api_bp
from app.routes.dashboard_api import dashboard_api_bp
from app.routes.expense_api import expense_api_bp
from app.routes.income_api import income_api_bp
from app.routes.notification_api import notification_api_bp
from app.routes.pages import pages_bp
from app.routes.recurring_api import recurring_api_bp
from app.routes.report_api import report_api_bp
from app.routes.savings_api import savings_api_bp

ALL_BLUEPRINTS = [
    pages_bp,
    auth_api_bp,
    dashboard_api_bp,
    income_api_bp,
    expense_api_bp,
    budget_api_bp,
    savings_api_bp,
    report_api_bp,
    ai_api_bp,
    notification_api_bp,
    recurring_api_bp,
    admin_api_bp,
]
