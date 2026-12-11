import hashlib
import hmac
import json
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Header, Request
from pydantic import Field
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.core.config import settings
from app.core.errors import AppError, BusinessRuleError
from app.database.session import get_db
from app.models import Invoice, Payment, Refund
from app.schemas.common import Clean, MoneyIn, ReasonIn
from app.services import finance_service as svc
from app.services.common import apply_sort, get_scoped, history, paginate, scoped, search_filter
from app.services.scheduling import org_today

router = APIRouter(prefix="/payments", tags=["Payments & refunds"])
Method = Literal["bank_transfer", "cash", "card", "online", "other"]


class PaymentIn(Clean):
    invoice_id: int
    amount: MoneyIn
    method: Method
    payment_date: date | None = None
    transaction_reference: str | None = Field(None, max_length=120)
    notes: str | None = Field(None, max_length=2000)
    idempotency_key: str | None = Field(None, max_length=80)


class RefundIn(Clean):
    amount: MoneyIn
    reason: str = Field(min_length=3, max_length=2000)


class DecisionIn(Clean):
    approve: bool
    note: str | None = Field(None, max_length=2000)


def payment_out(p: Payment) -> dict:
    return {
        "id": p.id, "code": p.code, "invoice_id": p.invoice_id, "invoice_number": p.invoice.invoice_number,
        "account": {"id": p.account.id, "name": p.account.name, "code": p.account.code},
        "payment_date": p.payment_date, "amount": f"{p.amount:.2f}", "refunded_amount": f"{p.refunded_amount:.2f}",
        "currency": p.invoice.currency, "method": p.method, "transaction_reference": p.transaction_reference,
        "status": p.status, "provider": p.provider, "failure_reason": p.failure_reason, "notes": p.notes,
        "confirmed_at": p.confirmed_at, "created_at": p.created_at,
    }


def refund_out(r: Refund) -> dict:
    return {"id": r.id, "code": r.code, "payment_id": r.payment_id, "payment_code": r.payment.code,
            "amount": f"{r.amount:.2f}", "reason": r.reason, "status": r.status, "requested_by_id": r.requested_by_id,
            "decided_at": r.decided_at, "decision_note": r.decision_note, "created_at": r.created_at}


@router.get("")
def list_payments(p: PageParams = Depends(), status: str | None = None, method: str | None = None,
                  account_id: int | None = None, invoice_id: int | None = None,
                  date_from: date | None = None, date_to: date | None = None,
                  ctx: Ctx = Depends(require("payments.view")), db: Session = Depends(get_db)):
    q = scoped(db, Payment, ctx.org_id)
    if status:
        q = q.filter(Payment.status.in_(status.split(",")))
    for col, val in ((Payment.method, method), (Payment.account_id, account_id), (Payment.invoice_id, invoice_id)):
        if val:
            q = q.filter(col == val)
    if date_from:
        q = q.filter(Payment.payment_date >= date_from)
    if date_to:
        q = q.filter(Payment.payment_date <= date_to)
    q = search_filter(q, p.search, Payment.code, Payment.transaction_reference)
    page = paginate(apply_sort(q, Payment, p.sort, {"created_at", "payment_date", "amount", "status"}),
                    p.page, p.page_size)
    page["items"] = [payment_out(x) for x in page["items"]]
    return page


@router.get("/refunds")
def list_refunds(status: str | None = None, ctx: Ctx = Depends(require("payments.view")),
                 db: Session = Depends(get_db)):
    q = scoped(db, Refund, ctx.org_id)
    if status:
        q = q.filter(Refund.status == status)
    return [refund_out(r) for r in q.order_by(Refund.created_at.desc()).limit(200)]


@router.post("", status_code=201)
def record(data: PaymentIn, ctx: Ctx = Depends(require("payments.manage")), db: Session = Depends(get_db)):
    inv = get_scoped(db, Invoice, data.invoice_id, ctx.org_id, "Invoice")
    p = svc.record_payment(db, ctx, inv, amount=data.amount, method=data.method,
                           payment_date=data.payment_date or org_today(db, ctx.org_id),
                           reference=data.transaction_reference, notes=data.notes,
                           idempotency_key=data.idempotency_key)
    db.commit()
    db.refresh(p)
    return payment_out(p)


@router.get("/{pid}")
def get_payment(pid: int, ctx: Ctx = Depends(require("payments.view")), db: Session = Depends(get_db)):
    p = get_scoped(db, Payment, pid, ctx.org_id, "Payment")
    return {**payment_out(p), "refunds": [refund_out(r) for r in scoped(db, Refund, ctx.org_id).filter(
        Refund.payment_id == pid)], "history": history(db, ctx.org_id, "payment", pid)}


@router.post("/{pid}/confirm")
def confirm(pid: int, ctx: Ctx = Depends(require("payments.manage")), db: Session = Depends(get_db)):
    p = get_scoped(db, Payment, pid, ctx.org_id, "Payment")
    svc.confirm_payment(db, ctx, p)
    db.commit()
    return payment_out(p)


@router.post("/{pid}/fail")
def fail(pid: int, data: ReasonIn, ctx: Ctx = Depends(require("payments.manage")), db: Session = Depends(get_db)):
    p = get_scoped(db, Payment, pid, ctx.org_id, "Payment")
    svc.fail_payment(db, ctx, p, data.reason)
    db.commit()
    return payment_out(p)


@router.post("/{pid}/refunds", status_code=201)
def refund(pid: int, data: RefundIn, ctx: Ctx = Depends(require("payments.manage")), db: Session = Depends(get_db)):
    p = get_scoped(db, Payment, pid, ctx.org_id, "Payment")
    r = svc.request_refund(db, ctx, p, data.amount, data.reason)
    db.commit()
    return refund_out(r)


@router.post("/refunds/{rid}/decision")
def refund_decision(rid: int, data: DecisionIn, ctx: Ctx = Depends(require("refunds.approve")),
                    db: Session = Depends(get_db)):
    r = get_scoped(db, Refund, rid, ctx.org_id, "Refund")
    svc.decide_refund(db, ctx, r, data.approve, data.note)
    db.commit()
    return refund_out(r)


# ---------------------------------------------------------------- provider webhook (integration interface)
@router.post("/webhook/{provider}", include_in_schema=True)
async def provider_webhook(provider: str, request: Request, x_signature: str | None = Header(None),
                           db: Session = Depends(get_db)):
    """Generic payment-provider callback.

    Only active when PAYMENT_PROVIDER matches and PAYMENT_WEBHOOK_SECRET is set. The body must be
    signed with HMAC-SHA256(secret, raw_body) in the `X-Signature` header. Expected JSON:
    {"event_id": "...", "type": "payment.succeeded"|"payment.failed", "organization_id": 1,
     "payment_code": "PAY-00012"}  -- references a pending payment created in HARG03.
    Duplicate callbacks (same event_id) are acknowledged without re-processing.
    """
    if settings.PAYMENT_PROVIDER in ("", "none") or provider != settings.PAYMENT_PROVIDER \
            or not settings.PAYMENT_WEBHOOK_SECRET:
        raise AppError("No online payment provider is configured.", 501, "provider_not_configured")
    raw = await request.body()
    expected = hmac.new(settings.PAYMENT_WEBHOOK_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    if not x_signature or not hmac.compare_digest(expected, x_signature):
        raise AppError("Invalid signature.", 401, "invalid_signature")
    try:
        event = json.loads(raw)
        event_id, etype = str(event["event_id"]), event["type"]
        org_id, code = int(event["organization_id"]), str(event["payment_code"])
    except (ValueError, KeyError, TypeError):
        raise BusinessRuleError("Malformed webhook payload.")
    if db.query(Payment.id).filter_by(provider=provider, provider_event_id=event_id).first():
        return {"received": True, "duplicate": True}
    p = db.query(Payment).filter_by(organization_id=org_id, code=code).first()
    if not p:
        raise BusinessRuleError("Unknown payment reference.")
    if p.status != "pending":
        return {"received": True, "ignored": f"payment already {p.status}"}
    p.provider, p.provider_event_id = provider, event_id
    if etype == "payment.succeeded":
        svc.confirm_payment(db, None, p, provider_confirmed=True)
    elif etype == "payment.failed":
        p.status, p.failure_reason = "failed", str(event.get("reason", "Declined by provider"))
    db.commit()
    return {"received": True}
