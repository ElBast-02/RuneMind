"""Run the main database upgrade on a made-up database. CI requires this test."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from backend import upgrade_main
from backend.config import PROJECT_ROOT

DATABASE_URL = os.environ.get("RUNEMIND_UPGRADE_DATABASE_URL")
START, HEAD = "0009_login_sessions", "0013_character_runes"


class UpgradeRules(unittest.TestCase):
    def test_a_backup_never_lands_in_the_project(self):
        with self.assertRaisesRegex(ValueError, "outside the project"):
            upgrade_main.back_up(make_url("postgresql://localhost/runemind"), PROJECT_ROOT / "backups")

    def test_only_the_local_main_database_is_accepted(self):
        for address in ("postgresql://localhost/other", "postgresql://example.invalid/runemind"):
            with (patch.object(upgrade_main, "get_database_url", return_value=make_url(address)),
                  patch("sys.argv", ["upgrade_main"]), patch("sys.stderr"), patch.object(upgrade_main, "upgrade_main") as work):
                self.assertRaises(SystemExit, upgrade_main.main)
                work.assert_not_called()


@unittest.skipUnless(DATABASE_URL, "set RUNEMIND_UPGRADE_DATABASE_URL to rehearse the main upgrade")
class UpgradeMadeUpDatabase(unittest.TestCase):
    def setUp(self):
        self.url = make_url(DATABASE_URL)
        self.assertRegex(self.url.database, r"^runemind_test_[a-z0-9_]+$")
        self.engine = create_engine(self.url)
        self.addCleanup(self.engine.dispose)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        with self.engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))
            config = upgrade_main.alembic_config()
            config.attributes["connection"] = connection
            command.upgrade(config, START)
            connection.execute(text(
                "INSERT INTO users (username, email, password_hash) VALUES ('Fixture', 'fixture@example.invalid', 'hash')"))
            connection.execute(text("INSERT INTO characters (user_id, name, vigor, strength, dexterity) VALUES (1, 'Éowyn', 10, 10, 10)"))
            connection.execute(text("INSERT INTO active_characters VALUES (1, 1)"))

    def run_upgrade(self, **options):
        output = io.StringIO()
        with redirect_stdout(output):
            upgrade_main.upgrade_main(self.url, self.folder, **options)
        return output.getvalue()

    def state(self):
        with self.engine.connect() as connection:
            tables = ("users", "characters", "active_characters")
            # An upgrade may add columns, so later checks read the columns that were there first.
            self.first = getattr(self, "first", None) or upgrade_main.record_fingerprints(connection, tables)
            return upgrade_main.revision_of(connection), upgrade_main.record_fingerprints(connection, like=self.first)

    def test_rehearsal_reads_only_and_apply_keeps_every_record(self):
        _, records = self.state()
        self.assertIn("was not changed", self.run_upgrade())
        self.assertEqual(self.state(), (START, records))
        self.assertEqual(len(list(self.folder.glob("*.dump"))), 1)
        self.assertIn("characters: 1", self.run_upgrade(apply=True))
        self.assertEqual(self.state(), (HEAD, records))
        self.assertIn("Nothing to do", self.run_upgrade(apply=True))
        with self.engine.connect() as connection:
            copies = connection.scalar(text("SELECT count(*) FROM pg_database WHERE datname LIKE 'runemind_test_restore_%'"))
        self.assertEqual(copies, 0)

    def test_a_changed_record_undoes_the_upgrade(self):
        before = self.state()

        def damaging_upgrade(config, revision):
            config.attributes["connection"].execute(text("UPDATE characters SET vigor = 99"))

        with self.engine.connect() as connection, patch.object(upgrade_main.command, "upgrade", damaging_upgrade):
            with self.assertRaisesRegex(ValueError, "undone"), connection.begin():
                upgrade_main.upgrade_and_compare(connection)
        self.assertEqual(self.state(), before)


if __name__ == "__main__":
    unittest.main()
