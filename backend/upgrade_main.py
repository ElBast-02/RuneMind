"""Back up, rehearse and upgrade the main RuneMind database.

python -m backend.upgrade_main            Back up and rehearse. The main database is only read.
python -m backend.upgrade_main --apply    Do the same, then upgrade the main database.

The backup is restored into a separate copy, and the upgrade runs on that copy first. The main upgrade
is one transaction. If any existing record changes, it is undone.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError

from .config import PROJECT_ROOT, get_database_url

MAIN = "runemind"
BACKUPS = "~/RuneMind-Backups"
LOCAL = {"127.0.0.1", "localhost", "::1"}
COLUMNS = """SELECT table_name, column_name, data_type, character_maximum_length, is_nullable, column_default
    FROM information_schema.columns WHERE table_schema = 'public' ORDER BY table_name, ordinal_position"""
CONSTRAINTS = """SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid) FROM pg_constraint
    WHERE connamespace = 'public'::regnamespace AND contype <> 'n' ORDER BY 1, 2"""
INDEXES = "SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 1, 2"


def alembic_config():
    return Config(str(PROJECT_ROOT / "alembic.ini"))


def newest_revision():
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def check_main(url):
    if url.database != MAIN or url.host not in LOCAL or url.get_backend_name() != "postgresql":
        raise ValueError("The settings must point to the local main database named runemind.")
    return url


def digest(rows):
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def record_fingerprints(connection, tables=None, like=None):
    """Return the row count, a checksum of every row and the columns for each table.

    Pass an earlier result as like to check the same columns again, because an upgrade may add new ones.
    """
    if like is None:
        inspector = inspect(connection)
        tables = tables or [name for name in sorted(inspector.get_table_names()) if name != "alembic_version"]
        columns = {table: tuple(column["name"] for column in inspector.get_columns(table)) for table in tables}
    else:
        columns = {table: names for table, (_, _, names) in like.items()}
    result = {}
    for table, names in columns.items():
        listed = ", ".join(f'"{name}"' for name in names)
        rows = connection.execute(text(f'SELECT row_to_json(t)::text FROM (SELECT {listed} FROM "{table}") t')).scalars().all()
        result[table] = (len(rows), digest(sorted(rows)), names)
    return result


def schema_description(connection):
    return {name: [[None if value is None else str(value) for value in row] for row in connection.execute(text(query))]
            for name, query in (("columns", COLUMNS), ("constraints", CONSTRAINTS), ("indexes", INDEXES))}


def structure_names(schema):
    """PostgreSQL may word a restored rule differently, so compare full columns but only the names of rules and indexes."""
    return schema["columns"], [row[:2] for key in ("constraints", "indexes") for row in schema[key]]


def revision_of(connection):
    return connection.scalar(text("SELECT version_num FROM alembic_version"))


def upgrade_and_compare(connection):
    """Upgrade inside the caller's transaction. An error here makes the caller undo everything."""
    connection.execute(text("SET LOCAL lock_timeout = '10s'"))
    tables = [name for name in sorted(inspect(connection).get_table_names()) if name != "alembic_version"]
    # Other programs may still read, but nobody can change a record until this transaction ends.
    connection.execute(text("LOCK TABLE " + ", ".join(f'"{name}"' for name in tables) + " IN SHARE ROW EXCLUSIVE MODE"))
    before = record_fingerprints(connection, tables)
    config = alembic_config()
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
    if record_fingerprints(connection, like=before) != before:
        raise ValueError("An existing record changed, so the upgrade was undone.")
    return before


def postgres_tool(name):
    found = shutil.which(name)
    if found:
        return found
    installed = Path(os.environ.get("ProgramFiles", "C:/Program Files")).glob(f"PostgreSQL/*/bin/{name}.exe")
    versions = sorted(installed, key=lambda path: float(re.sub(r"[^0-9.]", "", path.parents[1].name) or 0))
    if not versions:
        raise ValueError(f"{name} was not found. Add the PostgreSQL bin folder to PATH.")
    return str(versions[-1])


def run_tool(name, url, *arguments):
    environment = dict(os.environ)
    if url.password:
        environment["PGPASSWORD"] = url.password
    subprocess.run([postgres_tool(name), "--host", url.host, "--port", str(url.port or 5432), "--username", url.username,
                    "--dbname", url.database, "--no-password", *arguments], env=environment, check=True)


def back_up(url, folder):
    folder = Path(folder).expanduser().resolve()
    if folder.is_relative_to(PROJECT_ROOT):
        raise ValueError("Choose a backup folder outside the project, so a backup is never committed.")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{url.database}-{datetime.now():%Y%m%d-%H%M%S}.dump"
    run_tool("pg_dump", url, "--format=custom", f"--file={path}")
    return path


def rehearse(url, backup):
    """Restore the backup into a new copy, upgrade the copy, then remove it."""
    copy = url.set(database=f"runemind_test_restore_{datetime.now():%Y%m%d%H%M%S}")
    server = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT", hide_parameters=True)
    engine = create_engine(copy, hide_parameters=True)
    try:
        with server.connect() as connection:
            connection.exec_driver_sql(f'CREATE DATABASE "{copy.database}"')
        try:
            run_tool("pg_restore", copy, "--exit-on-error", "--single-transaction", str(backup))
            with engine.begin() as connection:
                return upgrade_and_compare(connection), schema_description(connection)
        finally:
            engine.dispose()
            with server.connect() as connection:
                connection.exec_driver_sql(f'DROP DATABASE "{copy.database}"')
    finally:
        server.dispose()


def upgrade_main(url, folder, apply=False):
    head = newest_revision()
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            start = revision_of(connection)
        if start == head:
            print(f"{url.database} is already at {head}. Nothing to do.")
            return None
        print(f"{url.database} is at {start}. The target is {head}.")
        backup = back_up(url, folder)
        print(f"Backup: {backup} ({backup.stat().st_size} bytes)")
        records, schema = rehearse(url, backup)
        with engine.connect() as connection:
            if record_fingerprints(connection, like=records) != records:
                raise ValueError("The main database changed after the backup. Close RuneMind and run this again.")
        print("The backup restores, matches the main database and upgrades without changing a record.")
        if not apply:
            print("The main database was not changed. Add --apply to upgrade it.")
            return schema
        with engine.begin() as connection:
            if upgrade_and_compare(connection) != records:
                raise ValueError("The main database changed after the backup, so the upgrade was undone.")
            rehearsed, schema = schema, schema_description(connection)
            if structure_names(schema) != structure_names(rehearsed):
                raise ValueError("The new structure differs from the rehearsal, so the upgrade was undone.")
        with engine.connect() as connection:
            if (revision_of(connection), record_fingerprints(connection, like=records)) != (head, records):
                raise ValueError(f"The check after the upgrade failed. Keep the backup: {backup}")
        print(f"{url.database} is now at {head}. Every existing record is unchanged:")
        for table, (count, _, _) in records.items():
            print(f"  {table}: {count}")
        return schema
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="Upgrade the main database after the rehearsal")
    parser.add_argument("--backups", default=BACKUPS, help="Backup folder outside the project")
    parser.add_argument("--schema", type=Path, help="Write the new structure, without records, to this file")
    args = parser.parse_args()
    try:
        schema = upgrade_main(check_main(get_database_url()), args.backups, args.apply)
    except ValueError as error:
        parser.error(str(error))
    except (SQLAlchemyError, subprocess.CalledProcessError, OSError) as error:
        parser.error(f"Stopped. An unfinished change to the main database is undone. {getattr(error, 'orig', error)}")
    if schema and args.schema:
        args.schema.write_text(json.dumps(schema, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
