"""Rate how ready a character and build are for one boss. Pure rules, no database access.

The expected values are RuneMind's own guideline, informed by community level guides.
They are not official Elden Ring numbers. See docs/boss-readiness.md.
"""

from ..models.equipment import DAMAGE_TYPES, SLOTS, STATUS_TYPES
from .equipment_facts import equipment_load, requirements_for

METHOD = "readiness-2"
WELL, REASONABLE, UNDER = "Well Prepared", "Reasonably Prepared", "Underprepared"
RATINGS = (UNDER, REASONABLE, WELL)
WELL_FROM, REASONABLE_FROM = 85, 55
MINIMUM_ASSESSED = 60  # Out of 100 points. Below this there is too little data for a rating.

# Bosses in later areas have a higher flat defense, so it tells us the stage of the game.
# (highest defense, stage, expected level, expected Vigor, expected upgrade out of +25)
STAGES = (
    (106, "early game", 30, 20, 3),
    (109, "Liurnia", 50, 25, 6),
    (113, "Caelid and Altus Plateau", 65, 35, 10),
    (115, "Leyndell", 90, 40, 15),
    (118, "Mountaintops", 110, 50, 20),
    (float("inf"), "final areas", 125, 55, 24),
)
LOAD_POINTS = {"Light": 10, "Medium": 8, "Heavy": 3, "Overloaded": 0}
STATUS_BONUS = 0.1
NO_POINTS_AT = 0.6  # A value at 60% of the expected one, or lower, earns nothing.


def stage_for(boss):
    defense = boss.stats.get("flat_defense", {}).get("physical")
    if defense is None:
        return None
    _, name, level, vigor, upgrade = next(stage for stage in STAGES if defense <= stage[0])
    return {"name": name, "level": level, "vigor": vigor, "upgrade": upgrade}


def part(name, maximum, share, reason):
    """share runs from 0 to 1. None means the data is missing, which is different from zero."""
    points = None if share is None else round(maximum * max(0, min(share, 1)))
    return {"name": name, "points": points, "maximum": maximum, "reason": reason}


def share_of_expected(actual, expected):
    """0 at 60% of the expected value and 1 when it is reached, with a straight line between them."""
    return (actual / expected - NO_POINTS_AT) / (1 - NO_POINTS_AT)


def expected_part(name, maximum, actual, expected, stage):
    return part(name, maximum, share_of_expected(actual, expected), f"{name} {actual}. RuneMind expects about {expected} for the {stage}.")


def expected_upgrade(stage, limit):
    """Scale the stage's upgrade, which is out of +25, to this weapon's own limit."""
    return max(1, round(stage["upgrade"] * limit / 25))


def upgrade_part(item, level, stage):
    name, limit = "Weapon upgrade", item.stats.get("upgrade_max")
    if stage is None:
        return part(name, 20, None, "The boss's stage of the game is unknown.")
    if not limit:
        return part(name, 20, None, f"{item.name} has no recorded upgrade limit.")
    if level is None:
        return part(name, 20, None, f"Save the upgrade level of {item.name} in your build.")
    expected = expected_upgrade(stage, limit)
    return part(name, 20, share_of_expected(level, expected), f"{item.name} is +{level}. RuneMind expects about +{expected} for the {stage['name']}.")


def requirements_part(item, character):
    unmet = requirements_for(item, character)
    if unmet is None:
        return part("Weapon requirements", 15, None, f"The requirements of {item.name} are not recorded.")
    if unmet:
        details = ", ".join(f"{stat} {actual} of {minimum}" for stat, actual, minimum in unmet)
        return part("Weapon requirements", 15, 0, f"You cannot use {item.name} properly yet: {details}.")
    return part("Weapon requirements", 15, 1, f"Your attributes meet every requirement of {item.name}.")


def matchup(item, boss):
    """How much of the weapon's base damage gets past the boss's damage negation, from 0 to 1 or more.

    The share is None when a resistance is not recorded.
    """
    damage = {kind: amount for kind, amount in item.stats.get("base_damage", {}).items() if kind in DAMAGE_TYPES and amount > 0}
    negation = boss.stats.get("damage_negation", {})
    buildup, response = item.stats.get("status_buildup", {}), boss.stats.get("status_response", {})
    working = [kind for kind in STATUS_TYPES if buildup.get(kind) and response.get(kind) == "susceptible"]
    immune = [kind for kind in STATUS_TYPES if buildup.get(kind) and response.get(kind) == "immune"]
    share = None
    if damage and damage.keys() <= negation.keys():
        share = sum(amount * (100 - negation[kind]) / 100 for kind, amount in damage.items()) / sum(damage.values())
        share += STATUS_BONUS if working else 0
    return {"share": share, "damage": list(damage), "working": working, "immune": immune}


def matchup_part(item, boss):
    name, result = "Damage matchup", matchup(item, boss)
    if result["share"] is None:
        return part(name, 15, None, f"The damage resistances of {boss.name} are not fully recorded.")
    working, immune = ([kind.replace("_", " ") for kind in result[key]] for key in ("working", "immune"))
    reason = ", ".join(f"{boss.stats['damage_negation'][kind]:g}% {kind} resistance" for kind in result["damage"])
    reason = f"{boss.name} has {reason} against {item.name}."
    if working:
        reason += f" Its {' and '.join(working)} buildup works on this boss."
    if immune:
        reason += f" This boss is immune to {' and '.join(immune)}."
    return part(name, 15, result["share"], reason)


def weapon_parts(character, assigned, levels, boss, sources, stage):
    """Score each held weapon and keep the best one, because a player fights with one at a time."""
    held = [(slot, assigned[slot]) for slot in SLOTS["Hands"] if slot in assigned]
    names = (("Weapon upgrade", 20), ("Weapon requirements", 15), ("Damage matchup", 15))
    if not held:
        return [part(name, maximum, 0, "The build has no weapon.") for name, maximum in names]
    usable = [(slot, item) for slot, item in held
              if item.source_revision in sources and any(item.stats.get("base_damage", {}).values())]
    if not usable:
        return [part(name, maximum, None, "No damage data is recorded for the held items.") for name, maximum in names]
    options = [[upgrade_part(item, levels.get(slot), stage), requirements_part(item, character), matchup_part(item, boss)]
               for slot, item in usable]
    return max(options, key=lambda parts: sum(row["points"] or 0 for row in parts))


def load_part(character, assigned, sources):
    load = equipment_load(character, assigned, sources)
    if "band" not in load:
        return part("Equipment load", 10, None, load["reason"])
    return part("Equipment load", 10, LOAD_POINTS[load["band"]] / 10, f"{load['band']} load at {load['ratio']:.0f}% of your limit.")


def rate(parts):
    """Turn the parts into a score and rating. Parts without data are left out of both sides."""
    known = [row for row in parts if row["points"] is not None]
    assessed = sum(row["maximum"] for row in known)
    if assessed < MINIMUM_ASSESSED:
        return None, None
    score = round(100 * sum(row["points"] for row in known) / assessed)
    rating = WELL if score >= WELL_FROM else REASONABLE if score >= REASONABLE_FROM else UNDER
    blocked = any(row["points"] == 0 and row["name"] in {"Weapon requirements", "Equipment load"} for row in known)
    return score, REASONABLE if blocked and rating == WELL else rating


def assess_readiness(character, assigned, levels, boss, sources):
    stage = stage_for(boss)
    if stage is None:
        unknown = "The boss's stage of the game is unknown."
        parts = [part("Level", 20, None, unknown), part("Vigor", 20, None, unknown)]
    else:
        level = (part("Level", 20, None, "Save this character's class and level first.") if character.level is None
                 else expected_part("Level", 20, character.level, stage["level"], stage["name"]))
        parts = [level, expected_part("Vigor", 20, character.vigor, stage["vigor"], stage["name"])]
    parts += weapon_parts(character, assigned, levels, boss, sources, stage)
    parts.append(load_part(character, assigned, sources))
    score, rating = rate(parts)
    return {"rating": rating, "score": score, "parts": parts}
