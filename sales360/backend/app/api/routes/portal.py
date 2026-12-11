"""Client portal: users with the Client role see only their own account's records.
Internal notes, internal attachments and internal communications are never returned."""
from typing import Literal

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import Field
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, client_ctx
from app.core.errors import BusinessRuleError, NotFound
from app.database.session import get_db
from app.models import Account, Attachment, Communication, Invoice, Organization, Proposal, SupportTicket
from app.schemas.common import Clean
from app.services import sales_service, ticket_service
from app.services.common import audit, paginate, scoped
from app.services.files import file_path, save_upload
from app.services.pdf import render_invoice_pdf, render_proposal_pdf

router = APIRouter(prefix="/portal", tags=["Client portal"])
VISIBLE_PROPOSALS = ("sent", "accepted", "rejected", "revision_requested", "expired")


class PortalTicketIn(Clean):
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=10000)
    priority: Literal["critical", "high", "medium", "low"] = "medium"


class PortalMessageIn(Clean):
    body: str = Field(min_length=1, max_length=10000)


class PortalResponseIn(Clean):
    response: Literal["accept", "reject", "request_revision"]
    note: str | None = Field(None, max_length=2000)


def _ticket(db, ctx, tid) -> SupportTicket:
    t = scoped(db, SupportTicket, ctx.org_id).filter_by(id=tid, account_id=ctx.client_account_id).first()
    if not t:
        raise NotFound("Ticket")
    return t


def _ticket_out(db, t: SupportTicket, detail=False):
    from app.api.routes.tickets import ticket_out
    out = ticket_out(t, messages=detail, include_internal=False)
    out.pop("assigned_to", None)
    if detail:
        out["attachments"] = [{"id": a.id, "filename": a.filename, "size_bytes": a.size_bytes}
                              for a in scoped(db, Attachment, t.organization_id).filter_by(
                                  entity_type="ticket", entity_id=t.id, is_internal=False)]
    return out


def _proposal(db, ctx, pid) -> Proposal:
    p = scoped(db, Proposal, ctx.org_id).filter(Proposal.id == pid, Proposal.account_id == ctx.client_account_id,
                                                Proposal.status.in_(VISIBLE_PROPOSALS)).first()
    if not p:
        raise NotFound("Proposal")
    return p


def _invoice(db, ctx, iid) -> Invoice:
    i = scoped(db, Invoice, ctx.org_id).filter(Invoice.id == iid, Invoice.account_id == ctx.client_account_id,
                                               Invoice.status != "draft").first()
    if not i:
        raise NotFound("Invoice")
    return i


@router.get("/overview")
def overview(ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    acc = db.get(Account, ctx.client_account_id)
    invoices = scoped(db, Invoice, ctx.org_id).filter(Invoice.account_id == acc.id,
                                                      Invoice.status.in_(("issued", "partially_paid", "overdue"))).all()
    return {
        "account": {"id": acc.id, "name": acc.name, "code": acc.code, "status": acc.status,
                    "account_manager": acc.account_manager.full_name if acc.account_manager else None,
                    "account_manager_email": acc.account_manager.email if acc.account_manager else None},
        "open_tickets": scoped(db, SupportTicket, ctx.org_id).filter(
            SupportTicket.account_id == acc.id, SupportTicket.status.in_(ticket_service.OPEN)).count(),
        "outstanding_balance": f"{sum((i.outstanding for i in invoices), 0):.2f}",
        "unpaid_invoices": len(invoices),
        "proposals_awaiting": scoped(db, Proposal, ctx.org_id).filter(Proposal.account_id == acc.id,
                                                                      Proposal.status == "sent").count(),
    }


@router.get("/tickets")
def tickets(p: PageParams = Depends(), ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    q = scoped(db, SupportTicket, ctx.org_id).filter(SupportTicket.account_id == ctx.client_account_id)
    page = paginate(q.order_by(SupportTicket.created_at.desc()), p.page, p.page_size)
    page["items"] = [_ticket_out(db, t) for t in page["items"]]
    return page


@router.post("/tickets", status_code=201)
def create_ticket(data: PortalTicketIn, ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    t = ticket_service.create_ticket(db, ctx, account_id=ctx.client_account_id, subject=data.subject,
                                     description=data.description, priority=data.priority)
    db.commit()
    db.refresh(t)
    return _ticket_out(db, t, detail=True)


@router.get("/tickets/{tid}")
def get_ticket(tid: int, ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    return _ticket_out(db, _ticket(db, ctx, tid), detail=True)


@router.post("/tickets/{tid}/messages")
def reply(tid: int, data: PortalMessageIn, ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    t = _ticket(db, ctx, tid)
    ticket_service.add_message(db, ctx, t, data.body, internal=False, from_client=True)
    db.commit()
    db.refresh(t)
    return _ticket_out(db, t, detail=True)


@router.post("/tickets/{tid}/attachments", status_code=201)
async def upload(tid: int, file: UploadFile = File(...), ctx: Ctx = Depends(client_ctx),
                 db: Session = Depends(get_db)):
    t = _ticket(db, ctx, tid)
    if t.status == "closed":
        raise BusinessRuleError("This ticket is closed.")
    meta = await save_upload(ctx.org_id, file)
    a = Attachment(organization_id=ctx.org_id, entity_type="ticket", entity_id=t.id, uploaded_by_id=ctx.user_id,
                   **meta)
    db.add(a)
    audit(db, ctx, "attachment.uploaded", "ticket", t.id, f"Client uploaded {a.filename}")
    db.commit()
    return {"id": a.id, "filename": a.filename, "size_bytes": a.size_bytes}


@router.get("/attachments/{aid}")
def download(aid: int, ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    a = scoped(db, Attachment, ctx.org_id).filter_by(id=aid, entity_type="ticket", is_internal=False).first()
    if not a:
        raise NotFound("Attachment")
    _ticket(db, ctx, a.entity_id)
    path = file_path(ctx.org_id, a.stored_name)
    if not path.exists():
        raise NotFound("File")
    return FileResponse(path, media_type=a.content_type, filename=a.filename)


@router.get("/invoices")
def invoices(ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    from app.api.routes.invoices import invoice_out
    rows = scoped(db, Invoice, ctx.org_id).filter(Invoice.account_id == ctx.client_account_id,
                                                  Invoice.status != "draft").order_by(Invoice.invoice_date.desc())
    out = []
    for i in rows:
        d = invoice_out(i)
        d.pop("created_by_id", None)
        out.append(d)
    return out


@router.get("/invoices/{iid}/pdf")
def invoice_pdf(iid: int, ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    i = _invoice(db, ctx, iid)
    return Response(render_invoice_pdf(db.get(Organization, ctx.org_id), i), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{i.invoice_number}.pdf"'})


@router.get("/proposals")
def proposals(ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    from app.api.routes.proposals import proposal_out
    rows = scoped(db, Proposal, ctx.org_id).filter(Proposal.account_id == ctx.client_account_id,
                                                   Proposal.status.in_(VISIBLE_PROPOSALS))
    out = []
    for p in rows.order_by(Proposal.sent_at.desc()):
        d = proposal_out(p, include_versions=False)
        d["opportunity"] = None  # internal pipeline data is not exposed to clients
        out.append(d)
    return out


@router.post("/proposals/{pid}/respond")
def respond(pid: int, data: PortalResponseIn, ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    p = _proposal(db, ctx, pid)
    sales_service.client_response(db, ctx, p, data.response, data.note, by_client=True)
    db.commit()
    return {"status": p.status}


@router.get("/proposals/{pid}/pdf")
def proposal_pdf(pid: int, ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    p = _proposal(db, ctx, pid)
    v = sales_service.current_version(p)
    return Response(render_proposal_pdf(db.get(Organization, ctx.org_id), p, v), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{p.code}.pdf"'})


@router.get("/communications")
def communications(ctx: Ctx = Depends(client_ctx), db: Session = Depends(get_db)):
    rows = scoped(db, Communication, ctx.org_id).filter(Communication.account_id == ctx.client_account_id,
                                                        Communication.is_internal.is_(False),
                                                        Communication.channel != "note")
    return [{"id": c.id, "channel": c.channel, "subject": c.subject, "body": c.body, "occurred_at": c.occurred_at,
             "direction": c.direction} for c in rows.order_by(Communication.occurred_at.desc()).limit(100)]
