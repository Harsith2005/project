"""Role and permission catalogue.

This is the single source of truth. On startup it is synchronised into the
`roles`, `permissions` and `role_permissions` tables so administrators can
inspect it through the API. Permission checks always run on the backend.
"""

PERMISSIONS: dict[str, str] = {
    "platform.admin": "Manage all organizations on the platform",
    "org.manage": "Manage organization profile and settings",
    "subscription.manage": "Manage subscription plan",
    "audit.view": "View audit logs",
    "users.view": "View team members",
    "users.manage": "Invite, edit, deactivate team members",
    "leads.view_all": "View all leads in the organization",
    "leads.view_own": "View leads assigned to self",
    "leads.create": "Create leads",
    "leads.update": "Update leads",
    "leads.assign": "Assign and reassign leads",
    "leads.delete": "Delete leads",
    "leads.import": "Import leads from CSV",
    "leads.export": "Export leads to CSV",
    "tasks.view_all": "View all follow-ups/tasks",
    "tasks.manage": "Create and update own follow-ups/tasks",
    "tasks.assign": "Assign or reassign tasks to others",
    "opps.view": "View opportunities and pipeline",
    "opps.manage": "Create and update opportunities, move stages",
    "opps.close": "Close opportunities as won/lost",
    "comms.view": "View communication history",
    "comms.create": "Log communications",
    "comms.internal": "View and write internal notes",
    "proposals.view": "View proposals",
    "proposals.manage": "Create and edit proposals",
    "proposals.approve": "Approve proposals",
    "clients.view": "View client accounts and contacts",
    "clients.manage": "Manage client accounts and contacts",
    "contracts.manage": "Manage contracts, renewals and offboarding",
    "onboarding.view": "View onboarding cases",
    "onboarding.manage": "Update onboarding activities",
    "services.view": "View service work items",
    "services.manage": "Manage service work items",
    "services.approve": "Review/approve service work and out-of-scope changes",
    "tickets.view": "View support tickets",
    "tickets.manage": "Work on support tickets",
    "tickets.assign": "Assign/escalate support tickets",
    "invoices.view": "View invoices",
    "invoices.manage": "Create and edit draft invoices, credit notes",
    "invoices.approve": "Approve and issue invoices",
    "payments.view": "View payments",
    "payments.manage": "Record and confirm payments, request refunds",
    "refunds.approve": "Approve refunds",
    "reports.view": "View reports and analytics",
    "reports.export": "Export reports to CSV",
    "portal.access": "Client portal access",
}

ALL = set(PERMISSIONS)
VIEW_ALL = {p for p in PERMISSIONS if p.endswith(".view") or p.endswith(".view_all")}

ROLES: dict[str, dict] = {
    "platform_super_admin": {"label": "Platform Super Admin", "perms": ALL},
    "org_admin": {"label": "Organization Admin", "perms": ALL - {"platform.admin", "portal.access"}},
    "sales_manager": {"label": "Sales Manager", "perms": {
        "users.view", "leads.view_all", "leads.create", "leads.update", "leads.assign", "leads.delete",
        "leads.import", "leads.export", "tasks.view_all", "tasks.manage", "tasks.assign",
        "opps.view", "opps.manage", "opps.close", "comms.view", "comms.create", "comms.internal",
        "proposals.view", "proposals.manage", "proposals.approve", "clients.view", "clients.manage",
        "onboarding.view", "services.view", "tickets.view", "invoices.view", "payments.view",
        "reports.view", "reports.export",
    }},
    "sales_executive": {"label": "Sales Executive", "perms": {
        "users.view", "leads.view_own", "leads.create", "leads.update", "tasks.manage",
        "opps.view", "opps.manage", "opps.close", "comms.view", "comms.create", "comms.internal",
        "proposals.view", "proposals.manage", "clients.view",
    }},
    "onboarding_executive": {"label": "Onboarding Executive", "perms": {
        "users.view", "onboarding.view", "onboarding.manage", "clients.view", "tasks.manage",
        "comms.view", "comms.create", "comms.internal", "services.view",
    }},
    "account_manager": {"label": "Account Manager", "perms": {
        "users.view", "clients.view", "clients.manage", "contracts.manage", "opps.view", "opps.manage",
        "opps.close", "proposals.view", "proposals.manage", "comms.view", "comms.create", "comms.internal",
        "tasks.manage", "onboarding.view", "services.view", "tickets.view", "invoices.view",
        "payments.view", "reports.view",
    }},
    "service_executive": {"label": "Service Executive", "perms": {
        "users.view", "services.view", "services.manage", "clients.view", "tasks.manage",
        "comms.view", "comms.create", "comms.internal",
    }},
    "support_executive": {"label": "Support Executive", "perms": {
        "users.view", "tickets.view", "tickets.manage", "clients.view", "comms.view", "comms.create",
        "comms.internal", "tasks.manage",
    }},
    "finance_executive": {"label": "Finance Executive", "perms": {
        "users.view", "invoices.view", "invoices.manage", "payments.view", "payments.manage",
        "clients.view", "reports.view", "reports.export", "comms.view", "comms.create", "tasks.manage",
    }},
    "management": {"label": "Management", "perms": VIEW_ALL | {
        "reports.view", "reports.export", "invoices.approve", "refunds.approve", "proposals.approve",
        "services.approve", "audit.view", "comms.internal", "leads.export",
    } - {"portal.access"}},
    "client": {"label": "Client", "perms": {"portal.access"}},
}

# Roles allowed to receive sales work (lead auto-assignment)
SALES_ASSIGNABLE_ROLES = {"sales_executive", "sales_manager"}
SUPPORT_ASSIGNABLE_ROLES = {"support_executive"}
EMPLOYEE_ROLES = set(ROLES) - {"client", "platform_super_admin"}


def role_has(role_key: str, perm: str) -> bool:
    role = ROLES.get(role_key)
    return bool(role and perm in role["perms"])
