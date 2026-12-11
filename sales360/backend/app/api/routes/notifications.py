from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import Ctx, get_org_ctx
from app.database.session import get_db
from app.models import Notification
from app.services.common import get_scoped, paginate
from app.utils.timeutils import utcnow

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def out(n: Notification) -> dict:
    return {"id": n.id, "type": n.type, "title": n.title, "message": n.message, "entity_type": n.entity_type,
            "entity_id": n.entity_id, "is_read": n.is_read, "created_at": n.created_at, "read_at": n.read_at}


def _mine(db, ctx):
    return db.query(Notification).filter_by(organization_id=ctx.org_id, user_id=ctx.user_id)


@router.get("")
def list_notifications(unread_only: bool = False, page: int = 1, page_size: int = 20,
                       ctx: Ctx = Depends(get_org_ctx), db: Session = Depends(get_db)):
    q = _mine(db, ctx)
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    result = paginate(q.order_by(Notification.created_at.desc(), Notification.id.desc()), max(page, 1),
                      min(max(page_size, 1), 100), out)
    result["unread"] = _mine(db, ctx).filter(Notification.is_read.is_(False)).count()
    return result


@router.get("/unread-count")
def unread_count(ctx: Ctx = Depends(get_org_ctx), db: Session = Depends(get_db)):
    return {"unread": _mine(db, ctx).filter(Notification.is_read.is_(False)).count()}


@router.post("/{nid}/read")
def mark_read(nid: int, read: bool = True, ctx: Ctx = Depends(get_org_ctx), db: Session = Depends(get_db)):
    n = get_scoped(db, Notification, nid, ctx.org_id, "Notification")
    if n.user_id != ctx.user_id:
        from app.core.errors import NotFound
        raise NotFound("Notification")
    n.is_read = read
    n.read_at = utcnow() if read else None
    db.commit()
    return out(n)


@router.post("/read-all")
def read_all(ctx: Ctx = Depends(get_org_ctx), db: Session = Depends(get_db)):
    n = _mine(db, ctx).filter(Notification.is_read.is_(False)).update(
        {Notification.is_read: True, Notification.read_at: utcnow()}, synchronize_session=False)
    db.commit()
    return {"updated": n}
