from datetime import date, timedelta

from tests.conftest import login_as


def test_budget_threshold_alerts_without_duplicates(client, user_factory):
    user_factory(email="budget@example.com", password="Password123")
    login_as(client, "budget@example.com", "Password123")
    today = date.today()

    # Set overall monthly budget = 10,000
    b_resp = client.post(
        "/api/budgets",
        json={"category": "ALL", "is_overall": True, "amount": "10000", "month": today.month, "year": today.year},
    )
    assert b_resp.status_code == 201

    # Spend 5,500 -> crosses 50%
    client.post("/api/expenses", json={"title": "E1", "amount": "5500", "category": "Food", "date": today.isoformat()})
    # Spend another 500 (total 6,000 = 60%) -> should NOT create a duplicate 50% alert
    client.post("/api/expenses", json={"title": "E2", "amount": "500", "category": "Food", "date": today.isoformat()})

    notifs = client.get("/api/notifications").get_json()["data"]["items"]
    assert len([n for n in notifs if "50%" in n["title"]]) == 1

    # Spend 5,000 more (total 11,000 = 110%) -> triggers 80%, 100%, and Exceeded once each
    client.post("/api/expenses", json={"title": "E3", "amount": "5000", "category": "Shopping", "date": today.isoformat()})
    notifs = client.get("/api/notifications").get_json()["data"]["items"]
    titles = [n["title"] for n in notifs]
    assert sum(1 for t in titles if "50%" in t) == 1
    assert sum(1 for t in titles if "80%" in t) == 1
    assert sum(1 for t in titles if "100%" in t) == 1
    assert sum(1 for t in titles if "Exceeded" in t) == 1

    # Mark one read and delete one
    nid = notifs[0]["id"]
    assert client.put(f"/api/notifications/{nid}/read").status_code == 200
    assert client.delete(f"/api/notifications/{nid}").status_code == 200


def test_savings_goal_and_contributions(client, user_factory):
    user_factory(email="saver@example.com", password="Password123")
    login_as(client, "saver@example.com", "Password123")

    g_resp = client.post(
        "/api/savings",
        json={
            "title": "Buy a Laptop",
            "target_amount": "60000",
            "saved_amount": "25000",
            "target_date": (date.today() + timedelta(days=90)).isoformat(),
        },
    )
    assert g_resp.status_code == 201
    goal = g_resp.get_json()["data"]["goal"]
    assert goal["remaining_amount"] == 35000.0

    # Contribute remaining 35,000 -> marks completed & sends notification
    c_resp = client.post(
        f"/api/savings/{goal['id']}/contribute",
        json={"amount": "35000", "note": "Final deposit"},
    )
    assert c_resp.status_code == 201
    updated_goal = c_resp.get_json()["data"]["goal"]
    assert updated_goal["saved_amount"] == 60000.0
    assert updated_goal["remaining_amount"] == 0.0
    assert updated_goal["status"] == "completed"
