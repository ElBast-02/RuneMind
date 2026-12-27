import unittest
from types import SimpleNamespace

from boss_fixture import BossFixture
from test_readiness import person

from backend.extensions import db
from backend.models.equipment import CatalogSource
from backend.services.attack_power import attack_power, same_share_level, spell_power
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


def seal(number, name, faith, limit, **settings):
    """A seal that scales with Faith only. With the curve of 0.5, a scaling of 1 gives 150 spell power."""
    item = weapon(number, name, 25, limit, kind="Sacred Seal", **settings)
    item.category = "catalyst"
    item.stats["scaling_coefficients"] = {"faith": faith}
    if "attack_model" in item.stats:
        item.stats["attack_model"] |= {"curves": {"physical": "0", "magic": "0"}, "scales_with": {"physical": ["faith"], "magic": ["faith"]}}
    return item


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


class SpellPowerTests(unittest.TestCase):
    def test_matches_the_owners_game(self):
        """Finger Seal +14 with Faith 17 shows Incant Scaling 133 in the game."""
        table = growth(25, 2)
        table["scaling"] = table["scaling"] | {"faith": [1] * 14 + [2.12] + [2] * 11}
        curve = [0] * 99
        curve[16] = 0.188235
        source = SimpleNamespace(provenance={"weapon_tables": {"curves": {"0": curve}, "upgrades": {"normal": table}}})
        self.assertEqual(spell_power(seal(1, "Finger Seal", 0.83, 25), person(faith=17), source, 14), {"level": 14, "spell": 133})

    def test_unmet_requirement_and_missing_data(self):
        needs_faith = seal(1, "Seal", 1, 25)
        needs_faith.stats["requirements"]["faith"] = 99
        self.assertEqual(spell_power(needs_faith, person(), SOURCES["r"], 0)["spell"], 60)
        self.assertIsNone(spell_power(seal(1, "Seal", 1, 25, model=False), person(), SOURCES["r"], 0))
        self.assertIsNone(spell_power(seal(1, "Seal", 1, 25), person(), SOURCES["r"], 26))

    def test_seals_are_ranked_by_spell_power_at_the_same_share_of_the_limit(self):
        current, better, weaker = seal(1, "Now", 1, 10), seal(2, "Better", 1.5, 25), seal(3, "Weaker", 0.5, 25)
        weaker.stats["base_damage"]["physical"] = 300  # A harder hit with the seal itself must not matter.
        rows = ranked(current, better, weaker, level=4)
        self.assertEqual([row["name"] for row in rows], ["Better"])
        self.assertEqual((rows[0]["current_attack"], rows[0]["attack"]), ({"level": 4, "spell": 150}, {"level": 10, "spell": 175}))
        self.assertIn("More spell power.", rows[0]["benefits"])
        self.assertFalse(any("+0" in text for text in rows[0]["disadvantages"]))

    def test_a_boss_does_not_change_the_order(self):
        boss = SimpleNamespace(category="boss", source_revision="r", stats={"damage_negation": {"physical": 80}})
        options = seal(2, "Better", 1.5, 25), seal(3, "Best", 2, 25)
        rows = [ranked(seal(1, "Now", 1, 25), *options, boss=target) for target in (None, boss)]
        self.assertEqual([[(row["name"], row["score"]) for row in found] for found in rows][0], [(row["name"], row["score"]) for row in rows[1]])
        self.assertEqual(rows[1][0]["name"], "Best")

    def test_a_seal_without_upgrade_data_keeps_the_old_comparison(self):
        old, stronger = seal(1, "Old", 1, 25, model=False), seal(2, "Stronger", 2, 25, model=False)
        row = ranked(old, stronger, level=9)[0]
        self.assertIsNone(row["attack"])
        self.assertIn("Compared at +0. Your current item is saved at +9.", row["disadvantages"])


class SpellPowerPages(BossFixture, unittest.TestCase):
    def test_pages_show_spell_power_and_its_level(self):
        with self.app.app_context():
            db.session.get(CatalogSource, "test").provenance = SOURCES["r"].provenance
            giant = self.add_item("boss", "Clay Giant", 701, {"health": 9000, "damage_negation": dict.fromkeys(DAMAGE, 0)})
            mine, _ = (self.add_item("catalyst", item.name, item.id, item.stats, item_type="Sacred Seal", reinforcement="standard")
                       for item in (seal(702, "Mine", 1, 25), seal(703, "Better", 2, 25)))
            db.session.commit()
        self.form("/equipment/builds", name="Caster")
        self.form("/equipment/builds/1/slots/right_1", item_id=mine)
        self.form("/equipment/builds/1/slots/right_1", action="upgrade", upgrade_level=6)
        self.assertIn("Spell power at +6: 150", self.page("/equipment/builds/1"))
        advice = self.page("/equipment/builds/1/recommendations")
        self.assertIn("Spell power at +6: 150", advice)
        self.assertIn("Spell power at +6: 200", advice)
        self.assertNotIn("Your saved level is +6", self.page("/equipment/analysis?build=1"))
        fight = self.page(f"/equipment/builds/1/simulation?boss={giant}&run=1&trials=1")
        self.assertIn("a hit with the item itself", fight)
        self.assertIn("Physical 25", fight)


if __name__ == "__main__":
    unittest.main()
