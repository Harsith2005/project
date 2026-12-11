from datetime import date, timedelta


def _lead(s, **kw):
    data = {"name": "Jane Buyer", "company_name": "BuyCo", "email": "jane@buyco.example", "source": "website",
            "estimated_budget": "10000"}
    data.update(kw)
    return s.post("/api/leads", json=data)


def test_lead_validation_and_duplicates(acme):
    m = acme["manager"]
    r = m.post("/api/leads", json={"name": "No Contact"})
    assert r.status_code == 422 and "email or a phone" in r.json()["error"]["message"]
    assert m.post("/api/leads", json={"name": "Bad Email", "email": "not-an-email"}).status_code == 422
    assert _lead(m, email="dup@x.example").status_code == 201
    r = _lead(m, email="DUP@x.example")
    assert r.status_code == 409 and r.json()["error"]["code"] == "duplicate_lead"


def test_sales_exec_sees_only_own_leads(acme):
    lead = _lead(acme["manager"], email="mine@x.example", assigned_to_id=acme["sales2_id"]).json()
    assert acme["sales"].get(f"/api/leads/{lead['id']}").status_code == 403
    assert acme["sales2"].get(f"/api/leads/{lead['id']}").status_code == 200


def test_reassignment_requires_reason(acme):
    lead = _lead(acme["manager"], email="re@x.example", assigned_to_id=acme["sales_id"]).json()
    r = acme["manager"].post(f"/api/leads/{lead['id']}/assign", json={"user_id": acme["sales2_id"]})
    assert r.status_code == 422
    r = acme["manager"].post(f"/api/leads/{lead['id']}/assign", json={"user_id": acme["sales2_id"],
                                                                     "reason": "Territory change"})
    assert r.status_code == 200 and r.json()["assigned_to"]["id"] == acme["sales2_id"]


def test_disqualify_requires_reason(acme):
    lead = _lead(acme["manager"], email="dq@x.example").json()
    assert acme["manager"].post(f"/api/leads/{lead['id']}/status", json={"status": "disqualified"}).status_code == 422
    r = acme["manager"].post(f"/api/leads/{lead['id']}/status", json={"status": "disqualified", "reason": "No budget"})
    assert r.json()["status"] == "disqualified"


def test_full_deal_lifecycle(acme):
    s, m = acme["sales"], acme["manager"]
    lead = _lead(m, email="flow@x.example", assigned_to_id=acme["sales_id"]).json()
    lid = lead["id"]
    # cannot convert before qualified
    conv = {"opportunity_name": "BuyCo CRM", "value": "12000"}
    assert s.post(f"/api/leads/{lid}/convert", json=conv).status_code == 422
    s.post(f"/api/leads/{lid}/status", json={"status": "attempting_contact"})
    s.post(f"/api/leads/{lid}/status", json={"status": "qualified"})
    opp = s.post(f"/api/leads/{lid}/convert", json=conv).json()
    assert s.post(f"/api/leads/{lid}/convert", json=conv).status_code == 409  # no repeated conversion
    oid = opp["id"]
    # stage needing a sent proposal is blocked
    assert s.post(f"/api/opportunities/{oid}/stage", json={"stage": "negotiation"}).status_code == 422
    prop = s.post("/api/proposals", json={"opportunity_id": oid, "title": "CRM", "service_description": "Setup work",
                                          "quantity": "2", "unit_price": "5000", "discount": "500",
                                          "tax_rate": "18"}).json()
    assert prop["current"]["total_amount"] == "11210.00"  # (10000-500)*1.18
    pid = prop["id"]
    assert s.post(f"/api/proposals/{pid}/send", json={"email_client": False}).status_code == 422  # not approved
    s.post(f"/api/proposals/{pid}/submit")
    assert s.post(f"/api/proposals/{pid}/decision", json={"approve": True}).status_code == 403  # exec can't approve
    assert m.post(f"/api/proposals/{pid}/decision", json={"approve": True}).json()["status"] == "approved"
    sent = s.post(f"/api/proposals/{pid}/send", json={"email_client": True}).json()
    assert sent["status"] == "sent" and sent["delivery"]["status"] == "not_sent"
    # revision of a sent proposal creates a new version
    rev = s.put(f"/api/proposals/{pid}/content", json={"service_description": "Setup + training", "quantity": "2",
                                                       "unit_price": "5200", "change_note": "added training"}).json()
    assert rev["current_version"] == 2 and rev["status"] == "draft" and len(rev["versions"]) == 2
    s.post(f"/api/proposals/{pid}/submit")
    m.post(f"/api/proposals/{pid}/decision", json={"approve": True})
    s.post(f"/api/proposals/{pid}/send", json={"email_client": False})
    # close won requires acceptance
    won = {"proposal_id": pid, "final_value": "10400"}
    assert s.post(f"/api/opportunities/{oid}/close-won", json=won).status_code == 422
    assert s.post(f"/api/proposals/{pid}/client-response", json={"response": "accept"}).status_code == 422  # note
    s.post(f"/api/proposals/{pid}/client-response", json={"response": "accept", "note": "Signed PDF received"})
    res = s.post(f"/api/opportunities/{oid}/close-won", json=won).json()
    assert res["opportunity"]["stage"] == "closed_won" and res["onboarding_case_id"]
    assert s.post(f"/api/opportunities/{oid}/close-won", json=won).status_code == 409  # duplicate closure
    # onboarding cannot complete with pending mandatory items
    onb = acme["onboarding"]
    case = onb.get(f"/api/onboarding/{res['onboarding_case_id']}").json()
    assert onb.post(f"/api/onboarding/{case['id']}/complete").status_code == 422
    for a in case["activities"]:
        if a["is_mandatory"]:
            r = onb.patch(f"/api/onboarding/{case['id']}/activities/{a['id']}", json={"status": "not_applicable"})
            assert r.status_code == 422
            onb.patch(f"/api/onboarding/{case['id']}/activities/{a['id']}", json={"status": "completed"})
    done = onb.post(f"/api/onboarding/{case['id']}/complete").json()
    assert done["status"] == "completed"
    acc = acme["admin"].get(f"/api/clients/{res['account_id']}").json()
    assert acc["status"] == "active"
    pytest_state["account_id"] = res["account_id"]


def test_expired_proposal_cannot_be_accepted(acme):
    s, m = acme["sales"], acme["manager"]
    lead = _lead(m, email="exp@x.example", assigned_to_id=acme["sales_id"]).json()
    s.post(f"/api/leads/{lead['id']}/status", json={"status": "qualified"})
    opp = s.post(f"/api/leads/{lead['id']}/convert", json={"opportunity_name": "Exp", "value": "100"}).json()
    p = s.post("/api/proposals", json={"opportunity_id": opp["id"], "title": "Expiring", "service_description": "Svc",
                                       "quantity": "1", "unit_price": "100",
                                       "valid_until": (date.today() + timedelta(days=2)).isoformat()}).json()
    s.post(f"/api/proposals/{p['id']}/submit")
    m.post(f"/api/proposals/{p['id']}/decision", json={"approve": True})
    s.post(f"/api/proposals/{p['id']}/send", json={"email_client": False})
    from app.database.session import SessionLocal
    from app.models import ProposalVersion
    db = SessionLocal()
    v = db.query(ProposalVersion).filter_by(proposal_id=p["id"]).first()
    v.valid_until = date.today() - timedelta(days=3)
    db.commit()
    db.close()
    r = s.post(f"/api/proposals/{p['id']}/client-response", json={"response": "accept", "note": "late"})
    assert r.status_code == 409


def test_follow_up_rules(acme):
    s = acme["sales"]
    t = s.post("/api/tasks", json={"title": "Call back", "due_date": (date.today() + timedelta(days=1)).isoformat()}).json()
    assert s.post(f"/api/tasks/{t['id']}/status", json={"status": "completed"}).status_code == 422
    assert s.post(f"/api/tasks/{t['id']}/reschedule", json={"due_date": date.today().isoformat()}).status_code == 422
    assert s.post(f"/api/tasks/{t['id']}/status", json={"status": "completed", "outcome_notes": "Agreed demo"}).json()[
        "status"] == "completed"


pytest_state = {}
