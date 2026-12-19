"""Synthetic tests for deterministic pure ranking and its independent labels."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from backend.import_equipment import validate_stats
from backend.services.equipment import analyzed_build, boss_comparison
from backend.services.recommendations import rank_replacements, score_candidate
from research.recommendation_evaluation import context, evaluate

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
            self.assertTrue(any("Equip an armament" in reason for reason in result["missing"]))
            self.assertEqual(result["tips"], [])
        boss.source_revision = "other"
        self.assertEqual(rank_replacements(character, assigned, sources, alternatives, "right_1", boss=boss), [])
        self.assertEqual(analyzed_build(character, {}, sources)["tips"], [])

    def test_upgrade_limit_and_unknown_load_are_explained(self):
        scenario = self.fixture["scenarios"][0]
        character, assigned, sources, alternatives, _ = context(self.fixture, scenario)
        result = analyzed_build(character, assigned, sources, alternatives, levels={"right_1": 26}, focus="strength")
        self.assertTrue(any("saved +26 upgrade" in limit for limit in result["limitations"]))
        self.assertTrue(result["tips"][0]["recommendations"])
        self.assertTrue(any("current item is +26" in item for item in result["tips"][0]["recommendations"][0]["disadvantages"]))

    def test_known_scaling_mismatch_creates_ranked_tip(self):
        scenario = self.fixture["scenarios"][0]
        character, assigned, sources, alternatives, _ = context(self.fixture, scenario)
        current = assigned["right_1"]
        current.stats = current.stats | {"requirements": {"strength": 0},
                                         "scaling": {"strength": "-", "dexterity": "S"}}
        result = analyzed_build(character, assigned, sources, alternatives, focus="strength")
        self.assertTrue(any("recorded scaling favors another attribute" in reason for reason in result["limitations"]))
        self.assertIn(result["tips"][0]["recommendations"][0]["id"], scenario["relevant"])
