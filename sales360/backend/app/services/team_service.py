from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.models import (Account, Lead, OnboardingActivity, Opportunity, OrganizationMembership, Role,
                        ServiceWorkItem, SupportTicket, Task)
from app.services.common import ensure_member

OPEN_LEAD = ("new", "assigned", "attempting_contact", "qualified", "nurturing")
OPEN_TASK = ("scheduled", "in_progress", "rescheduled", "overdue")
CLOSED_STAGES = ("closed_won", "closed_lost")
OPEN_TICKET = ("open", "assigned", "in_progress", "awaiting_client")


def _count_by_user(db: Session, model, user_col, org_id: int, *conds) -> dict[int, int]:
    rows = (db.query(user_col, func.count(model.id)).filter(model.organization_id == org_id, *conds)
            .group_by(user_col).all())
    return {uid: n for uid, n in rows if uid}


def workloads(db: Session, org_id: int) -> dict[int, dict]:
    leads = _count_by_user(db, Lead, Lead.assigned_to_id, org_id, Lead.status.in_(OPEN_LEAD))
    tasks = _count_by_user(db, Task, Task.assigned_to_id, org_id, Task.status.in_(OPEN_TASK))
    opps = _count_by_user(db, Opportunity, Opportunity.owner_id, org_id, Opportunity.stage.notin_(CLOSED_STAGES))
    tickets = _count_by_user(db, SupportTicket, SupportTicket.assigned_to_id, org_id,
                             SupportTicket.status.in_(OPEN_TICKET))
    work = _count_by_user(db, ServiceWorkItem, ServiceWorkItem.assigned_to_id, org_id,
                          ServiceWorkItem.status != "completed")
    out: dict[int, dict] = {}
    for name, data in (("leads", leads), ("tasks", tasks), ("opportunities", opps), ("tickets", tickets),
                       ("work_items", work)):
        for uid, n in data.items():
            out.setdefault(uid, {"leads": 0, "tasks": 0, "opportunities": 0, "tickets": 0, "work_items": 0})
            out[uid][name] = n
    for v in out.values():
        v["total"] = sum(v.values())
    return out


def least_loaded(db: Session, org_id: int, role_keys: set[str], metric: str = "leads") -> int | None:
    """Pick the active member (with one of role_keys) with the lowest open workload. Ties -> lowest id."""
    candidates = (db.query(OrganizationMembership.user_id)
                  .join(Role, Role.id == OrganizationMembership.role_id)
                  .filter(OrganizationMembership.organization_id == org_id,
                          OrganizationMembership.is_active.is_(True), Role.key.in_(role_keys)).all())
    ids = sorted(uid for (uid,) in candidates)
    if not ids:
        return None
    load = workloads(db, org_id)
    return min(ids, key=lambda uid: (load.get(uid, {}).get(metric, 0), load.get(uid, {}).get("total", 0), uid))


def pending_work_counts(db: Session, org_id: int, user_id: int) -> dict:
    w = workloads(db, org_id).get(user_id, {})
    w = dict(w)
    w["onboarding_activities"] = db.query(OnboardingActivity).filter(
        OnboardingActivity.organization_id == org_id, OnboardingActivity.responsible_id == user_id,
        OnboardingActivity.status.in_(("pending", "in_progress", "blocked"))).count()
    w["accounts_managed"] = db.query(Account).filter_by(organization_id=org_id, account_manager_id=user_id).count()
    w["total"] = sum(v for k, v in w.items() if k != "total")
    return w


def transfer_pending_work(db: Session, org_id: int, from_user_id: int, to_user_id: int) -> dict:
    if from_user_id == to_user_id:
        raise BusinessRuleError("Work cannot be transferred to the same employee.")
    ensure_member(db, org_id, to_user_id, label="Transfer recipient")
    moved = {}

    def move(model, col, *conds, label):
        q = db.query(model).filter(model.organization_id == org_id, col == from_user_id, *conds)
        n = q.update({col: to_user_id}, synchronize_session=False)
        moved[label] = n

    move(Lead, Lead.assigned_to_id, Lead.status.in_(OPEN_LEAD), label="leads")
    move(Task, Task.assigned_to_id, Task.status.in_(OPEN_TASK), label="tasks")
    move(Opportunity, Opportunity.owner_id, Opportunity.stage.notin_(CLOSED_STAGES), label="opportunities")
    move(SupportTicket, SupportTicket.assigned_to_id, SupportTicket.status.in_(OPEN_TICKET), label="tickets")
    move(ServiceWorkItem, ServiceWorkItem.assigned_to_id, ServiceWorkItem.status != "completed", label="work_items")
    move(OnboardingActivity, OnboardingActivity.responsible_id,
         OnboardingActivity.status.in_(("pending", "in_progress", "blocked")), label="onboarding_activities")
    move(Account, Account.account_manager_id, label="accounts_managed")
    db.flush()
    db.expire_all()
    return moved
