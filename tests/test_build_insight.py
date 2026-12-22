"""Strong and weak matchups, playstyle and grades of a build."""

import unittest
from types import SimpleNamespace

from backend.models.character import CHARACTER_ATTRIBUTES
from backend.models.equipment import STAT_KEYS
from backend.services.build_insight import graded, grades, playstyle, strong_and_weak

SOURCES = {"test": SimpleNamespace(provenance={"endurance_capacity": {"20": 50}})}


def person(**values):
    base = dict.fromkeys(CHARACTER_ATTRIBUTES, 20)
    return SimpleNamespace(**(base | {"level": 81, "starting_class": "Samurai"} | values))


def item(name="Paper Sword", category="weapon", kind="Katana", revision="test", **stats):
    if category == "weapon":
        stats = {"base_damage": {"physical": 100}, "requirements": dict.fromkeys(STAT_KEYS, 10), "weight": 5} | stats
    return SimpleNamespace(id=name, name=name, category=category, item_type=kind, source_revision=revision, stats=stats)


def boss(name, status=None, **negation):
    return SimpleNamespace(name=name, source_revision="test", stats={
        "damage_negation": {"physical": 0, "fire": 0} | negation, "status_response": status or {}})


class StrongAndWeak(unittest.TestCase):
    def compare(self, weapon, *bosses, character=None, **more):
        return strong_and_weak(character or person(), {"right_1": weapon} | more, SOURCES, bosses)

    def test_limits_decide_the_lists(self):
        result = self.compare(item(), boss("Open", physical=0), boss("Middle", physical=20), boss("Hard", physical=30))
        self.assertEqual((result["strong"]["names"], result["weak"]["names"]), (["Open"], ["Hard"]))
        self.assertEqual(result["strong"]["summary"], "Good matchup with 1 of 3 bosses: Open.")
        self.assertEqual(result["weak"]["facts"], ["1 of 3 bosses resists at least 30% of physical damage."])

    def test_a_working_status_helps_and_immunity_is_named(self):
        bleed = item(status_buildup={"blood_loss": 45})
        result = self.compare(bleed, boss("Bleeds", {"blood_loss": "susceptible"}, physical=10),
                              boss("Statue", {"blood_loss": "immune"}, physical=10))
        self.assertEqual(result["strong"]["names"], ["Bleeds"])
        self.assertEqual(result["strong"]["facts"], ["1 of 2 bosses is open to blood loss."])
        self.assertEqual(result["weak"], {"count": 0, "total": 2, "names": [], "summary": "None of the 2 bosses is a poor matchup.",
                                          "facts": ["1 of 2 bosses is immune to blood loss."]})

    def test_the_best_usable_weapon_counts_for_each_boss(self):
        fire = item("Torch Sword", base_damage={"fire": 100})
        burns = boss("Burns", physical=80, fire=-20)
        self.assertEqual(self.compare(item(), burns, left_1=fire)["strong"]["names"], ["Burns"])
        fire.stats["requirements"] = {"faith": 60}
        self.assertEqual(self.compare(item(), burns, left_1=fire)["weak"]["names"], ["Burns"])

    def test_phases_share_one_example(self):
        result = self.compare(item(), *(boss(f"Queen, First (Phase {number})") for number in (1, 2)))
        self.assertEqual((result["strong"]["count"], result["strong"]["names"]), (2, ["Queen, First"]))

    def test_missing_data_gives_a_reason_and_no_list(self):
        cases = (
            (strong_and_weak(person(), {}, SOURCES, [boss("Any")]), "Add a weapon"),
            (self.compare(item(requirements={"strength": 50}), boss("Any")), "Meet the attribute requirements"),
            (self.compare(item(requirements=None), boss("Any")), "not recorded"),
            (self.compare(item(base_damage={"holy": 50}), boss("No holy value")), "No boss resistances"),
            (self.compare(item(revision="hidden"), boss("Any")), "Add a weapon"),
        )
        for result, reason in cases:
            with self.subTest(reason=reason):
                self.assertIn(reason, result["missing"])
                self.assertNotIn("strong", result)


class Playstyle(unittest.TestCase):
    def describe(self, *held, **values):
        slots = dict(zip(("right_1", "left_1", "left_2"), held))
        bosses = [boss("One", {"blood_loss": "susceptible"}), boss("Two", {"blood_loss": "immune"})]
        return playstyle(person(**values), slots, SOURCES, bosses)

    def test_melee_build_with_a_status_and_two_close_attributes(self):
        result = self.describe(item(status_buildup={"blood_loss": 45}, base_damage={"physical": 50, "fire": 50}),
                               dexterity=50, arcane=40, vigor=50)
        self.assertEqual(result["tags"], ["Dexterity", "Arcane", "Katana", "Bleed", "Fire"])
        self.assertEqual(result["text"], "A Dexterity and Arcane build that fights up close with Paper Sword, a katana. "
                         "It builds up blood loss, which works on 1 of 2 bosses. The equipment load is light. "
                         "50 Vigor is at least the 40 that RuneMind expects around level 81.")

    def test_ranged_and_spell_builds(self):
        self.assertIn("fights from range with Paper Bow, a bow", self.describe(item("Paper Bow", kind="Bow"))["text"])
        staff = item("Paper Staff", "catalyst", "Glintstone Staff", weight=3)
        result = self.describe(staff, item("Paper Shield", "shield", "Small Shield", weight=2), intelligence=60)
        self.assertEqual(result["tags"], ["Intelligence", "Glintstone Staff", "Shield"])
        self.assertTrue(result["text"].startswith("An Intelligence build that casts spells with Paper Staff"))
        self.assertIn("Spells", self.describe(item(), staff)["tags"])

    def test_an_empty_build_has_no_tags(self):
        self.assertEqual(self.describe(), {"tags": [], "text": "Add a weapon or spell tool to describe this build."})


class Grades(unittest.TestCase):
    def grade(self, assigned, levels=None, bosses=(boss("Any", physical=10),), **values):
        result = grades(person(**values), assigned, levels or {}, SOURCES, bosses)
        return result["overall"], {row["name"]: row for row in result["rows"]}

    def test_letters_change_at_the_limits(self):
        letters = [graded("Any", score, "")["letter"] for score in (100, 95, 94, 85, 84, 70, 69, 55, 54, 40, 39, 0, None)]
        self.assertEqual(letters, ["A+", "A+", "A", "A", "B", "B", "C", "C", "D", "D", "E", "E", None])

    def test_a_complete_build(self):
        sword = item(upgrade_max=25, scaling_coefficients={"strength": 0.2, "dexterity": 0.6})
        armor = {slot: item(slot, slot, None, weight=1) for slot in ("head", "chest", "arms", "legs")}
        # Level 81 expects +15 and 40 Vigor.
        overall, rows = self.grade({"right_1": sword} | armor, {"right_1": 15}, vigor=30, dexterity=40)
        self.assertEqual({name: row["score"] for name, row in rows.items()},
                         {"Damage": 100, "Survivability": 85, "Versatility": 25, "Boss Performance": 90})
        self.assertEqual((overall["score"], overall["letter"]), (75, "B"))
        self.assertIn("RuneMind expects about +15 around level 81", rows["Damage"]["reason"])

    def test_investing_in_another_attribute_lowers_damage(self):
        sword = item(upgrade_max=10, scaling_coefficients={"dexterity": 0.6})
        _, rows = self.grade({"right_1": sword}, {"right_1": 3}, dexterity=20, faith=40)
        self.assertEqual(rows["Damage"]["score"], 50)  # Half of the upgrade (+6 expected) and half of the attribute

    def test_missing_data_is_named_and_not_zero(self):
        overall, rows = self.grade({"right_1": item(upgrade_max=25, scaling_coefficients={"dexterity": 1})})
        self.assertEqual((rows["Damage"]["score"], rows["Damage"]["reason"]), (None, "Save the upgrade level of Paper Sword."))
        self.assertEqual(overall["reason"], "The average of 3 grades.")
        overall, rows = self.grade({"head": item("Hat", "head", None, weight=1)})
        self.assertIsNone(overall["letter"])
        self.assertIsNone(rows["Boss Performance"]["score"])

    def test_an_unusable_weapon_has_no_damage(self):
        _, rows = self.grade({"right_1": item(requirements={"strength": 50})}, {"right_1": 25})
        self.assertEqual((rows["Damage"]["letter"], rows["Versatility"]["score"]), ("E", 0))
        self.assertIn("It needs 50 Strength", rows["Damage"]["reason"])

    def test_versatility_counts_ways_and_stops_at_100(self):
        mixed = item(base_damage={"physical": 50, "fire": 50, "magic": 50}, status_buildup={"poison": 40, "blood_loss": 40})
        self.assertEqual(self.grade({"right_1": mixed})[1]["Versatility"]["score"], 100)

    def test_an_empty_build_is_not_graded(self):
        overall, rows = self.grade({})
        self.assertEqual((overall["letter"], rows), (None, {}))


if __name__ == "__main__":
    unittest.main()
