from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import EmailStr, Field
from sqlalchemy.orm import Session

from app.api.deps import Ctx, require
from app.core.config import settings
from app.core.errors import BusinessRuleError, Conflict, Forbidden, NotFound
from app.core.permissions import EMPLOYEE_ROLES, ROLES
from app.core.security import generate_token, hash_token
from app.database.session import get_db
from app.models import AuditLog, Invitation, OrganizationMembership, User
from app.schemas.auth import Password
from app.schemas.common import Clean
from app.services.auth_service import create_user, role_by_key
from app.services.common import apply_changes, audit, ensure_account, ensure_member
from app.services.messaging import get_email_provider
from app.services.team_service import pending_work_counts, transfer_pending_work, workloads
from app.utils.timeutils import utcnow

router = APIRouter(prefix="/users", tags=["Team management"])


class MemberCreateIn(Clean):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: Password
    role: str
    department: str | None = Field(None, max_length=80)
    job_title: str | None = Field(None, max_length=120)
    phone: str | None = Field(None, max_length=40)
    reporting_manager_id: int | None = None
    account_id: int | None = None  # only for client users


class InviteIn(Clean):
    email: EmailStr
    role: str
    department: str | None = Field(None, max_length=80)


class MemberUpdateIn(Clean):
    role: str | None = None
    department: str | None = Field(None, max_length=80)
    job_title: str | None = Field(None, max_length=120)
    phone: str | None = Field(None, max_length=40)
    reporting_manager_id: int | None = None
    account_id: int | None = None


class DeactivateIn(Clean):
    transfer_to_user_id: int | None = None
    reason: str | None = Field(None, max_length=500)


def _assignable_role(ctx: Ctx, key: str) -> str:
    if key not in ROLES or key == "platform_super_admin":
        raise BusinessRuleError("Invalid role.")
    if key == "org_admin" and ctx.role not in ("org_admin", "platform_super_admin"):
        raise Forbidden("Only organization admins can grant the admin role.")
    return key


def member_out(m: OrganizationMembership, load: dict | None = None) -> dict:
    u = m.user
    return {
        "user_id": u.id, "membership_id": m.id, "full_name": u.full_name, "email": u.email, "phone": u.phone,
        "job_title": u.job_title, "role": m.role.key, "role_label": m.role.label, "department": m.department,
        "reporting_manager": {"id": m.reporting_manager.id, "full_name": m.reporting_manager.full_name}
        if m.reporting_manager else None,
        "is_active": m.is_active and u.is_active, "account_id": m.account_id, "joined_at": m.created_at,
        "last_login_at": u.last_login_at,
        "workload": (load or {}).get(u.id, {"leads": 0, "tasks": 0, "opportunities": 0, "tickets": 0,
                                            "work_items": 0, "total": 0}),
    }


def _get_member(db, org_id, user_id) -> OrganizationMembership:
    m = db.query(OrganizationMembership).filter_by(organization_id=org_id, user_id=user_id).first()
    if not m:
        raise NotFound("Team member")
    return m


@router.get("")
def list_members(role: str | None = None, active: bool | None = None, search: str | None = None,
                 employees_only: bool = False, ctx: Ctx = Depends(require("users.view")),
                 db: Session = Depends(get_db)):
    q = db.query(OrganizationMembership).filter_by(organization_id=ctx.org_id)
    members = q.all()
    load = workloads(db, ctx.org_id)
    out = []
    for m in members:
        if role and m.role.key != role:
            continue
        if employees_only and m.role.key == "client":
            continue
        if active is not None and (m.is_active and m.user.is_active) != active:
            continue
        if search and search.lower() not in (m.user.full_name + " " + m.user.email).lower():
            continue
        out.append(member_out(m, load))
    out.sort(key=lambda x: (not x["is_active"], x["full_name"].lower()))
    return out


@router.get("/roles")
def list_roles(ctx: Ctx = Depends(require("users.view"))):
    return [{"key": k, "label": v["label"], "permissions": sorted(v["perms"])} for k, v in ROLES.items()
            if k != "platform_super_admin"]


@router.post("", status_code=201)
def create_member(data: MemberCreateIn, ctx: Ctx = Depends(require("users.manage")), db: Session = Depends(get_db)):
    role_key = _assignable_role(ctx, data.role)
    if role_key == "client":
        if not data.account_id:
            raise BusinessRuleError("Client users must be linked to a client account.")
        ensure_account(db, ctx.org_id, data.account_id)
    ensure_member(db, ctx.org_id, data.reporting_manager_id, label="Reporting manager")
    user = create_user(db, email=data.email, full_name=data.full_name, password=data.password,
                       job_title=data.job_title, phone=data.phone)
    m = OrganizationMembership(organization_id=ctx.org_id, user_id=user.id, role_id=role_by_key(db, role_key).id,
                               department=data.department, reporting_manager_id=data.reporting_manager_id,
                               account_id=data.account_id if role_key == "client" else None)
    db.add(m)
    audit(db, ctx, "user.created", "user", user.id, f"Added {user.full_name} as {ROLES[role_key]['label']}")
    db.commit()
    return member_out(m)


@router.post("/invite", status_code=201)
def invite(data: InviteIn, ctx: Ctx = Depends(require("users.manage")), db: Session = Depends(get_db)):
    role_key = _assignable_role(ctx, data.role)
    if role_key == "client":
        raise BusinessRuleError("Create client portal users directly from the client account.")
    existing = db.query(User).filter_by(email=data.email.lower()).first()
    if existing and db.query(OrganizationMembership).filter_by(user_id=existing.id,
                                                               organization_id=ctx.org_id).first():
        raise Conflict("This person is already a member of the organization.")
    token = generate_token()
    inv = Invitation(organization_id=ctx.org_id, email=data.email.lower(), role_id=role_by_key(db, role_key).id,
                     department=data.department, token_hash=hash_token(token),
                     expires_at=utcnow() + timedelta(days=7), invited_by_id=ctx.user_id)
    db.add(inv)
    link = f"{settings.FRONTEND_URL}/accept-invite?token={token}"
    result = get_email_provider().send(inv.email, "You're invited to HARG03 CRM",
                                       f"{ctx.user.full_name} invited you to join. Accept: {link}")
    audit(db, ctx, "user.invited", "user", None, f"Invited {inv.email} as {ROLES[role_key]['label']}")
    db.commit()
    resp = {"email": inv.email, "expires_at": inv.expires_at, "delivery_status": result.status,
            "delivery_detail": result.detail}
    if not settings.is_production:
        resp["invite_link"] = link  # so the admin can share it when no email provider is configured
    return resp


@router.get("/invitations")
def list_invitations(ctx: Ctx = Depends(require("users.manage")), db: Session = Depends(get_db)):
    rows = (db.query(Invitation).filter_by(organization_id=ctx.org_id, accepted_at=None)
            .order_by(Invitation.created_at.desc()).all())
    return [{"id": i.id, "email": i.email, "role_label": i.role.label, "expires_at": i.expires_at,
             "expired": i.expires_at < utcnow()} for i in rows]


@router.get("/{user_id}")
def get_member(user_id: int, ctx: Ctx = Depends(require("users.view")), db: Session = Depends(get_db)):
    m = _get_member(db, ctx.org_id, user_id)
    out = member_out(m, workloads(db, ctx.org_id))
    out["pending_work"] = pending_work_counts(db, ctx.org_id, user_id)
    return out


@router.get("/{user_id}/activity")
def member_activity(user_id: int, ctx: Ctx = Depends(require("users.view")), db: Session = Depends(get_db),
                    limit: int = Query(50, le=200)):
    _get_member(db, ctx.org_id, user_id)
    rows = (db.query(AuditLog).filter_by(organization_id=ctx.org_id, user_id=user_id)
            .order_by(AuditLog.created_at.desc()).limit(limit).all())
    return [{"id": r.id, "action": r.action, "summary": r.summary, "entity_type": r.entity_type,
             "entity_id": r.entity_id, "created_at": r.created_at} for r in rows]


@router.patch("/{user_id}")
def update_member(user_id: int, data: MemberUpdateIn, ctx: Ctx = Depends(require("users.manage")),
                  db: Session = Depends(get_db)):
    m = _get_member(db, ctx.org_id, user_id)
    payload = data.model_dump(exclude_unset=True)
    changes = {}
    if "role" in payload and payload["role"]:
        new_role = _assignable_role(ctx, payload.pop("role"))
        if m.role.key == "org_admin" and new_role != "org_admin" and user_id == ctx.user_id:
            raise BusinessRuleError("You cannot remove your own admin role.")
        if new_role != m.role.key:
            changes["role"] = [m.role.key, new_role]
            m.role_id = role_by_key(db, new_role).id
    payload.pop("role", None)
    if "reporting_manager_id" in payload:
        if payload["reporting_manager_id"] == user_id:
            raise BusinessRuleError("An employee cannot report to themselves.")
        ensure_member(db, ctx.org_id, payload["reporting_manager_id"], label="Reporting manager")
    if payload.get("account_id"):
        ensure_account(db, ctx.org_id, payload["account_id"])
    user_fields = {k: payload.pop(k) for k in ("job_title", "phone") if k in payload}
    changes.update(apply_changes(m, payload))
    changes.update(apply_changes(m.user, user_fields))
    if changes:
        audit(db, ctx, "user.updated", "user", user_id, f"Updated {m.user.full_name}", changes)
    db.commit()
    db.refresh(m)
    return member_out(m, workloads(db, ctx.org_id))


@router.post("/{user_id}/deactivate")
def deactivate(user_id: int, data: DeactivateIn, ctx: Ctx = Depends(require("users.manage")),
               db: Session = Depends(get_db)):
    m = _get_member(db, ctx.org_id, user_id)
    if user_id == ctx.user_id:
        raise BusinessRuleError("You cannot deactivate yourself.")
    if not m.is_active:
        raise BusinessRuleError("This member is already inactive.")
    pending = pending_work_counts(db, ctx.org_id, user_id)
    moved = {}
    if pending["total"] > 0:
        if not data.transfer_to_user_id:
            raise BusinessRuleError(
                f"This employee has {pending['total']} pending item(s). Choose an active employee to receive them.",
                details=pending)
        moved = transfer_pending_work(db, ctx.org_id, user_id, data.transfer_to_user_id)
    m.is_active = False
    m.deactivated_at = utcnow()
    audit(db, ctx, "user.deactivated", "user", user_id,
          f"Deactivated {m.user.full_name}" + (f"; transferred work to user #{data.transfer_to_user_id}" if moved else ""),
          {"moved": moved, "reason": data.reason})
    db.commit()
    return {"deactivated": True, "transferred": moved}


@router.post("/{user_id}/activate")
def activate(user_id: int, ctx: Ctx = Depends(require("users.manage")), db: Session = Depends(get_db)):
    m = _get_member(db, ctx.org_id, user_id)
    m.is_active = True
    m.deactivated_at = None
    audit(db, ctx, "user.activated", "user", user_id, f"Re-activated {m.user.full_name}")
    db.commit()
    return member_out(m)


@router.get("/meta/employee-roles")
def employee_roles(ctx: Ctx = Depends(require("users.view"))):
    return sorted(EMPLOYEE_ROLES)
