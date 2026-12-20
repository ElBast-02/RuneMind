"""Synthetic regression coverage for Task 5 catalog preparation."""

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

from backend.import_equipment import write_catalog
from backend.task3a_dev import verify_catalog
from backend.task3a_import import SCHEMA_REVISION, check_address
from backend.task3b_import import populate

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "tests/fixtures/task5-pilot.json"
DIGEST = hashlib.sha256(PILOT.read_bytes()).hexdigest()
DATABASE_URL = os.environ.get("RUNEMIND_TASK5_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "set isolated Task 5 PostgreSQL URL")
class Task5TransactionTests(unittest.TestCase):
    def test_fictional_import_replay_and_rollback(self):
        url = make_url(DATABASE_URL)
        target = url.database
        check_address(url, target, task="5")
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

        self.assertEqual(populate(engine, target, PILOT, DIGEST, task="5")["records_written"], 16)
        verify_catalog(url, target)
        before = state()
        populate(engine, target, PILOT, DIGEST, task="5")
        self.assertEqual(before, state())

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "second.json"
            data = json.loads(PILOT.read_bytes())
            data["items"][0]["stats"]["acquisition"] = {"location": "Incomplete"}
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(engine, "begin", wraps=engine.begin) as begin:
                with self.assertRaises(ValueError):
                    populate(engine, target, path, hashlib.sha256(path.read_bytes()).hexdigest(), task="5")
                begin.assert_not_called()
            self.assertEqual(before, state())

            data = json.loads(PILOT.read_bytes())
            data["source"]["revision"] = "task5-fictional-v2"
            path.write_text(json.dumps(data), encoding="utf-8")

            def fail_after_write(connection, snapshot, *, fixture):
                write_catalog(connection, snapshot, fixture=fixture)
                connection.exec_driver_sql(
                    "INSERT INTO equipment_slot_categories (slot,category) VALUES ('head','unknown-category')"
                )

            with patch("backend.task3b_import.write_catalog", side_effect=fail_after_write), self.assertRaises(IntegrityError):
                populate(engine, target, path, hashlib.sha256(path.read_bytes()).hexdigest(), task="5")
            self.assertEqual(before, state())
