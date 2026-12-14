from app.models import User
from app.services.auth_service import verify_password
from tests.conftest import login_as


def test_register_login_logout_and_password_hashing(client, app):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Aarav Patel",
            "email": "Aarav@Example.com",
            "password": "Password123",
            "account_type": "freelancer",
        },
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["success"] is True
    assert data["data"]["user"]["email"] == "aarav@example.com"

    with app.app_context():
        user = User.query.filter_by(email="aarav@example.com").first()
        assert user is not None
        assert user.password_hash != "Password123"
        assert user.password_hash.startswith("$argon2")
        assert verify_password(user.password_hash, "Password123")

    # Duplicate email prevented
    dup = client.post(
        "/api/auth/register",
        json={
            "full_name": "Another",
            "email": "aarav@example.com",
            "password": "Password123",
        },
    )
    assert dup.status_code == 400

    # Logout & login again
    out = client.post("/api/auth/logout")
    assert out.status_code == 200
    assert client.get("/api/dashboard/summary").status_code == 401

    bad_login = login_as(client, "aarav@example.com", "WrongPass123")
    assert bad_login.status_code == 401

    good_login = login_as(client, "aarav@example.com", "Password123")
    assert good_login.status_code == 200


def test_weak_password_and_invalid_email_rejected(client):
    r1 = client.post("/api/auth/register", json={"full_name": "Bad", "email": "not-an-email", "password": "Password123"})
    assert r1.status_code == 400
    r2 = client.post("/api/auth/register", json={"full_name": "Bad", "email": "ok@example.com", "password": "short"})
    assert r2.status_code == 400


def test_forgot_and_reset_password_flow(client, user_factory):
    user_factory(email="resetme@example.com", password="OldPassword1")
    req = client.post("/api/auth/forgot-password", json={"email": "resetme@example.com"})
    assert req.status_code == 200
    token = req.get_json()["data"]["reset_token"]
    assert token

    res = client.post("/api/auth/reset-password", json={"token": token, "new_password": "NewPassword1"})
    assert res.status_code == 200

    # Token cannot be reused
    reuse = client.post("/api/auth/reset-password", json={"token": token, "new_password": "AnotherPass1"})
    assert reuse.status_code == 400

    assert login_as(client, "resetme@example.com", "OldPassword1").status_code == 401
    assert login_as(client, "resetme@example.com", "NewPassword1").status_code == 200
