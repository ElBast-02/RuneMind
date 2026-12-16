import unittest
from types import SimpleNamespace

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError

from backend.models.character import CHARACTER_ATTRIBUTES
from backend.services.equipment import upgrade_valid


class UpgradeBoundaries(unittest.TestCase):
    def test_reviewed_maximum(self):
        item = SimpleNamespace(category="weapon", reinforcement="standard", stats={"upgrade_max": 5})
        for value in (None, 0, 5):
            self.assertTrue(upgrade_valid(item, value))
        for value in (-1, 6, False, 1.2, "2"):
            self.assertFalse(upgrade_valid(item, value))
        for limit in (None, -1, True, "5", 256):
            item.stats["upgrade_max"] = limit
            self.assertFalse(upgrade_valid(item, 0))
        item.stats["upgrade_max"] = 5
        item.reinforcement = "none"
        self.assertFalse(upgrade_valid(item, 1))
        item.category = "head"
        item.reinforcement = None
        self.assertFalse(upgrade_valid(item, 1))


class SQLiteAttributeMigration(unittest.TestCase):
    def test_all_constraints_and_downgrade(self):
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        config = Config("alembic.ini")
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0010_character_attributes")
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO users (id, username, email, password_hash) VALUES (1,'fixture','fixture@example.invalid','fixture')"
            )
            connection.exec_driver_sql(
                "INSERT INTO characters (id, user_id, name, vigor, strength, dexterity) VALUES (1,1,'fixture',10,10,10)"
            )
        for field in CHARACTER_ATTRIBUTES:
            for value in (1, 99, 0, 100):
                with self.subTest(field=field, value=value):
                    statement = f"UPDATE characters SET {field}=? WHERE id=1"
                    if 1 <= value <= 99:
                        with engine.begin() as connection:
                            connection.exec_driver_sql(statement, (value,))
                    else:
                        with self.assertRaises(IntegrityError), engine.begin() as connection:
                            connection.exec_driver_sql(statement, (value,))
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0009_login_sessions")
        self.assertFalse(any(check["name"].endswith("_range")
                             for check in inspect(engine).get_check_constraints("characters")))
