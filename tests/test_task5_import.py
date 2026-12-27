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
DATABASE_URL = os.environ.get("RUNEMIND_TASK5_DATABASE_URL")


class Task5TransactionTests(unittest.TestCase):
    task = "5"
    database_url = DATABASE_URL
    records = 16

    def test_fictional_import_replay_and_rollback(self):
        if not self.database_url:
            self.skipTest(f"set the isolated Task {self.task} PostgreSQL URL")
        pilot = ROOT / f"tests/fixtures/task{self.task}-pilot.json"
        digest = hashlib.sha256(pilot.read_bytes()).hexdigest()
        url = make_url(self.database_url)
        target = url.database
        check_address(url, target, task=self.task)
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

        self.assertEqual(populate(engine, target, pilot, digest, task=self.task)["records_written"], self.records)
        verify_catalog(url, target)
        before = state()
        populate(engine, target, pilot, digest, task=self.task)
        self.assertEqual(before, state())

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "second.json"
            data = json.loads(pilot.read_bytes())
            data["items"][0]["stats"]["acquisition"] = {"location": "Incomplete"}
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(engine, "begin", wraps=engine.begin) as begin:
                with self.assertRaises(ValueError):
                    populate(engine, target, path, hashlib.sha256(path.read_bytes()).hexdigest(), task=self.task)
                begin.assert_not_called()
            self.assertEqual(before, state())

            data = json.loads(pilot.read_bytes())
            data["source"]["revision"] = f"task{self.task}-fictional-v2"
            path.write_text(json.dumps(data), encoding="utf-8")

            def fail_after_write(connection, snapshot, *, fixture):
                write_catalog(connection, snapshot, fixture=fixture)
                connection.exec_driver_sql(
                    "INSERT INTO equipment_slot_categories (slot,category) VALUES ('head','unknown-category')"
                )

            with patch("backend.task3b_import.write_catalog", side_effect=fail_after_write), self.assertRaises(IntegrityError):
                populate(engine, target, path, hashlib.sha256(path.read_bytes()).hexdigest(), task=self.task)
            self.assertEqual(before, state())
