import argparse
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import mkstemp

from sqlalchemy import create_engine, insert, inspect, select
from sqlalchemy.exc import SQLAlchemyError

# Support direct script execution from a source checkout.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "backend"

from .config import PROJECT_ROOT, get_database_url
from .models import DEFAULT_ATTRIBUTE, REQUIRED_ATTRIBUTES, Character, User

SQLITE_PATH = PROJECT_ROOT / "instance" / "runemind.db"
TABLES = (User.__table__, Character.__table__)
LEGACY_COLUMNS = {
    table.name: [column for column in table.columns if column.name != "verification_status"]
    for table in TABLES
}
NEW_ATTRIBUTES = tuple(
    column.name for column in Character.__table__.columns
    if column.server_default is not None
)


class MigrationError(Exception):
    pass


def read_records(connection):
    connection.row_factory = sqlite3.Row
    if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise MigrationError("The SQLite integrity check failed.")

    records = {}
    for table in TABLES:
        rows = connection.execute(f"SELECT * FROM {table.name} ORDER BY id")
        records[table.name] = [
            {
                column.name: (
                    DEFAULT_ATTRIBUTE
                    if column.name in NEW_ATTRIBUTES
                    and (row.get(column.name) is None)
                    else row[column.name]
                )
                for column in LEGACY_COLUMNS[table.name]
            }
            for row in map(dict, rows)
        ]

    for row in records["characters"]:
        if any(row[name] is None for name in REQUIRED_ATTRIBUTES):
            raise MigrationError("A SQLite character is missing a required attribute.")
    return records


def load_sqlite(path, *, backup):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
        if not backup:
            source.execute("BEGIN")
            return read_records(source)

        descriptor, backup_name = mkstemp(
            prefix=f"{path.stem}_before_postgres_", suffix=".db", dir=path.parent
        )
        os.close(descriptor)
        with closing(sqlite3.connect(backup_name)) as snapshot:
            source.backup(snapshot)
            print(f"SQLite backup saved at {backup_name}", flush=True)
            return read_records(snapshot)


def verify_records(table, expected, actual, *, allow_extra):
    by_id = {row["id"]: row for row in actual}
    if (not allow_extra and len(actual) != len(expected)) or any(
        by_id.get(row["id"]) != row for row in expected
    ):
        raise MigrationError(
            f"PostgreSQL {table} differs from the SQLite snapshot. "
            "The migration will not overwrite existing records."
        )


def restart_sequence(connection, table):
    # PostgreSQL does not advance sequences when explicit IDs are inserted.
    # RESTART is transactional, so a failed migration also rolls this back.
    connection.exec_driver_sql(
        f"""
        DO $$
        DECLARE
            sequence_name regclass := pg_get_serial_sequence('{table.name}', 'id');
            next_id bigint := (SELECT GREATEST(COALESCE(MAX(id)::bigint, 0), 0) + 1
                               FROM {table.name});
        BEGIN
            IF sequence_name IS NULL THEN
                RAISE EXCEPTION 'Missing ID sequence';
            END IF;
            EXECUTE 'ALTER SEQUENCE ' || sequence_name || ' RESTART WITH ' || next_id;
        END
        $$;
        """
    )


def migrate(engine, records, *, verify_only):
    with engine.begin() as connection:
        if verify_only:
            connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        else:
            connection.exec_driver_sql("SET LOCAL lock_timeout = '10s'")
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(72807349217111001)")
            inspector = inspect(connection)
            if not inspector.has_table("users") or not any(
                column["name"] == "verification_status"
                for column in inspector.get_columns("users")
            ):
                raise MigrationError("Apply the Alembic schema before importing SQLite records.")
            connection.exec_driver_sql("LOCK TABLE users, characters IN ACCESS EXCLUSIVE MODE")
            for attribute in NEW_ATTRIBUTES:
                connection.exec_driver_sql(
                    f"ALTER TABLE characters ADD COLUMN IF NOT EXISTS {attribute} "
                    f"INTEGER NOT NULL DEFAULT {DEFAULT_ATTRIBUTE}"
                )

        actual = {
            table.name: list(connection.execute(select(*LEGACY_COLUMNS[table.name])).mappings())
            for table in TABLES
        }
        if not verify_only and not any(actual.values()):
            for table in TABLES:
                if records[table.name]:
                    rows = records[table.name]
                    if table is User.__table__:
                        rows = [dict(row, verification_status="legacy") for row in rows]
                    connection.execute(insert(table), rows)
                restart_sequence(connection, table)
                actual[table.name] = list(
                    connection.execute(select(*LEGACY_COLUMNS[table.name])).mappings()
                )

        for table in TABLES:
            verify_records(
                table.name, records[table.name], actual[table.name], allow_extra=verify_only
            )
        return connection.dialect.server_version_info


def main():
    parser = argparse.ArgumentParser(description="Import or verify RuneMind SQLite data.")
    parser.add_argument("--sqlite-path", type=Path, default=SQLITE_PATH)
    parser.add_argument("--verify", action="store_true", help="Compare records without writing.")
    args = parser.parse_args()

    try:
        url = get_database_url()
        if url.get_backend_name() != "postgresql":
            raise MigrationError("The destination must be PostgreSQL.")
        engine = create_engine(url, hide_parameters=True, connect_args={"connect_timeout": 5})
        try:
            # Authenticate before creating a local backup.
            with engine.connect():
                pass
            records = load_sqlite(args.sqlite_path, backup=not args.verify)
            version = migrate(engine, records, verify_only=args.verify)
        finally:
            engine.dispose()
    except MigrationError as exc:
        print(f"Migration stopped. {exc}", file=sys.stderr)
        return 1
    except (SQLAlchemyError, sqlite3.Error, OSError, ValueError, IndexError) as exc:
        sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
        detail = f", SQLSTATE {sqlstate}" if sqlstate else ""
        print(
            f"Migration stopped ({type(exc).__name__}{detail}). Check PostgreSQL "
            "authentication, database permissions, and the SQLite source path and schema.",
            file=sys.stderr,
        )
        return 1

    print(
        f"Verified {len(records['users'])} users and {len(records['characters'])} "
        f"characters on PostgreSQL {'.'.join(map(str, version))}."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
