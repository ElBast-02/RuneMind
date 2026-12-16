import contextlib
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.models.equipment import STAT_KEYS
from backend.parameter_review import main, review


def synthetic():
    return {
        "schema": 1,
        "provenance": {"visibility": "private", "origin": "synthetic", "app": "fixture-app",
                       "regulation": "fixture-reg", "tool": "unit fixture",
                       "input_sha256": "1" * 64, "schema_sha256": "2" * 64},
        "armaments": [{"id": 0, "weight": 0, "requirements": dict.fromkeys(STAT_KEYS, 0),
                       "reinforcement_path": 4}],
        "reinforcement": [{"path": 4, "level": 0}, {"path": 4, "level": 1}],
    }


class ParameterReviewTests(unittest.TestCase):
    def evaluate(self, fixture):
        return review(fixture, app="fixture-app", regulation="fixture-reg")

    def test_report_has_only_aggregate_counts_and_independent_approval(self):
        fixture = synthetic()
        expected = {"armament_count": 1, "reinforcement_count": 2, "issues": {},
                    "requires_independent_approval": True}
        self.assertEqual(self.evaluate(fixture), expected)
        fixture["reinforcement"].reverse()
        self.assertEqual(self.evaluate(fixture), expected)

    def test_ranges_missing_fields_references_and_progression(self):
        fixture = synthetic()
        original = fixture["armaments"][0]
        fixture["armaments"].append(deepcopy(original))
        original["weight"] = float("nan")
        original["requirements"].pop("strength")
        original["reinforcement_path"] = 5
        fixture["armaments"][1].pop("reinforcement_path")
        fixture["reinforcement"].extend([{"path": 4, "level": 3}, {"path": 4, "level": 3},
                                         {"path": 4, "level": True}])
        self.assertEqual(set(self.evaluate(fixture)["issues"]), {
            "duplicate armament ID", "missing or invalid weight", "missing or invalid requirements",
            "unresolved reinforcement reference", "missing reinforcement classification",
            "duplicate reinforcement level", "non-contiguous reinforcement path",
            "invalid reinforcement identity or level",
        })

    def test_patch_and_public_visibility_rejected(self):
        for key, value in (("regulation", "other"), ("visibility", "public"), ("schema_sha256", "unknown")):
            fixture = synthetic()
            fixture["provenance"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.evaluate(fixture)

    def test_cli_rejects_digest_and_malformed_inputs_without_echoing_them(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.json"
            args = ["parameter_review", str(path), "--app", "fixture-app", "--regulation", "fixture-reg"]
            for content, suffix in ((json.dumps(synthetic()), ["--sha256", "3" * 64]),
                                    ('{"schema":1,"schema":1}', []), ("{private-value", [])):
                path.write_text(content, encoding="utf-8")
                stderr = io.StringIO()
                with patch("sys.argv", args + suffix), contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 1)
                self.assertNotIn("private-value", stderr.getvalue())
