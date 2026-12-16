"""Opt-in integration against a fresh, explicitly named PostgreSQL test database."""

import hashlib
import os
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from auth_fixture import CsrfClient
from backend.app import create_app
from backend.equipment_release import PREVIOUS, TARGET, release
from backend.extensions import db
from backend.import_equipment import read_catalog
from backend.models.character import STARTING_CLASSES

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.environ.get("RUNEMIND_TEST_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "set RUNEMIND_TEST_DATABASE_URL to run PostgreSQL integration")
class PostgresMilestoneTests(unittest.TestCase):
    def test_migration_release_isolation_and_concurrent_caps(self):
        url = make_url(DATABASE_URL)
        self.assertEqual(url.get_backend_name(), "postgresql")
        self.assertRegex(url.database or "", re.compile(r"^runemind_test_[a-z0-9_]+$"))
        engine = create_engine(url, hide_parameters=True)
        self.addCleanup(engine.dispose)
        config = Config(str(ROOT / "alembic.ini"))

        def migrate(revision, downgrade=False):
            with engine.connect() as connection:
                config.attributes["connection"] = connection
                (command.downgrade if downgrade else command.upgrade)(config, revision)

        with engine.connect() as connection:
            self.assertEqual(inspect(connection).get_table_names(), [],
                             "Integration requires an empty disposable database.")
        migrate(PREVIOUS)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO users (username,email,password_hash,verification_status) "
                "VALUES ('Legacy Fixture','legacy-fixture@example.invalid','fixture-hash','legacy')"
            )
            connection.exec_driver_sql(
                "INSERT INTO characters(user_id,name,vigor,strength,dexterity) VALUES (1,'Legacy fixture',10,10,10)"
            )
            connection.exec_driver_sql("INSERT INTO active_characters VALUES (1,1)")

        manifest = ROOT / "tests" / "fixtures" / "equipment-catalog.json"
        digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
        catalog = read_catalog(manifest, digest, fixture=True)
        with patch("backend.equipment_release.write_catalog", side_effect=ValueError("simulated import failure")):
            with self.assertRaisesRegex(ValueError, "simulated import failure"):
                release(engine, catalog, fixture=True)
        with engine.connect() as connection:
            self.assertFalse(inspect(connection).has_table("catalog_items"))
            self.assertEqual(connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one(), PREVIOUS)
        preserved, count, _ = release(engine, catalog, fixture=True)
        self.assertEqual((preserved["users"][0], preserved["characters"][0], count), (1, 1, 18))
        with engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one(), TARGET)
        migrate("head")
        with engine.connect() as connection:
            self.assertEqual(compare_metadata(MigrationContext.configure(connection), db.metadata), [])
            schema = inspect(connection)
            for table in db.metadata.sorted_tables:
                checks = set(table.constraints)
                for column in table.columns:
                    checks.update(column.constraints)
                expected_checks = {
                    constraint.name for constraint in checks
                    if isinstance(constraint, db.CheckConstraint)
                }
                self.assertEqual(
                    expected_checks,
                    {constraint["name"] for constraint in schema.get_check_constraints(table.name)},
                    table.name,
                )
        for field in ("vigor", "mind", "endurance", "strength", "dexterity", "intelligence", "faith", "arcane"):
            with engine.connect() as c:
                for boundary in (1, 99):
                    c.exec_driver_sql(f"UPDATE characters SET {field}={boundary} WHERE id=1")
                c.rollback()
            for value in (0, 100):
                with self.assertRaises(IntegrityError), engine.begin() as c:
                    c.exec_driver_sql(f"UPDATE characters SET {field}={value} WHERE id=1")
        migrate(TARGET, downgrade=True)
        with engine.begin() as c:
            c.exec_driver_sql("UPDATE characters SET vigor=100 WHERE id=1")
        with self.assertRaisesRegex(RuntimeError, "outside 1..99"):
            migrate("head")
        with engine.begin() as c:
            self.assertEqual(c.exec_driver_sql("SELECT version_num FROM alembic_version").scalar(), TARGET)
            self.assertEqual(c.exec_driver_sql("SELECT vigor FROM characters WHERE id=1").scalar(), 100)
            c.exec_driver_sql("UPDATE characters SET vigor=10 WHERE id=1")
        migrate(PREVIOUS, downgrade=True)
        with engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql(
                "SELECT password_hash, verification_status, role FROM users WHERE id=1"
            ).one(), ("fixture-hash", "legacy", "user"))
            self.assertEqual(connection.exec_driver_sql("SELECT * FROM active_characters").one(), (1, 1))
        release(engine, catalog, fixture=True)

        migrate("head")
        app = create_app({
            "TESTING": True, "CREATE_TEST_SCHEMA": False, "SECRET_KEY": "postgres-fixture-test-key",
            "SQLALCHEMY_DATABASE_URI": url, "SESSION_COOKIE_SECURE": False, "MAIL_MODE": "mock",
            "EQUIPMENT_ENABLED": True, "CATALOG_TEST_FIXTURES": True,
        })
        app.test_client_class = CsrfClient
        user = app.test_client()
        email = "runner@example.invalid"
        credentials = {"username": "Runner", "password": "Fixture123!"}
        self.assertEqual(user.post("/api/register", json={
            **credentials, "email": email, "confirm_password": credentials["password"],
        }).status_code, 201)
        self.assertEqual(user.post("/api/verify-email", json={
            "code": app.extensions["mail_outbox"][-1]["code"],
        }).status_code, 200)
        self.assertEqual(user.post("/api/login", json=credentials).status_code, 200)
        self.assertEqual(user.get("/admin").status_code, 403)

        fixture = dict(name="Integration", starting_class="Samurai", **STARTING_CLASSES["Samurai"])
        for _ in range(9):
            self.assertEqual(user.post("/api/characters", json=fixture).status_code, 201)

        def race(operation):
            gate = Barrier(2, timeout=15)

            def compete(_):
                with app.test_client() as client:
                    self.assertEqual(client.post("/api/login", json=credentials).status_code, 200)
                    gate.wait()
                    return operation(client)

            with ThreadPoolExecutor(max_workers=2) as workers:
                return list(workers.map(compete, range(2)))

        self.assertEqual(sorted(race(lambda c: c.post("/api/characters", json=fixture).status_code)), [201, 409])
        character_id = user.get("/api/characters").json["characters"][0]["id"]
        self.assertEqual(user.put("/api/characters/active", json={"character_id": character_id}).status_code, 200)
        with self.assertRaises(IntegrityError), engine.begin() as connection:
            connection.exec_driver_sql("UPDATE active_characters SET character_id=1 WHERE user_id=2")

        def add_build(client):
            return client.post("/equipment/builds", data={"name": "Fixture loadout"}).location

        for _ in range(4):
            self.assertIn("/equipment/builds/", add_build(user))
        self.assertEqual(sum("/equipment/builds/" in path for path in race(add_build)), 1)
        with engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT count(*) FROM builds").scalar_one(), 5)
            build_id = connection.exec_driver_sql("SELECT min(id) FROM builds").scalar_one()
            weapon = connection.exec_driver_sql(
                "SELECT id FROM catalog_items WHERE category='weapon' ORDER BY game_id LIMIT 1"
            ).scalar_one()

        path = f"/equipment/builds/{build_id}/slots/"
        self.assertEqual(user.post(path + "head", data={"item_id": weapon}).status_code, 400)
        self.assertEqual(user.post(path + "right_1", data={"item_id": weapon, "upgrade_level": "5"}).status_code, 303)
        self.assertEqual(user.delete(f"/api/characters/{character_id}", json={"confirm": True}).status_code, 200)
        with engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT count(*) FROM builds").scalar_one(), 0)
            self.assertEqual(connection.exec_driver_sql("SELECT count(*) FROM equipment_assignments").scalar_one(), 0)
            events = set(connection.exec_driver_sql("SELECT event_type FROM activity_events").scalars())
        self.assertIn("character_delete", events)
        self.assertIn("registration", events)
        with app.app_context():
            db.engine.dispose()
