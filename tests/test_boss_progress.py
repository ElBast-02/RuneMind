import unittest
from datetime import date
from types import SimpleNamespace

from boss_fixture import BossFixture

from backend.extensions import db
from backend.models import User
from backend.models.account import Activity
from backend.models.boss import BossEncounter
from backend.services.boss_progress import boss_progress, progress_by_boss, progress_totals, validated_record

TODAY = date(2026, 12, 21)


def fight(attempts, defeated, day, boss_id=1):
    return SimpleNamespace(boss_id=boss_id, attempts=attempts, defeated=defeated, fought_on=date(2026, 12, day))


class ProgressRules(unittest.TestCase):
    def test_status_attempts_and_dates_come_from_the_records(self):
        self.assertEqual(boss_progress([]), {"status": "Not Attempted", "attempts": 0, "first_win": None, "last_fought": None})
        self.assertEqual(boss_progress([fight(3, False, 4), fight(5, False, 9)]),
                         {"status": "In Progress", "attempts": 8, "first_win": None, "last_fought": date(2026, 12, 9)})
        # A later loss does not undo the first win, whatever order the rows arrive in.
        self.assertEqual(boss_progress([fight(1, False, 12), fight(1, True, 10), fight(4, True, 6)]),
                         {"status": "Defeated", "attempts": 6, "first_win": date(2026, 12, 6), "last_fought": date(2026, 12, 12)})

    def test_totals_count_every_listed_boss_once(self):
        progress = progress_by_boss([1, 2, 3], [fight(2, True, 1), fight(3, False, 1, 2), fight(9, True, 1, 99)])
        self.assertEqual(progress_totals(progress), {"Defeated": 1, "In Progress": 1, "Not Attempted": 1,
                                                     "bosses": 3, "attempts": 5})

    def test_record_validation(self):
        good = {"attempts": "4", "result": "defeated", "fought_on": "2026-12-20", "note": " close "}
        values, error = validated_record(good, TODAY)
        self.assertIsNone(error)
        self.assertEqual(values, {"attempts": 4, "defeated": True, "fought_on": date(2026, 12, 20), "note": "close"})
        self.assertIsNone(validated_record(good | {"note": " "}, TODAY)[0]["note"])
        self.assertIsNone(validated_record(good | {"fought_on": "2026-12-22"}, TODAY)[1])
        for change in ({"attempts": "0"}, {"attempts": "1000"}, {"attempts": "-1"}, {"attempts": "1.5"}, {"attempts": ""},
                       {"result": "maybe"}, {"fought_on": "2026-12-23"}, {"fought_on": "2022-02-24"},
                       {"fought_on": "yesterday"}, {"note": "x" * 301}):
            self.assertIsNotNone(validated_record(good | change, TODAY)[1], change)


class BossPages(BossFixture, unittest.TestCase):
    def record(self, **changes):
        data = dict(character_id=self.character, attempts=3, result="not_defeated", fought_on="2026-12-01", note="")
        return self.form(f"/bosses/{self.boss}/records", **data | changes)

    def test_pages_need_a_login_and_the_equipment_feature(self):
        self.assertEqual(self.app.test_client().get("/bosses").status_code, 401)
        self.assertIn("Glass Knight", self.page("/bosses"))
        self.app.config["EQUIPMENT_ENABLED"] = False
        self.assertEqual(self.client.get("/bosses").status_code, 404)

    def test_a_record_can_be_added_corrected_and_deleted(self):
        self.assertIn("Not Attempted", self.page(f"/bosses/{self.boss}"))
        self.assertEqual(self.record(note="<b>meteor</b>").status_code, 303)
        page = self.page(f"/bosses/{self.boss}")
        self.assertIn("In Progress", page)
        self.assertIn("3 attempts in total", page)
        self.assertIn("&lt;b&gt;meteor&lt;/b&gt;", page)
        self.form("/bosses/records/1", action="edit", attempts=4, result="defeated", fought_on="2026-12-03", note="")
        page = self.page(f"/bosses/{self.boss}")
        self.assertIn("first win <time datetime=\"2026-12-03\">3 Dec 2026", page)
        self.assertEqual(self.form("/bosses/records/1", action="delete").status_code, 400)
        self.assertEqual(self.form("/bosses/records/1", action="delete", confirm="yes").status_code, 303)
        self.assertIn("No fights recorded", self.page(f"/bosses/{self.boss}"))
        with self.app.app_context():
            events = [row.event_type for row in Activity.query.filter(Activity.event_type.startswith("boss"))]
        self.assertEqual(events, ["boss_record_create", "boss_record_edit", "boss_record_delete"])

    def test_records_are_labelled_and_the_data_notice_is_true(self):
        page = self.page(f"/bosses/{self.boss}")
        self.assertIn("About your fight records.", page)
        self.assertNotIn(">Self-reported</span>", page)
        self.record(note="private note")
        self.assertIn(">Self-reported</span> 3 attempts in total", self.page(f"/bosses/{self.boss}"))
        # The notice promises that administrators see the event but not its content.
        with self.app.app_context():
            User.query.filter_by(username="Stranger").one().role = "admin"
            db.session.commit()
        self.login("Stranger")
        history = self.page("/admin?event=boss_record_create")
        self.assertIn("Tarnished", history)
        self.assertNotIn("private note", history)

    def test_bad_input_saves_nothing(self):
        self.record(attempts=0)
        self.assertIn("Attempts must be a whole number", self.page(f"/bosses/{self.boss}"))
        self.assertEqual(self.client.post(f"/bosses/{self.boss}/records", data={"attempts": 1}, headers={}).status_code, 400)
        self.assertEqual(self.form(f"/bosses/{self.sword}/records", character_id=self.character).status_code, 404)
        self.assertEqual(self.form("/bosses/99999999999/records").status_code, 404)
        with self.app.app_context():
            self.assertEqual(BossEncounter.query.count(), 0)

    def test_each_character_has_separate_progress(self):
        self.record(result="defeated")
        self.activate(self.second)
        page = self.page("/bosses")
        self.assertIn("<strong>0</strong><span>Defeated</span>", page)
        # A form opened for the first character must not add to the second one.
        self.record()
        self.assertIn("active character changed", self.page(f"/bosses/{self.boss}"))
        with self.app.app_context():
            self.assertEqual([row.character_id for row in db.session.query(BossEncounter)], [self.character])

    def test_dashboard_totals_follow_the_active_character(self):
        def shown():
            return self.page("/dashboard").split("data-boss-preview", 1)[1].split("<template", 1)[0]

        self.assertIn("No fights recorded yet", shown())
        self.record(result="defeated")
        self.assertIn("<strong>1</strong><span>Defeated</span>", shown())
        self.assertIn("<strong>3</strong><span>Total attempts</span>", shown())
        self.assertIn("1 of 2 bosses defeated", shown())
        self.activate(self.second)
        self.assertIn("<strong>0</strong><span>Defeated</span>", shown())

    def test_other_players_cannot_see_or_change_a_record(self):
        self.record(note="private note")
        self.login("Stranger")
        self.assertNotIn("private note", self.page(f"/bosses/{self.boss}"))
        self.assertEqual(self.form("/bosses/records/1", action="delete", confirm="yes").status_code, 404)
        with self.app.app_context():
            self.assertEqual(BossEncounter.query.count(), 1)

    def test_list_filters(self):
        self.record()
        page = self.page("/bosses?status=in-progress")
        self.assertIn("Glass Knight", page)
        self.assertNotIn("Paper Dragon", page)
        self.assertIn("<strong>1</strong><span>Not Attempted</span>", page)
        self.assertNotIn("Paper Dragon", self.page("/bosses?q=test+hall"))
        self.assertIn("No bosses match", self.page("/bosses?q=nobody"))

    def test_hidden_catalog_hides_its_bosses(self):
        self.app.config["CATALOG_TEST_FIXTURES"] = False
        self.assertNotIn("Glass Knight", self.page("/bosses"))
        self.assertEqual(self.client.get(f"/bosses/{self.boss}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
