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
        limits.append(f"{load['band']} equipment load ({load['ratio']}% of recorded capacity).")
    else:
        positives.append(f"{load['band']} equipment load ({load['ratio']}% of recorded capacity).")

    for slot, name in SLOT_LABELS.items():
        item = assigned.get(slot)
        if item is None:
            continue
        if item.source_revision not in sources:
            missing.append(f"{name}: item statistics are unavailable.")
            continue
        hand = item.category in {"weapon", "shield", "catalyst"}
        requirements = requirements_for(item, character) if hand or item.category in SPELLS else []
        if requirements is None:
            missing.append(f"{item.name}: attribute requirements are unavailable.")
        elif requirements:
            details = ", ".join(f"{stat} {actual}/{required}" for stat, actual, required in requirements)
            limits.append(f"{item.name}: unmet base requirements ({details}).")
        elif hand:
            positives.append(f"{item.name}: saved base attributes meet recorded requirements.")
        level = levels.get(slot)
        invalid_upgrade = not upgrade_valid(item, level)
        if invalid_upgrade:
            limits.append(f"{item.name}: saved +{level} upgrade is unsupported by the recorded limit.")
        elif level is not None:
            missing.append(f"{item.name}: saved +{level}; ranking uses recorded base properties.")

        damage = [kind.title() for kind in DAMAGE_TYPES if item.stats.get("base_damage", {}).get(kind, 0) > 0]
        if damage:
            positives.append(f"{item.name}: recorded base damage includes {', '.join(damage)}.")
        if hand:
            scaling = item.stats.get("scaling", {})
            grades = [f"{stat.title()} {scaling[stat]}" for stat in STAT_KEYS if scaling.get(stat, "-") != "-"]
            if grades:
                positives.append(f"{item.name}: recorded scaling grades {', '.join(grades)}.")
            statuses = [kind.replace("_", " ") for kind in STATUS_TYPES
                        if item.stats.get("status_buildup", {}).get(kind, 0) > 0]
            if statuses:
                positives.append(f"{item.name}: recorded buildup includes {', '.join(statuses)}.")
            if damage or item.category == "weapon":
                if "status_buildup" not in item.stats:
                    missing.append(f"{item.name}: status buildup data is unavailable.")
        if item.stats.get("defenses"):
            defenses = item.stats["defenses"]
            recorded = [f"{kind.title()} {defenses[kind]}" for kind in DAMAGE_TYPES if kind in defenses]
            if recorded:
                positives.append(f"{item.name}: recorded defensive values {', '.join(recorded)}.")

        weight = item.stats.get("weight")
        load_problem = burdened and weight is not None and weight > 0
        mismatch = scaling_mismatch(character, item, focus) if hand else None
        if mismatch:
            limits.append(f"{item.name}: recorded scaling favors another attribute over {mismatch.title()}.")
        if (hand and requirements) or load_problem or invalid_upgrade or mismatch:
            reasons = []
            if requirements:
                reasons.append("Review same-category items whose recorded requirements your base attributes meet.")
            if load_problem:
                reasons.append(f"This slot contributes {weight} to the load. Compare lighter options to reduce it.")
            if invalid_upgrade:
                reasons.append("Review the saved upgrade before equipping or replacing this item.")
            if mismatch:
                reasons.append(f"Review alternatives with better scaling alignment for your {mismatch.title()} preference or attributes.")
            options = rank_replacements(character, assigned, sources, alternatives, slot,
                                        load_problem=load_problem, scaling_problem=bool(mismatch), focus=focus, level=level)
            tips.append({"slot": slot, "item": item.name, "reasons": reasons, "recommendations": options})

    return {"strengths": positives, "limitations": limits, "missing": missing, "tips": tips, "load": load}


def boss_comparison(character, assigned, boss, sources, alternatives=(), *, levels=None, focus=None):
    """Compare reviewable properties only within the boss's catalog revision."""
    if boss.source_revision not in sources:
        return {"advantages": [], "risks": [], "missing": ["The boss profile is unavailable."], "tips": []}
    damage_negation = boss.stats.get("damage_negation", {})
    status_response = boss.stats.get("status_response", {})
    advantages, risks, missing, tips = [], [], [], []
    levels = levels or {}
    if not any(slot.startswith(("right_", "left_")) for slot in assigned):
        missing.append("Equip an armament to compare damage types and status buildup. Armor alone cannot establish an offensive matchup.")
    for slot, name in SLOT_LABELS.items():
        item = assigned.get(slot)
        if item is None or not slot.startswith(("right_", "left_")):
            continue
        if item.source_revision != boss.source_revision:
            missing.append(f"{name}: matching catalog data is unavailable.")
            continue
        requirements = requirements_for(item, character)
        if requirements is None:
            missing.append(f"{item.name}: attribute requirements are unavailable.")
        elif requirements:
            risks.append(f"{item.name}: saved base attributes do not meet its recorded requirements.")
        damage = item.stats.get("base_damage", {})
        buildup = item.stats.get("status_buildup")
        if not damage:
            missing.append(f"{item.name}: damage types are unavailable.")
        for kind in DAMAGE_TYPES:
            if damage.get(kind, 0) <= 0:
                continue
            value = damage_negation.get(kind)
            if value is None:
                missing.append(f"{boss.name}: {kind} damage negation is unavailable.")
            elif value > 0:
                risks.append(f"{item.name}: {boss.name} has {value}% recorded {kind} damage negation.")
            elif value < 0:
                advantages.append(f"{item.name}: {boss.name} has {value}% recorded {kind} damage negation.")
        if buildup is None:
            missing.append(f"{item.name}: status buildup data is unavailable.")
        for kind in STATUS_TYPES:
            if not buildup or buildup.get(kind, 0) <= 0:
                continue
            label = kind.replace("_", " ")
            mode = status_response.get(kind)
            if mode == "immune":
                risks.append(f"{item.name}: {boss.name} is recorded as immune to {label}. Consider a different damage source.")
            elif mode == "susceptible":
                advantages.append(f"{item.name}: {boss.name} is recorded as susceptible to {label}.")
            else:
                missing.append(f"{boss.name}: response to {label} is unavailable.")
        if boss_problem(item, boss):
            tips.append({"slot": slot, "item": item.name,
                         "reasons": ["Review compatible alternatives for the recorded boss resistance or immunity."],
                         "recommendations": rank_replacements(character, assigned, sources, alternatives, slot,
                                                              boss=boss, focus=focus, level=levels.get(slot))})
    return {"advantages": list(dict.fromkeys(advantages)), "risks": list(dict.fromkeys(risks)),
            "missing": list(dict.fromkeys(missing)), "tips": tips}
