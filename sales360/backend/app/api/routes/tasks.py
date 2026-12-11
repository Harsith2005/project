from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.core.errors import BusinessRuleError, Forbidden
from app.database.session import get_db
from app.models import Account, Lead, Opportunity, Task
from app.schemas.common import HistoryEntry, Page
from app.schemas.crm import TaskIn, TaskOut, TaskReassignIn, TaskRescheduleIn, TaskStatusIn, TaskUpdate
from app.services.common import (apply_changes, apply_sort, audit, ensure_member, get_scoped, history, next_code,
                                 paginate, scoped, search_filter)
from app.services.notifications import notify
from app.services.scheduling import org_today
from app.utils.timeutils import utcnow

router = APIRouter(prefix="/tasks", tags=["Follow-ups & tasks"])
OPEN = ("scheduled", "in_progress", "rescheduled", "overdue")
SORTABLE = {"due_date", "created_at", "priority", "status", "title"}


def _visible(q, ctx: Ctx):
    if ctx.has("tasks.view_all"):
        return q
    return q.filter(or_(Task.assigned_to_id == ctx.user_id, Task.created_by_id == ctx.user_id))


def _get(db, ctx, task_id) -> Task:
    t = get_scoped(db, Task, task_id, ctx.org_id, "Task")
    if not ctx.has("tasks.view_all") and ctx.user_id not in (t.assigned_to_id, t.created_by_id):
        raise Forbidden("You can only access your own tasks.")
    return t


def _notify_task(db, t: Task, ctx):
    if t.assigned_to_id and t.assigned_to_id != ctx.user_id:
        notify(db, t.organization_id, t.assigned_to_id, type="task_assigned", title="New task assigned",
               message=f"{t.code} · {t.title} (due {t.due_date.isoformat()})", entity_type="task",
               entity_id=t.id, event_key=f"task_assigned:{t.id}:{t.assigned_to_id}")


@router.get("", response_model=Page[TaskOut])
def list_tasks(p: PageParams = Depends(), status: str | None = None, view: str | None = None,
               assigned_to_id: int | None = None, lead_id: int | None = None, account_id: int | None = None,
               opportunity_id: int | None = None, date_from: date | None = None, date_to: date | None = None,
               task_type: str | None = None, mine: bool = False,
               ctx: Ctx = Depends(require("tasks.manage")), db: Session = Depends(get_db)):
    q = _visible(scoped(db, Task, ctx.org_id), ctx)
    today = org_today(db, ctx.org_id)
    if status:
        q = q.filter(Task.status.in_(status.split(",")))
    if view == "upcoming":
        q = q.filter(Task.status.in_(("scheduled", "in_progress", "rescheduled")), Task.due_date >= today)
    elif view == "overdue":
        q = q.filter(Task.status == "overdue")
    elif view == "today":
        q = q.filter(Task.due_date == today, Task.status.in_(OPEN))
    if mine:
        q = q.filter(Task.assigned_to_id == ctx.user_id)
    for col, val in ((Task.assigned_to_id, assigned_to_id), (Task.lead_id, lead_id), (Task.account_id, account_id),
                     (Task.opportunity_id, opportunity_id), (Task.task_type, task_type)):
        if val:
            q = q.filter(col == val)
    if date_from:
        q = q.filter(Task.due_date >= date_from)
    if date_to:
        q = q.filter(Task.due_date <= date_to)
    q = search_filter(q, p.search, Task.title, Task.code, Task.description)
    default = "due_date" if view in ("upcoming", "today") else "-due_date"
    return paginate(apply_sort(q, Task, p.sort, SORTABLE, default), p.page, p.page_size)


@router.post("", response_model=TaskOut, status_code=201)
def create_task(data: TaskIn, ctx: Ctx = Depends(require("tasks.manage")), db: Session = Depends(get_db)):
    assignee = data.assigned_to_id or ctx.user_id
    if assignee != ctx.user_id and not ctx.has("tasks.assign"):
        raise Forbidden("Only managers can assign tasks to other employees.")
    ensure_member(db, ctx.org_id, assignee)
    for model, val, label in ((Lead, data.lead_id, "Lead"), (Account, data.account_id, "Client"),
                              (Opportunity, data.opportunity_id, "Opportunity")):
        if val:
            get_scoped(db, model, val, ctx.org_id, label)
    if data.due_date < org_today(db, ctx.org_id):
        raise BusinessRuleError("Follow-up date cannot be in the past.")
    t = Task(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "task", "TK-"), created_by_id=ctx.user_id,
             **{**data.model_dump(), "assigned_to_id": assignee})
    db.add(t)
    db.flush()
    audit(db, ctx, "task.created", "task", t.id, f"Task {t.code} created for {t.due_date}")
    _notify_task(db, t, ctx)
    db.commit()
    db.refresh(t)
    return t


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: int, ctx: Ctx = Depends(require("tasks.manage")), db: Session = Depends(get_db)):
    return _get(db, ctx, task_id)


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: int, data: TaskUpdate, ctx: Ctx = Depends(require("tasks.manage")),
                db: Session = Depends(get_db)):
    t = _get(db, ctx, task_id)
    if t.status in ("completed", "cancelled"):
        raise BusinessRuleError("Completed or cancelled tasks cannot be edited.")
    changes = apply_changes(t, data.model_dump(exclude_unset=True))
    if changes:
        audit(db, ctx, "task.updated", "task", t.id, "Task updated", changes)
    db.commit()
    db.refresh(t)
    return t


@router.post("/{task_id}/status", response_model=TaskOut)
def set_status(task_id: int, data: TaskStatusIn, ctx: Ctx = Depends(require("tasks.manage")),
               db: Session = Depends(get_db)):
    t = _get(db, ctx, task_id)
    if t.status in ("completed", "cancelled"):
        raise BusinessRuleError(f"This task is already {t.status}.")
    if data.status == "completed":
        if not data.outcome_notes or len(data.outcome_notes) < 3:
            raise BusinessRuleError("Outcome notes are required to complete a follow-up.")
        t.outcome_notes = data.outcome_notes
        t.completed_at = utcnow()
    if data.status == "cancelled":
        if not data.reason:
            raise BusinessRuleError("A reason is required to cancel a follow-up.")
        t.status_reason = data.reason
    old = t.status
    t.status = data.status
    audit(db, ctx, f"task.{data.status}", "task", t.id, f"Status {old} → {data.status}",
          {"status": [old, data.status], "outcome_notes": data.outcome_notes, "reason": data.reason})
    db.commit()
    db.refresh(t)
    return t


@router.post("/{task_id}/reschedule", response_model=TaskOut)
def reschedule(task_id: int, data: TaskRescheduleIn, ctx: Ctx = Depends(require("tasks.manage")),
               db: Session = Depends(get_db)):
    t = _get(db, ctx, task_id)
    if t.status in ("completed", "cancelled"):
        raise BusinessRuleError(f"A {t.status} task cannot be rescheduled.")
    if data.due_date < org_today(db, ctx.org_id):
        raise BusinessRuleError("The new date cannot be in the past.")
    old = (t.due_date, t.due_time)
    t.due_date, t.due_time = data.due_date, data.due_time
    t.status = "rescheduled"
    t.status_reason = data.reason
    t.reminder_sent_at = None
    audit(db, ctx, "task.rescheduled", "task", t.id,
          f"Rescheduled from {old[0]} to {data.due_date}. Reason: {data.reason}")
    db.commit()
    db.refresh(t)
    return t


@router.post("/{task_id}/reassign", response_model=TaskOut)
def reassign(task_id: int, data: TaskReassignIn, ctx: Ctx = Depends(require("tasks.assign")),
             db: Session = Depends(get_db)):
    t = get_scoped(db, Task, task_id, ctx.org_id, "Task")
    if t.status in ("completed", "cancelled"):
        raise BusinessRuleError("Closed tasks cannot be reassigned.")
    if t.assigned_to_id == data.user_id:
        raise BusinessRuleError("Task is already assigned to this employee.")
    ensure_member(db, ctx.org_id, data.user_id)
    old = t.assigned_to_id
    t.assigned_to_id = data.user_id
    audit(db, ctx, "task.reassigned", "task", t.id,
          f"Reassigned from user #{old} to #{data.user_id}" + (f". Reason: {data.reason}" if data.reason else ""))
    _notify_task(db, t, ctx)
    db.commit()
    db.refresh(t)
    return t


@router.get("/{task_id}/history", response_model=list[HistoryEntry])
def task_history(task_id: int, ctx: Ctx = Depends(require("tasks.manage")), db: Session = Depends(get_db)):
    _get(db, ctx, task_id)
    return history(db, ctx.org_id, "task", task_id)


@router.get("/calendar/range", response_model=list[TaskOut])
def calendar(date_from: date, date_to: date, ctx: Ctx = Depends(require("tasks.manage")),
             db: Session = Depends(get_db), mine: bool = False):
    if date_to < date_from or (date_to - date_from) > timedelta(days=62):
        raise BusinessRuleError("Calendar range must be between 1 and 62 days.")
    q = _visible(scoped(db, Task, ctx.org_id), ctx).filter(Task.due_date >= date_from, Task.due_date <= date_to)
    if mine:
        q = q.filter(Task.assigned_to_id == ctx.user_id)
    return q.order_by(Task.due_date, Task.due_time).limit(1000).all()
