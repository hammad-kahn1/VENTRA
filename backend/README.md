# VENTRA Backend

VENTRA is a FastAPI backend using SQLAlchemy 2.0, Alembic, Pydantic Settings,
JWT authentication, and PostgreSQL (configured for Neon). Database connections
are lazy: starting the API does not connect to PostgreSQL.

## Prerequisites

- Python 3.11 or newer
- PostgreSQL database access for running database-backed API operations
- Neon pooled and direct connection URLs when using Neon; other PostgreSQL URLs
  can also be configured

## Local setup

From the repository root:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
cp .env.example .env.local
```

Edit `backend/.env.local` locally before starting the app. It is ignored by
Git. The committed `.env.example` contains placeholders only; replace them in
your local file and never put real credentials in source control.

## Configuration

Pydantic Settings reads process environment variables and then the backend
`.env` and `.env.local` files. Environment variable names are case-insensitive.

| Variable | Purpose |
| --- | --- |
| `APP_NAME` | API title; defaults to `VENTRA API`. |
| `APP_ENV` | Environment label; defaults to `development`. |
| `API_V1_PREFIX` | Versioned API prefix; defaults to `/api/v1`. |
| `DATABASE_URL` | PostgreSQL URL for application traffic. Use Neon’s pooled URL for normal API connections. |
| `DATABASE_URL_UNPOOLED` | Optional direct PostgreSQL URL; Alembic prefers it for migrations and falls back to `DATABASE_URL`. |
| `JWT_SECRET_KEY` | Required signing secret. Use at least 32 bytes of random material; there is no hardcoded fallback. |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime in minutes; defaults to 15 and accepts values from 1 to 1440. |

The example secret is deliberately invalid for runtime use. Set a real local
secret before starting the app. Do not print it into logs or commit it.

## Database and Alembic

The backend uses SQLAlchemy 2.0 sessions and a shared declarative `Base` at
`app.database.base.Base`. Database access remains lazy until a session or the
database health check is used. Standard PostgreSQL URLs are configured for
Psycopg 3.

The migration history in this source tree is linear and currently ends at
`20261218_10` (`down_revision=20261216_09`). This is the repository’s migration
head; it does not confirm which revision is applied to any particular database.

From `backend/`, inspect migration history and generated SQL before applying a
schema change:

```bash
alembic history
alembic heads
alembic upgrade head --sql
alembic downgrade 20261218_10:20261216_09 --sql
```

To apply all reviewed migrations to the configured database:

```bash
alembic upgrade head
```

This last command changes the database schema. Confirm the configured target
and review the migration SQL before running it. Migrations seed roles and
permissions, but do not create an administrator, company profile, or business
records. The database connectivity endpoint performs only `SELECT 1`.

## Authentication, authorization, and bootstrap

Passwords are hashed with Argon2 and are never stored in plaintext. Login
issues a short-lived JWT access token. Logout revokes that token until expiry;
protected routes validate the token, user state, and revocation status on the
server. JWT signing requires `JWT_SECRET_KEY`.

RBAC permissions are checked server-side for protected writes and administrator
operations. Migrations define the standard roles and seed module permissions.
User provisioning creates a regular user and requires `users:create`; it does
not accept a password hash or caller-selected role.

After applying the reviewed identity migration, create the first administrator
interactively from `backend/`:

```bash
python -m app.bootstrap_admin --email admin@example.com
```

The command prompts for and confirms a password without echoing it, hashes it,
and refuses to create another administrator if one already exists. There are
no default administrator credentials.

Audit events are written in the same transaction as supported actions. The
audit writer allowlists metadata and excludes passwords, tokens, secrets, and
free-form business field values. Audit logs have a read-only API; there are no
API routes to edit or delete them.

## Implemented modules and API routes

Routes below use the default `/api/v1` prefix. Reads generally require an
authenticated user; module writes require the relevant RBAC permission.

### Health

- `GET /health` and `GET /api/v1/health` report API process health.
- `GET /health/database` performs `SELECT 1`; it returns a generic unavailable
  response if the database cannot be reached.
- Interactive API documentation is at `/docs`.

### Identity and authentication

- `POST /auth/login`, `POST /auth/logout`, and `GET /auth/me`
- `POST /users` provisions a regular user for an authorized administrator.
- The first administrator is created by the interactive bootstrap command above.

### Company Profile

- `GET /company-profile`
- `POST /company-profile`, `PUT /company-profile`, and
  `DELETE /company-profile` manage the singleton profile; writes require
  `company_profile:manage`.

### Audit Logging

- `GET /audit-logs` lists audit events for users with `audit_logs:read`.

### Product Catalog

- Product categories: `GET/POST /product-categories`,
  `GET/PUT/DELETE /product-categories/{category_id}`.
- Units of measure: `GET/POST /units`, `GET/PUT/DELETE /units/{unit_id}`.
- Products: `GET/POST /products`, `GET/PUT/DELETE /products/{product_id}`.

### Inventory

- Balances: `GET /inventory/balances` and
  `GET /inventory/balances/{product_id}`.
- Movements: `POST /inventory/stock-in` and `POST /inventory/stock-out`.
- Ledger: `GET /inventory/transactions` and
  `GET /inventory/transactions/{transaction_id}`.

### Supplier Management

- `GET/POST /suppliers`, `GET/PUT /suppliers/{supplier_id}`
- Soft deactivation: `PATCH /suppliers/{supplier_id}/deactivate` or
  `DELETE /suppliers/{supplier_id}`.

### Customer Management

- `GET/POST /customers`, `GET/PUT /customers/{customer_id}`
- Soft deactivation: `PATCH /customers/{customer_id}/deactivate` or
  `DELETE /customers/{customer_id}`.

### Sales Management

- Quotations: `GET/POST /quotations`, `GET/PUT /quotations/{quotation_id}`,
  `PATCH /quotations/{quotation_id}/status`, and
  `POST /quotations/{quotation_id}/convert`.
- Sales orders: `GET /sales-orders`, `GET /sales-orders/{sales_order_id}`, and
  `PATCH /sales-orders/{sales_order_id}/status`.
- Only accepted quotations can be converted; each quotation can produce at
  most one sales order.

### Purchase Management

- Purchase orders: `GET/POST /purchase-orders`,
  `GET/PUT /purchase-orders/{purchase_order_id}`,
  `POST /purchase-orders/{purchase_order_id}/submit`,
  `POST /purchase-orders/{purchase_order_id}/approve`, and
  `POST /purchase-orders/{purchase_order_id}/cancel`.
- Goods receipts: `POST /purchase-orders/{purchase_order_id}/receipts`,
  `GET /goods-receipts`, and `GET /goods-receipts/{receipt_id}`.
- Receipt requests require an `Idempotency-Key` header. Matching retries return
  the original receipt; a different payload using the same key returns 409.
- Receiving updates the inventory balance and appends a stock-in transaction
  in the same database transaction. Partial receipts are supported; cancelled
  orders cannot receive further goods.

## Running the server and tests

With the virtual environment active and local settings configured, run from
`backend/`:

```bash
uvicorn app.main:app --reload
```

Run the backend test suite from `backend/`:

```bash
python -m pytest
```

Most module tests use isolated SQLite databases; running the tests does not
apply Alembic migrations to Neon.

## Scope and limitations

- The company profile and ERP workflow support one company.
- Inventory is single-location. Warehouses and branches are not implemented.
- Creating or changing a sales order does not deduct inventory.
- Goods receipt against an approved purchase order is the purchase workflow
  that adds stock.
- Invoicing and payments are not implemented.
- Shipping is not implemented.
- Currency and tax fields are not modeled in purchase or sales documents.
