"""Deterministic synthetic cross-product. Expected values use closed-form arithmetic."""
from itertools import product
import json
from types import SimpleNamespace

from backend.models.equipment import DAMAGE_TYPES
from backend.services.combat import Scenario, compare_shortlist
from backend.services.recommendations import rank_replacements
from research.recommendation_evaluation import context


def evaluate():
    rows = []
    for channel, resist, strength, interval in product(DAMAGE_TYPES, (0, 25, 50, 100), (5, 10, 20), (1, 2)):
        def weapon(idx, power, minimum):
            damage = dict.fromkeys(DAMAGE_TYPES, 0) | {channel: power}
            return dict(id=idx, category="weapon", name=f"Trial {idx}", source_revision="evaluation",
                        stats={"base_damage": damage, "requirements": {"strength": minimum}, "weight": 3})
        items = [weapon(1, 20, 1), weapon(2, 40, 10), weapon(3, 80, 20), weapon(4, 120, 30)]
        character, assigned, sources, options, _ = context({"items": items}, {
            "assigned": {"right_1": 1}, "candidates": [2, 3, 4], "attributes": {"strength": strength}})
        boss = SimpleNamespace(source_revision="evaluation", stats={"health": 160, "damage_negation": {channel: resist}})
        ranked = rank_replacements(character, assigned, sources, options, "right_1", boss=boss)
        expected = [] if resist == 100 else {5: [], 10: [2], 20: [3, 2]}[strength]
        actual = [r["id"] for r in ranked]
        scenario = Scenario(duration=5, opening=5, interval=interval, trials=1, hit_chance=1, stamina_cost=0)
        choices = [next(item for item in options if item.id == idx) for idx in reversed(actual)]
        result = compare_shortlist(assigned["right_1"], choices, boss, scenario, scenario)
        checks = [actual == expected, [r["name"] for r in result] == [f"Trial {i}" for i in [1, *expected]]]
        for r, idx in zip(result, [1, *expected]):
            per_hit = {1: 20, 2: 40, 3: 80}[idx] * (100 - resist) // 100
            hits = 1 + 4 // interval
            total = min(160, hits * per_hit)
            finish = (1 + 10 * interval * (159 // per_hit)) / 10 if total == 160 else None
            outcome = r["outcome"]
            checks.extend([outcome["damage"]["median"] == total,
                           (outcome["defeat"]["median"] if outcome["defeat"] else None) == finish,
                           outcome["dps"]["median"] == round(total / (finish or 5), 3)])
        rows.append(dict(channel=channel, negation=resist, strength=strength, interval=interval,
                         expected=expected, actual=actual, passed=all(checks)))
    return {"scenarios": len(rows), "passed": sum(r["passed"] for r in rows),
            "abstentions_expected": sum(not r["expected"] for r in rows), "details": rows}


if __name__ == "__main__":
    report = evaluate()
    print(json.dumps(report, indent=2))
    raise SystemExit(report["passed"] != report["scenarios"])
