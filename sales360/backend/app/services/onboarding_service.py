from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.models import OnboardingActivity, OnboardingCase
from app.services.common import audit, next_code
from app.services.notifications import notify
from app.services.team_service import least_loaded
from app.utils.timeutils import utcnow

# key, name, mandatory, due offset (days)
DEFAULT_CHECKLIST = [
    ("welcome", "Welcome communication", True, 1),
    ("client_info", "Client information collection", True, 3),
    ("documents", "Document verification", True, 5),
    ("contract", "Contract verification", True, 5),
    ("billing", "Billing information verification", True, 6),
    ("payment", "Payment verification (where applicable)", False, 7),
    ("kickoff", "Service kickoff scheduling", True, 10),
    ("confirmation", "Client confirmation", True, 12),
]

ACTIVITY_STATUSES = {"pending", "in_progress", "completed", "blocked", "not_applicable"}


def create_onboarding_case(db: Session, ctx, *, account, opportunity, contract) -> OnboardingCase:
    existing = db.query(OnboardingCase).filter_by(opportunity_id=opportunity.id).first()
    if existing:
        return existing
    owner = least_loaded(db, ctx.org_id, {"onboarding_executive"}) or account.account_manager_id or ctx.user_id
    case = OnboardingCase(organization_id=ctx.org_id, code=next_code(db, ctx.org_id, "onboarding", "ON-"),
                          account_id=account.id, opportunity_id=opportunity.id, contract_id=contract.id,
                          owner_id=owner, status="in_progress")
    db.add(case)
    db.flush()
    today = utcnow().date()
    for i, (key, name, mandatory, offset) in enumerate(DEFAULT_CHECKLIST):
        db.add(OnboardingActivity(organization_id=ctx.org_id, case_id=case.id, key=key, name=name,
                                  is_mandatory=mandatory, sort_order=i, responsible_id=owner,
                                  due_date=today + timedelta(days=offset), status="pending"))
    audit(db, ctx, "onboarding.created", "onboarding", case.id, f"Onboarding {case.code} created for {account.name}")
    notify(db, ctx.org_id, owner, type="onboarding_task", title="New onboarding case",
           message=f"{case.code} · {account.name} – 8 onboarding activities assigned to you.",
           entity_type="onboarding", entity_id=case.id, event_key=f"onboarding_created:{case.id}:{owner}")
    return case


def update_activity(db: Session, ctx, act: OnboardingActivity, data: dict) -> None:
    case = act.case
    if case.status != "in_progress":
        raise BusinessRuleError("This onboarding case is closed.")
    status = data.get("status")
    if status:
        if status not in ACTIVITY_STATUSES:
            raise BusinessRuleError("Invalid activity status.")
        if status == "not_applicable" and act.is_mandatory:
            raise BusinessRuleError("Mandatory activities cannot be marked Not Applicable.")
        if status == "blocked" and not (data.get("comments") or act.comments):
            raise BusinessRuleError("Add a comment explaining why the activity is blocked.")
        if status == "completed":
            act.completed_at = utcnow()
        elif act.status == "completed":
            act.completed_at = None
    if data.get("responsible_id") and data["responsible_id"] != act.responsible_id:
        from app.services.common import ensure_member
        ensure_member(db, ctx.org_id, data["responsible_id"], label="Responsible employee")
        notify(db, ctx.org_id, data["responsible_id"], type="onboarding_task", title="Onboarding activity assigned",
               message=f"{case.code} · {act.name}", entity_type="onboarding", entity_id=case.id,
               event_key=f"onb_act:{act.id}:{data['responsible_id']}")
    for k, v in data.items():
        if v is not None or k == "comments":
            setattr(act, k, v)
    audit(db, ctx, "onboarding.activity_updated", "onboarding", case.id,
          f"'{act.name}' → {act.status}" + (f": {act.comments}" if act.comments else ""))


def complete_case(db: Session, ctx, case: OnboardingCase) -> None:
    if case.status != "in_progress":
        raise BusinessRuleError("This onboarding case is not in progress.")
    pending = [a.name for a in case.activities if a.is_mandatory and a.status != "completed"]
    if pending:
        raise BusinessRuleError("Onboarding cannot be completed until all mandatory activities are completed: "
                                + ", ".join(pending), details={"pending": pending})
    case.status = "completed"
    case.completed_at = utcnow()
    if case.account.status == "onboarding":
        case.account.status = "active"
    audit(db, ctx, "onboarding.completed", "onboarding", case.id, f"Onboarding {case.code} completed; client active")
    notify(db, ctx.org_id, case.account.account_manager_id, type="onboarding_task", title="Onboarding completed",
           message=f"{case.account.name} is now an active client.", entity_type="account",
           entity_id=case.account_id, event_key=f"onboarding_done:{case.id}")
