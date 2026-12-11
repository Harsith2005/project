# Implementation status

Legend: ✅ implemented · ⚠️ implemented with a documented simplification · ⏳ not implemented yet

## Phase 1 — Foundation
| Item | Status | Notes |
|---|---|---|
| FastAPI + Vite/React/Tailwind projects | ✅ | |
| SQLite via SQLAlchemy 2, FK enforcement, timestamps | ✅ | `PRAGMA foreign_keys=ON`, WAL mode |
| Alembic migrations | ⚠️ | Baseline revision `0001` built from the models; use autogenerate for later changes |
| Models (all 27 requested + Invitation, PasswordResetToken, Sequence, Attachment, Notification, TicketMessage…) | ✅ | Money stored as exact 2-dp decimals |
| Organization registration, user registration (invite / direct), login, logout, refresh | ✅ | |
| Password hashing (bcrypt), JWT access + refresh tokens | ✅ | |
| Forgot / reset password | ✅ | Reset link emailed via provider; shown in dev mode only |
| RBAC (11 roles, 46 permissions) enforced in backend dependencies | ✅ | Catalogue in `core/permissions.py`, mirrored to `roles`/`permissions` tables |
| Tenant isolation + cross-tenant reference validation | ✅ | Tested |
| Organization switcher / multiple workspaces per user | ✅ | |

## Phase 2 — Layout, dashboard, leads, follow-ups
| Item | Status | Notes |
|---|---|---|
| Sidebar (collapsible), top bar (search, quick-create, notifications, help, theme, profile, org switcher) | ✅ | Ctrl/⌘+K focuses search |
| Light / dark mode, responsive layout, toasts, skeletons, empty/error states, confirmation dialogs | ✅ | |
| Dashboard: 12 KPIs, conversion funnel, monthly sales, pipeline, revenue trend, activity, follow-ups, notifications, team performance | ✅ | All from live queries; sections respect permissions |
| Leads CRUD, validation, duplicate detection, unique IDs, history, disqualification reason, CSV import/export | ✅ | |
| Manual / automatic (workload) assignment, unassigned queue, reassignment with reason | ✅ | |
| Follow-ups: list, calendar, upcoming/overdue, reminders, history, reassignment, rescheduling | ✅ | Outcome notes / reasons enforced |

## Phase 3 — Sales
| Item | Status | Notes |
|---|---|---|
| Opportunities, Kanban pipeline with drag-and-drop, stage validation | ✅ | Optimistic move with rollback |
| Forecasting, won/lost analysis, loss reasons | ✅ | |
| Communication logging, unified timeline, internal notes hidden from clients | ✅ | |
| Email provider interface (console dev mode / SMTP) | ✅ | Never reports fake delivery |
| Proposals: create, preview, approval, PDF, versions, client accept/reject/revision, expiry | ✅ | Single service line per proposal (as specified) |
| Deal closure won / lost with all side effects | ✅ | Duplicate closure blocked |

## Phase 4 — Delivery
| Item | Status | Notes |
|---|---|---|
| Client accounts, contacts, 10-tab client profile, health score, statuses | ✅ | Rule-based health score (README §6) |
| Onboarding checklist auto-created on Closed Won; completion gate | ✅ | |
| Service work: assignment, progress, review/approve/reject, maintenance recurrence, change requests with approval | ✅ | |
| Support tickets: auto-assignment, replies, internal notes, attachments, SLA (business hours), escalation, resolution, reopening | ⚠️ | SLA clock not paused while awaiting client |
| Client portal (tickets, proposals, invoices, communications) | ✅ | |

## Phase 5 — Finance & retention
| Item | Status | Notes |
|---|---|---|
| Invoices with Decimal maths, approval/issue, PDF, history, locking, cancellation, credit notes | ✅ | |
| Payment deadline tracking and automated reminders | ✅ | |
| Payments: full/partial, pending → confirmed reconciliation, failed, duplicates, over-payment, idempotency | ✅ | |
| Refund requests with separate approver | ✅ | Money movement itself happens outside the CRM |
| Payment provider webhook (signed, idempotent) | ⚠️ | Generic interface; no specific gateway SDK |
| Renewals (60/30/15/7 days), renewal opportunities, history preserved, offboarding | ✅ | |
| In-app notifications, read/unread, de-duplicated | ✅ | |

## Phase 6 — Insights & admin
| Item | Status | Notes |
|---|---|---|
| 14 reports with date/employee/team/status filters, Recharts, CSV export | ✅ | |
| Team management: invitations, profiles, departments, roles, managers, workload, activity, deactivation with transfer | ✅ | |
| Settings: organization, business hours, SLA view, subscription (dev billing), integrations, audit log, manual job runner | ⚠️ | Subscription billing not connected to a real provider |

## Phase 7 — Quality
| Item | Status | Notes |
|---|---|---|
| Automated tests (pure logic + API workflows + permissions + edge cases) | ⚠️ | Logic tests executed and passing; API tests written, to be run locally after `pip install` |
| README, `.env.example` files, demo accounts & seed data, deployment notes | ✅ | |

## Suggested next steps
1. Run `pytest -q` and the demo script in README §3; fix anything environment-specific.
2. Add login rate-limiting and (optionally) a token denylist for server-side logout.
3. Pause SLA while *Awaiting Client*; per-organization SLA target overrides.
4. Wire a concrete payment gateway (Stripe / Razorpay) behind the existing webhook interface.
5. Inbound email capture into communications; calendar sync for follow-ups.
6. Replace the baseline migration with a concrete autogenerated revision once the schema stabilises.
