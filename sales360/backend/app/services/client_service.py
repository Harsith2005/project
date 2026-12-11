from datetime import timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, Conflict
from app.models import (Account, Communication, Contract, Invoice, Opportunity, Payment, ServiceWorkItem,
                        SupportTicket, Task)
from app.services.common import audit, next_code
from app.services.notifications import notify
from app.utils.timeutils import today, utcnow

RENEWAL_DAYS = (60, 30, 15, 7)


def health_score(db: Session, account: Account) -> int:
    """Transparent rule-based score (0-100). See README 'Client health score'."""
    score = 100
    org = account.organization_id
    overdue = db.query(Invoice).filter_by(organization_id=org, account_id=account.id, status="overdue").count()
    score -= min(overdue * 15, 30)
    breached = db.query(SupportTicket).filter(
        SupportTicket.organization_id == org, SupportTicket.account_id == account.id,
        SupportTicket.status.notin_(("resolved", "closed")),
        (SupportTicket.response_breached.is_(True)) | (SupportTicket.resolution_breached.is_(True))).count()
    score -= min(breached * 10, 30)
    urgent = db.query(SupportTicket).filter(
        SupportTicket.organization_id == org, SupportTicket.account_id == account.id,
        SupportTicket.status.notin_(("resolved", "closed")), SupportTicket.priority.in_(("critical", "high"))).count()
    score -= min(urgent * 5, 15)
    soon = db.query(Contract).filter(Contract.organization_id == org, Contract.account_id == account.id,
                                     Contract.status == "active", Contract.renewal_opportunity_id.is_(None),
                                     Contract.end_date <= today() + timedelta(days=30)).count()
    if soon:
        score -= 20
    last = (db.query(Communication.occurred_at).filter_by(organization_id=org, account_id=account.id)
            .order_by(Communication.occurred_at.desc()).first())
    if account.status in ("active", "at_risk") and (not last or last[0] < utcnow() - timedelta(days=60)):
        score -= 10
    return max(0, min(100, score))


def refresh_health(db: Session, account: Account) -> int:
    account.health_score = health_score(db, account)
    if account.status == "active" and account.health_score < 50:
        account.status = "at_risk"
    elif account.status == "at_risk" and account.health_score >= 60:
        account.status = "active"
    return account.health_score


def account_summary(db: Session, account: Account) -> dict:
    org = account.organization_id
    invoices = db.query(Invoice).filter(Invoice.organization_id == org, Invoice.account_id == account.id,
                                        Invoice.status.notin_(("draft", "cancelled"))).all()
    payments = db.query(Payment).filter_by(organization_id=org, account_id=account.id, status="confirmed").all()
    revenue_by_month: dict[str, Decimal] = {}
    for p in payments:
        k = p.payment_date.strftime("%Y-%m")
        revenue_by_month[k] = revenue_by_month.get(k, Decimal("0")) + p.amount - p.refunded_amount
    return {
        "lifetime_billed": f"{sum((i.total for i in invoices), Decimal('0')):.2f}",
        "lifetime_paid": f"{sum((p.amount - p.refunded_amount for p in payments), Decimal('0')):.2f}",
        "outstanding_balance": f"{sum((i.outstanding for i in invoices), Decimal('0')):.2f}",
        "revenue_history": [{"month": k, "amount": f"{v:.2f}"} for k, v in sorted(revenue_by_month.items())],
        "open_tickets": db.query(SupportTicket).filter(SupportTicket.organization_id == org,
                                                       SupportTicket.account_id == account.id,
                                                       SupportTicket.status.notin_(("resolved", "closed"))).count(),
        "active_contracts": db.query(Contract).filter_by(organization_id=org, account_id=account.id,
                                                         status="active").count(),
        "open_opportunities": db.query(Opportunity).filter(
            Opportunity.organization_id == org, Opportunity.account_id == account.id,
            Opportunity.stage.notin_(("closed_won", "closed_lost"))).count(),
        "services_in_progress": db.query(ServiceWorkItem).filter(
            ServiceWorkItem.organization_id == org, ServiceWorkItem.account_id == account.id,
            ServiceWorkItem.status != "completed").count(),
    }


def create_renewal_opportunity(db: Session, ctx_user_id: int | None, contract: Contract) -> Opportunity:
    if contract.renewal_opportunity_id:
        raise Conflict("A renewal opportunity already exists for this contract.")
    if contract.status != "active":
        raise BusinessRuleError("Only active contracts can be renewed.")
    account = contract.account
    owner = account.account_manager_id or ctx_user_id
    opp = Opportunity(organization_id=contract.organization_id,
                      code=next_code(db, contract.organization_id, "opportunity", "OP-"),
                      name=f"Renewal – {contract.title}", account_id=account.id, value=contract.value,
                      currency=contract.currency, expected_close_date=contract.end_date, owner_id=owner,
                      probability=50, stage="requirement_analysis", is_renewal=True,
                      renewal_of_contract_id=contract.id,
                      notes=f"Renewal of contract {contract.code} expiring {contract.end_date}.")
    db.add(opp)
    db.flush()
    contract.renewal_opportunity_id = opp.id
    return opp


def renewal_job(db: Session, org) -> int:
    """Creates renewal tasks at 60/30/15/7 days before expiry, a renewal opportunity at the first
    threshold, notifies the Account Manager, and expires contracts past their end date."""
    count = 0
    t = today()
    contracts = db.query(Contract).filter(Contract.organization_id == org.id, Contract.status == "active",
                                          Contract.end_date <= t + timedelta(days=60)).all()
    for c in contracts:
        days_left = (c.end_date - t).days
        if days_left < 0:
            c.status = "expired"
            audit(db, None, "contract.expired", "contract", c.id, f"Contract {c.code} expired", org_id=org.id)
            notify(db, org.id, c.account.account_manager_id, type="contract_renewal", title="Contract expired",
                   message=f"{c.code} for {c.account.name} expired without renewal. Consider offboarding.",
                   entity_type="account", entity_id=c.account_id, event_key=f"contract_expired:{c.id}")
            count += 1
            continue
        threshold = next((d for d in sorted(RENEWAL_DAYS) if days_left <= d), None)
        if threshold is None:
            continue
        if not c.renewal_opportunity_id:
            create_renewal_opportunity(db, None, c)
        owner = c.account.account_manager_id
        exists = db.query(Task.id).filter_by(organization_id=org.id, contract_id=c.id, task_type="renewal",
                                             title=f"Renewal check ({threshold} days) – {c.title}").first()
        if not exists:
            db.add(Task(organization_id=org.id, code=next_code(db, org.id, "task", "TK-"),
                        title=f"Renewal check ({threshold} days) – {c.title}", task_type="renewal",
                        description=f"Contract {c.code} with {c.account.name} expires on {c.end_date}.",
                        account_id=c.account_id, contract_id=c.id,
                        opportunity_id=c.renewal_opportunity_id, assigned_to_id=owner,
                        due_date=min(t + timedelta(days=2), c.end_date), priority="high" if threshold <= 15 else "medium"))
            count += 1
        notify(db, org.id, owner, type="contract_renewal", title=f"Contract renewal in {days_left} days",
               message=f"{c.code} · {c.account.name} expires {c.end_date}.", entity_type="contract",
               entity_id=c.id, event_key=f"renewal:{c.id}:{threshold}")
    return count


def offboard(db: Session, ctx, account: Account, reason: str) -> None:
    if account.status == "inactive" and account.offboarded_at:
        raise BusinessRuleError("This client has already been offboarded.")
    now = utcnow()
    for c in db.query(Contract).filter_by(organization_id=account.organization_id, account_id=account.id,
                                          status="active"):
        c.status = "terminated"
        c.terminated_at = now
        c.termination_reason = reason
    db.query(Task).filter(Task.organization_id == account.organization_id, Task.account_id == account.id,
                          Task.status.in_(("scheduled", "in_progress", "rescheduled", "overdue"))).update(
        {Task.status: "cancelled", Task.status_reason: "Client offboarded"}, synchronize_session=False)
    db.query(ServiceWorkItem).filter(ServiceWorkItem.organization_id == account.organization_id,
                                     ServiceWorkItem.account_id == account.id,
                                     ServiceWorkItem.status.in_(("pending",))).update(
        {ServiceWorkItem.status: "blocked", ServiceWorkItem.review_notes: "Client offboarded"},
        synchronize_session=False)
    account.status = "inactive"
    account.offboarded_at = now
    account.offboarding_reason = reason
    audit(db, ctx, "client.offboarded", "account", account.id, f"Client offboarded: {reason}")
