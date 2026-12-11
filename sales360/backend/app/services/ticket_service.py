from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.permissions import SUPPORT_ASSIGNABLE_ROLES
from app.models import Organization, SupportTicket, TicketMessage
from app.services.common import audit, ensure_member, next_code
from app.services.notifications import notify, notify_roles
from app.services.scheduling import org_calendar
from app.services.team_service import least_loaded
from app.utils.business_hours import SLA_TARGETS_HOURS, add_business_hours
from app.utils.timeutils import utcnow

TRANSITIONS = {
    "open": {"assigned", "in_progress", "awaiting_client", "resolved"},
    "assigned": {"in_progress", "awaiting_client", "resolved"},
    "in_progress": {"awaiting_client", "resolved"},
    "awaiting_client": {"in_progress", "resolved"},
    "resolved": {"closed"},
    "closed": set(),
}
OPEN = ("open", "assigned", "in_progress", "awaiting_client")


def compute_sla(org: Organization, priority: str, start):
    cal = org_calendar(org)
    resp_h, res_h = SLA_TARGETS_HOURS[priority]
    return add_business_hours(start, resp_h, cal), add_business_hours(start, res_h, cal)


def _notify_assignee(db, t: SupportTicket):
    notify(db, t.organization_id, t.assigned_to_id, type="ticket_assigned", title="Support ticket assigned",
           message=f"{t.code} · [{t.priority.upper()}] {t.subject}", entity_type="ticket", entity_id=t.id,
           event_key=f"ticket_assigned:{t.id}:{t.assigned_to_id}")


def create_ticket(db: Session, ctx, *, account_id: int, subject: str, description: str, priority: str,
                  assigned_to_id: int | None = None) -> SupportTicket:
    org = db.get(Organization, ctx.org_id)
    now = utcnow()
    response_due, due = compute_sla(org, priority, now)
    t = SupportTicket(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "ticket", "TKT-"),
                      account_id=account_id, subject=subject, description=description, priority=priority,
                      status="open", created_by_id=ctx.user_id, response_due_at=response_due, due_at=due)
    if assigned_to_id:
        ensure_member(db, ctx.org_id, assigned_to_id, roles=SUPPORT_ASSIGNABLE_ROLES | {"org_admin"})
        t.assigned_to_id = assigned_to_id
    else:
        t.assigned_to_id = least_loaded(db, ctx.org_id, SUPPORT_ASSIGNABLE_ROLES, metric="tickets")
    if t.assigned_to_id:
        t.status = "assigned"
    db.add(t)
    db.flush()
    audit(db, ctx, "ticket.created", "ticket", t.id,
          f"Ticket {t.code} created ({priority}); response due {response_due:%Y-%m-%d %H:%M} UTC")
    if t.assigned_to_id:
        _notify_assignee(db, t)
    else:
        notify_roles(db, ctx.org_id, {"org_admin"}, type="ticket_assigned", title="Unassigned support ticket",
                     message=f"{t.code} · {subject} – no active support executive available.",
                     entity_type="ticket", entity_id=t.id, event_key=f"ticket_unassigned:{t.id}")
    return t


def assign(db, ctx, t: SupportTicket, user_id: int):
    if t.status in ("resolved", "closed"):
        raise BusinessRuleError("Reopen the ticket before reassigning it.")
    ensure_member(db, ctx.org_id, user_id, roles=SUPPORT_ASSIGNABLE_ROLES | {"org_admin"})
    old = t.assigned_to_id
    t.assigned_to_id = user_id
    if t.status == "open":
        t.status = "assigned"
    audit(db, ctx, "ticket.assigned", "ticket", t.id, f"Assigned from #{old} to #{user_id}")
    _notify_assignee(db, t)


def change_status(db, ctx, t: SupportTicket, status: str, resolution_notes: str | None):
    if status == t.status:
        return
    if status not in TRANSITIONS.get(t.status, set()):
        raise BusinessRuleError(f"Cannot move ticket from '{t.status}' to '{status}'.")
    now = utcnow()
    if status == "resolved":
        if not resolution_notes:
            raise BusinessRuleError("Resolution notes are required to resolve a ticket.")
        t.resolution_notes = resolution_notes
        t.resolved_at = now
        if now > t.due_at:
            t.resolution_breached = True
    if status == "closed":
        t.closed_at = now
    if status in ("in_progress", "awaiting_client", "resolved") and not t.first_response_at:
        t.first_response_at = now
        t.response_breached = t.response_breached or now > t.response_due_at
    old = t.status
    t.status = status
    audit(db, ctx, "ticket.status_changed", "ticket", t.id, f"Status {old} → {status}")
    notify(db, ctx.org_id, t.created_by_id, type="ticket_assigned", title=f"Ticket {status.replace('_', ' ')}",
           message=f"{t.code} · {t.subject}", entity_type="ticket", entity_id=t.id,
           event_key=f"ticket_status:{t.id}:{status}:{t.reopen_count}")


def add_message(db, ctx, t: SupportTicket, body: str, internal: bool, from_client: bool) -> TicketMessage:
    if t.status == "closed":
        raise BusinessRuleError("This ticket is closed. Reopen it to add replies.")
    now = utcnow()
    m = TicketMessage(organization_id=t.organization_id, ticket_id=t.id, author_id=ctx.user_id, body=body,
                      is_internal=internal, from_client=from_client, created_at=now)
    db.add(m)
    if not from_client and not internal and not t.first_response_at:
        t.first_response_at = now
        t.response_breached = t.response_breached or now > t.response_due_at
        if t.status in ("open", "assigned"):
            t.status = "in_progress"
    if from_client and t.status in ("awaiting_client", "resolved"):
        t.status = "in_progress"
    audit(db, ctx, "ticket.note" if internal else "ticket.reply", "ticket", t.id,
          ("Internal note added" if internal else ("Client replied" if from_client else "Reply sent")))
    if from_client:
        notify(db, t.organization_id, t.assigned_to_id, type="ticket_assigned", title="Client replied",
               message=f"{t.code} · {t.subject}", entity_type="ticket", entity_id=t.id,
               event_key=f"ticket_client_reply:{t.id}:{now.isoformat()}")
    return m


def escalate(db, ctx, t: SupportTicket, reason: str, automatic: bool = False):
    if t.status in ("resolved", "closed"):
        raise BusinessRuleError("Resolved or closed tickets cannot be escalated.")
    t.escalation_level += 1
    if t.priority != "critical" and not automatic:
        order = ["low", "medium", "high", "critical"]
        t.priority = order[min(order.index(t.priority) + 1, 3)]
    audit(db, ctx, "ticket.escalated", "ticket", t.id, f"Escalated to level {t.escalation_level}: {reason}",
          org_id=t.organization_id)
    notify_roles(db, t.organization_id, {"org_admin", "management"}, type="sla_breach",
                 title=f"Ticket escalated (level {t.escalation_level})", message=f"{t.code} · {t.subject}: {reason}",
                 entity_type="ticket", entity_id=t.id, event_key=f"ticket_escalated:{t.id}:{t.escalation_level}")


def reopen(db, ctx, t: SupportTicket, reason: str):
    if t.status not in ("resolved", "closed"):
        raise BusinessRuleError("Only resolved or closed tickets can be reopened.")
    org = db.get(Organization, t.organization_id)
    t.reopen_count += 1
    t.status = "in_progress" if t.assigned_to_id else "open"
    t.resolved_at = t.closed_at = None
    _, t.due_at = compute_sla(org, t.priority, utcnow())
    t.resolution_breached = False
    audit(db, ctx, "ticket.reopened", "ticket", t.id, f"Reopened: {reason}")
    notify(db, t.organization_id, t.assigned_to_id, type="ticket_assigned", title="Ticket reopened",
           message=f"{t.code} · {reason}", entity_type="ticket", entity_id=t.id,
           event_key=f"ticket_reopen:{t.id}:{t.reopen_count}")


def sla_job(db: Session, org) -> int:
    now = utcnow()
    count = 0
    tickets = db.query(SupportTicket).filter(SupportTicket.organization_id == org.id,
                                             SupportTicket.status.in_(OPEN)).all()
    for t in tickets:
        if not t.first_response_at and not t.response_breached and now > t.response_due_at:
            t.response_breached = True
            count += 1
            for uid in filter(None, {t.assigned_to_id}):
                notify(db, org.id, uid, type="sla_breach", title="SLA breach: first response overdue",
                       message=f"{t.code} · {t.subject}", entity_type="ticket", entity_id=t.id,
                       event_key=f"sla_resp:{t.id}")
            notify_roles(db, org.id, {"org_admin"}, type="sla_breach", title="SLA breach: first response",
                         message=f"{t.code} · {t.subject}", entity_type="ticket", entity_id=t.id,
                         event_key=f"sla_resp:{t.id}")
        if not t.resolution_breached and now > t.due_at:
            t.resolution_breached = True
            count += 1
            notify(db, org.id, t.assigned_to_id, type="sla_breach", title="SLA breach: resolution overdue",
                   message=f"{t.code} · {t.subject}", entity_type="ticket", entity_id=t.id,
                   event_key=f"sla_res:{t.id}:{t.reopen_count}")
            escalate(db, None, t, "Resolution SLA breached", automatic=True)
    return count
