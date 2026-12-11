from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.core.errors import BusinessRuleError
from app.database.session import get_db
from app.models import (Account, AuditLog, Communication, Contact, Contract, Invoice, OnboardingCase, Opportunity,
                        Organization, Payment, ServiceWorkItem, SupportTicket, Task)
from app.schemas.common import Page, ReasonIn
from app.schemas.crm import (AccountIn, AccountOut, AccountUpdate, ContactIn, ContactOut, ContactUpdate, ContractIn,
                             ContractOut, OpportunityOut)
from app.services import client_service as svc
from app.services.common import (apply_changes, apply_sort, audit, ensure_account, ensure_member, get_scoped,
                                 history, next_code, paginate, scoped, search_filter)
from app.services.notifications import notify
from app.utils.timeutils import today

router = APIRouter(prefix="/clients", tags=["Clients, contacts & contracts"])


# ------------------------------------------------------------------ contacts
@router.get("/contacts", response_model=Page[ContactOut])
def list_contacts(p: PageParams = Depends(), account_id: int | None = None,
                  ctx: Ctx = Depends(require("clients.view")), db: Session = Depends(get_db)):
    q = scoped(db, Contact, ctx.org_id)
    if account_id:
        q = q.filter(Contact.account_id == account_id)
    q = search_filter(q, p.search, Contact.first_name, Contact.last_name, Contact.email, Contact.phone)
    return paginate(apply_sort(q, Contact, p.sort, {"first_name", "created_at", "email"}, "first_name"),
                    p.page, p.page_size)


@router.post("/contacts", response_model=ContactOut, status_code=201)
def create_contact(data: ContactIn, ctx: Ctx = Depends(require("clients.manage")), db: Session = Depends(get_db)):
    ensure_account(db, ctx.org_id, data.account_id)
    c = Contact(organization_id=ctx.org_id, **{**data.model_dump(), "email": data.email.lower() if data.email else None})
    if c.is_primary and c.account_id:
        scoped(db, Contact, ctx.org_id).filter(Contact.account_id == c.account_id).update({Contact.is_primary: False})
    db.add(c)
    db.flush()
    audit(db, ctx, "contact.created", "contact", c.id, f"Contact {c.first_name} {c.last_name or ''} created")
    db.commit()
    db.refresh(c)
    return c


@router.patch("/contacts/{cid}", response_model=ContactOut)
def update_contact(cid: int, data: ContactUpdate, ctx: Ctx = Depends(require("clients.manage")),
                   db: Session = Depends(get_db)):
    c = get_scoped(db, Contact, cid, ctx.org_id, "Contact")
    payload = data.model_dump(exclude_unset=True)
    if payload.get("account_id"):
        ensure_account(db, ctx.org_id, payload["account_id"])
    if payload.get("is_primary") and (payload.get("account_id") or c.account_id):
        scoped(db, Contact, ctx.org_id).filter(Contact.account_id == (payload.get("account_id") or c.account_id),
                                               Contact.id != c.id).update({Contact.is_primary: False})
    changes = apply_changes(c, payload)
    if changes:
        audit(db, ctx, "contact.updated", "contact", c.id, "Contact updated", changes)
    db.commit()
    db.refresh(c)
    return c


@router.delete("/contacts/{cid}", status_code=204)
def delete_contact(cid: int, ctx: Ctx = Depends(require("clients.manage")), db: Session = Depends(get_db)):
    c = get_scoped(db, Contact, cid, ctx.org_id, "Contact")
    audit(db, ctx, "contact.deleted", "contact", c.id, f"Contact {c.first_name} deleted")
    db.delete(c)
    db.commit()


# ------------------------------------------------------------------ contracts
@router.get("/contracts", response_model=Page[ContractOut])
def list_contracts(p: PageParams = Depends(), status: str | None = None, account_id: int | None = None,
                   expiring_within_days: int | None = None, ctx: Ctx = Depends(require("clients.view")),
                   db: Session = Depends(get_db)):
    q = scoped(db, Contract, ctx.org_id)
    if status:
        q = q.filter(Contract.status.in_(status.split(",")))
    if account_id:
        q = q.filter(Contract.account_id == account_id)
    if expiring_within_days is not None:
        from datetime import timedelta
        q = q.filter(Contract.status == "active", Contract.end_date <= today() + timedelta(days=expiring_within_days))
    q = search_filter(q, p.search, Contract.title, Contract.code)
    return paginate(apply_sort(q, Contract, p.sort, {"end_date", "start_date", "value", "created_at"}, "end_date"),
                    p.page, p.page_size)


@router.post("/contracts", response_model=ContractOut, status_code=201)
def create_contract(data: ContractIn, ctx: Ctx = Depends(require("contracts.manage")),
                    db: Session = Depends(get_db)):
    acc = ensure_account(db, ctx.org_id, data.account_id)
    org = db.get(Organization, ctx.org_id)
    c = Contract(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "contract", "CT-"),
                 **{**data.model_dump(), "currency": (data.currency or org.currency).upper()})
    db.add(c)
    db.flush()
    audit(db, ctx, "contract.created", "contract", c.id, f"Contract {c.code} created for {acc.name}")
    db.commit()
    db.refresh(c)
    return c


@router.post("/contracts/{cid}/renewal-opportunity", response_model=OpportunityOut, status_code=201)
def renewal_opportunity(cid: int, ctx: Ctx = Depends(require("contracts.manage")), db: Session = Depends(get_db)):
    c = get_scoped(db, Contract, cid, ctx.org_id, "Contract")
    opp = svc.create_renewal_opportunity(db, ctx.user_id, c)
    audit(db, ctx, "contract.renewal_started", "contract", c.id, f"Renewal opportunity {opp.code} created")
    notify(db, ctx.org_id, opp.owner_id, type="contract_renewal", title="Renewal opportunity created",
           message=f"{opp.code} · {c.account.name}", entity_type="opportunity", entity_id=opp.id,
           event_key=f"renewal_opp:{opp.id}")
    db.commit()
    db.refresh(opp)
    return opp


@router.post("/contracts/{cid}/terminate", response_model=ContractOut)
def terminate_contract(cid: int, data: ReasonIn, ctx: Ctx = Depends(require("contracts.manage")),
                       db: Session = Depends(get_db)):
    c = get_scoped(db, Contract, cid, ctx.org_id, "Contract")
    if c.status != "active":
        raise BusinessRuleError("Only active contracts can be terminated.")
    from app.utils.timeutils import utcnow
    c.status, c.terminated_at, c.termination_reason = "terminated", utcnow(), data.reason
    audit(db, ctx, "contract.terminated", "contract", c.id, f"Terminated: {data.reason}")
    db.commit()
    db.refresh(c)
    return c


# ------------------------------------------------------------------ accounts
@router.get("", response_model=Page[AccountOut])
def list_accounts(p: PageParams = Depends(), status: str | None = None, account_manager_id: int | None = None,
                  ctx: Ctx = Depends(require("clients.view")), db: Session = Depends(get_db)):
    q = scoped(db, Account, ctx.org_id)
    if status:
        q = q.filter(Account.status.in_(status.split(",")))
    if account_manager_id:
        q = q.filter(Account.account_manager_id == account_manager_id)
    q = search_filter(q, p.search, Account.name, Account.code, Account.email, Account.phone)
    return paginate(apply_sort(q, Account, p.sort, {"name", "created_at", "health_score", "status"}, "name"),
                    p.page, p.page_size)


@router.post("", response_model=AccountOut, status_code=201)
def create_account(data: AccountIn, ctx: Ctx = Depends(require("clients.manage")), db: Session = Depends(get_db)):
    ensure_member(db, ctx.org_id, data.account_manager_id, label="Account manager")
    if scoped(db, Account, ctx.org_id).filter(Account.name.ilike(data.name)).first():
        raise BusinessRuleError("A client with this name already exists.")
    a = Account(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "account", "CL-"), status="prospect",
                **data.model_dump())
    db.add(a)
    db.flush()
    audit(db, ctx, "client.created", "account", a.id, f"Client {a.code} created")
    db.commit()
    db.refresh(a)
    return a


@router.get("/{aid}", response_model=AccountOut)
def get_account(aid: int, ctx: Ctx = Depends(require("clients.view")), db: Session = Depends(get_db)):
    return get_scoped(db, Account, aid, ctx.org_id, "Client")


@router.patch("/{aid}", response_model=AccountOut)
def update_account(aid: int, data: AccountUpdate, ctx: Ctx = Depends(require("clients.manage")),
                   db: Session = Depends(get_db)):
    a = get_scoped(db, Account, aid, ctx.org_id, "Client")
    payload = data.model_dump(exclude_unset=True)
    if "account_manager_id" in payload and payload["account_manager_id"] != a.account_manager_id:
        ensure_member(db, ctx.org_id, payload["account_manager_id"], label="Account manager")
        notify(db, ctx.org_id, payload["account_manager_id"], type="task_assigned", title="Client assigned to you",
               message=f"You are now the account manager for {a.name}.", entity_type="account", entity_id=a.id,
               event_key=f"am:{a.id}:{payload['account_manager_id']}")
    if payload.get("status") == "inactive" and not a.offboarded_at:
        raise BusinessRuleError("Use the Offboard action to make a client inactive.")
    changes = apply_changes(a, payload)
    if changes:
        audit(db, ctx, "client.updated", "account", a.id, "Client updated", changes)
    db.commit()
    db.refresh(a)
    return a


@router.get("/{aid}/summary")
def summary(aid: int, ctx: Ctx = Depends(require("clients.view")), db: Session = Depends(get_db)):
    a = get_scoped(db, Account, aid, ctx.org_id, "Client")
    return svc.account_summary(db, a)


@router.post("/{aid}/health/refresh")
def refresh_health(aid: int, ctx: Ctx = Depends(require("clients.manage")), db: Session = Depends(get_db)):
    a = get_scoped(db, Account, aid, ctx.org_id, "Client")
    score = svc.refresh_health(db, a)
    db.commit()
    return {"health_score": score, "status": a.status}


@router.post("/{aid}/offboard", response_model=AccountOut)
def offboard(aid: int, data: ReasonIn, ctx: Ctx = Depends(require("contracts.manage")),
             db: Session = Depends(get_db)):
    a = get_scoped(db, Account, aid, ctx.org_id, "Client")
    svc.offboard(db, ctx, a, data.reason)
    db.commit()
    db.refresh(a)
    return a


@router.get("/{aid}/related/{kind}")
def related(aid: int, kind: str, ctx: Ctx = Depends(require("clients.view")), db: Session = Depends(get_db)):
    """Data for the client profile tabs."""
    get_scoped(db, Account, aid, ctx.org_id, "Client")
    from app.api.routes.invoices import invoice_out
    from app.api.routes.payments import payment_out
    from app.schemas.crm import CommunicationOut
    org = ctx.org_id
    if kind == "opportunities":
        rows = scoped(db, Opportunity, org).filter(Opportunity.account_id == aid).order_by(Opportunity.created_at.desc())
        return [OpportunityOut.model_validate(o).model_dump(mode="json") for o in rows]
    if kind == "communications":
        q = scoped(db, Communication, org).filter(Communication.account_id == aid)
        if not ctx.has("comms.internal"):
            q = q.filter(Communication.is_internal.is_(False))
        return [CommunicationOut.model_validate(c).model_dump(mode="json")
                for c in q.order_by(Communication.occurred_at.desc()).limit(200)]
    if kind == "contracts":
        rows = scoped(db, Contract, org).filter(Contract.account_id == aid).order_by(Contract.start_date.desc())
        return [ContractOut.model_validate(c).model_dump(mode="json") for c in rows]
    if kind == "services":
        rows = scoped(db, ServiceWorkItem, org).filter(ServiceWorkItem.account_id == aid).order_by(
            ServiceWorkItem.created_at.desc())
        from app.api.routes.services import work_out
        return [work_out(w) for w in rows]
    if kind == "invoices":
        ctx.require("invoices.view")
        rows = scoped(db, Invoice, org).filter(Invoice.account_id == aid).order_by(Invoice.created_at.desc())
        return [invoice_out(i, items=False) for i in rows]
    if kind == "payments":
        ctx.require("payments.view")
        rows = scoped(db, Payment, org).filter(Payment.account_id == aid).order_by(Payment.payment_date.desc())
        return [payment_out(p) for p in rows]
    if kind == "tickets":
        ctx.require("tickets.view")
        from app.api.routes.tickets import ticket_out
        rows = scoped(db, SupportTicket, org).filter(SupportTicket.account_id == aid).order_by(
            SupportTicket.created_at.desc())
        return [ticket_out(t) for t in rows]
    if kind == "onboarding":
        rows = scoped(db, OnboardingCase, org).filter(OnboardingCase.account_id == aid).all()
        return [{"id": c.id, "code": c.code, "status": c.status, "created_at": c.created_at} for c in rows]
    raise BusinessRuleError("Unknown related data type.")


@router.get("/{aid}/timeline")
def timeline(aid: int, ctx: Ctx = Depends(require("clients.view")), db: Session = Depends(get_db)):
    """Unified chronological activity timeline for a client."""
    a = get_scoped(db, Account, aid, ctx.org_id, "Client")
    org = ctx.org_id
    events = []
    q = scoped(db, Communication, org).filter(Communication.account_id == aid)
    if not ctx.has("comms.internal"):
        q = q.filter(Communication.is_internal.is_(False))
    for c in q.order_by(Communication.occurred_at.desc()).limit(100):
        events.append({"type": "communication", "subtype": c.channel, "at": c.occurred_at,
                       "title": c.subject or c.channel.title(), "body": c.body[:300], "internal": c.is_internal,
                       "status": c.delivery_status, "by": c.created_by.full_name if c.created_by else None})
    for t in scoped(db, Task, org).filter(Task.account_id == aid).order_by(Task.created_at.desc()).limit(50):
        events.append({"type": "task", "subtype": t.status, "at": t.completed_at or t.created_at,
                       "title": t.title, "body": t.outcome_notes or t.description or "", "status": t.status})
    for tk in scoped(db, SupportTicket, org).filter(SupportTicket.account_id == aid).limit(50):
        events.append({"type": "ticket", "subtype": tk.priority, "at": tk.created_at,
                       "title": f"{tk.code} · {tk.subject}", "body": tk.description[:300], "status": tk.status})
    for inv in scoped(db, Invoice, org).filter(Invoice.account_id == aid, Invoice.status != "draft").limit(50):
        events.append({"type": "invoice", "subtype": inv.status, "at": inv.issued_at or inv.created_at,
                       "title": f"Invoice {inv.invoice_number}", "body": f"{inv.currency} {inv.total}",
                       "status": inv.status})
    for p in scoped(db, Payment, org).filter(Payment.account_id == aid).limit(50):
        events.append({"type": "payment", "subtype": p.method, "at": p.confirmed_at or p.created_at,
                       "title": f"Payment {p.code}", "body": f"{p.amount} via {p.method}", "status": p.status})
    for log in (db.query(AuditLog).filter_by(organization_id=org, entity_type="account", entity_id=aid)
                .order_by(AuditLog.created_at.desc()).limit(50)):
        events.append({"type": "activity", "subtype": log.action, "at": log.created_at, "title": log.summary,
                       "body": "", "by": log.user.full_name if log.user else "System"})
    events.sort(key=lambda e: e["at"], reverse=True)
    return {"account": a.name, "events": events[:200]}


@router.get("/{aid}/history")
def account_history(aid: int, ctx: Ctx = Depends(require("clients.view")), db: Session = Depends(get_db)):
    get_scoped(db, Account, aid, ctx.org_id, "Client")
    return history(db, ctx.org_id, "account", aid)
