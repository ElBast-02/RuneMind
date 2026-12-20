"""Stage the Task 3B website exclusively with a fictional catalog."""

import argparse
import json
from pathlib import Path

from sqlalchemy import create_engine

from .config import get_database_url
from .import_equipment import write_catalog
from .task3a_import import check_address, read_pilot, summary, verify_target


def populate(engine, target, path, digest, *, task="3b"):
    if task not in {"3b", "4", "5", "5j"}:
        raise ValueError("Choose a supported fictional task population.")
    check_address(engine.url, target, task=task)
    snapshot = read_pilot(path, digest, task=task)
    with engine.begin() as connection:
        verify_target(connection, target, task=task)
        count = write_catalog(connection, snapshot, fixture=True)
    return summary(snapshot) | {"database": target, "records_written": count, "status": "committed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--task", choices=("3b", "4", "5", "5j"), default="3b")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--database")
    args = parser.parse_args()
    if args.dry_run:
        report = summary(read_pilot(args.manifest, args.sha256, task=args.task)) | {
            "records_written": 0, "status": "validated",
        }
    else:
        url = get_database_url().set(database=args.database)
        check_address(url, args.database, task=args.task)
        engine = create_engine(url, hide_parameters=True)
        try:
            report = populate(engine, args.database, args.manifest, args.sha256, task=args.task)
        finally:
            engine.dispose()
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
