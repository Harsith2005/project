from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require, require_any
from app.core.errors import BusinessRuleError, Forbidden
from app.database.session import get_db
from app.models import Communication, Lead, Task
from app.schemas.common import HistoryEntry, Page
from app.schemas.crm import (CommunicationOut, LeadAssignIn, LeadConvertIn, LeadCreate, LeadOut, LeadStatusIn,
                             LeadUpdate, OpportunityOut, TaskOut)
from app.services import lead_service as svc
from app.services.common import (apply_changes, apply_sort, audit, get_scoped, history, paginate, scoped,
                                 search_filter)

router = APIRouter(prefix="/leads", tags=["Leads"])
VIEW = require_any("leads.view_all", "leads.view_own")
SORTABLE = {"created_at", "name", "status", "priority", "estimated_budget", "code", "updated_at"}


def _query(db: Session, ctx: Ctx, status=None, source=None, priority=None, assigned_to_id=None,
           unassigned=False, search=None):
    q = scoped(db, Lead, ctx.org_id)
    if not ctx.has("leads.view_all"):
        q = q.filter(Lead.assigned_to_id == ctx.user_id)
    if status:
        q = q.filter(Lead.status.in_(status.split(",")))
    if source:
        q = q.filter(Lead.source == source)
    if priority:
        q = q.filter(Lead.priority == priority)
    if assigned_to_id:
        q = q.filter(Lead.assigned_to_id == assigned_to_id)
    if unassigned:
        q = q.filter(Lead.assigned_to_id.is_(None))
    return search_filter(q, search, Lead.name, Lead.company_name, Lead.email, Lead.phone, Lead.code)


def _get(db, ctx, lead_id) -> Lead:
    lead = get_scoped(db, Lead, lead_id, ctx.org_id, "Lead")
    svc.check_view(ctx, lead)
    return lead


@router.get("", response_model=Page[LeadOut])
def list_leads(p: PageParams = Depends(), status: str | None = None, source: str | None = None,
               priority: str | None = None, assigned_to_id: int | None = None, unassigned: bool = False,
               ctx: Ctx = Depends(VIEW), db: Session = Depends(get_db)):
    if unassigned and not ctx.has_any("leads.view_all", "leads.assign"):
        raise Forbidden()
    q = _query(db, ctx, status, source, priority, assigned_to_id, unassigned, p.search)
    return paginate(apply_sort(q, Lead, p.sort, SORTABLE), p.page, p.page_size)


@router.get("/export")
def export_leads(status: str | None = None, source: str | None = None, search: str | None = None,
                 ctx: Ctx = Depends(require("leads.export")), db: Session = Depends(get_db)):
    leads = _query(db, ctx, status, source, search=search).order_by(Lead.created_at.desc()).limit(50000).all()
    audit(db, ctx, "lead.exported", "lead", None, f"Exported {len(leads)} leads")
    db.commit()
    return Response(svc.leads_to_csv(leads), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="leads.csv"'})


@router.get("/import/template")
def import_template(ctx: Ctx = Depends(require("leads.import"))):
    sample = ("name,company_name,email,phone,customer_type,interested_service,estimated_budget,requirement,priority\n"
              "Jane Doe,Acme Ltd,jane@acme.test,+1 555 0100,business,CRM Implementation,15000,Needs a CRM,high\n")
    return Response(sample, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="lead_import_template.csv"'})


@router.post("/import")
async def import_leads(file: UploadFile = File(...), ctx: Ctx = Depends(require("leads.import")),
                       db: Session = Depends(get_db)):
    if not (file.filename or "").lower().endswith(".csv"):
        raise BusinessRuleError("Please upload a .csv file.")
    raw = await file.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise BusinessRuleError("CSV file must be 2 MB or smaller.")
    result = svc.import_csv(db, ctx, raw)
    db.commit()
    return result


@router.post("", response_model=LeadOut, status_code=201)
def create_lead(data: LeadCreate, ctx: Ctx = Depends(require("leads.create")), db: Session = Depends(get_db)):
    lead = svc.create_lead(db, ctx, data)
    db.commit()
    db.refresh(lead)
    return lead


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(lead_id: int, ctx: Ctx = Depends(VIEW), db: Session = Depends(get_db)):
    return _get(db, ctx, lead_id)


@router.patch("/{lead_id}", response_model=LeadOut)
def update_lead(lead_id: int, data: LeadUpdate, ctx: Ctx = Depends(require("leads.update")),
                db: Session = Depends(get_db)):
    lead = _get(db, ctx, lead_id)
    if lead.status == "converted":
        raise BusinessRuleError("Converted leads are read-only. Update the opportunity or client instead.")
    payload = data.model_dump(exclude_unset=True)
    if "email" in payload and payload["email"]:
        payload["email"] = payload["email"].lower()
    if "phone" in payload:
        payload["phone"] = svc.normalize_phone(payload["phone"])
    email = payload.get("email", lead.email)
    phone = payload.get("phone", lead.phone)
    if not email and not phone:
        raise BusinessRuleError("A lead needs at least an email or a phone number.")
    if ("email" in payload or "phone" in payload):
        dup = svc.find_duplicate(db, ctx.org_id, payload.get("email"), payload.get("phone"), exclude_id=lead.id)
        if dup:
            raise BusinessRuleError(f"Another lead already uses this email/phone ({dup.code}).")
    changes = apply_changes(lead, payload)
    if changes:
        audit(db, ctx, "lead.updated", "lead", lead.id, "Lead details updated", changes)
    db.commit()
    db.refresh(lead)
    return lead


@router.delete("/{lead_id}", status_code=204)
def delete_lead(lead_id: int, ctx: Ctx = Depends(require("leads.delete")), db: Session = Depends(get_db)):
    lead = _get(db, ctx, lead_id)
    if lead.status == "converted":
        raise BusinessRuleError("Converted leads cannot be deleted; they are part of the sales history.")
    audit(db, ctx, "lead.deleted", "lead", lead.id, f"Lead {lead.code} ({lead.name}) deleted")
    db.delete(lead)
    db.commit()


@router.post("/{lead_id}/status", response_model=LeadOut)
def set_status(lead_id: int, data: LeadStatusIn, ctx: Ctx = Depends(require("leads.update")),
               db: Session = Depends(get_db)):
    lead = _get(db, ctx, lead_id)
    svc.change_status(db, ctx, lead, data.status, data.reason)
    db.commit()
    db.refresh(lead)
    return lead


@router.post("/{lead_id}/assign", response_model=LeadOut)
def assign(lead_id: int, data: LeadAssignIn, ctx: Ctx = Depends(require("leads.assign")),
           db: Session = Depends(get_db)):
    lead = get_scoped(db, Lead, lead_id, ctx.org_id, "Lead")
    svc.assign_lead(db, ctx, lead, data.user_id, data.reason)
    db.commit()
    db.refresh(lead)
    return lead


@router.post("/{lead_id}/auto-assign", response_model=LeadOut)
def auto_assign(lead_id: int, ctx: Ctx = Depends(require("leads.assign")), db: Session = Depends(get_db)):
    lead = get_scoped(db, Lead, lead_id, ctx.org_id, "Lead")
    if lead.assigned_to_id:
        raise BusinessRuleError("Lead is already assigned. Use reassignment with a reason instead.")
    uid = svc.least_loaded(db, ctx.org_id, {"sales_executive"}) or svc.least_loaded(db, ctx.org_id,
                                                                                     {"sales_manager"})
    if not uid:
        raise BusinessRuleError("No active sales employee is available for assignment.")
    svc.assign_lead(db, ctx, lead, uid, "Automatic workload-based assignment")
    db.commit()
    db.refresh(lead)
    return lead


@router.post("/{lead_id}/convert", response_model=OpportunityOut, status_code=201)
def convert(lead_id: int, data: LeadConvertIn, ctx: Ctx = Depends(require("leads.update", "opps.manage")),
            db: Session = Depends(get_db)):
    lead = _get(db, ctx, lead_id)
    opp = svc.convert_lead(db, ctx, lead, data)
    db.commit()
    db.refresh(opp)
    return opp


@router.get("/{lead_id}/history", response_model=list[HistoryEntry])
def lead_history(lead_id: int, ctx: Ctx = Depends(VIEW), db: Session = Depends(get_db)):
    _get(db, ctx, lead_id)
    return history(db, ctx.org_id, "lead", lead_id)


@router.get("/{lead_id}/related")
def related(lead_id: int, ctx: Ctx = Depends(VIEW), db: Session = Depends(get_db),
            include_internal: bool = Query(True)):
    _get(db, ctx, lead_id)
    comms = scoped(db, Communication, ctx.org_id).filter(Communication.lead_id == lead_id)
    if not (include_internal and ctx.has("comms.internal")):
        comms = comms.filter(Communication.is_internal.is_(False))
    tasks = scoped(db, Task, ctx.org_id).filter(Task.lead_id == lead_id).order_by(Task.due_date.desc()).all()
    return {
        "communications": [CommunicationOut.model_validate(c).model_dump(mode="json")
                           for c in comms.order_by(Communication.occurred_at.desc()).all()],
        "tasks": [TaskOut.model_validate(t).model_dump(mode="json") for t in tasks],
    }
