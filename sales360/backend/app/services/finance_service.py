from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, Conflict, Forbidden
from app.models import (Communication, CreditNote, Invoice, InvoiceItem, Organization, Payment, Refund)
from app.services.common import audit, next_code
from app.services.messaging import get_email_provider
from app.services.notifications import notify, notify_roles
from app.services.scheduling import org_today
from app.utils.calculations import ZERO, CalculationError, calculate_line, calculate_totals, invoice_status, money
from app.utils.timeutils import utcnow

PAYABLE = ("issued", "partially_paid", "overdue")


# ------------------------------------------------------------------ invoices
def build_items(org_id: int, items: list) -> tuple[list[InvoiceItem], object]:
    if not items:
        raise BusinessRuleError("An invoice needs at least one line item.")
    rows, lines = [], []
    for i, it in enumerate(items, start=1):
        try:
            line = calculate_line(it.quantity, it.unit_price, it.discount, it.tax_rate)
        except CalculationError as exc:
            raise BusinessRuleError(f"Line {i}: {exc}")
        lines.append(line)
        rows.append(InvoiceItem(organization_id=org_id, description=it.description, quantity=it.quantity,
                                unit_price=it.unit_price, discount=line.discount, tax_rate=it.tax_rate,
                                gross_amount=line.gross_amount, taxable_amount=line.taxable_amount,
                                tax_amount=line.tax_amount, line_total=line.line_total))
    return rows, calculate_totals(lines)


def apply_totals(inv: Invoice, totals) -> None:
    inv.subtotal = totals.subtotal
    inv.discount_total = totals.discount_total
    inv.tax_total = totals.tax_total
    inv.total = totals.total
    inv.outstanding = totals.total


def refresh_status(db: Session, inv: Invoice) -> None:
    if inv.status in ("draft", "cancelled"):
        return
    status, outstanding = invoice_status(current=inv.status, total=inv.total, paid=inv.amount_paid,
                                         credited=inv.amount_credited, due_date=inv.due_date,
                                         today=org_today(db, inv.organization_id))
    inv.status, inv.outstanding = status, outstanding


def approve_and_issue(db: Session, ctx, inv: Invoice) -> None:
    if inv.status != "draft":
        raise BusinessRuleError("Only draft invoices can be approved.")
    if inv.created_by_id == ctx.user_id and ctx.role not in ("org_admin", "platform_super_admin"):
        raise Forbidden("Invoices must be approved by someone other than their creator.")
    if inv.total <= 0:
        raise BusinessRuleError("Invoice total must be greater than zero.")
    year = inv.invoice_date.year
    inv.invoice_number = next_code(db, ctx.org_id, f"invoice-{year}", f"INV-{year}-", 4)
    inv.status = "issued"
    inv.approved_by_id = ctx.user_id
    inv.approved_at = inv.issued_at = utcnow()
    refresh_status(db, inv)
    audit(db, ctx, "invoice.issued", "invoice", inv.id, f"Invoice {inv.invoice_number} approved and issued "
                                                        f"({inv.currency} {inv.total})")
    msg = f"{inv.invoice_number} · {inv.billing_name} · {inv.currency} {inv.total}, due {inv.due_date}"
    notify_roles(db, ctx.org_id, {"finance_executive"}, type="invoice", title="New invoice issued", message=msg,
                 entity_type="invoice", entity_id=inv.id, event_key=f"invoice_issued:{inv.id}")
    notify(db, ctx.org_id, inv.account.account_manager_id, type="invoice", title="New invoice issued", message=msg,
           entity_type="invoice", entity_id=inv.id, event_key=f"invoice_issued:{inv.id}")


def pending_payments_total(db: Session, inv: Invoice) -> Decimal:
    v = db.query(func.coalesce(func.sum(Payment.amount), 0)).filter(
        Payment.invoice_id == inv.id, Payment.status == "pending").scalar()
    return money(v)


def cancel_invoice(db, ctx, inv: Invoice, reason: str) -> None:
    if inv.status == "cancelled":
        raise BusinessRuleError("Invoice is already cancelled.")
    if inv.status == "draft":
        raise BusinessRuleError("Draft invoices can simply be deleted.")
    if inv.amount_paid > 0 or pending_payments_total(db, inv) > 0:
        raise BusinessRuleError("This invoice has payments. Issue a credit note instead of cancelling.")
    inv.status = "cancelled"
    inv.cancelled_at = utcnow()
    inv.cancel_reason = reason
    inv.outstanding = ZERO
    audit(db, ctx, "invoice.cancelled", "invoice", inv.id, f"Cancelled: {reason}")


def credit_note(db, ctx, inv: Invoice, amount: Decimal, reason: str) -> CreditNote:
    if inv.status not in PAYABLE:
        raise BusinessRuleError("Credit notes can only be issued against unpaid or partially paid invoices.")
    amount = money(amount)
    if amount <= 0:
        raise BusinessRuleError("Credit amount must be greater than zero.")
    if amount > inv.outstanding - pending_payments_total(db, inv):
        raise BusinessRuleError(f"Credit cannot exceed the outstanding balance ({inv.outstanding}) minus pending "
                                "payments.")
    cn = CreditNote(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "credit_note", "CN-"),
                    invoice_id=inv.id, amount=amount, reason=reason, created_by_id=ctx.user_id)
    db.add(cn)
    inv.amount_credited = money(inv.amount_credited + amount)
    refresh_status(db, inv)
    audit(db, ctx, "invoice.credit_note", "invoice", inv.id, f"Credit note {cn.code} for {amount}: {reason}")
    return cn


def reminder_job(db: Session, org: Organization) -> int:
    """Payment-deadline tracking: refreshes overdue status and sends reminders
    3 days before the due date and weekly once overdue (deduplicated)."""
    today = org_today(db, org.id)
    provider = get_email_provider()
    count = 0
    for inv in db.query(Invoice).filter(Invoice.organization_id == org.id, Invoice.status.in_(PAYABLE)).all():
        before = inv.status
        refresh_status(db, inv)
        if before != "overdue" and inv.status == "overdue":
            notify_roles(db, org.id, {"finance_executive"}, type="invoice", title="Invoice overdue",
                         message=f"{inv.invoice_number} · {inv.billing_name} · {inv.currency} {inv.outstanding}",
                         entity_type="invoice", entity_id=inv.id, event_key=f"invoice_overdue:{inv.id}")
        days_to_due = (inv.due_date - today).days
        key = None
        if 0 <= days_to_due <= 3:
            key = "due_soon"
        elif days_to_due < 0:
            key = f"overdue_w{(-days_to_due) // 7}"
        if not key:
            continue
        if inv.last_reminder_key == key:
            continue
        event_key = f"inv_reminder:{inv.id}:{key}"
        to = inv.account.email
        subject = f"Payment reminder: {inv.invoice_number}"
        body = (f"Dear {inv.billing_name},\n\nThis is a reminder that invoice {inv.invoice_number} for "
                f"{inv.currency} {inv.outstanding} {'is due on ' + str(inv.due_date) if days_to_due >= 0 else 'was due on ' + str(inv.due_date)}."
                "\n\nThank you.")
        result = provider.send(to, subject, body) if to else None
        db.add(Communication(organization_id=org.id, code=next_code(db, org.id, "comm", "CM-"), channel="email",
                             direction="outbound", subject=subject, body=body, sender="system", recipient=to,
                             occurred_at=utcnow(), delivery_status=result.status if result else "not_sent",
                             delivery_detail=result.detail if result else "Client has no email address",
                             account_id=inv.account_id))
        inv.last_reminder_at = utcnow()
        inv.last_reminder_key = key
        inv.reminder_count += 1
        notify_roles(db, org.id, {"finance_executive"}, type="invoice", title="Payment reminder generated",
                     message=f"{inv.invoice_number} – {key.replace('_', ' ')} ({result.status if result else 'no email'})",
                     entity_type="invoice", entity_id=inv.id, event_key=event_key)
        count += 1
    return count


# ------------------------------------------------------------------ payments
def record_payment(db: Session, ctx, inv: Invoice, *, amount, method, payment_date, reference, notes,
                   idempotency_key) -> Payment:
    if idempotency_key:
        existing = db.query(Payment).filter_by(organization_id=ctx.org_id, idempotency_key=idempotency_key).first()
        if existing:
            return existing  # duplicate form submission -> same payment returned
    if inv.status not in PAYABLE:
        raise BusinessRuleError(f"Payments cannot be recorded against a {inv.status.replace('_', ' ')} invoice.")
    amount = money(amount)
    if amount <= 0:
        raise BusinessRuleError("Payment amount must be greater than zero.")
    available = inv.outstanding - pending_payments_total(db, inv)
    if amount > available:
        raise BusinessRuleError(f"Overpayment: amount exceeds the remaining balance of {inv.currency} {available} "
                                "(outstanding minus payments awaiting confirmation).", code="overpayment")
    if method != "cash" and not reference:
        raise BusinessRuleError("A transaction reference is required for non-cash payments.")
    if reference and db.query(Payment.id).filter_by(organization_id=ctx.org_id, method=method,
                                                    transaction_reference=reference).first():
        raise Conflict("A payment with this transaction reference already exists.", code="duplicate_payment")
    p = Payment(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "payment", "PAY-"), invoice_id=inv.id,
                account_id=inv.account_id, payment_date=payment_date, amount=amount, method=method,
                transaction_reference=reference, status="pending", provider="manual", notes=notes,
                idempotency_key=idempotency_key, recorded_by_id=ctx.user_id)
    db.add(p)
    db.flush()
    audit(db, ctx, "payment.recorded", "payment", p.id,
          f"{p.code}: {inv.currency} {amount} via {method} recorded – awaiting confirmation")
    return p


def confirm_payment(db: Session, ctx, p: Payment, *, provider_confirmed: bool = False) -> None:
    if p.status != "pending":
        raise BusinessRuleError(f"Only pending payments can be confirmed (current: {p.status}).")
    inv = p.invoice
    if inv.status not in PAYABLE:
        raise BusinessRuleError("The invoice is no longer payable.")
    if p.amount > inv.outstanding:
        raise BusinessRuleError("Confirming this payment would overpay the invoice.", code="overpayment")
    p.status = "confirmed"
    p.confirmed_at = utcnow()
    p.confirmed_by_id = ctx.user_id if ctx else None
    inv.amount_paid = money(inv.amount_paid + p.amount)
    refresh_status(db, inv)
    audit(db, ctx, "payment.confirmed", "payment", p.id,
          f"{p.code} confirmed ({'provider' if provider_confirmed else 'manual reconciliation'}). "
          f"Invoice {inv.invoice_number} is now {inv.status}.", org_id=p.organization_id)
    msg = f"{p.code}: {inv.currency} {p.amount} received for {inv.invoice_number} ({inv.billing_name})."
    notify_roles(db, p.organization_id, {"finance_executive"}, type="payment", title="Payment confirmed", message=msg,
                 entity_type="payment", entity_id=p.id, event_key=f"payment_confirmed:{p.id}")
    notify(db, p.organization_id, inv.account.account_manager_id, type="payment", title="Payment confirmed",
           message=msg, entity_type="payment", entity_id=p.id, event_key=f"payment_confirmed:{p.id}")


def fail_payment(db, ctx, p: Payment, reason: str) -> None:
    if p.status != "pending":
        raise BusinessRuleError("Only pending payments can be marked as failed.")
    p.status = "failed"
    p.failure_reason = reason
    audit(db, ctx, "payment.failed", "payment", p.id, f"{p.code} failed: {reason}")


def request_refund(db, ctx, p: Payment, amount, reason: str) -> Refund:
    if p.status not in ("confirmed", "partially_refunded"):
        raise BusinessRuleError("Only confirmed payments can be refunded.")
    amount = money(amount)
    pending = money(db.query(func.coalesce(func.sum(Refund.amount), 0)).filter(
        Refund.payment_id == p.id, Refund.status == "requested").scalar())
    refundable = p.amount - p.refunded_amount - pending
    if amount <= 0 or amount > refundable:
        raise BusinessRuleError(f"Refund amount must be between 0.01 and {refundable}.")
    r = Refund(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "refund", "RF-"), payment_id=p.id,
               amount=amount, reason=reason, status="requested", requested_by_id=ctx.user_id)
    db.add(r)
    db.flush()
    audit(db, ctx, "refund.requested", "payment", p.id, f"Refund {r.code} of {amount} requested: {reason}")
    notify_roles(db, ctx.org_id, {"org_admin", "management"}, type="payment", title="Refund awaiting approval",
                 message=f"{r.code}: {amount} on {p.code}", entity_type="payment", entity_id=p.id,
                 event_key=f"refund_requested:{r.id}")
    return r


def decide_refund(db, ctx, r: Refund, approve: bool, note: str | None) -> None:
    if r.status != "requested":
        raise BusinessRuleError("This refund has already been decided.")
    if r.requested_by_id == ctx.user_id:
        raise Forbidden("A refund must be approved by someone other than the requester.")
    r.decided_by_id, r.decided_at, r.decision_note = ctx.user_id, utcnow(), note
    p = r.payment
    if approve:
        if r.amount > p.amount - p.refunded_amount:
            raise BusinessRuleError("Refund exceeds the refundable amount.")
        r.status = "approved"
        p.refunded_amount = money(p.refunded_amount + r.amount)
        p.status = "refunded" if p.refunded_amount >= p.amount else "partially_refunded"
        inv = p.invoice
        inv.amount_paid = money(inv.amount_paid - r.amount)
        if inv.status == "paid":
            inv.status = "issued"
        refresh_status(db, inv)
        audit(db, ctx, "refund.approved", "payment", p.id,
              f"Refund {r.code} approved ({r.amount}). Process the transfer and keep the reference in the notes.")
    else:
        if not note:
            raise BusinessRuleError("Give a reason for rejecting the refund.")
        r.status = "rejected"
        audit(db, ctx, "refund.rejected", "payment", p.id, f"Refund {r.code} rejected: {note}")
    notify(db, ctx.org_id, r.requested_by_id, type="payment", title=f"Refund {r.status}",
           message=f"{r.code} ({r.amount})", entity_type="payment", entity_id=p.id, event_key=f"refund_decided:{r.id}")


def default_due(org: Organization, invoice_date):
    return invoice_date + timedelta(days=org.invoice_due_days)
