"""The demo must start from this repository alone. CI requires the PostgreSQL part."""

import os
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from backend.local_demo import DATABASE, prepare_demo
from backend.models import User
from backend.extensions import db
from backend.research_catalog import safe_database_url
from backend.task3a_dev import development_app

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


if __name__ == "__main__":
    unittest.main()
