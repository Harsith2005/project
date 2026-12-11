from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import Ctx, employee_ctx
from app.database.session import get_db
from app.models import Account, Contact, Invoice, Lead, Opportunity, SupportTicket

router = APIRouter(tags=["Search"])


@router.get("/search")
def global_search(q: str = Query(min_length=2, max_length=80), ctx: Ctx = Depends(employee_ctx),
                  db: Session = Depends(get_db)):
    like = f"%{q.strip()}%"
    org = ctx.org_id
    out = []
    if ctx.has_any("leads.view_all", "leads.view_own"):
        lq = db.query(Lead).filter(Lead.organization_id == org, or_(Lead.name.ilike(like), Lead.email.ilike(like),
                                                                     Lead.company_name.ilike(like), Lead.code.ilike(like)))
        if not ctx.has("leads.view_all"):
            lq = lq.filter(Lead.assigned_to_id == ctx.user_id)
        out += [{"type": "lead", "id": x.id, "title": x.name, "subtitle": f"{x.code} · {x.status}",
                 "url": f"/leads/{x.id}"} for x in lq.limit(5)]
    if ctx.has("clients.view"):
        out += [{"type": "client", "id": x.id, "title": x.name, "subtitle": f"{x.code} · {x.status}",
                 "url": f"/companies/{x.id}"} for x in db.query(Account).filter(
                    Account.organization_id == org, or_(Account.name.ilike(like), Account.code.ilike(like),
                                                        Account.email.ilike(like))).limit(5)]
        out += [{"type": "contact", "id": x.id, "title": f"{x.first_name} {x.last_name or ''}".strip(),
                 "subtitle": x.email or x.phone or "", "url": f"/companies/{x.account_id}" if x.account_id else "/contacts"}
                for x in db.query(Contact).filter(Contact.organization_id == org, or_(
                    Contact.first_name.ilike(like), Contact.last_name.ilike(like), Contact.email.ilike(like))).limit(5)]
    if ctx.has("opps.view"):
        oq = db.query(Opportunity).filter(Opportunity.organization_id == org,
                                          or_(Opportunity.name.ilike(like), Opportunity.code.ilike(like)))
        if ctx.role == "sales_executive":
            oq = oq.filter(Opportunity.owner_id == ctx.user_id)
        out += [{"type": "opportunity", "id": x.id, "title": x.name, "subtitle": f"{x.code} · {x.stage}",
                 "url": f"/opportunities/{x.id}"} for x in oq.limit(5)]
    if ctx.has("tickets.view"):
        out += [{"type": "ticket", "id": x.id, "title": x.subject, "subtitle": f"{x.code} · {x.status}",
                 "url": f"/support/{x.id}"} for x in db.query(SupportTicket).filter(
                    SupportTicket.organization_id == org,
                    or_(SupportTicket.subject.ilike(like), SupportTicket.code.ilike(like))).limit(5)]
    if ctx.has("invoices.view"):
        out += [{"type": "invoice", "id": x.id, "title": x.invoice_number or x.code,
                 "subtitle": f"{x.billing_name} · {x.status}", "url": f"/invoices/{x.id}"}
                for x in db.query(Invoice).filter(Invoice.organization_id == org, or_(
                    Invoice.invoice_number.ilike(like), Invoice.code.ilike(like),
                    Invoice.billing_name.ilike(like))).limit(5)]
    return out
