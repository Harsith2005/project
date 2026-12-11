from sqlalchemy.orm import Session

from app.models import Notification, OrganizationMembership, Role
from app.utils.timeutils import utcnow


def notify(db: Session, org_id: int, user_id: int | None, *, type: str, title: str, message: str,
           event_key: str, entity_type: str | None = None, entity_id: int | None = None) -> bool:
    """Creates a notification unless one already exists for (recipient, business event).
    Returns True when a new notification was created."""
    if not user_id:
        return False
    for obj in db.new:  # pending in this transaction
        if isinstance(obj, Notification) and obj.user_id == user_id and obj.event_key == event_key:
            return False
    if db.query(Notification.id).filter_by(user_id=user_id, event_key=event_key).first():
        return False
    db.add(Notification(organization_id=org_id, user_id=user_id, type=type, title=title, message=message,
                        entity_type=entity_type, entity_id=entity_id, event_key=event_key, created_at=utcnow()))
    return True


def member_ids_with_roles(db: Session, org_id: int, role_keys: set[str]) -> list[int]:
    rows = (db.query(OrganizationMembership.user_id)
            .join(Role, Role.id == OrganizationMembership.role_id)
            .filter(OrganizationMembership.organization_id == org_id,
                    OrganizationMembership.is_active.is_(True),
                    Role.key.in_(role_keys)).all())
    return [r[0] for r in rows]


def notify_roles(db: Session, org_id: int, role_keys: set[str], **kwargs) -> int:
    count = 0
    for uid in member_ids_with_roles(db, org_id, role_keys):
        count += notify(db, org_id, uid, **kwargs)
    return count
