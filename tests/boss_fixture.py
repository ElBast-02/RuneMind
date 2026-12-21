"""A signed-in player with two characters and two made-up bosses."""

from auth_fixture import AuthFixture

from backend.extensions import db
from backend.models import Character, User
from backend.models.character import ActiveCharacter
from backend.models.equipment import CATEGORIES, SLOT_CATEGORIES, CatalogItem, CatalogSource, ItemCategory, SlotCategory


class BossFixture(AuthFixture):
    def setUp(self):
        super().setUp()
        self.app.config.update(EQUIPMENT_ENABLED=True, CATALOG_TEST_FIXTURES=True)
        with self.app.app_context():
            for code, name in CATEGORIES.items():
                db.session.add(ItemCategory(code=code, name=name))
            for slot, categories in SLOT_CATEGORIES.items():
                db.session.add_all(SlotCategory(slot=slot, category=category) for category in categories)
            db.session.add(CatalogSource(revision="test", url="https://example.invalid", digest="a" * 64,
                                         availability="fixture", provenance={"endurance_capacity": {"10": 50}}))
            db.session.flush()
            self.player, self.character = self.add_player("Tarnished")
            self.second = self.add_character(self.player, "Second")
            self.stranger, self.other_character = self.add_player("Stranger")
            self.boss = self.add_item("boss", "Glass Knight", 501, {"encounter": {"location": "Test Hall", "cycle": 1}})
            self.other_boss = self.add_item("boss", "Paper Dragon", 502, {})
            self.sword = self.add_item("weapon", "Test Sword", 503, {})
            db.session.commit()
        self.login("Tarnished")

    def add_character(self, user_id, name, **values):
        character = Character(user_id=user_id, name=name, **{"vigor": 10, "strength": 10, "dexterity": 10} | values)
        db.session.add(character)
        db.session.flush()
        return character.id

    def add_player(self, name):
        user = User(username=name, email=f"{name.lower()}@example.invalid", verification_status="legacy")
        user.set_password("Fixture123!")
        db.session.add(user)
        db.session.flush()
        character = self.add_character(user.id, name)
        db.session.add(ActiveCharacter(user_id=user.id, character_id=character))
        return user.id, character

    def add_item(self, category, name, game_id, stats, **values):
        item = CatalogItem(category=category, name=name, game_id=game_id, source_revision="test", stats=stats, **values)
        db.session.add(item)
        db.session.flush()
        return item.id

    def login(self, name):
        response = self.client.post("/api/login", json={"username": name, "password": "Fixture123!"})
        self.assertEqual(response.status_code, 200)

    def activate(self, character_id):
        response = self.client.put("/api/characters/active", json={"character_id": character_id})
        self.assertEqual(response.status_code, 200)

    def form(self, url, **data):
        data["_csrf"] = self.client.get("/api/csrf").json["csrf_token"]
        return self.client.post(url, data=data)

    def page(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return " ".join(response.get_data(as_text=True).split())
