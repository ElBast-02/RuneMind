import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from werkzeug.security import generate_password_hash

from backend.app import create_app

ROOT = Path(__file__).resolve().parents[1]


class MigrationTests(unittest.TestCase):
    def test_existing_rows_and_legacy_login_are_preserved(self):
        with TemporaryDirectory() as directory:
            url = URL.create("sqlite", database=str(Path(directory) / "runemind-test.db"))
            engine = create_engine(url)
            config = Config(str(ROOT / "alembic.ini"))
            with engine.connect() as connection:
                config.attributes["connection"] = connection
                command.upgrade(config, "0001_baseline")
            password_hash = generate_password_hash("oldpassword")
            with engine.begin() as connection:
                connection.exec_driver_sql(
                    "INSERT INTO users (id, username, email, password_hash) VALUES (?, ?, ?, ?)",
                    (7, "LegacyUser", "legacy@example.invalid", password_hash),
                )
                connection.exec_driver_sql(
                    "INSERT INTO characters (id, user_id, name, vigor, strength, dexterity) "
                    "VALUES (6, 7, 'Legacy Character', 20, 25, 30)"
                )
                previous = connection.exec_driver_sql("SELECT * FROM characters").all()
            with engine.connect() as connection:
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
            with engine.connect() as connection:
                user = connection.exec_driver_sql(
                    "SELECT id, password_hash, verification_status FROM users"
                ).one()
                self.assertEqual(user, (7, password_hash, "legacy"))
                self.assertEqual(connection.exec_driver_sql(
                    "SELECT role, session_version, created_at FROM users"
                ).one(), ("user", 0, None))
                current = connection.exec_driver_sql("SELECT * FROM characters").all()
                self.assertEqual([row[:-4] for row in current], previous)
                self.assertEqual(current[0][-4:], (None, None, None, None))
                self.assertEqual(connection.exec_driver_sql("SELECT COUNT(*) FROM active_characters").scalar(), 0)
            engine.dispose()

            app = create_app({
                "TESTING": True, "SECRET_KEY": "test-only", "SQLALCHEMY_DATABASE_URI": url,
                "CREATE_TEST_SCHEMA": False,
            })
            client = app.test_client()
            token = client.get("/api/csrf").json["csrf_token"]
            response = client.post("/api/login", json={
                "username": "LegacyUser", "password": "oldpassword"
            }, headers={"X-CSRF-Token": token})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(client.get("/api/characters").json["characters"][0]["id"], 6)
            with app.app_context():
                app.extensions["sqlalchemy"].engine.dispose()
