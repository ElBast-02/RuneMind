import unittest
from types import SimpleNamespace

from test_readiness import person

from backend.services.attack_power import attack_power, same_share_level
from backend.services.recommendations import rank_replacements

DAMAGE = ("physical", "magic", "fire", "lightning", "holy")
ATTRIBUTES = ("strength", "dexterity", "intelligence", "faith", "arcane")


def growth(limit, last):
    """Upgrade levels that rise in equal steps from 1 to the last multiplier."""
    levels = [1 + (last - 1) * level / limit for level in range(limit + 1)]
    return {"damage": dict.fromkeys(DAMAGE, levels), "scaling": dict.fromkeys(ATTRIBUTES, [1] * (limit + 1))}


# The curve gives 0.5 at every attribute value, so the sums stay easy to check.
SOURCES = {"r": SimpleNamespace(provenance={
    "endurance_capacity": {str(level): 100 for level in range(1, 100)},
    "weapon_tables": {"curves": {"0": [0.5] * 99}, "upgrades": {"special": growth(10, 2), "normal": growth(25, 2)}},
})}


def weapon(number, name, base, limit, *, model=True, kind="Katana", strength=10):
    stats = {"weight": 5, "base_damage": {"physical": base}, "scaling_coefficients": {"dexterity": 1}, "upgrade_max": limit,
             "requirements": dict.fromkeys(ATTRIBUTES, 0) | {"strength": strength}}
    if model:
        stats["attack_model"] = {"upgrades": "special" if limit == 10 else "normal", "curves": {"physical": "0"},
                                 "scales_with": {"physical": ["strength", "dexterity"]}}
    return SimpleNamespace(id=number, name=name, category="weapon", item_type=kind, source_revision="r", stats=stats)


def ranked(current, *options, level=None, **settings):
    return rank_replacements(person(), {"right_1": current}, SOURCES, options, "right_1", level=level, better_only=True, **settings)


class AttackPowerTests(unittest.TestCase):
    def test_matches_the_owners_game(self):
        """Bloodhound's Fang +9 with Strength 32 and Dexterity 42 shows 325 + 292 in the game."""
        table = {"damage": {"physical": [1] * 9 + [2.305]}, "scaling": {"strength": [1] * 9 + [1.72], "dexterity": [1] * 9 + [1.72]}}
        curve = [0] * 99
        curve[31], curve[41] = 0.442631, 0.569117
        source = SimpleNamespace(provenance={"weapon_tables": {"curves": {"0": curve}, "upgrades": {"special": table}}})
        fang = weapon(1, "Fang", 141, 10)
        fang.stats["scaling_coefficients"] = {"strength": 0.41, "dexterity": 0.6}
        result = attack_power(fang, person(strength=32, dexterity=42), source, 9)
        self.assertEqual((result["base"], result["bonus"], result["total"]), (325, 292, 617))

    def test_formula_and_levels(self):
        sword = weapon(1, "Sword", 100, 10)
        self.assertEqual([attack_power(sword, person(), SOURCES["r"], level)["total"] for level in (None, 0, 5, 10)], [150, 150, 225, 300])
        self.assertIsNone(attack_power(sword, person(), SOURCES["r"], 11))

    def test_an_unmet_requirement_costs_the_bonus_and_40_percent(self):
        result = attack_power(weapon(1, "Sword", 100, 10, strength=99), person(), SOURCES["r"], 0)
        self.assertEqual((result["total"], result["bonus"]), (60, 0))

    def test_missing_data_gives_no_attack(self):
        self.assertIsNone(attack_power(weapon(1, "Sword", 100, 10, model=False), person(), SOURCES["r"], 0))
        self.assertIsNone(attack_power(weapon(1, "Sword", 100, 10), person(), SimpleNamespace(provenance={}), 0))

    def test_same_share_of_the_limit(self):
        self.assertEqual([same_share_level(*row) for row in ((4, 10, 25), (9, 10, 25), (25, 25, 10), (None, 10, 25), (0, None, 25))],
                         [10, 22, 10, 0, 0])


class WeaponRankingTests(unittest.TestCase):
    def test_compares_at_the_same_share_of_the_limit(self):
        current, better, weaker = weapon(1, "Now", 100, 10), weapon(2, "Better", 120, 25), weapon(3, "Weaker", 90, 25)
        rows = ranked(current, better, weaker, level=4)
        self.assertEqual([row["name"] for row in rows], ["Better"])
        self.assertEqual((rows[0]["current_attack"]["level"], rows[0]["attack"]["level"]), (4, 10))
        self.assertEqual((rows[0]["current_attack"]["total"], rows[0]["attack"]["total"]), (210, 252))
        self.assertIn("More attack power.", rows[0]["benefits"])

    def test_another_weapon_type_is_named_as_a_trade_off(self):
        row = ranked(weapon(1, "Now", 100, 10), weapon(2, "Axe", 120, 25, kind="Greataxe"))[0]
        self.assertTrue(any("another weapon type" in text for text in row["disadvantages"]))

    def test_missing_data(self):
        current, plain = weapon(1, "Now", 100, 10), weapon(2, "Plain", 200, 25, model=False)
        self.assertEqual(ranked(current, plain, level=9), [])
        old = weapon(3, "Old", 100, 10, model=False)
        row = ranked(old, plain, level=9)[0]
        self.assertIsNone(row["attack"])
        self.assertIn("Higher base damage.", row["benefits"])


if __name__ == "__main__":
    unittest.main()
