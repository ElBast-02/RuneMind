"""Work out a weapon's attack power, or the spell power of a staff or seal, from its upgrade level
and the character's attributes.

This is the game's own formula, for one hand and without buffs. See docs/recommendation-engine.md.
For each damage type: base x upgrade, plus the same number x the sum of scaling x attribute curve.
Spell power starts at 100 instead of a base damage.
"""

from math import floor

from .equipment_facts import requirements_for

UNMET_FACTOR = 0.6  # The game removes the bonus and 40% of the damage when a requirement is not met.
SPELL_BASE = 100


def upgrade_tables(item, source, level):
    """Return the shared tables and this item's upgrade path, or None when they are not recorded for this level."""
    model = item.stats.get("attack_model")
    tables = (getattr(source, "provenance", None) or {}).get("weapon_tables")
    if not model or not tables:
        return None
    upgrades = tables["upgrades"][model["upgrades"]]
    return (tables, upgrades) if level < len(upgrades["damage"]["physical"]) else None


def attribute_bonus(item, character, tables, upgrades, kind, level):
    """The share that the attributes add for one damage type, such as 0.33. None when a requirement is not met."""
    model, scaling = item.stats["attack_model"], item.stats.get("scaling_coefficients", {})
    attributes = model["scales_with"].get(kind, [])
    unmet = {name.lower() for name, _, _ in requirements_for(item, character) or []}
    if unmet.intersection(attributes):
        return None
    curve = tables["curves"][model["curves"][kind]]
    return sum(scaling.get(name, 0) * upgrades["scaling"][name][level] * curve[getattr(character, name) - 1] for name in attributes)


def attack_power(item, character, source, level):
    """Return the attack at this level, or None when the catalog does not record the upgrade data."""
    level = level or 0
    found = upgrade_tables(item, source, level)
    if not found or not item.stats.get("base_damage"):
        return None
    tables, upgrades = found
    base, bonus = {}, {}
    for kind, damage in item.stats["base_damage"].items():
        if damage <= 0:
            continue
        base[kind] = damage * upgrades["damage"][kind][level]
        share = attribute_bonus(item, character, tables, upgrades, kind, level)
        if share is None:
            base[kind], bonus[kind] = base[kind] * UNMET_FACTOR, 0
        else:
            bonus[kind] = base[kind] * share
    damage = {kind: floor(base[kind] + bonus[kind]) for kind in base}
    return {"level": level, "damage": damage, "total": sum(damage.values()),
            "base": sum(map(floor, base.values())), "bonus": sum(map(floor, bonus.values()))}


def spell_power(item, character, source, level):
    """Return the number that the game calls Sorc Scaling on a staff and Incant Scaling on a seal."""
    level = level or 0
    found = upgrade_tables(item, source, level)
    if not found or not item.stats.get("scaling_coefficients"):
        return None
    # Staffs and seals scale the same way for every damage type, so one type is enough.
    share = attribute_bonus(item, character, *found, "magic", level)
    return {"level": level, "spell": floor(SPELL_BASE * (UNMET_FACTOR if share is None else 1 + share))}


def same_share_level(level, limit, other_limit):
    """Weapons stop at +10 or +25. The same share of the limit makes them comparable: +4 of 10 equals +10 of 25."""
    return round((level or 0) * (other_limit or 0) / limit) if limit else 0
