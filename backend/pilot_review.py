"""Offline evidence review. This module never connects to PostgreSQL."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from .import_equipment import HAND, STAT_KEYS, https, label, namespace, unique_object, validate_stats

PATCH = "1.17"
TASK3B_TARGET = {"platform": "Steam", "app": "1.17.2", "regulation": "1.17.3", "binder": "11730034"}
PLAN = Counter(weapon=4, shield=2, catalyst=2, head=1, chest=1, arms=1, legs=1, talisman=2, boss=2)


def required(category):
    if category == "boss":
        return {"damage_negation", "status_response"}
    if category == "talisman":
        return {"weight", "effect"}
    if category in {"weapon", "shield", "catalyst"}:
        return {"weight", "requirements"}
    return {"weight", "defenses"}


def review(data):
    items = data.get("candidates") if isinstance(data, dict) else None
    if not isinstance(items, list) or any(
        not isinstance(row, dict) or not isinstance(row.get("category"), str)
        or not label(row.get("name")) or not isinstance(row.get("fields"), dict)
        for row in items
    ):
        raise ValueError("Expected a candidates array with names, categories and evidence objects.")
    if Counter(x["category"] for x in items) != PLAN:
        raise ValueError("Pilot must contain the 16 specified candidate slots.")
    if "schema" in data and (type(data["schema"]) is not int or data["schema"] != 2):
        raise ValueError("Unsupported candidate worksheet schema.")
    modern = data.get("schema") == 2
    if modern and data.get("target") != TASK3B_TARGET:
        raise ValueError("Task 3B worksheet must identify the confirmed application, regulation and binder.")
    patch = TASK3B_TARGET["regulation"] if modern else PATCH
    app = TASK3B_TARGET["app"] if modern else PATCH
    seen, names, report = set(), set(), []
    for row in items:
        cat, name, uid = row["category"], row["name"].strip(), row.get("id")
        key = (cat, name.casefold())
        if not name or key in names:
            raise ValueError("Empty or duplicate candidate name")
        names.add(key)
        problems = []
        if uid is None:
            problems.append("unmapped ID")
        else:
            if type(uid) is not int or not 0 < uid <= 2147483647:
                raise ValueError("Invalid game ID")
            identity = (namespace(cat), uid)
            if identity in seen:
                raise ValueError("Invalid or duplicate game ID")
            seen.add(identity)
        for field, expected in (("scope", "base_game"), ("platform", "Steam"),
                                ("app", app), ("regulation", patch)):
            if row.get(field) != expected:
                problems.append(field)
        for field in ("identity_url", "permission_url", "patch_url"):
            if not https(row.get(field)):
                problems.append(field)
        if not label(row.get("permission_reference"), 300) or row.get("rights_review") != "documented":
            problems.append("reuse evidence")
        stats = row.get("stats")
        if not validate_stats(stats, cat):
            raise ValueError("Invalid stats for " + name)
        if cat in HAND and "requirements" in stats and set(stats["requirements"]) != set(STAT_KEYS):
            problems.append("incomplete requirements")
        needed = required(cat)
        observations = dict(stats)
        if modern:
            needed |= {"identity", "scope"}
            observations.update(identity={"id": uid, "name": name}, scope=row.get("scope"))
            if cat == "boss":
                needed |= {"encounter", "health", "flat_defense"}
                if "phase" not in stats.get("encounter", {}):
                    problems.append("encounter phase")
            else:
                needed.add("acquisition")
            if cat in HAND:
                needed |= {"reinforcement", "scaling_coefficients", "base_damage"}
                reinforcement = row.get("reinforcement")
                observations["reinforcement"] = reinforcement
                limits = {"standard": 25, "somber": 10}
                if reinforcement not in (*limits, "none"):
                    problems.append("reinforcement classification")
                elif reinforcement in limits and stats.get("upgrade_max") != limits[reinforcement]:
                    problems.append("reinforcement maximum")
                elif reinforcement == "none" and "upgrade_max" in stats:
                    problems.append("non-reinforceable maximum")
                if cat == "shield":
                    needed.add("guard")
        for field in sorted(needed | set(observations)):
            if field not in observations:
                problems.append("missing " + field)
                continue
            proof = row["fields"].get(field, {})
            if not (isinstance(proof, dict) and https(proof.get("url"))
                    and label(proof.get("locator")) and label(proof.get("units"))
                    and proof.get("regulation") == patch and proof.get("status") == "verified"
                    and json.dumps(proof.get("observed"), sort_keys=True) == json.dumps(observations[field], sort_keys=True)):
                problems.append("verify " + field)
        report.append(dict(name=name, category=cat, gaps=problems))
    return {"blocked": sum(bool(x["gaps"]) for x in report),
            "requires_independent_approval": True, "records": report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worksheet", type=Path)
    parser.add_argument("--sha256", help="independently recorded digest of the exact worksheet bytes")
    args = parser.parse_args()
    try:
        raw = args.worksheet.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if args.sha256 is not None and args.sha256.lower() != digest:
            raise ValueError("Worksheet SHA-256 mismatch")
        results = review(json.loads(raw, object_pairs_hook=unique_object))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Invalid review worksheet: {exc}\n")
    results["worksheet_sha256"] = digest
    print(json.dumps(results, indent=2))
    return 2 if results["blocked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
