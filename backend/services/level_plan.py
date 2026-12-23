"""Suggest where to spend the next levels. Pure rules, no database access, nothing is saved.

The steps run in a fixed order and each one spends only what it needs:
weapon requirements, Vigor, equipment load, weapon scaling, then what is left.
"""

from types import SimpleNamespace

from ..models.character import CHARACTER_ATTRIBUTES, MAX_LEVEL
from ..models.equipment import SLOTS, STAT_KEYS
from .equipment_facts import HIGHEST_ATTRIBUTE as HIGHEST, equipment_load, load_limit, requirements_for
from .readiness import STAGES, stage_for

PLAN_LIMIT = 50
HEAVY_FROM = 70
# Scaling grows more slowly after these values, according to the weapon damage curves in the game data.
SOFT_CAPS = {"strength": 60, "dexterity": 60, "intelligence": 50, "faith": 50, "arcane": 45}
VIGOR_SOFT_CAP = 60
SLOW_GAIN = 0.007  # Growth of a staff or seal is slow when one more level adds less than this share


def known_level(character):
    """Every starting class has 79 more attribute points than its level, so a missing level can be worked out."""
    return character.level or max(1, sum(getattr(character, name) for name in CHARACTER_ATTRIBUTES) - 79)


def stage_for_level(level):
    """The first stage at or above this level, otherwise the last one."""
    _, name, stage_level, vigor, upgrade = next((row for row in STAGES if row[2] >= level), STAGES[-1])
    return {"name": name, "level": stage_level, "vigor": vigor, "upgrade": upgrade}


def expected_vigor(level, boss):
    """Use the boss's stage when there is one, otherwise the stage of this level."""
    stage = stage_for(boss) if boss else None
    if stage:
        return stage["vigor"], f"RuneMind expects about {stage['vigor']} Vigor for {boss.name}."
    vigor = stage_for_level(level)["vigor"]
    return vigor, f"RuneMind expects about {vigor} Vigor around level {level}."


def endurance_for_medium_load(load, assigned, curve, current):
    """The lowest Endurance that brings the current weight under 70% of the limit."""
    for endurance in range(current + 1, HIGHEST + 1):
        limit = load_limit(assigned, curve, endurance)
        if limit and load["weight"] * 100 < limit * HEAVY_FROM:
            return endurance
    return None


def main_scaling(item, source):
    """Which attributes raise this item's damage, by how much, and where each one slows down.

    Only the attributes that raise spell power count for a staff or seal. Each one has its own curve,
    so the limit is the first value from 20 on where the next level adds little.
    """
    scaling = {name: value for name, value in item.stats["scaling_coefficients"].items() if value}
    model, tables = item.stats.get("attack_model"), source.provenance.get("weapon_tables")
    if item.category != "catalyst" or not model or not tables:
        return scaling, SOFT_CAPS, "damage"
    curve = tables["curves"][model["curves"]["magic"]]
    # curve[0] belongs to attribute 1, so curve[value] - curve[value - 1] is the gain of the next level.
    cap = next((value for value in range(20, HIGHEST) if curve[value] - curve[value - 1] < SLOW_GAIN), HIGHEST)
    scaling = {name: value for name, value in scaling.items() if name in model["scales_with"]["magic"]}
    return scaling, dict.fromkeys(scaling, cap), "spell power"


def plan_levels(character, assigned, sources, points, *, boss=None, focus=None):
    values = {name: getattr(character, name) for name in CHARACTER_ATTRIBUTES}
    level = known_level(character)
    budget = max(0, min(points, sum(HIGHEST - value for value in values.values()), MAX_LEVEL - level))
    left = budget
    steps, notes = [], []

    def spend(attribute, target, reason):
        nonlocal left
        before = values[attribute]
        after = min(target, HIGHEST, before + left)
        if after > before:
            values[attribute] = after
            left -= after - before
            steps.append({"attribute": attribute.title(), "before": before, "after": after, "reason": reason})

    held = [assigned[slot] for slot in SLOTS["Hands"] if slot in assigned and assigned[slot].source_revision in sources]
    for item in held:
        for name, _, needed in requirements_for(item, SimpleNamespace(**values)) or []:
            spend(name.lower(), needed, f"{item.name} needs {needed} {name}.")
        if requirements_for(item, SimpleNamespace(**values)):
            notes.append(f"These levels do not reach every requirement of {item.name}.")

    vigor, reason = expected_vigor(level, boss)
    spend("vigor", vigor, f"More health helps you survive mistakes. {reason}")

    load = equipment_load(character, assigned, sources)
    if load.get("band") in {"Heavy", "Overloaded"}:
        revision = next(iter(assigned.values())).source_revision
        curve = sources[revision].provenance["endurance_capacity"]
        target = endurance_for_medium_load(load, assigned, curve, values["endurance"])
        if target and target - values["endurance"] <= left:
            spend("endurance", target, f"Your load is {load['band'].lower()}. {target} Endurance brings it down to medium.")
        else:
            notes.append(f"Your load is {load['band'].lower()}. Lighter equipment fixes that sooner than Endurance does.")

    weapon = next((item for item in held if any(item.stats.get("scaling_coefficients", {}).values())), None)
    if weapon:
        scaling, caps, gain = main_scaling(weapon, sources[weapon.source_revision])
        preferred = (focus or "").strip().casefold()
        order = sorted((name for name in STAT_KEYS if scaling.get(name)), key=lambda name: (name != preferred, -scaling[name]))
        for name in order:
            why = "matches your build focus" if name == preferred else f"raises its {gain}"
            spend(name, caps[name], f"{weapon.name} scales with {name.title()}, so this {why}. Growth slows after {caps[name]}.")
    else:
        notes.append("Add a weapon with recorded scaling to get advice on damage attributes.")

    spend("vigor", VIGOR_SOFT_CAP, f"Your main goals are met. Vigor gives good value up to {VIGOR_SOFT_CAP}.")
    for name in ("endurance", "mind", *STAT_KEYS, "vigor"):
        spend(name, HIGHEST, "The earlier goals are met, so the remaining points go here.")
    return {"steps": steps, "notes": notes, "points": budget,
            "level": level + budget}
