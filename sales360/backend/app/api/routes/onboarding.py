from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy.orm import Session

from app.api.deps import Ctx, PageParams, require
from app.database.session import get_db
from app.models import Account, OnboardingActivity, OnboardingCase
from app.schemas.common import Clean
from app.services import onboarding_service as svc
from app.services.common import apply_sort, get_scoped, history, paginate, scoped
from app.services.common import user_brief

router = APIRouter(prefix="/onboarding", tags=["Onboarding"])


class ActivityUpdate(Clean):
    status: Literal["pending", "in_progress", "completed", "blocked", "not_applicable"] | None = None
    comments: str | None = Field(None, max_length=2000)
    responsible_id: int | None = None
    due_date: date | None = None


def case_out(c: OnboardingCase, detail=False) -> dict:
    acts = c.activities
    mandatory = [a for a in acts if a.is_mandatory]
    out = {
        "id": c.id, "code": c.code, "status": c.status, "account": {"id": c.account.id, "name": c.account.name,
                                                                     "code": c.account.code},
        "opportunity_id": c.opportunity_id, "contract_id": c.contract_id, "owner": user_brief(c.owner),
        "created_at": c.created_at, "completed_at": c.completed_at,
        "progress": round(100 * sum(a.status in ("completed", "not_applicable") for a in acts) / len(acts)) if acts else 0,
        "mandatory_remaining": sum(a.status != "completed" for a in mandatory),
        "blocked": sum(a.status == "blocked" for a in acts),
    }
    if detail:
        out["activities"] = [{
            "id": a.id, "key": a.key, "name": a.name, "is_mandatory": a.is_mandatory, "status": a.status,
            "responsible": user_brief(a.responsible), "due_date": a.due_date, "comments": a.comments,
            "completed_at": a.completed_at} for a in acts]
    return out


@router.get("")
def list_cases(p: PageParams = Depends(), status: str | None = None, ctx: Ctx = Depends(require("onboarding.view")),
               db: Session = Depends(get_db)):
    q = scoped(db, OnboardingCase, ctx.org_id)
    if status:
        q = q.filter(OnboardingCase.status == status)
    if p.search:
        q = q.join(Account, Account.id == OnboardingCase.account_id).filter(Account.name.ilike(f"%{p.search}%"))
    page = paginate(apply_sort(q, OnboardingCase, p.sort, {"created_at", "status"}), p.page, p.page_size)
    page["items"] = [case_out(c) for c in page["items"]]
    return page


@router.get("/{case_id}")
def get_case(case_id: int, ctx: Ctx = Depends(require("onboarding.view")), db: Session = Depends(get_db)):
    c = get_scoped(db, OnboardingCase, case_id, ctx.org_id, "Onboarding case")
    out = case_out(c, detail=True)
    out["history"] = history(db, ctx.org_id, "onboarding", case_id)
    return out


@router.patch("/{case_id}/activities/{activity_id}")
def update_activity(case_id: int, activity_id: int, data: ActivityUpdate,
                    ctx: Ctx = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    c = get_scoped(db, OnboardingCase, case_id, ctx.org_id, "Onboarding case")
    act = get_scoped(db, OnboardingActivity, activity_id, ctx.org_id, "Activity")
    if act.case_id != c.id:
        from app.core.errors import NotFound
        raise NotFound("Activity")
    svc.update_activity(db, ctx, act, data.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(c)
    return case_out(c, detail=True)


@router.post("/{case_id}/complete")
def complete(case_id: int, ctx: Ctx = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    c = get_scoped(db, OnboardingCase, case_id, ctx.org_id, "Onboarding case")
    svc.complete_case(db, ctx, c)
    db.commit()
    db.refresh(c)
    return case_out(c, detail=True)
