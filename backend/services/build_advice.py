"""Collect equipment suggestions for every slot of a saved build. Pure rules, nothing is saved."""

from decimal import Decimal

from ..models.equipment import DAMAGE_TYPES, SLOTS, STAT_KEYS
from .equipment import SLOT_LABELS
from .equipment_facts import equipment_load, requirements_for
from .recommendations import ARMOR, HAND, rank_for_empty_slot, rank_replacements

# An empty slot gets a suggestion only here. Other empty slots are a normal choice.
FILL_SLOTS = ("right_1", *SLOTS["Armor"])
ATTRIBUTE_WORDS = ("strength", "dexterity", "intelligence", "faith")
LOW_VIGOR = 40
MEDIUM_LIMIT = Decimal("0.7")
LIGHTER_SHARE = 2 / 3
IDEAS_PER_NEED = 2


def average_defense(stats):
    defenses = stats.get("defenses", {})
    return round(sum(defenses.get(kind, 0) for kind in DAMAGE_TYPES) / len(DAMAGE_TYPES), 1)


def best_armor(rows, limit=3):
    """Pieces that end the heavy load come first, then most defense. Of a piece and its altered copy, keep the better."""
    best = {}
    for row in sorted(rows, key=lambda row: (row.get("load_band_change", 0) <= 0, -row["score"], row["name"])):
        best.setdefault(row["name"].casefold().removesuffix(" (altered)"), row)
    return list(best.values())[:limit]


def armor_replacements(character, assigned, sources, candidates, slot, burdened):
    """Heavy builds get the best defense among lighter pieces. Other builds get more defense at the same load class.

    When the load is unknown, only pieces that are not heavier are safe to suggest.
    """
    current = assigned[slot]
    load_known = "band" in equipment_load(character, assigned, sources)
    burdened = burdened and current.stats.get("weight", 0) > 0
    now = average_defense(current.stats)
    kept = []
    for row in rank_replacements(character, assigned, sources, candidates, slot, load_problem=burdened, limit=None):
        row |= {"measure": "Average defense", "components": {}, "current_score": now,
                "score": average_defense({"defenses": row["defense"] or {}})}
        if burdened:
            useful = row["load_band_change"] > 0 or row["weight"] <= current.stats["weight"] * LIGHTER_SHARE
        elif load_known:
            useful = row["load_band_change"] == 0 and row["score"] > now
            row["benefits"] = ["More average defense, and the load class stays the same."]
        else:
            useful = row["score"] > now and (row["weight"] or 0) <= current.stats.get("weight", 0)
            row["benefits"] = ["More average defense, and it is not heavier."]
        if useful:
            kept.append(row)
    return best_armor(kept)


def armor_for_empty_slot(character, assigned, sources, candidates, slot):
    """Share the weight left before a heavy load between the empty armor slots."""
    load = equipment_load(character, assigned, sources)
    if "capacity" not in load:
        return []
    empty = sum(name not in assigned for name in SLOTS["Armor"])
    allowance = (load["capacity"] * MEDIUM_LIMIT - load["weight"]) / empty
    rows = [row for row in rank_for_empty_slot(character, assigned, sources, candidates, slot, limit=None)
            if row["stats"]["weight"] <= allowance]
    for row in rows:
        row |= {"measure": "Average defense", "components": {}, "score": average_defense(row["stats"])}
    return best_armor(rows)


def slot_advice(character, assigned, sources, items, *, levels=None, boss=None, focus=None):
    """Return one entry per slot that has a better option."""
    burdened = equipment_load(character, assigned, sources).get("band") in {"Heavy", "Overloaded"}
    by_category = {}
    for item in items:
        by_category.setdefault(item.category, []).append(item)
    advice = []
    for slot, label in SLOT_LABELS.items():
        item = assigned.get(slot)
        if item is None:
            if slot in FILL_SLOTS and not (slot == "right_1" and any(name in assigned for name in SLOTS["Hands"])):
                if slot == "right_1":
                    options = rank_for_empty_slot(character, assigned, sources, by_category.get("weapon", []), slot,
                                                  boss=boss, focus=focus)
                else:
                    options = armor_for_empty_slot(character, assigned, sources, by_category.get(slot, []), slot)
                if options:
                    advice.append({"slot": slot, "label": label, "item": None, "options": options})
            continue
        candidates = by_category.get(item.category, [])
        if item.category in ARMOR:
            # The catalog does not record a boss's attacks, so armor advice is the same for every boss.
            options = armor_replacements(character, assigned, sources, candidates, slot, burdened)
        elif item.category in HAND:
            options = rank_replacements(character, assigned, sources, candidates, slot, boss=boss, focus=focus,
                                        level=(levels or {}).get(slot), better_only=True)
        else:
            continue
        if options:
            advice.append({"slot": slot, "label": label, "item": item, "options": options})
    return advice


def talisman_ideas(character, assigned, sources, talismans, limit=4):
    """Match a need of this build with words in a talisman's effect. Effect strength is not scored."""
    needs = []
    if equipment_load(character, assigned, sources).get("band") in {"Heavy", "Overloaded"}:
        needs.append((("maximum equip", "equip load"), "Your load is heavy, and this raises the limit. Equip it to see the new load."))
    held = [assigned[slot] for slot in SLOTS["Hands"] if slot in assigned and assigned[slot].source_revision in sources]
    for item in held:
        for name, actual, needed in requirements_for(item, character) or []:
            if name.casefold() in ATTRIBUTE_WORDS:
                needs.append((("raises " + name.casefold(), "boosts " + name.casefold()),
                              f"{item.name} needs {needed} {name} and you have {actual}."))
    if character.vigor < LOW_VIGOR:
        needs.append((("raises maximum hp",), f"Your Vigor is {character.vigor}, so more health helps."))
    for item in held[:1]:
        for kind, amount in item.stats.get("base_damage", {}).items():
            if amount > 0 and kind != "physical":
                needs.append(((f"raises {kind} attack",), f"{item.name} deals {kind} damage."))
        scaling = item.stats.get("scaling_coefficients", {})
        best = max(STAT_KEYS, key=lambda name: scaling.get(name, 0))
        if scaling.get(best) and best in ATTRIBUTE_WORDS:
            needs.append((("raises " + best, "boosts " + best), f"{item.name} scales best with {best.title()}."))
    worn = {item.id for item in assigned.values()}
    ideas = {}
    for words, reason in needs:
        matches = 0
        for talisman in talismans:
            effect = talisman.stats.get("effect", "").casefold()
            if (matches < IDEAS_PER_NEED and talisman.id not in worn | ideas.keys()
                    and talisman.source_revision in sources and any(word in effect for word in words)):
                ideas[talisman.id] = {"item": talisman, "reason": reason}
                matches += 1
    return list(ideas.values())[:limit]
