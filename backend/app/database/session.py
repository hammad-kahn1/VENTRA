"""SQLAlchemy engine, sessions, and a minimal connectivity probe."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Build an engine on demand using DATABASE_URL without connecting to it."""
    database_url = get_settings().database_url
    if not database_url:
        raise RuntimeError("DATABASE_URL must be configured before database use.")
    try:
        url = make_url(database_url.get_secret_value())
        if url.drivername in {"postgres", "postgresql"}:
            url = url.set(drivername="postgresql+psycopg")
        return create_engine(url, pool_pre_ping=True)
    except (ImportError, ValueError, SQLAlchemyError) as exc:
        raise RuntimeError("Could not configure the database engine.") from exc


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return the process-wide factory for request-scoped database sessions."""
    return sessionmaker(bind=get_engine(), autoflush=False, autocommit=False)


def get_db_session() -> Generator[Session, None, None]:
    """Yield one request transaction, committing on success and rolling back on error."""
    with get_session_factory()() as session:
        with session.begin():
            yield session


def check_database_connection() -> bool:
    """Run a harmless SELECT 1; return no driver details to callers."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except (RuntimeError, SQLAlchemyError):
        return False
    return True
