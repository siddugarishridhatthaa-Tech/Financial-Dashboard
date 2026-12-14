import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.services.auth_service import register_user  # noqa: E402
from app.services.seed_service import seed_reference_data  # noqa: E402


@pytest.fixture()
def app():
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        seed_reference_data()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def user_factory(app):
    def _create(
        email: str = "user@example.com",
        password: str = "StrongPass123",
        full_name: str = "Test User",
        role_name: str = "user",
        account_type: str = "personal",
    ):
        return register_user(
            full_name=full_name,
            email=email,
            password=password,
            account_type=account_type,
            role_name=role_name,
        )

    return _create


def login_as(client, email: str, password: str):
    return client.post("/api/auth/login", json={"email": email, "password": password})
