"""Evaluate only the build facts supported by the reviewed snapshot."""

from decimal import Decimal

from ..models.equipment import DAMAGE_TYPES, SLOTS, STAT_KEYS, STATUS_TYPES


SLOT_LABELS = {slot: label for group in SLOTS.values() for slot, (label, _) in group.items()}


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


def equipment_load(character, assigned, visible_sources):
    items = list(assigned.values())
    if any(item.source_revision not in visible_sources or "weight" not in item.stats for item in items):
        return {"reason": "Weight is unavailable for at least one equipped item."}
    weight = sum((Decimal(str(item.stats["weight"])) for item in items), Decimal(0))
    if any(item.category == "talisman" and item.stats.get("load_neutral") is not True for item in items):
        return {"weight": weight, "reason": "A talisman's capacity modifier is unknown or unsupported."}
    revisions = {item.source_revision for item in items} or set(visible_sources)
    if len(revisions) != 1:
        return {"weight": weight, "reason": "A single matching equipment-load curve is unavailable."}
    source = visible_sources[next(iter(revisions))]
    capacity = source.provenance.get("endurance_capacity", {}).get(str(character.endurance))
    if capacity is None:
        return {"weight": weight, "reason": "No verified capacity for this Endurance value."}
    capacity = Decimal(str(capacity))
    ratio = weight / capacity * 100
    band = next((name for cutoff, name in ((30, "Light"), (70, "Medium"), (100, "Heavy"))
                 if weight * 100 < capacity * cutoff), "Overloaded")
    return {"weight": weight, "capacity": capacity, "ratio": ratio.quantize(Decimal("0.001")), "band": band}


def analyzed_build(character, assigned, sources, alternatives=()):
    """Derive observations and reviewable options from saved data without writing to the build."""
    positives, limits, missing, tips = [], [], [], []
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
        requirements = requirements_for(item, character) if hand else []
        if requirements is None:
            missing.append(f"{item.name}: attribute requirements are unavailable.")
        elif requirements:
            details = ", ".join(f"{stat} {actual}/{required}" for stat, actual, required in requirements)
            limits.append(f"{item.name}: unmet base requirements ({details}).")
        elif hand:
            positives.append(f"{item.name}: saved base attributes meet recorded requirements.")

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
        if requirements or (burdened and weight is not None and weight > 0):
            reasons = []
            if requirements:
                reasons.append("Review same-category items whose recorded requirements your base attributes meet.")
            if burdened and weight is not None and weight > 0:
                reasons.append(f"This slot contributes {weight} to the load. Compare lighter options to reduce it.")
            options = []
            for candidate in alternatives:
                if (candidate.id == item.id or candidate.category != item.category
                        or candidate.source_revision != item.source_revision):
                    continue
                if hand and requirements_for(candidate, character) != []:
                    continue
                candidate_weight = candidate.stats.get("weight")
                if burdened and weight is not None and (candidate_weight is None or candidate_weight >= weight):
                    continue
                options.append(candidate.name)
                if len(options) == 3:
                    break
            tips.append({"slot": slot, "item": item.name, "reasons": reasons, "options": options})

    return {"strengths": positives, "limitations": limits, "missing": missing, "tips": tips, "load": load}


def boss_comparison(character, assigned, boss, sources):
    """Compare reviewable properties only within the boss's catalog revision."""
    if boss.source_revision not in sources:
        return {"advantages": [], "risks": [], "missing": ["The boss profile is unavailable."]}
    damage_negation = boss.stats.get("damage_negation", {})
    status_response = boss.stats.get("status_response", {})
    advantages, risks, missing = [], [], []
    if not assigned:
        missing.append("Equip an armament to compare this build.")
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
    return {"advantages": list(dict.fromkeys(advantages)), "risks": list(dict.fromkeys(risks)),
            "missing": list(dict.fromkeys(missing))}
