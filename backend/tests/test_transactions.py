from datetime import date

from tests.conftest import login_as


def test_income_expense_crud_and_filtering(client, user_factory):
    user_factory(email="owner@example.com", password="Password123")
    assert login_as(client, "owner@example.com", "Password123").status_code == 200

    today_str = date.today().isoformat()

    # Create income
    inc_resp = client.post(
        "/api/income",
        json={
            "title": "Store Sales",
            "amount": "40000.00",
            "category": "Business Revenue",
            "date": today_str,
            "payment_method": "Bank Transfer",
        },
    )
    assert inc_resp.status_code == 201
    inc_id = inc_resp.get_json()["data"]["transaction"]["id"]

    # Create expense
    exp_resp = client.post(
        "/api/expenses",
        json={
            "title": "Shop Rent",
            "amount": "10000.00",
            "category": "Rent",
            "date": today_str,
            "payment_method": "Bank Transfer",
        },
    )
    assert exp_resp.status_code == 201
    exp_id = exp_resp.get_json()["data"]["transaction"]["id"]

    # Validation check: negative amount rejected
    bad = client.post(
        "/api/expenses",
        json={"title": "Bad", "amount": "-50", "category": "Food", "date": today_str},
    )
    assert bad.status_code == 400

    # Search & filter
    list_inc = client.get("/api/income?q=Store&category=Business+Revenue")
    assert list_inc.status_code == 200
    assert len(list_inc.get_json()["data"]["items"]) == 1

    # Update expense
    upd = client.put(f"/api/expenses/{exp_id}", json={"amount": "12000.00", "title": "Updated Rent"})
    assert upd.status_code == 200
    assert upd.get_json()["data"]["transaction"]["amount"] == 12000.0

    # Delete income & expense
    assert client.delete(f"/api/income/{inc_id}").status_code == 200
    assert client.delete(f"/api/expenses/{exp_id}").status_code == 200


def test_user_data_isolation(client, user_factory):
    user_factory(email="alice@example.com", password="Password123")
    user_factory(email="bob@example.com", password="Password123")

    login_as(client, "alice@example.com", "Password123")
    r = client.post(
        "/api/expenses",
        json={"title": "Alice Secret", "amount": "500", "category": "Food", "date": date.today().isoformat()},
    )
    alice_tx_id = r.get_json()["data"]["transaction"]["id"]
    client.post("/api/auth/logout")

    # Bob cannot list, update, or delete Alice's record
    login_as(client, "bob@example.com", "Password123")
    bob_list = client.get("/api/expenses").get_json()["data"]["items"]
    assert len(bob_list) == 0
    assert client.put(f"/api/expenses/{alice_tx_id}", json={"amount": "1"}).status_code == 404
    assert client.delete(f"/api/expenses/{alice_tx_id}").status_code == 404
