from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import Field
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.core.errors import BusinessRuleError, NotFound
from app.database.session import get_db
from app.models import Communication, Opportunity, Organization, Proposal
from app.schemas.common import Clean, HistoryEntry
from app.schemas.crm import ClientResponseIn, ProposalCreate, ProposalRevise, ProposalVersionOut
from app.services import sales_service as svc
from app.services.common import apply_sort, get_scoped, history, next_code, paginate, scoped, search_filter
from app.services.messaging import get_email_provider
from app.services.pdf import render_proposal_pdf
from app.utils.timeutils import utcnow

router = APIRouter(prefix="/proposals", tags=["Proposals"])


class DecisionIn(Clean):
    approve: bool
    note: str | None = Field(None, max_length=2000)


class SendIn(Clean):
    email_client: bool = True
    message: str | None = Field(None, max_length=5000)


def proposal_out(p: Proposal, include_versions: bool = True) -> dict:
    cur = svc.current_version(p)
    out = {
        "id": p.id, "code": p.code, "title": p.title, "status": p.status, "opportunity_id": p.opportunity_id,
        "opportunity": {"id": p.opportunity.id, "code": p.opportunity.code, "name": p.opportunity.name,
                        "stage": p.opportunity.stage, "owner_id": p.opportunity.owner_id},
        "account_id": p.account_id, "client_name": p.client_name, "client_email": p.client_email,
        "client_address": p.client_address, "current_version": p.current_version,
        "accepted_version": p.accepted_version, "approved_at": p.approved_at, "approved_by_id": p.approved_by_id,
        "sent_at": p.sent_at, "responded_at": p.responded_at, "client_response_note": p.client_response_note,
        "created_at": p.created_at, "updated_at": p.updated_at,
        "is_expired": cur.valid_until < utcnow().date(),
        "current": ProposalVersionOut.model_validate(cur).model_dump(mode="json"),
    }
    if include_versions:
        out["versions"] = [ProposalVersionOut.model_validate(v).model_dump(mode="json") for v in reversed(p.versions)]
    return out


def _get(db, ctx, pid) -> Proposal:
    p = get_scoped(db, Proposal, pid, ctx.org_id, "Proposal")
    if ctx.role == "sales_executive" and p.opportunity.owner_id != ctx.user_id:
        raise NotFound("Proposal")
    return p


@router.get("")
def list_proposals(p: PageParams = Depends(), status: str | None = None, opportunity_id: int | None = None,
                   ctx: Ctx = Depends(require("proposals.view")), db: Session = Depends(get_db)):
    q = scoped(db, Proposal, ctx.org_id)
    if ctx.role == "sales_executive":
        q = q.join(Opportunity, Opportunity.id == Proposal.opportunity_id).filter(Opportunity.owner_id == ctx.user_id)
    if status:
        q = q.filter(Proposal.status.in_(status.split(",")))
    if opportunity_id:
        q = q.filter(Proposal.opportunity_id == opportunity_id)
    q = search_filter(q, p.search, Proposal.title, Proposal.code, Proposal.client_name)
    page = paginate(apply_sort(q, Proposal, p.sort, {"created_at", "status", "title"}), p.page, p.page_size)
    page["items"] = [proposal_out(x, include_versions=False) for x in page["items"]]
    return page


@router.post("", status_code=201)
def create(data: ProposalCreate, ctx: Ctx = Depends(require("proposals.manage")), db: Session = Depends(get_db)):
    opp = get_scoped(db, Opportunity, data.opportunity_id, ctx.org_id, "Opportunity")
    p = svc.create_proposal(db, ctx, opp, data)
    db.commit()
    return proposal_out(p)


@router.get("/{pid}")
def get_one(pid: int, ctx: Ctx = Depends(require("proposals.view")), db: Session = Depends(get_db)):
    return proposal_out(_get(db, ctx, pid))


@router.put("/{pid}/content")
def revise(pid: int, data: ProposalRevise, ctx: Ctx = Depends(require("proposals.manage")),
           db: Session = Depends(get_db)):
    p = svc.revise_proposal(db, ctx, _get(db, ctx, pid), data)
    db.commit()
    return proposal_out(p)


@router.post("/{pid}/submit")
def submit(pid: int, ctx: Ctx = Depends(require("proposals.manage")), db: Session = Depends(get_db)):
    p = _get(db, ctx, pid)
    svc.submit_for_approval(db, ctx, p)
    db.commit()
    return proposal_out(p)


@router.post("/{pid}/decision")
def decision(pid: int, data: DecisionIn, ctx: Ctx = Depends(require("proposals.approve")),
             db: Session = Depends(get_db)):
    p = get_scoped(db, Proposal, pid, ctx.org_id, "Proposal")
    svc.decide_approval(db, ctx, p, data.approve, data.note)
    db.commit()
    return proposal_out(p)


@router.post("/{pid}/send")
def send(pid: int, data: SendIn, ctx: Ctx = Depends(require("proposals.manage")), db: Session = Depends(get_db)):
    p = _get(db, ctx, pid)
    svc.check_edit(ctx, p.opportunity)
    svc.mark_sent(db, ctx, p)
    delivery = None
    if data.email_client:
        if not p.client_email:
            raise BusinessRuleError("The proposal has no client email. Add one or untick 'email client'.")
        v = svc.current_version(p)
        body = (data.message or f"Dear {p.client_name},\n\nPlease find our proposal {p.code} "
                f"(v{v.version_number}) for {p.title}. Total: {v.currency} {v.total_amount}. "
                f"Valid until {v.valid_until}.\n\nYou can review and respond in the client portal.")
        result = get_email_provider().send(p.client_email, f"Proposal {p.code}: {p.title}", body)
        db.add(Communication(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "comm", "CM-"),
                             channel="email", direction="outbound", subject=f"Proposal {p.code}: {p.title}",
                             body=body, sender=ctx.user.email, recipient=p.client_email, occurred_at=utcnow(),
                             delivery_status=result.status, delivery_detail=result.detail,
                             account_id=p.account_id, lead_id=p.opportunity.lead_id if not p.account_id else None,
                             opportunity_id=p.opportunity_id, created_by_id=ctx.user_id))
        delivery = {"status": result.status, "detail": result.detail}
    db.commit()
    return {**proposal_out(p), "delivery": delivery}


@router.post("/{pid}/client-response")
def record_response(pid: int, data: ClientResponseIn, ctx: Ctx = Depends(require("proposals.manage")),
                    db: Session = Depends(get_db)):
    p = _get(db, ctx, pid)
    svc.client_response(db, ctx, p, data.response, data.note, by_client=False)
    db.commit()
    return proposal_out(p)


@router.get("/{pid}/history", response_model=list[HistoryEntry])
def proposal_history(pid: int, ctx: Ctx = Depends(require("proposals.view")), db: Session = Depends(get_db)):
    _get(db, ctx, pid)
    return history(db, ctx.org_id, "proposal", pid)


@router.get("/{pid}/pdf")
def pdf(pid: int, version: int | None = None, ctx: Ctx = Depends(require("proposals.view")),
        db: Session = Depends(get_db)):
    p = _get(db, ctx, pid)
    num = version or p.current_version
    v = next((x for x in p.versions if x.version_number == num), None)
    if not v:
        raise NotFound("Proposal version")
    content = render_proposal_pdf(db.get(Organization, ctx.org_id), p, v)
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{p.code}-v{num}.pdf"'})
