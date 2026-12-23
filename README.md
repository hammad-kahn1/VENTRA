# VENTRA

**Enterprise, Simplified.** VENTRA is a single-company ERP application with a
Next.js web client and a FastAPI service. It brings identity and access
management, company setup, customer and sales workflows, inventory, purchasing,
finance, and reporting into one installation.

This repository contains two independently run applications. The frontend
calls the backend over its versioned HTTP API; PostgreSQL stores application
data. VENTRA is **not multi-tenant**: a database installation represents one
company and currently one inventory location.

## Project status

Every module in the web client is connected to the backend API; there are no
demo or mock data sources.

| Area | What it does |
| --- | --- |
| Dashboard | Key figures, sales trend, recent orders, overdue invoices, stock to reorder, your open tasks and recent audit activity — each shown only to roles that may see it |
| CRM | Customers with search, export, detail history, edit and deactivate |
| Sales | Quotations (create, edit, send, accept/reject, convert), sales orders (confirm, fulfil, cancel) and invoicing from orders |
| Purchasing | Suppliers, purchase orders (draft → submit → approve), idempotent goods receipts, bills from orders or receipts |
| Inventory | Products, categories and units; stock levels with low/out-of-stock flags; movement history; manual stock in/out |
| Accounting | Customer invoices and supplier bills: issue, cancel, record idempotent payments; payment registers |
| Finance | Receivables/payables position, aging by customer and supplier, cash in vs out, items falling due |
| Reports & Analytics | Sales, purchasing, AR/AP and inventory reports with date ranges and CSV export; trend charts |
| HR | Departments, employees (optionally linked to sign-in accounts), leave requests with approval, self-service "My leave" |
| Projects | Projects linked to customers, tasks with assignees and priorities, "My tasks" self-service |
| Settings | Company profile, own profile and password, employee accounts, roles & permissions, notification preferences, audit log |
| Notifications | Real in-app alerts (low stock, approvals, receipts, payments, leave, task assignment) via the bell menu |

Six standard roles are seeded: `admin`, `salesperson`, `accountant`,
`inventory_manager`, `purchasing_officer` and `hr_manager` (plus the base
`user` role every account holds). Permissions are enforced by the API; the web
client only hides what a role cannot use.

Known limits: one company and one stock location per installation; email
delivery is not connected, so password resets use administrator-issued links
and notifications are in-app only.

## Architecture

```text
Browser
  └── Next.js frontend (frontend/)
        └── JSON API requests with short-lived bearer tokens
              └── FastAPI backend (backend/)
                    └── PostgreSQL
```

- **Frontend:** Next.js 16 App Router, React 19, TypeScript, Tailwind CSS v4,
  Radix UI, TanStack Query/Table, Zod, and Recharts.
- **Backend:** FastAPI, Pydantic, SQLAlchemy 2, Alembic, and Psycopg 3.
- **Database:** PostgreSQL. Neon is supported; SQLite is used by most backend
  tests.
- **Authentication:** Argon2id password hashes and short-lived JWT bearer
  tokens. The browser keeps its token in the current tab's session storage.
- **Authorization:** Database-backed roles and permissions are checked by the
  API on each protected request. The frontend does not replace backend RBAC.
- **Audit:** Sensitive and business changes are recorded with allowlisted
  metadata in the same transaction.

## Repository map

```text
VENTRA/
├── README.md                 Project overview and quick start
├── frontend/
│   ├── src/app/               Public, auth, and dashboard routes
│   ├── src/components/        Shared layout, form, table, and UI components
│   ├── src/modules/           Feature views, API hooks, types, and schemas
│   ├── public/                Brand assets
│   └── README.md              Frontend-specific setup and design system
└── backend/
    ├── app/api/v1/            HTTP routes
    ├── app/core/              Configuration, JWT, hashing, RBAC, throttling
    ├── app/models/            SQLAlchemy data models
    ├── app/schemas/           Pydantic request and response schemas
    ├── app/services/          Transactional domain logic
    ├── migrations/            Alembic schema revisions
    ├── tests/                 API, security, workflow, and database tests
    └── README.md              Backend configuration, API, and deployment guide
```

## Web routes

| Route | Purpose |
| --- | --- |
| `/` | Public homepage |
| `/register` | First company and administrator setup; closed once setup is complete |
| `/login`, `/forgot-password`, `/reset-password` | Sign in; reset with a single-use link from an administrator |
| `/dashboard` | Business overview for the signed-in role |
| `/crm`, `/sales`, `/purchases`, `/inventory` | Customers, sales, purchasing and stock |
| `/accounting`, `/finance` | Invoices, bills and payments; receivables and payables position |
| `/reports`, `/analytics` | Date-filtered reports with export; charts |
| `/hr`, `/projects` | People and leave; projects and tasks |
| `/settings` | Company, profile, accounts, roles, notifications, audit log |

Protected routes sit behind the shared auth gate, which also refreshes the
session before it expires and signs out after 30 minutes of inactivity. Backend
endpoints enforce authentication and permissions independently.

## Local development

### Requirements

- Node.js 20.9 or later
- Python 3.11 or later
- A PostgreSQL database for local API use

### 1. Configure and run the backend

From the repository root:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
cp .env.example .env.local
```

Edit `backend/.env.local` and configure at least:

- `DATABASE_URL` for the PostgreSQL database used by the API
- `JWT_SECRET_KEY` with a new random value of at least 32 bytes
- `CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000`

Generate a signing key with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Keep `.env.local` private and untracked. Confirm the configured database target
before running migrations; `alembic upgrade head` changes that database.

Apply the current schema and start the API:

```bash
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The current migration head is `20261220_18`. Check readiness at
`http://localhost:8000/health/ready`. Interactive API docs are at
`http://localhost:8000/docs` in development.

### 2. Configure and run the frontend

In another terminal from the repository root:

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

`frontend/.env.local` should point to the API, including its version prefix:

```dotenv
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
```

Open `http://localhost:3000`. On a fresh database, choose **Register Your
Company** to create the single company profile and first administrator. Public
setup closes once a company profile or user account exists. Use the same
database for the frontend API and the initial setup you intend to access.

### Administrator operations

For an API-only installation, the first admin can also be created from
`backend/` with `python -m app.bootstrap_admin --email admin@example.com`.
That command does not create a company profile; public setup then remains
closed, so configure the company profile while signed in as that administrator.

Employees who forget their password ask an administrator, who opens the
account in **Settings → Employee accounts** and chooses **Reset link**. The
single-use link is valid for 24 hours, is shown once, and carries its token in
the URL fragment so it never reaches server logs. Using it signs the account
out everywhere. VENTRA sends no email.

If the only administrator is locked out, an operator with access to the correct
backend environment can run
`python -m app.reset_admin_password --email admin@example.com`. It prompts for
the new password without displaying it and invalidates that admin's sessions.
Ensure the environment points to the intended database before running it.

## Backend API areas

API paths below use the `/api/v1` prefix unless noted. Most routes require a
bearer token; public exceptions include health checks, setup status, first-run
setup, login and reset-password. Reads of business records need the matching
`*:read` permission; catalog reads are open to every signed-in employee.

| API area | Routes and behavior |
| --- | --- |
| Health | `/health`, `/health/database`, `/health/ready`, `/api/v1/health` |
| Auth | `/auth/setup-status`, `/auth/setup`, `/auth/login`, `/auth/logout`, `/auth/refresh`, `/auth/me` (read/update), `/auth/change-password`, `/auth/reset-password` |
| Company | `/company-profile` read/create/update; admin-controlled changes |
| Users and roles | `/users` (create with profile and roles, update, activate/deactivate, password-reset links), `/roles`, `/permissions`, role assignments |
| Notifications | `/notifications` list, unread count, mark read / all read; `/notifications/preferences` |
| Customers and suppliers | `/customers`, `/suppliers` list/detail/create/update/deactivate |
| Catalog | `/product-categories`, `/units`, `/products` |
| Inventory | `/inventory/balances`, `/inventory/transactions`, stock-in and stock-out |
| Sales | `/quotations`, `/sales-orders`; status transitions and accepted quote conversion |
| Purchasing | `/purchase-orders`, `/goods-receipts`; idempotent receipt posting |
| Customer finance | `/invoices`, `/payments`; issue, cancel, and idempotent payment recording |
| Supplier finance | `/supplier-bills`, `/supplier-payments`; issue, cancel, and idempotent payment recording |
| Reporting | `/reports/sales`, `/reports/purchases`, receivables, payables, inventory, dashboard |
| HR | `/hr/departments`, `/hr/employees`, `/hr/leave-requests` (approve/reject/cancel), `/hr/me` self-service |
| Projects | `/projects`, `/projects/{id}/tasks`, `/projects/my-tasks` and assignee status updates |
| Audit | `/audit-logs` read-only audit history |

Read the [backend README](backend/README.md) for full endpoint permissions,
request details, environment variables, migrations, test safety guards, and
deployment notes.

## Security and data rules

- One installation has one company. There is no tenant identifier or
  cross-company data partitioning.
- Public company registration is one-time and cannot create unrestricted
  administrator accounts after setup.
- Passwords are hashed using Argon2id; plaintext passwords and token values are
  not written to audit logs.
- JWTs are short-lived, validated against active account and token-version
  state, and revoked on logout or password change/reset.
- The API applies exact-origin CORS settings, request IDs, security headers,
  and generic error responses that avoid reflecting sensitive request values.
- Database changes are managed through Alembic. Check the target database
  before applying migrations, especially in environments with Neon URLs.
- Payment and receipt requests use idempotency keys. Inventory fulfilment and
  receipt posting are transactional and protected against negative stock or
  duplicate posting.

## Checks

Run the backend suite (uses isolated SQLite by default):

```bash
cd backend
python -m pytest
```

The PostgreSQL integration suite is opt-in and requires a disposable database;
it drops and recreates its `public` schema. See [backend test instructions](backend/README.md#running-tests)
before configuring `VENTRA_TEST_DATABASE_URL`.

Run frontend checks:

```bash
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

The Next.js build enables Cache Components and Partial Prefetching. Protected
pages export `instant = false` because the shared auth gate intentionally waits
for the browser session check.

## More documentation

- [Frontend setup, design system, and conventions](frontend/README.md)
- [Backend setup, API reference, and deployment](backend/README.md)
