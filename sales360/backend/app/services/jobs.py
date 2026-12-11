"""Periodic jobs. Each takes (db, org) and returns the number of items it acted on."""
from datetime import datetime, time, timedelta

from sqlalchemy.orm import Session

from app.models import Account, Proposal, ProposalVersion, Task
from app.services.client_service import refresh_health, renewal_job
from app.services.finance_service import reminder_job
from app.services.notifications import notify
from app.services.scheduling import org_now_local
from app.services.ticket_service import sla_job
from app.utils.timeutils import utcnow


def task_job(db: Session, org) -> int:
    """Marks overdue follow-ups and sends reminders for follow-ups due within the next 24 hours."""
    now = org_now_local(org)
    count = 0
    open_tasks = db.query(Task).filter(Task.organization_id == org.id,
                                       Task.status.in_(("scheduled", "in_progress", "rescheduled"))).all()
    for t in open_tasks:
        due = datetime.combine(t.due_date, t.due_time or time(23, 59))
        if due < now:
            t.status = "overdue"
            count += 1
            notify(db, org.id, t.assigned_to_id, type="overdue_task", title="Follow-up overdue",
                   message=f"{t.code} · {t.title} was due {t.due_date}", entity_type="task", entity_id=t.id,
                   event_key=f"task_overdue:{t.id}:{t.due_date}")
        elif due - now <= timedelta(hours=24) and not t.reminder_sent_at:
            t.reminder_sent_at = utcnow()
            count += 1
            notify(db, org.id, t.assigned_to_id, type="upcoming_follow_up", title="Upcoming follow-up",
                   message=f"{t.code} · {t.title} – {t.due_date}{' ' + t.due_time.strftime('%H:%M') if t.due_time else ''}",
                   entity_type="task", entity_id=t.id, event_key=f"task_reminder:{t.id}:{t.due_date}")
    return count


def proposal_expiry_job(db: Session, org) -> int:
    today = org_now_local(org).date()
    count = 0
    for p in db.query(Proposal).filter(Proposal.organization_id == org.id,
                                       Proposal.status.in_(("sent", "approved"))).all():
        v = db.query(ProposalVersion).filter_by(proposal_id=p.id, version_number=p.current_version).first()
        if v and v.valid_until < today:
            p.status = "expired"
            count += 1
            notify(db, org.id, p.opportunity.owner_id, type="proposal_approval", title="Proposal expired",
                   message=f"{p.code} · {p.title} expired on {v.valid_until}.", entity_type="proposal",
                   entity_id=p.id, event_key=f"proposal_expired:{p.id}:{p.current_version}")
    return count


def health_job(db: Session, org) -> int:
    n = 0
    for a in db.query(Account).filter(Account.organization_id == org.id,
                                      Account.status.in_(("active", "at_risk", "onboarding"))).all():
        refresh_health(db, a)
        n += 1
    return n


JOBS = [
    ("follow_ups", task_job),
    ("proposal_expiry", proposal_expiry_job),
    ("sla", sla_job),
    ("invoice_reminders", reminder_job),
    ("renewals", renewal_job),
    ("client_health", health_job),
]
