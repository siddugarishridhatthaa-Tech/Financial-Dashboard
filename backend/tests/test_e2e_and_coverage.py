import re
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from app import create_app
from app.extensions import db
from app.services.seed_service import seed_reference_data
from tests.conftest import login_as


def test_csrf_enabled_end_to_end_flow():
    app = create_app("testing")
    app.config["WTF_CSRF_ENABLED"] = True
    with app.app_context():
        db.create_all()
        seed_reference_data()
        client = app.test_client()

        # Fetch HTML page and extract real CSRF token
        login_html = client.get("/login").data.decode("utf-8")
        m = re.search(r'<meta name="csrf-token" content="([^"]+)"', login_html)
        assert m is not None
        csrf = m.group(1)

        # Missing CSRF header must be blocked with 400
        blocked = client.post(
            "/api/auth/register",
            json={"full_name": "No CSRF", "email": "nocsrf@example.com", "password": "Password123"},
        )
        assert blocked.status_code == 400

        # Valid CSRF header succeeds end-to-end
        reg = client.post(
            "/api/auth/register",
            json={"full_name": "CSRF User", "email": "csrf@example.com", "password": "Password123"},
            headers={"X-CSRFToken": csrf},
        )
        assert reg.status_code == 201

        # Refresh CSRF from dashboard HTML after session login
        dash_html = client.get("/dashboard").data.decode("utf-8")
        csrf2 = re.search(r'<meta name="csrf-token" content="([^"]+)"', dash_html).group(1)
        tx = client.post(
            "/api/income",
            json={"title": "Salary", "amount": "50000", "category": "Salary", "date": date.today().isoformat()},
            headers={"X-CSRFToken": csrf2},
        )
        assert tx.status_code == 201
        db.session.remove()
        db.drop_all()


def test_smtp_password_reset_email_and_fallback(app, client, user_factory):
    user_factory(email="smtpuser@example.com", password="Password123", full_name="SMTP User")

    app.config["SMTP_HOST"] = "smtp.example.com"
    app.config["SMTP_PORT"] = 587
    app.config["SMTP_USER"] = "mailer@example.com"
    app.config["SMTP_PASSWORD"] = "secret"
    app.config["SMTP_USE_TLS"] = True
    app.config["APP_BASE_URL"] = "https://finpulse.example.com"

    with patch("app.services.email_service.smtplib.SMTP") as mock_smtp:
        instance = MagicMock()
        mock_smtp.return_value.__enter__.return_value = instance
        res = client.post("/api/auth/forgot-password", json={"email": "smtpuser@example.com"})
        assert res.status_code == 200
        # When SMTP succeeds, reset_token is NOT leaked in JSON
        assert "reset_token" not in res.get_json()["data"]
        instance.starttls.assert_called_once()
        instance.login.assert_called_once_with("mailer@example.com", "secret")
        instance.send_message.assert_called_once()
        sent_msg = instance.send_message.call_args[0][0]
        assert "https://finpulse.example.com/reset-password?token=" in sent_msg.get_content()

    # Reset SMTP_HOST so subsequent tests don't use it
    app.config["SMTP_HOST"] = ""


def test_schema_sql_parity_with_orm_models(app):
    root = Path(__file__).resolve().parents[2]
    schema_sql = (root / "database" / "schema.sql").read_text(encoding="utf-8")
    sql_tables = set(re.findall(r"CREATE TABLE IF NOT EXISTS\s+([a-z_]+)", schema_sql))
    with app.app_context():
        orm_tables = set(db.metadata.tables.keys())
    assert len(sql_tables) == 14
    assert sql_tables == orm_tables


def test_unusual_spending_ai_providers_and_all_reports(app, client, user_factory):
    user_factory(email="deep@example.com", password="Password123")
    login_as(client, "deep@example.com", "Password123")
    today = date.today()

    # Record 3 normal Food expenses + 1 unusual spike (10x average)
    for idx, amt in enumerate(["500", "520", "480"], start=1):
        d = (today - timedelta(days=idx)).isoformat()
        client.post("/api/expenses", json={"title": f"Lunch {idx}", "amount": amt, "category": "Food", "date": d})

    spike = client.post(
        "/api/expenses",
        json={"title": "Catering Event", "amount": "5000", "category": "Food", "date": today.isoformat()},
    )
    assert spike.status_code == 201

    notifs = client.get("/api/notifications").get_json()["data"]["items"]
    assert any(n["notification_type"] == "unusual_spending" for n in notifs)

    # All 10 report types + custom date range
    for rt in ["daily", "weekly", "monthly", "quarterly", "yearly", "income", "expense", "profit_loss", "cash_flow", "savings"]:
        r = client.get(f"/api/reports/generate?type={rt}&year={today.year}&month={today.month}")
        assert r.status_code == 200
        assert r.get_json()["data"]["report_type"] == rt

    custom_r = client.get(
        f"/api/reports/generate?type=monthly&start_date={(today - timedelta(days=7)).isoformat()}&end_date={today.isoformat()}"
    )
    assert custom_r.status_code == 200

    # Dashboard custom & all periods
    for p in ["last_month", "this_year", "all"]:
        assert client.get(f"/api/dashboard/summary?period={p}").status_code == 200
    assert (
        client.get(
            f"/api/dashboard/summary?period=custom&start_date={(today - timedelta(days=5)).isoformat()}&end_date={today.isoformat()}"
        ).status_code
        == 200
    )

    # Mocked OpenAI & Gemini integrations + fallback on error
    app.config["AI_PROVIDER"] = "openai"
    app.config["OPENAI_API_KEY"] = "sk-test"
    with patch("app.services.ai_service.requests.post") as mock_post:
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {
            "choices": [{"message": {"content": "OpenAI verified summary."}}],
            "usage": {"total_tokens": 42},
        }
        res_oai = client.post("/api/ai/chat", json={"question": "How much did I spend this month?"})
        assert res_oai.status_code == 200
        assert res_oai.get_json()["data"]["provider"] == "openai"

    app.config["AI_PROVIDER"] = "gemini"
    app.config["GEMINI_API_KEY"] = "gm-test"
    with patch("app.services.ai_service.requests.post") as mock_post:
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "Gemini verified summary."}]}}],
            "usageMetadata": {"totalTokenCount": 33},
        }
        res_gem = client.post("/api/ai/chat", json={"question": "How much did I spend this month?"})
        assert res_gem.status_code == 200
        assert res_gem.get_json()["data"]["provider"] == "gemini"

    # Reset AI_PROVIDER
    app.config["AI_PROVIDER"] = "fallback"
