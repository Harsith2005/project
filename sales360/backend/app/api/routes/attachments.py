from typing import Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import Ctx, employee_ctx
from app.core.errors import Forbidden, NotFound
from app.database.session import get_db
from app.models import Account, Attachment, SupportTicket
from app.services.common import audit, get_scoped, scoped
from app.services.files import file_path, save_upload

router = APIRouter(prefix="/attachments", tags=["Attachments"])
PERMS = {"ticket": ("tickets.view", "tickets.manage", SupportTicket), "account": ("clients.view", "clients.manage", Account)}


def att_out(a: Attachment) -> dict:
    return {"id": a.id, "filename": a.filename, "content_type": a.content_type, "size_bytes": a.size_bytes,
            "is_internal": a.is_internal, "entity_type": a.entity_type, "entity_id": a.entity_id,
            "created_at": a.created_at}


@router.get("")
def list_attachments(entity_type: Literal["ticket", "account"], entity_id: int, ctx: Ctx = Depends(employee_ctx),
                     db: Session = Depends(get_db)):
    view, _, model = PERMS[entity_type]
    ctx.require(view)
    get_scoped(db, model, entity_id, ctx.org_id)
    rows = scoped(db, Attachment, ctx.org_id).filter_by(entity_type=entity_type, entity_id=entity_id)
    return [att_out(a) for a in rows.order_by(Attachment.created_at.desc())]


@router.post("", status_code=201)
async def upload(entity_type: Literal["ticket", "account"] = Form(...), entity_id: int = Form(...),
                 is_internal: bool = Form(False), file: UploadFile = File(...), ctx: Ctx = Depends(employee_ctx),
                 db: Session = Depends(get_db)):
    _, manage, model = PERMS[entity_type]
    ctx.require(manage)
    get_scoped(db, model, entity_id, ctx.org_id)
    meta = await save_upload(ctx.org_id, file)
    a = Attachment(organization_id=ctx.org_id, entity_type=entity_type, entity_id=entity_id, is_internal=is_internal,
                   uploaded_by_id=ctx.user_id, **meta)
    db.add(a)
    db.flush()
    audit(db, ctx, "attachment.uploaded", entity_type, entity_id, f"Uploaded {a.filename}")
    db.commit()
    return att_out(a)


@router.get("/{aid}/download")
def download(aid: int, ctx: Ctx = Depends(employee_ctx), db: Session = Depends(get_db)):
    a = get_scoped(db, Attachment, aid, ctx.org_id, "Attachment")
    view = PERMS.get(a.entity_type, ("org.manage",))[0]
    if not ctx.has(view):
        raise Forbidden()
    path = file_path(ctx.org_id, a.stored_name)
    if not path.exists():
        raise NotFound("File")
    return FileResponse(path, media_type=a.content_type, filename=a.filename)
