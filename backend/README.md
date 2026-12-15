# VENTRA Backend

FastAPI service foundation with versioned routes, environment settings, and a
lazy SQLAlchemy setup. The application does not connect to a database during
startup. Authentication and ERP features are not included yet.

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

The service provides `GET /health`, `GET /api/v1/health`, and interactive API
documentation at `/docs`.

## Test

```bash
pytest
```

Database access remains lazy. `app.database.session.get_engine()` builds a
SQLAlchemy engine from `DATABASE_URL` when called; it does not connect until
the engine is used. Neon CLI connection strings are normalized to Psycopg 3.
Never commit populated `.env` or `.env.local` files.
