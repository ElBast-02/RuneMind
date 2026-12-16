"""Validate normalized parameter evidence offline and print aggregate findings."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re

from .import_equipment import STAT_KEYS, unique_object


def objects(payload, field):
    rows = payload.get(field)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"Expected an array of objects for {field}.")
    return rows


def identifier(value):
    return type(value) is int and 0 <= value <= 2_147_483_647


def between(value, minimum, maximum):
    return type(value) in (int, float) and minimum <= value <= maximum and math.isfinite(value)


def review(document, *, app, regulation):
    if not isinstance(document, dict) or type(document.get("schema")) is not int or document["schema"] != 1:
        raise ValueError("Unsupported parameter review schema.")
    provenance = document.get("provenance")
    if not isinstance(provenance, dict):
        raise ValueError("Expected parameter provenance.")
    if provenance.get("app") != app or provenance.get("regulation") != regulation:
        raise ValueError("Application or regulation version mismatch.")
    if (provenance.get("visibility") != "private"
            or provenance.get("origin") not in ("synthetic", "local-regulation")
            or any(not isinstance(provenance.get(key), str)
                   or not re.fullmatch(r"[a-fA-F0-9]{64}", provenance[key])
                   for key in ("input_sha256", "schema_sha256"))
            or not isinstance(provenance.get("tool"), str) or not provenance["tool"].strip()):
        raise ValueError("Incomplete provenance or unsupported visibility.")
    items = objects(document, "armaments")
    upgrades = objects(document, "reinforcement")
    issues = Counter()
    paths = defaultdict(set)
    for row in upgrades:
        path, level = row.get("path"), row.get("level")
        if not identifier(path) or type(level) is not int or not 0 <= level <= 255:
            issues["invalid reinforcement identity or level"] += 1
            continue
        if level in paths[path]:
            issues["duplicate reinforcement level"] += 1
        paths[path].add(level)
    for levels in paths.values():
        if levels != set(range(max(levels) + 1)):
            issues["non-contiguous reinforcement path"] += 1
    seen = set()
    for row in items:
        item_id = row.get("id")
        if not identifier(item_id):
            issues["invalid armament ID"] += 1
        elif item_id in seen:
            issues["duplicate armament ID"] += 1
        else:
            seen.add(item_id)
        if not between(row.get("weight"), 0, 1000):
            issues["missing or invalid weight"] += 1
        requirements = row.get("requirements")
        if (not isinstance(requirements, dict) or set(requirements) != set(STAT_KEYS)
                or any(type(value) is not int or not 0 <= value <= 99 for value in requirements.values())):
            issues["missing or invalid requirements"] += 1
        path = row.get("reinforcement_path")
        if "reinforcement_path" not in row:
            issues["missing reinforcement classification"] += 1
        elif path is not None and (not identifier(path) or path not in paths):
            issues["unresolved reinforcement reference"] += 1
    return {
        "armament_count": len(items), "reinforcement_count": len(upgrades),
        "issues": dict(sorted(issues.items())), "requires_independent_approval": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--app", required=True)
    parser.add_argument("--regulation", required=True)
    parser.add_argument("--sha256", help="Expected digest of the normalized input file")
    args = parser.parse_args()
    try:
        raw = args.input.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if args.sha256 is not None and digest != args.sha256.lower():
            raise ValueError("Normalized input digest mismatch.")
        result = review(json.loads(raw, object_pairs_hook=unique_object), app=args.app, regulation=args.regulation)
    except (OSError, ValueError):
        parser.exit(1, "Invalid parameter input, provenance, digest, or patch. Check the private worksheet.\n")
    print(json.dumps(result, indent=2))
    return 2 if result["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
