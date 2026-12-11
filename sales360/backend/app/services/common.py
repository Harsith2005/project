import json
import math
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import or_
from sqlalchemy.orm import Query, Session

from app.core.errors import BusinessRuleError, NotFound
from app.core.permissions import ROLES
from app.models import Account, AuditLog, OrganizationMembership, Sequence, User
from app.utils.timeutils import utcnow


def next_code(db: Session, org_id: int, name: str, prefix: str, width: int = 5) -> str:
    seq = (db.query(Sequence).filter_by(organization_id=org_id, name=name).with_for_update().first())
    if not seq:
        seq = Sequence(organization_id=org_id, name=name, next_value=1)
        db.add(seq)
        db.flush()
    value = seq.next_value
    seq.next_value = value + 1
    db.flush()
    return f"{prefix}{str(value).zfill(width)}"


def get_scoped(db: Session, model, obj_id: int, org_id: int, what: str | None = None):
    obj = db.query(model).filter(model.id == obj_id, model.organization_id == org_id).first()
    if not obj:
        raise NotFound(what or model.__name__)
    return obj


def scoped(db: Session, model, org_id: int) -> Query:
    return db.query(model).filter(model.organization_id == org_id)


def ensure_member(db: Session, org_id: int, user_id: int | None, *, require_active: bool = True,
                  roles: set[str] | None = None, label: str = "Assignee") -> OrganizationMembership | None:
    """Validates that a referenced user belongs to the org (tenant isolation) and may receive work."""
    if user_id is None:
        return None
    m = db.query(OrganizationMembership).filter_by(organization_id=org_id, user_id=user_id).first()
    if not m:
        raise BusinessRuleError(f"{label} is not a member of this organization.")
    if require_active and (not m.is_active or not m.user.is_active):
        raise BusinessRuleError(f"{label} is inactive and cannot receive new assignments.")
    if m.role.key == "client":
        raise BusinessRuleError(f"{label} must be an employee.")
    if roles and m.role.key not in roles:
        labels = ", ".join(ROLES[r]["label"] for r in roles if r in ROLES)
        raise BusinessRuleError(f"{label} must have one of these roles: {labels}.")
    return m


def ensure_account(db: Session, org_id: int, account_id: int | None) -> Account | None:
    if account_id is None:
        return None
    return get_scoped(db, Account, account_id, org_id, "Client account")


def _jsonable(v):
    if isinstance(v, (datetime, date, time)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    return v


def apply_changes(obj, data: dict) -> dict:
    """Sets attributes and returns {field: [old, new]} for changed values only."""
    changes = {}
    columns = obj.__table__.c
    for key, new in data.items():
        if new is None and key in columns and not columns[key].nullable:
            continue  # "empty" input for a required column means "leave unchanged"
        old = getattr(obj, key)
        if isinstance(old, Decimal) and new is not None:
            new = Decimal(str(new))
        if old != new:
            changes[key] = [_jsonable(old), _jsonable(new)]
            setattr(obj, key, new)
    return changes


def audit(db: Session, ctx, action: str, entity_type: str, entity_id: int | None, summary: str,
          changes: dict | None = None, org_id: int | None = None) -> None:
    db.add(AuditLog(
        organization_id=org_id if org_id is not None else (ctx.org_id if ctx else None),
        user_id=ctx.user_id if ctx else None,
        action=action, entity_type=entity_type, entity_id=entity_id, summary=summary,
        changes=json.dumps(changes, default=str) if changes else None,
        ip_address=getattr(ctx, "ip", None), created_at=utcnow(),
    ))


def history(db: Session, org_id: int, entity_type: str, entity_id: int) -> list[dict]:
    rows = (db.query(AuditLog).filter_by(organization_id=org_id, entity_type=entity_type, entity_id=entity_id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(200).all())
    return [{
        "id": r.id, "action": r.action, "summary": r.summary, "created_at": r.created_at,
        "user": r.user.full_name if r.user else "System",
        "changes": json.loads(r.changes) if r.changes else None,
    } for r in rows]


def search_filter(query: Query, term: str | None, *columns) -> Query:
    if not term:
        return query
    like = f"%{term}%"
    return query.filter(or_(*[c.ilike(like) for c in columns]))


def apply_sort(query: Query, model, sort: str | None, allowed: set[str], default: str = "-created_at") -> Query:
    key = sort or default
    desc = key.startswith("-")
    field = key.lstrip("-")
    if field not in allowed:
        field, desc = default.lstrip("-"), default.startswith("-")
    col = getattr(model, field)
    return query.order_by(col.desc() if desc else col.asc(), model.id.desc())


def paginate(query: Query, page: int, page_size: int, serializer=None) -> dict:
    total = query.order_by(None).count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    if serializer:
        items = [serializer(i) for i in items]
    return {"items": items, "total": total, "page": page, "page_size": page_size,
            "pages": max(1, math.ceil(total / page_size)) if page_size else 1}


def user_brief(u: User | None) -> dict | None:
    return {"id": u.id, "full_name": u.full_name, "email": u.email} if u else None
