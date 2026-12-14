import logging
import os
from pathlib import Path

from flask import Flask, render_template, request
from flask_wtf.csrf import CSRFError
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, limiter, login_manager, migrate
from app.middleware import register_security_headers
from app.models import User
from app.routes import ALL_BLUEPRINTS
from app.utils.responses import error_response
from config.settings import BACKEND_DIR, FRONTEND_DIR, PROJECT_ROOT, config_by_name


def create_app(config_name: str | None = None) -> Flask:
    env_name = config_name or os.getenv("FLASK_ENV", "development")
    cfg = config_by_name.get(env_name, config_by_name["default"])

    app = Flask(
        __name__,
        template_folder=str(FRONTEND_DIR / "templates"),
        static_folder=str(FRONTEND_DIR / "static"),
        static_url_path="/static",
    )
    app.config.from_object(cfg)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

    # Ensure instance folder exists for SQLite local dev/migrations (skip on read-only serverless FS)
    if not os.getenv("VERCEL"):
        try:
            (PROJECT_ROOT / "instance").mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    logging.basicConfig(
        level=getattr(logging, str(app.config.get("LOG_LEVEL", "INFO")).upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db, directory=str(BACKEND_DIR / "migrations"))
    login_manager.init_app(app)
    login_manager.login_view = "pages.login_page"
    csrf.init_app(app)
    limiter.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    @login_manager.unauthorized_handler
    def unauthorized():
        if request.path.startswith("/api/"):
            return error_response("Authentication required.", 401)
        from flask import redirect, url_for
        return redirect(url_for("pages.login_page", next=request.path))

    register_security_headers(app)

    for bp in ALL_BLUEPRINTS:
        app.register_blueprint(bp)

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "financial-dashboard"}, 200

    # Global error handlers
    @app.errorhandler(CSRFError)
    def handle_csrf_error(err):
        if request.path.startswith("/api/"):
            return error_response("CSRF validation failed or token expired. Refresh and try again.", 400)
        return render_template("errors/403.html", message="Security token expired. Please refresh and try again."), 400

    @app.errorhandler(404)
    def handle_404(err):
        if request.path.startswith("/api/"):
            return error_response("Resource not found.", 404)
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def handle_403(err):
        if request.path.startswith("/api/"):
            return error_response("Forbidden.", 403)
        return render_template("errors/403.html", message="You do not have permission to view this page."), 403

    @app.errorhandler(429)
    def handle_429(err):
        if request.path.startswith("/api/"):
            return error_response("Rate limit exceeded. Please slow down and try again.", 429)
        return "Too many requests. Please wait a moment.", 429

    @app.errorhandler(500)
    def handle_500(err):
        db.session.rollback()
        if request.path.startswith("/api/"):
            return error_response("Internal server error.", 500)
        return render_template("errors/500.html"), 500

    return app
