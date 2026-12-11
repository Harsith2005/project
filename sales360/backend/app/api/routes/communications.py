from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.core.errors import Forbidden
from app.database.session import get_db
from app.models import Account, Communication, Contact, Lead, Opportunity
from app.schemas.common import Page
from app.schemas.crm import CommunicationIn, CommunicationOut
from app.services.common import (apply_sort, audit, get_scoped, next_code, paginate, scoped, search_filter)
from app.services.lead_service import check_view
from app.services.messaging import get_email_provider, provider_status
from app.utils.timeutils import utcnow

router = APIRouter(prefix="/communications", tags=["Communications"])


def _naive_utc(dt):
    from datetime import timezone
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


@router.get("", response_model=Page[CommunicationOut])
def list_comms(p: PageParams = Depends(), channel: str | None = None, account_id: int | None = None,
               lead_id: int | None = None, ctx: Ctx = Depends(require("comms.view")), db: Session = Depends(get_db)):
    q = scoped(db, Communication, ctx.org_id)
    if not ctx.has("comms.internal"):
        q = q.filter(Communication.is_internal.is_(False))
    if ctx.role == "sales_executive":
        # executives see communications on their own leads or on clients
        own = db.query(Lead.id).filter(Lead.organization_id == ctx.org_id, Lead.assigned_to_id == ctx.user_id)
        q = q.filter((Communication.lead_id.is_(None)) | (Communication.lead_id.in_(own)))
    if channel:
        q = q.filter(Communication.channel == channel)
    if account_id:
        q = q.filter(Communication.account_id == account_id)
    if lead_id:
        q = q.filter(Communication.lead_id == lead_id)
    q = search_filter(q, p.search, Communication.subject, Communication.body, Communication.recipient)
    return paginate(apply_sort(q, Communication, p.sort, {"occurred_at", "created_at", "channel"}, "-occurred_at"),
                    p.page, p.page_size)


@router.get("/provider-status")
def status(ctx: Ctx = Depends(require("comms.view"))):
    return provider_status()


@router.post("", response_model=CommunicationOut, status_code=201)
def create_comm(data: CommunicationIn, ctx: Ctx = Depends(require("comms.create")), db: Session = Depends(get_db)):
    is_internal = data.channel == "note"
    if is_internal and not ctx.has("comms.internal"):
        raise Forbidden("You cannot write internal notes.")
    if data.lead_id:
        check_view(ctx, get_scoped(db, Lead, data.lead_id, ctx.org_id, "Lead"))
    for model, val, label in ((Account, data.account_id, "Client"), (Contact, data.contact_id, "Contact"),
                              (Opportunity, data.opportunity_id, "Opportunity")):
        if val:
            get_scoped(db, model, val, ctx.org_id, label)
    status, detail = ("logged", "Recorded manually")
    if data.send_email:
        result = get_email_provider().send(data.recipient, data.subject or "(no subject)", data.body)
        status, detail = result.status, result.detail
    c = Communication(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "comm", "CM-"),
                      channel=data.channel, direction="internal" if is_internal else data.direction,
                      subject=data.subject, body=data.body,
                      sender=ctx.user.email if data.direction != "inbound" else data.recipient,
                      recipient=data.recipient if data.direction != "inbound" else ctx.user.email,
                      occurred_at=_naive_utc(data.occurred_at) if data.occurred_at else utcnow(),
                      delivery_status=status, delivery_detail=detail, is_internal=is_internal,
                      lead_id=data.lead_id, account_id=data.account_id, contact_id=data.contact_id,
                      opportunity_id=data.opportunity_id, created_by_id=ctx.user_id)
    db.add(c)
    db.flush()
    audit(db, ctx, "communication.logged", "communication", c.id,
          f"{data.channel} logged" + (f" ({status})" if data.send_email else ""))
    db.commit()
    db.refresh(c)
    return c


@router.get("/{cid}", response_model=CommunicationOut)
def get_comm(cid: int, ctx: Ctx = Depends(require("comms.view")), db: Session = Depends(get_db)):
    c = get_scoped(db, Communication, cid, ctx.org_id, "Communication")
    if c.is_internal and not ctx.has("comms.internal"):
        raise Forbidden()
    return c
