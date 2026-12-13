"""Explicit migrations for application-owned tables."""

from alembic import context
from sqlalchemy import create_engine, pool

from bebshax.data.database import database_url
from bebshax.data.models import Base

QUEUE_TABLES = {"jobs", "jobs_schema_migrations"}


def include_name(name, type_, parent_names):
    return type_ != "table" or name not in QUEUE_TABLES


def run_migrations(**options):
    context.configure(
        target_metadata=Base.metadata,
        include_name=include_name,
        compare_server_default=True,
        **options,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations(url=database_url(), literal_binds=True)
else:
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            run_migrations(connection=connection)
    finally:
        engine.dispose()
