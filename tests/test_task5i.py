import hashlib
import json
from pathlib import Path
import unittest

from backend.models.equipment import STAT_KEYS
from research.task5i_manifest import prepare
from research.task5i_audit import audit

TEMPLATE = Path(__file__).parents[1] / "research/task5i-worksheet.json"


def run(sheet):
    raw = json.dumps(sheet).encode()
    return prepare(raw, hashlib.sha256(raw).hexdigest(), target_database="runemind_test_task5j_fixture_review")


class ManifestTests(unittest.TestCase):
    def test_template_blocked(self):
        sheet = json.loads(TEMPLATE.read_bytes())
        report, payload = run(sheet)
        self.assertEqual(report["blocked"], 16)
        self.assertIsNone(payload)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            prepare(TEMPLATE.read_bytes(), "0"*64)
        sheet["target"]["regulation"] = "1.17"
        with self.assertRaises(ValueError):
            run(sheet)

    def test_label_recovery_only_against_exact_roster(self):
        rows = json.loads(TEMPLATE.read_bytes())["candidates"]
        for row in rows:
            row.update(historical_worksheet_gaps=["pending"], private_eligible=False)
        for _ in range(2):
            rows[7]["name"] = rows[7]["name"].encode().decode("cp1252")
        report = audit(json.dumps({"records": rows}).encode())
        self.assertTrue(report["pending"][7]["label_repaired"])
        self.assertEqual(report["items"], [])
        rows[7]["name"] = "Uncertain"
        with self.assertRaises(ValueError):
            audit(json.dumps({"records": rows}).encode())

    def test_synthetic_complete_sheet_still_requires_approval(self):
        sheet = json.loads(TEMPLATE.read_bytes())
        url = "https://example.invalid/fictional"
        sheet["source"] = dict(revision="test-only", url=url, license="synthetic", license_url=url,
                               patch="1.17.3", scope="base_game", permission_reference="synthetic")
        for idx, row in enumerate(sheet["candidates"], 1):
            row.update(id=idx, platform="Steam", app="1.17.2", regulation="1.17.3",
                       permission_reference="synthetic", rights_review="documented", scope="base_game",
                       patch_url=url, permission_url=url, identity_url=url)
            cat = row["category"]
            stats = row["stats"]
            observations = dict(identity={"id": idx, "name": row["name"]}, scope="base_game")
            if cat == "boss":
                stats.update(health=500, flat_defense={"physical": 0}, damage_negation={"physical": 10},
                             status_response={"blood_loss": "immune"},
                             encounter=dict(location="Fixture", cycle=1, phase="One"))
            else:
                stats.update(weight=1, acquisition=dict(location="Fixture", condition="Gift"))
                if cat in ("weapon", "shield", "catalyst"):
                    stats.update(requirements=dict.fromkeys(STAT_KEYS, 1), scaling_coefficients={"strength": .5},
                                 base_damage={"physical": 10})
                    row["reinforcement"] = observations["reinforcement"] = "none"
                    if cat == "shield":
                        stats["guard"] = {"boost": 1}
                elif cat == "talisman":
                    stats["effect"] = "Fixture"
                else:
                    stats["defenses"] = {"physical": 1}
            for k, v in (observations | stats).items():
                row["fields"][k] = dict(url=url, units="test", locator=k, regulation="1.17.3",
                                        status="verified", observed=v)
        report, data = run(sheet)
        self.assertFalse(report["import_authorized"])
        envelope = json.loads(data)
        self.assertFalse(envelope["import_authorized"])
        self.assertFalse(envelope["public_redistribution_authorized"])
        self.assertEqual(len(envelope["draft_catalog"]["items"]), 16)
        self.assertNotIn("items", envelope)
        self.assertEqual(hashlib.sha256(data).hexdigest(), report["manifest_sha256"])
        row["permission_reference"] = "different"
        with self.assertRaisesRegex(ValueError, "permission"):
            run(sheet)
