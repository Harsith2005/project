"""Reports & analytics. Every number is computed from database records at request time."""
import csv
import io
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import (Account, Contract, Invoice, Lead, Opportunity, OrganizationMembership, Payment, Refund,
                        SupportTicket, Task, User)
from app.utils.business_hours import SLA_TARGETS_HOURS
from app.utils.timeutils import today

ZERO = Decimal("0")


class Filters:
    def __init__(self, date_from: date | None, date_to: date | None, employee_id: int | None, team: str | None,
                 status: str | None):
        self.date_to = date_to or today()
        self.date_from = date_from or (self.date_to - timedelta(days=365))
        self.employee_id = employee_id
        self.team = team
        self.status = status

    @property
    def dt_from(self):
        return datetime.combine(self.date_from, time.min)

    @property
    def dt_to(self):
        return datetime.combine(self.date_to, time.max)


def _people(db: Session, org_id: int, f: Filters) -> set[int] | None:
    if not f.employee_id and not f.team:
        return None
    q = db.query(OrganizationMembership.user_id).filter_by(organization_id=org_id)
    if f.employee_id:
        q = q.filter(OrganizationMembership.user_id == f.employee_id)
    if f.team:
        q = q.filter(OrganizationMembership.department == f.team)
    return {r[0] for r in q.all()}


def _names(db: Session, ids) -> dict[int, str]:
    ids = [i for i in ids if i]
    if not ids:
        return {}
    return {u.id: u.full_name for u in db.query(User).filter(User.id.in_(ids)).all()}


def _month(d) -> str:
    return d.strftime("%Y-%m")


def _s(v: Decimal) -> str:
    return f"{v:.2f}"


def _pct(a, b) -> float:
    return round(a * 100 / b, 1) if b else 0.0


def _leads(db, org_id, f: Filters):
    q = db.query(Lead).filter(Lead.organization_id == org_id, Lead.created_at >= f.dt_from, Lead.created_at <= f.dt_to)
    people = _people(db, org_id, f)
    if people is not None:
        q = q.filter(Lead.assigned_to_id.in_(people))
    if f.status:
        q = q.filter(Lead.status == f.status)
    return q.all()


def _opps(db, org_id, f: Filters, closed_in_range=False):
    q = db.query(Opportunity).filter(Opportunity.organization_id == org_id)
    if closed_in_range:
        q = q.filter(Opportunity.closed_at >= f.dt_from, Opportunity.closed_at <= f.dt_to)
    people = _people(db, org_id, f)
    if people is not None:
        q = q.filter(Opportunity.owner_id.in_(people))
    return q.all()


def lead_generation(db, org_id, f):
    leads = _leads(db, org_id, f)
    by_month = defaultdict(lambda: defaultdict(int))
    for l in leads:
        by_month[_month(l.created_at)]["total"] += 1
        by_month[_month(l.created_at)][l.status] += 1
    rows = [{"month": m, "total": v["total"], "qualified": v["qualified"], "converted": v["converted"],
             "disqualified": v["disqualified"]} for m, v in sorted(by_month.items())]
    return {"summary": {"total_leads": len(leads)}, "rows": rows, "chart": rows}


def lead_source(db, org_id, f):
    leads = _leads(db, org_id, f)
    agg = defaultdict(lambda: {"leads": 0, "converted": 0})
    for l in leads:
        agg[l.source]["leads"] += 1
        agg[l.source]["converted"] += l.status == "converted"
    rows = [{"source": s, "leads": v["leads"], "converted": v["converted"],
             "conversion_rate": _pct(v["converted"], v["leads"])} for s, v in sorted(agg.items(), key=lambda x: -x[1]["leads"])]
    return {"summary": {"sources": len(rows), "total_leads": len(leads)}, "rows": rows, "chart": rows}


def lead_conversion(db, org_id, f):
    leads = _leads(db, org_id, f)
    total = len(leads)
    counts = defaultdict(int)
    for l in leads:
        counts[l.status] += 1
    per_emp = defaultdict(lambda: {"assigned": 0, "converted": 0})
    for l in leads:
        if l.assigned_to_id:
            per_emp[l.assigned_to_id]["assigned"] += 1
            per_emp[l.assigned_to_id]["converted"] += l.status == "converted"
    names = _names(db, per_emp.keys())
    rows = [{"employee": names.get(k, "—"), "assigned": v["assigned"], "converted": v["converted"],
             "conversion_rate": _pct(v["converted"], v["assigned"])} for k, v in per_emp.items()]
    funnel = [{"stage": s, "count": counts[s]} for s in ("new", "assigned", "attempting_contact", "qualified",
                                                          "nurturing", "converted", "disqualified")]
    return {"summary": {"total": total, "converted": counts["converted"], "qualified": counts["qualified"],
                        "conversion_rate": _pct(counts["converted"], total)},
            "rows": sorted(rows, key=lambda r: -r["converted"]), "chart": funnel}


def sales_performance(db, org_id, f):
    opps = _opps(db, org_id, f)
    agg = defaultdict(lambda: {"won": 0, "won_value": ZERO, "lost": 0, "open": 0, "open_value": ZERO})
    for o in opps:
        a = agg[o.owner_id]
        if o.stage == "closed_won" and o.closed_at and f.dt_from <= o.closed_at <= f.dt_to:
            a["won"] += 1
            a["won_value"] += o.final_value or o.value
        elif o.stage == "closed_lost" and o.closed_at and f.dt_from <= o.closed_at <= f.dt_to:
            a["lost"] += 1
        elif o.stage not in ("closed_won", "closed_lost"):
            a["open"] += 1
            a["open_value"] += o.value
    names = _names(db, agg.keys())
    rows = [{"employee": names.get(k, "Unassigned"), "deals_won": v["won"], "won_value": _s(v["won_value"]),
             "deals_lost": v["lost"], "win_rate": _pct(v["won"], v["won"] + v["lost"]), "open_deals": v["open"],
             "open_pipeline": _s(v["open_value"])} for k, v in agg.items()]
    rows.sort(key=lambda r: -Decimal(r["won_value"]))
    return {"summary": {"won_value": _s(sum((Decimal(r["won_value"]) for r in rows), ZERO)),
                        "deals_won": sum(r["deals_won"] for r in rows)}, "rows": rows, "chart": rows}


def pipeline(db, org_id, f):
    from app.services.sales_service import STAGE_LABELS
    opps = _opps(db, org_id, f)
    agg = {s: {"count": 0, "value": ZERO, "weighted": ZERO} for s in STAGE_LABELS}
    for o in opps:
        agg[o.stage]["count"] += 1
        agg[o.stage]["value"] += o.value
        agg[o.stage]["weighted"] += o.value * o.probability / 100
    rows = [{"stage": STAGE_LABELS[s], "count": v["count"], "value": _s(v["value"]), "weighted": _s(v["weighted"])}
            for s, v in agg.items()]
    return {"summary": {"open_value": _s(sum((agg[s]["value"] for s in list(STAGE_LABELS)[:5]), ZERO))},
            "rows": rows, "chart": rows}


def revenue(db, org_id, f):
    pays = db.query(Payment).filter(Payment.organization_id == org_id, Payment.status.in_(
        ("confirmed", "partially_refunded", "refunded")), Payment.payment_date >= f.date_from,
        Payment.payment_date <= f.date_to).all()
    invs = db.query(Invoice).filter(Invoice.organization_id == org_id, Invoice.status.notin_(("draft", "cancelled")),
                                    Invoice.invoice_date >= f.date_from, Invoice.invoice_date <= f.date_to).all()
    months = defaultdict(lambda: {"collected": ZERO, "invoiced": ZERO})
    for p in pays:
        months[_month(p.payment_date)]["collected"] += p.amount - p.refunded_amount
    for i in invs:
        months[_month(i.invoice_date)]["invoiced"] += i.total
    rows = [{"month": m, "invoiced": _s(v["invoiced"]), "collected": _s(v["collected"])} for m, v in sorted(months.items())]
    return {"summary": {"collected": _s(sum((p.amount - p.refunded_amount for p in pays), ZERO)),
                        "invoiced": _s(sum((i.total for i in invs), ZERO))}, "rows": rows, "chart": rows}


def employee_performance(db, org_id, f):
    members = db.query(OrganizationMembership).filter_by(organization_id=org_id).all()
    people = _people(db, org_id, f)
    rows = []
    for m in members:
        if m.role.key == "client" or (people is not None and m.user_id not in people):
            continue
        uid = m.user_id
        tasks = db.query(Task).filter(Task.organization_id == org_id, Task.assigned_to_id == uid,
                                      Task.due_date >= f.date_from, Task.due_date <= f.date_to).all()
        rows.append({
            "employee": m.user.full_name, "role": m.role.label, "department": m.department or "",
            "leads_assigned": db.query(Lead).filter(Lead.organization_id == org_id, Lead.assigned_to_id == uid,
                                                    Lead.created_at >= f.dt_from, Lead.created_at <= f.dt_to).count(),
            "leads_converted": db.query(Lead).filter(Lead.organization_id == org_id, Lead.assigned_to_id == uid,
                                                     Lead.status == "converted", Lead.converted_at >= f.dt_from,
                                                     Lead.converted_at <= f.dt_to).count(),
            "deals_won": db.query(Opportunity).filter(Opportunity.organization_id == org_id,
                                                      Opportunity.owner_id == uid, Opportunity.stage == "closed_won",
                                                      Opportunity.closed_at >= f.dt_from,
                                                      Opportunity.closed_at <= f.dt_to).count(),
            "tasks_completed": sum(t.status == "completed" for t in tasks),
            "tasks_overdue": sum(t.status == "overdue" for t in tasks),
            "tickets_resolved": db.query(SupportTicket).filter(
                SupportTicket.organization_id == org_id, SupportTicket.assigned_to_id == uid,
                SupportTicket.resolved_at >= f.dt_from, SupportTicket.resolved_at <= f.dt_to).count(),
            "active": m.is_active,
        })
    return {"summary": {"employees": len(rows)}, "rows": rows,
            "chart": [{"employee": r["employee"], "deals_won": r["deals_won"], "tasks_completed": r["tasks_completed"]}
                      for r in rows]}


def client_acquisition(db, org_id, f):
    won = db.query(Opportunity).filter(Opportunity.organization_id == org_id, Opportunity.stage == "closed_won",
                                       Opportunity.is_renewal.is_(False), Opportunity.closed_at >= f.dt_from,
                                       Opportunity.closed_at <= f.dt_to).all()
    months = defaultdict(lambda: {"new_clients": set(), "value": ZERO})
    for o in won:
        months[_month(o.closed_at)]["new_clients"].add(o.account_id)
        months[_month(o.closed_at)]["value"] += o.final_value or o.value
    rows = [{"month": m, "new_clients": len(v["new_clients"]), "value": _s(v["value"])} for m, v in sorted(months.items())]
    return {"summary": {"new_clients": len({o.account_id for o in won})}, "rows": rows, "chart": rows}


def customer_retention(db, org_id, f):
    ending = db.query(Contract).filter(Contract.organization_id == org_id, Contract.end_date >= f.date_from,
                                       Contract.end_date <= f.date_to).all()
    renewed = sum(c.status == "renewed" for c in ending)
    churned = sum(c.status in ("expired", "terminated") for c in ending)
    pending = sum(c.status == "active" for c in ending)
    offboarded = db.query(Account).filter(Account.organization_id == org_id, Account.offboarded_at >= f.dt_from,
                                          Account.offboarded_at <= f.dt_to).count()
    rows = [{"contract": c.code, "client": c.account.name, "end_date": c.end_date.isoformat(), "status": c.status,
             "value": _s(c.value)} for c in ending]
    decided = renewed + churned
    return {"summary": {"contracts_ending": len(ending), "renewed": renewed, "churned": churned, "pending": pending,
                        "retention_rate": _pct(renewed, decided), "clients_offboarded": offboarded},
            "rows": rows, "chart": [{"name": "Renewed", "value": renewed}, {"name": "Churned", "value": churned},
                                    {"name": "Pending", "value": pending}]}


def invoice_report(db, org_id, f):
    invs = db.query(Invoice).filter(Invoice.organization_id == org_id, Invoice.invoice_date >= f.date_from,
                                    Invoice.invoice_date <= f.date_to)
    if f.status:
        invs = invs.filter(Invoice.status == f.status)
    invs = invs.all()
    agg = defaultdict(lambda: {"count": 0, "total": ZERO, "outstanding": ZERO})
    for i in invs:
        agg[i.status]["count"] += 1
        agg[i.status]["total"] += i.total
        agg[i.status]["outstanding"] += i.outstanding
    rows = [{"status": s, "count": v["count"], "total": _s(v["total"]), "outstanding": _s(v["outstanding"])}
            for s, v in agg.items()]
    return {"summary": {"invoices": len(invs)}, "rows": rows, "chart": rows}


def payment_report(db, org_id, f):
    pays = db.query(Payment).filter(Payment.organization_id == org_id, Payment.payment_date >= f.date_from,
                                    Payment.payment_date <= f.date_to)
    if f.status:
        pays = pays.filter(Payment.status == f.status)
    pays = pays.all()
    agg = defaultdict(lambda: {"count": 0, "amount": ZERO})
    for p in pays:
        agg[(p.method, p.status)]["count"] += 1
        agg[(p.method, p.status)]["amount"] += p.amount
    rows = [{"method": k[0], "status": k[1], "count": v["count"], "amount": _s(v["amount"])} for k, v in agg.items()]
    refunds = db.query(Refund).filter(Refund.organization_id == org_id, Refund.status == "approved",
                                      Refund.decided_at >= f.dt_from, Refund.decided_at <= f.dt_to).all()
    return {"summary": {"confirmed": _s(sum((p.amount for p in pays if p.status != "pending" and p.status != "failed"), ZERO)),
                        "pending": _s(sum((p.amount for p in pays if p.status == "pending"), ZERO)),
                        "refunded": _s(sum((r.amount for r in refunds), ZERO))}, "rows": rows, "chart": rows}


def outstanding_balance(db, org_id, f):
    invs = db.query(Invoice).filter(Invoice.organization_id == org_id,
                                    Invoice.status.in_(("issued", "partially_paid", "overdue"))).all()
    t = today()
    buckets = {"current": ZERO, "1-30": ZERO, "31-60": ZERO, "61-90": ZERO, "90+": ZERO}
    per_client = defaultdict(lambda: {"outstanding": ZERO, "invoices": 0, "oldest_due": None})
    for i in invs:
        days = (t - i.due_date).days
        key = "current" if days <= 0 else "1-30" if days <= 30 else "31-60" if days <= 60 else "61-90" if days <= 90 else "90+"
        buckets[key] += i.outstanding
        c = per_client[i.account.name]
        c["outstanding"] += i.outstanding
        c["invoices"] += 1
        c["oldest_due"] = min(filter(None, [c["oldest_due"], i.due_date]))
    rows = [{"client": k, "invoices": v["invoices"], "outstanding": _s(v["outstanding"]),
             "oldest_due": v["oldest_due"].isoformat()} for k, v in sorted(per_client.items(), key=lambda x: -x[1]["outstanding"])]
    return {"summary": {"total_outstanding": _s(sum(buckets.values(), ZERO))}, "rows": rows,
            "chart": [{"bucket": k, "amount": _s(v)} for k, v in buckets.items()]}


def _tickets(db, org_id, f):
    q = db.query(SupportTicket).filter(SupportTicket.organization_id == org_id,
                                       SupportTicket.created_at >= f.dt_from, SupportTicket.created_at <= f.dt_to)
    people = _people(db, org_id, f)
    if people is not None:
        q = q.filter(SupportTicket.assigned_to_id.in_(people))
    if f.status:
        q = q.filter(SupportTicket.status == f.status)
    return q.all()


def support_report(db, org_id, f):
    ts = _tickets(db, org_id, f)
    agg = defaultdict(lambda: {"total": 0, "open": 0, "resolved": 0, "hours": []})
    for t in ts:
        a = agg[t.priority]
        a["total"] += 1
        if t.status in ("resolved", "closed"):
            a["resolved"] += 1
            if t.resolved_at:
                a["hours"].append((t.resolved_at - t.created_at).total_seconds() / 3600)
        else:
            a["open"] += 1
    rows = [{"priority": p, "total": v["total"], "open": v["open"], "resolved": v["resolved"],
             "avg_resolution_hours": round(sum(v["hours"]) / len(v["hours"]), 1) if v["hours"] else None}
            for p, v in agg.items()]
    return {"summary": {"tickets": len(ts), "open": sum(r["open"] for r in rows)}, "rows": rows, "chart": rows}


def sla_compliance(db, org_id, f):
    ts = _tickets(db, org_id, f)
    rows = []
    for p in SLA_TARGETS_HOURS:
        group = [t for t in ts if t.priority == p]
        responded = [t for t in group if t.first_response_at]
        resolved = [t for t in group if t.resolved_at]
        resp_ok = sum(not t.response_breached for t in responded)
        res_ok = sum(not t.resolution_breached for t in resolved)
        rows.append({"priority": p, "target_response_h": SLA_TARGETS_HOURS[p][0],
                     "target_resolution_h": SLA_TARGETS_HOURS[p][1], "tickets": len(group),
                     "response_compliance": _pct(resp_ok, len(responded)),
                     "resolution_compliance": _pct(res_ok, len(resolved)),
                     "breaches": sum(t.response_breached or t.resolution_breached for t in group)})
    total = [t for t in ts if t.resolved_at]
    return {"summary": {"overall_resolution_compliance": _pct(sum(not t.resolution_breached for t in total),
                                                              len(total))}, "rows": rows, "chart": rows}


REPORTS = {
    "lead-generation": ("Lead generation", lead_generation),
    "lead-source": ("Lead source analysis", lead_source),
    "lead-conversion": ("Lead conversion", lead_conversion),
    "sales-performance": ("Sales performance", sales_performance),
    "pipeline": ("Pipeline", pipeline),
    "revenue": ("Revenue", revenue),
    "employee-performance": ("Employee performance", employee_performance),
    "client-acquisition": ("Client acquisition", client_acquisition),
    "customer-retention": ("Customer retention", customer_retention),
    "invoices": ("Invoice report", invoice_report),
    "payments": ("Payment report", payment_report),
    "outstanding-balance": ("Outstanding balance", outstanding_balance),
    "support-tickets": ("Support tickets", support_report),
    "sla-compliance": ("SLA compliance", sla_compliance),
}


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    if not rows:
        buf.write("No data for the selected filters\n")
        return buf.getvalue()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()
