import csv
import io
import re

from pydantic import ValidationError
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, Conflict, Forbidden
from app.core.permissions import SALES_ASSIGNABLE_ROLES
from app.models import Account, Contact, Lead, Opportunity, Organization
from app.schemas.crm import LeadConvertIn, LeadCreate
from app.services.common import audit, ensure_account, ensure_member, next_code
from app.services.notifications import notify
from app.services.team_service import least_loaded
from app.utils.timeutils import utcnow

LEAD_TRANSITIONS = {
    "new": {"assigned", "attempting_contact", "qualified", "nurturing", "disqualified"},
    "assigned": {"attempting_contact", "qualified", "nurturing", "disqualified"},
    "attempting_contact": {"qualified", "nurturing", "disqualified"},
    "qualified": {"nurturing", "disqualified", "attempting_contact"},
    "nurturing": {"attempting_contact", "qualified", "disqualified"},
    "disqualified": {"nurturing"},
    "converted": set(),
}

MAX_IMPORT_ROWS = 5000


def normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"[^\d+]", "", phone)
    return digits or None


def find_duplicate(db: Session, org_id: int, email: str | None, phone: str | None,
                   exclude_id: int | None = None) -> Lead | None:
    conds = []
    if email:
        conds.append(Lead.email == email.lower())
    if phone:
        conds.append(Lead.phone == normalize_phone(phone))
    if not conds:
        return None
    q = db.query(Lead).filter(Lead.organization_id == org_id, or_(*conds))
    if exclude_id:
        q = q.filter(Lead.id != exclude_id)
    return q.first()


def can_view_lead(ctx, lead: Lead) -> bool:
    if ctx.has("leads.view_all"):
        return True
    return ctx.has("leads.view_own") and lead.assigned_to_id == ctx.user_id


def check_view(ctx, lead: Lead) -> None:
    if not can_view_lead(ctx, lead):
        raise Forbidden("You can only access leads assigned to you.")


def _notify_assignment(db, lead: Lead, by_name: str):
    notify(db, lead.organization_id, lead.assigned_to_id, type="lead_assigned", title="New lead assigned",
           message=f"{lead.code} · {lead.name} was assigned to you by {by_name}.",
           entity_type="lead", entity_id=lead.id, event_key=f"lead_assigned:{lead.id}:{lead.assigned_to_id}:{lead.version}")


def auto_assign(db: Session, lead: Lead) -> int | None:
    uid = least_loaded(db, lead.organization_id, SALES_ASSIGNABLE_ROLES - {"sales_manager"}) \
        or least_loaded(db, lead.organization_id, SALES_ASSIGNABLE_ROLES)
    if uid:
        lead.assigned_to_id = uid
        if lead.status == "new":
            lead.status = "assigned"
    return uid


def create_lead(db: Session, ctx, data: LeadCreate, *, source_override: str | None = None,
                check_duplicates: bool = True) -> Lead:
    email = data.email.lower() if data.email else None
    phone = normalize_phone(data.phone)
    if check_duplicates:
        dup = find_duplicate(db, ctx.org_id, email, phone)
        if dup:
            raise Conflict(f"A lead with this email or phone already exists ({dup.code} · {dup.name}).",
                           code="duplicate_lead", details={"lead_id": dup.id, "code": dup.code})
    assignee = data.assigned_to_id
    if assignee is not None:
        if not ctx.has("leads.assign") and assignee != ctx.user_id:
            raise Forbidden("Only a Sales Manager can assign leads to other employees.")
        ensure_member(db, ctx.org_id, assignee, roles=SALES_ASSIGNABLE_ROLES)
    elif not ctx.has("leads.view_all"):
        assignee = ctx.user_id  # executives own the leads they create
    payload = data.model_dump(exclude={"assigned_to_id"})
    payload.update(email=email, phone=phone)
    if source_override:
        payload["source"] = source_override
    lead = Lead(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "lead", "LD-"),
                created_by_id=ctx.user_id, assigned_to_id=assignee,
                status="assigned" if assignee else "new", **payload)
    db.add(lead)
    db.flush()
    if not assignee:
        org = db.get(Organization, ctx.org_id)
        if org.lead_auto_assign:
            auto_assign(db, lead)
    audit(db, ctx, "lead.created", "lead", lead.id, f"Lead {lead.code} created (source: {lead.source})")
    if lead.assigned_to_id:
        audit(db, ctx, "lead.assigned", "lead", lead.id, f"Assigned to user #{lead.assigned_to_id}")
        if lead.assigned_to_id != ctx.user_id:
            _notify_assignment(db, lead, ctx.user.full_name)
    return lead


def assign_lead(db: Session, ctx, lead: Lead, user_id: int, reason: str | None) -> None:
    if lead.status in ("converted", "disqualified"):
        raise BusinessRuleError("Converted or disqualified leads cannot be reassigned.")
    if lead.assigned_to_id == user_id:
        raise BusinessRuleError("The lead is already assigned to this employee.")
    if lead.assigned_to_id and not reason:
        raise BusinessRuleError("A reason is required when reassigning a lead.")
    ensure_member(db, ctx.org_id, user_id, roles=SALES_ASSIGNABLE_ROLES)
    previous = lead.assigned_to_id
    lead.assigned_to_id = user_id
    if lead.status == "new":
        lead.status = "assigned"
    db.flush()
    action = "lead.reassigned" if previous else "lead.assigned"
    audit(db, ctx, action, "lead", lead.id,
          f"{'Reassigned' if previous else 'Assigned'} to user #{user_id}" + (f". Reason: {reason}" if reason else ""),
          {"assigned_to_id": [previous, user_id]})
    _notify_assignment(db, lead, ctx.user.full_name)


def change_status(db: Session, ctx, lead: Lead, status: str, reason: str | None) -> None:
    if status == "converted":
        raise BusinessRuleError("Use the Convert action to convert a qualified lead.")
    if status == lead.status:
        return
    if status not in LEAD_TRANSITIONS.get(lead.status, set()):
        raise BusinessRuleError(f"A lead cannot move from '{lead.status}' to '{status}'.")
    if status == "disqualified":
        if not reason:
            raise BusinessRuleError("A disqualification reason is required.")
        lead.disqualification_reason = reason
    if status == "assigned" and not lead.assigned_to_id:
        raise BusinessRuleError("Assign the lead to an employee first.")
    old = lead.status
    lead.status = status
    audit(db, ctx, "lead.status_changed", "lead", lead.id, f"Status {old} → {status}" + (f". {reason}" if reason else ""),
          {"status": [old, status]})


def convert_lead(db: Session, ctx, lead: Lead, data: LeadConvertIn) -> Opportunity:
    if lead.status == "converted" or lead.converted_opportunity_id:
        raise Conflict("This lead has already been converted.", code="already_converted")
    if lead.status != "qualified":
        raise BusinessRuleError("Only qualified leads can be converted to opportunities.")
    org = db.get(Organization, ctx.org_id)
    if data.existing_account_id:
        account = ensure_account(db, ctx.org_id, data.existing_account_id)
    else:
        account = Account(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "account", "CL-"),
                          name=data.account_name or lead.company_name or lead.name,
                          account_type="company" if lead.customer_type == "business" else "individual",
                          email=lead.email, phone=lead.phone, status="prospect", source_lead_id=lead.id,
                          account_manager_id=lead.assigned_to_id)
        db.add(account)
        db.flush()
        first, _, last = lead.name.partition(" ")
        db.add(Contact(organization_id=ctx.org_id, account_id=account.id, first_name=first, last_name=last or None,
                       email=lead.email, phone=lead.phone, is_primary=True))
    opp = Opportunity(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "opportunity", "OP-"),
                      name=data.opportunity_name, lead_id=lead.id, account_id=account.id, value=data.value,
                      currency=org.currency, expected_close_date=data.expected_close_date,
                      owner_id=lead.assigned_to_id or ctx.user_id, probability=data.probability,
                      stage="requirement_analysis", notes=lead.requirement)
    db.add(opp)
    db.flush()
    lead.status = "converted"
    lead.converted_at = utcnow()
    lead.converted_account_id = account.id
    lead.converted_opportunity_id = opp.id
    audit(db, ctx, "lead.converted", "lead", lead.id, f"Converted to opportunity {opp.code}")
    audit(db, ctx, "opportunity.created", "opportunity", opp.id, f"Created from lead {lead.code}")
    return opp


def import_csv(db: Session, ctx, raw: bytes) -> dict:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BusinessRuleError("The file must be UTF-8 encoded CSV.")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "name" not in [f.strip().lower() for f in reader.fieldnames]:
        raise BusinessRuleError("CSV must include a header row with at least a 'name' column.")
    created, duplicates, errors = [], [], []
    seen_emails, seen_phones = set(), set()
    for i, row in enumerate(reader, start=2):
        if i - 1 > MAX_IMPORT_ROWS:
            errors.append({"row": i, "message": f"Import limited to {MAX_IMPORT_ROWS} rows."})
            break
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        payload = {k: row.get(k) or None for k in ("name", "company_name", "email", "phone", "customer_type",
                                                   "interested_service", "estimated_budget", "requirement",
                                                   "priority")}
        payload = {k: v for k, v in payload.items() if v is not None}
        try:
            data = LeadCreate(**payload)
        except ValidationError as exc:
            first = exc.errors()[0]
            field = ".".join(str(p) for p in first["loc"])
            errors.append({"row": i, "message": f"{field + ': ' if field else ''}{first['msg'].replace('Value error, ', '')}"})
            continue
        email = data.email.lower() if data.email else None
        phone = normalize_phone(data.phone)
        if (email and email in seen_emails) or (phone and phone in seen_phones) or \
                find_duplicate(db, ctx.org_id, email, phone):
            duplicates.append({"row": i, "name": data.name, "email": email, "phone": phone})
            continue
        lead = create_lead(db, ctx, data, source_override="csv_import", check_duplicates=False)
        seen_emails.add(email) if email else None
        seen_phones.add(phone) if phone else None
        created.append(lead.code)
    audit(db, ctx, "lead.imported", "lead", None,
          f"CSV import: {len(created)} created, {len(duplicates)} duplicates, {len(errors)} errors")
    return {"created": len(created), "created_codes": created[:50], "duplicates": duplicates, "errors": errors}


EXPORT_FIELDS = ["code", "name", "company_name", "email", "phone", "customer_type", "source", "interested_service",
                 "estimated_budget", "priority", "status", "assigned_to", "created_at"]


def leads_to_csv(leads: list[Lead]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(EXPORT_FIELDS)
    for l in leads:
        w.writerow([l.code, l.name, l.company_name or "", l.email or "", l.phone or "", l.customer_type, l.source,
                    l.interested_service or "", l.estimated_budget or "", l.priority, l.status,
                    l.assigned_to.full_name if l.assigned_to else "", l.created_at.isoformat()])
    return buf.getvalue()
