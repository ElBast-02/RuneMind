"""Synthetic tests for deterministic pure ranking and its independent labels."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from backend.import_equipment import validate_stats
from backend.services.equipment import analyzed_build, boss_comparison
from backend.services.recommendations import comparable_scaling, missing_evidence, preferred_scaling_improves, rank_replacements, score_candidate
from research.recommendation_evaluation import context, evaluate
from research.shortlist_evaluation import evaluate as evaluate_shortlist

FIXTURE = Path(__file__).parent / "fixtures/recommendation-evaluation.json"


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(FIXTURE.read_bytes())

    def test_evaluation_uses_valid_sparse_catalog_statistics(self):
        for row in self.fixture["items"]:
            with self.subTest(item=row["name"]):
                self.assertTrue(validate_stats(row["stats"], row["category"]))

    def test_expected_scenarios_and_consistency(self):
        result = evaluate(repeats=1)
        self.assertEqual(result["ranked"]["constraint_violation_rate"], 0)
        self.assertEqual(result["ranked"]["ranking_consistency"], 1)
        self.assertEqual(result["ranked"]["no_valid_abstention"], 1)
        for row in result["details"]:
            with self.subTest(scenario=row["scenario"]):
                if row["expected_relevant"]:
                    self.assertIn(row["ranked"][0], row["expected_relevant"])
                self.assertLessEqual(len(row["ranked"]), 3)

    def test_score_fixed_denominator_and_missing_is_not_bonus(self):
        character = SimpleNamespace(strength=10, dexterity=10, intelligence=10, faith=10, arcane=10)
        candidate = SimpleNamespace(category="weapon", stats={
            "base_damage": {"physical": 150}, "scaling_coefficients": {"strength": 1},
            "status_buildup": {"blood_loss": 0},
        })
        score, parts = score_candidate(character, candidate, {"ratio": 20})
        self.assertEqual(parts, {"load": 20, "scaling": 2.5, "damage": 15, "status": 0, "defense": 0})
        self.assertEqual(score, 37.5)
        candidate.stats.pop("scaling_coefficients")
        self.assertEqual(score_candidate(character, candidate, {"ratio": 20})[0], 35)
        self.assertEqual(score_candidate(character, candidate, {})[0], 15)

    def test_tie_break_and_no_mutation(self):
        scenario = self.fixture["scenarios"][0]
        character, assigned, sources, alternatives, _ = context(self.fixture, scenario)
        base = alternatives[0]
        a = SimpleNamespace(**vars(base) | {"id": 101, "name": "Same name"})
        b = SimpleNamespace(**vars(base) | {"id": 102, "name": "Same name"})
        original = assigned.copy()
        options = rank_replacements(character, assigned, sources, [b, a], scenario["slot"])
        self.assertEqual([row["id"] for row in options], [101, 102])
        self.assertEqual(assigned, original)
        self.assertEqual(options[0]["requirements"], base.stats["requirements"])

    def test_empty_armor_only_and_incompatible_boss(self):
        scenario = next(row for row in self.fixture["scenarios"] if row["name"] == "boss-immunity")
        character, assigned, sources, alternatives, boss = context(self.fixture, scenario)
        for items in ({}, {"chest": SimpleNamespace(category="chest", stats={}, source_revision="evaluation")}):
            result = boss_comparison(character, items, boss, sources)
            self.assertTrue(any("Equip a weapon" in reason for reason in result["missing"]))
            self.assertEqual(result["tips"], [])
        boss.source_revision = "other"
        self.assertEqual(rank_replacements(character, assigned, sources, alternatives, "right_1", boss=boss), [])
        self.assertEqual(analyzed_build(character, {}, sources)["tips"], [])

    def test_upgrade_limit_and_unknown_load_are_explained(self):
        scenario = self.fixture["scenarios"][0]
        character, assigned, sources, alternatives, _ = context(self.fixture, scenario)
        result = analyzed_build(character, assigned, sources, alternatives, levels={"right_1": 26}, focus="strength")
        self.assertTrue(any("+26 is higher than this item can be upgraded" in limit for limit in result["limitations"]))
        self.assertTrue(result["tips"][0]["recommendations"])
        self.assertTrue(any("Your current item is saved at +26" in item for item in result["tips"][0]["recommendations"][0]["disadvantages"]))

    def test_known_scaling_mismatch_creates_ranked_tip(self):
        scenario = self.fixture["scenarios"][0]
        character, assigned, sources, alternatives, _ = context(self.fixture, scenario)
        current = assigned["right_1"]
        current.stats = current.stats | {"requirements": {"strength": 0},
                                         "scaling": {"strength": "-", "dexterity": "S"}}
        result = analyzed_build(character, assigned, sources, alternatives, focus="strength")
        self.assertTrue(any("scales better with another attribute" in reason for reason in result["limitations"]))
        self.assertIn(result["tips"][0]["recommendations"][0]["id"], scenario["relevant"])

    def test_load_band_improvement_precedes_score_and_worsening_warns(self):
        character, assigned, sources, alternatives, _ = context(self.fixture, self.fixture["scenarios"][0])
        current = assigned["right_1"]
        current.stats = current.stats | {"weight": 40}
        base = alternatives[0]
        heavy = SimpleNamespace(**vars(base) | {"id": 101, "name": "High scoring heavy",
            "stats": base.stats | {"weight": 36, "base_damage": {"physical": 1000}}})
        medium = SimpleNamespace(**vars(base) | {"id": 102, "name": "Lower scoring medium",
            "stats": base.stats | {"weight": 30, "base_damage": {"physical": 1}}})
        ranked = rank_replacements(character, assigned, sources, [heavy, medium], "right_1", load_problem=True)
        self.assertEqual([r["id"] for r in ranked], [102, 101])
        self.assertGreater(ranked[1]["score"], ranked[0]["score"])
        self.assertTrue(any("Improves your load" in b for b in ranked[0]["benefits"]))
        current.stats = current.stats | {"weight": 30}
        ranked = rank_replacements(character, assigned, sources, [heavy], "right_1")
        self.assertTrue(any("Changes your load" in d for d in ranked[0]["disadvantages"]))

    def test_incomplete_data_is_named_in_plain_words(self):
        """The score must still say what it is based on when an item has gaps."""
        shield = SimpleNamespace(category="shield", stats={"base_damage": {"physical": 10}})
        notes = missing_evidence(shield, None, {"reason": "The weight of an equipped item is not recorded, so the load is left out."})
        self.assertEqual(notes, [
            "The weight of an equipped item is not recorded, so the load is left out.",
            "Damage counts only the recorded damage types.",
            "Status buildup counts only the recorded effects.",
            "Scaling counts only the recorded attributes.",
            "Requirements were checked for the recorded attributes only.",
            "Defense counts only the recorded damage types.",
        ])

    def test_scaling_improvements_need_comparable_evidence(self):
        character, assigned, sources, alternatives, _ = context(self.fixture, self.fixture["scenarios"][0])
        current = assigned["right_1"]
        current.stats = current.stats | {"scaling": {"strength": "D"}}
        base = alternatives[0]
        unknown = SimpleNamespace(**vars(base) | {"id": 101, "stats": base.stats | {"scaling": {"dexterity": "S"}}})
        unsupported = SimpleNamespace(**vars(base) | {"id": 102, "stats": base.stats | {
            "scaling": {"strength": "D", "dexterity": "S"}}})
        better = SimpleNamespace(**vars(base) | {"id": 103, "stats": base.stats | {"scaling": {"strength": "A"}}})
        self.assertIsNone(comparable_scaling(character, unknown.stats, current.stats, "strength"))
        self.assertEqual(comparable_scaling(character, unsupported.stats, current.stats, "strength"), 0)
        ranked = rank_replacements(character, assigned, sources, [unknown, unsupported, better], "right_1",
                                   scaling_problem=True, focus="strength")
        self.assertEqual([r["id"] for r in ranked], [103])
        self.assertIsNone(comparable_scaling(character, {"scaling_coefficients": {"strength": 1}},
                                             current.stats, "strength"))

    def test_evaluation_reports_recall_and_ceiling(self):
        result = evaluate(repeats=1)["ranked"]
        self.assertGreater(result["recall_at_3"], 0)
        self.assertLessEqual(result["recall_at_3"], result["recall_at_3_ceiling"])
        self.assertLessEqual(result["precision_at_3"], result["precision_at_3_ceiling"])

    def test_shortlist_is_compared_with_every_usable_weapon(self):
        """The best weapon can be missing from the three suggestions. The documentation gives these numbers."""
        result = evaluate_shortlist()
        self.assertEqual((result["builds"], result["better_exists"], result["best_in_top_3"], result["best_is_first"]),
                         (600, 346, 334, 194))
        self.assertEqual(result["unusable_suggestions"], 0)
        # Six times the best weapon is fourth. Six times it is left out for a status effect the boss is immune to.
        self.assertEqual(sorted(str(row["position_of_best"]) for row in result["missed"]), ["4"] * 6 + ["None"] * 6)

    def test_scaling_weakness_requires_preferred_and_overall_improvement(self):
        character = SimpleNamespace(strength=40, dexterity=30, intelligence=10, faith=10, arcane=10)
        for field, old, preferred_only, other_only, both in (
            ("scaling", {"strength": "D", "dexterity": "S"},
             {"strength": "C", "dexterity": "-"}, {"strength": "D", "dexterity": "S"},
             {"strength": "A", "dexterity": "S"}),
            ("scaling_coefficients", {"strength": .4, "dexterity": 2},
             {"strength": .5, "dexterity": 0}, {"strength": .4, "dexterity": 2.1},
             {"strength": .8, "dexterity": 2}),
        ):
            with self.subTest(field=field):
                current = {field: old}
                self.assertFalse(preferred_scaling_improves(character, {field: preferred_only}, current, "strength"))
                self.assertFalse(preferred_scaling_improves(character, {field: other_only}, current, "strength"))
                self.assertTrue(preferred_scaling_improves(character, {field: both}, current, "strength"))
                self.assertFalse(preferred_scaling_improves(character, {}, current, "strength"))
