from dataclasses import dataclass, field

import jwt
from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AppError, Forbidden
from app.core.permissions import ROLES
from app.core.security import decode_token
from app.database.session import get_db
from app.models import OrganizationMembership, User

bearer = HTTPBearer(auto_error=False)


@dataclass
class Ctx:
    """Authenticated request context. Organization and role ALWAYS come from the
    database membership of the token's user - never from client-supplied data."""
    user: User
    membership: OrganizationMembership | None
    org_id: int | None
    role: str
    perms: set[str] = field(default_factory=set)
    ip: str | None = None

    @property
    def user_id(self) -> int:
        return self.user.id

    def has(self, perm: str) -> bool:
        return perm in self.perms

    def has_any(self, *perms: str) -> bool:
        return any(p in self.perms for p in perms)

    def require(self, *perms: str) -> None:
        missing = [p for p in perms if p not in self.perms]
        if missing:
            raise Forbidden()

    @property
    def client_account_id(self) -> int | None:
        return self.membership.account_id if self.membership and self.role == "client" else None


class Unauthorized(AppError):
    status_code = 401
    code = "unauthorized"


def get_ctx(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer),
            db: Session = Depends(get_db)) -> Ctx:
    if not creds or creds.scheme.lower() != "bearer":
        raise Unauthorized("Authentication required.")
    try:
        payload = decode_token(creds.credentials, "access")
    except jwt.ExpiredSignatureError:
        raise Unauthorized("Your session has expired. Please sign in again.", code="token_expired")
    except jwt.PyJWTError:
        raise Unauthorized("Invalid authentication token.")

    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise Unauthorized("Account is inactive or no longer exists.")

    org_id = payload.get("org")
    membership = None
    role = "none"
    perms: set[str] = set()
    if org_id is not None:
        membership = (db.query(OrganizationMembership)
                      .filter_by(user_id=user.id, organization_id=org_id).first())
        if not membership or not membership.is_active or not membership.organization.is_active:
            raise Unauthorized("You no longer have access to this organization.")
        role = membership.role.key
        perms = set(ROLES.get(role, {}).get("perms", set()))
    if user.is_platform_admin:
        perms.add("platform.admin")
    return Ctx(user=user, membership=membership, org_id=org_id, role=role, perms=perms,
               ip=request.client.host if request.client else None)


def get_org_ctx(ctx: Ctx = Depends(get_ctx)) -> Ctx:
    if ctx.org_id is None:
        raise Forbidden("Select an organization first.")
    return ctx


def employee_ctx(ctx: Ctx = Depends(get_org_ctx)) -> Ctx:
    if ctx.role == "client":
        raise Forbidden("This area is for employees only.")
    return ctx


def require(*perms: str):
    def dep(ctx: Ctx = Depends(employee_ctx)) -> Ctx:
        ctx.require(*perms)
        return ctx
    return dep


def require_any(*perms: str):
    def dep(ctx: Ctx = Depends(employee_ctx)) -> Ctx:
        if not ctx.has_any(*perms):
            raise Forbidden()
        return ctx
    return dep


def client_ctx(ctx: Ctx = Depends(get_org_ctx)) -> Ctx:
    if ctx.role != "client" or not ctx.client_account_id:
        raise Forbidden("Client portal access only.")
    return ctx


class PageParams:
    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200),
                 search: str | None = Query(None, max_length=120), sort: str | None = Query(None, max_length=40)):
        self.page = page
        self.page_size = page_size
        self.search = search.strip() if search else None
        self.sort = sort
