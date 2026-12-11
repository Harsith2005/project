import re
from datetime import datetime
from decimal import Decimal

from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.schemas.common import Clean, ORM

PASSWORD_RULE = "Password must be at least 8 characters and include a letter and a number."


def check_password(v: str) -> str:
    if len(v) < 8 or not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError(PASSWORD_RULE)
    return v


Password = Annotated[str, Field(max_length=128), AfterValidator(check_password)]


class RegisterOrgIn(Clean):
    organization_name: str = Field(min_length=2, max_length=160)
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: Password
    industry: str | None = Field(None, max_length=120)
    timezone: str = "UTC"
    currency: str = Field("USD", min_length=3, max_length=3)



class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    organization_id: int | None = None


class RefreshIn(BaseModel):
    refresh_token: str


class SwitchOrgIn(BaseModel):
    organization_id: int


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10)
    password: Password


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: Password


class AcceptInviteIn(Clean):
    token: str
    full_name: str = Field(min_length=2, max_length=160)
    password: Password


class ProfileUpdateIn(Clean):
    full_name: str | None = Field(None, min_length=2, max_length=160)
    phone: str | None = Field(None, max_length=40)
    job_title: str | None = Field(None, max_length=120)
    theme: str | None = Field(None, pattern="^(light|dark)$")


class OrgBrief(ORM):
    id: int
    name: str
    slug: str
    currency: str | None = None


class MembershipOut(BaseModel):
    organization: OrgBrief
    role: str
    role_label: str


class MeOut(BaseModel):
    id: int
    email: str
    full_name: str
    phone: str | None
    job_title: str | None
    theme: str
    is_platform_admin: bool
    organization: OrgBrief | None
    role: str
    role_label: str
    permissions: list[str]
    client_account_id: int | None
    memberships: list[MembershipOut]


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class OrgSettingsOut(ORM):
    id: int
    name: str
    slug: str
    industry: str | None
    email: str | None
    phone: str | None
    address: str | None
    timezone: str
    currency: str
    business_day_start: str
    business_day_end: str
    working_days: str
    default_tax_rate: Decimal
    invoice_due_days: int
    proposal_validity_days: int
    lead_auto_assign: bool
    created_at: datetime


class OrgSettingsIn(Clean):
    name: str | None = Field(None, min_length=2, max_length=160)
    industry: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    timezone: str | None = None
    currency: str | None = Field(None, min_length=3, max_length=3)
    business_day_start: str | None = Field(None, pattern=r"^\d{2}:\d{2}$")
    business_day_end: str | None = Field(None, pattern=r"^\d{2}:\d{2}$")
    working_days: str | None = Field(None, pattern=r"^[0-6](,[0-6])*$")
    default_tax_rate: Decimal | None = Field(None, ge=0, le=100)
    invoice_due_days: int | None = Field(None, ge=0, le=365)
    proposal_validity_days: int | None = Field(None, ge=1, le=365)
    lead_auto_assign: bool | None = None
