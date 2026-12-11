from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.core.errors import BusinessRuleError
from app.database.session import get_db
from app.models import Lead, Opportunity, Organization, Proposal
from app.schemas.common import HistoryEntry, Page
from app.schemas.crm import CloseLostIn, CloseWonIn, OpportunityIn, OpportunityOut, OpportunityUpdate, StageIn
from app.services import sales_service as svc
from app.services.common import (apply_changes, apply_sort, audit, ensure_account, ensure_member, get_scoped,
                                 history, next_code, paginate, scoped, search_filter)
from app.services.notifications import notify
from app.utils.calculations import money
from app.utils.timeutils import utcnow

router = APIRouter(prefix="/opportunities", tags=["Opportunities & pipeline"])
SORTABLE = {"created_at", "value", "expected_close_date", "probability", "name", "stage", "updated_at"}


def _visible(q, ctx: Ctx):
    # Sales executives see their own pipeline; managers/others with opps.view see all.
    if ctx.role == "sales_executive":
        q = q.filter(Opportunity.owner_id == ctx.user_id)
    return q


def _get(db, ctx, opp_id) -> Opportunity:
    opp = get_scoped(db, Opportunity, opp_id, ctx.org_id, "Opportunity")
    if ctx.role == "sales_executive" and opp.owner_id != ctx.user_id:
        from app.core.errors import Forbidden
        raise Forbidden("You can only access your own opportunities.")
    return opp


@router.get("", response_model=Page[OpportunityOut])
def list_opps(p: PageParams = Depends(), stage: str | None = None, owner_id: int | None = None,
              account_id: int | None = None, status: str | None = None,
              ctx: Ctx = Depends(require("opps.view")), db: Session = Depends(get_db)):
    q = _visible(scoped(db, Opportunity, ctx.org_id), ctx)
    if stage:
        q = q.filter(Opportunity.stage.in_(stage.split(",")))
    if status == "open":
        q = q.filter(Opportunity.stage.in_(svc.OPEN_STAGES))
    elif status == "closed":
        q = q.filter(Opportunity.stage.in_(("closed_won", "closed_lost")))
    if owner_id:
        q = q.filter(Opportunity.owner_id == owner_id)
    if account_id:
        q = q.filter(Opportunity.account_id == account_id)
    q = search_filter(q, p.search, Opportunity.name, Opportunity.code)
    return paginate(apply_sort(q, Opportunity, p.sort, SORTABLE), p.page, p.page_size)


@router.get("/pipeline")
def pipeline(owner_id: int | None = None, ctx: Ctx = Depends(require("opps.view")), db: Session = Depends(get_db)):
    q = _visible(scoped(db, Opportunity, ctx.org_id), ctx)
    if owner_id:
        q = q.filter(Opportunity.owner_id == owner_id)
    recent = utcnow().replace(hour=0, minute=0, second=0)
    from datetime import timedelta
    cutoff = recent - timedelta(days=90)
    rows = q.filter((Opportunity.closed_at.is_(None)) | (Opportunity.closed_at >= cutoff)).all()
    columns = {s: {"stage": s, "label": svc.STAGE_LABELS[s], "items": [], "total": Decimal("0"),
                   "weighted": Decimal("0")} for s in list(svc.STAGE_LABELS)}
    for o in rows:
        col = columns[o.stage]
        col["items"].append(OpportunityOut.model_validate(o).model_dump(mode="json"))
        val = o.final_value if o.stage == "closed_won" and o.final_value is not None else o.value
        col["total"] += val
        col["weighted"] += money(val * o.probability / 100)
    out = []
    for c in columns.values():
        c["count"] = len(c["items"])
        c["total"] = f"{c['total']:.2f}"
        c["weighted"] = f"{c['weighted']:.2f}"
        out.append(c)
    return out


@router.get("/forecast")
def forecast(ctx: Ctx = Depends(require("opps.view")), db: Session = Depends(get_db)):
    rows = _visible(scoped(db, Opportunity, ctx.org_id), ctx).filter(
        Opportunity.stage.in_(svc.OPEN_STAGES)).all()
    months = defaultdict(lambda: {"pipeline": Decimal("0"), "weighted": Decimal("0"), "count": 0})
    for o in rows:
        key = o.expected_close_date.strftime("%Y-%m") if o.expected_close_date else "unscheduled"
        months[key]["pipeline"] += o.value
        months[key]["weighted"] += money(o.value * o.probability / 100)
        months[key]["count"] += 1
    return [{"month": k, "pipeline": f"{v['pipeline']:.2f}", "weighted": f"{v['weighted']:.2f}", "count": v["count"]}
            for k, v in sorted(months.items())]


@router.get("/win-loss")
def win_loss(ctx: Ctx = Depends(require("opps.view")), db: Session = Depends(get_db)):
    rows = _visible(scoped(db, Opportunity, ctx.org_id), ctx).filter(
        Opportunity.stage.in_(("closed_won", "closed_lost"))).all()
    won = [o for o in rows if o.stage == "closed_won"]
    lost = [o for o in rows if o.stage == "closed_lost"]
    reasons = defaultdict(int)
    for o in lost:
        reasons[o.loss_reason or "unspecified"] += 1
    total = len(won) + len(lost)
    return {
        "won": len(won), "lost": len(lost), "win_rate": round(len(won) * 100 / total, 1) if total else 0,
        "won_value": f"{sum((o.final_value or o.value for o in won), Decimal('0')):.2f}",
        "lost_value": f"{sum((o.value for o in lost), Decimal('0')):.2f}",
        "loss_reasons": [{"reason": k, "count": v} for k, v in sorted(reasons.items(), key=lambda x: -x[1])],
    }


@router.post("", response_model=OpportunityOut, status_code=201)
def create_opp(data: OpportunityIn, ctx: Ctx = Depends(require("opps.manage")), db: Session = Depends(get_db)):
    org = db.get(Organization, ctx.org_id)
    owner = data.owner_id or ctx.user_id
    if owner != ctx.user_id and ctx.role not in ("org_admin", "sales_manager", "platform_super_admin"):
        raise BusinessRuleError("Only a Sales Manager can create opportunities for another employee.")
    ensure_member(db, ctx.org_id, owner, label="Owner")
    ensure_account(db, ctx.org_id, data.account_id)
    if data.lead_id:
        lead = get_scoped(db, Lead, data.lead_id, ctx.org_id, "Lead")
        if lead.converted_opportunity_id:
            raise BusinessRuleError("This lead has already been converted to an opportunity.")
    opp = Opportunity(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "opportunity", "OP-"),
                      **{**data.model_dump(), "owner_id": owner, "currency": (data.currency or org.currency).upper()})
    db.add(opp)
    db.flush()
    audit(db, ctx, "opportunity.created", "opportunity", opp.id, f"Opportunity {opp.code} created")
    if owner != ctx.user_id:
        notify(db, ctx.org_id, owner, type="task_assigned", title="Opportunity assigned",
               message=f"{opp.code} · {opp.name}", entity_type="opportunity", entity_id=opp.id,
               event_key=f"opp_owner:{opp.id}:{owner}")
    db.commit()
    db.refresh(opp)
    return opp


@router.get("/{opp_id}", response_model=OpportunityOut)
def get_opp(opp_id: int, ctx: Ctx = Depends(require("opps.view")), db: Session = Depends(get_db)):
    return _get(db, ctx, opp_id)


@router.patch("/{opp_id}", response_model=OpportunityOut)
def update_opp(opp_id: int, data: OpportunityUpdate, ctx: Ctx = Depends(require("opps.manage")),
               db: Session = Depends(get_db)):
    opp = _get(db, ctx, opp_id)
    svc.check_edit(ctx, opp)
    if opp.stage in ("closed_won", "closed_lost"):
        raise BusinessRuleError("Closed opportunities are read-only.")
    payload = data.model_dump(exclude_unset=True)
    if "owner_id" in payload and payload["owner_id"] != opp.owner_id:
        if ctx.role not in ("org_admin", "sales_manager", "platform_super_admin"):
            raise BusinessRuleError("Only a Sales Manager can change the owner.")
        ensure_member(db, ctx.org_id, payload["owner_id"], label="Owner")
    if payload.get("account_id"):
        ensure_account(db, ctx.org_id, payload["account_id"])
    changes = apply_changes(opp, payload)
    if changes:
        audit(db, ctx, "opportunity.updated", "opportunity", opp.id, "Opportunity updated", changes)
    db.commit()
    db.refresh(opp)
    return opp


@router.post("/{opp_id}/stage", response_model=OpportunityOut)
def change_stage(opp_id: int, data: StageIn, ctx: Ctx = Depends(require("opps.manage")),
                 db: Session = Depends(get_db)):
    opp = _get(db, ctx, opp_id)
    svc.move_stage(db, ctx, opp, data.stage, data.note)
    db.commit()
    db.refresh(opp)
    return opp


@router.post("/{opp_id}/close-won")
def close_won(opp_id: int, data: CloseWonIn, ctx: Ctx = Depends(require("opps.close")),
              db: Session = Depends(get_db)):
    opp = _get(db, ctx, opp_id)
    result = svc.close_won(db, ctx, opp, proposal_id=data.proposal_id, final_value=data.final_value,
                           closure_date=data.closure_date, contract_months=data.contract_months,
                           contract_start_date=data.contract_start_date)
    db.commit()
    db.refresh(opp)
    return {"opportunity": OpportunityOut.model_validate(opp).model_dump(mode="json"), **result}


@router.post("/{opp_id}/close-lost", response_model=OpportunityOut)
def close_lost(opp_id: int, data: CloseLostIn, ctx: Ctx = Depends(require("opps.close")),
               db: Session = Depends(get_db)):
    opp = _get(db, ctx, opp_id)
    svc.close_lost(db, ctx, opp, data.loss_reason, data.comments)
    db.commit()
    db.refresh(opp)
    return opp


@router.get("/{opp_id}/history", response_model=list[HistoryEntry])
def opp_history(opp_id: int, ctx: Ctx = Depends(require("opps.view")), db: Session = Depends(get_db)):
    _get(db, ctx, opp_id)
    return history(db, ctx.org_id, "opportunity", opp_id)


@router.get("/{opp_id}/proposals")
def opp_proposals(opp_id: int, ctx: Ctx = Depends(require("opps.view")), db: Session = Depends(get_db)):
    _get(db, ctx, opp_id)
    from app.api.routes.proposals import proposal_out
    rows = scoped(db, Proposal, ctx.org_id).filter(Proposal.opportunity_id == opp_id).order_by(
        Proposal.created_at.desc()).all()
    return [proposal_out(p) for p in rows]
