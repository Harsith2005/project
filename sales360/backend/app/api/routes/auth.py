from datetime import timedelta

import jwt
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import Ctx, Unauthorized, get_ctx
from app.core.config import settings
from app.core.errors import BusinessRuleError, NotFound
from app.core.permissions import ROLES
from app.core.security import decode_token, generate_token, hash_password, hash_token, verify_password
from app.database.session import get_db
from app.models import Invitation, OrganizationMembership, PasswordResetToken, User
from app.schemas.auth import (AcceptInviteIn, ChangePasswordIn, ForgotIn, LoginIn, MeOut, ProfileUpdateIn,
                              RefreshIn, RegisterOrgIn, ResetIn, SwitchOrgIn)
from app.services.auth_service import (active_memberships, create_organization, create_user, issue_tokens,
                                       me_payload)
from app.services.common import apply_changes, audit
from app.services.messaging import get_email_provider
from app.utils.timeutils import utcnow

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _session_response(db: Session, user: User, org_id: int | None) -> dict:
    from app.api.deps import Ctx as _Ctx
    m = None
    role, perms = "none", set()
    if org_id is not None:
        m = db.query(OrganizationMembership).filter_by(user_id=user.id, organization_id=org_id).first()
        role = m.role.key
        perms = set(ROLES[role]["perms"])
    if user.is_platform_admin:
        perms.add("platform.admin")
    ctx = _Ctx(user=user, membership=m, org_id=org_id, role=role, perms=perms)
    return {**issue_tokens(user, org_id), "user": me_payload(db, ctx)}


@router.post("/register-organization", status_code=201)
def register_organization(data: RegisterOrgIn, db: Session = Depends(get_db)):
    user = create_user(db, email=data.email, full_name=data.full_name, password=data.password)
    org = create_organization(db, name=data.organization_name, admin=user, industry=data.industry,
                              timezone=data.timezone, currency=data.currency)
    audit(db, None, "organization.registered", "organization", org.id, f"Organization '{org.name}' registered",
          org_id=org.id)
    db.commit()
    return _session_response(db, user, org.id)


@router.post("/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=data.email.lower()).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise Unauthorized("Invalid email or password.")
    if not user.is_active:
        raise Unauthorized("Your account has been deactivated. Contact your administrator.")
    memberships = active_memberships(db, user)
    org_id = None
    if data.organization_id is not None:
        if not any(m.organization_id == data.organization_id for m in memberships):
            raise Unauthorized("You do not have access to that organization.")
        org_id = data.organization_id
    elif memberships:
        org_id = memberships[0].organization_id
    elif not user.is_platform_admin:
        raise Unauthorized("Your account is not an active member of any organization.")
    user.last_login_at = utcnow()
    audit(db, None, "auth.login", "user", user.id, f"{user.full_name} signed in", org_id=org_id)
    db.commit()
    return _session_response(db, user, org_id)


@router.post("/refresh")
def refresh(data: RefreshIn, db: Session = Depends(get_db)):
    try:
        payload = decode_token(data.refresh_token, "refresh")
    except jwt.ExpiredSignatureError:
        raise Unauthorized("Session expired. Please sign in again.", code="token_expired")
    except jwt.PyJWTError:
        raise Unauthorized("Invalid refresh token.")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise Unauthorized("Account is inactive.")
    org_id = payload.get("org")
    if org_id is not None and not any(m.organization_id == org_id for m in active_memberships(db, user)):
        raise Unauthorized("You no longer have access to this organization.")
    return _session_response(db, user, org_id)


@router.post("/logout", status_code=204)
def logout(ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    # JWTs are stateless; the client discards both tokens. The event is audited.
    audit(db, ctx, "auth.logout", "user", ctx.user_id, f"{ctx.user.full_name} signed out")
    db.commit()


@router.post("/switch-organization")
def switch_org(data: SwitchOrgIn, ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    if not any(m.organization_id == data.organization_id for m in active_memberships(db, ctx.user)):
        raise BusinessRuleError("You are not a member of that organization.")
    return _session_response(db, ctx.user, data.organization_id)


@router.get("/me", response_model=MeOut)
def me(ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    return me_payload(db, ctx)


@router.patch("/me", response_model=MeOut)
def update_me(data: ProfileUpdateIn, ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    changes = apply_changes(ctx.user, data.model_dump(exclude_unset=True, exclude_none=True))
    if changes:
        audit(db, ctx, "user.profile_updated", "user", ctx.user_id, "Profile updated", changes)
    db.commit()
    return me_payload(db, ctx)


@router.post("/change-password", status_code=204)
def change_password(data: ChangePasswordIn, ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    if not verify_password(data.current_password, ctx.user.password_hash):
        raise BusinessRuleError("Current password is incorrect.")
    ctx.user.password_hash = hash_password(data.new_password)
    audit(db, ctx, "user.password_changed", "user", ctx.user_id, "Password changed")
    db.commit()


@router.post("/forgot-password")
def forgot_password(data: ForgotIn, db: Session = Depends(get_db)):
    generic = {"message": "If an account exists for that email, a reset link has been generated."}
    user = db.query(User).filter_by(email=data.email.lower()).first()
    if not user or not user.is_active:
        return generic
    token = generate_token()
    db.add(PasswordResetToken(user_id=user.id, token_hash=hash_token(token),
                              expires_at=utcnow() + timedelta(hours=1)))
    link = f"{settings.FRONTEND_URL}/reset-password?token={token}"
    result = get_email_provider().send(user.email, "Reset your HARG03 password",
                                       f"Use this link within 1 hour to reset your password:\n{link}")
    audit(db, None, "auth.password_reset_requested", "user", user.id, "Password reset requested")
    db.commit()
    response = {**generic, "delivery_status": result.status}
    if settings.DEV_EXPOSE_RESET_TOKEN and not settings.is_production:
        response["dev_reset_token"] = token  # development convenience only
    return response


@router.post("/reset-password", status_code=204)
def reset_password(data: ResetIn, db: Session = Depends(get_db)):
    rec = db.query(PasswordResetToken).filter_by(token_hash=hash_token(data.token)).first()
    if not rec or rec.used_at or rec.expires_at < utcnow():
        raise BusinessRuleError("This reset link is invalid or has expired.")
    user = db.get(User, rec.user_id)
    user.password_hash = hash_password(data.password)
    rec.used_at = utcnow()
    audit(db, None, "auth.password_reset", "user", user.id, "Password reset completed")
    db.commit()


@router.get("/invitations/{token}")
def invitation_info(token: str, db: Session = Depends(get_db)):
    inv = db.query(Invitation).filter_by(token_hash=hash_token(token)).first()
    if not inv or inv.accepted_at or inv.expires_at < utcnow():
        raise NotFound("Invitation")
    from app.models import Organization
    org = db.get(Organization, inv.organization_id)
    return {"email": inv.email, "organization": org.name, "role": inv.role.label}


@router.post("/accept-invitation")
def accept_invitation(data: AcceptInviteIn, db: Session = Depends(get_db)):
    inv = db.query(Invitation).filter_by(token_hash=hash_token(data.token)).first()
    if not inv or inv.accepted_at or inv.expires_at < utcnow():
        raise BusinessRuleError("This invitation is invalid or has expired.")
    user = db.query(User).filter_by(email=inv.email).first()
    if user:
        if not verify_password(data.password, user.password_hash):
            raise BusinessRuleError("An account with this email exists. Enter its current password to join.")
    else:
        user = create_user(db, email=inv.email, full_name=data.full_name, password=data.password)
    exists = db.query(OrganizationMembership).filter_by(user_id=user.id, organization_id=inv.organization_id).first()
    if exists:
        raise BusinessRuleError("You are already a member of this organization.")
    db.add(OrganizationMembership(organization_id=inv.organization_id, user_id=user.id, role_id=inv.role_id,
                                  department=inv.department))
    inv.accepted_at = utcnow()
    audit(db, None, "user.joined", "user", user.id, f"{user.full_name} accepted invitation",
          org_id=inv.organization_id)
    db.commit()
    return _session_response(db, user, inv.organization_id)
