import json
import unittest
from pathlib import Path
from backend.models.equipment import STAT_KEYS
from backend.pilot_review import review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.sheet = json.loads((Path(__file__).parents[1] / "research/pilot.json").read_text())
        self.items = self.sheet["candidates"]

    def test_unverified(self):
        self.assertEqual(review(self.sheet)["blocked"], 16)

    def test_collision(self):
        self.items[0]["id"] = self.items[4]["id"] = 11
        with self.assertRaisesRegex(ValueError, "duplicate"):
            review(self.sheet)

    def test_patch_and_evidence(self):
        row = self.items[0]
        row.update(scope="base_game", platform="Steam", app="1.17", regulation="1.16.1",
                   stats={"weight": 0, "requirements": {}})
        row["fields"]["weight"] = dict(url="https://example.invalid", locator="synthetic",
                                       units="load", regulation="1.17", status="verified", observed=0)
        gaps = review(self.sheet)["records"][0]["gaps"]
        self.assertIn("regulation", gaps)
        self.assertNotIn("verify weight", gaps)
        self.assertIn("verify requirements", gaps)
        self.assertIn("reuse evidence", gaps)

    def test_documented_candidate_still_needs_review(self):
        row = self.items[0]
        url = "https://example.invalid/fixture"
        row.update(id=11, scope="base_game", platform="Steam", app="1.17", regulation="1.17",
                   stats={"weight": 3.5, "requirements": dict.fromkeys(STAT_KEYS, 0) | {"strength": 8}}, identity_url=url,
                   permission_url=url, patch_url=url, rights_review="documented", permission_reference="fixture")
        for field, value in row["stats"].items():
            row["fields"][field] = dict(url=url, locator=field, units="synthetic", regulation="1.17",
                                        status="verified", observed=value)
        result = review(self.sheet)
        self.assertEqual(result["records"][0]["gaps"], [])
        self.assertTrue(result["requires_independent_approval"])
        row["fields"]["weight"]["observed"] = True
        row["stats"]["weight"] = 1
        self.assertIn("verify weight", review(self.sheet)["records"][0]["gaps"])
        row["stats"]["weight"] = False
        with self.assertRaisesRegex(ValueError, "Invalid stats"):
            review(self.sheet)

    def test_malformed_and_incomplete_evidence(self):
        with self.assertRaisesRegex(ValueError, "candidates"):
            review({"candidates": [None]})
        row = self.items[0]
        row["stats"] = {"requirements": {"strength": 8}, "weight": 3.5}
        row["fields"]["weight"] = "not an evidence object"
        gaps = review(self.sheet)["records"][0]["gaps"]
        self.assertIn("verify weight", gaps)
        self.assertIn("incomplete requirements", gaps)
