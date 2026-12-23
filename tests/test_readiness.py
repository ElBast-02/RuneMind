import re
import unittest
from types import SimpleNamespace

from boss_fixture import BossFixture

from backend.extensions import db
from backend.models.boss import BossAssessment
from backend.models.equipment import Build, CatalogItem, EquipmentAssignment
from backend.services.readiness import REASONABLE, UNDER, WELL, assess_readiness, rate, stage_for

SOURCES = {"r": SimpleNamespace(provenance={"endurance_capacity": {"20": 60}})}


def item(category="weapon", **stats):
    base = {"weight": 5, "base_damage": {"physical": 100}, "requirements": {"strength": 12}, "upgrade_max": 25}
    return SimpleNamespace(name="Test Blade", category=category, source_revision="r", reinforcement="standard", stats=base | stats)


def boss(defense=113, **stats):
    base = {"flat_defense": {"physical": defense}, "damage_negation": {"physical": 0, "fire": 40},
            "status_response": {"blood_loss": "susceptible", "poison": "immune"}}
    return SimpleNamespace(name="Glass Knight", stats=base | stats)


def person(**values):
    return SimpleNamespace(**{"level": 65, "vigor": 35, "endurance": 20, "strength": 20, "dexterity": 20,
                              "intelligence": 10, "faith": 10, "arcane": 10} | values)


def assess(character=None, weapon=None, level=10, target=None):
    assigned = {"right_1": weapon} if weapon else {}
    return assess_readiness(character or person(), assigned, {"right_1": level}, target or boss(), SOURCES)


def points(result):
    return {row["name"]: row["points"] for row in result["parts"]}


class ReadinessRules(unittest.TestCase):
    def test_all_three_ratings(self):
        ready = assess(weapon=item())
        self.assertEqual((ready["score"], ready["rating"]), (100, WELL))
        self.assertEqual(sum(row["maximum"] for row in ready["parts"]), 100)
        self.assertEqual(assess(person(level=55, vigor=30), item(), 8)["rating"], REASONABLE)
        self.assertEqual(assess(person(level=15, vigor=10), item(), 0)["rating"], UNDER)

    def test_rating_limits(self):
        def rated(score):
            return rate([{"name": "Level", "points": score, "maximum": 100, "reason": ""}])[1]
        self.assertEqual([rated(54), rated(55), rated(84), rated(85)], [UNDER, REASONABLE, REASONABLE, WELL])

    def test_a_value_earns_nothing_at_60_percent_and_everything_at_100(self):
        vigor = [points(assess(person(vigor=value), item()))["Vigor"] for value in (10, 21, 28, 35, 60)]
        self.assertEqual(vigor, [0, 0, 10, 20, 20])

    def test_one_build_is_rated_differently_for_early_and_final_bosses(self):
        character, weapon = person(level=119, vigor=44), item(upgrade_max=10)
        self.assertEqual([assess(character, weapon, 9, boss(defense, damage_negation={"physical": 35}))["rating"] for defense in (103, 124)],
                         [WELL, REASONABLE])

    def test_the_boss_stage_sets_what_is_expected(self):
        self.assertEqual([stage_for(boss(value))["level"] for value in (103, 106, 107, 113, 115, 118, 119, 124)],
                         [30, 30, 50, 65, 90, 110, 125, 125])
        self.assertLess(assess(weapon=item(), target=boss(124))["score"], assess(weapon=item(), target=boss(103))["score"])

    def test_ten_step_weapons_use_their_own_scale(self):
        self.assertEqual(points(assess(weapon=item(upgrade_max=10), level=4))["Weapon upgrade"], 20)
        self.assertEqual(points(assess(weapon=item(upgrade_max=25), level=4))["Weapon upgrade"], 0)
        self.assertEqual(points(assess(weapon=item(upgrade_max=25), level=8))["Weapon upgrade"], 10)

    def test_unmet_requirements_and_overload_prevent_the_top_rating(self):
        weak = assess(weapon=item(requirements={"strength": 40}))
        self.assertEqual((points(weak)["Weapon requirements"], weak["rating"]), (0, REASONABLE))
        heavy = assess(weapon=item(weight=90))
        self.assertGreaterEqual(heavy["score"], 80)
        self.assertEqual((points(heavy)["Equipment load"], heavy["rating"]), (0, REASONABLE))

    def test_matchup_uses_negation_and_status(self):
        fire = item(base_damage={"fire": 100})
        self.assertEqual(points(assess(weapon=fire))["Damage matchup"], 9)
        self.assertEqual(points(assess(weapon=item(base_damage={"fire": 100}, status_buildup={"blood_loss": 40})))["Damage matchup"], 10)
        reason = assess(weapon=item(status_buildup={"poison": 40}))["parts"][4]["reason"]
        self.assertIn("immune to poison", reason)

    def test_the_best_held_weapon_counts(self):
        assigned = {"right_1": item(base_damage={"fire": 100}), "left_1": item()}
        result = assess_readiness(person(), assigned, {"right_1": 0, "left_1": 10}, boss(), SOURCES)
        self.assertEqual(points(result)["Weapon upgrade"], 20)

    def test_missing_data_is_not_scored_as_zero(self):
        result = assess(person(level=None), item())
        self.assertIsNone(points(result)["Level"])
        self.assertEqual((result["score"], result["rating"]), (100, WELL))
        self.assertIsNone(points(assess(weapon=item(), level=None))["Weapon upgrade"])
        unknown = assess(weapon=item(), target=SimpleNamespace(name="Unknown", stats={}))
        self.assertEqual((unknown["score"], unknown["rating"]), (None, None))

    def test_a_build_without_a_weapon_is_underprepared(self):
        self.assertEqual(assess()["rating"], UNDER)


class ReadinessPages(BossFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        with self.app.app_context():
            db.session.get(CatalogItem, self.boss).stats = boss().stats
            db.session.get(CatalogItem, self.sword).stats = item().stats
            self.build, self.foreign = (self.add_build(owner) for owner in (self.character, self.other_character))
            db.session.commit()

    def add_build(self, character_id):
        build = Build(character_id=character_id, position=1, name="First build")
        db.session.add(build)
        db.session.flush()
        db.session.add(EquipmentAssignment(build_id=build.id, slot="right_1", item_id=self.sword, category="weapon", upgrade_level=3))
        return build.id

    def rate(self, build_id, boss_id=None):
        return self.form(f"/bosses/{boss_id or self.boss}/readiness", build_id=build_id)

    def test_a_rating_is_saved_and_history_keeps_its_values(self):
        self.assertEqual(self.rate(self.build).status_code, 303)
        page = self.page(f"/bosses/{self.boss}")
        self.assertIn("Underprepared", page)
        self.assertIn("Test Sword is +3. RuneMind expects about +10", page)
        self.form(f"/equipment/builds/{self.build}", action="rename", name="Renamed")
        self.rate(self.build)
        page = self.page(f"/bosses/{self.boss}")
        self.assertIn("Past ratings", page)
        self.assertIn("&middot; First build", page.replace("·", "&middot;"))
        with self.app.app_context():
            rows = BossAssessment.query.order_by(BossAssessment.id).all()
            self.assertEqual([row.build_name for row in rows], ["First build", "Renamed"])
            self.assertEqual([len(row.parts) for row in rows], [6, 6])
            self.assertEqual({row.method for row in rows}, {"readiness-2"})
            rows[0].method = "readiness-1"
            db.session.commit()
        page = self.page(f"/bosses/{self.boss}")
        self.assertIn("Method readiness-1", page)
        self.assertIn("Method readiness-2", page)

    def home_ratings(self):
        return self.page("/dashboard").split("data-rating-preview", 1)[1].split("<template", 1)[0]

    def test_home_shows_the_five_latest_ratings_of_the_active_character(self):
        self.assertIn("No readiness ratings yet", self.home_ratings())
        for number in range(1, 7):
            self.form(f"/equipment/builds/{self.build}", action="rename", name=f"Build {number}")
            self.rate(self.build)
        shown = self.home_ratings()
        self.assertEqual(re.findall(r"Build \d", shown), ["Build 6", "Build 5", "Build 4", "Build 3", "Build 2"])
        self.assertIn(f'href="/bosses/{self.boss}#readiness">Glass Knight</a>', shown)
        self.assertIn("/ 100</strong>", shown)
        self.assertIn("Underprepared", shown)
        self.activate(self.second)
        self.assertIn("No readiness ratings yet", self.home_ratings())
        self.assertIn(f'<template id="rating-preview-{self.character}">', self.page("/dashboard"))

    def test_home_hides_other_players_ratings_and_hidden_bosses(self):
        self.rate(self.build)
        self.login("Stranger")
        self.assertNotIn("First build &middot;", self.page("/dashboard").replace("·", "&middot;"))
        self.login("Tarnished")
        self.assertIn("Glass Knight", self.page("/dashboard"))
        self.app.config["CATALOG_TEST_FIXTURES"] = False
        self.assertNotIn("Glass Knight", self.page("/dashboard"))

    def test_too_little_data_saves_nothing(self):
        self.rate(self.build, self.other_boss)
        self.assertIn("not enough data", self.page(f"/bosses/{self.other_boss}"))
        with self.app.app_context():
            self.assertEqual(BossAssessment.query.count(), 0)

    def test_only_the_active_characters_build_can_be_rated(self):
        for build_id in (self.foreign, 999, "x"):
            self.assertEqual(self.rate(build_id).status_code, 303)
        self.activate(self.second)
        self.rate(self.build)
        with self.app.app_context():
            self.assertEqual(BossAssessment.query.count(), 0)
        self.assertEqual(self.client.post(f"/bosses/{self.boss}/readiness", data={}, headers={}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
