from datetime import date, timedelta

from tests.conftest import login_as


def test_all_html_pages_render_for_user_and_admin(client, user_factory):
    # Public auth pages
    for path in ["/login", "/register", "/forgot-password", "/reset-password?token=abc"]:
        assert client.get(path).status_code == 200

    # Unauthenticated redirect to login
    assert client.get("/dashboard").status_code == 302
    assert client.get("/admin").status_code == 302

    user_factory(email="pageuser@example.com", password="Password123", role_name="user")
    login_as(client, "pageuser@example.com", "Password123")

    for path in [
        "/dashboard",
        "/income",
        "/expenses",
        "/budgets",
        "/savings",
        "/reports",
        "/ai-assistant",
        "/notifications",
        "/profile",
    ]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed rendering {path}"

    # Regular user gets 403 on admin HTML pages
    for path in ["/admin", "/admin/users", "/admin/categories", "/admin/logs"]:
        assert client.get(path).status_code == 403

    client.post("/api/auth/logout")
    user_factory(email="pageadmin@example.com", password="Password123", role_name="admin")
    login_as(client, "pageadmin@example.com", "Password123")
    for path in ["/admin", "/admin/users", "/admin/categories", "/admin/logs"]:
        assert client.get(path).status_code == 200


def test_profile_change_password_and_dashboard_charts(client, user_factory):
    user_factory(email="prof@example.com", password="Password123", full_name="Smith & Sons")
    login_as(client, "prof@example.com", "Password123")

    # Profile GET & PUT
    assert client.get("/api/auth/profile").status_code == 200
    upd = client.put(
        "/api/auth/profile",
        json={
            "full_name": "Smith & Sons Pvt Ltd",
            "account_type": "business_owner",
            "currency_code": "USD",
            "currency_symbol": "$",
            "theme": "dark",
            "monthly_income_target": "5000",
        },
    )
    assert upd.status_code == 200
    assert upd.get_json()["data"]["user"]["settings"]["theme"] == "dark"

    # Change password
    cp = client.put(
        "/api/auth/change-password",
        json={"current_password": "Password123", "new_password": "NewPassword456"},
    )
    assert cp.status_code == 200

    # Dashboard charts across date filters
    for period in ["today", "this_week", "this_month", "last_month", "this_year"]:
        r = client.get(f"/api/dashboard/charts?period={period}")
        assert r.status_code == 200
        assert "monthly_trends" in r.get_json()["data"]

    # PDF export with '&' in full_name must not crash ReportLab XML parser
    pdf = client.get("/api/reports/export/pdf?type=profit_loss")
    assert pdf.status_code == 200
    assert pdf.data.startswith(b"%PDF")


def test_budgets_savings_recurring_and_admin_categories(client, user_factory):
    user_factory(email="full@example.com", password="Password123")
    login_as(client, "full@example.com", "Password123")
    today = date.today()

    # Budget CRUD
    b_res = client.post(
        "/api/budgets",
        json={"category": "Food", "amount": "5000", "month": today.month, "year": today.year},
    )
    assert b_res.status_code == 201
    bid = b_res.get_json()["data"]["budget"]["id"]
    assert len(client.get(f"/api/budgets?month={today.month}&year={today.year}").get_json()["data"]["items"]) == 1
    assert client.put(f"/api/budgets/{bid}", json={"amount": "7500"}).status_code == 200
    assert client.delete(f"/api/budgets/{bid}").status_code == 200

    # Savings CRUD
    g_res = client.post("/api/savings", json={"title": "Emergency", "target_amount": "10000", "saved_amount": "1000"})
    assert g_res.status_code == 201
    gid = g_res.get_json()["data"]["goal"]["id"]
    assert client.get("/api/savings").get_json()["data"]["summary"]["goal_count"] == 1
    assert client.put(f"/api/savings/{gid}", json={"title": "Emergency Fund"}).status_code == 200
    assert client.delete(f"/api/savings/{gid}").status_code == 200

    # Recurring bills CRUD
    rec_res = client.post(
        "/api/recurring",
        json={
            "transaction_type": "expense",
            "title": "Fiber Internet",
            "category": "Business Expenses",
            "amount": "999",
            "frequency": "monthly",
            "next_due_date": (today + timedelta(days=3)).isoformat(),
        },
    )
    assert rec_res.status_code == 201
    rid = rec_res.get_json()["data"]["item"]["id"]
    assert len(client.get("/api/recurring").get_json()["data"]["items"]) == 1
    assert client.delete(f"/api/recurring/{rid}").status_code == 200

    client.post("/api/auth/logout")
    user_factory(email="adm2@example.com", password="Password123", role_name="admin")
    login_as(client, "adm2@example.com", "Password123")

    assert client.get("/api/admin/analytics").status_code == 200
    c_res = client.post(
        "/api/admin/categories",
        json={"type": "expense", "name": "Software", "color": "#1D4ED8", "is_business_expense": True},
    )
    assert c_res.status_code == 201
    cid = c_res.get_json()["data"]["category"]["id"]
    assert client.delete(f"/api/admin/categories/expense/{cid}").status_code == 200
    react = client.put(f"/api/admin/categories/expense/{cid}", json={"is_active": True})
    assert react.status_code == 200
    assert react.get_json()["data"]["category"]["is_active"] is True
