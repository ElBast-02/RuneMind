"""Does the three-item shortlist ever leave out the weapon that performs best?

The website suggests three weapons by score. This check also simulates every weapon the character can use
and looks for the best result among them. All items and bosses are made up.

python -m research.shortlist_evaluation
"""

import json
from pathlib import Path
from types import SimpleNamespace

from backend.models.character import STARTING_CLASSES
from backend.models.equipment import STAT_KEYS
from backend.services.combat import Scenario, simulate
from backend.services.equipment_facts import equipment_load, requirements_for
from backend.services.recommendations import rank_replacements

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/task5j-pilot.json"
# Every attack hits, so the result does not depend on luck. The fight is too short to defeat a boss.
FIGHT = Scenario(duration=5, trials=1, hit_chance=1)


def characters():
    """Every starting class, once as it starts and once ten levels higher in each weapon attribute.

    None of them is in the 17 scenarios that were used while the scores were written.
    """
    for name, stats in STARTING_CLASSES.items():
        for extra in (0, 10):
            raised = {key: stats[key] + extra for key in STAT_KEYS}
            yield f"{name} +{extra}", SimpleNamespace(**stats | raised, talisman_slots=1)


def damage(weapon, boss):
    return simulate(weapon.stats, boss.stats, FIGHT)["damage"]["median"]


def usable(character, weapon, sources):
    """The rules a player must obey, checked here without the ranking code."""
    load = equipment_load(character, {"right_1": weapon}, sources)
    return requirements_for(weapon, character) == [] and load.get("band") != "Overloaded"


def evaluate(path=FIXTURE):
    data = json.loads(path.read_bytes())
    revision = data["source"]["revision"]
    sources = {revision: SimpleNamespace(provenance=data["source"])}
    items = [SimpleNamespace(**row, source_revision=revision, item_type=row.get("type")) for row in data["items"]]
    weapons = [item for item in items if item.category == "weapon"]
    bosses = [item for item in items if item.category == "boss"]
    rows = []
    for character_name, character in characters():
        for current in weapons:
            for boss in bosses:
                ranked = rank_replacements(character, {"right_1": current}, sources, weapons, "right_1", boss=boss, limit=None)
                order = [row["id"] for row in ranked]
                results = {weapon.id: damage(weapon, boss) for weapon in weapons
                           if weapon.id != current.id and usable(character, weapon, sources)}
                most = max(results.values(), default=0)
                better = most > damage(current, boss)
                best = [number for number, result in results.items() if result == most] if better else []
                positions = [order.index(number) + 1 for number in best if number in order]
                rows.append({"character": character_name, "current": current.name, "boss": boss.name,
                             "usable": all(number in results for number in order), "suggested": len(order[:3]),
                             "better_exists": better, "position_of_best": min(positions, default=None),
                             "loss": None if not better else round(
                                 100 * (1 - max((results[number] for number in order[:3]), default=0) / most), 1)})
    better = [row for row in rows if row["better_exists"]]
    missed = [row for row in better if row["position_of_best"] not in (1, 2, 3)]
    return {"builds": len(rows), "better_exists": len(better), "best_in_top_3": len(better) - len(missed),
            "best_is_first": sum(row["position_of_best"] == 1 for row in better),
            "missed": missed, "unusable_suggestions": sum(not row["usable"] for row in rows)}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
