"""Upgrade and import equipment atomically for an explicitly selected PostgreSQL database."""

import argparse
import hashlib
import re
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from .config import PROJECT_ROOT, get_database_url
from .import_equipment import read_catalog, write_catalog

PREVIOUS = "0005_accounts_activity"
TARGET = "0009_login_sessions"
PRESERVE = (
    "users", "characters", "active_characters", "activity_events",
    "verification_challenges", "password_resets", "auth_rate_limits",
)


def snapshot(connection, columns):
    result = {}
    for table in PRESERVE:
        quoting = connection.dialect.identifier_preparer.quote
        fields = ", ".join(quoting(name) for name in columns[table])
        rows = sorted(map(repr, connection.exec_driver_sql(f"SELECT {fields} FROM {table}")))
        result[table] = (len(rows), hashlib.sha256(repr(rows).encode()).hexdigest())
    return result


def release(engine, catalog, *, fixture=False):
    with engine.begin() as connection:
        connection.exec_driver_sql("SET LOCAL lock_timeout = '10s'")
        connection.exec_driver_sql("SELECT pg_advisory_xact_lock(72807349217111001)")
        revision = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
        if revision != PREVIOUS:
            raise RuntimeError(f"Expected revision {PREVIOUS}, found {revision}.")
        # Keep the app stopped during rollout. Lock known tables as a second line of protection.
        tables = ", ".join((*PRESERVE, "alembic_version"))
        connection.exec_driver_sql(f"LOCK TABLE {tables} IN SHARE ROW EXCLUSIVE MODE")
        inspector = inspect(connection)
        columns = {table: [field["name"] for field in inspector.get_columns(table)] for table in PRESERVE}
        before = snapshot(connection, columns)
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, TARGET)
        count = write_catalog(connection, catalog, fixture=fixture)
        number = connection.exec_driver_sql("SELECT COUNT(*) FROM catalog_items").scalar_one()
        after = snapshot(connection, columns)
        if before != after or number != count:
            raise RuntimeError("Preservation or catalog validation failed. The transaction was rolled back.")
        if connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() != TARGET:
            raise RuntimeError("The Alembic revision was not updated.")
    return before, count, catalog[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--database", required=True)
    parser.add_argument("--confirm-production", action="store_true")
    parser.add_argument("--sha256", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--approval-ref")
    mode.add_argument("--fixture", action="store_true")
    args = parser.parse_args()
    url = get_database_url()
    if url.get_backend_name() != "postgresql":
        parser.error("The configured backend must be PostgreSQL.")
    if args.confirm_production:
        if args.fixture or args.database != url.database or args.database != "runemind":
            parser.error("Production authorization requires the exact configured runemind database.")
    elif args.database == url.database or not re.fullmatch(r"runemind_test_[a-z0-9_]+", args.database):
        parser.error("Specify an isolated runemind_test_* database for rehearsal.")
    catalog = read_catalog(args.source, args.sha256, args.approval_ref, args.fixture)
    engine = create_engine(url.set(database=args.database), hide_parameters=True)
    try:
        preserved, catalog_count, digest = release(engine, catalog, fixture=args.fixture)
        print(f"Database {args.database} is at {TARGET}. Preserved rows and checksums match.")
        for table, (count, checksum) in preserved.items():
            print(f"{table}: {count}, SHA-256 {checksum}")
        print(f"Catalog: {catalog_count} rows, SHA-256 {digest}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
