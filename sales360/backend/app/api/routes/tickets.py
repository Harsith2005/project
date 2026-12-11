from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.core.errors import Forbidden
from app.database.session import get_db
from app.models import Attachment, SupportTicket
from app.schemas.common import Clean, ReasonIn
from app.services import ticket_service as svc
from app.services.common import (apply_sort, ensure_account, get_scoped, history, paginate, scoped, search_filter,
                                 user_brief)
from app.utils.timeutils import utcnow

router = APIRouter(prefix="/tickets", tags=["Support tickets"])
Prio = Literal["critical", "high", "medium", "low"]


class TicketIn(Clean):
    account_id: int
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=10000)
    priority: Prio = "medium"
    assigned_to_id: int | None = None


class StatusIn(Clean):
    status: Literal["in_progress", "awaiting_client", "resolved", "closed"]
    resolution_notes: str | None = Field(None, max_length=5000)


class AssignIn(Clean):
    user_id: int


class MessageIn(Clean):
    body: str = Field(min_length=1, max_length=10000)
    is_internal: bool = False


def sla_state(t: SupportTicket) -> dict:
    now = utcnow()
    open_ = t.status not in ("resolved", "closed")
    resp_mins = int((t.response_due_at - now).total_seconds() // 60) if not t.first_response_at else None
    res_mins = int((t.due_at - now).total_seconds() // 60) if open_ else None
    return {
        "response_due_at": t.response_due_at, "resolution_due_at": t.due_at,
        "response_breached": t.response_breached or (resp_mins is not None and resp_mins < 0),
        "resolution_breached": t.resolution_breached or (res_mins is not None and res_mins < 0),
        "response_minutes_left": resp_mins, "resolution_minutes_left": res_mins,
    }


def ticket_out(t: SupportTicket, messages: bool = False, include_internal: bool = True) -> dict:
    out = {
        "id": t.id, "code": t.code, "subject": t.subject, "description": t.description, "priority": t.priority,
        "status": t.status, "account": {"id": t.account.id, "name": t.account.name, "code": t.account.code},
        "assigned_to": user_brief(t.assigned_to), "created_at": t.created_at, "first_response_at": t.first_response_at,
        "resolved_at": t.resolved_at, "closed_at": t.closed_at, "resolution_notes": t.resolution_notes,
        "escalation_level": t.escalation_level, "reopen_count": t.reopen_count, "sla": sla_state(t),
    }
    if messages:
        out["messages"] = [{"id": m.id, "body": m.body, "is_internal": m.is_internal, "from_client": m.from_client,
                            "author": m.author.full_name if m.author else "System", "created_at": m.created_at}
                           for m in t.messages if include_internal or not m.is_internal]
    return out


def _get(db, ctx, tid) -> SupportTicket:
    return get_scoped(db, SupportTicket, tid, ctx.org_id, "Ticket")


@router.get("")
def list_tickets(p: PageParams = Depends(), status: str | None = None, priority: str | None = None,
                 account_id: int | None = None, assigned_to_id: int | None = None, mine: bool = False,
                 breached: bool = False, ctx: Ctx = Depends(require("tickets.view")), db: Session = Depends(get_db)):
    q = scoped(db, SupportTicket, ctx.org_id)
    if status == "active":
        q = q.filter(SupportTicket.status.in_(svc.OPEN))
    elif status:
        q = q.filter(SupportTicket.status.in_(status.split(",")))
    for col, val in ((SupportTicket.priority, priority), (SupportTicket.account_id, account_id),
                     (SupportTicket.assigned_to_id, assigned_to_id)):
        if val:
            q = q.filter(col == val)
    if mine:
        q = q.filter(SupportTicket.assigned_to_id == ctx.user_id)
    if breached:
        q = q.filter((SupportTicket.response_breached.is_(True)) | (SupportTicket.resolution_breached.is_(True)))
    q = search_filter(q, p.search, SupportTicket.subject, SupportTicket.code)
    page = paginate(apply_sort(q, SupportTicket, p.sort, {"created_at", "priority", "due_at", "status"}),
                    p.page, p.page_size)
    page["items"] = [ticket_out(t) for t in page["items"]]
    return page


@router.post("", status_code=201)
def create(data: TicketIn, ctx: Ctx = Depends(require("tickets.manage")), db: Session = Depends(get_db)):
    ensure_account(db, ctx.org_id, data.account_id)
    if data.assigned_to_id and not ctx.has("tickets.assign"):
        raise Forbidden("Only support managers/admins can choose the assignee.")
    t = svc.create_ticket(db, ctx, **data.model_dump())
    db.commit()
    db.refresh(t)
    return ticket_out(t, messages=True)


@router.get("/{tid}")
def get_ticket(tid: int, ctx: Ctx = Depends(require("tickets.view")), db: Session = Depends(get_db)):
    t = _get(db, ctx, tid)
    out = ticket_out(t, messages=True, include_internal=ctx.has("comms.internal"))
    out["history"] = history(db, ctx.org_id, "ticket", tid)
    out["attachments"] = [{"id": a.id, "filename": a.filename, "size_bytes": a.size_bytes, "is_internal": a.is_internal,
                           "created_at": a.created_at}
                          for a in scoped(db, Attachment, ctx.org_id).filter_by(entity_type="ticket", entity_id=tid)]
    return out


@router.post("/{tid}/status")
def set_status(tid: int, data: StatusIn, ctx: Ctx = Depends(require("tickets.manage")), db: Session = Depends(get_db)):
    t = _get(db, ctx, tid)
    svc.change_status(db, ctx, t, data.status, data.resolution_notes)
    db.commit()
    return ticket_out(t, messages=True)


@router.post("/{tid}/assign")
def assign(tid: int, data: AssignIn, ctx: Ctx = Depends(require("tickets.assign")), db: Session = Depends(get_db)):
    t = _get(db, ctx, tid)
    svc.assign(db, ctx, t, data.user_id)
    db.commit()
    return ticket_out(t, messages=True)


@router.post("/{tid}/messages")
def add_message(tid: int, data: MessageIn, ctx: Ctx = Depends(require("tickets.manage")),
                db: Session = Depends(get_db)):
    t = _get(db, ctx, tid)
    if data.is_internal and not ctx.has("comms.internal"):
        raise Forbidden("You cannot write internal notes.")
    svc.add_message(db, ctx, t, data.body, data.is_internal, from_client=False)
    db.commit()
    db.refresh(t)
    return ticket_out(t, messages=True)


@router.post("/{tid}/escalate")
def escalate(tid: int, data: ReasonIn, ctx: Ctx = Depends(require("tickets.manage")), db: Session = Depends(get_db)):
    t = _get(db, ctx, tid)
    svc.escalate(db, ctx, t, data.reason)
    db.commit()
    return ticket_out(t, messages=True)


@router.post("/{tid}/reopen")
def reopen(tid: int, data: ReasonIn, ctx: Ctx = Depends(require("tickets.manage")), db: Session = Depends(get_db)):
    t = _get(db, ctx, tid)
    svc.reopen(db, ctx, t, data.reason)
    db.commit()
    return ticket_out(t, messages=True)
