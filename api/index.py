import os
import sys
from pathlib import Path

from sqlalchemy.exc import IntegrityError

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.services.seed_service import (  # noqa: E402
    ensure_admin_account,
    seed_demo_business_owner,
    seed_reference_data,
)

app = create_app(os.getenv("FLASK_ENV", "production"))

with app.app_context():
    db.create_all()
    try:
        seed_reference_data()
        ensure_admin_account()
        if os.getenv("AUTO_SEED_DEMO", "false").lower() == "true":
            seed_demo_business_owner()
    except IntegrityError:
        db.session.rollback()
