"""Load a made-up private catalog into PostgreSQL. CI requires this test."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from test_research_catalog import write_research

from backend import research_catalog
from backend.import_equipment import write_catalog

DATABASE_URL = os.environ.get("RUNEMIND_RESEARCH_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "set RUNEMIND_RESEARCH_DATABASE_URL to run the private catalog import")
class ResearchImport(unittest.TestCase):
    def test_import_repeats_safely_and_keeps_kinds_apart(self):
        url = make_url(DATABASE_URL)
        self.assertRegex(url.database, r"^runemind_test_[a-z0-9_]+$")
        with tempfile.TemporaryDirectory() as folder:
            catalog = research_catalog.build_catalog(folder, write_research(folder))
            with patch.object(research_catalog, "build_catalog", return_value=catalog):
                self.assertEqual(research_catalog.prepare_database(url, folder), len(catalog[1]))
                before = self.items(url)
                self.assertEqual(research_catalog.prepare_database(url, folder), len(catalog[1]))
                self.assertEqual(self.items(url), before)
        engine = create_engine(url)
        self.addCleanup(engine.dispose)
        with engine.connect() as connection:
            self.assertEqual(connection.scalar(text("SELECT availability FROM catalog_sources")), "research")
        source, rows, digest = catalog
        with self.assertRaisesRegex(ValueError, "different bytes"), engine.begin() as connection:
            write_catalog(connection, (source, rows, "0" * 64), mode="research")
        with self.assertRaisesRegex(ValueError, "reconciliation"), engine.begin() as connection:
            write_catalog(connection, (source | {"revision": "made-up"}, rows, digest), fixture=True)

    def test_the_main_import_makes_a_backup_and_leaves_other_records_alone(self):
        url = make_url(DATABASE_URL)
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            catalog = research_catalog.build_catalog(folder, write_research(folder))
            with patch.object(research_catalog, "build_catalog", return_value=catalog):
                research_catalog.prepare_database(url, folder)
                count, records = research_catalog.load_main(url, folder, folder)
                self.assertEqual((count, len(list(Path(folder).glob("*.dump")))), (len(catalog[1]), 1))
                self.assertIn("users", records)
                self.assertNotIn("catalog_items", records)

                def damaging_write(connection, snapshot, mode):
                    connection.execute(text("INSERT INTO auth_rate_limits VALUES ('fixture', 1, 1)"))

                with patch.object(research_catalog, "write_catalog", damaging_write):
                    with self.assertRaisesRegex(ValueError, "undone"):
                        research_catalog.load_main(url, folder, folder)
                self.assertEqual(research_catalog.load_main(url, folder, folder), (len(catalog[1]), records))

    def items(self, url):
        engine = create_engine(url)
        try:
            with engine.connect() as connection:
                return connection.execute(text("SELECT id, name, stats::text FROM catalog_items ORDER BY id")).all()
        finally:
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
