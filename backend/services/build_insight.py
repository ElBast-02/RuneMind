"""Explain a saved build in plain words. Pure rules, no database access, nothing is saved.

See docs/build-insight.md for the rules and limits.
"""

from ..models.equipment import CATEGORIES, DAMAGE_TYPES, SLOTS, STAT_KEYS, STATUS_TYPES
from .equipment_facts import equipment_load, requirements_for
from .level_plan import expected_vigor, known_level, stage_for_level
from .readiness import LOAD_POINTS, MINIMUM_ASSESSED, expected_upgrade, matchup, part
from .recommendations import RANGED

# A matchup of 1 means that all of the weapon's base damage gets through.
STRONG_FROM, WEAK_UP_TO = 1.0, 0.7
RESISTS_FROM = 30  # Percent of one damage type
EXAMPLES = 3
# A second attribute joins the first when it is at least this share of it.
SECOND_ATTRIBUTE = 0.8
GRADES = ((95, "A+"), (85, "A"), (70, "B"), (55, "C"), (40, "D"), (0, "E"))
WAY_POINTS = 25  # Versatility for each different way to fight
MINIMUM_SCORES = 3  # The overall grade needs this many of the four scores.
STATUS_TAGS = {"blood_loss": "Bleed", "frostbite": "Frost"}


def words(kind):
    return kind.replace("_", " ")


def listed(names):
    names = list(names)
    return " and ".join(filter(None, [", ".join(names[:-1]), *names[-1:]]))


def bosses_are(count, total):
    return f"{count} of {total} bosses {'is' if count == 1 else 'are'}"


def held_items(assigned, sources, category):
    """Held items of one category, in slot order. The first one is treated as the main one."""
    return [assigned[slot] for slot in SLOTS["Hands"]
            if slot in assigned and assigned[slot].category == category and assigned[slot].source_revision in sources]


def usable_weapons(character, assigned, sources):
    """Weapons with recorded damage and requirements that the character meets."""
    return [item for item in held_items(assigned, sources, "weapon")
            if any(item.stats.get("base_damage", {}).values()) and requirements_for(item, character) == []]


def boss_matchups(weapons, bosses):
    """The best weapon counts for each boss. Bosses without recorded resistances are left out."""
    results = []
    for boss in bosses:
        options = [matchup(item, boss) for item in weapons if item.source_revision == boss.source_revision]
        options = [option for option in options if option["share"] is not None]
        if options:
            results.append((boss, max(options, key=lambda option: option["share"])))
    return results


def missing_weapon_reason(character, assigned, sources):
    weapons = held_items(assigned, sources, "weapon")
    if not weapons:
        return "Add a weapon to compare this build with bosses."
    if any(requirements_for(item, character) for item in weapons):
        return "Meet the attribute requirements of a weapon first."
    return "The damage or requirements of the held weapons are not recorded."


def side(matchups, chosen, title, facts):
    """One of the two lists: how many bosses, the clearest examples and the facts behind them."""
    # Phases and repeated encounters share a name, so one example covers them.
    unique = list(dict.fromkeys(boss.name.split(" (")[0] for boss, _ in chosen))
    names, total = unique[:EXAMPLES], len(matchups)
    if not chosen:
        return {"count": 0, "total": total, "names": [], "facts": facts,
                "summary": f"None of the {total} bosses is a {title.lower()} matchup."}
    summary = f"{title} matchup with {len(chosen)} of {total} bosses"
    if names:
        # Boss names contain commas, so semicolons separate them.
        summary += (", such as " if len(unique) > EXAMPLES else ": ") + "; ".join(names)
    return {"count": len(chosen), "total": total, "names": names, "facts": facts, "summary": summary + "."}


def strong_and_weak(character, assigned, sources, bosses):
    weapons = usable_weapons(character, assigned, sources)
    if not weapons:
        return {"missing": missing_weapon_reason(character, assigned, sources)}
    matchups = boss_matchups(weapons, bosses)
    if not matchups:
        return {"missing": "No boss resistances are recorded for this comparison."}
    total = len(matchups)
    good, bad = [], []
    for kind in dict.fromkeys(kind for _, result in matchups for kind in result["working"] + result["immune"]):
        open_to = sum(kind in result["working"] for _, result in matchups)
        immune = sum(kind in result["immune"] for _, result in matchups)
        if open_to:
            good.append(f"{bosses_are(open_to, total)} open to {words(kind)}.")
        if immune:
            bad.append(f"{bosses_are(immune, total)} immune to {words(kind)}.")
    for kind in dict.fromkeys(kind for _, result in matchups for kind in result["damage"]):
        values = [boss.stats["damage_negation"][kind] for boss, result in matchups if kind in result["damage"]]
        weaker, resistant = sum(value < 0 for value in values), sum(value >= RESISTS_FROM for value in values)
        if weaker:
            good.append(f"{bosses_are(weaker, total)} weak to {kind} damage.")
        if resistant:
            bad.append(f"{resistant} of {total} bosses resist{'s' if resistant == 1 else ''} "
                       f"at least {RESISTS_FROM}% of {kind} damage.")
    ranked = sorted(matchups, key=lambda row: (-row[1]["share"], row[0].name))
    # Rounding keeps a sum such as 0.9 + 0.1 on the right side of the limit.
    strong = [row for row in ranked if round(row[1]["share"], 6) >= STRONG_FROM]
    weak = [row for row in reversed(ranked) if round(row[1]["share"], 6) <= WEAK_UP_TO]
    return {"missing": None, "strong": side(matchups, strong, "Good", good), "weak": side(matchups, weak, "Poor", bad)}


def with_article(phrase):
    return f"{'an' if phrase[0].lower() in 'aeiou' else 'a'} {phrase}"


def main_attributes(character):
    """The highest damage attribute, and the next one when it is close."""
    first, second = sorted(STAT_KEYS, key=lambda name: -getattr(character, name))[:2]
    close = getattr(character, second) >= getattr(character, first) * SECOND_ATTRIBUTE
    return [name.title() for name in ((first, second) if close else (first,))]


def recorded(item, field, kinds):
    return [kind for kind in kinds if item.stats.get(field, {}).get(kind, 0) > 0]


def playstyle(character, assigned, sources, bosses):
    """Tags and one short text from the attributes, the main weapon, other held items and the load."""
    weapons = held_items(assigned, sources, "weapon")
    tools = held_items(assigned, sources, "catalyst")
    if not weapons and not tools:
        return {"tags": [], "text": "Add a weapon or spell tool to describe this build."}
    main = (weapons or tools)[0]
    attributes = main_attributes(character)
    statuses = recorded(main, "status_buildup", STATUS_TYPES)
    tags = [*attributes, *([main.item_type] if main.item_type else []),
            *(STATUS_TAGS.get(kind, words(kind).title()) for kind in statuses)]
    if weapons:
        tags += [kind.title() for kind in recorded(main, "base_damage", DAMAGE_TYPES) if kind != "physical"]
        tags += ["Spells"] if tools else []
    tags += [CATEGORIES[item.category] for slot, item in assigned.items()
             if slot in SLOTS["Spells"] and item.source_revision in sources]
    tags += ["Shield"] if held_items(assigned, sources, "shield") else []

    fights = "casts spells" if not weapons else "fights from range" if main.item_type in RANGED else "fights up close"
    kind = f", {with_article(main.item_type.lower())}" if main.item_type else ""
    opening = with_article(f"{listed(attributes)} build")
    text = [f"{opening[0].upper()}{opening[1:]} that {fights} with {main.name}{kind}."]
    for status in statuses:
        known = [boss.stats["status_response"][status] for boss in bosses
                 if boss.source_revision == main.source_revision and status in boss.stats.get("status_response", {})]
        works = f", which works on {known.count('susceptible')} of {len(known)} bosses" if known else ""
        text.append(f"It builds up {words(status)}{works}.")
    band = equipment_load(character, assigned, sources).get("band")
    if band:
        text.append(f"The equipment load is {band.lower()}.")
    level = known_level(character)
    vigor, _ = expected_vigor(level, None)
    compared = "at least" if character.vigor >= vigor else "less than"
    text.append(f"{character.vigor} Vigor is {compared} the {vigor} that RuneMind expects around level {level}.")
    return {"tags": list(dict.fromkeys(tags)), "text": " ".join(text)}


def graded(name, score, reason):
    letter = None if score is None else next(letter for limit, letter in GRADES if score >= limit)
    return {"name": name, "score": score, "letter": letter, "reason": reason}


def graded_parts(name, parts):
    """Add up the parts. A part without data is left out of both sides, as in boss readiness."""
    known = [row for row in parts if row["points"] is not None]
    assessed = sum(row["maximum"] for row in known)
    if assessed < MINIMUM_ASSESSED:
        return graded(name, None, " ".join(row["reason"] for row in parts if row["points"] is None))
    score = round(100 * sum(row["points"] for row in known) / assessed)
    return graded(name, score, " ".join(row["reason"] for row in parts))


def damage_grade(character, assigned, levels, sources):
    name = "Damage"
    held = [slot for slot in SLOTS["Hands"] if slot in assigned and assigned[slot].category == "weapon"
            and assigned[slot].source_revision in sources]
    if not held:
        return graded(name, None, "Add a weapon. Spell damage is not recorded.")
    slot = held[0]
    item, upgrade, limit = assigned[slot], levels.get(slot), assigned[slot].stats.get("upgrade_max")
    unmet = requirements_for(item, character)
    if unmet:
        needs = ", ".join(f"{needed} {attribute}" for attribute, _, needed in unmet)
        return graded(name, 0, f"You cannot use {item.name} properly yet. It needs {needs}.")
    level = known_level(character)
    if not limit:
        parts = [part("Upgrade", 60, None, f"{item.name} has no recorded upgrade limit.")]
    elif upgrade is None:
        parts = [part("Upgrade", 60, None, f"Save the upgrade level of {item.name}.")]
    else:
        expected = expected_upgrade(stage_for_level(level), limit)
        parts = [part("Upgrade", 60, upgrade / expected,
                      f"{item.name} is +{upgrade}. RuneMind expects about +{expected} around level {level}.")]
    scaling = {key: value for key, value in item.stats.get("scaling_coefficients", {}).items() if key in STAT_KEYS and value > 0}
    if scaling:
        best = max(scaling, key=scaling.get)
        value, highest = getattr(character, best), max(getattr(character, key) for key in STAT_KEYS)
        parts.append(part("Attribute", 40, value / highest,
                          f"It scales best with {best.title()}. Yours is {value}, and your highest damage attribute is {highest}."))
    else:
        parts.append(part("Attribute", 40, None, f"The scaling of {item.name} is not recorded."))
    return graded_parts(name, parts)


def survivability_grade(character, assigned, sources):
    level = known_level(character)
    vigor, _ = expected_vigor(level, None)
    worn = sum(slot in assigned for slot in SLOTS["Armor"])
    load = equipment_load(character, assigned, sources)
    band = load.get("band")
    return graded_parts("Survivability", [
        part("Vigor", 60, character.vigor / vigor, f"Vigor is {character.vigor}. RuneMind expects about {vigor} around level {level}."),
        part("Armor", 20, worn / len(SLOTS["Armor"]), f"{worn} of {len(SLOTS['Armor'])} armor slots are filled."),
        part("Load", 20, LOAD_POINTS[band] / 10 if band else None, f"The equipment load is {band.lower()}." if band else load["reason"]),
    ])


def versatility_grade(character, assigned, sources):
    """Count the different ways to fight: damage types, status effects, range, spells and a shield."""
    weapons = usable_weapons(character, assigned, sources)
    ways = [f"{kind} damage" for kind in DAMAGE_TYPES if any(recorded(item, "base_damage", [kind]) for item in weapons)]
    ways += [words(kind) for kind in STATUS_TYPES if any(recorded(item, "status_buildup", [kind]) for item in weapons)]
    ways += ["range"] if any(item.item_type in RANGED for item in weapons) else []
    for category, way in (("catalyst", "spells"), ("shield", "a shield")):
        # None means that the requirements are not recorded, so the item does not count.
        if any(requirements_for(item, character) == [] for item in held_items(assigned, sources, category)):
            ways.append(way)
    reason = f"Ways to fight: {listed(ways)}." if ways else "No usable weapon, spell tool or shield."
    return graded("Versatility", min(100, WAY_POINTS * len(ways)), reason)


def boss_grade(character, assigned, sources, bosses):
    matchups = boss_matchups(usable_weapons(character, assigned, sources), bosses)
    if not matchups:
        return graded("Boss Performance", None, "There is no usable weapon or boss data to compare.")
    score = round(100 * sum(min(result["share"], 1) for _, result in matchups) / len(matchups))
    return graded("Boss Performance", score, f"The average matchup with {len(matchups)} bosses is {score} out of 100.")


def grades(character, assigned, levels, sources, bosses):
    if not assigned:
        return {"overall": graded("Overall", None, "Add equipment to grade this build."), "rows": []}
    rows = [damage_grade(character, assigned, levels, sources), survivability_grade(character, assigned, sources),
            versatility_grade(character, assigned, sources), boss_grade(character, assigned, sources, bosses)]
    scores = [row["score"] for row in rows if row["score"] is not None]
    if len(scores) < MINIMUM_SCORES:
        overall = graded("Overall", None, f"At least {MINIMUM_SCORES} of the four grades are needed.")
    else:
        overall = graded("Overall", round(sum(scores) / len(scores)), f"The average of {len(scores)} grades.")
    return {"overall": overall, "rows": rows}
