"""
Database initialization utility for MySQL 8 and local development SQLite.

Usage:
    python database/init_db.py
    python database/init_db.py --with-demo
"""
import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv  # noqa: E402
load_dotenv(PROJECT_ROOT / ".env")

import pymysql  # noqa: E402
from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.services.seed_service import (  # noqa: E402
    ensure_admin_account,
    seed_demo_business_owner,
    seed_reference_data,
)


def create_mysql_database_if_configured() -> None:
    uri = os.getenv("DATABASE_URL", "")
    if uri and not uri.startswith("mysql"):
        return
    host = os.getenv("DB_HOST", "127.0.0.1")
    port = int(os.getenv("DB_PORT", "3306"))
    user = os.getenv("DB_USER", "root")
    password = os.getenv("DB_PASSWORD", "")
    db_name = os.getenv("DB_NAME", "financial_dashboard")

    if not uri and not password:
        # Local SQLite fallback when MySQL credentials aren't configured yet
        return

    conn = pymysql.connect(host=host, port=port, user=user, password=password, charset="utf8mb4")
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
            )
        conn.commit()
        print(f"Ensured MySQL database '{db_name}' exists.")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize database schema and seed reference data.")
    parser.add_argument("--with-demo", action="store_true", help="Also seed the optional Demo Business Owner account.")
    args = parser.parse_args()

    create_mysql_database_if_configured()
    app = create_app(os.getenv("FLASK_ENV", "development"))
    with app.app_context():
        db.create_all()
        seed_reference_data()
        admin = ensure_admin_account()
        print("Reference roles and categories seeded.")
        if admin:
            print(f"Admin account ready: {admin.email}")
        else:
            print("ADMIN_PASSWORD not set in .env; skipped creating default admin account.")
        if args.with_demo:
            demo = seed_demo_business_owner()
            print(f"Optional Demo Business Owner seeded: {demo.email}")


if __name__ == "__main__":
    main()
