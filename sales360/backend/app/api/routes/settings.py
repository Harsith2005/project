from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, get_ctx, require
from app.core.errors import BusinessRuleError, NotFound
from app.database.session import get_db
from app.models import AuditLog, Organization, OrganizationMembership, Role, Subscription
from app.schemas.auth import OrgSettingsIn, OrgSettingsOut
from app.services.auth_service import create_organization, issue_tokens
from app.services.common import apply_changes, audit, paginate
from app.services.messaging import provider_status
from app.services.scheduling import run_all_jobs
from app.utils.business_hours import SLA_TARGETS_HOURS, BusinessCalendar
from app.utils.timeutils import utcnow

router = APIRouter(tags=["Organization & settings"])

PLANS = {
    "trial": {"label": "Trial", "seats": 10, "price_month": 0},
    "starter": {"label": "Starter", "seats": 5, "price_month": 29},
    "growth": {"label": "Growth", "seats": 25, "price_month": 99},
    "enterprise": {"label": "Enterprise", "seats": 200, "price_month": 399},
}


class PlanIn(BaseModel):
    plan: Literal["starter", "growth", "enterprise"]


class NewOrgIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    industry: str | None = None
    timezone: str = "UTC"
    currency: str = Field("USD", min_length=3, max_length=3)


def sub_out(db, s: Subscription) -> dict:
    used = db.query(OrganizationMembership).filter_by(organization_id=s.organization_id, is_active=True).count()
    return {"plan": s.plan, "plan_label": PLANS.get(s.plan, {}).get("label", s.plan), "status": s.status,
            "seats": s.seats, "seats_used": used, "trial_ends_at": s.trial_ends_at,
            "current_period_end": s.current_period_end, "billing_mode": s.billing_mode,
            "billing_note": "Development mode: plan changes are recorded without charging. Connect a billing "
                            "provider before production use." if s.billing_mode == "development" else None,
            "plans": [{"key": k, **v} for k, v in PLANS.items() if k != "trial"]}


# ------------------------------------------------------------------ settings
@router.get("/settings/organization", response_model=OrgSettingsOut)
def get_org(ctx: Ctx = Depends(require("users.view")), db: Session = Depends(get_db)):
    return db.get(Organization, ctx.org_id)


@router.patch("/settings/organization", response_model=OrgSettingsOut)
def update_org(data: OrgSettingsIn, ctx: Ctx = Depends(require("org.manage")), db: Session = Depends(get_db)):
    org = db.get(Organization, ctx.org_id)
    payload = data.model_dump(exclude_unset=True)
    merged = {k: payload.get(k, getattr(org, k)) for k in ("timezone", "business_day_start", "business_day_end",
                                                           "working_days")}
    try:
        BusinessCalendar.from_strings(merged["timezone"], merged["business_day_start"], merged["business_day_end"],
                                      merged["working_days"])
    except Exception as exc:  # ZoneInfoNotFoundError / ValueError
        raise BusinessRuleError(f"Invalid business hours or timezone: {exc}")
    if "currency" in payload and payload["currency"]:
        payload["currency"] = payload["currency"].upper()
    changes = apply_changes(org, payload)
    if changes:
        audit(db, ctx, "organization.updated", "organization", org.id, "Organization settings updated", changes)
    db.commit()
    db.refresh(org)
    return org


@router.get("/settings/sla")
def sla_targets(ctx: Ctx = Depends(require("users.view"))):
    return [{"priority": k, "response_hours": v[0], "resolution_hours": v[1]} for k, v in SLA_TARGETS_HOURS.items()]


@router.get("/settings/subscription")
def get_subscription(ctx: Ctx = Depends(require("users.view")), db: Session = Depends(get_db)):
    s = db.query(Subscription).filter_by(organization_id=ctx.org_id).first()
    if not s:
        raise NotFound("Subscription")
    return sub_out(db, s)


@router.post("/settings/subscription")
def change_plan(data: PlanIn, ctx: Ctx = Depends(require("subscription.manage")), db: Session = Depends(get_db)):
    s = db.query(Subscription).filter_by(organization_id=ctx.org_id).first()
    seats = PLANS[data.plan]["seats"]
    used = db.query(OrganizationMembership).filter_by(organization_id=ctx.org_id, is_active=True).count()
    if used > seats:
        raise BusinessRuleError(f"The {PLANS[data.plan]['label']} plan allows {seats} active users; you have {used}.")
    old = s.plan
    s.plan, s.seats, s.status = data.plan, seats, "active"
    s.current_period_end = utcnow() + timedelta(days=30)
    audit(db, ctx, "subscription.changed", "organization", ctx.org_id, f"Plan {old} → {data.plan} (development billing)")
    db.commit()
    return sub_out(db, s)


@router.get("/settings/integrations")
def integrations(ctx: Ctx = Depends(require("users.view"))):
    return provider_status()


@router.get("/settings/roles")
def roles(ctx: Ctx = Depends(require("users.view")), db: Session = Depends(get_db)):
    return [{"key": r.key, "label": r.label, "permissions": [p.code for p in r.permissions]}
            for r in db.query(Role).order_by(Role.id).all() if r.key != "platform_super_admin"]


@router.post("/settings/jobs/run")
def run_jobs(ctx: Ctx = Depends(require("org.manage")), db: Session = Depends(get_db)):
    result = run_all_jobs(db, ctx.org_id)
    audit(db, ctx, "jobs.run", "organization", ctx.org_id, f"Background jobs run manually: {result}")
    db.commit()
    return {"result": result}


@router.get("/settings/audit-logs")
def audit_logs(p: PageParams = Depends(), entity_type: str | None = None, user_id: int | None = None,
               ctx: Ctx = Depends(require("audit.view")), db: Session = Depends(get_db)):
    q = db.query(AuditLog).filter(AuditLog.organization_id == ctx.org_id)
    if entity_type:
        q = q.filter(AuditLog.entity_type == entity_type)
    if user_id:
        q = q.filter(AuditLog.user_id == user_id)
    if p.search:
        q = q.filter(AuditLog.summary.ilike(f"%{p.search}%"))
    return paginate(q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()), p.page, p.page_size,
                    lambda r: {"id": r.id, "action": r.action, "entity_type": r.entity_type, "entity_id": r.entity_id,
                               "summary": r.summary, "user": r.user.full_name if r.user else "System",
                               "ip_address": r.ip_address, "created_at": r.created_at})


# ------------------------------------------------------------------ organizations
@router.get("/organizations/current", response_model=OrgSettingsOut)
def current(ctx: Ctx = Depends(require("users.view")), db: Session = Depends(get_db)):
    return db.get(Organization, ctx.org_id)


@router.post("/organizations", status_code=201)
def create_additional(data: NewOrgIn, ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    """Any signed-in user can create another workspace and becomes its admin."""
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(data.timezone)
    except Exception:
        raise BusinessRuleError("Unknown timezone.")
    org = create_organization(db, name=data.name, admin=ctx.user, industry=data.industry, timezone=data.timezone,
                              currency=data.currency)
    audit(db, ctx, "organization.created", "organization", org.id, f"Workspace '{org.name}' created", org_id=org.id)
    db.commit()
    return {"organization": {"id": org.id, "name": org.name, "slug": org.slug}, **issue_tokens(ctx.user, org.id)}


@router.get("/organizations")
def list_all(ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    if not ctx.has("platform.admin"):
        from app.core.errors import Forbidden
        raise Forbidden("Platform administrators only.")
    out = []
    for o in db.query(Organization).order_by(Organization.created_at.desc()).all():
        s = o.subscription
        out.append({"id": o.id, "name": o.name, "slug": o.slug, "is_active": o.is_active, "created_at": o.created_at,
                    "members": len(o.memberships), "plan": s.plan if s else None, "status": s.status if s else None})
    return out


@router.post("/organizations/{org_id}/status")
def set_org_status(org_id: int, active: bool, ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    if not ctx.has("platform.admin"):
        from app.core.errors import Forbidden
        raise Forbidden("Platform administrators only.")
    org = db.get(Organization, org_id)
    if not org:
        raise NotFound("Organization")
    if org_id == ctx.org_id and not active:
        raise BusinessRuleError("You cannot deactivate the workspace you are signed into.")
    org.is_active = active
    audit(db, ctx, "organization.status", "organization", org_id, f"Organization {'activated' if active else 'suspended'}",
          org_id=org_id)
    db.commit()
    return {"id": org.id, "is_active": org.is_active}
