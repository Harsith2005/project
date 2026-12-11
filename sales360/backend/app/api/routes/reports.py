from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import Ctx, employee_ctx, require
from app.core.errors import NotFound
from app.database.session import get_db
from app.models import (Account, AuditLog, Invoice, Lead, Notification, Opportunity, OrganizationMembership, Payment,
                        SupportTicket, Task)
from app.services import report_service as rs
from app.services.common import audit
from app.services.sales_service import OPEN_STAGES, STAGE_LABELS
from app.utils.timeutils import today, utcnow

router = APIRouter(tags=["Reports & dashboard"])


@router.get("/reports")
def catalogue(ctx: Ctx = Depends(require("reports.view"))):
    return [{"key": k, "title": v[0]} for k, v in rs.REPORTS.items()]


@router.get("/reports/teams")
def teams(ctx: Ctx = Depends(require("reports.view")), db: Session = Depends(get_db)):
    rows = db.query(OrganizationMembership.department).filter(
        OrganizationMembership.organization_id == ctx.org_id, OrganizationMembership.department.isnot(None)).distinct()
    return sorted(r[0] for r in rows if r[0])


def _run(key, ctx, db, date_from, date_to, employee_id, team, status):
    if key not in rs.REPORTS:
        raise NotFound("Report")
    title, fn = rs.REPORTS[key]
    f = rs.Filters(date_from, date_to, employee_id, team, status)
    data = fn(db, ctx.org_id, f)
    return title, {"key": key, "title": title, "filters": {"date_from": f.date_from, "date_to": f.date_to,
                                                         "employee_id": employee_id, "team": team, "status": status},
                   **data}


@router.get("/reports/{key}")
def run_report(key: str, date_from: date | None = None, date_to: date | None = None, employee_id: int | None = None,
               team: str | None = None, status: str | None = None, ctx: Ctx = Depends(require("reports.view")),
               db: Session = Depends(get_db)):
    return _run(key, ctx, db, date_from, date_to, employee_id, team, status)[1]


@router.get("/reports/{key}/export")
def export_report(key: str, date_from: date | None = None, date_to: date | None = None,
                  employee_id: int | None = None, team: str | None = None, status: str | None = None,
                  ctx: Ctx = Depends(require("reports.export")), db: Session = Depends(get_db)):
    title, data = _run(key, ctx, db, date_from, date_to, employee_id, team, status)
    audit(db, ctx, "report.exported", "report", None, f"Exported '{title}'")
    db.commit()
    return Response(rs.to_csv(data["rows"]), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{key}-{today()}.csv"'})


# ------------------------------------------------------------------ dashboard
def _month_keys(n: int) -> list[str]:
    d = today().replace(day=1)
    keys = []
    for _ in range(n):
        keys.append(d.strftime("%Y-%m"))
        d = (d - timedelta(days=1)).replace(day=1)
    return list(reversed(keys))


@router.get("/dashboard")
def dashboard(ctx: Ctx = Depends(employee_ctx), db: Session = Depends(get_db)):
    org = ctx.org_id
    t = today()
    month_start = datetime.combine(t.replace(day=1), datetime.min.time())
    stats: dict = {}
    charts: dict = {}
    months = _month_keys(6)

    if ctx.has_any("leads.view_all", "leads.view_own"):
        lq = db.query(Lead).filter(Lead.organization_id == org)
        if not ctx.has("leads.view_all"):
            lq = lq.filter(Lead.assigned_to_id == ctx.user_id)
        by_status = dict(lq.with_entities(Lead.status, func.count(Lead.id)).group_by(Lead.status).all())
        stats["total_leads"] = sum(by_status.values())
        stats["new_leads"] = lq.filter(Lead.created_at >= month_start).count()
        stats["qualified_leads"] = by_status.get("qualified", 0)
        charts["lead_conversion"] = [{"status": s, "count": by_status.get(s, 0)} for s in
                                     ("new", "assigned", "attempting_contact", "qualified", "nurturing", "converted",
                                      "disqualified")]

    if ctx.has("opps.view"):
        oq = db.query(Opportunity).filter(Opportunity.organization_id == org)
        if ctx.role == "sales_executive":
            oq = oq.filter(Opportunity.owner_id == ctx.user_id)
        opps = oq.all()
        stats["active_opportunities"] = sum(o.stage in OPEN_STAGES for o in opps)
        stats["deals_won"] = sum(o.stage == "closed_won" for o in opps)
        stats["deals_lost"] = sum(o.stage == "closed_lost" for o in opps)
        pipe = defaultdict(lambda: {"count": 0, "value": Decimal("0")})
        sales = {m: Decimal("0") for m in months}
        for o in opps:
            pipe[o.stage]["count"] += 1
            pipe[o.stage]["value"] += o.value
            if o.stage == "closed_won" and o.closed_at and o.closed_at.strftime("%Y-%m") in sales:
                sales[o.closed_at.strftime("%Y-%m")] += o.final_value or o.value
        charts["pipeline"] = [{"stage": STAGE_LABELS[s], "count": pipe[s]["count"], "value": f"{pipe[s]['value']:.2f}"}
                              for s in OPEN_STAGES]
        charts["monthly_sales"] = [{"month": m, "won": f"{v:.2f}"} for m, v in sales.items()]

    if ctx.has("clients.view"):
        stats["active_clients"] = db.query(Account).filter(Account.organization_id == org,
                                                           Account.status.in_(("active", "at_risk"))).count()

    tq = db.query(Task).filter(Task.organization_id == org)
    if not ctx.has("tasks.view_all"):
        tq = tq.filter(Task.assigned_to_id == ctx.user_id)
    stats["pending_follow_ups"] = tq.filter(Task.status.in_(("scheduled", "in_progress", "rescheduled"))).count()
    stats["overdue_tasks"] = tq.filter(Task.status == "overdue").count()
    upcoming = tq.filter(Task.status.in_(("scheduled", "in_progress", "rescheduled")), Task.due_date >= t,
                         Task.due_date <= t + timedelta(days=7)).order_by(Task.due_date, Task.due_time).limit(8).all()

    if ctx.has_any("invoices.view", "reports.view"):
        rev_rows = db.query(Payment).filter(Payment.organization_id == org,
                                            Payment.status.in_(("confirmed", "partially_refunded", "refunded")),
                                            Payment.payment_date >= t.replace(day=1) - timedelta(days=370)).all()
        revenue = {m: Decimal("0") for m in _month_keys(12)}
        for p in rev_rows:
            k = p.payment_date.strftime("%Y-%m")
            if k in revenue:
                revenue[k] += p.amount - p.refunded_amount
        stats["monthly_revenue"] = f"{revenue[t.strftime('%Y-%m')]:.2f}"
        charts["revenue_trend"] = [{"month": m, "revenue": f"{v:.2f}"} for m, v in revenue.items()]
        out = db.query(func.coalesce(func.sum(Invoice.outstanding), 0)).filter(
            Invoice.organization_id == org, Invoice.status.in_(("issued", "partially_paid", "overdue"))).scalar()
        stats["outstanding_invoices"] = f"{Decimal(str(out)):.2f}"
        stats["outstanding_invoice_count"] = db.query(Invoice).filter(
            Invoice.organization_id == org, Invoice.status.in_(("issued", "partially_paid", "overdue"))).count()

    if ctx.has("tickets.view"):
        stats["open_tickets"] = db.query(SupportTicket).filter(
            SupportTicket.organization_id == org,
            SupportTicket.status.in_(("open", "assigned", "in_progress", "awaiting_client"))).count()

    team = []
    if ctx.has_any("reports.view", "leads.view_all"):
        f = rs.Filters(t.replace(day=1) - timedelta(days=90), t, None, None, None)
        team = sorted(rs.sales_performance(db, org, f)["rows"], key=lambda r: -Decimal(r["won_value"]))[:6]

    recent = (db.query(AuditLog).filter(AuditLog.organization_id == org)
              .filter(AuditLog.action.notin_(("auth.login", "auth.logout")))
              .order_by(AuditLog.created_at.desc()).limit(10).all())
    if not ctx.has_any("audit.view", "leads.view_all", "reports.view"):
        recent = [r for r in recent if r.user_id == ctx.user_id]
    notes = (db.query(Notification).filter_by(organization_id=org, user_id=ctx.user_id)
             .order_by(Notification.created_at.desc()).limit(6).all())
    return {
        "generated_at": utcnow(), "currency": ctx.membership.organization.currency, "stats": stats, "charts": charts,
        "upcoming_follow_ups": [{"id": x.id, "code": x.code, "title": x.title, "due_date": x.due_date,
                                 "due_time": x.due_time, "priority": x.priority, "status": x.status,
                                 "assigned_to": x.assigned_to.full_name if x.assigned_to else None} for x in upcoming],
        "recent_activities": [{"id": r.id, "summary": r.summary, "action": r.action, "entity_type": r.entity_type,
                               "entity_id": r.entity_id, "created_at": r.created_at,
                               "user": r.user.full_name if r.user else "System"} for r in recent],
        "recent_notifications": [{"id": n.id, "title": n.title, "message": n.message, "is_read": n.is_read,
                                  "created_at": n.created_at, "entity_type": n.entity_type, "entity_id": n.entity_id}
                                 for n in notes],
        "team_performance": team,
    }
