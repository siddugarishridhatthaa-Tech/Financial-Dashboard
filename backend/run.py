import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.services.seed_service import ensure_admin_account, seed_demo_business_owner, seed_reference_data  # noqa: E402

app = create_app(os.getenv("FLASK_ENV", "development"))


@app.cli.command("init-db")
def init_db_command():
    """Create tables and seed reference roles & categories."""
    db.create_all()
    seed_reference_data()
    ensure_admin_account()
    print("Database initialized with roles and default categories.")


@app.cli.command("seed-demo")
def seed_demo_command():
    """Seed the optional Demo Business Owner sample dataset."""
    db.create_all()
    user = seed_demo_business_owner()
    print(f"Seeded demo account: {user.email}")


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        seed_reference_data()
        ensure_admin_account()
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=app.config.get("DEBUG", False))
