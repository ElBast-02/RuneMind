import unittest
from types import SimpleNamespace

from test_readiness import item, person

from backend.services.equipment_facts import equipment_load
from backend.services.level_plan import plan_levels

SOURCES = {"r": SimpleNamespace(provenance={"endurance_capacity": {"25": 72, "28": 75, "30": 77.6, "99": 160}})}


def talisman(weight=1.5, **stats):
    return SimpleNamespace(name="Ring", category="talisman", source_revision="r", stats={"weight": weight, "load_neutral": False} | stats)


ARSENAL = talisman(load_effect={"multiplier": 1.19})
FAVOR = talisman(load_effect={"multiplier": 1.065})


def load(*talismans, weight=54.6, **values):
    assigned = {"chest": item("chest", weight=weight)} | {f"talisman_{number}": row for number, row in enumerate(talismans, 1)}
    return equipment_load(person(**{"endurance": 25} | values), assigned, SOURCES)


class LoadTalismans(unittest.TestCase):
    def test_limits_match_the_owners_game(self):
        self.assertEqual([(float(load(*worn)["capacity"]), load(*worn)["band"]) for worn in ((), (ARSENAL,), (FAVOR,), (ARSENAL, FAVOR))],
                         [(72.0, "Heavy"), (85.7, "Medium"), (76.7, "Heavy"), (91.2, "Medium")])

    def test_added_endurance_moves_along_the_curve_and_stops_at_99(self):
        seal = talisman(load_effect={"endurance": 3})
        self.assertEqual(load(seal)["capacity"], 75)
        self.assertEqual(load(seal, endurance=98)["capacity"], 160)

    def test_an_unrecorded_effect_keeps_the_load_unknown(self):
        result = load(ARSENAL, talisman())
        self.assertNotIn("band", result)
        self.assertIn("not recorded", result["reason"])

    def test_the_level_plan_uses_the_raised_limit(self):
        curve = {"r": SimpleNamespace(provenance={"endurance_capacity": {str(level): level * 3 for level in range(1, 100)}})}
        assigned = {"right_1": item(weight=50), "talisman_1": talisman(0, load_effect={"multiplier": 1.1})}
        steps = plan_levels(person(mind=10), assigned, curve, 10)["steps"]
        # Without the talisman the same weight needs 24 Endurance.
        self.assertEqual([(row["before"], row["after"]) for row in steps if row["attribute"] == "Endurance"], [(20, 22)])


if __name__ == "__main__":
    unittest.main()
