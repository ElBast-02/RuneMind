"""The demo must start from this repository alone. CI requires the PostgreSQL part."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from backend.config import PROJECT_ROOT
from backend.local_demo import CATALOG, DATABASE, prepare_demo
from backend.models import User
from backend.extensions import db
from backend.research_catalog import safe_database_url
from backend.task3a_dev import development_app, line_ending_digests

DATABASE_URL = os.environ.get("RUNEMIND_DEMO_DATABASE_URL")


class DemoTarget(unittest.TestCase):
    def test_the_demo_uses_its_own_local_database(self):
        main = make_url("postgresql+psycopg://localhost/runemind")
        self.assertEqual(safe_database_url(DATABASE, main).database, "runemind_test_task5j_demo")
        with self.assertRaises(ValueError):
            safe_database_url(DATABASE, make_url("postgresql+psycopg://db.example/runemind"))

    def test_the_main_database_is_refused_before_any_change(self):
        with patch("backend.local_demo.create_database"), patch("backend.task3b_import.write_catalog") as write:
            with self.assertRaises(ValueError):
                prepare_demo(make_url("postgresql+psycopg://localhost/runemind"))
        write.assert_not_called()


class FixtureChecksums(unittest.TestCase):
    """The register in docs/data-provenance.md gives one checksum for Linux and Windows, and keeps the original one."""

    def test_the_register_matches_every_fixture(self):
        register = (PROJECT_ROOT / "docs/data-provenance.md").read_text(encoding="utf-8")
        for path in sorted(CATALOG.parent.glob("*.json")):
            with self.subTest(file=path.name):
                line = next(line for line in register.splitlines() if line.startswith(f"| `{path.name}` |"))
                current, original = re.findall(r"`([0-9a-f]{64})`", line)
                linux = path.read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(current, hashlib.sha256(linux).hexdigest())
                self.assertIn(original, line_ending_digests(path))

    def test_git_saves_every_fixture_with_the_same_line_endings(self):
        for path in CATALOG.parent.glob("*.json"):
            answer = subprocess.run(["git", "check-attr", "eol", "--", str(path)], cwd=PROJECT_ROOT,
                                    capture_output=True, text=True, check=True)
            self.assertTrue(answer.stdout.strip().endswith("eol: lf"), answer.stdout)

    def test_changed_content_has_another_checksum(self):
        with tempfile.TemporaryDirectory() as folder:
            changed = Path(folder) / "changed.json"
            changed.write_bytes(CATALOG.read_bytes().replace(b"Copper", b"Silver", 1))
            self.assertFalse(line_ending_digests(changed) & line_ending_digests(CATALOG))


@unittest.skipUnless(DATABASE_URL, "set RUNEMIND_DEMO_DATABASE_URL to prepare the demo database")
class DemoWebsite(unittest.TestCase):
    def test_a_missing_database_becomes_a_working_website(self):
        url = make_url(DATABASE_URL)
        self.assertEqual(prepare_demo(url), 23)
        self.assertEqual(prepare_demo(url), 23)
        engine = create_engine(url)
        self.addCleanup(engine.dispose)
        with engine.connect() as connection:
            self.assertEqual(connection.scalar(text("SELECT count(*) FROM catalog_items")), 23)

        app = development_app(url, 5100, 1125)
        with app.app_context():
            self.addCleanup(db.engine.dispose)
            if not User.query.filter_by(username="Demo").first():
                user = User(username="Demo", email="demo@example.invalid", verification_status="verified")
                user.set_password("DemoFixture123!")
                db.session.add(user)
                db.session.commit()
        client = app.test_client()
        token = client.get("/api/csrf").json["csrf_token"]
        login = client.post("/api/login", json={"username": "Demo", "password": "DemoFixture123!"},
                            headers={"X-CSRF-Token": token})
        self.assertEqual(login.status_code, 200)
        page = client.get("/bosses").get_data(as_text=True)
        self.assertIn("Fictional Null Warden", page)
        self.assertIn("not Elden Ring data", page)

    def test_a_demo_loaded_with_other_line_endings_still_opens(self):
        url = make_url(DATABASE_URL)
        prepare_demo(url)
        engine = create_engine(url)
        self.addCleanup(engine.dispose)
        now = hashlib.sha256(CATALOG.read_bytes()).hexdigest()
        other = (line_ending_digests(CATALOG) - {now}).pop()

        def store(digest):
            with engine.begin() as connection:
                connection.execute(text("UPDATE catalog_sources SET digest = :digest"), {"digest": digest})

        self.addCleanup(store, now)
        store(other)
        self.assertEqual(prepare_demo(url), 23)
        with tempfile.TemporaryDirectory() as folder:
            data = json.loads(CATALOG.read_bytes())
            data["items"][0]["stats"]["weight"] += 1
            changed = Path(folder) / "changed.json"
            changed.write_text(json.dumps(data), encoding="utf-8")
            with patch("backend.local_demo.CATALOG", changed), self.assertRaises(ValueError):
                prepare_demo(url)
        store("0" * 64)
        with self.assertRaises(ValueError):
            prepare_demo(url)


if __name__ == "__main__":
    unittest.main()
