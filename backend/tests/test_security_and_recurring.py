from datetime import date, timedelta

from app.models import RecurringTransaction, Transaction
from app.utils.validators import parse_decimal_amount, parse_iso_date, parse_pagination, sanitize_text
from tests.conftest import login_as


def test_report_type_allowlist_blocks_header_injection(client, user_factory):
    user_factory(email="sec@example.com", password="Password123")
    login_as(client, "sec@example.com", "Password123")

    bad_type = client.get("/api/reports/export/pdf?type=monthly%0d%0aEvil:1")
    assert bad_type.status_code == 400
    assert bad_type.get_json()["success"] is False

    bad_custom = client.get("/api/reports/generate?type=monthly&start_date=2026-05-10&end_date=2026-05-01")
    assert bad_custom.status_code == 400


def test_admin_category_color_and_icon_validation(client, user_factory):
    user_factory(email="admsec@example.com", password="Password123", role_name="admin")
    login_as(client, "admsec@example.com", "Password123")

    bad_color = client.post(
        "/api/admin/categories",
        json={"type": "expense", "name": "BadColor", "color": "red;background:url(x)"},
    )
    assert bad_color.status_code == 400

    bad_icon = client.post(
        "/api/admin/categories",
        json={"type": "expense", "name": "BadIcon", "icon": "bi-tag\" onclick=\"alert(1)"},
    )
    assert bad_icon.status_code == 400


def test_due_recurring_auto_posting_is_idempotent(app, client, user_factory):
    user = user_factory(email="rec@example.com", password="Password123")
    login_as(client, "rec@example.com", "Password123")

    due_date = date.today() - timedelta(days=1)
    r = client.post(
        "/api/recurring",
        json={
            "transaction_type": "expense",
            "title": "Auto Office Rent",
            "category": "Rent",
            "amount": "10000",
            "frequency": "monthly",
            "next_due_date": due_date.isoformat(),
        },
    )
    assert r.status_code == 201
    rec_id = r.get_json()["data"]["item"]["id"]

    # Process due recurring bill
    p1 = client.post("/api/recurring/process")
    assert p1.status_code == 200
    assert p1.get_json()["data"]["count"] == 1

    # Second run must NOT double-post
    p2 = client.post("/api/recurring/process")
    assert p2.status_code == 200
    assert p2.get_json()["data"]["count"] == 0

    with app.app_context():
        posted_txs = Transaction.query.filter_by(user_id=user.id, title="Auto Office Rent").all()
        assert len(posted_txs) == 1
        rec_item = RecurringTransaction.query.get(rec_id)
        assert rec_item.next_due_date > date.today()


def test_validators_and_error_handlers(client, user_factory):
    # Validator edge cases
    for bad_amt in ["", "abc", "NaN", "0", "-10", "9999999999999999"]:
        try:
            parse_decimal_amount(bad_amt, "amount")
            assert False, f"Should fail for {bad_amt}"
        except ValueError:
            pass

    for bad_date in ["", "2026-99-99", 123]:
        try:
            parse_iso_date(bad_date, "date")
            assert False, f"Should fail for {bad_date}"
        except ValueError:
            pass

    try:
        sanitize_text("x" * 20, max_length=10, required=True)
        assert False
    except ValueError:
        pass

    assert parse_pagination({"page": "bad", "per_page": "9999"}) == (1, 100)

    # 404 JSON vs HTML
    assert client.get("/api/nonexistent-endpoint").status_code == 404
    assert client.get("/nonexistent-html-page").status_code == 404


def test_honeypot_bot_protection_blocks_automated_form_bots(client):
    r_reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Spam Bot",
            "email": "bot@example.com",
            "password": "Password123",
            "website": "http://spam.example.com",
        },
    )
    assert r_reg.status_code == 403

    r_login = client.post(
        "/api/auth/login",
        json={
            "email": "bot@example.com",
            "password": "Password123",
            "website": "http://spam.example.com",
        },
    )
    assert r_login.status_code == 403
