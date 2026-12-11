from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, Conflict, Forbidden
from app.models import (Account, Contact, Contract, Lead, Opportunity, Organization, Proposal,
                        ProposalVersion, Task)
from app.services.common import audit, next_code
from app.services.notifications import notify, notify_roles
from app.services.onboarding_service import create_onboarding_case
from app.utils.calculations import calculate_line
from app.utils.timeutils import utcnow

OPEN_STAGES = ["requirement_analysis", "proposal_preparation", "proposal_sent", "negotiation", "awaiting_acceptance"]
STAGE_PROBABILITY = {"requirement_analysis": 10, "proposal_preparation": 25, "proposal_sent": 40,
                     "negotiation": 60, "awaiting_acceptance": 80, "closed_won": 100, "closed_lost": 0}
STAGE_LABELS = {"requirement_analysis": "Requirement Analysis", "proposal_preparation": "Proposal Preparation",
                "proposal_sent": "Proposal Sent", "negotiation": "Negotiation",
                "awaiting_acceptance": "Awaiting Acceptance", "closed_won": "Closed Won", "closed_lost": "Closed Lost"}
SENT_OR_LATER = ("sent", "accepted", "revision_requested", "rejected")


# ---------------------------------------------------------------- permissions
def can_edit_opportunity(ctx, opp: Opportunity) -> bool:
    if not ctx.has("opps.manage"):
        return False
    if ctx.role in ("org_admin", "platform_super_admin", "sales_manager"):
        return True
    if opp.owner_id == ctx.user_id:
        return True
    return ctx.role == "account_manager" and opp.account and opp.account.account_manager_id == ctx.user_id


def check_edit(ctx, opp: Opportunity):
    if not can_edit_opportunity(ctx, opp):
        raise Forbidden("Only the opportunity owner or a sales manager can change this opportunity.")


# ---------------------------------------------------------------- pipeline
def move_stage(db: Session, ctx, opp: Opportunity, stage: str, note: str | None) -> None:
    check_edit(ctx, opp)
    if opp.stage in ("closed_won", "closed_lost"):
        raise BusinessRuleError("Closed opportunities cannot change stage.")
    if stage in ("closed_won", "closed_lost"):
        raise BusinessRuleError("Use the Close Won / Close Lost actions so the required details are captured.")
    if stage == opp.stage:
        return
    target = OPEN_STAGES.index(stage)
    if target >= OPEN_STAGES.index("proposal_sent"):
        sent = db.query(Proposal.id).filter(Proposal.opportunity_id == opp.id,
                                            Proposal.status.in_(SENT_OR_LATER)).first()
        if not sent:
            raise BusinessRuleError(f"'{STAGE_LABELS[stage]}' requires an approved proposal that has been sent "
                                    "to the client.")
    old = opp.stage
    opp.stage = stage
    opp.probability = STAGE_PROBABILITY[stage]
    audit(db, ctx, "opportunity.stage_changed", "opportunity", opp.id,
          f"Stage {STAGE_LABELS[old]} → {STAGE_LABELS[stage]}" + (f". {note}" if note else ""),
          {"stage": [old, stage]})


def _advance_to(opp: Opportunity, stage: str) -> None:
    if opp.stage in OPEN_STAGES and OPEN_STAGES.index(opp.stage) < OPEN_STAGES.index(stage):
        opp.stage = stage
        opp.probability = max(opp.probability, STAGE_PROBABILITY[stage])


def close_won(db: Session, ctx, opp: Opportunity, *, proposal_id: int, final_value, closure_date: date | None,
              contract_months: int, contract_start_date: date | None) -> dict:
    check_edit(ctx, opp)
    ctx.require("opps.close")
    if opp.stage in ("closed_won", "closed_lost") or opp.closed_at:
        raise Conflict("This opportunity is already closed.", code="already_closed")
    proposal = db.query(Proposal).filter_by(id=proposal_id, organization_id=ctx.org_id,
                                            opportunity_id=opp.id).first()
    if not proposal:
        raise BusinessRuleError("Select a proposal that belongs to this opportunity.")
    if proposal.status != "accepted" or not proposal.accepted_version:
        raise BusinessRuleError("The client must accept the proposal before the deal can be closed as won.")
    if not proposal.approved_at:
        raise BusinessRuleError("The accepted proposal was never approved internally.")
    org = db.get(Organization, ctx.org_id)
    closure = closure_date or utcnow().date()
    # account: create or activate
    account = opp.account
    if not account:
        lead = db.get(Lead, opp.lead_id) if opp.lead_id else None
        account = Account(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "account", "CL-"),
                          name=proposal.client_name, email=proposal.client_email, status="onboarding",
                          billing_address=proposal.client_address, account_manager_id=opp.owner_id,
                          source_lead_id=lead.id if lead else None)
        db.add(account)
        db.flush()
        opp.account_id = account.id
        if lead:
            first, _, last = lead.name.partition(" ")
            db.add(Contact(organization_id=ctx.org_id, account_id=account.id, first_name=first,
                           last_name=last or None, email=lead.email, phone=lead.phone, is_primary=True))
    if account.status in ("prospect", "inactive"):
        account.status = "onboarding"
        account.offboarded_at = None
    # contract
    start = contract_start_date or closure
    end = _add_months(start, contract_months) - timedelta(days=1)
    contract = Contract(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "contract", "CT-"),
                        title=opp.name, account_id=account.id, opportunity_id=opp.id, proposal_id=proposal.id,
                        start_date=start, end_date=end, value=final_value, currency=opp.currency,
                        scope=_accepted_version(proposal).service_description, status="active",
                        renewed_from_id=opp.renewal_of_contract_id if opp.is_renewal else None)
    db.add(contract)
    db.flush()
    if opp.is_renewal and opp.renewal_of_contract_id:
        old = db.get(Contract, opp.renewal_of_contract_id)
        if old and old.organization_id == ctx.org_id:
            old.status = "renewed"  # history preserved; never deleted
    # opportunity
    opp.stage = "closed_won"
    opp.probability = 100
    opp.final_value = final_value
    opp.closed_at = datetime.combine(closure, time(12, 0))
    if opp.lead_id:
        lead = db.get(Lead, opp.lead_id)
        if lead and lead.status != "converted":
            lead.status = "converted"
            lead.converted_at = lead.converted_at or utcnow()
            lead.converted_opportunity_id = opp.id
            lead.converted_account_id = account.id
    case = None
    if not opp.is_renewal:
        case = create_onboarding_case(db, ctx, account=account, opportunity=opp, contract=contract)
    else:
        account.status = "active" if account.status != "onboarding" else account.status
    audit(db, ctx, "opportunity.closed_won", "opportunity", opp.id,
          f"Closed won for {org.currency} {final_value}. Contract {contract.code}"
          + (f", onboarding {case.code}" if case else ""))
    msg = f"{opp.code} · {opp.name} closed won ({opp.currency} {final_value}). Client: {account.name}."
    for roles, label in (({"finance_executive"}, "finance"), ({"onboarding_executive"}, "onboarding")):
        notify_roles(db, ctx.org_id, roles, type="deal_closed", title="Deal closed won", message=msg,
                     entity_type="opportunity", entity_id=opp.id, event_key=f"deal_won:{opp.id}:{label}")
    notify(db, ctx.org_id, opp.owner_id, type="deal_closed", title="Deal closed won", message=msg,
           entity_type="opportunity", entity_id=opp.id, event_key=f"deal_won:{opp.id}:owner")
    return {"account_id": account.id, "contract_id": contract.id, "onboarding_case_id": case.id if case else None}


def close_lost(db: Session, ctx, opp: Opportunity, reason: str, comments: str) -> int:
    check_edit(ctx, opp)
    ctx.require("opps.close")
    if opp.stage in ("closed_won", "closed_lost") or opp.closed_at:
        raise Conflict("This opportunity is already closed.", code="already_closed")
    opp.stage = "closed_lost"
    opp.probability = 0
    opp.loss_reason = reason
    opp.loss_comments = comments
    opp.closed_at = utcnow()
    closed = (db.query(Task).filter(Task.organization_id == ctx.org_id, Task.opportunity_id == opp.id,
                                    Task.status.in_(("scheduled", "in_progress", "rescheduled", "overdue")))
              .update({Task.status: "cancelled", Task.status_reason: "Opportunity closed lost"},
                      synchronize_session=False))
    for p in db.query(Proposal).filter(Proposal.opportunity_id == opp.id,
                                       Proposal.status.in_(("draft", "pending_approval", "approved", "sent",
                                                            "revision_requested"))):
        p.status = "withdrawn"
    audit(db, ctx, "opportunity.closed_lost", "opportunity", opp.id,
          f"Closed lost ({reason}). {closed} open task(s) cancelled. Comments: {comments}")
    return closed


def _add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    import calendar
    day = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, day)


# ---------------------------------------------------------------- proposals
def _accepted_version(p: Proposal) -> ProposalVersion:
    num = p.accepted_version or p.current_version
    return next(v for v in p.versions if v.version_number == num)


def current_version(p: Proposal) -> ProposalVersion:
    return next(v for v in p.versions if v.version_number == p.current_version)


def _build_version(db, ctx, proposal: Proposal, number: int, data, currency: str, validity_days: int,
                   ) -> ProposalVersion:
    line = calculate_line(data.quantity, data.unit_price, data.discount, data.tax_rate)
    valid_until = data.valid_until or (utcnow().date() + timedelta(days=validity_days))
    if valid_until < utcnow().date():
        raise BusinessRuleError("Validity date cannot be in the past.")
    return ProposalVersion(organization_id=ctx.org_id, proposal_id=proposal.id, version_number=number,
                           service_description=data.service_description, quantity=data.quantity,
                           unit_price=data.unit_price, discount=line.discount, tax_rate=data.tax_rate,
                           gross_amount=line.gross_amount, tax_amount=line.tax_amount,
                           total_amount=line.line_total, currency=currency, payment_terms=data.payment_terms,
                           delivery_timeline=data.delivery_timeline, valid_until=valid_until,
                           change_note=getattr(data, "change_note", None), created_by_id=ctx.user_id,
                           created_at=utcnow())


def create_proposal(db: Session, ctx, opp: Opportunity, data) -> Proposal:
    check_edit(ctx, opp)
    if opp.stage in ("closed_won", "closed_lost"):
        raise BusinessRuleError("Proposals cannot be created for closed opportunities.")
    org = db.get(Organization, ctx.org_id)
    account = opp.account
    lead = db.get(Lead, opp.lead_id) if opp.lead_id else None
    client_name = data.client_name or (account.name if account else None) or \
        (lead.company_name or lead.name if lead else None)
    if not client_name:
        raise BusinessRuleError("Client name is required.")
    address = data.client_address or (", ".join(filter(None, [account.billing_address, account.billing_city,
                                                              account.billing_country])) if account else None)
    p = Proposal(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "proposal", "PR-"), title=data.title,
                 opportunity_id=opp.id, account_id=opp.account_id, client_name=client_name,
                 client_email=data.client_email or (account.email if account else (lead.email if lead else None)),
                 client_address=address, status="draft", current_version=1, created_by_id=ctx.user_id)
    db.add(p)
    db.flush()
    db.add(_build_version(db, ctx, p, 1, data, opp.currency, org.proposal_validity_days))
    _advance_to(opp, "proposal_preparation")
    audit(db, ctx, "proposal.created", "proposal", p.id, f"Proposal {p.code} v1 created")
    db.flush()
    db.refresh(p)
    return p


def revise_proposal(db: Session, ctx, p: Proposal, data) -> Proposal:
    if p.status in ("accepted", "withdrawn"):
        raise BusinessRuleError(f"A {p.status} proposal cannot be changed.")
    if p.status == "pending_approval":
        raise BusinessRuleError("The proposal is awaiting approval. Ask the approver to return it first.")
    check_edit(ctx, p.opportunity)
    org = db.get(Organization, ctx.org_id)
    if p.status == "draft" and not p.approved_at and not p.sent_at:
        # never approved: edit the working draft in place
        v = current_version(p)
        nv = _build_version(db, ctx, p, v.version_number, data, v.currency, org.proposal_validity_days)
        for f in ("service_description", "quantity", "unit_price", "discount", "tax_rate", "gross_amount",
                  "tax_amount", "total_amount", "payment_terms", "delivery_timeline", "valid_until", "change_note"):
            setattr(v, f, getattr(nv, f))
        audit(db, ctx, "proposal.draft_updated", "proposal", p.id, f"Draft v{v.version_number} updated")
    else:
        number = p.current_version + 1
        db.add(_build_version(db, ctx, p, number, data, current_version(p).currency, org.proposal_validity_days))
        p.current_version = number
        p.status = "draft"
        p.approved_at = None
        p.approved_by_id = None
        audit(db, ctx, "proposal.revised", "proposal", p.id,
              f"New version v{number} created (previous version preserved)")
    db.flush()
    db.refresh(p)
    return p


def submit_for_approval(db, ctx, p: Proposal):
    if p.status != "draft":
        raise BusinessRuleError("Only draft proposals can be submitted for approval.")
    if current_version(p).valid_until < utcnow().date():
        raise BusinessRuleError("The validity date has passed. Revise the proposal first.")
    p.status = "pending_approval"
    audit(db, ctx, "proposal.submitted", "proposal", p.id, f"v{p.current_version} submitted for approval")
    notify_roles(db, ctx.org_id, {"sales_manager", "org_admin"}, type="proposal_approval",
                 title="Proposal awaiting approval", message=f"{p.code} · {p.title} (v{p.current_version})",
                 entity_type="proposal", entity_id=p.id, event_key=f"proposal_submit:{p.id}:{p.current_version}")


def decide_approval(db, ctx, p: Proposal, approve: bool, note: str | None):
    if p.status != "pending_approval":
        raise BusinessRuleError("This proposal is not awaiting approval.")
    if approve:
        p.status = "approved"
        p.approved_by_id = ctx.user_id
        p.approved_at = utcnow()
        audit(db, ctx, "proposal.approved", "proposal", p.id, f"v{p.current_version} approved")
    else:
        if not note:
            raise BusinessRuleError("Explain why the proposal is returned.")
        p.status = "draft"
        audit(db, ctx, "proposal.returned", "proposal", p.id, f"Returned for changes: {note}")
    notify(db, ctx.org_id, p.created_by_id, type="proposal_approval",
           title="Proposal approved" if approve else "Proposal returned",
           message=f"{p.code} v{p.current_version} " + ("approved." if approve else f"returned: {note}"),
           entity_type="proposal", entity_id=p.id,
           event_key=f"proposal_decision:{p.id}:{p.current_version}:{'ok' if approve else 'no'}")


def mark_sent(db, ctx, p: Proposal):
    if p.status != "approved" or not p.approved_at:
        raise BusinessRuleError("A proposal must be approved before it can be sent to the client.")
    if current_version(p).valid_until < utcnow().date():
        raise BusinessRuleError("The proposal validity date has passed. Create a revised version.")
    p.status = "sent"
    p.sent_at = utcnow()
    _advance_to(p.opportunity, "proposal_sent")
    audit(db, ctx, "proposal.sent", "proposal", p.id, f"v{p.current_version} released to client")


def client_response(db, ctx, p: Proposal, response: str, note: str | None, by_client: bool):
    if p.status != "sent":
        raise BusinessRuleError("Only proposals that have been sent can receive a client response.")
    v = current_version(p)
    today = utcnow().date()
    if v.valid_until < today:
        p.status = "expired"
        audit(db, ctx, "proposal.expired", "proposal", p.id, "Expired before client response")
        db.commit()
        raise Conflict("This proposal has expired and can no longer be accepted.", code="proposal_expired")
    if not by_client and not note:
        raise BusinessRuleError("When recording a client's response on their behalf, add a note with the evidence "
                                "(e.g. signed copy, email reference).")
    p.responded_at = utcnow()
    p.client_response_note = note
    if response == "accept":
        p.status = "accepted"
        p.accepted_version = p.current_version
        _advance_to(p.opportunity, "awaiting_acceptance")
    elif response == "reject":
        p.status = "rejected"
    else:
        p.status = "revision_requested"
    who = "client" if by_client else f"{ctx.user.full_name} on behalf of client"
    audit(db, ctx, f"proposal.{p.status}", "proposal", p.id, f"v{p.current_version} {p.status} by {who}"
          + (f": {note}" if note else ""))
    notify(db, ctx.org_id, p.opportunity.owner_id, type="proposal_response",
           title=f"Proposal {p.status.replace('_', ' ')}", message=f"{p.code} · {p.title} – {p.client_name}",
           entity_type="proposal", entity_id=p.id, event_key=f"proposal_resp:{p.id}:{p.current_version}")
