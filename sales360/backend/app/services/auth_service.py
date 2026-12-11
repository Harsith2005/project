import re
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError, Conflict
from app.core.permissions import PERMISSIONS, ROLES
from app.core.security import create_access_token, create_refresh_token, hash_password
from app.models import Organization, OrganizationMembership, Permission, Role, Subscription, User
from app.utils.timeutils import utcnow


def sync_roles_permissions(db: Session) -> None:
    """Idempotently mirrors the code-defined RBAC catalogue into the database."""
    existing_perms = {p.code: p for p in db.query(Permission).all()}
    for code, desc in PERMISSIONS.items():
        if code not in existing_perms:
            p = Permission(code=code, description=desc)
            db.add(p)
            existing_perms[code] = p
        else:
            existing_perms[code].description = desc
    db.flush()
    existing_roles = {r.key: r for r in db.query(Role).all()}
    for key, spec in ROLES.items():
        role = existing_roles.get(key) or Role(key=key, label=spec["label"], is_system=True)
        role.label = spec["label"]
        role.permissions = [existing_perms[c] for c in sorted(spec["perms"])]
        db.add(role)
    db.commit()


def role_by_key(db: Session, key: str) -> Role:
    role = db.query(Role).filter_by(key=key).first()
    if not role:
        raise AppError(f"Unknown role '{key}'.", 422)
    return role


def slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "org"
    return base


def unique_slug(db: Session, name: str) -> str:
    base = slugify(name)
    slug, i = base, 2
    while db.query(Organization.id).filter_by(slug=slug).first():
        slug = f"{base}-{i}"
        i += 1
    return slug


def create_organization(db: Session, *, name: str, admin: User, industry=None, timezone="UTC",
                        currency="USD", role_key="org_admin") -> Organization:
    org = Organization(name=name, slug=unique_slug(db, name), industry=industry, timezone=timezone,
                       currency=currency.upper())
    db.add(org)
    db.flush()
    now = utcnow()
    db.add(Subscription(organization_id=org.id, plan="trial", status="trialing", seats=10,
                        trial_ends_at=now + timedelta(days=14), current_period_end=now + timedelta(days=14)))
    db.add(OrganizationMembership(organization_id=org.id, user_id=admin.id, role_id=role_by_key(db, role_key).id,
                                  department="Management"))
    db.flush()
    return org


def create_user(db: Session, *, email: str, full_name: str, password: str, **extra) -> User:
    email = email.lower().strip()
    if db.query(User.id).filter_by(email=email).first():
        raise Conflict("An account with this email already exists.")
    user = User(email=email, full_name=full_name, password_hash=hash_password(password), **extra)
    db.add(user)
    db.flush()
    return user


def issue_tokens(user: User, org_id: int | None) -> dict:
    return {
        "access_token": create_access_token(user.id, org_id),
        "refresh_token": create_refresh_token(user.id, org_id),
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


def active_memberships(db: Session, user: User) -> list[OrganizationMembership]:
    return [m for m in db.query(OrganizationMembership).filter_by(user_id=user.id, is_active=True).all()
            if m.organization.is_active]


def me_payload(db: Session, ctx) -> dict:
    user = ctx.user
    memberships = active_memberships(db, user)
    org = ctx.membership.organization if ctx.membership else None
    return {
        "id": user.id, "email": user.email, "full_name": user.full_name, "phone": user.phone,
        "job_title": user.job_title, "theme": user.theme, "is_platform_admin": user.is_platform_admin,
        "organization": {"id": org.id, "name": org.name, "slug": org.slug, "currency": org.currency} if org else None,
        "role": ctx.role, "role_label": ROLES.get(ctx.role, {}).get("label", "—"),
        "permissions": sorted(ctx.perms), "client_account_id": ctx.client_account_id,
        "memberships": [{
            "organization": {"id": m.organization.id, "name": m.organization.name, "slug": m.organization.slug},
            "role": m.role.key, "role_label": m.role.label} for m in memberships],
    }
