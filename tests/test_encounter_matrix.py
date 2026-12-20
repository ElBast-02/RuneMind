import unittest
from types import SimpleNamespace

from backend.services.combat import Scenario, compare_shortlist, percent_change
from research.combat_evaluation import evaluate


class EncounterTests(unittest.TestCase):
    def test_closed_form_matrix(self):
        result = evaluate()
        self.assertEqual((result["scenarios"], result["passed"], result["abstentions_expected"]), (120, 120, 60))

    def test_partial_and_undefined(self):
        boss = SimpleNamespace(stats={"health": 100, "damage_negation": {"physical": 0}})
        sparse = SimpleNamespace(name="Sparse", stats={"base_damage": {"physical": 40}})
        unknown = SimpleNamespace(name="Unavailable", stats={})
        cfg = Scenario(hit_chance=1)
        rows = compare_shortlist(sparse, [unknown, sparse], boss, cfg, cfg)
        self.assertIn("error", rows[1])
        self.assertNotIn("rank", rows[2])
        self.assertNotIn("time_delta", rows[2])
        self.assertNotIn("dps_delta", rows[2])
        self.assertNotIn("damage_delta", rows[2])
        self.assertIsNone(percent_change(0, 50))
        self.assertEqual(percent_change(80, 60), -25)

    def test_missing_status_keeps_candidate_unranked(self):
        boss = SimpleNamespace(stats={"health": 100, "damage_negation": {"physical": 0}})
        item = SimpleNamespace(name="Complete", stats={"base_damage": {
            "physical": 40, "magic": 0, "holy": 0, "fire": 0, "lightning": 0}})
        cfg = Scenario(status="blood_loss", threshold=50, proc_damage=10)
        rows = compare_shortlist(item, [item], boss, cfg, cfg)
        self.assertNotIn("rank", rows[1])
        boss.stats["status_response"] = {"blood_loss": "immune"}
        self.assertEqual(compare_shortlist(item, [item], boss, cfg, cfg)[1]["rank"], 1)
