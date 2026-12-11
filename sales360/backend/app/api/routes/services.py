from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field, model_validator
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.core.errors import BusinessRuleError, Forbidden
from app.database.session import get_db
from app.models import Contract, ServiceWorkItem
from app.schemas.common import Clean
from app.services.common import (apply_changes, apply_sort, audit, ensure_account, ensure_member, get_scoped,
                                 history, next_code, paginate, scoped, search_filter, user_brief)
from app.services.notifications import notify, notify_roles
from app.utils.timeutils import utcnow

router = APIRouter(prefix="/services", tags=["Service delivery"])
Prio = Literal["low", "medium", "high", "urgent"]

# Allowed manual transitions. 'completed' only via review approval.
TRANSITIONS = {
    "pending": {"in_progress", "blocked"},
    "in_progress": {"under_review", "blocked"},
    "blocked": {"in_progress", "pending"},
    "under_review": set(),
    "completed": set(),
}


class WorkIn(Clean):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(None, max_length=5000)
    work_type: Literal["delivery", "maintenance", "change_request"] = "delivery"
    account_id: int
    contract_id: int | None = None
    assigned_to_id: int | None = None
    start_date: date | None = None
    due_date: date | None = None
    acceptance_criteria: str | None = Field(None, max_length=5000)
    priority: Prio = "medium"
    is_out_of_scope: bool = False
    recurrence: Literal["none", "weekly", "monthly", "quarterly"] = "none"

    @model_validator(mode="after")
    def _dates(self):
        if self.start_date and self.due_date and self.due_date < self.start_date:
            raise ValueError("Due date cannot be before the start date.")
        return self


class WorkUpdate(Clean):
    title: str | None = Field(None, min_length=2, max_length=200)
    description: str | None = Field(None, max_length=5000)
    assigned_to_id: int | None = None
    start_date: date | None = None
    due_date: date | None = None
    acceptance_criteria: str | None = Field(None, max_length=5000)
    priority: Prio | None = None


class ProgressIn(Clean):
    status: Literal["in_progress", "under_review", "blocked", "pending"] | None = None
    progress: int | None = Field(None, ge=0, le=100)
    note: str = Field(min_length=2, max_length=2000)


class ReviewIn(Clean):
    approve: bool
    notes: str | None = Field(None, max_length=2000)


def work_out(w: ServiceWorkItem) -> dict:
    return {
        "id": w.id, "code": w.code, "title": w.title, "description": w.description, "work_type": w.work_type,
        "account": {"id": w.account.id, "name": w.account.name, "code": w.account.code},
        "contract_id": w.contract_id, "assigned_to": user_brief(w.assigned_to), "start_date": w.start_date,
        "due_date": w.due_date, "acceptance_criteria": w.acceptance_criteria, "priority": w.priority,
        "status": w.status, "progress": w.progress, "is_out_of_scope": w.is_out_of_scope,
        "approval_status": w.approval_status, "review_notes": w.review_notes, "recurrence": w.recurrence,
        "completed_at": w.completed_at, "created_at": w.created_at,
    }


def _get(db, ctx, wid) -> ServiceWorkItem:
    w = get_scoped(db, ServiceWorkItem, wid, ctx.org_id, "Work item")
    return w


@router.get("")
def list_work(p: PageParams = Depends(), status: str | None = None, work_type: str | None = None,
              account_id: int | None = None, assigned_to_id: int | None = None, mine: bool = False,
              approval_status: str | None = None,
              ctx: Ctx = Depends(require("services.view")), db: Session = Depends(get_db)):
    q = scoped(db, ServiceWorkItem, ctx.org_id)
    if status:
        q = q.filter(ServiceWorkItem.status.in_(status.split(",")))
    for col, val in ((ServiceWorkItem.work_type, work_type), (ServiceWorkItem.account_id, account_id),
                     (ServiceWorkItem.assigned_to_id, assigned_to_id),
                     (ServiceWorkItem.approval_status, approval_status)):
        if val:
            q = q.filter(col == val)
    if mine:
        q = q.filter(ServiceWorkItem.assigned_to_id == ctx.user_id)
    q = search_filter(q, p.search, ServiceWorkItem.title, ServiceWorkItem.code)
    page = paginate(apply_sort(q, ServiceWorkItem, p.sort, {"created_at", "due_date", "priority", "status"}),
                    p.page, p.page_size)
    page["items"] = [work_out(w) for w in page["items"]]
    return page


@router.post("", status_code=201)
def create_work(data: WorkIn, ctx: Ctx = Depends(require("services.manage")), db: Session = Depends(get_db)):
    acc = ensure_account(db, ctx.org_id, data.account_id)
    if acc.status == "inactive":
        raise BusinessRuleError("Work cannot be created for an inactive (offboarded) client.")
    if data.contract_id:
        c = get_scoped(db, Contract, data.contract_id, ctx.org_id, "Contract")
        if c.account_id != acc.id:
            raise BusinessRuleError("The contract does not belong to this client.")
    ensure_member(db, ctx.org_id, data.assigned_to_id)
    out_of_scope = data.is_out_of_scope or data.work_type == "change_request"
    w = ServiceWorkItem(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "work", "WK-"),
                        **{**data.model_dump(), "is_out_of_scope": out_of_scope},
                        approval_status="pending" if out_of_scope else "not_required")
    db.add(w)
    db.flush()
    audit(db, ctx, "service.created", "service", w.id, f"Work item {w.code} created"
          + (" (out of scope – approval required)" if out_of_scope else ""))
    if out_of_scope:
        notify_roles(db, ctx.org_id, {"org_admin", "management"}, type="proposal_approval",
                     title="Change request awaiting approval", message=f"{w.code} · {w.title} for {acc.name}",
                     entity_type="service", entity_id=w.id, event_key=f"cr_approval:{w.id}")
    if w.assigned_to_id and w.assigned_to_id != ctx.user_id:
        notify(db, ctx.org_id, w.assigned_to_id, type="task_assigned", title="Work item assigned",
               message=f"{w.code} · {w.title}", entity_type="service", entity_id=w.id,
               event_key=f"work_assigned:{w.id}:{w.assigned_to_id}")
    db.commit()
    db.refresh(w)
    return work_out(w)


@router.get("/{wid}")
def get_work(wid: int, ctx: Ctx = Depends(require("services.view")), db: Session = Depends(get_db)):
    w = _get(db, ctx, wid)
    return {**work_out(w), "history": history(db, ctx.org_id, "service", wid)}


@router.patch("/{wid}")
def update_work(wid: int, data: WorkUpdate, ctx: Ctx = Depends(require("services.manage")),
                db: Session = Depends(get_db)):
    w = _get(db, ctx, wid)
    if w.status == "completed":
        raise BusinessRuleError("Completed work items are read-only.")
    payload = data.model_dump(exclude_unset=True)
    if "assigned_to_id" in payload and payload["assigned_to_id"] != w.assigned_to_id:
        ensure_member(db, ctx.org_id, payload["assigned_to_id"])
        notify(db, ctx.org_id, payload["assigned_to_id"], type="task_assigned", title="Work item assigned",
               message=f"{w.code} · {w.title}", entity_type="service", entity_id=w.id,
               event_key=f"work_assigned:{w.id}:{payload['assigned_to_id']}")
    changes = apply_changes(w, payload)
    if changes:
        audit(db, ctx, "service.updated", "service", w.id, "Work item updated", changes)
    db.commit()
    db.refresh(w)
    return work_out(w)


@router.post("/{wid}/progress")
def progress(wid: int, data: ProgressIn, ctx: Ctx = Depends(require("services.manage")),
             db: Session = Depends(get_db)):
    w = _get(db, ctx, wid)
    if ctx.role == "service_executive" and w.assigned_to_id != ctx.user_id:
        raise Forbidden("Only the assigned employee can update progress.")
    if data.status and data.status != w.status:
        if data.status not in TRANSITIONS.get(w.status, set()):
            raise BusinessRuleError(f"Cannot move work from '{w.status}' to '{data.status}'.")
        if data.status == "in_progress" and w.is_out_of_scope and w.approval_status != "approved":
            raise BusinessRuleError("This work is outside the agreed scope and must be approved before execution.")
        if data.status == "under_review" and not w.acceptance_criteria:
            raise BusinessRuleError("Add acceptance criteria before submitting for review.")
        w.status = data.status
        if data.status == "under_review":
            w.progress = 100
    if data.progress is not None and w.status != "under_review":
        w.progress = data.progress
    audit(db, ctx, "service.progress", "service", w.id, f"[{w.status} · {w.progress}%] {data.note}")
    db.commit()
    db.refresh(w)
    return work_out(w)


@router.post("/{wid}/review")
def review(wid: int, data: ReviewIn, ctx: Ctx = Depends(require("services.approve")), db: Session = Depends(get_db)):
    w = _get(db, ctx, wid)
    if w.status != "under_review":
        raise BusinessRuleError("Only work under review can be approved or rejected.")
    if data.approve:
        w.status, w.completed_at, w.review_notes = "completed", utcnow(), data.notes
        audit(db, ctx, "service.approved", "service", w.id, "Work approved and completed")
        if w.recurrence != "none" and w.due_date:
            from datetime import timedelta
            step = {"weekly": 7, "monthly": 30, "quarterly": 91}[w.recurrence]
            nxt = ServiceWorkItem(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "work", "WK-"),
                                  title=w.title, description=w.description, work_type=w.work_type,
                                  account_id=w.account_id, contract_id=w.contract_id, assigned_to_id=w.assigned_to_id,
                                  start_date=w.due_date + timedelta(days=1), due_date=w.due_date + timedelta(days=step),
                                  acceptance_criteria=w.acceptance_criteria, priority=w.priority,
                                  recurrence=w.recurrence)
            db.add(nxt)
            db.flush()
            audit(db, ctx, "service.scheduled", "service", nxt.id, f"Next maintenance scheduled from {w.code}")
    else:
        if not data.notes:
            raise BusinessRuleError("Correction notes are required when rejecting work.")
        w.status, w.review_notes = "in_progress", data.notes
        audit(db, ctx, "service.rejected", "service", w.id, f"Returned for correction: {data.notes}")
        notify(db, ctx.org_id, w.assigned_to_id, type="task_assigned", title="Work returned for correction",
               message=f"{w.code}: {data.notes}", entity_type="service", entity_id=w.id,
               event_key=f"work_rejected:{w.id}:{w.version}")
    db.commit()
    db.refresh(w)
    return work_out(w)


@router.post("/{wid}/scope-decision")
def scope_decision(wid: int, data: ReviewIn, ctx: Ctx = Depends(require("services.approve")),
                   db: Session = Depends(get_db)):
    w = _get(db, ctx, wid)
    if w.approval_status != "pending":
        raise BusinessRuleError("This work item is not awaiting scope approval.")
    if not data.approve and not data.notes:
        raise BusinessRuleError("Give a reason for rejecting the change request.")
    w.approval_status = "approved" if data.approve else "rejected"
    w.approved_by_id = ctx.user_id
    if not data.approve:
        w.status = "blocked"
        w.review_notes = data.notes
    audit(db, ctx, f"service.scope_{w.approval_status}", "service", w.id,
          f"Out-of-scope work {w.approval_status}" + (f": {data.notes}" if data.notes else ""))
    db.commit()
    db.refresh(w)
    return work_out(w)
