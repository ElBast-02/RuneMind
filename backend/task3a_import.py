"""Validate and populate a disposable Task 3A PostgreSQL database with fictional records."""

import argparse
import json
import re
from pathlib import Path

from sqlalchemy import create_engine

from .config import get_database_url
from .import_equipment import ARMOR, HAND, read_catalog, write_catalog
from .models.equipment import SLOT_CATEGORIES

SCHEMA_REVISION = "0012_boss_assessments"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
ASSIGNABLE = frozenset(category for categories in SLOT_CATEGORIES.values() for category in categories)
# The generic catalog permits incomplete research entries. These are the
# minimum facts needed by the fictional demonstration.
REQUIRED_STATS = {
    "weapon": {"weight", "requirements", "base_damage"},
    "shield": {"weight", "requirements"},
    "catalyst": {"weight", "requirements", "scaling"},
    **{category: {"weight", "defenses"} for category in ARMOR},
    "talisman": {"weight", "effect"},
    "boss": {"damage_negation", "status_response"},
}
UPGRADE_LIMITS = {"standard": 25, "somber": 10}


def validate_pilot_stats(row):
    category, stats = row["category"], row["stats"]
    # read_catalog has already checked the supplied values and their types.
    # Test presence explicitly so a known numerical zero is accepted.
    missing = REQUIRED_STATS[category] - stats.keys()
    empty = {key for key in REQUIRED_STATS[category] & stats.keys() if stats[key] == {}}
    if missing or empty:
        raise ValueError(f"Pilot {category} {row['game_id']} needs: {', '.join(sorted(missing | empty))}.")
    if category in HAND:
        reinforcement = row["reinforcement"]
        if reinforcement not in (*UPGRADE_LIMITS, "none"):
            raise ValueError(f"Pilot {category} {row['game_id']} requires a reinforcement classification.")
        if reinforcement in UPGRADE_LIMITS and stats.get("upgrade_max") != UPGRADE_LIMITS[reinforcement]:
            raise ValueError(f"Pilot {category} {row['game_id']} has an incompatible upgrade maximum.")


def read_pilot(path, digest, *, task="3a"):
    source, rows, checksum = read_catalog(path, digest, fixture=True)
    patches = {"3a": "fictional-1", "3b": "fictional-2", "4": "fictional-4", "5": "fictional-5",
               "5j": "fictional-5j"}
    if (task not in patches or source["url"] != f"https://example.invalid/runemind-task{task}"
            or source.get("patch") != patches[task]
            or source["license"] != "RuneMind synthetic test fixture"
            or not source["revision"].startswith(f"task{task}-fictional-")):
        raise ValueError("Expected the fictional task source and regulation metadata.")
    equipment, encounters = (20, 3) if task == "5j" else (14, 2)
    if (len(rows) != equipment + encounters or sum(row["category"] in ASSIGNABLE for row in rows) != equipment
            or sum(row["category"] == "boss" for row in rows) != encounters):
        raise ValueError(f"Expected {equipment} fictional equipment records and {encounters} fictional encounters.")
    for row in rows:
        stats = row["stats"]
        if (not 2147000000 <= row["game_id"] <= 2147483647
                or not row["name"].startswith("Fictional ")
                or stats["evidence"] != source["url"] or stats["stat_evidence"] != source["url"]):
            raise ValueError("Each pilot record must identify its fictional source and statistics.")
        validate_pilot_stats(row)
    return source, rows, checksum


def check_address(url, target, *, task="3a"):
    if (task not in {"3a", "3b", "4", "5", "5j"} or not re.fullmatch(rf"runemind_test_task{task}_[a-z0-9_]+", target or "")
            or len(target) > 63 or url.database != target
            or url.get_backend_name() != "postgresql" or url.host not in LOOPBACK):
        raise ValueError("Expected the exact loopback PostgreSQL task database.")


def verify_target(connection, target, *, task="3a"):
    check_address(connection.engine.url, target, task=task)
    if connection.exec_driver_sql("SELECT current_database()").scalar_one() != target:
        raise ValueError("Connected database differs from the requested Task 3A target.")
    if connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() != SCHEMA_REVISION:
        raise ValueError(f"The isolated task database must be migrated to {SCHEMA_REVISION}.")


def populate(engine, target, path, digest):
    check_address(engine.url, target)
    snapshot = read_pilot(path, digest)
    with engine.begin() as connection:
        verify_target(connection, target)
        count = write_catalog(connection, snapshot, fixture=True)
    return summary(snapshot) | {"database": target, "records_written": count, "status": "committed"}


def summary(snapshot):
    source, rows, digest = snapshot
    return {
        "source_revision": source["revision"], "regulation": source["patch"], "sha256": digest,
        "equipment": sum(row["category"] in ASSIGNABLE for row in rows),
        "boss_encounters": sum(row["category"] == "boss" for row in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--sha256", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--database")
    args = parser.parse_args()
    if args.dry_run:
        report = summary(read_pilot(args.manifest, args.sha256)) | {"status": "validated", "records_written": 0}
    else:
        url = get_database_url().set(database=args.database)
        check_address(url, args.database)
        engine = create_engine(url, hide_parameters=True)
        try:
            report = populate(engine, args.database, args.manifest, args.sha256)
        finally:
            engine.dispose()
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
