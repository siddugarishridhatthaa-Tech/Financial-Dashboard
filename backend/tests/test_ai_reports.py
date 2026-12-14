from datetime import date

from tests.conftest import login_as


def test_ai_fallback_insights_predictions_and_chat(client, user_factory):
    user_factory(email="aiuser@example.com", password="Password123")
    login_as(client, "aiuser@example.com", "Password123")

    # Insufficient data handling
    empty_pred = client.post("/api/ai/predict", json={"horizon_months": 2}).get_json()["data"]
    assert empty_pred["has_sufficient_data"] is False
    assert empty_pred["is_estimate"] is True

    # Add real data across 2 months
    today = date.today()
    prev_m = today.month - 1 or 12
    prev_y = today.year if today.month > 1 else today.year - 1
    client.post("/api/income", json={"title": "Salary", "amount": "50000", "category": "Salary", "date": f"{prev_y}-{prev_m:02d}-05"})
    client.post("/api/expenses", json={"title": "Shopping", "amount": "8000", "category": "Shopping", "date": f"{prev_y}-{prev_m:02d}-10"})
    client.post("/api/income", json={"title": "Salary", "amount": "52000", "category": "Salary", "date": today.isoformat()})
    client.post("/api/expenses", json={"title": "Mall", "amount": "12000", "category": "Shopping", "date": today.isoformat()})

    pred = client.post("/api/ai/predict", json={"horizon_months": 3}).get_json()["data"]
    assert pred["has_sufficient_data"] is True
    assert len(pred["predictions"]) == 3
    assert pred["predictions"][0]["is_estimate"] is True

    insights = client.get("/api/ai/insights").get_json()["data"]
    assert "52,000.00" in insights["monthly_summary"]

    chat = client.post("/api/ai/chat", json={"question": "What is my biggest expense category?"}).get_json()["data"]
    assert "Shopping" in chat["answer"]


def test_reports_and_pdf_excel_csv_exports(client, user_factory):
    user_factory(email="rep@example.com", password="Password123")
    login_as(client, "rep@example.com", "Password123")
    today_str = date.today().isoformat()
    client.post("/api/income", json={"title": "Rev", "amount": "25000", "category": "Business Revenue", "date": today_str})
    client.post("/api/expenses", json={"title": "Rent", "amount": "10000", "category": "Rent", "date": today_str})

    m_rep = client.get("/api/reports/monthly")
    assert m_rep.status_code == 200
    assert m_rep.get_json()["data"]["summary"]["net_balance"] == 15000.0

    y_rep = client.get("/api/reports/yearly")
    assert y_rep.status_code == 200

    pdf_resp = client.get("/api/reports/export/pdf?type=monthly")
    assert pdf_resp.status_code == 200
    assert pdf_resp.data.startswith(b"%PDF")

    xlsx_resp = client.get("/api/reports/export/excel?type=monthly")
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.data[:2] == b"PK"

    csv_resp = client.get("/api/reports/export/csv?type=monthly")
    assert csv_resp.status_code == 200
    assert b"Rev" in csv_resp.data
