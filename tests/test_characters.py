import unittest

from auth_fixture import AuthFixture
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.extensions import db
from backend.models import Character, User
from backend.models.account import Activity
from backend.models.character import STARTING_CLASSES, ActiveCharacter
from backend.models.equipment import (
    Build,
    CatalogItem,
    CatalogSource,
    EquipmentAssignment,
    ItemCategory,
    SlotCategory,
)


class CharacterTests(AuthFixture, unittest.TestCase):

    def register_and_login(self):
        self.client.post("/api/register", json={
            "username": "CharacterTester",
            "email": "character@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        })
        self.verify_latest()

        return self.client.post("/api/login", json={
            "email": "character@example.com",
            "password": "Password123!"
        })

    def test_page_navigation_and_static_assets(self):
        for path in ("/login", "/register"):
            self.assertEqual(self.client.get(path).status_code, 200)
        for path in ("/dashboard", "/characters"):
            self.assertEqual(self.client.get(path).status_code, 401)

        self.assertEqual(self.register_and_login().status_code, 200)
        dashboard = self.client.get("/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b'href="/characters"', dashboard.data)
        characters = self.client.get("/characters")
        self.assertEqual(characters.status_code, 200)
        self.assertIn(b'href="/dashboard"', characters.data)
        self.assertIn(b'/static/css/character-roster.css', characters.data)

        for path in ("/static/css/style.css", "/static/js/characters.js"):
            with self.client.get(path) as response:
                self.assertEqual(response.status_code, 200)

    def test_create_character(self):
        login_response = self.register_and_login()

        self.assertEqual(login_response.status_code, 200)

        response = self.client.post("/api/characters", json={
            "name": "Tarnished",
            "vigor": 40,
            "strength": 30,
            "dexterity": 25
        })

        self.assertEqual(response.status_code, 201)

        self.assertEqual(
            response.json["message"],
            "Character saved successfully"
        )

        with self.app.app_context():
            character = Character.query.filter_by(
                name="Tarnished"
            ).first()

            self.assertIsNotNone(character)
            self.assertEqual(character.vigor, 40)
            self.assertEqual(character.strength, 30)
            self.assertEqual(character.dexterity, 25)


    def test_get_characters(self):
        # Register and log in
        self.register_and_login()

        # Create a character
        create_response = self.client.post("/api/characters", json={
            "name": "Samurai",
            "vigor": 35,
            "strength": 20,
            "dexterity": 45
        })

        self.assertEqual(create_response.status_code, 201)

        # Retrieve saved characters
        response = self.client.get("/api/characters")

        self.assertEqual(response.status_code, 200)

        characters = response.json["characters"]

        # Verify the saved character was returned
        self.assertEqual(len(characters), 1)
        self.assertEqual(characters[0]["name"], "Samurai")
        self.assertEqual(characters[0]["vigor"], 35)
        self.assertEqual(characters[0]["strength"], 20)
        self.assertEqual(characters[0]["dexterity"], 45)
        for attribute in ("mind", "endurance", "intelligence", "faith", "arcane"):
            self.assertEqual(characters[0][attribute], 10)

    def test_all_attributes_are_available_and_saved(self):
        self.assertEqual(self.register_and_login().status_code, 200)
        attributes = {
            "vigor": 20, "mind": 21, "endurance": 22, "strength": 23,
            "dexterity": 24, "intelligence": 25, "faith": 26, "arcane": 27,
        }

        page = self.client.get("/characters/new")
        self.assertEqual(page.status_code, 200)
        for attribute in attributes:
            self.assertIn(f'name="{attribute}"', page.get_data(as_text=True))

        response = self.client.post("/api/characters", json={"name": "Mage", **attributes})
        self.assertEqual(response.status_code, 201)
        saved = self.client.get("/api/characters").json["characters"][0]
        self.assertEqual({attribute: saved[attribute] for attribute in attributes}, attributes)


    def test_class_level_selection_and_duplicate_names(self):
        self.assertEqual(self.register_and_login().status_code, 200)
        payload = dict(name="Twin", starting_class="Samurai", **STARTING_CLASSES["Samurai"])
        for changes in (
            {"starting_class": "Mage"}, {"level": 8}, {"level": 714},
            {"level": True}, {"level": "9"}, {"arcane": None},
            {"dexterity": 14, "arcane": 9}, {"vigor": 13}, {"vigor": 100},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.client.post("/api/characters", json=payload | changes).status_code, 400)
        first = self.client.post("/api/characters", json=payload).json["character_id"]
        second = self.client.post("/api/characters", json=payload | {"level": 10, "vigor": 13}).json["character_id"]
        self.assertNotEqual(first, second)

        self.assertEqual(self.client.put("/api/characters/active", json={"character_id": first}).status_code, 200)
        page = self.client.get(f"/characters?selected={second}").get_data(as_text=True)
        self.assertIn("Level 10", page)
        self.assertIn(f'data-character="{second}" aria-current="true"', page)
        self.assertIn(f'data-active-badge="{first}">Active', page)
        self.assertIn("Roster slot 2", page)
        self.assertNotIn("Record #", page)

        self.assertEqual(self.client.post("/api/logout").status_code, 200)
        self.assertEqual(self.client.post("/api/login", json={
            "username": "CharacterTester", "password": "Password123!",
        }).status_code, 200)
        dashboard = self.client.get(f"/dashboard?selected={second}").get_data(as_text=True)
        self.assertIn(f'data-active-badge="{first}">Active', dashboard)
        self.assertIn("Equipment / Builds", dashboard)
        self.assertIn("Coming Soon", dashboard)

    def test_all_starting_presets_fit_their_stat_budgets(self):
        self.assertEqual(self.register_and_login().status_code, 200)
        for name, preset in STARTING_CLASSES.items():
            with self.subTest(name=name):
                payload = dict(name=name, starting_class=name, **preset)
                self.assertEqual(sum(preset.values()) - 2 * preset["level"], 79)
                self.assertEqual(self.client.post("/api/characters", json=payload).status_code, 201)

    def test_limit_and_legacy_completion(self):
        self.assertEqual(self.register_and_login().status_code, 200)
        payload = dict(name="Legacy", vigor=22, strength=23, dexterity=24)
        for _ in range(10):
            result = self.client.post("/api/characters", json=payload)
            self.assertEqual(result.status_code, 201)
        self.assertEqual(self.client.post("/api/characters", json=payload).status_code, 409)
        self.assertIn(b"ten-character limit", self.client.get("/characters/new").data)
        roster = self.client.get("/characters")
        self.assertIn(b"10 / 10 characters", roster.data)
        self.assertNotIn(b'class="frame character-card add-card"', roster.data)
        record = self.client.get("/api/characters").json["characters"][0]
        self.assertIsNone(record["starting_class"])
        url = f"/api/characters/{record['id']}/profile"
        response = self.client.patch(url, json={"starting_class": "Wretch", "level": 30})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["character"], record | {"starting_class": "Wretch", "level": 30})
        self.assertTrue(response.json["warning"])
        self.assertEqual(self.client.patch(url, json={"starting_class": "Hero", "level": 30}).status_code, 409)

    def test_unauthorized_character_access(self):
        # Attempt to retrieve characters without logging in
        get_response = self.client.get("/api/characters")

        self.assertEqual(get_response.status_code, 401)

        # Attempt to create a character without logging in
        post_response = self.client.post("/api/characters", json={
            "name": "UnauthorizedPlayer",
            "vigor": 40,
            "strength": 30,
            "dexterity": 25
        })

        self.assertEqual(post_response.status_code, 401)

        # Verify no character was saved to the database
        with self.app.app_context():
            self.assertEqual(Character.query.count(), 0)


    def test_invalid_character_attributes(self):
        # Register and log in
        self.register_and_login()

        invalid_characters = [
            {
                "name": "InvalidVigor",
                "vigor": 150,
                "strength": 30,
                "dexterity": 25
            },
            {
                "name": "InvalidStrength",
                "vigor": 40,
                "strength": 0,
                "dexterity": 25
            },
            {
                "name": "InvalidDexterity",
                "vigor": 40,
                "strength": 30,
                "dexterity": -5
            },
            {
                "name": "Invalid\x00Name",
                "vigor": 40,
                "strength": 30,
                "dexterity": 25
            },
            {
                "name": "",
                "vigor": 40,
                "strength": 30,
                "dexterity": 25
            },
            {
                "name": "InvalidType",
                "vigor": "forty",
                "strength": 30,
                "dexterity": 25
            }
        ]

        for character_data in invalid_characters:
            with self.subTest(character=character_data):
                response = self.client.post(
                    "/api/characters",
                    json=character_data
                )

                self.assertEqual(response.status_code, 400)

        # Confirm none of the invalid characters were saved
        with self.app.app_context():
            self.assertEqual(Character.query.count(), 0)


    def test_character_user_isolation(self):
        # Register and log in as User A
        self.register_and_login()

        # User A creates a character
        response = self.client.post("/api/characters", json={
            "name": "PlayerACharacter",
            "vigor": 40,
            "strength": 30,
            "dexterity": 25
        })

        self.assertEqual(response.status_code, 201)

        # Log out User A
        logout_response = self.client.post("/api/logout")
        self.assertEqual(logout_response.status_code, 200)

        # Register User B
        register_response = self.client.post("/api/register", json={
            "username": "SecondPlayer",
            "email": "second@example.com",
            "password": "Password456!",
            "confirm_password": "Password456!",
        })

        self.assertEqual(register_response.status_code, 201)
        self.verify_latest()

        # Log in as User B
        login_response = self.client.post("/api/login", json={
            "email": "second@example.com",
            "password": "Password456!"
        })

        self.assertEqual(login_response.status_code, 200)

        # User B retrieves their characters
        response = self.client.get("/api/characters")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["characters"], [])
        foreign = self.client.patch(
            "/api/characters/1/profile", json={"starting_class": "Wretch", "level": 10}
        )
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(self.client.put("/api/characters/active", json={"character_id": 1}).status_code, 404)
        self.assertNotIn(b"PlayerACharacter", self.client.get("/characters?selected=1").data)


        # Log out User B
        self.client.post("/api/logout")

        # Log back in as User A
        self.client.post("/api/login", json={
            "email": "character@example.com",
            "password": "Password123!"
        })

        # Verify User A can still retrieve their character
        response = self.client.get("/api/characters")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json["characters"]), 1)
        self.assertEqual(
            response.json["characters"][0]["name"],
            "PlayerACharacter"
        )

    def test_database_rejects_active_character_from_another_owner(self):
        with self.app.app_context():
            db.session.execute(text("PRAGMA foreign_keys = ON"))
            db.session.add_all([
                User(id=1, username="Owner", email="owner@example.invalid", password_hash="unused"),
                User(id=2, username="Other", email="other@example.invalid", password_hash="unused"),
            ])
            db.session.flush()
            db.session.add(Character(id=1, user_id=1, name="Owned", vigor=10, strength=10, dexterity=10))
            db.session.commit()
            db.session.add(ActiveCharacter(user_id=2, character_id=1))
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

    def test_delete_active_character_cascades_owned_builds_only(self):
        with self.app.app_context():
            db.session.execute(text("PRAGMA foreign_keys = ON"))
            db.session.commit()
        self.assertEqual(self.register_and_login().status_code, 200)
        preset = {"starting_class": "Wretch", **STARTING_CLASSES["Wretch"]}
        self.assertEqual(self.client.post("/api/characters", json={"name": "Retire", **preset}).status_code, 201)
        self.assertEqual(self.client.post("/api/characters", json={"name": "Keep", **preset}).status_code, 201)
        self.assertEqual(self.client.put("/api/characters/active", json={"character_id": 1}).status_code, 200)
        with self.app.app_context():
            db.session.add_all([
                Build(id=1, character_id=1, name="Retired", position=1),
                Build(id=2, character_id=2, name="Keep", position=1),
                ItemCategory(code="weapon", name="Weapon"),
                CatalogSource(revision="test", url="https://example.invalid", digest="a" * 64),
            ])
            db.session.flush()
            db.session.add_all([
                SlotCategory(slot="right_1", category="weapon"),
                CatalogItem(id=1, category="weapon", game_id=100, name="Fixture", source_revision="test"),
            ])
            db.session.flush()
            db.session.add_all([
                EquipmentAssignment(build_id=1, slot="right_1", item_id=1, category="weapon"),
                EquipmentAssignment(build_id=2, slot="right_1", item_id=1, category="weapon"),
            ])
            db.session.commit()
        self.assertIn(b"equipment assignments", self.client.get("/characters?selected=1").data)
        self.assertEqual(self.client.delete("/api/characters/1", json={}).status_code, 400)
        self.assertEqual(self.client.delete("/api/characters/1", json={"confirm": True}).status_code, 200)
        page = self.client.get("/characters")
        self.assertIn(b"1 / 10 characters", page.data)
        with self.app.app_context():
            self.assertIsNone(db.session.get(ActiveCharacter, 1))
            self.assertIsNone(db.session.get(Build, 1))
            self.assertIsNone(db.session.get(EquipmentAssignment, (1, "right_1")))
            self.assertIsNotNone(db.session.get(EquipmentAssignment, (2, "right_1")))
            self.assertIsNotNone(db.session.get(CatalogItem, 1))
            self.assertEqual(Activity.query.filter_by(event_type="character_delete", resource_id=1).count(), 1)


if __name__ == "__main__":
    unittest.main()
