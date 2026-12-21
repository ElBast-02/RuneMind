"""Find open problems of the active character. Nothing is saved, so a notice goes away once it is fixed."""

from ..models.character import CHARACTER_ATTRIBUTES, STARTING_CLASSES, stat_budget_error
from ..models.equipment import SLOTS
from .equipment_facts import equipment_load, requirements_for


def character_problems(character):
    if character.starting_class not in STARTING_CLASSES or character.level is None:
        return [f"{character.name} has no saved class and level."]
    values = {name: getattr(character, name) for name in CHARACTER_ATTRIBUTES}
    error = stat_budget_error(character.starting_class, character.level, values)
    return [f"{character.name}: {error}"] if error else []


def build_problems(character, build, assigned, levels, sources):
    problems = []
    if not any(slot in assigned for slot in SLOTS["Hands"]):
        problems.append("no weapon is equipped.")
    for slot in (*SLOTS["Hands"], *SLOTS["Spells"]):
        item = assigned.get(slot)
        if item is None or item.source_revision not in sources:
            continue
        unmet = requirements_for(item, character)
        if unmet:
            needs = ", ".join(f"{needed} {name} (you have {actual})" for name, actual, needed in unmet)
            problems.append(f"{item.name} needs {needs}.")
        if item.category == "weapon" and item.stats.get("upgrade_max") and levels.get(slot) is None:
            problems.append(f"the upgrade level of {item.name} is not saved.")
    band = equipment_load(character, assigned, sources).get("band")
    if band in {"Heavy", "Overloaded"}:
        problems.append("the equipment is overloaded." if band == "Overloaded" else "the equipment load is heavy.")
    return [f"{build.name}: {problem}" for problem in problems]
