# VENTRA Backend

FastAPI service foundation with versioned routes, environment settings, SQLAlchemy,
and JWT-based identity and authentication. The application does not connect to a
database during startup.

## Install

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

The Neon CLI has linked this project and placed its environment variables in
`.env.local`. The app also accepts local settings from `.env`.

## Run

```bash
uvicorn app.main:app --reload
```

The service provides `GET /health`, `GET /health/database`,
`GET /api/v1/health`, and interactive API documentation at `/docs`. The
database health endpoint performs only `SELECT 1` and returns a generic 503
response when the database is unavailable.

## Test

```bash
pytest
```

Database access remains lazy. `app.database.session.get_engine()` builds a
SQLAlchemy engine from `DATABASE_URL` when called; it does not connect until
the engine is used. Use Neon’s pooled `DATABASE_URL` for application traffic
and the optional direct `DATABASE_URL_UNPOOLED` for Alembic. PostgreSQL URLs
are normalized to Psycopg 3. The declarative `Base` is available at
`app.database.base.Base`. The company profile is enforced as a single-row
table. Never commit populated `.env` or `.env.local` files.

## Migrations

From `backend/`, run `alembic upgrade head` after configuring the database
environment variables. The migrations create identity, company-profile, and
audit tables plus their role/permission definitions. They do not create admin
users or company data.

## Authentication

Set `JWT_SECRET_KEY` in the ignored `.env.local` file to a unique random value at
least 32 bytes long. `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` defaults to 15. Login is
available at `POST /api/v1/auth/login`; logout revokes the current access token at
`POST /api/v1/auth/logout`; `GET /api/v1/auth/me` returns the authenticated user's
public profile. `POST /api/v1/users` requires the server-side `users:create`
permission and creates a standard user.

After applying the reviewed identity migration, bootstrap the first administrator
interactively with `python -m app.bootstrap_admin --email admin@example.com` from
`backend/`. The command prompts for a password without echoing it and refuses to
create another administrator when one already exists. There are no default admin
credentials.

## Audit logs

Login successes and failures, logouts, user provisioning, role/permission
assignments, and company-profile changes append audit events in the same database
transaction as the action. Failed-login events omit account identifiers. The
writer accepts only approved metadata fields and never stores passwords, access
tokens, secret values, or company field values. Administrators
can read events at `GET /api/v1/audit-logs`; the API exposes no audit mutation
routes.
