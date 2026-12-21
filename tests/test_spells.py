"""Spell slots on a build."""

import unittest
from types import SimpleNamespace

from boss_fixture import BossFixture

from backend.extensions import db
from backend.models import Character
from backend.models.character import CHARACTER_ATTRIBUTES
from backend.models.equipment import Build, CatalogItem, EquipmentAssignment
from backend.services.build_insight import playstyle
from backend.services.equipment_facts import equipment_load


class Spells(BossFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        with self.app.app_context():
            self.prayer = self.add_item("incantation", "Paper Prayer", 601, {"requirements": {"faith": 30}, "effect": "Glows"})
            self.comet = self.add_item("sorcery", "Paper Comet", 602, {"fp_cost": 5})
            build = Build(character_id=self.character, position=1, name="Caster")
            db.session.add(build)
            db.session.commit()
            self.build = build.id

    def equip(self, slot, item):
        return self.form(f"/equipment/builds/{self.build}/slots/{slot}", item_id=item).status_code

    def saved(self):
        with self.app.app_context():
            return {row.slot: row.item_id for row in EquipmentAssignment.query.filter_by(build_id=self.build)}

    def test_spell_slots_accept_only_spells(self):
        self.assertEqual([self.equip("spell_1", self.prayer), self.equip("spell_4", self.comet)], [303, 303])
        for slot, item in (("spell_2", self.sword), ("right_1", self.prayer), ("head", self.comet)):
            self.assertEqual(self.equip(slot, item), 400)
        self.assertEqual(self.equip("spell_5", self.prayer), 404)
        self.assertEqual(self.saved(), {"spell_1": self.prayer, "spell_4": self.comet})
        page = self.page(f"/equipment/catalog?build={self.build}&slot=spell_1")
        self.assertIn("Paper Comet", page)
        self.assertNotIn("Test Sword", page)

    def test_the_build_page_checks_requirements(self):
        self.equip("spell_1", self.prayer)
        self.equip("spell_2", self.comet)
        page = self.page(f"/equipment/builds/{self.build}")
        self.assertIn("Faith 10 / 30 required", page)
        self.assertIn("Requirement check unavailable", page)
        self.assertIn("<dt>Effect</dt><dd>Glows</dd>", page)
        self.assertIn("<dt>FP cost</dt><dd>5</dd>", page)

    def test_spells_do_not_change_the_load(self):
        with self.app.app_context():
            character, item = db.session.get(Character, self.character), db.session.get(CatalogItem, self.prayer)
            sources = {"test": SimpleNamespace(provenance={"endurance_capacity": {"10": 50}})}
            self.assertEqual(equipment_load(character, {"spell_1": item}, sources), equipment_load(character, {}, sources))

    def test_playstyle_names_the_spell_kind(self):
        character = SimpleNamespace(level=81, **dict.fromkeys(CHARACTER_ATTRIBUTES, 20))
        seal, prayer = (SimpleNamespace(name=name, category=category, item_type=kind, source_revision="test", stats={"weight": 1})
                        for name, category, kind in (("Seal", "catalyst", "Sacred Seal"), ("Prayer", "incantation", None)))
        tags = playstyle(character, {"left_1": seal, "spell_1": prayer}, {"test": SimpleNamespace(provenance={})}, [])["tags"]
        self.assertIn("Incantations", tags)


if __name__ == "__main__":
    unittest.main()
