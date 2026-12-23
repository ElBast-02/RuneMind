"""Import an explicitly reviewed, checksum-pinned catalog snapshot."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import create_engine

from .config import get_database_url
from .models.equipment import (
    CATEGORIES, DAMAGE_TYPES, SLOT_CATEGORIES, SPELLS, STAT_KEYS, STATUS_TYPES,
    CatalogItem, CatalogSource, ItemCategory, SlotCategory,
)

DEFENSE = (*DAMAGE_TYPES, "strike", "slash", "pierce", "immunity", "robustness", "focus", "vitality", "poise")
HAND = {"weapon", "shield", "catalyst"}
ARMOR = {"head", "chest", "arms", "legs"}
STAT_FIELDS = {"requirements", "weight", "base_damage", "scaling", "defenses", "effect",
               "upgrade_max", "load_neutral", "load_effect", "attack_model", "status_buildup", "damage_negation", "status_response",
               "acquisition", "encounter", "health", "flat_defense", "scaling_coefficients", "guard",
               "status_threshold", "notes", "fp_cost", "memory_slots"}
PHYSICAL_TYPES = ("strike", "slash", "pierce")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def label(value, maximum=180):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum and "\x00" not in value


def https(value):
    if not label(value, 300):
        return False
    url = urlsplit(value)
    return url.scheme == "https" and bool(url.hostname) and not url.username and not url.password


def number(value, minimum, maximum):
    return type(value) in {int, float} and minimum <= value <= maximum


def numeric_map(value, keys, minimum, maximum, integers=False):
    return isinstance(value, dict) and bool(value) and set(value) <= set(keys) and all(
        number(x, minimum, maximum) and (not integers or type(x) is int) for x in value.values()
    )


def validate_stats(value, category):
    if not isinstance(value, dict) or not set(value) <= STAT_FIELDS:
        return False
    checks = {
        "requirements": lambda v: (category in HAND or category in SPELLS)
        and (v == {} or numeric_map(v, STAT_KEYS, 0, 99, True)),
        "weight": lambda v: category in (HAND | ARMOR | {"talisman"}) and number(v, 0, 1000),
        "base_damage": lambda v: category in HAND and numeric_map(v, DAMAGE_TYPES, 0, 10000, True),
        "status_buildup": lambda v: category in HAND and numeric_map(v, STATUS_TYPES, 0, 10000, True),
        "damage_negation": lambda v: category == "boss" and numeric_map(v, (*DAMAGE_TYPES, *PHYSICAL_TYPES), -100, 100),
        "status_threshold": lambda v: category == "boss" and (v == {} or numeric_map(v, STATUS_TYPES, 1, 100000, True)),
        "notes": lambda v: isinstance(v, list) and bool(v) and all(label(text, 300) for text in v),
        "status_response": lambda v: category == "boss" and isinstance(v, dict) and bool(v)
        and set(v) <= set(STATUS_TYPES) and all(mode in ("immune", "susceptible") for mode in v.values()),
        "scaling": lambda v: category in HAND and isinstance(v, dict) and bool(v)
        and set(v) <= set(STAT_KEYS) and all(grade in ("S", "A", "B", "C", "D", "E", "-") for grade in v.values()),
        "defenses": lambda v: category in ARMOR and numeric_map(v, DEFENSE, -100, 10000),
        "effect": lambda v: category in SPELLS | {"talisman"} and label(v, 500),
        "upgrade_max": lambda v: category in HAND and type(v) is int and 0 <= v <= 255,
        "load_neutral": lambda v: category == "talisman" and type(v) is bool,
        "load_effect": lambda v: category == "talisman" and isinstance(v, dict) and len(v) == 1
        and (number(v.get("multiplier"), 1, 2) or (type(v.get("endurance")) is int and 1 <= v["endurance"] <= 98)),
        "attack_model": lambda v: category in HAND and isinstance(v, dict) and set(v) == {"upgrades", "curves", "scales_with"}
        and label(v["upgrades"], 20) and isinstance(v["curves"], dict) and set(v["curves"]) == set(DAMAGE_TYPES)
        and all(label(curve, 20) for curve in v["curves"].values())
        and isinstance(v["scales_with"], dict) and set(v["scales_with"]) == set(DAMAGE_TYPES)
        and all(isinstance(names, list) and set(names) <= set(STAT_KEYS) for names in v["scales_with"].values()),
        "acquisition": lambda v: category != "boss" and isinstance(v, dict)
        and set(v) == {"location", "condition"} and all(label(text, 500) for text in v.values()),
        "encounter": lambda v: category == "boss" and isinstance(v, dict)
        and {"location", "cycle"} <= set(v) <= {"location", "cycle", "phase"}
        and label(v["location"]) and type(v["cycle"]) is int and 1 <= v["cycle"] <= 8
        and ("phase" not in v or label(v["phase"])),
        "health": lambda v: category == "boss" and type(v) is int and 1 <= v <= 10000000,
        "flat_defense": lambda v: category == "boss" and numeric_map(v, DAMAGE_TYPES, 0, 10000, True),
        "scaling_coefficients": lambda v: category in HAND and numeric_map(v, STAT_KEYS, 0, 100),
        "fp_cost": lambda v: category in SPELLS and type(v) is int and 0 <= v <= 1000,
        "memory_slots": lambda v: category in SPELLS and type(v) is int and 1 <= v <= 10,
        "guard": lambda v: category in HAND and numeric_map(v, (*DAMAGE_TYPES, "boost"), 0, 1000),
    }
    return all(checks[key](item) for key, item in value.items())


def namespace(category):
    if category in HAND | {"ammo"}:
        return "weapon"
    if category in ARMOR:
        return "armor"
    if category in SPELLS:
        return "magic"
    if category in {"spirit_ash", "consumable", "flask", "crystal_tear", "reference"}:
        return "goods"
    return category


def read_catalog(path, expected_digest, approval=None, fixture=False):
    raw = path.read_bytes()
    checksum = hashlib.sha256(raw).hexdigest()
    if checksum != expected_digest:
        raise ValueError("Catalog bytes do not match the independently supplied SHA-256.")
    data = json.loads(raw, object_pairs_hook=unique_object)
    return validated_catalog(data, checksum, "fixture" if fixture else "approved", approval)


def validated_catalog(data, checksum, mode, approval=None):
    """Check a manifest. Mode is approved, fixture (made up) or research (private, not approved)."""
    fixture = mode == "fixture"
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1:
        raise ValueError("Unsupported catalog manifest schema.")
    source = data.get("source")
    if not isinstance(source, dict) or not https(source.get("url")) or not label(source.get("license"), 100):
        raise ValueError("The source URL and license are required.")
    revision = source.get("revision", "")
    if not isinstance(revision, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}", revision):
        raise ValueError("Invalid source revision.")
    scope = "fixture" if fixture else "base_game"
    if source.get("scope") != scope:
        raise ValueError("The manifest scope does not match the import mode.")
    if mode == "approved" and (not label(approval, 300) or approval != source.get("permission_reference")):
        raise ValueError("Supply a matching approval reference.")
    if not fixture and (not https(source.get("license_url")) or not label(source.get("patch"), 30)):
        raise ValueError("Supply reviewed license evidence and a pinned patch.")
    curve = source.get("endurance_capacity", {})
    if not isinstance(curve, dict) or any(key not in {str(n) for n in range(1, 100)}
                                          or not number(capacity, 0.001, 1000)
                                          for key, capacity in curve.items()):
        raise ValueError("Invalid Endurance capacity curve.")
    if curve and not https(source.get("capacity_evidence")):
        raise ValueError("The capacity curve requires source evidence.")
    if not isinstance(data.get("items"), list) or not data["items"]:
        raise ValueError("A catalog must contain items.")
    keys = set()
    rows = []
    for index, item in enumerate(data["items"], 1):
        if not isinstance(item, dict):
            raise ValueError(f"Item {index} must be an object.")
        category, game_id = item.get("category"), item.get("id")
        if (not isinstance(category, str) or category not in CATEGORIES
                or type(game_id) is not int or not 0 < game_id <= 2147483647
                or not label(item.get("name")) or item.get("scope") != scope
                or not https(item.get("evidence"))):
            raise ValueError(f"Invalid identity, scope, or acquisition evidence at item {index}.")
        key = namespace(category), game_id
        if key in keys:
            raise ValueError(f"Duplicate game parameter ID {key}.")
        keys.add(key)
        stats = item.get("stats", {})
        if not validate_stats(stats, category) or (stats and not https(item.get("stat_evidence"))):
            raise ValueError(f"Invalid or undocumented statistics at item {index}.")
        reinforcement, item_type = item.get("reinforcement"), item.get("type")
        if (reinforcement not in (None, "none", "standard", "somber")
                or (reinforcement is not None and category not in HAND | {"ammo"})
                or (item_type is not None and not label(item_type, 60))):
            raise ValueError(f"Invalid reinforcement or item type at item {index}.")
        if reinforcement == "none" and "upgrade_max" in stats:
            raise ValueError(f"Non-reinforceable item {index} declares an upgrade maximum.")
        rows.append(dict(category=category, game_id=game_id, name=item["name"].strip(),
                         item_type=item_type, reinforcement=reinforcement, source_revision=revision,
                         stats=stats | {"evidence": item["evidence"], "stat_evidence": item.get("stat_evidence")}))
    return source, rows, checksum


def write_catalog(conn, snapshot, *, fixture=False, mode=None):
    source, rows, digest = snapshot
    mode = mode or ("fixture" if fixture else "approved")
    # Made-up and private rows may only replace rows of their own kind.
    replaceable = {"fixture": {"fixture"}, "research": {"research", "retired"}}.get(mode)
    revision = source["revision"]
    conn.execute(text("SELECT pg_advisory_xact_lock(72807349217111002)"))
    previous = conn.execute(select(CatalogSource.__table__).where(CatalogSource.revision == revision)).first()
    if previous and (previous.digest != digest or previous.provenance != source):
        raise ValueError("This revision is already recorded with different bytes or provenance.")
    if previous and previous.availability not in {mode, "retired"}:
        raise ValueError("This revision belongs to a different catalog trust class.")
    categories = ItemCategory.__table__
    conn.execute(insert(categories).on_conflict_do_nothing(),
                 [dict(code=key, name=name) for key, name in CATEGORIES.items()])
    conn.execute(insert(SlotCategory.__table__).on_conflict_do_nothing(),
                 [dict(slot=slot, category=category) for slot, groups in SLOT_CATEGORIES.items() for category in groups])
    existing = conn.execute(select(CatalogItem.category, CatalogItem.game_id, CatalogSource.availability)
                            .join(CatalogSource, CatalogItem.source_revision == CatalogSource.revision)).all()
    incoming = {(namespace(row["category"]), row["game_id"]): row["category"] for row in rows}
    for category, game_id, availability in existing:
        replacement = incoming.get((namespace(category), game_id))
        if replacement is not None and (replacement != category or (replaceable and availability not in replaceable)):
            raise ValueError("Existing equipment identity needs reconciliation before replacement.")
    sources = CatalogSource.__table__
    conn.execute(update(sources).where(sources.c.availability == mode, sources.c.revision != revision)
                 .values(availability="retired"))
    conn.execute(insert(sources).values(revision=revision, url=source["url"], digest=digest, availability=mode,
                                       provenance=source).on_conflict_do_update(
                                           index_elements=["revision"], set_={"availability": mode}))
    table = CatalogItem.__table__
    statement = insert(table)
    conn.execute(statement.on_conflict_do_update(index_elements=["category", "game_id"],
                 set_={key: getattr(statement.excluded, key)
                       for key in ("name", "item_type", "reinforcement", "source_revision", "stats")}), rows)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--database", required=True)
    parser.add_argument("--sha256", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture", action="store_true")
    mode.add_argument("--approval-ref")
    args = parser.parse_args()
    url = get_database_url()
    if (url.get_backend_name() != "postgresql" or args.database == url.database
            or not re.fullmatch(r"runemind_(equipment|test)_[a-z0-9_]+", args.database)):
        parser.error("Specify an isolated runemind_equipment_* or runemind_test_* database.")
    snapshot = read_catalog(args.manifest, args.sha256, args.approval_ref, args.fixture)
    engine = create_engine(url.set(database=args.database), hide_parameters=True)
    try:
        with engine.begin() as conn:
            count = write_catalog(conn, snapshot, fixture=args.fixture)
        print(f"Imported {count} catalog records, SHA-256 {snapshot[2]}.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
