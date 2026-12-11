from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import EmailStr, Field, model_validator

from app.schemas.common import AccountBrief, Clean, MoneyIn, MoneyOut, ORM, UserBrief

LeadSource = Literal["website", "referral", "social_media", "email", "campaign", "manual", "csv_import"]
LeadStatus = Literal["new", "assigned", "attempting_contact", "qualified", "nurturing", "disqualified", "converted"]
Priority = Literal["low", "medium", "high", "urgent"]
CustomerType = Literal["individual", "business"]
Stage = Literal["requirement_analysis", "proposal_preparation", "proposal_sent", "negotiation",
                "awaiting_acceptance", "closed_won", "closed_lost"]


# ---------------- Leads ----------------
class LeadBase(Clean):
    name: str = Field(min_length=2, max_length=160)
    company_name: str | None = Field(None, max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=40, pattern=r"^[+0-9 ()\-.]{6,40}$")
    customer_type: CustomerType = "business"
    source: LeadSource = "manual"
    interested_service: str | None = Field(None, max_length=160)
    estimated_budget: MoneyIn | None = None
    requirement: str | None = Field(None, max_length=5000)
    priority: Priority = "medium"


class LeadCreate(LeadBase):
    assigned_to_id: int | None = None

    @model_validator(mode="after")
    def _contact(self):
        if not self.email and not self.phone:
            raise ValueError("Provide at least an email or a phone number.")
        return self


class LeadUpdate(Clean):
    name: str | None = Field(None, min_length=2, max_length=160)
    company_name: str | None = Field(None, max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=40, pattern=r"^[+0-9 ()\-.]{6,40}$")
    customer_type: CustomerType | None = None
    source: LeadSource | None = None
    interested_service: str | None = Field(None, max_length=160)
    estimated_budget: MoneyIn | None = None
    requirement: str | None = Field(None, max_length=5000)
    priority: Priority | None = None


class LeadStatusIn(Clean):
    status: LeadStatus
    reason: str | None = Field(None, max_length=2000)


class LeadAssignIn(Clean):
    user_id: int
    reason: str | None = Field(None, max_length=1000)


class LeadConvertIn(Clean):
    opportunity_name: str = Field(min_length=2, max_length=200)
    value: MoneyIn
    expected_close_date: date | None = None
    probability: int = Field(20, ge=0, le=100)
    account_name: str | None = Field(None, max_length=160)
    existing_account_id: int | None = None


class LeadOut(ORM):
    id: int
    code: str
    name: str
    company_name: str | None
    email: str | None
    phone: str | None
    customer_type: str
    source: str
    interested_service: str | None
    estimated_budget: MoneyOut | None
    requirement: str | None
    priority: str
    status: str
    assigned_to: UserBrief | None
    disqualification_reason: str | None
    converted_at: datetime | None
    converted_account_id: int | None
    converted_opportunity_id: int | None
    created_at: datetime
    updated_at: datetime


# ---------------- Accounts / contacts ----------------
class AccountIn(Clean):
    name: str = Field(min_length=2, max_length=160)
    account_type: Literal["individual", "company"] = "company"
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=40)
    website: str | None = Field(None, max_length=255)
    industry: str | None = Field(None, max_length=120)
    billing_address: str | None = Field(None, max_length=1000)
    billing_city: str | None = Field(None, max_length=80)
    billing_state: str | None = Field(None, max_length=80)
    billing_postal_code: str | None = Field(None, max_length=20)
    billing_country: str | None = Field(None, max_length=80)
    tax_id: str | None = Field(None, max_length=40)
    account_manager_id: int | None = None
    notes: str | None = Field(None, max_length=5000)


class AccountUpdate(AccountIn):
    name: str | None = Field(None, min_length=2, max_length=160)
    account_type: Literal["individual", "company"] | None = None
    status: Literal["prospect", "onboarding", "active", "at_risk", "inactive"] | None = None
    health_score: int | None = Field(None, ge=0, le=100)


class AccountOut(ORM):
    id: int
    code: str
    name: str
    account_type: str
    email: str | None
    phone: str | None
    website: str | None
    industry: str | None
    billing_address: str | None
    billing_city: str | None
    billing_state: str | None
    billing_postal_code: str | None
    billing_country: str | None
    tax_id: str | None
    account_manager: UserBrief | None
    status: str
    health_score: int
    notes: str | None
    offboarded_at: datetime | None
    offboarding_reason: str | None
    created_at: datetime


class ContactIn(Clean):
    account_id: int | None = None
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str | None = Field(None, max_length=80)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=40)
    job_title: str | None = Field(None, max_length=120)
    is_primary: bool = False
    notes: str | None = Field(None, max_length=2000)


class ContactUpdate(ContactIn):
    first_name: str | None = Field(None, min_length=1, max_length=80)
    is_primary: bool | None = None


class ContactOut(ORM):
    id: int
    account_id: int | None
    account: AccountBrief | None
    first_name: str
    last_name: str | None
    email: str | None
    phone: str | None
    job_title: str | None
    is_primary: bool
    notes: str | None
    created_at: datetime


class ContractIn(Clean):
    account_id: int
    title: str = Field(min_length=2, max_length=200)
    start_date: date
    end_date: date
    value: MoneyIn
    currency: str | None = Field(None, min_length=3, max_length=3)
    scope: str | None = Field(None, max_length=5000)

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date <= self.start_date:
            raise ValueError("Contract end date must be after the start date.")
        return self


class ContractOut(ORM):
    id: int
    code: str
    title: str
    account: AccountBrief
    opportunity_id: int | None
    start_date: date
    end_date: date
    value: MoneyOut
    currency: str
    scope: str | None
    status: str
    renewed_from_id: int | None
    renewal_opportunity_id: int | None
    terminated_at: datetime | None
    termination_reason: str | None
    created_at: datetime


# ---------------- Opportunities ----------------
class OpportunityIn(Clean):
    name: str = Field(min_length=2, max_length=200)
    lead_id: int | None = None
    account_id: int | None = None
    value: MoneyIn
    currency: str | None = Field(None, min_length=3, max_length=3)
    expected_close_date: date | None = None
    owner_id: int | None = None
    probability: int = Field(10, ge=0, le=100)
    notes: str | None = Field(None, max_length=5000)


class OpportunityUpdate(Clean):
    name: str | None = Field(None, min_length=2, max_length=200)
    account_id: int | None = None
    value: MoneyIn | None = None
    currency: str | None = Field(None, min_length=3, max_length=3)
    expected_close_date: date | None = None
    owner_id: int | None = None
    probability: int | None = Field(None, ge=0, le=100)
    notes: str | None = Field(None, max_length=5000)


class StageIn(Clean):
    stage: Stage
    note: str | None = Field(None, max_length=1000)


class CloseWonIn(Clean):
    proposal_id: int
    final_value: MoneyIn
    closure_date: date | None = None
    contract_months: int = Field(12, ge=1, le=120)
    contract_start_date: date | None = None


class CloseLostIn(Clean):
    loss_reason: Literal["price", "competitor", "no_budget", "no_decision", "timing", "requirements_mismatch",
                         "unresponsive", "other"]
    comments: str = Field(min_length=3, max_length=2000)


class OpportunityOut(ORM):
    id: int
    code: str
    name: str
    lead_id: int | None
    account: AccountBrief | None
    value: MoneyOut
    currency: str
    expected_close_date: date | None
    owner: UserBrief | None
    probability: int
    stage: str
    notes: str | None
    is_renewal: bool
    closed_at: datetime | None
    final_value: MoneyOut | None
    loss_reason: str | None
    loss_comments: str | None
    created_at: datetime
    updated_at: datetime


# ---------------- Tasks / follow-ups ----------------
TaskStatus = Literal["scheduled", "in_progress", "completed", "rescheduled", "cancelled", "overdue"]


class TaskIn(Clean):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(None, max_length=5000)
    task_type: Literal["follow_up", "call", "meeting", "email", "general", "renewal", "onboarding"] = "follow_up"
    lead_id: int | None = None
    account_id: int | None = None
    opportunity_id: int | None = None
    assigned_to_id: int | None = None
    due_date: date
    due_time: time | None = None
    priority: Priority = "medium"


class TaskUpdate(Clean):
    title: str | None = Field(None, min_length=2, max_length=200)
    description: str | None = Field(None, max_length=5000)
    priority: Priority | None = None


class TaskStatusIn(Clean):
    status: Literal["in_progress", "completed", "cancelled"]
    outcome_notes: str | None = Field(None, max_length=5000)
    reason: str | None = Field(None, max_length=2000)


class TaskRescheduleIn(Clean):
    due_date: date
    due_time: time | None = None
    reason: str = Field(min_length=3, max_length=2000)


class TaskReassignIn(Clean):
    user_id: int
    reason: str | None = Field(None, max_length=1000)


class TaskOut(ORM):
    id: int
    code: str
    title: str
    description: str | None
    task_type: str
    lead_id: int | None
    account_id: int | None
    opportunity_id: int | None
    contract_id: int | None
    assigned_to: UserBrief | None
    due_date: date
    due_time: time | None
    priority: str
    status: str
    outcome_notes: str | None
    status_reason: str | None
    completed_at: datetime | None
    created_at: datetime


# ---------------- Communications ----------------
class CommunicationIn(Clean):
    channel: Literal["email", "call", "meeting", "note", "client_message"]
    direction: Literal["inbound", "outbound", "internal"] = "outbound"
    subject: str | None = Field(None, max_length=255)
    body: str = Field(min_length=1, max_length=20000)
    recipient: str | None = Field(None, max_length=255)
    occurred_at: datetime | None = None
    lead_id: int | None = None
    account_id: int | None = None
    contact_id: int | None = None
    opportunity_id: int | None = None
    send_email: bool = False  # actually dispatch through the configured provider

    @model_validator(mode="after")
    def _target(self):
        if not self.lead_id and not self.account_id:
            raise ValueError("Link the communication to a lead or a client account.")
        if self.send_email and self.channel != "email":
            raise ValueError("Only email communications can be sent.")
        if self.send_email and not self.recipient:
            raise ValueError("A recipient email is required to send.")
        return self


class CommunicationOut(ORM):
    id: int
    code: str
    channel: str
    direction: str
    subject: str | None
    body: str
    sender: str | None
    recipient: str | None
    occurred_at: datetime
    delivery_status: str
    delivery_detail: str | None
    is_internal: bool
    lead_id: int | None
    account_id: int | None
    contact_id: int | None
    opportunity_id: int | None
    created_by: UserBrief | None
    created_at: datetime


# ---------------- Proposals ----------------
class ProposalContent(Clean):
    service_description: str = Field(min_length=3, max_length=10000)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    unit_price: MoneyIn
    discount: MoneyIn = Decimal("0")
    tax_rate: Decimal = Field(Decimal("0"), ge=0, le=100, max_digits=5, decimal_places=2)
    payment_terms: str | None = Field(None, max_length=2000)
    delivery_timeline: str | None = Field(None, max_length=200)
    valid_until: date | None = None


class ProposalCreate(ProposalContent):
    opportunity_id: int
    title: str = Field(min_length=2, max_length=200)
    client_name: str | None = Field(None, max_length=160)
    client_email: EmailStr | None = None
    client_address: str | None = Field(None, max_length=1000)


class ProposalRevise(ProposalContent):
    change_note: str | None = Field(None, max_length=2000)


class ClientResponseIn(Clean):
    response: Literal["accept", "reject", "request_revision"]
    note: str | None = Field(None, max_length=2000)


class ProposalVersionOut(ORM):
    id: int
    version_number: int
    service_description: str
    quantity: Decimal
    unit_price: MoneyOut
    discount: MoneyOut
    tax_rate: Decimal
    gross_amount: MoneyOut
    tax_amount: MoneyOut
    total_amount: MoneyOut
    currency: str
    payment_terms: str | None
    delivery_timeline: str | None
    valid_until: date
    change_note: str | None
    created_at: datetime
