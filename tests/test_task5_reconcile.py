"""Regression checks for private Task 5 research processing."""
import unittest

from research.task5_reconcile import compare, name_key, unique_match
from backend.task3a_import import check_address, read_pilot
from sqlalchemy.engine import make_url
import hashlib
from pathlib import Path


class Task5ResearchTests(unittest.TestCase):
    def test_unknown_is_not_zero(self):
        self.assertEqual(compare(None, 0)["state"], "local_observed")
        self.assertEqual(compare("???", None)["state"], "unknown")
        self.assertEqual(compare("0", 0)["state"], "agree")
        self.assertEqual(compare(1, 0)["state"], "conflict")
        self.assertEqual(compare(True, 1)["state"], "local_observed")

    def test_name_and_context(self):
        self.assertEqual(name_key("  KING’S  Blade "), "king's blade")
        candidates = [{"id": 1, "weight": "2", "wepType": "3"},
                      {"id": 2, "weight": "3", "wepType": "3"}]
        self.assertEqual(unique_match("weapons", {"category": "Sword", "weight": 2},
                                      candidates, {3: "Sword"}), candidates[:1])
        self.assertEqual(unique_match("weapons", {"category": "Sword"},
                                      candidates, {3: "Sword"}), candidates)

    def test_task5_fixture_and_target(self):
        path = Path(__file__).parent / "fixtures/task5-pilot.json"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(len(read_pilot(path, digest, task="5")[1]), 16)
        with self.assertRaises(ValueError):
            read_pilot(path, digest, task="4")
        for target in ("runemind", "runemind_test_task4_demo"):
            with self.assertRaises(ValueError):
                check_address(make_url(f"postgresql://localhost/{target}"), target, task="5")
