"""Lazy SQLAlchemy engine construction; no connection is made at import time."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Build an engine on demand using DATABASE_URL without connecting to it."""
    database_url = get_settings().database_url
    if not database_url:
        raise RuntimeError("DATABASE_URL must be configured before database use.")
    try:
        url = make_url(database_url)
        if url.drivername in {"postgres", "postgresql"}:
            url = url.set(drivername="postgresql+psycopg")
        return create_engine(url, pool_pre_ping=True)
    except (ImportError, ValueError, SQLAlchemyError) as exc:
        raise RuntimeError("Could not configure the database engine.") from exc
