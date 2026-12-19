"""Synthetic Task 3A manifest and PostgreSQL transaction regression tests."""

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

from backend.import_equipment import read_catalog, write_catalog
from backend.task3a_dev import verify_catalog
from backend.task3a_import import (
    SCHEMA_REVISION,
    check_address,
    populate,
    read_pilot,
    summary,
)

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "tests" / "fixtures" / "task3a-pilot.json"
DIGEST = hashlib.sha256(PILOT.read_bytes()).hexdigest()
DATABASE_URL = os.environ.get("RUNEMIND_TASK3A_DATABASE_URL")


def modified_pilot(path, change):
    data = json.loads(PILOT.read_bytes())
    change(data["items"])
    path.write_text(json.dumps(data), encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_with_reference(items):
    items[0].update(category="reference", stats={})
    items[0].pop("reinforcement")


INVALID_PILOTS = {
    "missing weapon stats": lambda items: items[0].pop("stats"),
    "empty weapon stats": lambda items: items[0].update(stats={}),
    "missing weapon damage": lambda items: items[0]["stats"].pop("base_damage"),
    "missing weapon requirements": lambda items: items[0]["stats"].pop("requirements"),
    "empty weapon requirements": lambda items: items[0]["stats"].update(requirements={}),
    "missing shield weight": lambda items: items[3]["stats"].pop("weight"),
    "missing armor weight": lambda items: items[6]["stats"].pop("weight"),
    "missing armor defenses": lambda items: items[6]["stats"].pop("defenses"),
    "missing catalyst scaling": lambda items: items[4]["stats"].pop("scaling"),
    "missing talisman effect": lambda items: items[10]["stats"].pop("effect"),
    "reference instead of equipment": replace_with_reference,
    "missing boss stats": lambda items: items[14].pop("stats"),
    "missing boss negation": lambda items: items[14]["stats"].pop("damage_negation"),
    "missing boss response": lambda items: items[14]["stats"].pop("status_response"),
    "empty boss response": lambda items: items[14]["stats"].update(status_response={}),
    "invalid boss response": lambda items: items[14]["stats"].update(status_response={"blood_loss": "unknown"}),
    "invalid boss negation": lambda items: items[14]["stats"].update(damage_negation={"physical": 101}),
    "missing reinforcement": lambda items: items[0].pop("reinforcement"),
    "incorrect reinforcement": lambda items: items[0].update(reinforcement="somber"),
    "armor reinforcement": lambda items: items[6].update(reinforcement="standard"),
    "missing max": lambda items: items[0]["stats"].pop("upgrade_max"),
    "standard max 26": lambda items: items[0]["stats"].update(upgrade_max=26),
    "somber max 11": lambda items: items[1]["stats"].update(upgrade_max=11),
    "standard max zero": lambda items: items[0]["stats"].update(upgrade_max=0),
    "somber max boolean": lambda items: items[1]["stats"].update(upgrade_max=True),
    "nonreinforceable max": lambda items: items[3]["stats"].update(upgrade_max=0),
}


class Task3AManifestTests(unittest.TestCase):
    def test_pinned_fixture_and_target_validation(self):
        metadata = summary(read_pilot(PILOT, DIGEST))
        self.assertEqual((metadata["equipment"], metadata["boss_encounters"]), (14, 2))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            read_pilot(PILOT, "0" * 64)
        for target in ("runemind", "runemind_dev_owner", "runemind_test_wrong"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                check_address(make_url(f"postgresql://localhost/{target}"), target)
        with self.assertRaises(ValueError):
            check_address(make_url("postgresql://example.invalid/runemind_test_task3a_ci"), "runemind_test_task3a_ci")

    def test_invalid_fields_sources_and_duplicate_identity(self):
        mutations = {
            "source patch": lambda data: data["source"].update(patch="1.17"),
            "weight": lambda data: data["items"][0]["stats"].update(weight=-1),
            "namespace collision": lambda data: data["items"][3].update(id=data["items"][0]["id"]),
            "item evidence": lambda data: data["items"][0].update(stat_evidence="https://another.example"),
            "missing boss": lambda data: data["items"].pop(),
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "altered.json"
            for name, change in mutations.items():
                with self.subTest(name=name), self.assertRaises(ValueError):
                    data = json.loads(PILOT.read_bytes())
                    change(data)
                    path.write_text(json.dumps(data), encoding="utf-8")
                    read_pilot(path, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_pilot_rejects_incomplete_semantics_with_matching_digests(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "altered.json"
            for name, change in INVALID_PILOTS.items():
                with self.subTest(name=name), self.assertRaises(ValueError):
                    read_pilot(path, modified_pilot(path, change))

    def test_explicit_zero_values_and_optional_fields(self):
        def zero_values(items):
            items[0]["stats"].update(weight=0, requirements={"strength": 0}, base_damage={"physical": 0})
            items[6]["stats"].update(defenses={"physical": 0, "poise": 0})
            items[10]["stats"].update(load_neutral=False)
            items[14]["stats"].update(damage_negation={"physical": 0})

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "zeros.json"
            _, rows, _ = read_pilot(path, modified_pilot(path, zero_values))
        self.assertEqual(rows[0]["stats"]["weight"], 0)
        self.assertEqual(rows[0]["stats"]["requirements"], {"strength": 0})
        self.assertEqual(rows[0]["stats"]["base_damage"], {"physical": 0})
        self.assertEqual(rows[6]["stats"]["defenses"], {"physical": 0, "poise": 0})
        self.assertIs(rows[10]["stats"]["load_neutral"], False)
        self.assertNotIn("load_neutral", rows[11]["stats"])
        self.assertEqual(rows[14]["stats"]["damage_negation"], {"physical": 0})

    def test_generic_catalog_retains_sparse_stat_support(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sparse.json"
            for name in ("missing weapon stats", "reference instead of equipment"):
                with self.subTest(name=name):
                    _, rows, _ = read_catalog(path, modified_pilot(path, INVALID_PILOTS[name]), fixture=True)
                    self.assertEqual(len(rows), 16)
                    self.assertNotIn("weight", rows[0]["stats"])


@unittest.skipUnless(DATABASE_URL, "set RUNEMIND_TASK3A_DATABASE_URL to run Task 3A integration")
class Task3ATransactionTests(unittest.TestCase):
    def test_import_replay_and_rollback_after_writes(self):
        url = make_url(DATABASE_URL)
        target = url.database
        check_address(url, target)
        engine = create_engine(url, hide_parameters=True)
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT current_database()").scalar_one(), target)
            self.assertEqual(inspect(connection).get_table_names(), [])
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, SCHEMA_REVISION)
            connection.exec_driver_sql(
                "INSERT INTO users (username,email,password_hash,verification_status) "
                "VALUES ('Synthetic runner','task3a@example.invalid','unused-fixture','legacy')"
            )
            connection.exec_driver_sql(
                "INSERT INTO characters (name,user_id,vigor,strength,dexterity) VALUES ('Synthetic character',1,10,10,10)"
            )
            connection.exec_driver_sql("INSERT INTO builds (character_id,position,name) VALUES (1,1,'Saved build')")

        def state():
            tables = ("item_categories", "equipment_slot_categories", "catalog_sources", "catalog_items",
                      "users", "characters", "builds", "equipment_assignments")
            with engine.connect() as connection:
                return {
                    table: list(connection.exec_driver_sql(
                        f"SELECT to_jsonb(t)::text FROM {table} AS t ORDER BY to_jsonb(t)::text"
                    ).scalars())
                    for table in tables
                }

        before = state()
        with self.assertRaisesRegex(ValueError, "pinned fictional pilot source"):
            verify_catalog(url, target)
        self.assertEqual(populate(engine, target, PILOT, DIGEST)["records_written"], 16)
        verify_catalog(url, target)
        imported = state()
        self.assertEqual(imported["builds"], before["builds"])
        self.assertEqual(len(imported["catalog_items"]), 16)
        self.assertEqual(len(imported["catalog_sources"]), 1)
        populate(engine, target, PILOT, DIGEST)
        self.assertEqual(state(), imported)
        with self.assertRaises(ValueError):
            populate(engine, target, PILOT, "0" * 64)
        self.assertEqual(state(), imported)

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "invalid.json"
            for name, change in INVALID_PILOTS.items():
                with self.subTest(name=name):
                    digest = modified_pilot(path, change)
                    with patch.object(engine, "begin", wraps=engine.begin) as begin:
                        with self.assertRaises(ValueError):
                            populate(engine, target, path, digest)
                        begin.assert_not_called()
                    self.assertEqual(state(), imported)

        def fail_after_write(connection, snapshot, *, fixture):
            write_catalog(connection, snapshot, fixture=fixture)
            self.assertEqual(connection.exec_driver_sql("SELECT count(*) FROM catalog_sources").scalar_one(), 2)
            connection.exec_driver_sql(
                "INSERT INTO equipment_slot_categories (slot,category) VALUES ('head','unknown-category')"
            )

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "second.json"
            second = json.loads(PILOT.read_bytes())
            second["source"]["revision"] = "task3a-fictional-v2"
            second["items"][0]["id"] = 2147000900
            path.write_text(json.dumps(second), encoding="utf-8")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch("backend.task3a_import.write_catalog", side_effect=fail_after_write), self.assertRaises(IntegrityError):
                populate(engine, target, path, digest)
        self.assertEqual(state(), imported)
