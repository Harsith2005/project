from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, Time,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.utils.timeutils import utcnow
from app.database.base import Base, Money, OrgMixin, Qty, TimestampMixin


class Lead(TimestampMixin, OrgMixin, Base):
    __tablename__ = "leads"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_lead_org_code"),
        Index("ix_lead_org_email", "organization_id", "email"),
        Index("ix_lead_org_phone", "organization_id", "phone"),
        Index("ix_lead_org_status", "organization_id", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    company_name: Mapped[str | None] = mapped_column(String(160))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40))
    customer_type: Mapped[str] = mapped_column(String(20), default="business", nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    interested_service: Mapped[str | None] = mapped_column(String(160))
    estimated_budget: Mapped[Decimal | None] = mapped_column(Money)
    requirement: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(10), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="new", nullable=False)
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    disqualification_reason: Mapped[str | None] = mapped_column(Text)
    converted_at: Mapped[datetime | None] = mapped_column(DateTime)
    converted_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    converted_opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL",
                                                                            use_alter=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    assigned_to = relationship("User", foreign_keys=[assigned_to_id], lazy="joined")


class Account(TimestampMixin, OrgMixin, Base):
    """Client account (individual or company)."""
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_account_org_code"),
                      Index("ix_account_org_name", "organization_id", "name"))
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    account_type: Mapped[str] = mapped_column(String(20), default="company", nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40))
    website: Mapped[str | None] = mapped_column(String(255))
    industry: Mapped[str | None] = mapped_column(String(120))
    billing_address: Mapped[str | None] = mapped_column(Text)
    billing_city: Mapped[str | None] = mapped_column(String(80))
    billing_state: Mapped[str | None] = mapped_column(String(80))
    billing_postal_code: Mapped[str | None] = mapped_column(String(20))
    billing_country: Mapped[str | None] = mapped_column(String(80))
    tax_id: Mapped[str | None] = mapped_column(String(40))
    account_manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="prospect", nullable=False, index=True)
    health_score: Mapped[int] = mapped_column(default=70, nullable=False)
    source_lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL", use_alter=True))
    notes: Mapped[str | None] = mapped_column(Text)
    offboarded_at: Mapped[datetime | None] = mapped_column(DateTime)
    offboarding_reason: Mapped[str | None] = mapped_column(Text)

    account_manager = relationship("User", foreign_keys=[account_manager_id], lazy="joined")
    contacts = relationship("Contact", back_populates="account", cascade="all, delete-orphan")


class Contact(TimestampMixin, OrgMixin, Base):
    __tablename__ = "contacts"
    __table_args__ = (Index("ix_contact_org_email", "organization_id", "email"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    first_name: Mapped[str] = mapped_column(String(80), nullable=False)
    last_name: Mapped[str | None] = mapped_column(String(80))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40))
    job_title: Mapped[str | None] = mapped_column(String(120))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    account = relationship("Account", back_populates="contacts")


class Opportunity(TimestampMixin, OrgMixin, Base):
    __tablename__ = "opportunities"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_opp_org_code"),
                      Index("ix_opp_org_stage", "organization_id", "stage"))
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"), index=True)
    value: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    expected_close_date: Mapped[date | None] = mapped_column(Date)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    probability: Mapped[int] = mapped_column(default=10, nullable=False)
    stage: Mapped[str] = mapped_column(String(30), default="requirement_analysis", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    is_renewal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    renewal_of_contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id", ondelete="SET NULL",
                                                                          use_alter=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    final_value: Mapped[Decimal | None] = mapped_column(Money)
    loss_reason: Mapped[str | None] = mapped_column(String(80))
    loss_comments: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    owner = relationship("User", foreign_keys=[owner_id], lazy="joined")
    account = relationship("Account", foreign_keys=[account_id], lazy="joined")
    lead = relationship("Lead", foreign_keys=[lead_id])


class Proposal(TimestampMixin, OrgMixin, Base):
    __tablename__ = "proposals"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_proposal_org_code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False,
                                                index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"), index=True)
    client_name: Mapped[str] = mapped_column(String(160), nullable=False)
    client_email: Mapped[str | None] = mapped_column(String(255))
    client_address: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False, index=True)
    current_version: Mapped[int] = mapped_column(default=1, nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime)
    client_response_note: Mapped[str | None] = mapped_column(Text)
    accepted_version: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    versions = relationship("ProposalVersion", back_populates="proposal", cascade="all, delete-orphan",
                            order_by="ProposalVersion.version_number")
    opportunity = relationship("Opportunity", lazy="joined")


class ProposalVersion(OrgMixin, Base):
    __tablename__ = "proposal_versions"
    __table_args__ = (UniqueConstraint("proposal_id", "version_number", name="uq_proposal_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    service_description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Qty, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    discount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"), nullable=False)
    gross_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    payment_terms: Mapped[str | None] = mapped_column(Text)
    delivery_timeline: Mapped[str | None] = mapped_column(String(200))
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    change_note: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    proposal = relationship("Proposal", back_populates="versions")


class Contract(TimestampMixin, OrgMixin, Base):
    __tablename__ = "contracts"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_contract_org_code"),
                      Index("ix_contract_org_end", "organization_id", "end_date"))
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"))
    proposal_id: Mapped[int | None] = mapped_column(ForeignKey("proposals.id", ondelete="SET NULL"))
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    value: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    scope: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False, index=True)
    renewed_from_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id", ondelete="SET NULL"))
    renewal_opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"))
    terminated_at: Mapped[datetime | None] = mapped_column(DateTime)
    termination_reason: Mapped[str | None] = mapped_column(Text)
    account = relationship("Account", lazy="joined")


class Task(TimestampMixin, OrgMixin, Base):
    """Follow-ups and other actionable tasks."""
    __tablename__ = "tasks"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_task_org_code"),
                      Index("ix_task_org_status_due", "organization_id", "status", "due_date"))
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    task_type: Mapped[str] = mapped_column(String(20), default="follow_up", nullable=False)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id", ondelete="CASCADE"))
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_time: Mapped[time | None] = mapped_column(Time)
    priority: Mapped[str] = mapped_column(String(10), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="scheduled", nullable=False)
    outcome_notes: Mapped[str | None] = mapped_column(Text)
    status_reason: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    assigned_to = relationship("User", foreign_keys=[assigned_to_id], lazy="joined")


class Communication(TimestampMixin, OrgMixin, Base):
    __tablename__ = "communications"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_comm_org_code"),
                      Index("ix_comm_org_occurred", "organization_id", "occurred_at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)  # email/call/meeting/note/client_message
    direction: Mapped[str] = mapped_column(String(10), default="outbound", nullable=False)
    subject: Mapped[str | None] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    sender: Mapped[str | None] = mapped_column(String(255))
    recipient: Mapped[str | None] = mapped_column(String(255))
    occurred_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(20), default="logged", nullable=False)
    delivery_detail: Mapped[str | None] = mapped_column(String(255))
    is_internal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_by = relationship("User", foreign_keys=[created_by_id], lazy="joined")

