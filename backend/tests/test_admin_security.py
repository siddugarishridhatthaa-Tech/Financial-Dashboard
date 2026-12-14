from tests.conftest import login_as


def test_admin_permissions_and_user_management(client, user_factory):
    regular = user_factory(email="regular@example.com", password="Password123", role_name="user")
    admin = user_factory(email="admin@example.com", password="Password123", role_name="admin")

    # Regular user blocked from admin APIs and admin pages
    login_as(client, "regular@example.com", "Password123")
    assert client.get("/api/admin/dashboard").status_code == 403
    assert client.get("/api/admin/users").status_code == 403
    assert client.put(f"/api/admin/users/{regular.id}", json={"is_active": False}).status_code == 403
    assert client.get("/admin").status_code == 403
    client.post("/api/auth/logout")

    # Admin can view metrics, analytics, logs, and deactivate regular user
    login_as(client, "admin@example.com", "Password123")
    dash = client.get("/api/admin/dashboard")
    assert dash.status_code == 200
    assert dash.get_json()["data"]["stats"]["total_users"] == 2

    # Admin cannot deactivate themselves
    self_deact = client.put(f"/api/admin/users/{admin.id}", json={"is_active": False})
    assert self_deact.status_code == 400

    # Deactivate regular user
    deact = client.put(f"/api/admin/users/{regular.id}", json={"is_active": False})
    assert deact.status_code == 200
    assert deact.get_json()["data"]["user"]["is_active"] is False

    # Audit log recorded
    logs = client.get("/api/admin/logs?action=admin.user_updated").get_json()["data"]["items"]
    assert len(logs) >= 1
    client.post("/api/auth/logout")

    # Deactivated user cannot log in
    assert login_as(client, "regular@example.com", "Password123").status_code == 403


def test_security_headers_present(client):
    resp = client.get("/login")
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert "Content-Security-Policy" in resp.headers
