"""SQLAlchemy engine, sessions, and minimal connectivity/readiness probes."""

import logging
from collections.abc import Generator
from functools import lru_cache
from pathlib import Path

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parents[2]


@lru_cache
def get_engine() -> Engine:
    """Build the process-wide engine on demand without connecting to it."""
    return create_database_engine(get_settings())


def create_database_engine(settings: Settings) -> Engine:
    """Build an engine from settings (DATABASE_URL); does not open a connection."""
    database_url = settings.database_url
    if not database_url:
        raise RuntimeError("DATABASE_URL must be configured before database use.")
    try:
        url = make_url(database_url.get_secret_value())
        if url.drivername in {"postgres", "postgresql"}:
            url = url.set(drivername="postgresql+psycopg")
        options: dict[str, object] = {
            "pool_pre_ping": True,
            # Keep bound parameters (which can include business data or hashes)
            # out of exception messages and therefore out of logs.
            "hide_parameters": True,
        }
        if url.get_backend_name() == "postgresql":
            options.update(
                pool_size=settings.database_pool_size,
                max_overflow=settings.database_max_overflow,
                pool_timeout=settings.database_pool_timeout_seconds,
                pool_recycle=settings.database_pool_recycle_seconds,
                connect_args={
                    "connect_timeout": settings.database_connect_timeout_seconds,
                    "application_name": "ventra-api",
                    **(
                        {"prepare_threshold": None}
                        if settings.database_disable_prepared_statements
                        else {}
                    ),
                },
            )
        return create_engine(url, **options)
    except (ImportError, ValueError, SQLAlchemyError) as exc:
        raise RuntimeError("Could not configure the database engine.") from exc


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return the process-wide factory for request-scoped database sessions."""
    return sessionmaker(bind=get_engine(), autoflush=False, autocommit=False)


def get_db_session() -> Generator[Session, None, None]:
    """Yield one request transaction, committing on success and rolling back on error.

    Routes must depend on this with ``Depends(get_db_session, scope="function")``
    so the commit runs before the response is sent: a failed COMMIT (for
    example a deferred integrity trigger) then becomes an error response
    instead of a success response for data that was rolled back.
    """
    with get_session_factory()() as session:
        with session.begin():
            yield session


def check_database_connection() -> bool:
    """Run a harmless SELECT 1; return no driver details to callers."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except (RuntimeError, SQLAlchemyError):
        logger.warning("Database connectivity check failed.")
        return False
    return True


@lru_cache
def expected_migration_head() -> str | None:
    """Return the single Alembic head shipped with this code, or None if unknown."""
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        config = Config(str(_BACKEND_DIR / "alembic.ini"))
        config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
        heads = ScriptDirectory.from_config(config).get_heads()
    except Exception:  # pragma: no cover - packaging error
        logger.exception("Could not read the Alembic migration head.")
        return None
    return heads[0] if len(heads) == 1 else None


def check_database_readiness() -> str:
    """Return 'ok', 'unavailable', or 'migrations_pending' without driver details."""
    expected = expected_migration_head()
    try:
        with get_engine().connect() as connection:
            current = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalars().all()
    except (RuntimeError, SQLAlchemyError):
        logger.warning("Database readiness check failed.")
        return "unavailable"
    if expected is None or current != [expected]:
        logger.warning("Database schema revision does not match the deployed code.")
        return "migrations_pending"
    return "ok"
