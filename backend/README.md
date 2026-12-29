# VENTRA Backend

VENTRA is a single-company ERP API built with FastAPI, SQLAlchemy 2.0, Alembic,
Pydantic Settings, and PostgreSQL (Neon). It covers identity and RBAC, company
profile, audit logging, product catalog, inventory, suppliers, customers,
quotations and sales orders, purchasing and goods receipts, customer invoicing
and payments, supplier bills and payments, and financial reporting.

The frontend is developed separately; this directory contains only the API.

## Architecture

```
backend/
  app/
    main.py            App factory: middleware, error handling, health probes
    core/              Settings, JWT, password hashing, RBAC dependencies,
                       login throttling, logging
    database/          Engine, request-scoped session, readiness checks
    models/            SQLAlchemy models (one module per domain)
    schemas/           Pydantic request/response models
    services/          Transactional business logic (locking, idempotency,
                       inventory posting, invoicing, billing, reports, audit)
    api/v1/            Routers; thin HTTP layer over services
    bootstrap_admin.py Interactive first-administrator command
  migrations/          Alembic environment and linear revision history
  tests/               pytest suite (SQLite by default, PostgreSQL opt-in)
```

Key design points:

- **One transaction per request.** `get_db_session` opens a transaction that
  commits after the route returns and rolls back on any error. Routes declare
  it as `Depends(get_db_session, scope="function")` so the commit happens
  *before* the response is sent: a failed COMMIT (for example a deferred
  PostgreSQL integrity trigger) produces an error response, never a false
  success. A test enforces this on every route.
- **Row locking.** Status changes, payments, fulfilment, and receipts lock the
  document row first (`UPDATE … RETURNING` then `SELECT … FOR UPDATE`) and lock
  products in a stable order, so concurrent requests serialize instead of
  overselling stock or overpaying documents.
- **Idempotency.** Payments, supplier payments, and goods receipts require an
  `Idempotency-Key` header. A retry with the same key and payload returns the
  original record (HTTP 200); the same key with a different payload returns 409.
- **Database-enforced integrity.** CHECK constraints, immutability triggers
  (payments, receipts, receipt-linked ledger rows), and deferred constraint
  triggers (document totals equal line totals; paid amounts equal payment
  history) back up the service-layer rules.
- **Audit trail.** Audit events are written in the same transaction as the
  change. Metadata is allowlisted per action; passwords, tokens, hashes, and
  free-form business values are never recorded.

## Local setup

Requires Python 3.11+ (verified on 3.14) and, for database-backed work,
PostgreSQL. From the repository root:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
cp .env.example .env.local
```

Edit `backend/.env.local` (ignored by Git) and set at least `JWT_SECRET_KEY`
and `DATABASE_URL`. Never commit real credentials.

`JWT_SECRET_KEY` is deliberately unset in `.env.example`; the API will not
start without it. Generate a separate random key for every environment:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the output in `backend/.env.local` locally, or in Render's environment
settings for deployments. Keys shorter than 32 bytes are rejected everywhere,
and in production obvious placeholders (fewer than 10 distinct characters)
are rejected too. Rotating the key immediately invalidates every issued
token, so all users must sign in again.

Run the API:

```bash
uvicorn app.main:app --reload
```

Interactive docs are at `/docs` outside production.

## Configuration

Settings come from process environment variables, then `backend/.env` and
`backend/.env.local`. Environment variables take precedence. Names are
case-insensitive. Invalid or unsafe combinations stop the process at start-up
with a message that never includes secret values.

| Variable | Required | Description |
| --- | --- | --- |
| `JWT_SECRET_KEY` | Yes | HMAC signing key for access tokens; at least 32 bytes of random data. No fallback exists. |
| `DATABASE_URL` | Yes in production | PostgreSQL URL for API traffic. On Neon use the **pooled** connection string. `postgres://` and `postgresql://` are mapped to Psycopg 3. |
| `DATABASE_URL_UNPOOLED` | Recommended | Direct (non-pooled) URL. Alembic prefers it over `DATABASE_URL`. |
| `APP_ENV` | No | `development` (default), `test`, `staging`, or `production`. Production enables HSTS, hides API docs by default, requires `DATABASE_URL`, and enforces https CORS origins. |
| `APP_NAME` | No | API title (default `VENTRA API`). |
| `API_V1_PREFIX` | No | Versioned prefix (default `/api/v1`). |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | No | Access-token lifetime, 1–1440 (default 15). |
| `CORS_ALLOWED_ORIGINS` | For browser clients | Comma-separated exact origins, e.g. `https://app.example.com`. Empty disables CORS. `*` is rejected in production. |
| `ENABLE_API_DOCS` | No | Force `/docs`, `/redoc`, `/openapi.json` on or off. Default: on except in production. |
| `LOG_LEVEL` | No | `DEBUG`, `INFO` (default), `WARNING`, `ERROR`, `CRITICAL`. |
| `DATABASE_POOL_SIZE` | No | Pooled connections per process (default 5). |
| `DATABASE_MAX_OVERFLOW` | No | Extra burst connections per process (default 5). |
| `DATABASE_POOL_TIMEOUT_SECONDS` | No | Wait for a pooled connection (default 30). |
| `DATABASE_POOL_RECYCLE_SECONDS` | No | Recycle connections older than this (default 300). |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | No | TCP/TLS connect timeout (default 10). |
| `DATABASE_DISABLE_PREPARED_STATEMENTS` | No | `true` turns off Psycopg server-side prepared statements (default `false`). Use it only if the connection pooler rejects them, e.g. errors such as `prepared statement "_pg3_0" does not exist`. |
| `LOGIN_RATE_LIMIT_ATTEMPTS` | No | Failed logins per account per window before HTTP 429 (default 5). |
| `LOGIN_RATE_LIMIT_WINDOW_SECONDS` | No | Throttling window (default 300). |

## Database and migrations

Database access is lazy: importing or starting the API does not connect.
The migration history is linear. The current head is **`20261223_22`**:

| Revision | Purpose |
| --- | --- |
| `20261216_01`–`_09` | Identity/RBAC, company profile, audit log, catalog, inventory, suppliers, customers, sales, purchasing |
| `20261218_10`–`_12` | Receipt/ledger integrity triggers, RBAC management permission, sales fulfilment linkage |
| `20261219_13` | Customer invoices and payments |
| `20261219_14` | Supplier bills and payments |
| `20261219_15` | Report permissions and product reorder levels |
| `20261219_16` | `users.token_version` and `users:read` / `users:manage` permissions |
| `20261219_17` | Fixes the invoice and supplier-bill integrity trigger functions (see below) |
| `20261220_18` | Adds per-account email and in-app notification preferences |
| `20261223_19` | Employee profile fields on users, `password_reset_tokens`, explicit read permissions, the five standard roles |
| `20261223_20` | In-app `notifications` |
| `20261223_21` | HR: departments, employees, leave requests; `hr:*` and `leave:approve` |
| `20261223_22` | Projects and project tasks; `projects:read` / `projects:manage` |

The repository head says nothing about which revision any particular database
is at. Check before changing anything:

```bash
alembic current            # connects to DATABASE_URL_UNPOOLED or DATABASE_URL
alembic history
alembic upgrade head --sql # render SQL only, no connection
alembic upgrade head       # applies migrations: confirm the target first
```

`alembic upgrade head` changes the schema of whichever database the
environment points at. Because `backend/.env.local` may contain real Neon
URLs, export both `DATABASE_URL` and `DATABASE_URL_UNPOOLED` explicitly in the
shell when you intend to target a different database.

Migrations seed roles, permissions, and document counters. They do not create
users, a company profile, or business records. Downgrades refuse to drop
financial history (bills, payments) or custom permission assignments.

**Revision `20261219_17` is required on any database that has `20261219_13`
or `20261219_14` applied.** The original trigger functions used a PL/pgSQL
variable named like a column (`line_total`). PostgreSQL rejected that at
COMMIT, so creating an invoice or a supplier bill always failed. Revision 17
replaces both functions in place.

## First administrator

After migrating, create the first administrator from `backend/`:

```bash
python -m app.bootstrap_admin --email admin@example.com
```

The command prompts twice for a 12–128 character password without echoing it,
stores only an Argon2id hash, serializes concurrent runs with an advisory
lock, and refuses to run if an administrator already exists. There are no
default credentials.

If an existing administrator forgets their password, an operator with access
to the backend environment can reset that account without exposing the new
password in shell history:

```bash
python -m app.reset_admin_password --email admin@example.com
```

The command prompts twice, requires an existing admin account, stores an
Argon2id hash, writes an audit event, and invalidates all of that account's
existing sessions. It does not create accounts or change roles.

## Authentication and RBAC

- `POST /auth/login` returns a short-lived HS256 bearer token carrying `sub`,
  `jti`, `iat`, `nbf`, `exp`, `iss`/`aud` (`ventra-api`), `type=access`, and
  `ver` (the user's token version). Every request re-checks the signature,
  claims, revocation list, active status, and token version.
- `POST /auth/logout` revokes the presented token until it expires. Expired
  revocation records are purged on logout and password change.
- `POST /auth/change-password` requires the current password, then increments
  the token version, which invalidates **all** of the user's tokens.
- `POST /auth/refresh` [auth] exchanges a valid token for a fresh one and
  revokes the old `jti`; the web client refreshes shortly before expiry and
  signs out after 30 minutes of inactivity.
- Password reset: `POST /users/{id}/password-reset-link` [users:manage]
  returns a single-use token (stored only as a SHA-256 digest, 24-hour
  lifetime, earlier tokens for that user deleted). Public
  `POST /auth/reset-password` consumes it, increments the token version and
  is audited. No email is sent; the administrator shares the link.
- Deactivating a user also increments the token version, so reactivation does
  not revive old tokens.
- Failed logins are throttled per account (hashed email): after
  `LOGIN_RATE_LIMIT_ATTEMPTS` failures within the window, login returns 429
  with `Retry-After`, even with the correct password. Throttling is checked
  before password hashing. Password-change attempts are throttled the same way.
- Unknown users and wrong passwords receive the same response and timing path.
  Validation errors never echo submitted values.

Permissions are checked against live database rows on every request. Seeded
roles:

- **admin**: every permission, including `rbac:manage`.
- **user**: `users:read:self` only; every account holds it. Its name is
  reserved because provisioning looks it up.
- **salesperson**, **accountant**, **inventory_manager**,
  **purchasing_officer**, **hr_manager**: created by `20261223_19` when absent;
  their grants are defined in `app/core/role_catalog.py` (a test checks the
  migration matches it). Existing roles with those names are left untouched.

Catalog reads (products, categories, units) and the company profile are open
to every authenticated user. Business records need the matching read
permission: `customers:read`, `suppliers:read`, `quotations:read`,
`sales_orders:read`, `purchase_orders:read`, `goods_receipts:read`,
`inventory:read`. Writes, financial documents, reports, HR, projects, users,
roles and audit logs require explicit permissions. Administrators can create roles and
grant permissions (including three-part report codes such as
`reports:sales:read`). `rbac:manage` cannot be granted to non-admin roles or
revoked from `admin`.

**Last administrator protection:** removing the admin role from, or
deactivating, the last *active* administrator returns 409. Users cannot
deactivate themselves. Changes to admin membership serialize on the admin role
row, so concurrent requests cannot both succeed.

## API reference

All routes except health, setup status, setup, login and reset-password require `Authorization: Bearer <token>`.
Paths below omit the `/api/v1` prefix. The permission each route enforces is
given in brackets; "auth" means any authenticated user.

**Health** (no prefix, no authentication)
- `GET /health`: liveness; no database access.
- `GET /health/database`: `SELECT 1`; 503 when unreachable.
- `GET /health/ready`: readiness; 200 only when the database is reachable
  **and** its Alembic revision equals this release's head. Otherwise 503 with
  `unavailable` or `migrations_pending`.
- `GET /api/v1/health`: versioned liveness.

**Auth and users**
- `POST /auth/login`, `POST /auth/logout` [auth], `POST /auth/refresh` [auth],
  `POST /auth/change-password` [auth], `POST /auth/reset-password` (public)
- `GET /auth/me` [users:read:self]: profile, role names and permission codes;
  `PUT /auth/me` [users:read:self]: own `full_name` and `phone`
- `GET /notifications`, `GET /notifications/unread-count`,
  `POST /notifications/read-all`, `POST /notifications/{id}/read` [auth]: own
  notifications only. Created by the server for low stock, PO submission,
  goods receipts, sales-order confirmation, payments, leave and task events;
  respects `in_app_enabled`; never sent to the actor.
- `GET/PUT /notifications/preferences` [auth]: read or update only the
  authenticated account's email and in-app channel choices
- `POST /users` [users:create] with optional `full_name`, `job_title`,
  `phone` and `role_ids` (role assignment additionally needs `rbac:manage`);
  `GET /users` (optional `q`), `GET /users/{id}` [users:read]
- `PUT /users/{id}` [users:manage]: profile fields;
  `POST /users/{id}/deactivate`, `POST /users/{id}/activate`,
  `POST /users/{id}/password-reset-link` [users:manage]

**Roles and permissions** [rbac:manage]
- `GET/POST /roles`, `GET/PUT /roles/{id}`
- `POST/DELETE /roles/{id}/permissions` (body `{"permission_code": …}`)
- `GET /permissions`
- `GET/POST /users/{id}/roles`, `DELETE /users/{id}/roles/{role_id}`

**Company profile and audit**
- `GET /company-profile` [auth]; `POST/PUT/DELETE /company-profile`
  [company_profile:manage]
- `GET /audit-logs` [audit_logs:read]: read-only, paginated

**Catalog**
- `/product-categories`, `/units`, `/products`: `GET` list/detail [auth];
  `POST` [`*:create`], `PUT /{id}` [`*:update`], `DELETE /{id}` [`*:delete`]
- Products may set `reorder_level` (inventory-tracked products only).

**Inventory** (single location)
- `GET /inventory/balances`, `GET /inventory/balances/{product_id}` [inventory:read]
- `POST /inventory/stock-in` [inventory:stock_in],
  `POST /inventory/stock-out` [inventory:stock_out]: stock-out never drives a
  balance negative (409).
- `GET /inventory/transactions`, `GET /inventory/transactions/{id}` [inventory:read]

**Suppliers and customers**
- `GET` list/detail [`customers:read` / `suppliers:read`]; `POST` [`*:create`]; `PUT /{id}` [`*:update`];
  `PATCH /{id}/deactivate` or `DELETE /{id}` soft-deactivates [`*:deactivate`]

**Sales**
- Quotations: `GET` [quotations:read], `POST` [quotations:create],
  `PUT /{id}` [quotations:update], `PATCH /{id}/status` [quotations:change_status]
  (draft→sent→accepted/rejected/expired),
  `POST /{id}/convert` [quotations:convert + sales_orders:create] (accepted
  quotations only, once).
- Sales orders: `GET` [sales_orders:read]; `PATCH /{id}/status` [sales_orders:change_status]
  (pending→confirmed); `POST /{id}/fulfil` [sales_orders:fulfil] deducts
  tracked stock atomically; `POST /{id}/cancel` [sales_orders:cancel] reverses
  fulfilment stock. Orders with a non-cancelled invoice cannot be cancelled.

**Purchasing**
- `GET /purchase-orders` [purchase_orders:read], `POST` [purchase_orders:create],
  `PUT /{id}` [purchase_orders:update], `POST /{id}/submit`, `/approve`,
  `/cancel` [respective permissions].
- `POST /purchase-orders/{id}/receipts` [goods_receipts:create] with
  `Idempotency-Key`: partial receipts supported; posts stock-in atomically.
- `GET /goods-receipts`, `GET /goods-receipts/{id}` [goods_receipts:read]

**Customer invoicing**
- `POST /invoices/from-sales-order/{sales_order_id}` [invoices:create]
  (completed orders, one invoice each); `GET /invoices`, `GET /invoices/{id}`
  [invoices:read]; `POST /{id}/issue` [invoices:issue];
  `POST /{id}/cancel` [invoices:cancel] (unpaid only).
- `POST /invoices/{id}/payments` [payments:create] with `Idempotency-Key`;
  overpayment returns 409. `GET /invoices/{id}/payments`, `GET /payments`,
  `GET /payments/{id}` [payments:read].

**Supplier billing**
- `POST /supplier-bills` [supplier_bills:create] (optionally linked to a
  purchase order or goods receipt of the same supplier; supplier invoice
  references are unique per supplier, case-insensitive); `GET` list/detail
  [supplier_bills:read]; `POST /{id}/issue`, `POST /{id}/cancel`.
- `POST /supplier-bills/{id}/payments` [supplier_payments:create] with
  `Idempotency-Key`; `GET /supplier-bills/{id}/payments`,
  `GET /supplier-payments`, `GET /supplier-payments/{id}`
  [supplier_payments:read].

**Reports** (read-only; optional `start_date`/`end_date`)
- `GET /reports/sales` [reports:sales:read]: completed orders and issued
  invoices by day.
- `GET /reports/purchases` [reports:purchases:read]
- `GET /reports/accounts-receivable` [reports:receivables:read],
  `GET /reports/accounts-payable` [reports:payables:read]: invoiced, paid,
  outstanding, overdue.
- `GET /reports/inventory` [reports:inventory:read]: stock, low-stock, and
  movements.
- `GET /reports/dashboard` [reports:dashboard:read]

**HR**
- `GET /hr/departments` [hr:read], `POST`, `PUT /{id}` [hr:manage]
- `GET /hr/employees` (filters `q`, `department_id`, `status`), `GET /{id}`
  [hr:read]; `POST`, `PUT /{id}` [hr:manage]. An employee may be linked to one
  sign-in account.
- `GET /hr/leave-requests` [hr:read]; `POST` [hr:manage];
  `POST /{id}/approve`, `POST /{id}/reject` [leave:approve] (never on your own
  request); `POST /{id}/cancel` [hr:manage]. Overlapping pending or approved
  leave returns 409; days are calendar days.
- Self service [auth, linked employee]: `GET /hr/me`,
  `GET/POST /hr/me/leave-requests`, `POST /hr/me/leave-requests/{id}/cancel`.

**Projects**
- `GET /projects` (filters `q`, `status`, `customer_id`), `GET /{id}`
  [projects:read]; `POST`, `PUT /{id}` [projects:manage]
- `GET /projects/{id}/tasks` [projects:read]; `POST`, `PUT /{task_id}`,
  `DELETE /{task_id}` [projects:manage]. Completed or cancelled projects lock
  their tasks (409); assignees must be active users.
- `GET /projects/my-tasks` [auth]: the caller's tasks with project code, name
  and status; `POST /projects/my-tasks/{id}/status` [auth, assignee only]
  changes only the status and notifies the project manager on completion.

Every response carries `X-Request-ID` (an inbound well-formed value is echoed,
otherwise one is generated) and security headers (`nosniff`, `DENY` framing,
`no-referrer`, `no-store`, a restrictive CSP on API paths, and HSTS in
production).

## Running tests

```bash
cd backend
python -m pytest
```

The default suite uses per-test in-memory SQLite databases and never reads
`DATABASE_URL`. It covers end-to-end order-to-cash, procure-to-pay, and
inventory workflows, RBAC on every route, audit privacy, report
reconciliation, configuration validation, and security behavior.

SQLite cannot verify PostgreSQL row locking, triggers, or migrations. Those
tests live in `tests/test_postgres_integration.py` and are **skipped** unless
`VENTRA_TEST_DATABASE_URL` points at a disposable database. That suite
**drops and recreates the `public` schema**. It refuses Neon hosts,
non-local hosts unless `VENTRA_TEST_DATABASE_ALLOW_REMOTE=1`, database names
without `test`, and the application's own configured URLs. Example with a
throwaway local cluster:

```bash
initdb -D /tmp/ventra-pg -U ventra_test --auth=trust
pg_ctl -D /tmp/ventra-pg -o "-p 55432 -c listen_addresses=127.0.0.1" -l /tmp/ventra-pg.log start
createdb -h 127.0.0.1 -p 55432 -U ventra_test ventra_test
VENTRA_TEST_DATABASE_URL=postgresql+psycopg://ventra_test@127.0.0.1:55432/ventra_test \
  python -m pytest tests/test_postgres_integration.py
```

To mirror Neon (direct URL for migrations, pooled URL for traffic), also set
`VENTRA_TEST_DATABASE_URL_UNPOOLED` to the direct database and point
`VENTRA_TEST_DATABASE_URL` at a local PgBouncer in `pool_mode = transaction`.
The same guards apply to both URLs. The app engine in this suite uses the
production engine configuration, including `DATABASE_DISABLE_PREPARED_STATEMENTS`.

It runs a full upgrade → downgrade → upgrade round trip, then races
concurrent payments, duplicate idempotent requests, fulfilment, stock-outs,
goods receipts, and administrator deactivations, and checks the immutability
and deferred integrity triggers.

## Deploying to Render

These are suggested settings. Nothing in this repository creates Render
resources.

**Web service**
- Root directory: `backend`
- Runtime: Python. Set `PYTHON_VERSION` explicitly; the suite was verified on
  3.14.
- Build command: `pip install --upgrade pip && pip install .`
- Start command:
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*' --no-server-header
  ```
  `--forwarded-allow-ips='*'` is acceptable on Render because only Render's
  proxy can reach the service. The forwarded client address is still
  client-influenced, so it is used only for access logs, never for security
  decisions.
- Health check path: `/health/ready`. A deploy whose schema is behind the
  code never receives traffic. Use `/health` if you prefer a liveness-only
  check.
- Instances and workers: one process with the default pool (5 + 5
  connections) is the baseline. Login throttling is per process, so with N
  processes the effective limit is N × `LOGIN_RATE_LIMIT_ATTEMPTS`. Keep
  `processes × (DATABASE_POOL_SIZE + DATABASE_MAX_OVERFLOW)` within the Neon
  pooler's limits.

**Environment** (set in Render, never in the repository): `APP_ENV=production`,
`JWT_SECRET_KEY`, `DATABASE_URL` (Neon pooled), `DATABASE_URL_UNPOOLED` (Neon
direct, for migrations), `CORS_ALLOWED_ORIGINS` (the frontend's https
origin), and optionally `LOG_LEVEL`.

**Migrations.** Apply migrations before the new code serves traffic: either
as a Render pre-deploy command (`alembic upgrade head`, available on paid
instance types) or manually from a trusted machine with `DATABASE_URL_UNPOOLED`
exported. Review `alembic upgrade head --sql` first.

**Logging.** Application logs go to stdout with a request ID. Unhandled
exceptions are logged with a traceback and answered with a generic 500. The
engine hides bound SQL parameters from error messages.

### Region (Vercel)

`vercel.json` pins the API function to Singapore (`sin1`), next to the Neon
database (`ap-southeast-1`). Every request runs several queries in sequence, so
hosting the API in another region adds seconds per request. If the database
moves, change `regions` with it.

### Backup and recovery (Neon)

- Before every migration, create a Neon branch (or confirm the point-in-time
  restore window covers "now") so the pre-migration state can be restored.
- Neon point-in-time restore covers accidental data changes within the
  project's history retention. Confirm the retention period on your plan.
- For an independent copy, schedule `pg_dump --format=custom` against the
  direct (unpooled) URL to storage you control, and periodically test
  `pg_restore` into a scratch branch.
- Downgrades are not a recovery tool. They refuse to discard financial
  history by design, so restore from a branch or backup instead.

### Production deployment checklist

1. Run `python -m pytest` and the PostgreSQL suite against a disposable
   database. Both must pass.
2. On the target Neon database run `alembic current` and record the revision.
3. Create a Neon branch or backup of production.
4. Review `alembic upgrade head --sql`, then run `alembic upgrade head` using
   the direct URL. This includes `20261219_17`, which is required for invoicing
   and billing to work.
5. If no administrator exists, run `python -m app.bootstrap_admin`.
6. Set the Render environment variables listed above with
   `APP_ENV=production` and an https `CORS_ALLOWED_ORIGINS`.
7. Deploy. Confirm `/health/ready` returns `{"status": "ok"}`, `/docs` returns
   404, and responses include `Strict-Transport-Security`.
8. Smoke test: log in, `GET /auth/me`, and create and cancel a draft
   document. Check the audit log, then log out.
9. Note that tokens issued before this release lack the `iss`/`aud`/`ver`
   claims and are rejected, so users must sign in again.

## Known limitations

- Single company, single inventory location; no warehouses, shipping,
  currency, tax, credit notes, or partial invoicing.
- A paid invoice cannot be cancelled, so its sales order cannot be cancelled
  either. Credit notes and refunds are not implemented.
- Login throttling is in-memory and per process; it resets on restart and is
  not shared across instances. A shared store would be needed for strict
  global limits.
- Sales report "fulfilment date" uses the sales order's last update time.
- No email delivery: password resets rely on administrator-issued links and
  notifications are in-app only. No MFA.
- Token refresh extends a live session only; an expired access token still
  requires signing in again.
- The PostgreSQL suite has been verified locally on PostgreSQL 16 and 17,
  and on PostgreSQL 17 through PgBouncer 1.25 in transaction mode. That
  covered both prepared-statement support (as Neon's pooler provides) and,
  with `DATABASE_DISABLE_PREPARED_STATEMENTS=true`, a pooler without it.
  Psycopg *does* use prepared statements through the pooler: without pooler
  support and without that setting, requests fail with errors such as
  `prepared statement "_pg3_0" already exists`. Neon itself has not been
  tested; confirm with the smoke test after deployment.
