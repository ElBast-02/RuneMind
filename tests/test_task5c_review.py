"""Offline regression tests for Task 5C evidence and import-review boundaries."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from backend.import_equipment import read_catalog
from backend.pilot_review import TASK3B_TARGET
from research.task5c_review import armor_display, capabilities, completeness, preferred_defense, verify_review_manifest


class Task5CReviewTests(unittest.TestCase):
    def test_armor_conversion_keeps_precision(self):
        self.assertEqual(armor_display("0.926"), 7.4)
        self.assertEqual(preferred_defense(7, "0.926"), (7.4, "historical_truncation_consistent"))
        self.assertEqual(preferred_defense(8, "0.924"), (7.6, "historical_rounding_consistent"))

    def test_partial_fields_do_not_remove_other_capabilities(self):
        fields = {"weight": {"status": "verified"}, "effect": {"status": "provisional"}}
        result = capabilities("talisman", fields, {"weight": 0}, {}, True)
        self.assertEqual(result["numerical_ready"], ["browsing", "equipment_weight"])
        self.assertEqual(result["approved_features"], [])
        self.assertIn("equipment_load", result["missing_or_restricted"])
        self.assertEqual(completeness(fields)["verified_fraction"], .5)

    def test_unapproved_projection_digest_and_duplicate_guard(self):
        row = {"identity": ["talisman", 123], "category": "talisman", "private_eligible": False,
               "public_eligible": False, "fields": {"weight": {"status": "verified", "value": 0}},
               "verified_stats": {"weight": 0}}
        manifest = {"target": TASK3B_TARGET, "isolated_database": "runemind_test_task5_fixture_review",
                    "approved": False, "private_eligible": False, "public_eligible": False, "records": [row]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "proposed.json"

            def write(data):
                path.write_text(json.dumps(data), encoding="utf-8")
                return hashlib.sha256(path.read_bytes()).hexdigest()

            digest = write(manifest)
            self.assertEqual(verify_review_manifest(path, digest)["records_written"], 0)
            with self.assertRaises(ValueError):
                read_catalog(path, digest)
            with self.assertRaisesRegex(ValueError, "digest"):
                verify_review_manifest(path, "0" * 64)
            for change in (
                {"isolated_database": "runemind"}, {"approved": True},
                {"records": [row, row]}, {"records": [dict(row, identity=["armor", 123])]},
                {"records": [dict(row, verified_stats={"weight": 4})]},
                {"records": [dict(row, fields={"weight": {"status": "unsupported", "value": 0}})]},
            ):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    altered = copy.deepcopy(manifest) | change
                    verify_review_manifest(path, write(altered))
