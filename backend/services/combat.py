"""Explicit synthetic combat arithmetic, independent of the recommendation heuristic.

No game-specific attack motion, scaling curve, status threshold or timing is
inferred from a missing catalog value.
"""
from dataclasses import dataclass
from decimal import Decimal
import math
import random
from statistics import median
from types import SimpleNamespace

from ..models.equipment import DAMAGE_TYPES, STAT_KEYS, STATUS_TYPES


class ScenarioError(ValueError):
    """A setting the player can correct. The message is shown on the page."""


@dataclass(frozen=True)
class Scenario:
    duration: int = 60
    trials: int = 20
    seed: int = 42
    interval: float = 1.0
    opening: float = 3.0
    recovery: float = 2.0
    stamina: float = 100
    stamina_cost: float = 20
    regeneration: float = 15
    hit_chance: float = .85
    scaling_bonus: float = 0
    upgrade_multiplier: float = 1
    coefficient_mode: bool = False
    strength_correction: float = 0
    dexterity_correction: float = 0
    intelligence_correction: float = 0
    faith_correction: float = 0
    arcane_correction: float = 0
    flat_defense: bool = False
    status: str = ""
    threshold: float = 0
    proc_damage: float = 0

    def __post_init__(self):
        ranges = {
            "duration": (1, 180), "trials": (1, 40), "seed": (0, 2147483647),
            "interval": (.1, 10), "opening": (.1, 60), "recovery": (0, 60),
            "stamina": (1, 1000), "stamina_cost": (0, 1000), "regeneration": (0, 1000),
            "hit_chance": (0, 1), "scaling_bonus": (0, 10), "upgrade_multiplier": (.1, 10),
            "threshold": (0, 100000), "proc_damage": (0, 100000),
            **{key + "_correction": (0, 1) for key in STAT_KEYS},
        }
        for key, (low, high) in ranges.items():
            value = getattr(self, key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
                raise ScenarioError(f"{key.replace('_', ' ').capitalize()} must be a number from {low} to {high}.")
        if any(type(getattr(self, key)) is not int for key in ("duration", "trials", "seed")):
            raise ScenarioError("Fight length, number of fights and luck number must be whole numbers.")
        if self.status not in ("", *STATUS_TYPES) or (self.status and self.threshold <= 0):
            raise ScenarioError("Choose a status effect and set the buildup it needs.")


def with_attack(item, attack):
    """The same item, hitting with its attack power. Without it, or with spell power, it keeps its base damage at +0."""
    if attack is None or "spell" in attack:
        return item
    damage = item.stats["base_damage"] | attack["damage"]
    return SimpleNamespace(id=item.id, name=item.name, stats=item.stats | {"base_damage": damage}, attack=attack)


def decimal(value):
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _scaling_bonus(weapon, scenario):
    if not scenario.coefficient_mode:
        return decimal(scenario.scaling_bonus)
    coefficients = weapon.get("scaling_coefficients", {})
    corrections = {key: getattr(scenario, key + "_correction") for key in STAT_KEYS}
    missing = [key for key, value in corrections.items() if value > 0 and key not in coefficients]
    if missing:
        raise ValueError("This item has no recorded scaling for " + ", ".join(missing) + ". Set that share to 0.")
    return sum((decimal(coefficients[key]) * decimal(correction)
                for key, correction in corrections.items() if correction > 0), Decimal(0))


def scaling_bonus(weapon, scenario):
    return float(_scaling_bonus(weapon, scenario))


def _per_hit_decimal(weapon, boss, scenario):
    damage = weapon.get("base_damage", {})
    negation = boss.get("damage_negation", {})
    flat = boss.get("flat_defense", {})
    if not damage or not any(key in damage for key in DAMAGE_TYPES):
        raise ValueError("The catalog lists no base damage for this item, so it cannot be simulated.")
    missing = [key for key in DAMAGE_TYPES if key not in damage]
    notes = ["Counts the recorded damage types only. Not recorded: " + ", ".join(missing) + "."] if missing else []
    effective = {}
    bonus = _scaling_bonus(weapon, scenario)
    if scenario.coefficient_mode:
        notes.append("Uses the item's scaling with the attribute shares you set, the same for every damage type.")
    for key in DAMAGE_TYPES:
        if key not in damage:
            continue
        if damage[key] == 0:
            effective[key] = Decimal(0)
            continue
        if key not in negation:
            raise ValueError(f"The boss has no recorded {key} resistance, so this item cannot be simulated.")
        if scenario.flat_defense and key not in flat:
            raise ValueError(f"The boss has no recorded {key} flat defense. Turn that setting off.")
        power = decimal(damage[key]) * decimal(scenario.upgrade_multiplier) * (1 + bonus)
        if scenario.flat_defense:
            power = max(Decimal(0), power - decimal(flat[key]))
        effective[key] = max(Decimal(0), power * (1 - decimal(negation[key]) / 100))
    return effective, notes


def per_hit(weapon, boss, scenario):
    channels, notes = _per_hit_decimal(weapon, boss, scenario)
    return {key: float(value) for key, value in channels.items()}, notes


def status_input(weapon, boss, scenario):
    if not scenario.status:
        return 0, []
    response = boss.get("status_response", {}).get(scenario.status)
    if response == "immune":
        return 0, ["This boss is immune to the status effect you chose."]
    buildup = weapon.get("status_buildup", {}).get(scenario.status)
    if response != "susceptible" or buildup is None:
        return 0, ["Counts no status damage, because the buildup or the boss's response is not recorded."]
    return buildup, ["Status damage uses the buildup and damage you set."]


def simulate_trial(damage, health, buildup, scenario, seed):
    rng = random.Random(seed)
    # Preserve decimal inputs across repeated hits and threshold crossings.
    capacity = decimal(scenario.stamina)
    stamina = capacity
    cost = decimal(scenario.stamina_cost)
    regen = decimal(scenario.regeneration) / 10
    remaining = Decimal(str(health))
    accumulated = Decimal(0)
    damage = Decimal(str(damage))
    buildup = Decimal(str(buildup))
    threshold = Decimal(str(scenario.threshold))
    proc_damage = Decimal(str(scenario.proc_damage))
    open_ticks = max(1, round(decimal(scenario.opening) * 10))
    cycle = open_ticks + round(decimal(scenario.recovery) * 10)
    cooldown = max(1, round(decimal(scenario.interval) * 10))
    next_attack = 1
    attacks = hits = procs = 0
    defeat = None
    curve = [health]
    for tick in range(1, scenario.duration * 10 + 1):
        if remaining > 0:
            if tick > 1:
                stamina = min(capacity, stamina + regen)
            if (tick - 1) % cycle < open_ticks and tick >= next_attack and stamina >= cost:
                stamina -= cost
                next_attack = tick + cooldown
                attacks += 1
                if rng.random() < scenario.hit_chance:
                    hits += 1
                    accumulated += buildup
                    triggered = int(accumulated // threshold) if scenario.status and buildup else 0
                    if triggered:
                        accumulated -= triggered * threshold
                        procs += triggered
                    remaining = max(Decimal(0), remaining - damage - triggered * proc_damage)
                    if remaining == 0:
                        defeat = tick / 10
        if tick % 10 == 0:
            curve.append(float(remaining))
    elapsed = defeat if defeat is not None else scenario.duration
    dealt = float(Decimal(str(health)) - remaining)
    return {"damage": dealt, "dps": dealt / elapsed,
            "defeat": defeat, "health": curve, "attacks": attacks, "hits": hits, "procs": procs,
            "stamina_spent": float(attacks * cost), "remaining_stamina": float(stamina)}


def summarize(values):
    ordered = sorted(values)
    return {"median": round(median(ordered), 3), "minimum": round(ordered[0], 3),
            "maximum": round(ordered[-1], 3)}


def simulate(weapon, boss, scenario):
    """Return empirical ranges and a pointwise median trajectory for finite trials."""
    health = boss.get("health")
    if health is None or health <= 0:
        raise ValueError("The boss has no recorded health, so this fight cannot be simulated.")
    channels, notes = _per_hit_decimal(weapon, boss, scenario)
    buildup, warnings = status_input(weapon, boss, scenario)
    total = sum(channels.values(), Decimal(0))
    outcomes = [simulate_trial(total, health, buildup, scenario, scenario.seed + i)
                for i in range(scenario.trials)]
    defeated = [row["defeat"] for row in outcomes if row["defeat"] is not None]
    return {"channels": {k: float(round(v, 3)) for k, v in channels.items()}, "notes": notes + warnings,
            "damage": summarize([row["damage"] for row in outcomes]),
            "dps": summarize([row["dps"] for row in outcomes]),
            "defeat": summarize(defeated) if defeated else None, "completed": len(defeated),
            "trials": scenario.trials, "attacks": summarize([row["attacks"] for row in outcomes]),
            "procs": summarize([row["procs"] for row in outcomes]),
            "stamina_spent": summarize([row["stamina_spent"] for row in outcomes]),
            "remaining_stamina": summarize([row["remaining_stamina"] for row in outcomes]),
            "raw_median_dps": median(row["dps"] for row in outcomes),
            "raw_median_damage": median(row["damage"] for row in outcomes),
            "health": [summarize([row["health"][i] for row in outcomes]) for i in range(scenario.duration + 1)],
            "initial_health": health}


def percent_change(before, after):
    if before <= 0:
        return None
    return round(100 * (after - before) / before, 1)


def compare_shortlist(current, choices, boss, scenario, adjusted, *, require_complete_requirements=False):
    """Keep the baseline first. Preserve heuristic order for ties and unranked rows."""
    rows = []
    for index, item in enumerate([current, *choices]):
        settings = adjusted if index else scenario
        row = {"name": item.name, "item_id": getattr(item, "id", None),
               "attack": getattr(item, "attack", None),
               "kind": f"Alt {index}" if index else "Current"}
        rows.append(row)
        try:
            outcome = simulate(item.stats, boss.stats, settings)
        except ValueError as exc:
            row["error"] = str(exc)
            continue
        row["outcome"] = outcome
        response = boss.stats.get("status_response", {}).get(settings.status)
        status_known = not settings.status or response == "immune" or (
            response == "susceptible" and settings.status in item.stats.get("status_buildup", {}))
        row["complete"] = status_known and all(
            key in item.stats.get("base_damage", {}) for key in DAMAGE_TYPES)
        if require_complete_requirements and set(item.stats.get("requirements", {})) != set(STAT_KEYS):
            row["complete"] = False
            outcome["notes"].append("Some attribute requirements are not recorded, so this result has no rank.")
        if index and row["complete"] and rows[0].get("complete"):
            base = rows[0]["outcome"]
            row["dps_delta"] = percent_change(base["raw_median_dps"], outcome["raw_median_dps"])
            row["damage_delta"] = percent_change(base["raw_median_damage"], outcome["raw_median_damage"])
            if base["completed"] == outcome["completed"] == scenario.trials:
                row["time_delta"] = percent_change(base["defeat"]["median"], outcome["defeat"]["median"])
    eligible = [row for row in rows[1:] if row.get("complete")]
    eligible.sort(key=lambda row: (-row["outcome"]["completed"], -row["outcome"]["raw_median_dps"]))
    for i, row in enumerate(eligible, 1):
        row["rank"] = i
        row["kind"] = f"Rank {i}"
    return [rows[0], *eligible, *(row for row in rows[1:] if not row.get("complete"))]
