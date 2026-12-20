"""Reproducible synthetic evaluation; scenario labels are authored separately from scores."""

import argparse
import json
import statistics
import time
from pathlib import Path
from types import SimpleNamespace

from backend.models.equipment import STAT_KEYS
from backend.services.equipment_facts import equipment_load, requirements_for
from backend.services.recommendations import rank_replacements

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/recommendation-evaluation.json"


def context(fixture, scenario):
    items = {row["id"]: SimpleNamespace(**row) for row in fixture["items"]}
    attributes = dict.fromkeys(STAT_KEYS, 10) | scenario.get("attributes", {})
    character = SimpleNamespace(**attributes, endurance=scenario.get("endurance", 13), talisman_slots=4)
    sources = {"evaluation": SimpleNamespace(provenance={"endurance_capacity": {"13": 50, "25": 80}}),
               "other": SimpleNamespace(provenance={"endurance_capacity": {"13": 50}})}
    assigned = {key: items[value] for key, value in scenario["assigned"].items()}
    candidates = [items[key] for key in scenario["candidates"]]
    boss = items.get(scenario.get("boss"))
    return character, assigned, sources, candidates, boss


def alphabetical(character, assigned, candidates, slot, burdened):
    """Previous alphabetical selection rules, applied to the same limitation."""
    current = assigned[slot]
    result = []
    for item in sorted(candidates, key=lambda item: (item.name.casefold(), item.id)):
        if item.id == current.id or item.category != current.category or item.source_revision != current.source_revision:
            continue
        if item.category in {"weapon", "shield", "catalyst"} and requirements_for(item, character) != []:
            continue
        weight = current.stats.get("weight")
        other = item.stats.get("weight")
        if burdened and weight is not None and (other is None or other >= weight):
            continue
        result.append(item.id)
    return result[:3]


def evaluate(path=FIXTURE, repeats=30):
    fixture = json.loads(path.read_bytes())
    details = []
    timing = {"ranked": [], "alphabetical": []}
    for scenario in fixture["scenarios"]:
        character, assigned, sources, candidates, boss = context(fixture, scenario)
        slot = scenario["slot"]
        burden = equipment_load(character, assigned, sources).get("band") in {"Heavy", "Overloaded"}
        kwargs = dict(load_problem=burden, boss=boss, focus=scenario.get("focus"), level=scenario.get("level"))

        def ranked(pool):
            return [row["id"] for row in rank_replacements(character, assigned, sources, pool, slot, **kwargs)]

        def baseline(pool):
            return alphabetical(character, assigned, pool, slot, burden)

        row = {"scenario": scenario["name"], "expected_relevant": scenario["relevant"],
               "expected_valid": scenario["valid"]}
        for label, function in (("ranked", ranked), ("alphabetical", baseline)):
            result = function(candidates)
            row[label] = result
            row[label + "_consistent"] = result == function(list(reversed(candidates)))
            for _ in range(repeats):
                started = time.perf_counter_ns()
                function(candidates)
                timing[label].append((time.perf_counter_ns() - started) / 1_000_000)
        details.append(row)

    def metrics(label):
        relevant_rows = [row for row in details if row["expected_relevant"]]
        predictions = [(item, row) for row in details for item in row[label]]
        no_valid = [row for row in details if not row["expected_valid"]]
        missing_rows = [row for row in details if row["scenario"] in {"missing-data", "no-suitable"}]
        correct = sum(item in row["expected_valid"] for item, row in predictions)
        denominator = len(predictions)
        return {
            "recommendations": denominator,
            "validity": correct / denominator if denominator else None,
            "constraint_violation_rate": (denominator - correct) / denominator if denominator else None,
            "top1_relevance": sum(bool(row[label]) and row[label][0] in row["expected_relevant"]
                                  for row in relevant_rows) / len(relevant_rows),
            "precision_at_3": statistics.mean(
                sum(item in row["expected_relevant"] for item in row[label]) / 3 for row in relevant_rows),
            "recall_at_3": statistics.mean(
                len(set(row[label]) & set(row["expected_relevant"])) / len(row["expected_relevant"])
                for row in relevant_rows),
            "precision_at_3_ceiling": statistics.mean(
                min(3, len(set(row["expected_valid"]) & set(row["expected_relevant"]))) / 3
                for row in relevant_rows),
            "recall_at_3_ceiling": statistics.mean(
                min(3, len(set(row["expected_valid"]) & set(row["expected_relevant"]))) / len(row["expected_relevant"])
                for row in relevant_rows),
            "coverage": sum(bool(row[label]) for row in details) / len(details),
            "no_valid_abstention": sum(not row[label] for row in no_valid) / len(no_valid),
            "missing_data_constraint_handling": sum(
                all(item in row["expected_valid"] for item in row[label]) for row in missing_rows
            ) / len(missing_rows),
            "ranking_consistency": sum(row[label + "_consistent"] for row in details) / len(details),
            "mean_ms": statistics.mean(timing[label]),
            "p95_ms": sorted(timing[label])[int(.95 * (len(timing[label]) - 1))],
        }
    return {"scenario_count": len(details), "repeats": repeats,
            "ranked": metrics("ranked"), "alphabetical": metrics("alphabetical"), "details": details}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(evaluate(), indent=2)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
