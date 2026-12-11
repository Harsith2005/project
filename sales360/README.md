# Sales360 CRM

A full-stack, multi-tenant SaaS CRM covering the whole customer lifecycle: lead capture → qualification → follow-ups → pipeline → proposals & approvals → deal closure → onboarding → client management → service delivery → support (with SLAs) → invoicing → payments → renewals → reporting.

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 5, Tailwind CSS 3, React Router 6, Axios, React Hook Form, Recharts, Lucide icons |
| Backend | Python 3.11+, FastAPI, SQLAlchemy 2, Pydantic 2, Alembic, PyJWT, bcrypt, APScheduler, ReportLab |
| Database | SQLite (default) — portable to PostgreSQL by changing `DATABASE_URL` |

---

## 1. Quick start (after unzipping)

You need **Python 3.11 or newer** and **Node.js 18 or newer** (`python --version`, `node --version`).

### Backend (terminal 1)

**Windows (PowerShell)**
```powershell
cd sales360\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
copy .env.example .env
alembic upgrade head                   # creates sales360.db with all tables
python -m scripts.seed                 # demo organization, users and data
uvicorn app.main:app --reload --port 8000
```

**macOS / Linux**
```bash
cd sales360/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --reload --port 8000
```

Check: <http://localhost:8000/api/health> returns `{"status":"ok"}` and the interactive API docs are at <http://localhost:8000/api/docs>.

### Frontend (terminal 2)

```bash
cd sales360/frontend
npm install
cp .env.example .env        # Windows: copy .env.example .env
npm run dev
```

Open <http://localhost:5173>. The login page lists every demo account — click one to fill it in.

### Demo accounts (development seed) — password `Demo@1234`

| Email | Role |
|---|---|
| superadmin@sales360.dev | Platform Super Admin (sees all organizations) |
| admin@acme.test | Organization Admin |
| manager@acme.test | Sales Manager |
| sales1@acme.test, sales2@acme.test | Sales Executive |
| onboarding@acme.test | Onboarding Executive |
| accounts@acme.test | Account Manager |
| service@acme.test | Service Executive |
| support@acme.test | Support Executive |
| finance@acme.test | Finance Executive |
| management@acme.test | Management |
| client@acme.test | Client (portal at `/portal`) |
| admin@globex.test | Admin of a **second, isolated** organization (tenant-isolation demo) |

Reset all demo data any time: `python -m scripts.seed --reset` (SQLite only; deletes the database file and rebuilds it).

---

## 2. Running the tests

```bash
cd backend
pytest -q
```

* `tests/test_0_logic.py` – Decimal invoice maths, invoice status rules, business-hour SLA arithmetic.
* `tests/test_1_auth_tenancy.py` – login, password reset, JWT, tenant isolation, backend RBAC.
* `tests/test_2_sales_flow.py` – lead validation/duplicates/assignment, the full lead → opportunity → proposal (approval, versioning, sending, acceptance) → close won → onboarding flow, expired proposals, follow-up rules.
* `tests/test_3_finance_support.py` – invoice calculation & locking, payment confirmation, over-payment, duplicate references, idempotent submissions, refunds, SLA/ticket workflow, reports, deactivation with work transfer.

The tests use their own throwaway SQLite file (`backend/test_sales360.db`) and never touch your dev data.

---

## 3. A 10-minute demo script

1. **manager@acme.test** → *Leads* → *Unassigned queue* → open a lead → *Assign* (or *Auto-assign* — picks the executive with the lowest workload). Reassigning requires a reason.
2. **sales1@acme.test** → open a lead → *Mark attempting contact* → *Mark qualified* → *Convert to opportunity* (creates client + contact + opportunity; converting twice is blocked).
3. On the opportunity → *New proposal* → *Submit for approval*. Try dragging the card on *Pipeline* to “Proposal Sent” — it is blocked until a proposal is approved and sent.
4. **manager@acme.test** → *Proposals* → *Approve*. Back as **sales1** → *Send to client* (with no email provider the app tells you honestly that nothing was emailed).
5. **client@acme.test** → *Proposals* → *Accept* (or record acceptance as sales1 with evidence).
6. **sales1** → opportunity → *Close won* → client, contract and onboarding case are created; Finance and Onboarding get notifications.
7. **onboarding@acme.test** → *Onboarding* → tick activities; *Complete* is refused until every mandatory item is done; then the client becomes **Active**.
8. **finance@acme.test** → *Invoices* → *New invoice* (live totals). **admin@acme.test** approves & issues (creators cannot approve their own invoice). Finance → *Record payment* → it stays **pending** until *Confirm*. Over-payments and duplicate transaction references are rejected.
9. **support@acme.test** → *Support* → a ticket shows its SLA countdown (business hours); add an internal note, resolve, reopen.
10. **admin@acme.test** → *Settings → System jobs → Run now* to trigger reminders, SLA checks, invoice reminders and renewal tasks immediately; watch the bell icon. *Reports* → any report → *Export CSV*.
11. Log in as **admin@globex.test** — none of Acme’s data is visible.

---

## 4. Configuration (`backend/.env`)

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | JWT signing key — **must** be a long random value in production (startup refuses the default when `ENVIRONMENT=production`). |
| `DATABASE_URL` | `sqlite:///./sales360.db` by default; PostgreSQL: `postgresql+psycopg://user:pass@host/db` (add `psycopg[binary]` to requirements). |
| `ACCESS_TOKEN_EXPIRE_MINUTES` / `REFRESH_TOKEN_EXPIRE_DAYS` | Session lifetime (60 min access token, silently refreshed; 7-day refresh token). |
| `CORS_ORIGINS`, `FRONTEND_URL` | Allowed browser origins; base URL used in reset/invite links. |
| `EMAIL_PROVIDER` | `console` (development: nothing is sent, records are marked **not_sent**) or `smtp` with `SMTP_*`. |
| `PAYMENT_PROVIDER`, `PAYMENT_WEBHOOK_SECRET` | Enables the signed webhook `POST /api/payments/webhook/{provider}`. With `none`, payments are confirmed manually. |
| `ENABLE_SCHEDULER`, `SCHEDULER_INTERVAL_MINUTES` | Background jobs (follow-up reminders, overdue marking, SLA breaches/escalation, invoice reminders, renewals, health scores). |
| `UPLOAD_DIR`, `MAX_UPLOAD_MB` | Attachment storage (whitelisted types, content-sniffed, random file names). |
| `DEV_EXPOSE_RESET_TOKEN` | Development convenience: forgot-password returns the reset link when email is not configured. Must be `false` in production. |

Frontend `.env`: `VITE_API_URL` (default `/api`, proxied by Vite to `VITE_BACKEND_URL`).

---

## 5. Architecture

```
sales360/
├── backend/
│   ├── app/
│   │   ├── api/deps.py            # auth context, RBAC dependencies, pagination params
│   │   ├── api/routes/            # one router per module (auth, users, leads, tasks, opportunities,
│   │   │                          #   proposals, communications, clients, onboarding, services, tickets,
│   │   │                          #   invoices, payments, reports+dashboard, notifications, settings,
│   │   │                          #   portal, search, attachments)
│   │   ├── core/                  # config, security (bcrypt/JWT), permission catalogue, error handlers
│   │   ├── database/              # engine/session, declarative base, Money type, mixins
│   │   ├── models/                # SQLAlchemy models (organization, sales, delivery, finance)
│   │   ├── schemas/               # Pydantic request/response models
│   │   ├── services/              # business rules (lead, sales, onboarding, client, ticket, finance,
│   │   │                          #   reports, notifications, messaging, pdf, files, jobs, scheduling)
│   │   ├── middleware/            # security headers
│   │   └── utils/                 # Decimal calculations, business-hours SLA maths, time helpers
│   ├── migrations/                # Alembic
│   ├── scripts/seed.py            # demo data
│   └── tests/
└── frontend/src/
    ├── components/ common/ forms/ layout/ charts/   # reusable UI
    ├── contexts/ (Auth, UI: theme/toasts/sidebar)
    ├── hooks/useApi.js            # data fetching, actions, list state
    ├── pages/                     # one folder per module + client portal
    ├── routes/guards.jsx          # protected/client/permission routes
    └── services/api.js            # Axios client with token refresh & error normalisation
```

**Security model.** Every request resolves the user’s *membership* from the database (organization and role are never taken from the client). Every query is filtered by `organization_id`, and every referenced id (assignee, client, contract…) is validated to belong to the same organization. Permissions are checked by FastAPI dependencies on the backend; the UI only hides what the API would refuse anyway. Optimistic locking (`version` columns) turns concurrent edits into a clear 409 instead of lost updates. Stack traces are never returned to clients.

---

## 6. Business rules — defaults chosen where the brief was ambiguous

These are deliberate, documented defaults. Change them in the referenced service if your process differs.

| Area | Rule (default) | Where |
|---|---|---|
| Lead duplicates | Same email (case-insensitive) **or** same normalised phone within the organization. | `services/lead_service.py` |
| Auto-assignment | Active Sales Executive with the fewest open leads (then fewest open items, then lowest id); falls back to Sales Managers. Toggle per org in Settings. | `team_service.least_loaded` |
| Lead conversion | Only *Qualified* leads; creates Account (prospect) + primary Contact + Opportunity; once only. | `lead_service.convert_lead` |
| Stage gating | *Proposal Sent* and later stages need a proposal that has been approved **and sent**; Closed Won/Lost only via the close dialogs. Probability follows the stage (10/25/40/60/80/100/0 %). | `sales_service.move_stage` |
| Proposal approval | Sales Manager / Org Admin / Management approve. Drafts never approved are edited in place; any change after approval or sending creates a new version (old versions are kept). | `sales_service` |
| Client acceptance | Client accepts in the portal, or an employee records it **with an evidence note**. Expired proposals cannot be accepted. | `sales_service.client_response` |
| Contract on close won | Starts on the closure date (or chosen date), default 12 months. Renewal deals mark the old contract *renewed* and skip onboarding. | `sales_service.close_won` |
| Onboarding | 8-step checklist; “Payment verification” is optional (can be Not Applicable); mandatory items cannot be N/A; *Blocked* requires a comment. | `onboarding_service` |
| Out-of-scope work | Change requests (or items flagged out of scope) cannot move to *In Progress* until approved by Admin/Management. Submitting for review requires acceptance criteria. | `routes/services.py` |
| SLA | Targets from the brief, measured in **business hours** of the organization (timezone, working days, start/end). Breaches are flagged, notified and auto-escalated. Waiting-for-client time is *not* paused. | `utils/business_hours.py`, `ticket_service` |
| Invoices | Draft → **Approve & issue** (approver must differ from creator, except Org Admin). Invoice numbers `INV-YYYY-####` are allocated on issue (no gaps from deleted drafts). Issued invoices are locked; corrections via credit notes, or cancellation when nothing was paid. Line rounding: half-up to 2 dp per line. | `finance_service` |
| Payments | Always recorded as **pending**; only *confirmed* payments reduce the balance. Over-payment (including pending payments) is refused. Duplicate `(method, transaction reference)` refused; repeated form submissions return the same payment (idempotency key). | `finance_service` |
| Refunds | Requested by Finance; approved by Org Admin/Management — never by the requester. Approval records the refund in the CRM; the actual money transfer happens in your bank/provider. | `finance_service` |
| Payment reminders | 3 days before due, then weekly while overdue; logged as communications with the real delivery status. | `finance_service.reminder_job` |
| Renewals | Tasks at 60/30/15/7 days before expiry, a renewal opportunity at the first threshold, Account Manager notified; contracts past end date become *expired*. | `client_service.renewal_job` |
| Client health | 100 − 15 per overdue invoice (max 30) − 10 per SLA-breached open ticket (max 30) − 5 per open high/critical ticket (max 15) − 20 if a contract ends within 30 days with no renewal − 10 if no contact in 60 days. Active < 50 → *At Risk*; At Risk ≥ 60 → *Active*. | `client_service.health_score` |
| Deactivation | Requires choosing an active recipient when the employee has pending work; open leads, tasks, opportunities, tickets, work items, onboarding activities and managed clients are transferred. | `team_service` |
| Notifications | One per (recipient, business event) — enforced by a unique key. | `services/notifications.py` |

---

## 7. Deployment

1. **Backend**
   * Set `ENVIRONMENT=production`, a strong `SECRET_KEY`, `DEV_EXPOSE_RESET_TOKEN=false`, real `CORS_ORIGINS`/`FRONTEND_URL`, SMTP settings.
   * Prefer PostgreSQL: `pip install "psycopg[binary]"`, set `DATABASE_URL`, run `alembic upgrade head`.
   * Run: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2` (or gunicorn with uvicorn workers) behind Nginx/Caddy with HTTPS.
   * **Scheduler:** enable `ENABLE_SCHEDULER=true` on exactly **one** process/instance (or run jobs via `POST /api/settings/jobs/run` from a cron) to avoid duplicate work.
   * Persist `UPLOAD_DIR` on a volume (or swap `services/files.py` for S3).
   * Don’t run `scripts.seed` in production — create your organization through the Register page.
2. **Frontend**
   * `VITE_API_URL=https://api.example.com/api npm run build` → deploy `frontend/dist/` to any static host (Netlify, S3+CloudFront, Nginx). Configure SPA fallback (`try_files $uri /index.html`).
   * Or serve `dist/` from the same domain and reverse-proxy `/api` to Uvicorn (then keep `VITE_API_URL=/api`).
3. **Schema changes:** edit models → `alembic revision --autogenerate -m "change"` → review → `alembic upgrade head`.

---

## 8. Known limitations (honest list)

* **Verification:** the code was written in an environment without network access, so Python/npm dependencies could not be installed there. Pure business logic tests (`test_0_logic.py`) were run and pass; every Python file compiles and lints clean; the whole frontend bundles without syntax or import errors. The API/integration tests (`test_1…test_3`) and the running UI have **not** been executed by the author yet — run `pytest -q` first after installing (see §2) and please report anything that fails.
* Migration `0001` is a baseline generated from the models (creates the initial tables). Later changes should use Alembic autogenerate.
* JWT logout is client-side (tokens are short-lived and refreshed); there is no server-side token denylist.
* No login rate-limiting/lockout yet — add one (e.g. at the reverse proxy) before exposing the app publicly.
* Email: SMTP only; inbound email capture is not implemented (log client emails manually as *Client message*).
* Payments: generic signed-webhook interface only; no specific gateway (Stripe/Razorpay) SDK is wired in.
* Subscription billing runs in **development mode**: plan changes are recorded without charging.
* Proposals have a single service line (as specified); invoices support multiple lines.
* SLA clock does not pause while a ticket is *Awaiting Client*.
* Client portal users are created by an admin in *Team → Add member* (role *Client*, linked to a client account); there is no client self-registration.

See `docs/IMPLEMENTATION_STATUS.md` for the module-by-module checklist.
