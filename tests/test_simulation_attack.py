"""The combat simulator hits with the attack power of the saved upgrade level."""

import unittest
from types import SimpleNamespace

from boss_fixture import BossFixture
from test_attack_power import SOURCES, weapon

from backend.extensions import db
from backend.models.equipment import DAMAGE_TYPES, CatalogSource
from backend.services.combat import with_attack


class SimulationAttackTests(BossFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        with self.app.app_context():
            db.session.get(CatalogSource, "test").provenance = SOURCES["r"].provenance
            self.target = self.add_item("boss", "Clay Giant", 701, {"health": 9000, "damage_negation": dict.fromkeys(DAMAGE_TYPES, 0)})
            self.mine = self.add_weapon(702, "Mine", 100, 10)
            self.add_weapon(703, "Longer Path", 120, 25)
            self.plain = self.add_weapon(704, "Plain", 100, 10, model=False)
            db.session.commit()
        self.form("/equipment/builds", name="Fight")

    def add_weapon(self, number, name, base, limit, **settings):
        stats = weapon(number, name, base, limit, **settings).stats
        stats["base_damage"] = dict.fromkeys(DAMAGE_TYPES, 0) | {"physical": base}
        return self.add_item("weapon", name, number, stats, item_type="Katana", reinforcement="standard")

    def simulate(self, item, level, extra=""):
        self.form("/equipment/builds/1/slots/right_1", item_id=item)
        self.form("/equipment/builds/1/slots/right_1", action="upgrade", upgrade_level=level)
        return self.page(f"/equipment/builds/1/simulation?boss={self.target}&run=1&trials=1{extra}")

    def test_both_weapons_hit_with_their_upgraded_attack(self):
        page = self.simulate(self.mine, 4)
        self.assertIn("Attack at +4: 210", page)
        self.assertIn("Attack at +10: 252", page)
        self.assertIn("Physical 210", page)
        self.assertIn("Physical 252", page)
        self.assertIn("the upgrade level you saved (+4)", page)

    def test_manual_scaling_cannot_be_added_to_attack_power(self):
        page = self.simulate(self.mine, 4, "&scaling_bonus=1&alternative_scaling_bonus=1&coefficient_mode=1&dexterity_correction=1")
        self.assertIn("Physical 210", page)
        self.assertIn("Physical 252", page)
        self.assertNotIn('name="scaling_bonus"', page)

    def test_a_weapon_without_upgrade_data_keeps_its_base_damage(self):
        page = self.simulate(self.plain, 4)
        self.assertIn("base damage at +0", page)
        self.assertIn("Physical 100", page)
        self.assertIn('name="scaling_bonus"', page)

    def test_with_attack_leaves_the_saved_item_alone(self):
        item = SimpleNamespace(id=1, name="Mine", stats={"base_damage": {"physical": 100, "fire": 0}})
        self.assertIs(with_attack(item, None), item)
        self.assertEqual(with_attack(item, {"damage": {"physical": 210}}).stats["base_damage"], {"physical": 210, "fire": 0})
        self.assertEqual(item.stats["base_damage"]["physical"], 100)


if __name__ == "__main__":
    unittest.main()
