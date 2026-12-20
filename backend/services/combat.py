"""Explicit synthetic combat arithmetic, independent of the recommendation heuristic.

No game-specific attack motion, scaling curve, status threshold or timing is
inferred from a missing catalog value.
"""
from dataclasses import dataclass
import math
import random
from statistics import median

from ..models.equipment import DAMAGE_TYPES, STAT_KEYS, STATUS_TYPES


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
                raise ValueError(f"Invalid scenario parameter: {key}.")
        if any(type(getattr(self, key)) is not int for key in ("duration", "trials", "seed")):
            raise ValueError("Duration, trial count and seed must be integers.")
        if self.status not in ("", *STATUS_TYPES) or (self.status and self.threshold <= 0):
            raise ValueError("Select a supported status and an explicit positive threshold.")


def scaling_bonus(weapon, scenario):
    if not scenario.coefficient_mode:
        return scenario.scaling_bonus
    coefficients = weapon.get("scaling_coefficients", {})
    corrections = {key: getattr(scenario, key + "_correction") for key in STAT_KEYS}
    missing = [key for key, value in corrections.items() if value > 0 and key not in coefficients]
    if missing:
        raise ValueError("Recorded numerical scaling is unavailable for " + ", ".join(missing) + ".")
    return sum(coefficients[key] * correction for key, correction in corrections.items() if correction > 0)


def per_hit(weapon, boss, scenario):
    damage = weapon.get("base_damage", {})
    negation = boss.get("damage_negation", {})
    flat = boss.get("flat_defense", {})
    if not damage or not any(key in damage for key in DAMAGE_TYPES):
        raise ValueError("Recorded base damage is unavailable.")
    missing = [key for key in DAMAGE_TYPES if key not in damage]
    notes = ["Unrecorded damage channels are omitted: " + ", ".join(missing)] if missing else []
    effective = {}
    bonus = scaling_bonus(weapon, scenario)
    if scenario.coefficient_mode:
        notes.append("Uses recorded coefficients with explicitly supplied synthetic correction fractions; channel-specific scaling is unverified.")
    for key in DAMAGE_TYPES:
        if key not in damage:
            continue
        if damage[key] == 0:
            effective[key] = 0
            continue
        if key not in negation:
            raise ValueError(f"Target {key} negation is unavailable.")
        if scenario.flat_defense and key not in flat:
            raise ValueError(f"Target {key} flat defense is unavailable.")
        power = damage[key] * scenario.upgrade_multiplier * (1 + bonus)
        if scenario.flat_defense:
            power = max(0, power - flat[key])
        effective[key] = max(0, power * (1 - negation[key] / 100))
    return effective, notes


def status_input(weapon, boss, scenario):
    if not scenario.status:
        return 0, []
    response = boss.get("status_response", {}).get(scenario.status)
    if response == "immune":
        return 0, ["The target is recorded immune to the selected status."]
    buildup = weapon.get("status_buildup", {}).get(scenario.status)
    if response != "susceptible" or buildup is None:
        return 0, ["Selected status response or buildup is unavailable; status damage is omitted."]
    return buildup, ["Status threshold and proc damage are explicit synthetic assumptions."]


def simulate_trial(damage, health, buildup, scenario, seed):
    rng = random.Random(seed)
    stamina, remaining, accumulated = scenario.stamina, health, 0.0
    open_ticks = max(1, round(scenario.opening * 10))
    cycle = open_ticks + round(scenario.recovery * 10)
    cooldown = max(1, round(scenario.interval * 10))
    next_attack = 1
    attacks = hits = procs = 0
    defeat = None
    curve = [health]
    for tick in range(1, scenario.duration * 10 + 1):
        if remaining > 0:
            if tick > 1:
                stamina = min(scenario.stamina, stamina + scenario.regeneration / 10)
            if (tick - 1) % cycle < open_ticks and tick >= next_attack and stamina + 1e-9 >= scenario.stamina_cost:
                stamina = max(0, stamina - scenario.stamina_cost)
                next_attack = tick + cooldown
                attacks += 1
                if rng.random() < scenario.hit_chance:
                    hits += 1
                    accumulated += buildup
                    triggered = int(accumulated // scenario.threshold) if scenario.status and buildup else 0
                    if triggered:
                        accumulated -= triggered * scenario.threshold
                        procs += triggered
                    remaining = max(0, remaining - damage - triggered * scenario.proc_damage)
                    if remaining == 0:
                        defeat = tick / 10
        if tick % 10 == 0:
            curve.append(remaining)
    elapsed = defeat if defeat is not None else scenario.duration
    return {"damage": health - remaining, "dps": (health - remaining) / elapsed,
            "defeat": defeat, "health": curve, "attacks": attacks, "hits": hits, "procs": procs}


def summarize(values):
    ordered = sorted(values)
    return {"median": round(median(ordered), 3), "minimum": round(ordered[0], 3),
            "maximum": round(ordered[-1], 3)}


def simulate(weapon, boss, scenario):
    """Return empirical ranges and a pointwise median trajectory for finite trials."""
    health = boss.get("health")
    if health is None or health <= 0:
        raise ValueError("Recorded target health is unavailable.")
    channels, notes = per_hit(weapon, boss, scenario)
    buildup, warnings = status_input(weapon, boss, scenario)
    outcomes = [simulate_trial(sum(channels.values()), health, buildup, scenario, scenario.seed + i)
                for i in range(scenario.trials)]
    defeated = [row["defeat"] for row in outcomes if row["defeat"] is not None]
    return {"channels": {k: round(v, 3) for k, v in channels.items()}, "notes": notes + warnings,
            "damage": summarize([row["damage"] for row in outcomes]),
            "dps": summarize([row["dps"] for row in outcomes]),
            "defeat": summarize(defeated) if defeated else None, "completed": len(defeated),
            "trials": scenario.trials, "attacks": summarize([row["attacks"] for row in outcomes]),
            "procs": summarize([row["procs"] for row in outcomes]),
            "health": [summarize([row["health"][i] for row in outcomes]) for i in range(scenario.duration + 1)],
            "initial_health": health}
