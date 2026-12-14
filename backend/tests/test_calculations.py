from datetime import date

from app.services.seed_service import seed_demo_business_owner
from tests.conftest import login_as


def test_exact_financial_calculations_and_zero_income(client, user_factory):
    user_factory(email="calc@example.com", password="Password123")
    login_as(client, "calc@example.com", "Password123")

    # Zero income edge case must not divide by zero
    zero_sum = client.get("/api/dashboard/summary?period=this_month").get_json()["data"]["summary"]
    assert zero_sum["total_income"] == 0.0
    assert zero_sum["savings_rate"] == 0.0

    today_str = date.today().isoformat()
    # Add exact specification values: Income 40,000 + 10,000 = 50,000
    client.post("/api/income", json={"title": "Sales", "amount": "40000", "category": "Business Revenue", "date": today_str, "is_business": True})
    client.post("/api/income", json={"title": "Other", "amount": "10000", "category": "Other Income", "date": today_str, "is_business": False})

    # Expenses: Rent 10,000 + Electricity 3,000 + Food 5,000 + Transport 2,000 + Other 10,000 = 30,000
    for title, cat, amt, biz in [
        ("Rent", "Rent", "10000", True),
        ("Electricity", "Electricity", "3000", True),
        ("Food", "Food", "5000", False),
        ("Transport", "Transportation", "2000", False),
        ("Other", "Other", "10000", False),
    ]:
        client.post("/api/expenses", json={"title": title, "amount": amt, "category": cat, "date": today_str, "is_business": biz})

    summary = client.get("/api/dashboard/summary?period=this_month").get_json()["data"]["summary"]
    assert summary["total_income"] == 50000.0
    assert summary["total_expenses"] == 30000.0
    assert summary["net_balance"] == 20000.0
    assert summary["savings_rate"] == 40.0
    # Business profit: 40,000 revenue - (10,000 + 3,000) biz expenses = 27,000
    assert summary["business_profit"] == 27000.0


def test_demo_business_owner_seed_matches_spec(app, client):
    with app.app_context():
        demo = seed_demo_business_owner("DemoOwner!2026")
        assert demo.is_demo is True

    assert login_as(client, "demo@finpulse.app", "DemoOwner!2026").status_code == 200
    summary = client.get("/api/dashboard/summary?period=this_month").get_json()["data"]["summary"]
    assert summary["total_income"] == 50000.0
    assert summary["total_expenses"] == 30000.0
    assert summary["net_balance"] == 20000.0
    assert summary["savings_rate"] == 40.0
