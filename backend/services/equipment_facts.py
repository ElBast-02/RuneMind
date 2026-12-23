"""Read-only shared equipment compatibility and load calculations."""

from decimal import Decimal

from ..models.equipment import SPELLS, STAT_KEYS

HIGHEST_ATTRIBUTE = 99


def requirements_for(item, character):
    requirements = item.stats.get("requirements")
    if requirements is None:
        return None
    return [(name.title(), getattr(character, name), minimum)
            for name, minimum in requirements.items()
            if name in STAT_KEYS and getattr(character, name) < minimum]


def upgrade_valid(item, level):
    if level is None:
        return True
    maximum = item.stats.get("upgrade_max")
    return (item.category in {"weapon", "shield", "catalyst"}
            and getattr(item, "reinforcement", None) != "none"
            and type(maximum) is int and 0 <= maximum <= 255
            and type(level) is int and 0 <= level <= maximum)


def load_limit(assigned, curve, endurance):
    """The highest weight before overload, or None when it is not recorded.

    A talisman can add Endurance or multiply the limit. Several multipliers work together.
    """
    factor = Decimal(1)
    for item in assigned.values():
        effect = item.stats.get("load_effect", {}) if item.category == "talisman" else {}
        endurance += effect.get("endurance", 0)
        factor *= Decimal(str(effect.get("multiplier", 1)))
    limit = curve.get(str(min(endurance, HIGHEST_ATTRIBUTE)))
    return None if limit is None else (Decimal(str(limit)) * factor).quantize(Decimal("0.1"))


def equipment_load(character, assigned, visible_sources):
    # Spells weigh nothing.
    items = [item for item in assigned.values() if item.category not in SPELLS]
    if any(item.source_revision not in visible_sources or item.stats.get("weight") is None for item in items):
        return {"reason": "The weight of an equipped item is not recorded, so the load is left out."}
    weight = sum((Decimal(str(item.stats["weight"])) for item in items), Decimal(0))
    if any(item.category == "talisman" and item.stats.get("load_neutral") is not True
           and not item.stats.get("load_effect") for item in items):
        return {"weight": weight, "reason": "The effect of a talisman on the load limit is not recorded."}
    revisions = {item.source_revision for item in items} or set(visible_sources)
    if len(revisions) != 1:
        return {"weight": weight, "reason": "Your items come from different catalogs. Choose them again to see the load."}
    source = visible_sources[next(iter(revisions))]
    capacity = load_limit(assigned, source.provenance.get("endurance_capacity", {}), character.endurance)
    if capacity is None:
        return {"weight": weight, "reason": "The load limit for your Endurance is not recorded."}
    ratio = weight / capacity * 100
    band = next((name for cutoff, name in ((30, "Light"), (70, "Medium"), (100, "Heavy"))
                 if weight * 100 < capacity * cutoff), "Overloaded")
    return {"weight": weight, "capacity": capacity, "ratio": ratio.quantize(Decimal("0.001")), "band": band}
