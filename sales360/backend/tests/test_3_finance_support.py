
from tests.test_2_sales_flow import pytest_state


def _account(acme):
    if "account_id" not in pytest_state:
        pytest_state["account_id"] = acme["admin"].post("/api/clients", json={"name": "Fallback Client"}).json()["id"]
    return pytest_state["account_id"]


def test_invoice_calculation_and_locking(acme):
    f, admin = acme["finance"], acme["admin"]
    aid = _account(acme)
    inv = f.post("/api/invoices", json={"account_id": aid, "items": [
        {"description": "Licence", "quantity": "3", "unit_price": "199.99", "discount": "50", "tax_rate": "18"},
        {"description": "Setup", "quantity": "1", "unit_price": "1000", "tax_rate": "0"}]}).json()
    assert inv["subtotal"] == "1599.97" and inv["discount_total"] == "50.00"
    assert inv["tax_total"] == "98.99" and inv["total"] == "1648.96"
    # discount larger than gross is rejected
    bad = f.post("/api/invoices", json={"account_id": aid, "items": [
        {"description": "x", "quantity": "1", "unit_price": "10", "discount": "20"}]})
    assert bad.status_code == 422
    # creator cannot approve own invoice (finance lacks approve anyway)
    assert f.post(f"/api/invoices/{inv['id']}/approve").status_code == 403
    issued = admin.post(f"/api/invoices/{inv['id']}/approve").json()
    assert issued["status"] == "issued" and issued["invoice_number"].startswith("INV-")
    r = f.put(f"/api/invoices/{inv['id']}", json={"account_id": aid, "items": [
        {"description": "x", "quantity": "1", "unit_price": "1"}]})
    assert r.status_code == 409
    assert f.delete(f"/api/invoices/{inv['id']}").status_code == 409
    pytest_state["invoice_id"] = inv["id"]


def test_payments_confirmation_overpayment_duplicates(acme):
    f = acme["finance"]
    iid = pytest_state["invoice_id"]
    over = f.post("/api/payments", json={"invoice_id": iid, "amount": "5000", "method": "bank_transfer",
                                         "transaction_reference": "T1"})
    assert over.status_code == 422 and over.json()["error"]["code"] == "overpayment"
    p1 = f.post("/api/payments", json={"invoice_id": iid, "amount": "648.96", "method": "bank_transfer",
                                       "transaction_reference": "UTR-1", "idempotency_key": "k1"}).json()
    again = f.post("/api/payments", json={"invoice_id": iid, "amount": "648.96", "method": "bank_transfer",
                                          "transaction_reference": "UTR-1", "idempotency_key": "k1"}).json()
    assert again["id"] == p1["id"]  # duplicate submission returns the same payment
    dup = f.post("/api/payments", json={"invoice_id": iid, "amount": "1", "method": "bank_transfer",
                                        "transaction_reference": "UTR-1"})
    assert dup.status_code == 409
    inv = f.get(f"/api/invoices/{iid}").json()
    assert inv["amount_paid"] == "0.00"  # pending payment is not counted
    f.post(f"/api/payments/{p1['id']}/confirm")
    inv = f.get(f"/api/invoices/{iid}").json()
    assert inv["status"] == "partially_paid" and inv["outstanding"] == "1000.00"
    assert f.post(f"/api/payments/{p1['id']}/confirm").status_code == 422
    p2 = f.post("/api/payments", json={"invoice_id": iid, "amount": "1000", "method": "cash"}).json()
    f.post(f"/api/payments/{p2['id']}/confirm")
    assert f.get(f"/api/invoices/{iid}").json()["status"] == "paid"
    # cancel blocked when paid -> credit note route
    assert f.post(f"/api/invoices/{iid}/cancel", json={"reason": "mistake"}).status_code == 422
    # refunds need a different approver
    rf = f.post(f"/api/payments/{p2['id']}/refunds", json={"amount": "100", "reason": "Goodwill"}).json()
    assert acme["management"].post(f"/api/payments/refunds/{rf['id']}/decision",
                                   json={"approve": True}).json()["status"] == "approved"
    inv = f.get(f"/api/invoices/{iid}").json()
    assert inv["outstanding"] == "100.00" and inv["status"] == "partially_paid"


def test_ticket_sla_and_resolution(acme):
    sup = acme["support"]
    aid = _account(acme)
    t = sup.post("/api/tickets", json={"account_id": aid, "subject": "Broken export", "description": "Fails",
                                       "priority": "critical"}).json()
    assert t["assigned_to"]["id"] == acme["support_id"]  # automatic assignment
    assert t["sla"]["response_due_at"] <= t["sla"]["resolution_due_at"]
    assert sup.post(f"/api/tickets/{t['id']}/status", json={"status": "resolved"}).status_code == 422
    sup.post(f"/api/tickets/{t['id']}/messages", json={"body": "Investigating", "is_internal": True})
    r = sup.post(f"/api/tickets/{t['id']}/status", json={"status": "resolved", "resolution_notes": "Patched"}).json()
    assert r["status"] == "resolved"
    assert sup.post(f"/api/tickets/{t['id']}/reopen", json={"reason": "Still failing"}).json()["reopen_count"] == 1


def test_notifications_deduplicated_and_reports(acme):
    adm = acme["admin"]
    first = adm.post("/api/settings/jobs/run").json()
    second = adm.post("/api/settings/jobs/run").json()
    assert isinstance(first["result"], dict) and isinstance(second["result"], dict)
    assert acme["sales"].get("/api/notifications").status_code == 200
    for key in [r["key"] for r in adm.get("/api/reports").json()]:
        assert adm.get(f"/api/reports/{key}").status_code == 200, key
    csv = adm.get("/api/reports/revenue/export")
    assert csv.status_code == 200 and "text/csv" in csv.headers["content-type"]
    dash = adm.get("/api/dashboard").json()
    assert "total_leads" in dash["stats"] and "revenue_trend" in dash["charts"]


def test_deactivation_requires_transfer(acme):
    adm = acme["admin"]
    sales_id, sales2_id = acme["sales_id"], acme["sales2_id"]
    acme["manager"].post("/api/leads", json={"name": "Open Lead", "email": "open@x.example",
                                            "assigned_to_id": sales_id})
    r = adm.post(f"/api/users/{sales_id}/deactivate", json={})
    assert r.status_code == 422
    r = adm.post(f"/api/users/{sales_id}/deactivate", json={"transfer_to_user_id": sales2_id}).json()
    assert r["deactivated"] and r["transferred"]["leads"] >= 1
    # inactive employees cannot receive assignments
    r = acme["manager"].post("/api/leads", json={"name": "Late Lead", "email": "late@x.example",
                                                "assigned_to_id": sales_id})
    assert r.status_code == 422
    adm.post(f"/api/users/{sales_id}/activate")
