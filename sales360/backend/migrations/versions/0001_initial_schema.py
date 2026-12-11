"""Initial Sales360 schema (baseline).

Creates the baseline tables from the SQLAlchemy models, restricted to the explicit
table list below so that tables added in later revisions are NOT created here.
Future schema changes: edit the models, then
    alembic revision --autogenerate -m "describe change"
    alembic upgrade head

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-10
"""
from alembic import op

from app.database.base import Base
import app.models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

BASELINE_TABLES = [
    "organizations", "subscriptions", "roles", "permissions", "role_permissions", "users",
    "accounts", "organization_memberships", "invitations", "password_reset_tokens", "sequences", "audit_logs",
    "notifications", "attachments", "leads", "contacts", "opportunities", "proposals", "proposal_versions",
    "contracts", "tasks", "communications", "onboarding_cases", "onboarding_activities", "service_work_items",
    "support_tickets", "ticket_messages", "invoices", "invoice_items", "payments", "refunds", "credit_notes",
]


def upgrade() -> None:
    bind = op.get_bind()
    tables = [Base.metadata.tables[name] for name in BASELINE_TABLES]
    Base.metadata.create_all(bind=bind, tables=tables)


def downgrade() -> None:
    bind = op.get_bind()
    tables = [Base.metadata.tables[name] for name in BASELINE_TABLES]
    Base.metadata.drop_all(bind=bind, tables=tables)
