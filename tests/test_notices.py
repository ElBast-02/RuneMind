import unittest
from types import SimpleNamespace

from boss_fixture import BossFixture

from backend.extensions import db
from backend.models.character import STARTING_CLASSES
from backend.models.equipment import Build, CatalogItem, EquipmentAssignment
from backend.routes.pages import open_notices
from backend.services.notices import build_problems, character_problems

SAMURAI = {"starting_class": "Samurai", **STARTING_CLASSES["Samurai"]}
SOURCES = {"test": SimpleNamespace(provenance={"endurance_capacity": {"13": 50}})}


def person(**values):
    return SimpleNamespace(**(SAMURAI | {"name": "Paper"} | values))


def sword(**stats):
    return SimpleNamespace(name="Sword", category="weapon", source_revision="test",
                           stats={"requirements": {"strength": 10}, "weight": 5, "upgrade_max": 25} | stats)


class Rules(unittest.TestCase):
    def test_character(self):
        self.assertEqual(character_problems(person()), [])
        self.assertIn("no saved class and level", character_problems(person(level=None))[0])
        self.assertIn("Level 10 requires", character_problems(person(level=10))[0])

    def test_build(self):
        def check(item, level=0):
            assigned = {"right_1": item} if item else {}
            return build_problems(person(), SimpleNamespace(name="Build"), assigned, {"right_1": level}, SOURCES)

        self.assertEqual(check(sword()), [])
        self.assertEqual(check(None), ["Build: no weapon is equipped."])
        self.assertEqual(check(sword(requirements={"strength": 40})), ["Build: Sword needs 40 Strength (you have 12)."])
        self.assertEqual(check(sword(), None), ["Build: the upgrade level of Sword is not saved."])
        self.assertEqual(check(sword(weight=40)), ["Build: the equipment load is heavy."])
        self.assertEqual(check(sword(weight=60)), ["Build: the equipment is overloaded."])


class Pages(BossFixture, unittest.TestCase):
    def notices(self):
        with self.client:
            self.client.get("/characters")
            return open_notices()

    def test_a_notice_goes_away_when_fixed_and_stays_private(self):
        self.assertEqual([row["text"] for row in self.notices()],
                         ["Tarnished has no saved class and level.", "Tarnished has no build yet."])
        with self.app.app_context():
            db.session.get(CatalogItem, self.sword).stats = {"requirements": {"strength": 40}}
            for character in (self.character, self.other_character):
                build = Build(character_id=character, position=1, name=f"Build {character}")
                db.session.add(build)
                db.session.flush()
                db.session.add(EquipmentAssignment(build_id=build.id, slot="right_1", item_id=self.sword, category="weapon"))
                if character == self.character:
                    mine = build.id
            db.session.commit()
        rows = self.notices()
        self.assertEqual([row["text"] for row in rows][1:], [f"Build {self.character}: Test Sword needs 40 Strength (you have 10)."])
        self.assertEqual(rows[1]["url"], f"/equipment/builds/{mine}")
        self.form(rows[1]["url"] + "/slots/right_1", action="remove")
        self.assertEqual(self.notices()[1]["text"], f"Build {self.character}: no weapon is equipped.")

    def test_without_an_active_character(self):
        with self.app.app_context():
            db.session.execute(db.text("DELETE FROM active_characters"))
            db.session.commit()
        self.assertEqual([row["action"] for row in self.notices()], ["Open Characters"])


if __name__ == "__main__":
    unittest.main()
