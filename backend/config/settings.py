import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "frontend"

load_dotenv(PROJECT_ROOT / ".env")


def _has_mysql_env() -> bool:
    return any(
        os.getenv(k, "").strip()
        for k in ("DATABASE_URL", "MYSQL_URL", "MYSQL_PUBLIC_URL", "DB_HOST", "MYSQLHOST", "DB_PASSWORD", "MYSQLPASSWORD")
    )


def _build_mysql_uri() -> str:
    explicit = (os.getenv("DATABASE_URL") or os.getenv("MYSQL_URL") or os.getenv("MYSQL_PUBLIC_URL") or "").strip()
    if explicit:
        if explicit.startswith("mysql://"):
            explicit = explicit.replace("mysql://", "mysql+pymysql://", 1)
        return explicit
    host = os.getenv("DB_HOST") or os.getenv("MYSQLHOST", "127.0.0.1")
    port = os.getenv("DB_PORT") or os.getenv("MYSQLPORT", "3306")
    name = os.getenv("DB_NAME") or os.getenv("MYSQLDATABASE", "financial_dashboard")
    user = os.getenv("DB_USER") or os.getenv("MYSQLUSER", "root")
    password = os.getenv("DB_PASSWORD") or os.getenv("MYSQLPASSWORD", "")
    if password:
        return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"
    return f"mysql+pymysql://{user}@{host}:{port}/{name}?charset=utf8mb4"


class BaseConfig:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-before-production-key")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }

    # Session & Cookie Security
    SESSION_COOKIE_HTTPONLY = os.getenv("SESSION_COOKIE_HTTPONLY", "True").lower() == "true"
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "False").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)

    # CSRF & Rate Limiting
    WTF_CSRF_ENABLED = os.getenv("WTF_CSRF_ENABLED", "True").lower() == "true"
    WTF_CSRF_TIME_LIMIT = 3600
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True

    # AI Configuration
    AI_PROVIDER = os.getenv("AI_PROVIDER", "fallback").lower()
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    # Localization / Defaults
    APP_CURRENCY_SYMBOL = os.getenv("APP_CURRENCY_SYMBOL", "₹")
    APP_CURRENCY_CODE = os.getenv("APP_CURRENCY_CODE", "INR")

    # Admin defaults for seeding (only used in init_db)
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@finpulse.app")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
    ADMIN_NAME = os.getenv("ADMIN_NAME", "Platform Administrator")

    # Optional SMTP Email Configuration (for password reset links)
    SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "True").lower() == "true"
    SMTP_FROM = os.getenv("SMTP_FROM", "").strip()
    APP_BASE_URL = os.getenv("APP_BASE_URL", "").strip()

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


class DevelopmentConfig(BaseConfig):
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = (
        _build_mysql_uri()
        if _has_mysql_env()
        else f"sqlite:///{(PROJECT_ROOT / 'instance' / 'finpulse_dev.db').as_posix()}"
    )


class TestingConfig(BaseConfig):
    TESTING = True
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SECRET_KEY = "test-secret-key-for-pytest-only"


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "True").lower() == "true"
    if _has_mysql_env():
        SQLALCHEMY_DATABASE_URI = _build_mysql_uri()
    elif os.getenv("VERCEL"):
        SQLALCHEMY_DATABASE_URI = "sqlite:////tmp/finpulse_prod.db"
        SQLALCHEMY_ENGINE_OPTIONS = {}
    else:
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(PROJECT_ROOT / 'instance' / 'finpulse_prod.db').as_posix()}"


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
