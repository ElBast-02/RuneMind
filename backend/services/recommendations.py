"""Deterministic, read-only replacement ranking using recorded catalog facts."""

from ..models.equipment import DAMAGE_TYPES, SLOT_CATEGORIES, STAT_KEYS, STATUS_TYPES
from .equipment_facts import equipment_load, requirements_for

HAND = {"weapon", "shield", "catalyst"}
ARMOR = {"head", "chest", "arms", "legs"}
RANGED = {"Light Bow", "Bow", "Greatbow", "Crossbow", "Ballista"}
LOAD_BANDS = {"Light": 0, "Medium": 1, "Heavy": 2, "Overloaded": 3}
GAINS = {"damage": "Higher base damage", "scaling": "Better scaling for this character's attributes",
         "status": "More status buildup", "defense": "Better guard"}
GRADE = {"S": 1, "A": .8, "B": .6, "C": .4, "D": .2, "E": .1, "-": 0}


def bounded(value):
    return max(0.0, min(float(value), 1.0))


def score_weights(category, boss):
    if category in ARMOR:
        return {"load": .55, "defense": .45}
    if category == "talisman":
        return {"load": 1.0}
    if boss is not None:
        return {"load": .15, "scaling": .15, "damage": .40, "status": .20, "defense": .10}
    return {"load": .25, "scaling": .25, "damage": .30, "status": .10, "defense": .10}


def scaling_fit(character, stats, focus):
    coefficients = stats.get("scaling_coefficients", {})
    grades = stats.get("scaling", {})
    weights = {key: getattr(character, key) * (2 if key == focus else 1) for key in STAT_KEYS}
    fit = sum(weights[key] * (bounded(coefficients[key] / 2) if key in coefficients
                             else GRADE.get(grades.get(key), 0)) for key in STAT_KEYS)
    return fit / sum(weights.values()) if any(weights.values()) else 0


def comparable_scaling(character, candidate, current, focus):
    """Compare like-for-like recorded attributes and representations only."""
    def representation(stats):
        return {key: "coefficient" if key in stats.get("scaling_coefficients", {}) else "grade"
                for key in STAT_KEYS if key in stats.get("scaling_coefficients", {}) or key in stats.get("scaling", {})}

    recorded = representation(current)
    other = representation(candidate)
    if not recorded or any(other.get(key) != kind for key, kind in recorded.items()):
        return None
    if focus in STAT_KEYS and focus not in recorded:
        return None
    comparable = {field: {key: value for key, value in candidate.get(field, {}).items() if key in recorded}
                  for field in ("scaling", "scaling_coefficients")}
    return scaling_fit(character, comparable, focus) - scaling_fit(character, current, focus)


def preferred_attribute(character, focus=None):
    preferred = (focus or "").strip().casefold()
    if preferred not in STAT_KEYS:
        maximum = max(getattr(character, key) for key in STAT_KEYS)
        strongest = [key for key in STAT_KEYS if getattr(character, key) == maximum]
        preferred = strongest[0] if len(strongest) == 1 else None
    return preferred


def scaling_mismatch(character, item, focus=None):
    """Flag only a recorded weaker coefficient/grade for a preferred attribute."""
    preferred = preferred_attribute(character, focus)
    if preferred is None:
        return None
    coefficients = item.stats.get("scaling_coefficients", {})
    grades = item.stats.get("scaling", {})
    if preferred in coefficients:
        values = coefficients
    elif preferred in grades:
        values = {key: GRADE[value] for key, value in grades.items()}
    else:
        return None
    return preferred if any(value > values[preferred] for value in values.values()) else None


def preferred_scaling_improves(character, candidate, current, focus):
    preferred = preferred_attribute(character, focus)
    if preferred is None:
        return False
    change = comparable_scaling(character, candidate, current, '')
    if change is None or change <= 0:
        return False
    coefficients = current.get("scaling_coefficients", {})
    if preferred in coefficients:
        return candidate["scaling_coefficients"][preferred] > coefficients[preferred]
    grades = current.get("scaling", {})
    return preferred in grades and GRADE[candidate["scaling"][preferred]] > GRADE[grades[preferred]]


def offensive_fit(item, boss, *, normalized=True):
    """Fixed-denominator heuristic; missing channels earn no credit."""
    damage = item.stats.get("base_damage", {})
    buildup = item.stats.get("status_buildup", {})
    if boss is None:
        return bounded(sum(damage.values()) / 300), bounded(sum(buildup.values()) / 100)
    negation = boss.stats.get("damage_negation", {})
    response = boss.stats.get("status_response", {})
    damage_fit = sum(damage[k] * bounded((100 - negation[k]) / 200)
                     for k in DAMAGE_TYPES if k in damage and k in negation)
    # Different status thresholds are not interchangeable; cap the contribution
    # to the strongest recorded susceptible channel instead of adding unlike procs.
    status_fit = max((buildup[k] for k in STATUS_TYPES
                      if k in buildup and response.get(k) == "susceptible"), default=0)
    if not normalized:
        return damage_fit, status_fit
    return bounded(damage_fit / 300), bounded(status_fit / 100)


def immune_statuses(item, boss):
    return {key for key, amount in item.stats.get("status_buildup", {}).items()
            if amount > 0 and boss.stats.get("status_response", {}).get(key) == "immune"}


def boss_problem(item, boss):
    return bool(immune_statuses(item, boss)) or any(
        amount > 0 and boss.stats.get("damage_negation", {}).get(key, 0) > 0
        for key, amount in item.stats.get("base_damage", {}).items()
    )


def components(character, item, load, boss=None, focus=None):
    stats = item.stats
    damage, status = offensive_fit(item, boss)
    defense = stats.get("defenses", stats.get("guard", {}))
    return {
        "load": bounded(1 - float(load["ratio"]) / 100) if "ratio" in load else 0,
        "scaling": scaling_fit(character, stats, focus),
        "damage": damage,
        "status": status,
        "defense": sum(bounded(defense.get(key, 0) / 100) for key in DAMAGE_TYPES) / len(DAMAGE_TYPES),
    }


def score_candidate(character, item, load, boss=None, focus=None):
    weights = score_weights(item.category, boss)
    values = components(character, item, load, boss, focus)
    contributions = {key: round(100 * weight * values[key], 4) for key, weight in weights.items()}
    return round(sum(contributions.values()), 2), contributions


def load_description(load):
    return f"{load['weight']} / {load['capacity']} ({load['ratio']}%, {load['band']})" if "band" in load else "Unavailable"


def missing_evidence(item, boss, load):
    stats = item.stats
    missing = []
    if "band" not in load:
        missing.append(load.get("reason", "Projected equipment load is unavailable."))
    if item.category in HAND:
        for key, label in (("base_damage", "Complete base damage"), ("status_buildup", "Complete status buildup")):
            recorded = stats.get(key, {})
            expected = DAMAGE_TYPES if key == "base_damage" else STATUS_TYPES
            if not set(expected) <= recorded.keys():
                missing.append(f"{label} is unavailable; unrecorded channels earn no credit.")
        if not set(STAT_KEYS) <= (stats.get("scaling", {}).keys() | stats.get("scaling_coefficients", {}).keys()):
            missing.append("Some scaling inputs are unavailable.")
        if set(stats.get("requirements", {})) != set(STAT_KEYS):
            missing.append("Only recorded attribute requirements were checked.")
        if boss is not None:
            if any(amount > 0 and key not in boss.stats.get("damage_negation", {})
                   for key, amount in stats.get("base_damage", {}).items()):
                missing.append("Some boss damage negation values are unavailable.")
            if any(amount > 0 and key not in boss.stats.get("status_response", {})
                   for key, amount in stats.get("status_buildup", {}).items()):
                missing.append("Some boss status responses are unavailable.")
    if item.category in ARMOR | {"shield"}:
        if not set(DAMAGE_TYPES) <= stats.get("defenses", stats.get("guard", {})).keys():
            missing.append("Some defensive properties are unavailable.")
    if item.category == "talisman":
        missing.append("Talisman effect strength is not scored.")
    return missing


def role(item):
    """Items of one category can still do different jobs. A bow is not a replacement for a sword."""
    kind = getattr(item, "item_type", None)
    if item.category == "weapon":
        return "ranged" if kind in RANGED else kind if kind == "Torch" else "melee"
    return kind if item.category == "catalyst" else None


def current_score(character, item, load, boss=None, focus=None):
    """An item the character cannot use scores zero, so any usable item is an improvement."""
    if item.category in HAND and requirements_for(item, character):
        return 0
    return score_candidate(character, item, load, boss, focus)[0]


def rank_replacements(character, assigned, sources, alternatives, slot, *,
                      load_problem=False, scaling_problem=False, boss=None, focus=None, level=None, limit=3, better_only=False):
    """Only propose compatible replacements for a known saved slot; never write."""
    current = assigned.get(slot)
    if (current is None or current.source_revision not in sources
            or current.category not in SLOT_CATEGORIES.get(slot, ())):
        return []
    unlocked = getattr(character, "talisman_slots", None)
    if slot.startswith("talisman_") and unlocked and int(slot.rsplit("_", 1)[-1]) > unlocked:
        return []
    if boss is not None and boss.source_revision != current.source_revision:
        return []
    focus = (focus or "").strip().casefold()
    original_load = equipment_load(character, assigned, sources)
    score_now = current_score(character, current, original_load, boss, focus)
    results = []
    for candidate in alternatives:
        if (candidate.id == current.id or candidate.category != current.category
                or candidate.source_revision != current.source_revision
                or candidate.category not in SLOT_CATEGORIES[slot] or role(candidate) != role(current)):
            continue
        if candidate.category in HAND and requirements_for(candidate, character) != []:
            continue
        projected = equipment_load(character, assigned | {slot: candidate}, sources)
        known = "ratio" in projected and "ratio" in original_load
        if "ratio" in original_load and "ratio" not in projected:
            continue
        if "band" in projected and projected["band"] == "Overloaded":
            # A still-overloaded proposal is an improvement only if the slot
            # reduces an already-overloaded loadout.
            if not (known and original_load["band"] == "Overloaded" and projected["weight"] < original_load["weight"]):
                continue
        if load_problem and not (known and projected["weight"] < original_load["weight"]):
            continue
        scaling_change = comparable_scaling(character, candidate.stats, current.stats, focus)
        if scaling_problem and not preferred_scaling_improves(character, candidate.stats, current.stats, focus):
            continue
        band_change = (LOAD_BANDS[original_load["band"]] - LOAD_BANDS[projected["band"]]
                       if known else 0)
        if boss is not None:
            old_damage, old_status = offensive_fit(current, boss, normalized=False)
            damage, status = offensive_fit(candidate, boss, normalized=False)
            if (immune_statuses(current, boss) & immune_statuses(candidate, boss)
                    or not (damage > old_damage or status > old_status)):
                continue

        score, contributions = score_candidate(character, candidate, projected, boss, focus)
        if better_only and not load_problem and score <= score_now:
            continue
        benefits = ["Fits the saved slot and matching catalog revision."]
        if better_only:
            old_values, new_values = (components(character, item, load, boss, focus)
                                      for item, load in ((current, original_load), (candidate, projected)))
            benefits = [f"{text}{' against this boss' if boss is not None and key in ('damage', 'status') else ''}."
                        for key, text in GAINS.items() if new_values[key] > old_values[key]]
        disadvantages = []
        if candidate.category in HAND:
            benefits.append("Saved base attributes meet the recorded requirements.")
        if scaling_problem:
            benefits.append("Improves both the preferred attribute scaling and recorded overall attribute alignment.")
        if known and projected["weight"] < original_load["weight"]:
            benefits.append("Reduces the recorded total equipment weight.")
        elif known and projected["weight"] > original_load["weight"]:
            disadvantages.append("Increases the recorded equipment load.")
        if band_change > 0:
            benefits.append(f"Improves the load classification from {original_load['band']} to {projected['band']}.")
        elif band_change < 0:
            disadvantages.append(f"Worsens the load classification from {original_load['band']} to {projected['band']}.")
        if projected.get("band") == "Overloaded":
            disadvantages.append("The projected build remains overloaded.")
        if candidate.category in HAND:
            if (candidate.stats.get("base_damage") and current.stats.get("base_damage")
                    and offensive_fit(candidate, boss)[0] < offensive_fit(current, boss)[0]):
                disadvantages.append("Lower recorded base damage-channel index.")
            if scaling_change is not None and scaling_change < 0:
                disadvantages.append("Lower recorded scaling alignment with the saved attributes.")
        if boss is not None and not better_only:
            if damage > old_damage:
                benefits.append("Improves the recorded damage-channel suitability index for this boss.")
            if status > old_status:
                benefits.append("Improves the recorded susceptible-status index for this boss.")
        if boss is not None:
            if immune_statuses(candidate, boss):
                disadvantages.append("Some recorded status buildup targets an immune response.")
        if level is not None and level > 0:
            disadvantages.append(f"The current item is +{level}. Compare base properties; upgrades are selected separately.")
            maximum = candidate.stats.get("upgrade_max")
            if maximum is not None and maximum < level:
                disadvantages.append(f"The alternative's recorded upgrade limit is +{maximum}.")
        if current.category in ARMOR | {"shield"}:
            old_defense = components(character, current, original_load)["defense"]
            if components(character, candidate, projected)["defense"] < old_defense:
                disadvantages.append("Lower recorded defensive-property index.")
        results.append({
            "id": candidate.id, "name": candidate.name, "score": score, "current_score": score_now, "components": contributions,
            "load_band_change": band_change,
            "current_load": load_description(original_load), "projected_load": load_description(projected),
            "current_weight": current.stats.get("weight"), "weight": candidate.stats.get("weight"),
            "category": candidate.category, "item_type": getattr(candidate, "item_type", None),
            "current_name": current.name, "current_category": current.category,
            "current_item_type": getattr(current, "item_type", None),
            "current_requirements": current.stats.get("requirements"),
            "requirements": candidate.stats.get("requirements"), "benefits": benefits,
            "disadvantages": disadvantages, "missing": missing_evidence(candidate, boss, projected),
            "evidence": candidate.stats.get("stat_evidence"), "current_evidence": current.stats.get("stat_evidence"),
            "revision": candidate.source_revision,
            "current_upgrade": level, "upgrade_max": candidate.stats.get("upgrade_max"),
            "current_damage": current.stats.get("base_damage"), "damage": candidate.stats.get("base_damage"),
            "current_scaling": current.stats.get("scaling_coefficients") or current.stats.get("scaling"),
            "scaling": candidate.stats.get("scaling_coefficients") or candidate.stats.get("scaling"),
            "current_defense": current.stats.get("defenses", current.stats.get("guard")),
            "defense": candidate.stats.get("defenses", candidate.stats.get("guard")),
            "current_status": current.stats.get("status_buildup"), "status": candidate.stats.get("status_buildup"),
        })
    return sorted(results, key=lambda row: (-row["load_band_change"] if load_problem else 0, -row["score"],
                                           len(row["missing"]), row["name"].casefold(), row["id"]))[:limit]


def rank_for_empty_slot(character, assigned, sources, candidates, slot, *, boss=None, focus=None, limit=3):
    """Suggest items for an empty slot that the character can use without a heavy load."""
    results = []
    for item in candidates:
        if (item.category not in SLOT_CATEGORIES[slot] or item.source_revision not in sources
                or (item.category in HAND and (role(item) != "melee" or requirements_for(item, character) != []))):
            continue
        load = equipment_load(character, assigned | {slot: item}, sources)
        if load.get("band") not in {"Light", "Medium"}:
            continue
        score, contributions = score_candidate(character, item, load, boss, focus)
        results.append({"id": item.id, "name": item.name, "category": item.category, "stats": item.stats, "score": score,
                        "components": contributions, "projected_load": load_description(load),
                        "missing": missing_evidence(item, boss, load)})
    return sorted(results, key=lambda row: (-row["score"], row["name"].casefold(), row["id"]))[:limit]
