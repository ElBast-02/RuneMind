from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from backend.config import get_database_url


def run_migrations():
    existing = context.config.attributes.get("connection")
    if existing is not None:
        apply(existing)
        return
    engine = create_engine(get_database_url(), poolclass=NullPool, hide_parameters=True)
    try:
        with engine.connect() as connection:
            apply(connection)
    finally:
        engine.dispose()


def apply(connection):
    context.configure(connection=connection)
    with context.begin_transaction():
        if connection.dialect.name == "postgresql":
            connection.exec_driver_sql("SET LOCAL lock_timeout = '10s'")
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(72807349217111001)")
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("The baseline checks the existing database and requires an online connection.")
run_migrations()
