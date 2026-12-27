"""A failed save must say so, change nothing and never show a success message."""

import unittest
from unittest.mock import patch

from boss_fixture import BossFixture
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from backend.extensions import db
from backend.models import Character, User
from backend.models.account import Activity, LoginSession
from backend.models.boss import BossAssessment, BossEncounter
from backend.models.character import ActiveCharacter
from backend.models.equipment import Build, EquipmentAssignment

FIGHT = dict(attempts=3, result="not_defeated", fought_on="2026-12-01", note="")
HTML = {"Accept": "text/html"}


class SaveErrors(BossFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.form("/equipment/builds", name="First")
        self.form("/equipment/builds/1/slots/right_1", item_id=self.sword)
        self.form(f"/bosses/{self.boss}/records", character_id=self.character, **FIGHT)

    def saved(self, *models):
        models = models or (Build, EquipmentAssignment, BossEncounter, BossAssessment, Activity)
        with self.app.app_context():
            return [[tuple(row) for row in db.session.execute(db.select(model.__table__))]
                    for model in models]

    def failing(self, method="commit"):
        # The message stands for private text that a real database error can contain.
        return patch.object(db.session, method, side_effect=OperationalError("private text", {}, Exception()))

    def test_every_form_reports_a_failed_save_and_changes_nothing(self):
        token = self.client.get("/api/csrf").json["csrf_token"]
        forms = [
            ("/equipment/builds", {"name": "Second"}),
            ("/equipment/builds/1", {"action": "rename", "name": "Renamed"}),
            ("/equipment/builds/1", {"action": "duplicate"}),
            ("/equipment/builds/1", {"action": "delete", "confirm": "yes"}),
            ("/equipment/builds/1/slots/right_1", {"action": "remove"}),
            ("/equipment/builds/1/talisman-slots", {"slots": "2"}),
            (f"/bosses/{self.boss}/records", {"character_id": self.character} | FIGHT),
            ("/bosses/records/1", {"action": "edit"} | FIGHT | {"attempts": 9}),
            ("/bosses/records/1", {"action": "delete", "confirm": "yes"}),
        ]
        self.client.get("/equipment")  # Shows and clears the messages of the setup.
        before = self.saved()
        for address, data in forms:
            with self.subTest(address=address, data=data):
                with self.failing(), self.assertLogs(self.app.logger, "ERROR") as log:
                    response = self.client.post(address, data=data | {"_csrf": token}, headers=HTML)
                page = response.get_data(as_text=True)
                self.assertEqual(response.status_code, 503)
                self.assertIn("Your change was not saved", page)
                self.assertNotIn("private text", page + "".join(log.output))
                self.assertEqual(self.saved(), before)
        # No success message waits for the next page.
        with self.client.session_transaction() as session:
            self.assertNotIn("_flashes", session)

    def test_the_page_works_without_the_database(self):
        with self.failing("execute"), self.failing("scalar"), self.failing("get"), self.assertLogs(self.app.logger, "ERROR"):
            page = self.client.get("/dashboard", headers=HTML)
        self.assertEqual(page.status_code, 503)
        self.assertIn("RuneMind is not available", page.get_data(as_text=True))

    def test_programs_get_the_message_as_json(self):
        with self.failing(), self.assertLogs(self.app.logger, "ERROR"):
            response = self.client.post("/api/settings/username", json={"username": "Renamed"})
        self.assertEqual((response.status_code, response.json["error"]), (503, "Your change was not saved. Please try again."))

    def test_nothing_is_saved_without_its_history_entry(self):
        """docs/audit-history.md promises this: the action and its entry are saved together or not at all."""
        def broken(*_):
            raise OperationalError("private text", {}, Exception())

        actions = [
            ("post", "/api/settings/username", {"username": "Renamed"}),
            ("post", "/api/settings/password", {"current_password": "Fixture123!", "password": "Updated456!", "confirm_password": "Updated456!"}),
            ("put", "/api/characters/active", {"character_id": self.character}),
            ("delete", f"/api/characters/{self.character}", {"confirm": True}),
            ("post", "/api/logout", {}),
        ]
        visitor = self.app.test_client()
        sign_in = {"username": "Tarnished", "password": "Fixture123!"}
        before = self.saved(User, Character, ActiveCharacter, LoginSession, Activity)
        event.listen(Activity, "before_insert", broken)
        try:
            with self.assertLogs(self.app.logger, "ERROR") as log:
                for method, address, data in actions:
                    with self.subTest(address=address):
                        self.assertEqual(getattr(self.client, method)(address, json=data).status_code, 503)
                self.assertEqual(visitor.post("/api/login", json=sign_in).status_code, 503)
        finally:
            event.remove(Activity, "before_insert", broken)
        self.assertNotIn("private text", "".join(log.output))
        self.assertEqual(self.saved(User, Character, ActiveCharacter, LoginSession, Activity), before)
        self.assertEqual(self.client.get("/api/profile").status_code, 200)
        self.assertEqual(visitor.get("/api/profile").status_code, 401)


if __name__ == "__main__":
    unittest.main()
