import unittest
from types import SimpleNamespace

from boss_fixture import BossFixture
from test_readiness import boss, person

from backend.extensions import db
from backend.models.equipment import DAMAGE_TYPES, Build, CatalogItem, EquipmentAssignment
from backend.services.build_advice import slot_advice, talisman_ideas
from backend.services.recommendations import rank_replacements

SOURCES = {"r": SimpleNamespace(provenance={"endurance_capacity": {"20": 60}})}


def make(number, name, category="weapon", item_type="Katana", **stats):
    base = {"weight": 5}
    if category in {"weapon", "shield", "catalyst"}:
        base |= {"base_damage": {"physical": 100}, "requirements": {"strength": 10}, "scaling_coefficients": {"dexterity": 0.5}}
    return SimpleNamespace(id=number, name=name, category=category, item_type=item_type, source_revision="r",
                           reinforcement=None, stats=base | stats)


def names(advice, slot="right_1"):
    return [option["name"] for entry in advice if entry["slot"] == slot for option in entry["options"]]


class SlotAdvice(unittest.TestCase):
    def setUp(self):
        self.current = make(1, "Old Blade")
        self.better = make(2, "Better Blade", base_damage={"physical": 150})
        self.worse = make(3, "Worse Blade", base_damage={"physical": 60})

    def advise(self, *items, assigned=None, who=None, **options):
        return slot_advice(who or person(), {"right_1": self.current} if assigned is None else assigned, SOURCES,
                           [self.current, *items], **options)

    def test_a_build_without_faults_still_gets_better_items_only(self):
        advice = self.advise(self.better, self.worse)
        self.assertEqual(names(advice), ["Better Blade"])
        option = advice[0]["options"][0]
        self.assertGreater(option["score"], option["current_score"])
        self.assertEqual(option["benefits"][0], "Higher base damage.")

    def test_items_that_do_not_fit_are_left_out(self):
        self.assertEqual(self.advise(
            make(4, "Too Demanding", base_damage={"physical": 200}, requirements={"strength": 80}),
            make(5, "Unknown Needs", base_damage={"physical": 200}, requirements=None),
            make(6, "Too Heavy", base_damage={"physical": 200}, weight=90),
            make(7, "Great Bow", item_type="Bow", base_damage={"physical": 200}),
            make(8, "Bright Torch", item_type="Torch", base_damage={"physical": 200})), [])

    def test_an_unusable_item_is_always_worth_replacing(self):
        self.current.stats["requirements"] = {"strength": 50}
        self.assertEqual(names(self.advise(self.worse)), ["Worse Blade"])

    def test_the_boss_changes_the_weapon_advice(self):
        fire = make(9, "Fire Blade", base_damage={"fire": 120})
        magic = make(10, "Magic Blade", base_damage={"magic": 120})
        weak_to_fire = boss(damage_negation={"physical": 0, "fire": -40, "magic": 80})
        weak_to_magic = boss(damage_negation={"physical": 0, "fire": 80, "magic": -40})
        weak_to_fire.source_revision = weak_to_magic.source_revision = "r"
        self.assertEqual(names(self.advise(fire, magic, boss=weak_to_fire)), ["Fire Blade"])
        self.assertEqual(names(self.advise(fire, magic, boss=weak_to_magic)), ["Magic Blade"])

    def armor(self, number, name, weight, defense, category="chest"):
        return make(number, name, category, None, weight=weight, defenses=dict.fromkeys(DAMAGE_TYPES, defense))

    def test_heavy_builds_get_the_best_defense_among_lighter_armor(self):
        heavy = self.armor(20, "Iron Coat", 45, 12)
        items = [heavy, self.armor(21, "Cloth Coat", 4, 5), self.armor(22, "Chain Coat", 30, 9), self.armor(23, "Steel Coat", 44, 11)]
        self.assertEqual(names(self.advise(*items, assigned={"chest": heavy}), "chest"), ["Chain Coat", "Cloth Coat"])

    def test_other_builds_get_more_defense_at_the_same_load_class(self):
        coat = self.armor(20, "Coat", 20, 8)
        items = [coat, self.armor(21, "Plate", 25, 10), self.armor(22, "Plate (altered)", 24, 9), self.armor(23, "Rags", 1, 2),
                 self.armor(24, "Anvil", 50, 20)]
        option = self.advise(*items, assigned={"chest": coat})[-1]["options"]
        self.assertEqual([(row["name"], row["score"], row["current_score"]) for row in option], [("Plate", 10, 8)])

    def test_an_unknown_load_never_leads_to_heavier_armor(self):
        coat = self.armor(20, "Coat", 20, 8)
        strange = make(40, "Strange Ring", "talisman", None, load_neutral=False)
        items = [coat, self.armor(21, "Plate", 25, 10), self.armor(22, "Mail", 20, 9)]
        options = self.advise(*items, assigned={"chest": coat, "talisman_1": strange})[-1]["options"]
        self.assertEqual([row["name"] for row in options], ["Mail"])
        self.assertNotIn("load class", options[0]["benefits"][0])

    def test_empty_slots_get_usable_items_without_a_heavy_load(self):
        hat, helm = self.armor(30, "Hat", 2, 3, "head"), self.armor(31, "Helm", 9, 9, "head")
        # 42 is the limit for a medium load of 60. Four empty slots share it, so each gets 10.5.
        anvil = self.armor(33, "Anvil Helm", 11, 12, "head")
        advice = self.advise(self.better, hat, helm, anvil, assigned={})
        self.assertEqual(names(advice)[0], "Better Blade")
        self.assertEqual(names(advice, "head"), ["Helm", "Hat"])
        # A shield already fills a hand, so the empty right hand is the player's choice.
        self.assertEqual(names(self.advise(self.better, assigned={"left_1": make(32, "Shield", "shield")})), [])

    def test_the_older_ranking_keeps_its_meaning(self):
        ranked = rank_replacements(person(), {"right_1": self.current}, SOURCES, [self.better, self.worse], "right_1")
        self.assertEqual([row["name"] for row in ranked], ["Better Blade", "Worse Blade"])


class TalismanIdeas(unittest.TestCase):
    def test_ideas_match_a_need_of_the_build(self):
        talismans = [make(number, name, "talisman", None, effect=effect) for number, name, effect in (
            (50, "Load Charm", "Raises maximum equipment load"), (51, "Life Charm", "Raises maximum HP"),
            (52, "Quick Charm", "Boosts dexterity, raises attack power"), (53, "Fire Charm", "Raises fire attack, but lowers damage negation"),
            (54, "Odd Charm", "Attracts enemies"), (55, "Dancer Charm", "Raises attack power with lower equipment load"),
            (56, "Spell Charm", "Spells consume less FP, but maximum HP is reduced"))]
        weapon = make(1, "Fire Blade", base_damage={"physical": 50, "fire": 50}, weight=50)
        ideas = talisman_ideas(person(vigor=20), {"right_1": weapon}, SOURCES, talismans)
        self.assertEqual([idea["item"].name for idea in ideas], ["Load Charm", "Life Charm", "Fire Charm", "Quick Charm"])
        self.assertEqual(ideas[1]["reason"], "Your Vigor is 20, so more health helps.")
        ready = talisman_ideas(person(vigor=50), {"right_1": make(1, "Blade"), "talisman_1": talismans[2]}, SOURCES, talismans)
        self.assertEqual(ready, [])


class AdvicePage(BossFixture, unittest.TestCase):
    def test_a_normal_player_sees_advice_for_their_own_build(self):
        with self.app.app_context():
            db.session.get(CatalogItem, self.sword).stats = make(1, "x").stats
            self.add_item("weapon", "Sharper Sword", 701, make(1, "x", base_damage={"physical": 180}).stats)
            self.add_item("talisman", "Life Ring", 702, {"weight": 0.5, "effect": "Raises maximum HP", "load_neutral": True})
            build = Build(character_id=self.character, position=1, name="Plan")
            db.session.add(build)
            db.session.flush()
            db.session.add(EquipmentAssignment(build_id=build.id, slot="right_1", item_id=self.sword, category="weapon"))
            build_id = build.id
            db.session.commit()
        page = self.page(f"/equipment/builds/{build_id}/recommendations")
        self.assertIn("Right hand 1 &middot; Test Sword", page)
        self.assertIn("Sharper Sword", page)
        self.assertIn("Life Ring", page)
        self.assertIn("Why it helps", page)
        self.assertEqual(self.client.get(f"/equipment/analysis?build={build_id}").status_code, 200)
        with self.app.app_context():
            self.assertEqual(db.session.get(EquipmentAssignment, (build_id, "right_1")).item_id, self.sword)
        self.login("Stranger")
        for path in (f"/equipment/builds/{build_id}/recommendations", f"/equipment/analysis?build={build_id}"):
            self.assertEqual(self.client.get(path).status_code, 404)


if __name__ == "__main__":
    unittest.main()
