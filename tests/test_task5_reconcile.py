"""Regression checks for private Task 5 research processing."""
import unittest
import tempfile
import json

from research.task5_reconcile import compare, equipment_fields, load_inputs, name_key, unique_match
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

    def test_armor_category_is_distinct_from_cover_flags(self):
        row = {"id": 1, "headEquip": "1", "bodyEquip": "0", "protectorCategory": "1"}
        self.assertEqual(unique_match("armors", {"category": "Chest Armor"}, [row], {}), [row])
        self.assertEqual(unique_match("armors", {"category": "Helm"}, [row], {}), [])

    def test_integer_armor_values_are_provisional(self):
        checked = equipment_fields("armors", {"dmgNegation": [{"name": "Phy", "amount": 7}]},
                                   {"neutralDamageCutRate": "0.926"})
        self.assertEqual(checked["defense.Phy"]["state"], "possible_truncation")
        self.assertEqual(checked["defense.Phy"]["local"], 7.4)
        self.assertEqual(checked["weight"]["state"], "unknown")

    def test_source_tampering_fails_before_parsing(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "weapons.json"
            path.write_text(json.dumps([{"name": "fictional"}]))
            with self.assertRaisesRegex(ValueError, "integrity failure"):
                load_inputs(path.parent, {"weapons": {"bytes": path.stat().st_size, "sha256": "0" * 64}})

    def test_task5_fixture_and_target(self):
        path = Path(__file__).parent / "fixtures/task5-pilot.json"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(len(read_pilot(path, digest, task="5")[1]), 16)
        with self.assertRaises(ValueError):
            read_pilot(path, digest, task="4")
        for target in ("runemind", "runemind_test_task4_demo"):
            with self.assertRaises(ValueError):
                check_address(make_url(f"postgresql://localhost/{target}"), target, task="5")
