"""Development seed data.

Usage (from the backend folder, after `alembic upgrade head`):
    python -m scripts.seed            # seed if the demo org does not exist yet
    python -m scripts.seed --reset    # wipe ALL data in the database and re-seed (development only)

All demo accounts use the password:  Demo@1234
"""
import random
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.api.deps import Ctx
from app.core.config import settings
from app.core.permissions import ROLES
from app.database.session import SessionLocal, engine
from app.models import (Account, Communication, Contract, Invoice, OnboardingCase, Organization,
                        OrganizationMembership, ServiceWorkItem, Subscription, Task, User)
from app.schemas.crm import LeadConvertIn, LeadCreate
from app.services import finance_service as fin
from app.services import lead_service, onboarding_service, sales_service, ticket_service
from app.services.auth_service import create_organization, create_user, role_by_key, sync_roles_permissions
from app.services.common import next_code
from app.services.scheduling import run_all_jobs
from app.utils.timeutils import utcnow

PASSWORD = "Demo@1234"
random.seed(42)

STAFF = [
    # email, name, role, department, title
    ("admin@acme.test", "Aarav Mehta", "org_admin", "Management", "Head of Operations"),
    ("manager@acme.test", "Priya Sharma", "sales_manager", "Sales", "Sales Manager"),
    ("sales1@acme.test", "Rohan Gupta", "sales_executive", "Sales", "Account Executive"),
    ("sales2@acme.test", "Neha Iyer", "sales_executive", "Sales", "Account Executive"),
    ("onboarding@acme.test", "Kabir Singh", "onboarding_executive", "Onboarding", "Onboarding Specialist"),
    ("accounts@acme.test", "Ananya Rao", "account_manager", "Accounts", "Account Manager"),
    ("service@acme.test", "Vikram Nair", "service_executive", "Delivery", "Service Engineer"),
    ("support@acme.test", "Meera Joshi", "support_executive", "Support", "Support Specialist"),
    ("finance@acme.test", "Arjun Kapoor", "finance_executive", "Finance", "Finance Executive"),
    ("management@acme.test", "Sanjana Verma", "management", "Management", "Director"),
]

COMPANIES = [
    ("Bluewave Logistics", "Fleet tracking CRM rollout", "Website", 850000),
    ("Nimbus Healthcare", "Patient engagement portal", "Referral", 1200000),
    ("Kite Retail", "Omnichannel sales dashboard", "Campaign", 450000),
    ("Orion Fintech", "Lead scoring automation", "Social Media", 990000),
    ("Saffron Foods", "Distributor portal", "Email", 300000),
    ("Zenith Realty", "Property CRM customisation", "Website", 650000),
    ("Lumen Education", "Admissions pipeline", "Referral", 520000),
    ("Atlas Manufacturing", "Dealer management module", "Manual", 1500000),
    ("Pixel Studios", "Client project tracker", "Social Media", 220000),
    ("Verdant Energy", "Field service integration", "Campaign", 780000),
    ("Harbor Insurance", "Agent onboarding workflow", "Website", 1100000),
    ("Crescent Hotels", "Guest loyalty CRM", "Email", 400000),
    ("Quantum Labs", "Research partner CRM", "Referral", 360000),
    ("Monsoon Travels", "Booking enquiries pipeline", "Website", 280000),
    ("Ironclad Security", "Contract renewals tracker", "Manual", 600000),
    ("Bloom Cosmetics", "Influencer campaign CRM", "Social Media", 190000),
    ("Summit Consulting", "Proposal automation", "Referral", 450000),
    ("Coral Pharma", "Medical rep visit tracking", "Campaign", 1300000),
]
FIRST = ["Ishaan", "Diya", "Aditya", "Kavya", "Arnav", "Sara", "Vivaan", "Myra", "Reyansh", "Anika", "Dev", "Tara",
         "Kian", "Zara", "Yash", "Ira", "Om", "Riya"]
LAST = ["Malhotra", "Bose", "Chopra", "Desai", "Reddy", "Pillai", "Khanna", "Bhat", "Menon", "Saxena", "Arora",
        "Das", "Kulkarni", "Sethi", "Ghosh", "Patel", "Jain", "Shetty"]


def ctx_for(db, user: User, org_id: int) -> Ctx:
    m = db.query(OrganizationMembership).filter_by(user_id=user.id, organization_id=org_id).first()
    role = m.role.key
    return Ctx(user=user, membership=m, org_id=org_id, role=role, perms=set(ROLES[role]["perms"]), ip="seed")


def backdate(obj, days_ago: int):
    dt = utcnow() - timedelta(days=days_ago, hours=random.randint(0, 8))
    obj.created_at = dt
    return dt


def proposal_flow(db, sales_ctx, mgr_ctx, opp, amount, accept=True, send=True):
    data = SimpleNamespace(title=f"{opp.name} – Proposal", client_name=None, client_email=None, client_address=None,
                           service_description=f"Implementation of {opp.name}: discovery, configuration, data "
                                               "migration, training and 3 months hypercare.",
                           quantity=Decimal("1"), unit_price=Decimal(amount), discount=Decimal(amount) * Decimal("0.05"),
                           tax_rate=Decimal("18"), payment_terms="50% on signing, 50% on go-live. Net 15.",
                           delivery_timeline="8–10 weeks", valid_until=date.today() + timedelta(days=30))
    p = sales_service.create_proposal(db, sales_ctx, opp, data)
    sales_service.submit_for_approval(db, sales_ctx, p)
    sales_service.decide_approval(db, mgr_ctx, p, True, None)
    if send:
        sales_service.mark_sent(db, sales_ctx, p)
        if accept:
            sales_service.client_response(db, sales_ctx, p, "accept", "Signed acceptance received by email", False)
    db.flush()
    return p


def seed():
    db = SessionLocal()
    try:
        sync_roles_permissions(db)
        if db.query(Organization).filter_by(slug="acme-digital-solutions").first():
            print("Demo data already present. Use --reset to recreate.")
            return

        # ------------------------------------------------------------ platform admin
        superadmin = create_user(db, email="superadmin@sales360.dev", full_name="Platform Admin", password=PASSWORD,
                                 is_platform_admin=True)
        admin = create_user(db, email=STAFF[0][0], full_name=STAFF[0][1], password=PASSWORD, job_title=STAFF[0][4])
        org = create_organization(db, name="Acme Digital Solutions", admin=admin, industry="IT Services",
                                  timezone="Asia/Kolkata", currency="INR")
        org.email, org.phone = "hello@acme.test", "+91 80 4000 1234"
        org.address = "4th Floor, Prestige Tech Park\nBengaluru, KA 560103, India"
        org.default_tax_rate = Decimal("18")
        sub = db.query(Subscription).filter_by(organization_id=org.id).first()
        sub.plan, sub.status, sub.seats = "growth", "active", 25
        db.add(OrganizationMembership(organization_id=org.id, user_id=superadmin.id,
                                      role_id=role_by_key(db, "platform_super_admin").id, department="Platform"))
        users = {"admin": admin}
        for email, name, role, dept, title in STAFF[1:]:
            u = create_user(db, email=email, full_name=name, password=PASSWORD, job_title=title)
            db.add(OrganizationMembership(organization_id=org.id, user_id=u.id, role_id=role_by_key(db, role).id,
                                          department=dept))
            users[email.split("@")[0]] = u
        db.flush()
        mgr = users["manager"]
        for key in ("sales1", "sales2"):
            m = db.query(OrganizationMembership).filter_by(user_id=users[key].id, organization_id=org.id).first()
            m.reporting_manager_id = mgr.id
        C = {k: ctx_for(db, u, org.id) for k, u in users.items()}
        org.lead_auto_assign = True

        # ------------------------------------------------------------ leads
        statuses = ["new", "attempting_contact", "qualified", "nurturing", "disqualified", "qualified", "qualified",
                    "attempting_contact", "qualified", "qualified", "qualified", "qualified", "new", "nurturing",
                    "qualified", "attempting_contact", "qualified", "qualified"]
        leads = []
        for i, (company, need, source, budget) in enumerate(COMPANIES):
            owner = "sales1" if i % 2 == 0 else "sales2"
            data = LeadCreate(name=f"{FIRST[i]} {LAST[i]}", company_name=company,
                              email=f"{FIRST[i].lower()}.{LAST[i].lower()}@{company.split()[0].lower()}.test",
                              phone=f"+91 98{random.randint(10000000, 99999999)}", customer_type="business",
                              source=source.lower().replace(" ", "_"), interested_service=need,
                              estimated_budget=Decimal(budget), requirement=f"{company} needs {need.lower()}.",
                              priority=random.choice(["low", "medium", "high", "high", "urgent"]),
                              assigned_to_id=users[owner].id if i != 12 else None)
            lead = lead_service.create_lead(db, C["manager"], data)
            backdate(lead, 170 - i * 9)
            st = statuses[i]
            if st in ("attempting_contact", "qualified", "nurturing"):
                lead_service.change_status(db, C["manager"], lead, "attempting_contact", None)
                if st != "attempting_contact":
                    lead_service.change_status(db, C["manager"], lead, st, None)
            elif st == "disqualified":
                lead_service.change_status(db, C["manager"], lead, "disqualified", "No budget this financial year")
            leads.append(lead)
        # a couple of fresh unassigned leads for the queue
        org.lead_auto_assign = False
        for n, (nm, co) in enumerate([("Farah Khan", "Nova Biotech"), ("Rahul Bajaj", "Peak Fitness")]):
            l = lead_service.create_lead(db, C["manager"], LeadCreate(
                name=nm, company_name=co, email=f"{nm.split()[0].lower()}@{co.split()[0].lower()}.test",
                source="website", interested_service="CRM onboarding", estimated_budget=Decimal(250000 + n * 50000)))
            leads.append(l)
        org.lead_auto_assign = True
        db.flush()

        # ------------------------------------------------------------ opportunities
        qualified = [l for l in leads if l.status == "qualified"]
        opps = []
        for i, lead in enumerate(qualified):
            owner_key = "sales1" if lead.assigned_to_id == users["sales1"].id else "sales2"
            opp = lead_service.convert_lead(db, C[owner_key], lead, LeadConvertIn(
                opportunity_name=f"{lead.company_name} – {lead.interested_service}",
                value=lead.estimated_budget, expected_close_date=date.today() + timedelta(days=15 + i * 9),
                probability=20))
            backdate(opp, max(5, 150 - i * 12))
            opps.append((opp, owner_key))
        db.flush()

        plan = ["won", "won", "won", "won", "lost", "won", "negotiation", "awaiting", "sent", "prep", "lost", "req"]
        won_info = []
        for i, (opp, owner_key) in enumerate(opps):
            action = plan[i] if i < len(plan) else "req"
            sctx = C[owner_key]
            if action in ("won", "negotiation", "awaiting", "sent"):
                p = proposal_flow(db, sctx, C["manager"], opp, opp.value, accept=action in ("won", "awaiting"))
                if action == "negotiation":
                    sales_service.move_stage(db, sctx, opp, "negotiation", "Client negotiating payment terms")
                if action == "won":
                    final = (opp.value * Decimal("0.95")).quantize(Decimal("1"))
                    months_ago = [5, 4, 3, 2, 1, 0][len(won_info) % 6]
                    closure = date.today() - timedelta(days=30 * months_ago + 3)
                    res = sales_service.close_won(db, sctx, opp, proposal_id=p.id, final_value=final,
                                                  closure_date=closure, contract_months=12,
                                                  contract_start_date=closure)
                    won_info.append((opp, res, final, closure))
            elif action == "prep":
                data = SimpleNamespace(title=f"{opp.name} – Draft", client_name=None, client_email=None,
                                       client_address=None, service_description="Scope being finalised",
                                       quantity=Decimal("1"), unit_price=opp.value, discount=Decimal("0"),
                                       tax_rate=Decimal("18"), payment_terms="Net 30", delivery_timeline="6 weeks",
                                       valid_until=None)
                sales_service.create_proposal(db, sctx, opp, data)
            elif action == "lost":
                sales_service.close_lost(db, sctx, opp, "competitor" if i % 2 else "price",
                                         "Client chose a cheaper local vendor.")
                opp.closed_at = utcnow() - timedelta(days=20 + i * 7)
        db.flush()

        # ------------------------------------------------------------ onboarding & accounts
        for idx, (opp, res, final, closure) in enumerate(won_info):
            acc = db.get(Account, res["account_id"])
            acc.account_manager_id = users["accounts"].id
            acc.billing_address = f"{random.randint(10, 400)}, {random.choice(['MG Road', 'Ring Road', 'Link Road'])}"
            acc.billing_city = random.choice(["Bengaluru", "Mumbai", "Pune", "Hyderabad", "Chennai"])
            acc.billing_country = "India"
            case = db.get(OnboardingCase, res["onboarding_case_id"])
            if idx < len(won_info) - 2:  # older deals: onboarding completed
                for a in case.activities:
                    onboarding_service.update_activity(db, C["onboarding"], a, {"status": "completed" if a.is_mandatory
                                                                               else "not_applicable"})
                onboarding_service.complete_case(db, C["onboarding"], case)
            else:
                for a in case.activities[:3]:
                    onboarding_service.update_activity(db, C["onboarding"], a, {"status": "completed"})
                case.activities[3].status = "in_progress"
        db.flush()

        # one contract close to expiry for the renewal workflow
        first_contract = db.get(Contract, won_info[0][1]["contract_id"])
        first_contract.start_date = date.today() - timedelta(days=340)
        first_contract.end_date = date.today() + timedelta(days=25)

        # client portal user
        portal_acc = db.get(Account, won_info[1][1]["account_id"])
        client = create_user(db, email="client@acme.test", full_name="Deepa Menon (Client)", password=PASSWORD)
        db.add(OrganizationMembership(organization_id=org.id, user_id=client.id, role_id=role_by_key(db, "client").id,
                                      account_id=portal_acc.id))
        db.flush()

        # ------------------------------------------------------------ invoices & payments
        fctx, actx = C["finance"], C["admin"]
        for idx, (opp, res, final, closure) in enumerate(won_info):
            acc = db.get(Account, res["account_id"])
            half = (final / 2).quantize(Decimal("0.01"))
            for part, offset in ((1, 0), (2, 45)):
                inv_date = closure + timedelta(days=offset)
                if inv_date > date.today():
                    continue
                item = SimpleNamespace(description=f"{opp.name} – milestone {part}", quantity=Decimal("1"),
                                       unit_price=half, discount=Decimal("0"), tax_rate=Decimal("18"))
                items, totals = fin.build_items(org.id, [item])
                inv = Invoice(organization_id=org.id, code=next_code(db, org.id, "invoice_draft", "IV-"),
                              account_id=acc.id, contract_id=res["contract_id"], billing_name=acc.name,
                              billing_address=f"{acc.billing_address}\n{acc.billing_city}, India",
                              invoice_date=inv_date, due_date=inv_date + timedelta(days=15), currency="INR",
                              status="draft", created_by_id=users["finance"].id, items=items)
                fin.apply_totals(inv, totals)
                db.add(inv)
                db.flush()
                fin.approve_and_issue(db, actx, inv)
                inv.issued_at = datetime.combine(inv_date, time(10))
                # payment behaviour: older invoices paid, one partial, one overdue unpaid
                scenario = (idx + part) % 4
                if inv.due_date < date.today() - timedelta(days=5) and scenario != 3:
                    amt = inv.total if scenario != 2 else (inv.total * Decimal("0.4")).quantize(Decimal("0.01"))
                    pay = fin.record_payment(db, fctx, inv, amount=amt, method=random.choice(["bank_transfer", "online"]),
                                             payment_date=inv.due_date - timedelta(days=2),
                                             reference=f"UTR{random.randint(10**9, 10**10 - 1)}", notes=None,
                                             idempotency_key=None)
                    fin.confirm_payment(db, fctx, pay)
                    pay.confirmed_at = datetime.combine(pay.payment_date, time(16))
                fin.refresh_status(db, inv)
        db.flush()
        # one pending (unconfirmed) payment and one draft invoice
        open_inv = db.query(Invoice).filter(Invoice.organization_id == org.id,
                                            Invoice.status.in_(("issued", "overdue"))).first()
        if open_inv:
            fin.record_payment(db, fctx, open_inv, amount=(open_inv.outstanding / 4).quantize(Decimal("0.01")),
                               method="bank_transfer", payment_date=date.today(), reference="UTR-PENDING-001",
                               notes="Client shared transfer screenshot; awaiting bank statement", idempotency_key=None)
        acc0 = db.get(Account, won_info[-1][1]["account_id"])
        items, totals = fin.build_items(org.id, [SimpleNamespace(description="Additional training sessions (2 days)",
                                                                 quantity=Decimal("2"), unit_price=Decimal("35000"),
                                                                 discount=Decimal("5000"), tax_rate=Decimal("18"))])
        draft = Invoice(organization_id=org.id, code=next_code(db, org.id, "invoice_draft", "IV-"), account_id=acc0.id,
                        billing_name=acc0.name, invoice_date=date.today(), due_date=date.today() + timedelta(days=30),
                        currency="INR", status="draft", created_by_id=users["finance"].id, items=items)
        fin.apply_totals(draft, totals)
        db.add(draft)
        db.flush()

        # ------------------------------------------------------------ support tickets
        accs = [db.get(Account, r["account_id"]) for _, r, _, _ in won_info]
        samples = [("Unable to export dashboard to PDF", "critical"), ("Sync delay with mobile app", "high"),
                   ("Request: add custom field to leads", "low"), ("Login OTP not received", "high"),
                   ("Report totals mismatch", "medium"), ("How to bulk import contacts?", "low")]
        for i, (subject, prio) in enumerate(samples):
            t = ticket_service.create_ticket(db, C["support"], account_id=accs[i % len(accs)].id, subject=subject,
                                             description=f"{subject}. Reported by client admin.", priority=prio)
            created = backdate(t, [0, 1, 3, 6, 10, 15][i])
            t.response_due_at, t.due_at = ticket_service.compute_sla(org, prio, created)
            if i in (2, 4, 5):
                ticket_service.add_message(db, C["support"], t, "Thanks for reaching out – we are looking into it.",
                                           False, False)
                t.first_response_at = created + timedelta(hours=1)
                t.response_breached = t.first_response_at > t.response_due_at
            if i in (4, 5):
                ticket_service.change_status(db, C["support"], t, "resolved", "Guided the client through the fix.")
                t.resolved_at = created + timedelta(hours=10 + i)
                t.resolution_breached = t.resolved_at > t.due_at
            if i == 5:
                ticket_service.change_status(db, C["support"], t, "closed", None)
            if i == 1:
                ticket_service.add_message(db, C["support"], t, "Suspect the webhook retry queue – checking logs.",
                                           True, False)

        # ------------------------------------------------------------ service work
        for i, acc in enumerate(accs[:4]):
            ct = db.query(Contract).filter_by(account_id=acc.id).first()
            for title, wtype, status in (("Go-live configuration", "delivery", "in_progress" if i % 2 else "completed"),
                                         ("Monthly health check", "maintenance", "pending")):
                w = ServiceWorkItem(organization_id=org.id, code=next_code(db, org.id, "work", "WK-"), title=title,
                                    work_type=wtype, account_id=acc.id, contract_id=ct.id if ct else None,
                                    assigned_to_id=users["service"].id, start_date=date.today() - timedelta(days=10),
                                    due_date=date.today() + timedelta(days=5 + i), priority="medium", status=status,
                                    progress=100 if status == "completed" else 40 if status == "in_progress" else 0,
                                    acceptance_criteria="Client signs off on UAT checklist",
                                    recurrence="monthly" if wtype == "maintenance" else "none",
                                    completed_at=utcnow() if status == "completed" else None)
                db.add(w)
        db.add(ServiceWorkItem(organization_id=org.id, code=next_code(db, org.id, "work", "WK-"),
                               title="Custom WhatsApp integration", work_type="change_request", account_id=accs[0].id,
                               description="Client asked for a WhatsApp notification channel (not in SOW).",
                               assigned_to_id=users["service"].id, priority="high", status="pending",
                               is_out_of_scope=True, approval_status="pending",
                               acceptance_criteria="Messages delivered for lead assignment events"))

        # ------------------------------------------------------------ follow-ups
        open_leads = [l for l in leads if l.status in ("new", "assigned", "attempting_contact", "nurturing")]
        for i, l in enumerate(open_leads):
            owner = l.assigned_to_id or users["sales1"].id
            due = date.today() + timedelta(days=[-3, -1, 0, 1, 2, 4, 6, 9][i % 8])
            t = Task(organization_id=org.id, code=next_code(db, org.id, "task", "TK-"),
                     title=random.choice(["Discovery call", "Send case study", "Demo follow-up", "Pricing call"])
                     + f" – {l.company_name}", lead_id=l.id, assigned_to_id=owner, created_by_id=mgr.id,
                     due_date=due, due_time=time(10 + i % 7, 0), priority=random.choice(["medium", "high"]),
                     status="scheduled")
            db.add(t)
        done = Task(organization_id=org.id, code=next_code(db, org.id, "task", "TK-"), title="Intro call – Kite Retail",
                    assigned_to_id=users["sales1"].id, created_by_id=users["sales1"].id,
                    due_date=date.today() - timedelta(days=8), status="completed",
                    outcome_notes="Interested; wants a demo for the regional team.", completed_at=utcnow() - timedelta(days=8))
        db.add(done)

        # ------------------------------------------------------------ communications
        for i, acc in enumerate(accs):
            for ch, subj, body, internal in (
                    ("email", "Welcome to Acme Digital", "Welcome aboard! Your onboarding specialist will reach out.", False),
                    ("call", "Kickoff call", "Discussed timelines and stakeholders. Next: share data templates.", False),
                    ("note", "Internal: payment risk", "Finance flagged slow approvals on client side.", True)):
                db.add(Communication(organization_id=org.id, code=next_code(db, org.id, "comm", "CM-"), channel=ch,
                                     direction="internal" if internal else "outbound", subject=subj, body=body,
                                     sender="accounts@acme.test", recipient=acc.email, is_internal=internal,
                                     occurred_at=utcnow() - timedelta(days=random.randint(1, 40)),
                                     delivery_status="logged", delivery_detail="Recorded manually", account_id=acc.id,
                                     created_by_id=users["accounts"].id))
        db.commit()

        # ------------------------------------------------------------ second tenant (isolation demo)
        g_admin = create_user(db, email="admin@globex.test", full_name="Grace Hopper", password=PASSWORD)
        globex = create_organization(db, name="Globex Corporation", admin=g_admin, industry="Manufacturing",
                                     timezone="America/New_York", currency="USD")
        gctx = ctx_for(db, g_admin, globex.id)
        for nm in ("Hank Scorpio", "Frank Grimes"):
            lead_service.create_lead(db, gctx, LeadCreate(name=nm, company_name="Globex Partner",
                                                          email=f"{nm.split()[0].lower()}@partner.test",
                                                          source="referral"))
        db.commit()

        result = run_all_jobs(db)
        db.commit()
        print("Background jobs after seed:", result)
        print("\nSeed complete. Password for every account:", PASSWORD)
        print("  superadmin@sales360.dev  (Platform Super Admin)")
        for email, name, role, *_ in STAFF:
            print(f"  {email:<24} {ROLES[role]['label']}")
        print("  client@acme.test         Client (portal)")
        print("  admin@globex.test        Organization Admin of a second, isolated tenant")
    finally:
        db.close()


def reset_database():
    """Development only: delete the SQLite file and rebuild the schema with Alembic."""
    if settings.is_production:
        sys.exit("Refusing to reset a production database.")
    if not settings.DATABASE_URL.startswith("sqlite:///"):
        sys.exit("--reset only supports SQLite. Drop/recreate other databases manually, then run migrations.")
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    engine.dispose()
    db_file = Path(settings.resolved_database_url.replace("sqlite:///", "", 1))
    for suffix in ("", "-wal", "-shm"):
        f = Path(f"{db_file}{suffix}")
        if f.exists():
            f.unlink()
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    print("Database recreated.")


if __name__ == "__main__":
    if "--reset" in sys.argv:
        reset_database()
    seed()
