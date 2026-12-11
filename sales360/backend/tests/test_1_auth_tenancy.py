from tests.conftest import PASSWORD, register


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_login_and_me_never_expose_hash(client, acme):
    r = client.post("/api/auth/login", json={"email": "admin@acme.example", "password": PASSWORD})
    assert r.status_code == 200
    assert "password_hash" not in r.text and "$2b$" not in r.text
    me = acme["admin"].get("/api/auth/me").json()
    assert me["role"] == "org_admin" and "password_hash" not in me


def test_wrong_password_and_missing_token(client):
    assert client.post("/api/auth/login", json={"email": "admin@acme.example", "password": "nope"}).status_code == 401
    assert client.get("/api/leads").status_code == 401
    assert client.get("/api/leads", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_weak_password_rejected(client):
    r = client.post("/api/auth/register-organization", json={
        "organization_name": "Weak", "full_name": "W", "email": "w@x.example", "password": "short"})
    assert r.status_code == 422


def test_tenant_isolation(client, acme):
    lead = acme["admin"].post("/api/leads", json={"name": "Isolated Lead", "email": "iso@example.com"}).json()
    other = register(client, "Other Org", "admin@other.example")
    assert other.get(f"/api/leads/{lead['id']}").status_code == 404
    assert all(l["id"] != lead["id"] for l in other.get("/api/leads").json()["items"])
    # cannot assign a user from another org
    r = other.post("/api/leads", json={"name": "X Person", "email": "xp@example.com",
                                       "assigned_to_id": acme["sales_id"]})
    assert r.status_code == 422


def test_password_reset_flow(client, acme):
    r = client.post("/api/auth/forgot-password", json={"email": "finance@acme.example"}).json()
    assert r["delivery_status"] == "not_sent"  # console provider never claims delivery
    token = r["dev_reset_token"]
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "NewPass123"}).status_code == 204
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "NewPass123"}).status_code == 422
    assert client.post("/api/auth/login", json={"email": "finance@acme.example", "password": "NewPass123"}).status_code == 200
    client.post("/api/auth/forgot-password", json={"email": "finance@acme.example"})


def test_rbac_backend_enforced(acme):
    assert acme["sales"].get("/api/invoices").status_code == 403
    assert acme["support"].post("/api/leads", json={"name": "No Way", "email": "n@w.com"}).status_code == 403
    assert acme["finance"].get("/api/settings/audit-logs").status_code == 403
    assert acme["management"].get("/api/settings/audit-logs").status_code == 200
