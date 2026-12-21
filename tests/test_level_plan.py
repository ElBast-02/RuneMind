import unittest
from types import SimpleNamespace

from boss_fixture import BossFixture
from test_readiness import boss, item, person

from backend.extensions import db
from backend.models import Character
from backend.models.character import CHARACTER_ATTRIBUTES
from backend.models.equipment import Build, CatalogItem, EquipmentAssignment
from backend.services.level_plan import plan_levels

SOURCES = {"r": SimpleNamespace(provenance={"endurance_capacity": {str(level): level * 3 for level in range(1, 100)}})}


def character(**values):
    return person(**{"mind": 10} | values)


def plan(who, points, weapon=None, **options):
    return plan_levels(who, {"right_1": weapon} if weapon else {}, SOURCES, points, **options)


def moves(result):
    return [(step["attribute"], step["before"], step["after"]) for step in result["steps"]]


class LevelPlanRules(unittest.TestCase):
    def test_weapon_requirements_come_first(self):
        weapon = item(requirements={"strength": 23, "faith": 12})
        result = plan(character(vigor=10), 10, weapon)
        self.assertEqual(moves(result), [("Strength", 20, 23), ("Faith", 10, 12), ("Vigor", 10, 15)])
        short = plan(character(), 2, weapon)
        self.assertEqual(moves(short), [("Strength", 20, 22)])
        self.assertIn("do not reach every requirement", short["notes"][0])

    def test_vigor_goal_follows_the_level_or_the_chosen_boss(self):
        self.assertEqual(moves(plan(character(level=20, vigor=12), 10))[0], ("Vigor", 12, 20))
        self.assertEqual(moves(plan(character(level=20, vigor=12), 50, boss=boss(124)))[0], ("Vigor", 12, 55))

    def test_endurance_is_raised_only_when_it_can_fix_the_load(self):
        self.assertIn(("Endurance", 20, 24), moves(plan(character(), 10, item(weight=50))))
        far = plan(character(), 10, item(weight=150))
        self.assertNotIn("Endurance", [step["attribute"] for step in far["steps"]])
        self.assertIn("Lighter equipment", far["notes"][0])

    def test_scaling_uses_the_focus_then_the_strongest_attribute(self):
        weapon = item(scaling_coefficients={"strength": 0.3, "dexterity": 0.6, "arcane": 0})
        self.assertEqual(moves(plan(character(), 5, weapon)), [("Dexterity", 20, 25)])
        self.assertEqual(moves(plan(character(), 5, weapon, focus="Strength")), [("Strength", 20, 25)])
        capped = plan(character(dexterity=58), 5, weapon)
        self.assertEqual(moves(capped), [("Dexterity", 58, 60), ("Strength", 20, 23)])

    def test_points_always_add_up_and_never_pass_99(self):
        for points in (1, 10, 50):
            result = plan(character(vigor=95, strength=99), points)
            self.assertEqual(sum(step["after"] - step["before"] for step in result["steps"]), points)
            self.assertEqual(result["level"], 65 + points)
        maxed = character(level=713, **{name: 99 for name in CHARACTER_ATTRIBUTES})
        self.assertEqual((plan(maxed, 10)["steps"], plan(maxed, 10)["points"]), ([], 0))
        nearly = character(level=711, **{name: 99 for name in CHARACTER_ATTRIBUTES} | {"mind": 97})
        self.assertEqual(moves(plan(nearly, 10)), [("Mind", 97, 99)])


class RecommendationPage(BossFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        with self.app.app_context():
            db.session.get(CatalogItem, self.sword).stats = item(requirements={"strength": 14}).stats
            db.session.get(CatalogItem, self.boss).stats = boss().stats
            build = Build(character_id=self.character, position=1, name="Plan")
            db.session.add(build)
            db.session.flush()
            db.session.add(EquipmentAssignment(build_id=build.id, slot="right_1", item_id=self.sword, category="weapon"))
            self.url = f"/equipment/builds/{build.id}/recommendations"
            db.session.commit()

    def test_the_plan_is_shown_and_not_saved(self):
        page = self.page(self.url + "?levels=6")
        self.assertIn("Strength 10 &rarr; 14", page)
        self.assertIn("Test Sword needs 14 Strength.", page)
        self.assertIn("Next 6 levels", page)
        self.assertIn("to level 7.", page)
        with self.app.app_context():
            self.assertEqual(db.session.get(Character, self.character).strength, 10)

    def test_choices_are_checked(self):
        self.assertIn("Glass Knight", self.page(f"{self.url}?boss={self.boss}"))
        for query in ("levels=0", "levels=51", "levels=x", "boss=999999", f"boss={self.sword}", "boss=x"):
            self.assertEqual(self.client.get(f"{self.url}?{query}").status_code, 404, query)

    def test_only_the_owner_sees_it(self):
        self.login("Stranger")
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.app.test_client().get(self.url).status_code, 401)


if __name__ == "__main__":
    unittest.main()
