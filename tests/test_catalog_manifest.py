import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest

from backend.import_equipment import read_catalog
from backend.services.equipment import equipment_load, upgrade_valid


FIXTURE = Path(__file__).parent / "fixtures" / "equipment-catalog.json"


class CatalogTests(unittest.TestCase):
    def load(self, path=FIXTURE, **options):
        return read_catalog(path, hashlib.sha256(path.read_bytes()).hexdigest(), **options)

    def test_manifest_categories_and_public_gate(self):
        source, rows, _ = self.load(fixture=True)
        self.assertEqual(source["scope"], "fixture")
        self.assertEqual(len(rows), 18)
        with self.assertRaisesRegex(ValueError, "scope"):
            self.load()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            read_catalog(FIXTURE, "0" * 64, fixture=True)

    def test_duplicate_ids_cut_scope_and_bad_stats(self):
        for key in ("duplicate", "scope", "stats", "unreinforceable"):
            with self.subTest(key=key), TemporaryDirectory() as folder:
                data = json.loads(FIXTURE.read_text())
                first, second = data["items"][:2]
                if key == "duplicate":
                    second.update(id=first["id"], category="shield")
                elif key == "scope":
                    first["scope"] = "dlc"
                elif key == "unreinforceable":
                    first["reinforcement"] = "none"
                else:
                    first["stats"]["weight"] = -1
                path = Path(folder) / "bad.json"
                path.write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    self.load(path, fixture=True)

    def test_load_cutoffs_and_unknown_values(self):
        character = SimpleNamespace(endurance=10)
        sources = {"test": SimpleNamespace(provenance={"endurance_capacity": {"10": 50}})}
        for weight, band in ((14.999, "Light"), (15, "Medium"), (35, "Heavy"), (50, "Overloaded")):
            with self.subTest(weight=weight):
                item = SimpleNamespace(category="weapon", source_revision="test", stats={"weight": weight})
                self.assertEqual(equipment_load(character, {"right_1": item}, sources)["band"], band)
        item.stats = {}
        self.assertNotIn("band", equipment_load(character, {"right_1": item}, sources))
        self.assertFalse(upgrade_valid(item, 0))
        item.stats = {"upgrade_max": 5}
        self.assertTrue(upgrade_valid(item, 5))
        self.assertFalse(upgrade_valid(item, 6))
        item.category = "talisman"
        item.stats = {"weight": 1}
        self.assertNotIn("band", equipment_load(character, {"talisman_1": item}, sources))
