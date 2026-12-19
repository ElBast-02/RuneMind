"""Synthetic regression coverage for Task 3B catalog preparation."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from backend.import_equipment import validate_stats, write_catalog
from backend.pilot_review import TASK3B_TARGET, review
from backend.task3a_dev import verify_catalog
from backend.task3a_import import SCHEMA_REVISION, check_address, read_pilot
from backend.task3b_import import populate

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "tests/fixtures/task3b-pilot.json"
DIGEST = hashlib.sha256(PILOT.read_bytes()).hexdigest()
DATABASE_URL = os.environ.get("RUNEMIND_TASK3B_DATABASE_URL")


class Task3BManifestTests(unittest.TestCase):
    def test_fixture_and_target_boundaries(self):
        source, rows, digest = read_pilot(PILOT, DIGEST, task="3b")
        self.assertEqual((len(rows), digest), (16, DIGEST))
        self.assertEqual(source["scope"], "fixture")
        self.assertEqual(rows[0]["stats"]["scaling_coefficients"]["dexterity"], 0)
        self.assertNotIn("acquisition", rows[1]["stats"])
        with self.assertRaises(ValueError):
            read_pilot(PILOT, DIGEST)
        with self.assertRaises(ValueError):
            read_pilot(PILOT, "0" * 64, task="3b")
        for name in ("runemind", "runemind_dev_owner", "runemind_test_task3a_fixture"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check_address(make_url(f"postgresql://localhost/{name}"), name, task="3b")

    def test_metadata_validation(self):
        for category, stats in (
            ("weapon", {"acquisition": {"location": "Fixture"}}),
            ("weapon", {"encounter": {"location": "Fixture", "cycle": 1}}),
            ("boss", {"encounter": {"location": "Fixture", "cycle": True}}),
            ("boss", {"health": 0}),
            ("boss", {"flat_defense": {"physical": -1}}),
            ("shield", {"guard": {"physical": True}}),
            ("weapon", {"scaling_coefficients": {"strength": -1}}),
        ):
            with self.subTest(category=category, stats=stats):
                self.assertFalse(validate_stats(stats, category))
        self.assertTrue(validate_stats({"guard": {"physical": 0}}, "shield"))
        self.assertTrue(validate_stats({"flat_defense": {"physical": 0}}, "boss"))

    def test_versioned_review_requires_field_proof(self):
        sheet = json.loads((ROOT / "research/pilot.json").read_bytes())
        sheet.update(schema=2, target=TASK3B_TARGET)
        sheet["candidates"][0].update(app="1.17.2", regulation="1.17.3", stats={"weight": 0})
        result = review(sheet)
        self.assertEqual(result["blocked"], 16)
        self.assertIn("verify weight", result["records"][0]["gaps"])
        self.assertIn("missing acquisition", result["records"][0]["gaps"])
        self.assertTrue(result["requires_independent_approval"])
        sheet["target"] = TASK3B_TARGET | {"regulation": "1.17"}
        with self.assertRaisesRegex(ValueError, "confirmed"):
            review(sheet)


@unittest.skipUnless(DATABASE_URL, "set isolated Task 3B PostgreSQL URL")
class Task3BTransactionTests(unittest.TestCase):
    def test_fictional_import_replay_and_rollback(self):
        url = make_url(DATABASE_URL)
        target = url.database
        check_address(url, target, task="3b")
        engine = create_engine(url, hide_parameters=True)
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT current_database()").scalar_one(), target)
            self.assertEqual(inspect(connection).get_table_names(), [])
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, SCHEMA_REVISION)

        def state():
            with engine.connect() as connection:
                return {name: list(connection.exec_driver_sql(
                    f"SELECT to_jsonb(t)::text FROM {name} t ORDER BY to_jsonb(t)::text"
                ).scalars()) for name in ("catalog_sources", "catalog_items", "item_categories",
                                          "equipment_slot_categories", "builds", "equipment_assignments")}

        self.assertEqual(populate(engine, target, PILOT, DIGEST)["records_written"], 16)
        verify_catalog(url, target)
        before = state()
        populate(engine, target, PILOT, DIGEST)
        self.assertEqual(before, state())

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "second.json"
            data = json.loads(PILOT.read_bytes())
            data["items"][0]["stats"]["acquisition"] = {"location": "Incomplete"}
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(engine, "begin", wraps=engine.begin) as begin:
                with self.assertRaises(ValueError):
                    populate(engine, target, path, hashlib.sha256(path.read_bytes()).hexdigest())
                begin.assert_not_called()
            self.assertEqual(before, state())

            data = json.loads(PILOT.read_bytes())
            data["source"]["revision"] = "task3b-fictional-v2"
            path.write_text(json.dumps(data), encoding="utf-8")

            def fail_after_write(connection, snapshot, *, fixture):
                write_catalog(connection, snapshot, fixture=fixture)
                connection.exec_driver_sql(
                    "INSERT INTO equipment_slot_categories (slot,category) VALUES ('head','unknown-category')"
                )

            with patch("backend.task3b_import.write_catalog", side_effect=fail_after_write), self.assertRaises(IntegrityError):
                populate(engine, target, path, hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(before, state())
