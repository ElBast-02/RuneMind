from decimal import Decimal
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from backend.research_etl import (
    apply_factors, boss_key, comparison_counts, differences, index_rows, load_band,
    read_pinned_json, requirements, validate_armament, validate_upgrade,
)


class ResearchETLTests(unittest.TestCase):
    def test_manifest_digest_and_rejected_json(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "fixture.json"
            for payload in (b'{"zero":0,"unknown":null}', b'{"duplicate":1,"duplicate":2}', b'{"value":NaN}'):
                with self.subTest(payload=payload):
                    source.write_bytes(payload)
                    digest = hashlib.sha256(payload).hexdigest()
                    with self.assertRaisesRegex(ValueError, "checksum"):
                        read_pinned_json(source, "0" * 64)
                    if b"zero" in payload:
                        self.assertEqual(read_pinned_json(source, digest), {"zero": 0, "unknown": None})
                    else:
                        with self.assertRaises(ValueError):
                            read_pinned_json(source, digest)

    def test_identity_and_duplicates(self):
        for value in (-1, True, "1", 2_147_483_648):
            with self.subTest(value=value), self.assertRaises(ValueError):
                index_rows([{"id": value}])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            index_rows([{"id": 4}, {"id": 4}])

    def test_armament_schema_types_and_provenance(self):
        row = {"id": 12, "patch": "fixture", "source": "synthetic", "type": 2,
               "category": "shield", "weight": "0.0", "requirements": {"str": 0}}
        result = validate_armament(row, "fixture", {2: "shield"})
        self.assertEqual(result["weight"], "0")
        self.assertEqual(result["requirements"]["str"], 0)
        self.assertIsNone(result["requirements"]["dex"])
        for key, value in (("patch", "wrong"), ("source", None), ("category", "sword"),
                           ("weight", None), ("weight", "-0.1"), ("weight", True),
                           ("requirements", {"str": False}), ("requirements", {"str": 100})):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_armament(row | {key: value}, "fixture", {2: "shield"})
        self.assertIsNone(requirements({})["str"])
        self.assertEqual(requirements({}, documented_sparse=True)["str"], 0)

    def test_upgrade_and_distinct_encounters(self):
        self.assertEqual(validate_upgrade(5, 5), 5)
        for level, maximum in ((6, 5), (True, 5), (0, None)):
            with self.subTest(level=level, maximum=maximum), self.assertRaises(ValueError):
                validate_upgrade(level, maximum)
        first = {"id": "demo-east", "location": "East", "cycle": "NG"}
        second = first | {"id": "demo-west", "location": "West"}
        self.assertNotEqual(boss_key(first), boss_key(second))
        with self.assertRaises(ValueError):
            boss_key(first | {"location": ""})

    def test_deterministic_comparison(self):
        actual = differences({"a": 0, "b": 0, "c": 3}, {"a": 0, "b": None, "c": 4})
        self.assertEqual(list(actual), ["a", "b", "c"])
        self.assertEqual(comparison_counts([actual]), {"agree": 1, "conflict": 1, "unknown": 1})

    def test_multiplicative_and_rounding_boundary(self):
        self.assertEqual(apply_factors(102, ["1.05", "1.07"], truncate=True), Decimal(114))
        self.assertEqual(apply_factors("51.25", [], scale=1), Decimal("51.3"))
        for weight, label in (("29.999", "Light"), ("30", "Medium"), ("70", "Heavy"),
                              ("100", "Overloaded")):
            with self.subTest(weight=weight):
                self.assertEqual(load_band(weight, 100)[1], label)
        with self.assertRaises(ValueError):
            load_band(0, 0)
