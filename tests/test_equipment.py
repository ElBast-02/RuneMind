import unittest

from auth_fixture import AuthFixture

from backend.extensions import db
from backend.models import Character, User
from backend.models.account import Activity
from backend.models.character import ActiveCharacter
from backend.models.equipment import (
    CATEGORIES, SLOT_CATEGORIES, Build, CatalogItem, CatalogSource, EquipmentAssignment, ItemCategory, SlotCategory,
)


class EquipmentTests(AuthFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.app.config["EQUIPMENT_ENABLED"] = True
        self.app.config["CATALOG_TEST_FIXTURES"] = True
        with self.app.app_context():
            user = User(username="Smith", email="smith@example.invalid", verification_status="legacy")
            user.set_password("Fixture123!")
            db.session.add(user)
            db.session.flush()
            character = Character(user_id=user.id, name="Smith", vigor=10, strength=10, dexterity=10)
            db.session.add(character)
            db.session.flush()
            db.session.add(ActiveCharacter(user_id=user.id, character_id=character.id))
            db.session.add_all(ItemCategory(code=code, name=name) for code, name in CATEGORIES.items())
            db.session.add(CatalogSource(revision="test", url="https://example.invalid", digest="a" * 64, availability="fixture"))
            db.session.flush()
            db.session.add_all(SlotCategory(slot=slot, category=category)
                               for slot, categories in SLOT_CATEGORIES.items() for category in categories)
            sword = CatalogItem(category="weapon", name="Sword Fixture", game_id=10, source_revision="test",
                                stats={"weight": 12, "upgrade_max": 5, "requirements": {"strength": 14}})
            helm = CatalogItem(category="head", name="Helm Fixture", game_id=11, source_revision="test")
            talisman = CatalogItem(category="talisman", name="Talisman Fixture", game_id=12, source_revision="test")
            db.session.add_all([sword, helm, talisman])
            db.session.flush()
            self.sword, self.helm, self.talisman = sword.id, helm.id, talisman.id
            db.session.commit()

    def login(self, client=None):
        response = (client or self.client).post("/api/login", json={"username": "Smith", "password": "Fixture123!"})
        self.assertEqual(response.status_code, 200)

    def form(self, url, **data):
        data["_csrf"] = self.client.get("/api/csrf").json["csrf_token"]
        return self.client.post(url, data=data)

    def test_protection_and_release_flag(self):
        self.assertEqual(self.client.get("/equipment").status_code, 401)
        self.login()
        self.assertEqual(self.client.get("/equipment").status_code, 200)
        self.app.config["EQUIPMENT_ENABLED"] = False
        self.assertEqual(self.client.get("/equipment").status_code, 404)
        self.assertEqual(self.client.get("/equipment/catalog").status_code, 404)

    def test_build_limits_edit_duplicate_and_delete(self):
        self.login()
        self.assertEqual(self.client.post("/equipment/builds", data={"name": "No CSRF"}, headers={}).status_code, 400)
        self.assertEqual(self.form("/equipment/builds", name="First").location, "/equipment/builds/1")
        self.assertEqual(self.form("/equipment/builds/1/slots/right_1", item_id=self.sword).status_code, 303)
        self.assertEqual(self.form("/equipment/builds/1", action="duplicate").location, "/equipment/builds/2")
        self.assertIn(b"Sword Fixture", self.client.get("/equipment/builds/2").data)
        self.form("/equipment/builds/2", action="rename", name="Renamed", focus="Strength")
        self.assertIn(b"Renamed", self.client.get("/equipment?q=Strength").data)
        for index in range(3):
            self.form("/equipment/builds", name=f"Extra {index}")
        self.form("/equipment/builds", name="Over limit")
        with self.app.app_context():
            self.assertEqual(Build.query.count(), 5)
        self.assertEqual(self.form("/equipment/builds/2", action="delete").status_code, 400)
        self.assertEqual(self.form("/equipment/builds/2", action="delete", confirm="yes").status_code, 303)
        with self.app.app_context():
            self.assertEqual(Build.query.count(), 4)
            self.assertIsNone(db.session.get(EquipmentAssignment, (2, "right_1")))
        self.form("/equipment/builds", name="Reused slot")
        with self.app.app_context():
            self.assertEqual(Build.query.count(), 5)

    def test_catalog_and_owned_slot_assignment(self):
        self.login()
        self.form("/equipment/builds", name="First")
        page = self.client.get("/equipment/catalog?build=1&slot=right_1")
        self.assertIn(b"Sword Fixture", page.data)
        self.assertNotIn(b"Helm Fixture", page.data)
        self.assertEqual(self.form("/equipment/builds/1/slots/right_1", item_id=self.helm).status_code, 400)
        self.assertEqual(self.form("/equipment/builds/1/slots/right_1", item_id=self.sword).status_code, 303)
        detail = self.client.get("/equipment/builds/1").data
        self.assertIn(b"Sword Fixture", detail)
        self.assertIn(b"Strength 10 / 14 required", detail)
        self.assertEqual(self.form("/equipment/builds/1/slots/right_1", action="upgrade", upgrade_level=6).status_code, 400)
        self.assertEqual(self.form("/equipment/builds/1/slots/right_1", action="upgrade", upgrade_level=5).status_code, 303)
        self.assertIn(b"+5", self.client.get("/equipment/builds/1").data)
        self.app.config["CATALOG_TEST_FIXTURES"] = False
        self.assertNotIn(b"Sword Fixture", self.client.get("/equipment/catalog").data)
        self.assertNotIn(b"Sword Fixture", self.client.get("/equipment/builds/1").data)
        self.assertEqual(self.form("/equipment/builds/1/slots/right_1", item_id=self.sword).status_code, 400)
        self.app.config["CATALOG_TEST_FIXTURES"] = True
        self.assertEqual(self.form("/equipment/builds/1/slots/right_1", action="remove").status_code, 303)
        self.assertNotIn(b"Sword Fixture", self.client.get("/equipment/builds/1").data)
        with self.app.app_context():
            other = User(username="Other", email="other@example.invalid", verification_status="legacy")
            other.set_password("Fixture123!")
            db.session.add(other)
            db.session.commit()
        self.client.post("/api/login", json={"username": "Other", "password": "Fixture123!"})
        self.assertEqual(self.client.get("/equipment/builds/1").status_code, 404)
        self.assertEqual(self.client.get("/equipment/catalog?build=1&slot=right_1").status_code, 404)
        self.assertEqual(self.form("/equipment/builds/1/slots/right_1", item_id=self.sword).status_code, 404)
        self.assertEqual(self.form("/equipment/builds/1", action="delete", confirm="yes").status_code, 404)

    def test_pages_show_what_runemind_works_out(self):
        self.login()
        self.form("/equipment/builds", name="First build")
        self.form("/equipment/builds/1/slots/right_1", item_id=self.sword)
        for path, texts in {
            "/equipment": ('aria-label="Playstyle"', "Against", 'class="notice-menu"', 'href="/guides"'),
            "/equipment/builds/1": ("Against", "Overall Rating", "How grades work"),
            "/characters": ('aria-label="Playstyle"', "build that fights up close with Sword Fixture"),
        }.items():
            page = self.client.get(path).get_data(as_text=True)
            for text in texts:
                self.assertIn(text, page)

    def test_characters_page_sums_up_the_first_build_of_its_owner_only(self):
        self.login()
        self.assertIn("No build saved yet.", self.client.get("/characters").get_data(as_text=True))
        self.form("/equipment/builds", name="First build", focus="Quick strikes")
        self.form("/equipment/builds/1/slots/right_1", item_id=self.sword)
        self.form("/equipment/builds/1/slots/head", item_id=self.helm)
        self.form("/equipment/builds", name="Second build")
        page = self.client.get("/characters").get_data(as_text=True)
        for text in ("First build", "Quick strikes", "Sword Fixture", "Empty", "1 equipped", "0 equipped"):
            self.assertIn(text, page)
        # The bell in the header may still name the player's other builds.
        self.assertNotIn("Second build", page.split('id="main"')[1])

        with self.app.app_context():
            stranger = User(username="Stranger", email="stranger@example.invalid", verification_status="legacy")
            stranger.set_password("Fixture123!")
            db.session.add(stranger)
            db.session.flush()
            db.session.add(Character(user_id=stranger.id, name="Stranger", vigor=10, strength=10, dexterity=10))
            db.session.commit()
        other = self.app.test_client()
        other.post("/api/login", json={"username": "Stranger", "password": "Fixture123!"})
        for path in ("/characters", "/characters?selected=1"):
            page = other.get(path).get_data(as_text=True)
            self.assertNotIn("First build", page)
            self.assertNotIn("Sword Fixture", page)

    def test_home_shows_gameplay_analysis_as_planned(self):
        self.login()
        for available in (True, False):
            self.app.config["EQUIPMENT_ENABLED"] = available
            page = self.client.get("/dashboard").get_data(as_text=True)
            self.assertIn("<strong>Gameplay Analysis</strong><small>Planned. Not available yet.</small>", page)

    def test_add_card_is_shown_until_the_build_limit(self):
        self.login()
        for number in range(5):
            self.assertIn("add-build-card", self.client.get("/equipment").get_data(as_text=True))
            self.form("/equipment/builds", name=f"Build {number}")
        self.assertNotIn("add-build-card", self.client.get("/equipment").get_data(as_text=True))

    def test_empty_pages_link_to_the_next_step(self):
        self.login()
        self.assertIn('href="#create-build"', self.client.get("/equipment").get_data(as_text=True))
        self.assertIn('href="/equipment#create-build"', self.client.get("/equipment/analysis").get_data(as_text=True))
        self.assertIn("Show all items", self.client.get("/equipment/catalog?q=nothing").get_data(as_text=True))
        self.form("/equipment/builds", name="First build")
        self.assertIn("Show all builds", self.client.get("/equipment?q=nothing").get_data(as_text=True))
        with self.app.app_context():
            db.session.query(ActiveCharacter).delete()
            db.session.commit()
        for path in ("/equipment", "/equipment/analysis", "/bosses"):
            self.assertIn("Go to Characters", self.client.get(path).get_data(as_text=True))

    def test_talisman_progression_applies_across_builds(self):
        self.login()
        self.form("/equipment/builds", name="First")
        self.form("/equipment/builds", name="Second")
        self.assertEqual(self.form("/equipment/builds/1/talisman-slots", slots=1).status_code, 303)
        second = "/equipment/builds/2/slots/talisman_2"
        self.assertEqual(self.form(second, item_id=self.talisman).status_code, 400)
        self.form("/equipment/builds/1/talisman-slots", slots=3)
        self.assertEqual(self.form(second, item_id=self.talisman).status_code, 303)
        self.form("/equipment/builds/1/talisman-slots", slots=1)
        self.assertIn(b"Remove talismans in higher slots", self.client.get("/equipment/builds/1").data)
        self.form(second, action="remove")
        self.form("/equipment/builds/1/talisman-slots", slots=1)
        self.assertEqual(self.form(second, item_id=self.talisman).status_code, 400)

    def test_admin_preview_keeps_unreleased_routes_private_and_enforces_ownership(self):
        self.app.config.update(EQUIPMENT_ENABLED=False, EQUIPMENT_PREVIEW_ENABLED=True)
        self.login()
        for route in ("/equipment", "/equipment/catalog", "/equipment/analysis", "/equipment/builds/1/simulation"):
            self.assertEqual(self.client.get(route).status_code, 404)
        dashboard = self.client.get("/dashboard").data
        self.assertIn(b"Coming soon", dashboard)
        self.assertNotIn(b'href="/equipment/analysis"', dashboard)
        with self.app.app_context():
            db.session.query(User).filter_by(username="Smith").one().role = "admin"
            other = User(username="Other", email="other@example.invalid", verification_status="legacy")
            other.set_password("Fixture123!")
            db.session.add(other)
            db.session.flush()
            character = Character(user_id=other.id, name="Other", vigor=10, strength=10, dexterity=10)
            db.session.add(character)
            db.session.flush()
            private_build = Build(character_id=character.id, position=1, name="Other's private build")
            db.session.add(private_build)
            db.session.flush()
            foreign_id = private_build.id
            db.session.commit()
        self.assertEqual(self.client.get("/equipment").status_code, 200)
        self.assertEqual(self.client.get("/equipment/catalog").status_code, 200)
        self.assertIn(b"Build Analysis</h1>", self.client.get("/equipment/analysis").data)
        self.assertEqual(self.client.get(f"/equipment/analysis?build={foreign_id}").status_code, 404)
        self.assertEqual(self.client.get(f"/equipment/builds/{foreign_id}").status_code, 404)
        self.assertEqual(self.client.get(f"/equipment/builds/{foreign_id}/simulation").status_code, 404)
        self.assertEqual(self.form(f"/equipment/builds/{foreign_id}", action="delete", confirm="yes").status_code, 404)

    def test_analysis_recomputes_and_boss_filters_respect_source_visibility(self):
        with self.app.app_context():
            db.session.query(User).filter_by(username="Smith").one().role = "admin"
            sword = db.session.get(CatalogItem, self.sword)
            sword.stats = sword.stats | {"base_damage": {"fire": 30}, "status_buildup": {"blood_loss": 40}}
            db.session.add_all([
                CatalogItem(category="weapon", name="Compatible Fixture", game_id=15, source_revision="test",
                            stats={"weight": 5, "requirements": {"strength": 9}}),
                CatalogItem(category="boss", name="Boss Fixture", game_id=16, source_revision="test",
                            stats={"damage_negation": {"fire": -10}, "status_response": {"blood_loss": "immune"}}),
            ])
            db.session.flush()
            boss_id = db.session.query(CatalogItem).filter_by(name="Boss Fixture").one().id
            db.session.commit()
        self.login()
        self.form("/equipment/builds", name="First")
        self.form("/equipment/builds/1/slots/right_1", item_id=self.sword)
        self.assertIn(b"Meet the attribute requirements of a weapon first", self.client.get("/equipment").data)
        self.assertNotIn(b"Boss Fixture", self.client.get("/equipment/catalog").data)
        self.assertNotIn(b"Boss Fixture", self.client.get("/equipment/analysis?q=unmatched").data)
        analysis = self.client.get(f"/equipment/analysis?build=1&boss={boss_id}").data
        self.assertIn(b"Compatible Fixture", analysis)
        self.assertIn(b"immune to blood loss", analysis)
        self.assertIn(b"-10% resistance to fire damage", analysis)
        with self.app.app_context():
            assignment = db.session.get(EquipmentAssignment, (1, "right_1"))
            self.assertEqual(assignment.item_id, self.sword)
            db.session.query(Character).filter_by(name="Smith").one().strength = 14
            db.session.commit()
        refreshed = self.client.get("/equipment/analysis?build=1").data
        self.assertIn(b"you meet its requirements", refreshed)
        self.assertNotIn(b"unmet base requirements", refreshed)
        self.app.config["CATALOG_TEST_FIXTURES"] = False
        disabled = self.client.get("/equipment/analysis?build=1").data
        self.assertIn(b"Bosses appear here once the item catalog is loaded", disabled)
        self.assertNotIn(b"Sword Fixture", disabled)
        self.assertEqual(self.client.get(f"/equipment/analysis?build=1&boss={boss_id}").status_code, 404)

    def test_simulation_reads_only_owned_visible_records(self):
        with self.app.app_context():
            db.session.query(User).filter_by(username="Smith").one().role = "admin"
            sword = db.session.get(CatalogItem, self.sword)
            sword.stats = sword.stats | {"base_damage": {"physical": 100}}
            boss = CatalogItem(category="boss", name="Synthetic encounter", game_id=22, source_revision="test",
                               stats={"damage_negation": {"physical": 20}, "health": 200})
            db.session.add(boss)
            db.session.flush()
            boss_id = boss.id
            db.session.commit()
        self.login()
        self.form("/equipment/builds", name="Simulation fixture")
        self.form("/equipment/builds/1/slots/right_1", item_id=self.sword)
        path = f"/equipment/builds/1/simulation?boss={boss_id}"
        response = self.client.get(path + "&run=1&trials=2&duration=5&hit_chance=1&regeneration=15.5")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Damage per second", response.data)
        self.assertIn(b"combat-chart", response.data)
        self.assertIn(b"How this is calculated", response.data)
        self.assertIn(b"Every setting must be a number", self.client.get(path + "&run=1&interval=abc").data)
        wrong = self.client.get(path + "&run=1&interval=99").data
        self.assertIn(b"Interval must be a number from 0.1 to 10", wrong)
        self.assertIn(b"<details open>", wrong)
        self.assertEqual(self.client.get(path + "&alternative=999999").status_code, 404)
        with self.app.app_context():
            assignment = db.session.get(EquipmentAssignment, (1, "right_1"))
            self.assertEqual(assignment.item_id, self.sword)
        self.app.config["CATALOG_TEST_FIXTURES"] = False
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_build_changes_are_audited_in_the_owners_account(self):
        self.login()
        self.form("/equipment/builds", name="First")
        self.form("/equipment/builds/1", action="rename", name="Changed")
        self.form("/equipment/builds/1", action="delete", confirm="yes")
        with self.app.app_context():
            events = db.session.query(Activity).filter_by(resource_type="build").order_by(Activity.id).all()
            self.assertEqual([event.event_type for event in events], ["build_create", "build_update", "build_delete"])
            self.assertTrue(all(event.subject_id == event.actor_id == 1 and event.resource_id == 1 for event in events))

    def test_boss_switch_refreshes_shortlist_and_rejects_stale_alternative(self):
        from backend.models.equipment import DAMAGE_TYPES, STAT_KEYS
        requirements = dict.fromkeys(STAT_KEYS, 0) | {"strength": 1}
        with self.app.app_context():
            db.session.query(User).filter_by(username="Smith").one().role = "admin"
            sword = db.session.get(CatalogItem, self.sword)
            sword.stats = sword.stats | {"base_damage": dict.fromkeys(DAMAGE_TYPES, 0) | {"physical": 30},
                                         "requirements": requirements}
            encounters, weapons = [], []
            for idx, channel in enumerate(("magic", "fire")):
                boss = CatalogItem(category="boss", name=f"Target {idx}", game_id=300+idx,
                                   source_revision="test", stats={"health": 100, "damage_negation": {
                                       "physical": 0, "magic": 100 * idx, "fire": 100 * (1-idx)}})
                weapon = CatalogItem(category="weapon", name=f"Trial {channel}", game_id=400+idx,
                                     source_revision="test", stats={"weight": 1, "requirements": requirements,
                                     "base_damage": {"physical": 0, "fire": 0, "magic": 0, "holy": 0,
                                                     "lightning": 0} | {channel: 60}})
                db.session.add_all([boss, weapon])
                db.session.flush()
                encounters.append(boss.id)
                weapons.append(weapon.id)
            db.session.commit()
        self.login()
        self.form("/equipment/builds", name="Boss comparison")
        self.form("/equipment/builds/1/slots/right_1", item_id=self.sword)
        path = "/equipment/builds/1/simulation"
        for idx, channel in enumerate(("magic", "fire")):
            url = f"{path}?boss={encounters[idx]}&alternative=all&run=1&hit_chance=1"
            page = self.client.get(url)
            self.assertEqual(page.status_code, 200)
            self.assertIn(f"Trial {channel}".encode(), page.data)
            self.assertNotIn(b"Trial magic" if idx else b"Trial fire", page.data)
            self.assertIn(b"Rank 1", page.data)
            self.assertIn(b"Total damage <strong>", page.data)
        stale = f"{path}?boss={encounters[1]}&alternative={weapons[0]}"
        self.assertEqual(self.client.get(stale).status_code, 404)
        self.assertEqual(self.client.get(stale + "&refresh=1").status_code, 200)
