"""Offline reconciliation helpers for private RuneMind research."""

from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re

from .import_equipment import unique_object

ATTRIBUTES = ("str", "dex", "int", "fai", "arc")


def read_pinned_json(path, expected_sha256):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256.lower():
        raise ValueError("Source checksum mismatch.")
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_number)


def reject_number(_):
    raise ValueError("Non-finite JSON number.")


def number(value, minimum=Decimal(0), maximum=Decimal(10_000_000)):
    if type(value) not in (int, float, str, Decimal):
        raise ValueError("Invalid numeric type.")
    try:
        parsed = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal value.") from exc
    if not parsed.is_finite() or not minimum <= parsed <= maximum:
        raise ValueError("Numeric value outside the permitted range.")
    return parsed


def identity(value):
    if type(value) is not int or not 0 <= value <= 2_147_483_647:
        raise ValueError("Invalid parameter identifier.")
    return value


def requirements(values, *, documented_sparse=False):
    if not isinstance(values, dict) or set(values) - set(ATTRIBUTES):
        raise ValueError("Invalid attribute map.")
    result = {}
    for key in ATTRIBUTES:
        value = values.get(key, 0 if documented_sparse else None)
        if value is not None and (type(value) is not int or not 0 <= value <= 99):
            raise ValueError("Invalid attribute requirement.")
        result[key] = value
    return result


def validate_armament(row, expected_patch, category_types):
    if row.get("patch") != expected_patch:
        raise ValueError("Patch mismatch.")
    if not isinstance(row.get("source"), str) or not row["source"].strip():
        raise ValueError("Missing source.")
    raw_id = identity(row.get("id"))
    weapon_type = identity(row.get("type"))
    category = category_types.get(weapon_type)
    if category is None or row.get("category") != category:
        raise ValueError("Unresolved or incorrect category.")
    weight = number(row.get("weight"), maximum=Decimal(1000))
    return {"id": raw_id, "category": category, "weight": str(weight.normalize()),
            "requirements": requirements(row.get("requirements"))}


def index_rows(rows):
    index = {}
    for row in rows:
        key = identity(row.get("id"))
        if key in index:
            raise ValueError("Duplicate ID in parameter namespace.")
        index[key] = row
    return index


def validate_upgrade(level, maximum):
    if type(level) is not int or type(maximum) is not int or not 0 <= level <= maximum <= 255:
        raise ValueError("Unknown or invalid upgrade level.")
    return level


def boss_key(row):
    slug = row.get("id")
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Invalid encounter identifier.")
    for field in ("location", "cycle"):
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError("Incomplete encounter mapping.")
    return slug, row["location"], row["cycle"]


def differences(local, external):
    """Keep missing values distinct from sourced zeroes."""
    return {key: ("unknown" if local.get(key) is None or external.get(key) is None
                  else "agree" if local[key] == external[key] else "conflict")
            for key in sorted(local.keys() | external.keys())}


def comparison_counts(rows):
    return dict(sorted(Counter(state for row in rows for state in row.values()).items()))


def apply_factors(base, factors, *, scale=0, truncate=False):
    value = number(base)
    for factor in factors:
        value *= number(factor)
    return value.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_DOWN if truncate else ROUND_HALF_UP)


def load_band(weight, capacity):
    weight, capacity = number(weight), number(capacity)
    if capacity == 0:
        raise ValueError("Load capacity must be positive.")
    percentage = weight * 100 / capacity
    for boundary, label in ((30, "Light"), (70, "Medium"), (100, "Heavy")):
        if weight * 100 < capacity * boundary:
            return percentage, label
    return percentage, "Overloaded"
