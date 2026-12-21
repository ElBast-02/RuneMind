from ..extensions import db

CATEGORIES = dict(weapon="Weapons", shield="Shields", catalyst="Spell tools", head="Head armor",
                  chest="Chest armor", arms="Arm armor", legs="Leg armor", talisman="Talismans", ammo="Ammunition",
                  ash_of_war="Ashes of War", sorcery="Sorceries", incantation="Incantations",
                  spirit_ash="Spirit Ashes", consumable="Consumables", flask="Flasks",
                  crystal_tear="Crystal Tears", reference="Reference items", boss="Bosses")
SPELLS = {"sorcery", "incantation"}
SLOTS = {
    "Hands": {f"{hand}_{index}": (f"{hand.title()} hand {index}", ("weapon", "shield", "catalyst"))
              for hand in ("right", "left") for index in range(1, 4)},
    "Armor": {part: (part.title(), (part,)) for part in ("head", "chest", "arms", "legs")},
    "Talismans": {f"talisman_{index}": (f"Talisman {index}", ("talisman",)) for index in range(1, 5)},
    "Spells": {f"spell_{index}": (f"Spell {index}", ("sorcery", "incantation")) for index in range(1, 5)},
}
SLOT_CATEGORIES = {slot: categories for group in SLOTS.values() for slot, (_, categories) in group.items()}
BUILD_LIMIT = 5
STAT_KEYS = ("strength", "dexterity", "intelligence", "faith", "arcane")
DAMAGE_TYPES = ("physical", "magic", "fire", "lightning", "holy")
STATUS_TYPES = ("poison", "scarlet_rot", "blood_loss", "frostbite", "sleep", "madness", "death_blight")


class ItemCategory(db.Model):
    __tablename__ = "item_categories"
    code = db.Column(db.String(24), primary_key=True)
    name = db.Column(db.String(40), nullable=False)


class CatalogSource(db.Model):
    __tablename__ = "catalog_sources"
    revision = db.Column(db.String(40), primary_key=True)
    url = db.Column(db.String(300), nullable=False)
    digest = db.Column(db.String(64), nullable=False)
    availability = db.Column(db.String(12), nullable=False, server_default="quarantined")
    provenance = db.Column(db.JSON, nullable=False, server_default="{}")


class CatalogItem(db.Model):
    __tablename__ = "catalog_items"
    __table_args__ = (
        db.UniqueConstraint("category", "game_id"),
        db.UniqueConstraint("id", "category"),
        db.Index("ix_catalog_search", "category", "name", "id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(24), db.ForeignKey("item_categories.code"), nullable=False)
    game_id = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(180), nullable=False)
    item_type = db.Column(db.String(60))
    reinforcement = db.Column(db.String(12))
    stats = db.Column(db.JSON, nullable=False, server_default="{}")
    source_revision = db.Column(db.String(40), db.ForeignKey("catalog_sources.revision"), nullable=False)


class Build(db.Model):
    __tablename__ = "builds"
    __table_args__ = (
        db.UniqueConstraint("character_id", "position"),
        db.CheckConstraint("position BETWEEN 1 AND 5", name="ck_build_position"),
    )
    id = db.Column(db.Integer, primary_key=True)
    character_id = db.Column(db.Integer, db.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False)
    position = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    focus = db.Column(db.String(80))


class SlotCategory(db.Model):
    __tablename__ = "equipment_slot_categories"
    slot = db.Column(db.String(24), primary_key=True)
    category = db.Column(db.String(24), db.ForeignKey("item_categories.code"), primary_key=True)


class EquipmentAssignment(db.Model):
    __tablename__ = "equipment_assignments"
    __table_args__ = (
        db.CheckConstraint("upgrade_level BETWEEN 0 AND 255", name="ck_assignment_upgrade"),
        db.ForeignKeyConstraint(["item_id", "category"], ["catalog_items.id", "catalog_items.category"]),
        db.ForeignKeyConstraint(["slot", "category"], ["equipment_slot_categories.slot", "equipment_slot_categories.category"]),
    )
    build_id = db.Column(db.Integer, db.ForeignKey("builds.id", ondelete="CASCADE"), primary_key=True)
    slot = db.Column(db.String(24), primary_key=True)
    item_id = db.Column(db.Integer, nullable=False)
    category = db.Column(db.String(24), nullable=False)
    upgrade_level = db.Column(db.SmallInteger)
