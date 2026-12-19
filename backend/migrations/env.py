"""Alembic environment configured from the application settings."""

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.database.base import Base
import app.models  # noqa: F401 - register identity metadata for autogeneration

config = context.config
target_metadata = Base.metadata


def normalize_postgres_url(url: str) -> str:
    """Select the installed Psycopg 3 driver for standard PostgreSQL URLs."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def get_migration_url() -> str:
    """Prefer Neon’s direct URL for migrations, falling back to DATABASE_URL.

    Programmatic callers (the isolated PostgreSQL test harness) may pass an
    explicit URL in ``config.attributes["database_url"]``; it bypasses the
    environment and env files entirely.
    """
    explicit_url = config.attributes.get("database_url")
    if explicit_url:
        return normalize_postgres_url(str(explicit_url))
    settings = get_settings()
    url = settings.database_url_unpooled or settings.database_url
    if url is None:
        raise RuntimeError(
            "DATABASE_URL_UNPOOLED or DATABASE_URL must be configured for Alembic."
        )
    return normalize_postgres_url(url.get_secret_value())


def run_migrations_offline() -> None:
    """Configure migration rendering without opening a database connection."""
    url = get_migration_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations through a SQLAlchemy connection."""
    config.set_main_option("sqlalchemy.url", get_migration_url().replace("%", "%%"))
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        # Several migrations reuse identical textual SQL with the same bind
        # name but bind their values differently; with SQLAlchemy's compiled
        # cache a multi-step run (e.g. `downgrade base`) could reuse a compiled
        # form without the value. Migrations are one-off, so skip the cache.
        connection = connection.execution_options(compiled_cache=None)
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
