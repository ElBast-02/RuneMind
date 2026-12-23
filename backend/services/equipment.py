"""Evaluate only the build facts supported by the reviewed snapshot."""

from ..models.equipment import DAMAGE_TYPES, SLOTS, SPELLS, STAT_KEYS, STATUS_TYPES
from .equipment_facts import equipment_load, requirements_for, upgrade_valid
from .recommendations import boss_problem, rank_replacements, scaling_mismatch


SLOT_LABELS = {slot: label for group in SLOTS.values() for slot, (label, _) in group.items()}


def analyzed_build(character, assigned, sources, alternatives=(), *, levels=None, focus=None):
    """Derive observations and reviewable options from saved data without writing to the build."""
    positives, limits, missing, tips = [], [], [], []
    levels = levels or {}
    load = equipment_load(character, assigned, sources)
    burdened = load.get("band") in {"Heavy", "Overloaded"}
    if not assigned:
        missing.append("Equip an item to analyze this build.")
    elif "band" not in load:
        missing.append(load["reason"])
    elif burdened:
        limits.append(f"{load['band']} equipment load ({load['ratio']:.1f}% of your limit).")
    else:
        positives.append(f"{load['band']} equipment load ({load['ratio']:.1f}% of your limit).")

    for slot, name in SLOT_LABELS.items():
        item = assigned.get(slot)
        if item is None:
            continue
        if item.source_revision not in sources:
            missing.append(f"{name}: this item is from an older catalog. Choose it again to include it.")
            continue
        hand = item.category in {"weapon", "shield", "catalyst"}
        requirements = requirements_for(item, character) if hand or item.category in SPELLS else []
        if requirements is None:
            missing.append(f"{item.name}: its requirements are not recorded, so check them in the game.")
        elif requirements:
            details = ", ".join(f"{stat} {actual}/{required}" for stat, actual, required in requirements)
            limits.append(f"{item.name}: you don't meet its requirements ({details}).")
        elif hand:
            positives.append(f"{item.name}: you meet its requirements.")
        level = levels.get(slot)
        invalid_upgrade = not upgrade_valid(item, level)
        if invalid_upgrade:
            limits.append(f"{item.name}: +{level} is higher than this item can be upgraded.")
        elif level is not None:
            if item.category == "shield" or "attack_model" not in item.stats:
                missing.append(f"{item.name}: compared at +0. Your saved level is +{level}.")

        damage = [kind.title() for kind in DAMAGE_TYPES if item.stats.get("base_damage", {}).get(kind, 0) > 0]
        if damage:
            positives.append(f"{item.name}: deals {', '.join(damage)} damage.")
        if hand:
            scaling = item.stats.get("scaling", {})
            grades = [f"{stat.title()} {scaling[stat]}" for stat in STAT_KEYS if scaling.get(stat, "-") != "-"]
            if grades:
                positives.append(f"{item.name}: scales with {', '.join(grades)}.")
            statuses = [kind.replace("_", " ") for kind in STATUS_TYPES
                        if item.stats.get("status_buildup", {}).get(kind, 0) > 0]
            if statuses:
                positives.append(f"{item.name}: builds up {', '.join(statuses)}.")
            if damage or item.category == "weapon":
                if "status_buildup" not in item.stats:
                    missing.append(f"{item.name}: compared without status buildup, because it is not recorded.")
        if item.stats.get("defenses"):
            defenses = item.stats["defenses"]
            recorded = [f"{kind.title()} {defenses[kind]}" for kind in DAMAGE_TYPES if kind in defenses]
            if recorded:
                positives.append(f"{item.name}: defends with {', '.join(recorded)}.")

        weight = item.stats.get("weight")
        load_problem = burdened and weight is not None and weight > 0
        mismatch = scaling_mismatch(character, item, focus) if hand else None
        if mismatch:
            limits.append(f"{item.name}: scales better with another attribute than {mismatch.title()}.")
        if (hand and requirements) or load_problem or invalid_upgrade or mismatch:
            reasons = []
            if requirements:
                reasons.append("Look at items of the same kind that you can already use.")
            if load_problem:
                reasons.append(f"This item adds {weight} to your load. Look at lighter items.")
            if invalid_upgrade:
                reasons.append("Correct the saved upgrade level first.")
            if mismatch:
                reasons.append(f"Look at items that scale better with {mismatch.title()} and your other attributes.")
            options = rank_replacements(character, assigned, sources, alternatives, slot,
                                        load_problem=load_problem, scaling_problem=bool(mismatch), focus=focus, level=level)
            tips.append({"slot": slot, "item": item.name, "reasons": reasons, "recommendations": options})

    return {"strengths": positives, "limitations": limits, "missing": missing, "tips": tips, "load": load}


def boss_comparison(character, assigned, boss, sources, alternatives=(), *, levels=None, focus=None):
    """Compare reviewable properties only within the boss's catalog revision."""
    if boss.source_revision not in sources:
        return {"advantages": [], "risks": [], "missing": ["This boss is from an older catalog. Choose it again."], "tips": []}
    damage_negation = boss.stats.get("damage_negation", {})
    status_response = boss.stats.get("status_response", {})
    advantages, risks, missing, tips = [], [], [], []
    levels = levels or {}
    if not any(slot.startswith(("right_", "left_")) for slot in assigned):
        missing.append("Equip a weapon to compare its damage types and status effects.")
    for slot, name in SLOT_LABELS.items():
        item = assigned.get(slot)
        if item is None or not slot.startswith(("right_", "left_")):
            continue
        if item.source_revision != boss.source_revision:
            missing.append(f"{name}: this item is from another catalog than the boss, so it is left out.")
            continue
        requirements = requirements_for(item, character)
        if requirements is None:
            missing.append(f"{item.name}: its requirements are not recorded, so check them in the game.")
        elif requirements:
            risks.append(f"{item.name}: you don't meet its requirements.")
        damage = item.stats.get("base_damage", {})
        buildup = item.stats.get("status_buildup")
        if not damage:
            missing.append(f"{item.name}: left out, because its damage types are not recorded.")
        for kind in DAMAGE_TYPES:
            if damage.get(kind, 0) <= 0:
                continue
            value = damage_negation.get(kind)
            if value is None:
                missing.append(f"{boss.name}: {kind} resistance is not recorded, so it is left out.")
            elif value > 0:
                risks.append(f"{item.name}: {boss.name} has {value}% resistance to {kind} damage.")
            elif value < 0:
                advantages.append(f"{item.name}: {boss.name} has {value}% resistance to {kind} damage.")
        if buildup is None:
            missing.append(f"{item.name}: compared without status buildup, because it is not recorded.")
        for kind in STATUS_TYPES:
            if not buildup or buildup.get(kind, 0) <= 0:
                continue
            label = kind.replace("_", " ")
            mode = status_response.get(kind)
            if mode == "immune":
                risks.append(f"{item.name}: {boss.name} is immune to {label}. Consider another kind of damage.")
            elif mode == "susceptible":
                advantages.append(f"{item.name}: {boss.name} is open to {label}.")
            else:
                missing.append(f"{boss.name}: its response to {label} is not recorded, so it is left out.")
        # A staff or seal is there to cast, so a boss that resists a hit with it is no reason to replace it.
        if item.category != "catalyst" and boss_problem(item, boss):
            tips.append({"slot": slot, "item": item.name,
                         "reasons": ["Look at options this boss does not resist."],
                         "recommendations": rank_replacements(character, assigned, sources, alternatives, slot,
                                                              boss=boss, focus=focus, level=levels.get(slot))})
    return {"advantages": list(dict.fromkeys(advantages)), "risks": list(dict.fromkeys(risks)),
            "missing": list(dict.fromkeys(missing)), "tips": tips}
