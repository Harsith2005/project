from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import Field, model_validator
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.core.errors import BusinessRuleError, Conflict
from app.database.session import get_db
from app.models import Contract, CreditNote, Invoice, Organization, Payment
from app.schemas.common import Clean, MoneyIn, ReasonIn
from app.services import finance_service as svc
from app.services.common import (apply_sort, audit, ensure_account, get_scoped, history, next_code, paginate, scoped,
                                 search_filter)
from app.services.pdf import render_invoice_pdf
from app.services.scheduling import org_today

router = APIRouter(prefix="/invoices", tags=["Invoices"])


class ItemIn(Clean):
    description: str = Field(min_length=1, max_length=255)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    unit_price: MoneyIn
    discount: MoneyIn = Decimal("0")
    tax_rate: Decimal = Field(Decimal("0"), ge=0, le=100, max_digits=5, decimal_places=2)


class InvoiceIn(Clean):
    account_id: int
    contract_id: int | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    currency: str | None = Field(None, min_length=3, max_length=3)
    notes: str | None = Field(None, max_length=2000)
    items: list[ItemIn] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _dates(self):
        if self.invoice_date and self.due_date and self.due_date < self.invoice_date:
            raise ValueError("Due date cannot be before the invoice date.")
        return self


class CreditIn(Clean):
    amount: MoneyIn
    reason: str = Field(min_length=3, max_length=2000)


def invoice_out(i: Invoice, items: bool = True) -> dict:
    out = {
        "id": i.id, "code": i.code, "invoice_number": i.invoice_number, "status": i.status,
        "account": {"id": i.account.id, "name": i.account.name, "code": i.account.code},
        "contract_id": i.contract_id, "billing_name": i.billing_name, "billing_address": i.billing_address,
        "invoice_date": i.invoice_date, "due_date": i.due_date, "currency": i.currency,
        "subtotal": f"{i.subtotal:.2f}", "discount_total": f"{i.discount_total:.2f}",
        "tax_total": f"{i.tax_total:.2f}", "total": f"{i.total:.2f}", "amount_paid": f"{i.amount_paid:.2f}",
        "amount_credited": f"{i.amount_credited:.2f}", "outstanding": f"{i.outstanding:.2f}", "notes": i.notes,
        "approved_at": i.approved_at, "issued_at": i.issued_at, "cancelled_at": i.cancelled_at,
        "cancel_reason": i.cancel_reason, "reminder_count": i.reminder_count, "last_reminder_at": i.last_reminder_at,
        "created_by_id": i.created_by_id, "created_at": i.created_at,
    }
    if items:
        out["items"] = [{"id": it.id, "description": it.description, "quantity": f"{it.quantity}",
                         "unit_price": f"{it.unit_price:.2f}", "discount": f"{it.discount:.2f}",
                         "tax_rate": f"{it.tax_rate}", "gross_amount": f"{it.gross_amount:.2f}",
                         "taxable_amount": f"{it.taxable_amount:.2f}", "tax_amount": f"{it.tax_amount:.2f}",
                         "line_total": f"{it.line_total:.2f}"} for it in i.items]
    return out


def _billing(account) -> str:
    return "\n".join(filter(None, [account.billing_address, ", ".join(filter(None, [
        account.billing_city, account.billing_state, account.billing_postal_code])), account.billing_country]))


def _get(db, ctx, iid) -> Invoice:
    return get_scoped(db, Invoice, iid, ctx.org_id, "Invoice")


@router.get("")
def list_invoices(p: PageParams = Depends(), status: str | None = None, account_id: int | None = None,
                  date_from: date | None = None, date_to: date | None = None,
                  ctx: Ctx = Depends(require("invoices.view")), db: Session = Depends(get_db)):
    q = scoped(db, Invoice, ctx.org_id)
    if status == "unpaid":
        q = q.filter(Invoice.status.in_(svc.PAYABLE))
    elif status:
        q = q.filter(Invoice.status.in_(status.split(",")))
    if account_id:
        q = q.filter(Invoice.account_id == account_id)
    if date_from:
        q = q.filter(Invoice.invoice_date >= date_from)
    if date_to:
        q = q.filter(Invoice.invoice_date <= date_to)
    q = search_filter(q, p.search, Invoice.invoice_number, Invoice.code, Invoice.billing_name)
    page = paginate(apply_sort(q, Invoice, p.sort, {"created_at", "invoice_date", "due_date", "total", "outstanding",
                                                    "status"}), p.page, p.page_size)
    page["items"] = [invoice_out(i, items=False) for i in page["items"]]
    return page


@router.post("", status_code=201)
def create_invoice(data: InvoiceIn, ctx: Ctx = Depends(require("invoices.manage")), db: Session = Depends(get_db)):
    org = db.get(Organization, ctx.org_id)
    acc = ensure_account(db, ctx.org_id, data.account_id)
    if data.contract_id:
        c = get_scoped(db, Contract, data.contract_id, ctx.org_id, "Contract")
        if c.account_id != acc.id:
            raise BusinessRuleError("The contract does not belong to this client.")
    inv_date = data.invoice_date or org_today(db, ctx.org_id)
    items, totals = svc.build_items(ctx.org_id, data.items)
    inv = Invoice(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "invoice_draft", "IV-"),
                  account_id=acc.id, contract_id=data.contract_id, billing_name=acc.name,
                  billing_address=_billing(acc), invoice_date=inv_date,
                  due_date=data.due_date or svc.default_due(org, inv_date),
                  currency=(data.currency or org.currency).upper(), status="draft", notes=data.notes,
                  created_by_id=ctx.user_id, items=items)
    svc.apply_totals(inv, totals)
    db.add(inv)
    db.flush()
    audit(db, ctx, "invoice.created", "invoice", inv.id, f"Draft invoice {inv.code} created ({inv.total})")
    db.commit()
    db.refresh(inv)
    return invoice_out(inv)


@router.get("/{iid}")
def get_invoice(iid: int, ctx: Ctx = Depends(require("invoices.view")), db: Session = Depends(get_db)):
    inv = _get(db, ctx, iid)
    out = invoice_out(inv)
    from app.api.routes.payments import payment_out
    out["payments"] = [payment_out(p) for p in scoped(db, Payment, ctx.org_id).filter(Payment.invoice_id == iid)
                       .order_by(Payment.created_at.desc())]
    out["credit_notes"] = [{"id": c.id, "code": c.code, "amount": f"{c.amount:.2f}", "reason": c.reason,
                            "created_at": c.created_at}
                           for c in scoped(db, CreditNote, ctx.org_id).filter(CreditNote.invoice_id == iid)]
    out["history"] = history(db, ctx.org_id, "invoice", iid)
    return out


@router.put("/{iid}")
def update_draft(iid: int, data: InvoiceIn, ctx: Ctx = Depends(require("invoices.manage")),
                 db: Session = Depends(get_db)):
    inv = _get(db, ctx, iid)
    if inv.status != "draft":
        raise Conflict("Issued invoices cannot be edited. Use a credit note or cancel the invoice.",
                       code="invoice_locked")
    acc = ensure_account(db, ctx.org_id, data.account_id)
    items, totals = svc.build_items(ctx.org_id, data.items)
    inv.items.clear()
    db.flush()
    inv.items = items
    inv.account_id, inv.billing_name, inv.billing_address = acc.id, acc.name, _billing(acc)
    inv.contract_id = data.contract_id
    if data.invoice_date:
        inv.invoice_date = data.invoice_date
    if data.due_date:
        inv.due_date = data.due_date
    inv.notes = data.notes
    svc.apply_totals(inv, totals)
    audit(db, ctx, "invoice.updated", "invoice", inv.id, f"Draft updated (total {inv.total})")
    db.commit()
    db.refresh(inv)
    return invoice_out(inv)


@router.delete("/{iid}", status_code=204)
def delete_draft(iid: int, ctx: Ctx = Depends(require("invoices.manage")), db: Session = Depends(get_db)):
    inv = _get(db, ctx, iid)
    if inv.status != "draft":
        raise Conflict("Issued invoices cannot be deleted. Cancel it or issue a credit note.", code="invoice_locked")
    audit(db, ctx, "invoice.deleted", "invoice", inv.id, f"Draft {inv.code} deleted")
    db.delete(inv)
    db.commit()


@router.post("/{iid}/approve")
def approve(iid: int, ctx: Ctx = Depends(require("invoices.approve")), db: Session = Depends(get_db)):
    inv = _get(db, ctx, iid)
    svc.approve_and_issue(db, ctx, inv)
    db.commit()
    return invoice_out(inv)


@router.post("/{iid}/cancel")
def cancel(iid: int, data: ReasonIn, ctx: Ctx = Depends(require("invoices.manage")), db: Session = Depends(get_db)):
    inv = _get(db, ctx, iid)
    svc.cancel_invoice(db, ctx, inv, data.reason)
    db.commit()
    return invoice_out(inv)


@router.post("/{iid}/credit-notes")
def add_credit_note(iid: int, data: CreditIn, ctx: Ctx = Depends(require("invoices.manage")),
                    db: Session = Depends(get_db)):
    inv = _get(db, ctx, iid)
    svc.credit_note(db, ctx, inv, data.amount, data.reason)
    db.commit()
    return invoice_out(inv)


@router.get("/{iid}/pdf")
def pdf(iid: int, ctx: Ctx = Depends(require("invoices.view")), db: Session = Depends(get_db)):
    inv = _get(db, ctx, iid)
    name = inv.invoice_number or inv.code
    return Response(render_invoice_pdf(db.get(Organization, ctx.org_id), inv), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
