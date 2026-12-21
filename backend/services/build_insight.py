"""Explain a saved build in plain words. Pure rules, no database access, nothing is saved.

See docs/build-insight.md for the rules and limits.
"""

from ..models.equipment import DAMAGE_TYPES, SLOTS, STAT_KEYS, STATUS_TYPES
from .equipment_facts import equipment_load, requirements_for
from .level_plan import expected_vigor, known_level
from .readiness import matchup
from .recommendations import RANGED

# A matchup of 1 means that all of the weapon's base damage gets through.
STRONG_FROM, WEAK_UP_TO = 1.0, 0.7
RESISTS_FROM = 30  # Percent of one damage type
EXAMPLES = 3
# A second attribute joins the first when it is at least this share of it.
SECOND_ATTRIBUTE = 0.8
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
