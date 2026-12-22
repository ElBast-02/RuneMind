"""Work out a weapon's attack power from its upgrade level and the character's attributes.

This is the game's own formula, for one hand and without buffs. See docs/recommendation-engine.md.
For each damage type: base x upgrade, plus the same number x the sum of scaling x attribute curve.
"""

from math import floor

from .equipment_facts import requirements_for

UNMET_FACTOR = 0.6  # The game removes the bonus and 40% of the damage when a requirement is not met.


def attack_power(item, character, source, level):
    """Return the attack at this level, or None when the catalog does not record the upgrade data."""
    model = item.stats.get("attack_model")
    tables = (getattr(source, "provenance", None) or {}).get("weapon_tables")
    if not model or not tables or not item.stats.get("base_damage"):
        return None
    level = level or 0
    upgrades = tables["upgrades"][model["upgrades"]]
    if level >= len(upgrades["damage"]["physical"]):
        return None
    scaling = item.stats.get("scaling_coefficients", {})
    unmet = {name.lower() for name, _, _ in requirements_for(item, character) or []}
    base, bonus = {}, {}
    for kind, damage in item.stats["base_damage"].items():
        if damage <= 0:
            continue
        base[kind] = damage * upgrades["damage"][kind][level]
        attributes = model["scales_with"].get(kind, [])
        if unmet.intersection(attributes):
            base[kind], bonus[kind] = base[kind] * UNMET_FACTOR, 0
            continue
        curve = tables["curves"][model["curves"][kind]]
        bonus[kind] = base[kind] * sum(
            scaling.get(name, 0) * upgrades["scaling"][name][level] * curve[getattr(character, name) - 1] for name in attributes)
    damage = {kind: floor(base[kind] + bonus[kind]) for kind in base}
    return {"level": level, "damage": damage, "total": sum(damage.values()),
            "base": sum(map(floor, base.values())), "bonus": sum(map(floor, bonus.values()))}


def same_share_level(level, limit, other_limit):
    """Weapons stop at +10 or +25. The same share of the limit makes them comparable: +4 of 10 equals +10 of 25."""
    return round((level or 0) * (other_limit or 0) / limit) if limit else 0
