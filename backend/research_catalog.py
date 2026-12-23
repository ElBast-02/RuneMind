"""Build one private Elden Ring catalog from the reviewed research files and load it into a local database.

The research files stay on the owner's computer. Only their checksums are written here.
Usage: python -m backend.research_catalog "C:\\path\\to\\RuneMind-Research" --database runemind_test_app
Use --main instead of --database for the local main database. That makes a backup first.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL

from .config import PROJECT_ROOT, get_database_url
from .import_equipment import unique_object, validated_catalog, write_catalog
from .models.equipment import DAMAGE_TYPES, STATUS_TYPES
from .upgrade_main import BACKUPS, back_up, check_main, newest_revision, record_fingerprints, revision_of

CATALOG_TABLES = {"catalog_items", "catalog_sources", "item_categories", "equipment_slot_categories"}
REVISION = "research-1.17.3-5"
FILES = {
    "worksheet": ("Task5C/proposed-import.private.json", "2f957a5b54689ffc657eb2b27968a74283a139f9a800f537040daa577896cf44"),
    "weapons": ("Task2C/raw/B/public/regulation-vanilla-v1.17.js", "6ae98b99429cf63f3f2c6a737cf90f6e7507fa67c1dd7e45cad5937a2f3824a5"),
    "bosses": ("Task2C/raw/A/data/bosses.json", "cc8793a6d45c759eb9a9951a6c337cf37fad056b53441625597dfb1684b492f1"),
    "talismans": ("Task5/raw/talismans.json", "00ecab7c5a48ac3f01e424a146ecf4968a157af9d5f8362e96960dbbcdcc87b4"),
    "sorceries": ("Task5/raw/sorceries.json", "fd9feed24055386d845c926f6f91aed4daf06964a0ad679c7cd2e31db5448cbb"),
    "incantations": ("Task5/raw/incantations.json", "da47a3037592921b5fa96fbdf96093a9b59ed784767712d96cf978c3f96bb976"),
    "equipment": ("Task2C/normalized/equipment.json", "8d3cd987db894cf871299f61b9ba6f785ad051c520a1814169723ffcebd25ec5"),
    "texts": ("Task5/raw/labels.json", "c381365e9eed36a3225533a5955518bad105359d031b50db6ada2084d4eed108"),
}
RAW = "https://raw.githubusercontent.com/"
URLS = {
    "worksheet": "https://github.com/ElBast-02/RuneMind/blob/main/docs/data-provenance.md",
    "weapons": RAW + "ThomasJClark/elden-ring-weapon-calculator/3539d87e446f3b9d5b94157f8a2023e28ffea7d2/public/regulation-vanilla-v1.17.js",
    "bosses": RAW + "kideuler/Elden-Ring-Calculator/7eb16017c50831d685ac95f95b8daadd700fa6b3/data/bosses.json",
    "talismans": RAW + "deliton/eldenring-api/1d2626ceda5eb8c08997e345e303344a64edc106/api/public/data/talismans.json",
    "spells": "https://github.com/deliton/eldenring-api/tree/1d2626ceda5eb8c08997e345e303344a64edc106/api/public/data",
    "texts": "https://github.com/elden-ring-playground/elden-ring-data/tree/cf8ae8e28a250ad38ea72b21629301bac06539c6/msg/engus",
    "extra_spells": "https://eldenring.wiki.gg/wiki/Fire_Monk_Incantations",
    "assassin": "https://eldenring.wiki.gg/wiki/Assassin%27s_Approach",
    "capacity": "https://eldenring.wiki.gg/wiki/Equipment_Load",
}
FACTS = [
    {"facts": "Names, weight, requirements, base damage, scaling, guard and defenses", "from": "Owner's game files, version 1.17.3",
     "url": URLS["worksheet"], "terms": "Private use only"},
    {"facts": "Status buildup, upgrades, scaling grades and attack power", "from": "Elden Ring Weapon Calculator, version 1.17",
     "url": URLS["weapons"], "terms": "MIT code licence, game data belongs to FromSoftware"},
    {"facts": "Talisman effects", "from": "Elden Ring Fan API", "url": URLS["talismans"], "terms": "No licence stated"},
    {"facts": "Spell requirements, FP cost, memory slots and effects", "from": "Elden Ring Fan API", "url": URLS["spells"],
     "terms": "No licence stated"},
    {"facts": "Upgraded talismans, missing from the Fan API: effects", "from": "Elden Ring Data, English game texts",
     "url": URLS["texts"], "terms": "Game text belongs to FromSoftware"},
    {"facts": "Five incantations missing from the Fan API: requirements, FP cost and memory slots", "from": "Eldenpedia",
     "url": URLS["extra_spells"], "terms": "CC BY-SA 4.0"},
    {"facts": "Boss health, defense, resistances and immunities", "from": "Elden Ring Infusion Calculator, from Fextralife",
     "url": URLS["bosses"], "terms": "No licence stated"},
    {"facts": "Equipment load limit for each Endurance level, and talismans that raise it", "from": "Owner's game files and Eldenpedia",
     "url": URLS["capacity"], "terms": "CC BY-SA 4.0"},
]
HANDS = {"weapon", "shield", "catalyst"}
ATTRIBUTES = {"str": "strength", "dex": "dexterity", "int": "intelligence", "fai": "faith", "arc": "arcane"}
BOSS_STATUS = {"poison": "poison", "rot": "scarlet_rot", "bleed": "blood_loss", "frost": "frostbite",
               "sleep": "sleep", "madness": "madness"}
WEAPON_TYPES = {
    1: "Dagger", 3: "Straight Sword", 5: "Greatsword", 7: "Colossal Sword", 9: "Curved Sword", 11: "Curved Greatsword",
    13: "Katana", 14: "Twinblade", 15: "Thrusting Sword", 16: "Heavy Thrusting Sword", 17: "Axe", 19: "Greataxe",
    21: "Hammer", 23: "Great Hammer", 24: "Flail", 25: "Spear", 28: "Great Spear", 29: "Halberd", 31: "Reaper",
    35: "Fist", 37: "Claw", 39: "Whip", 41: "Colossal Weapon", 50: "Light Bow", 51: "Bow", 53: "Greatbow",
    55: "Crossbow", 56: "Ballista", 57: "Glintstone Staff", 61: "Sacred Seal", 65: "Small Shield",
    67: "Medium Shield", 69: "Greatshield", 87: "Torch",
}
# How talismans change the load limit, from Eldenpedia. The owner's game shows the same limits for
# Great-Jar's Arsenal and Erdtree's Favor +1, alone and together.
LOAD_EFFECTS = {
    "arsenal charm": {"multiplier": 1.15}, "arsenal charm +1": {"multiplier": 1.17}, "great-jar's arsenal": {"multiplier": 1.19},
    "erdtree's favor": {"multiplier": 1.05}, "erdtree's favor +1": {"multiplier": 1.065}, "erdtree's favor +2": {"multiplier": 1.08},
    "radagon's scarseal": {"endurance": 3}, "radagon's soreseal": {"endurance": 5},
}


# Base-game incantations that the Fan API leaves out: FP cost, Faith, the ID of the game's own text and the source.
EXTRA_SPELLS = {
    "Catch Flame": (10, 8, "6000", URLS["extra_spells"]), "Flame Sling": (11, 10, "6010", URLS["extra_spells"]),
    "Flame, Cleanse Me": (14, 12, "6040", URLS["extra_spells"]),
    "Flame, Grant Me Strength": (28, 15, "6050", URLS["extra_spells"]),
    "Assassin's Approach": (15, 10, "6510", URLS["assassin"]),
}
# The Fan API lists these spells a second time under a wrong name, or misspells the only entry.
REPEATED_SPELLS = {"Ekzyke's Decay", "Ezykes's Decay", "Oracle Bubble"}
SPELL_NAMES = {"Gurrang's Beast Claw": "Gurranq's Beast Claw", "Terra Magicus": "Terra Magica"}


def read_pinned(folder, files=FILES):
    """Read every file only when its bytes match the reviewed checksum."""
    data = {}
    for key, (name, digest) in files.items():
        raw = (Path(folder) / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"{name} is not the reviewed file.")
        content = raw.decode("utf-8")
        if name.endswith(".js"):
            content = content[content.index("{"):content.rindex("}") + 1]
        data[key] = json.loads(content, object_pairs_hook=unique_object)
    return data


def capacity_curve(lead):
    """Fill in the load limit between the game's own points, for Endurance 1 to 99."""
    knots = [(int(row["stageMaxVal"]), float(row["stageMaxGrowVal"]), float(row["adjPt_maxGrowVal"])) for row in lead["knots"]]
    curve = {}
    for (start, low, power), (end, high, _) in zip(knots, knots[1:]):
        for endurance in range(start, end + 1):
            curve[str(endurance)] = round(low + (high - low) * ((endurance - start) / (end - start)) ** power, 1)
    return curve


def attribute_curve(points):
    """How much an attribute adds to the damage, for 1 to 99. A negative power bends the curve the other way."""
    curve = []
    for value in range(1, 100):
        low, high = next((low, high) for low, high in zip(points, points[1:]) if low["maxVal"] <= value <= high["maxVal"])
        share, power = (value - low["maxVal"]) / (high["maxVal"] - low["maxVal"]), low["adjPt"]
        share = share ** power if power > 0 else 1 - (1 - share) ** -power
        curve.append(round(low["maxGrowVal"] + (high["maxGrowVal"] - low["maxGrowVal"]) * share, 6))
    return curve


def weapon_tables(data):
    """The upgrade and attribute tables that many weapons share, so they are stored once with the source."""
    upgrades = {}
    for number, levels in data["reinforceTypes"].items():
        upgrades[number] = {
            "damage": {kind: [level["attack"][str(index)] for level in levels] for index, kind in enumerate(DAMAGE_TYPES)},
            "scaling": {name: [level["attributeScaling"][short] for level in levels] for short, name in ATTRIBUTES.items()},
        }
    return {"upgrades": upgrades, "curves": {number: attribute_curve(points) for number, points in data["calcCorrectGraphs"].items()}}


def attack_model(export, data):
    """Which shared tables and attributes this weapon uses. Damage type 0 is physical, as in DAMAGE_TYPES."""
    corrects = data["attackElementCorrects"][str(export["attackElementCorrectId"])]
    return {
        "upgrades": str(export["reinforceTypeId"]),
        "curves": {kind: str(export["calcCorrectGraphIds"].get(str(index), 0)) for index, kind in enumerate(DAMAGE_TYPES)},
        "scales_with": {kind: [ATTRIBUTES[short] for short in corrects.get(str(index), {})] for index, kind in enumerate(DAMAGE_TYPES)},
    }


def scaling_grade(value, tiers):
    return next((grade for limit, grade in tiers if value >= limit), "-")


def hand_facts(stats, export, data):
    """Add upgrade limit, status effects and grades from the weapon export to a held item."""
    upgrade_max = len(data["reinforceTypes"][str(export["reinforceTypeId"])]) - 1
    buildup = dict.fromkeys(STATUS_TYPES, 0)
    for effect in export.get("statusSpEffectParamIds", []):
        for kind, amount in data["statusSpEffectParams"].get(str(effect), {}).items():
            # The export numbers damage types from 0 to 4 and status effects from 5.
            buildup[STATUS_TYPES[int(kind) - len(DAMAGE_TYPES)]] += amount
    stats["status_buildup"] = buildup
    stats["attack_model"] = attack_model(export, data)
    if upgrade_max:
        stats["upgrade_max"] = upgrade_max
    stats["scaling"] = {key: scaling_grade(value, data["scalingTiers"]) for key, value in stats["scaling_coefficients"].items()}
    exported = {kind: dict(export["attack"]).get(number, 0) for number, kind in enumerate(DAMAGE_TYPES)}
    if "base_damage" not in stats:
        stats["notes"] = ["Base damage is left out because the sources disagree."]
    elif stats["base_damage"] != exported:
        stats["notes"] = ["Base damage differs between sources. The value from the newer game files is shown."]
    return "standard" if upgrade_max == 25 else "somber" if upgrade_max == 10 else "none"


def load_facts(name):
    effect = LOAD_EFFECTS.get(name.casefold())
    return {"load_neutral": False, "load_effect": effect} if effect else {"load_neutral": True}


def item_rows(data):
    exports = {row["weaponName"].casefold(): row for row in data["weapons"]["weapons"] if row["affinityId"] in (-1, 0)}
    effects = {row["name"].casefold(): row.get("effect") for row in data["talismans"]}
    for source in data["worksheet"]["records"]:
        category, name, key = source["category"], source["name"], source["name"].casefold()
        stats = dict(source["verified_stats"])
        row = {"category": category, "id": source["identity"][1], "name": name, "scope": "base_game",
               "evidence": URLS["worksheet"], "stat_evidence": URLS["worksheet"], "stats": stats}
        if category in HANDS and key in exports:
            export = exports[key]
            row["name"] = export["weaponName"]
            row["type"] = WEAPON_TYPES.get(export["weaponType"])
            row["reinforcement"] = hand_facts(stats, export, data["weapons"])
        elif category == "talisman":
            stats |= load_facts(name)
            if effects.get(key):
                stats["effect"] = effects[key].strip()
        yield row


def game_texts(data, table):
    """One table of the English game texts, such as AccessoryInfo. The file names it by its full path."""
    return next(rows for path, rows in data["texts"].items() if path.endswith(f"\\{table}.fmg"))


def extra_talisman_rows(data):
    """Upgraded and other talismans that the worksheet leaves out. Items without a name are not in the base game."""
    known = {source["identity"][1] for source in data["worksheet"]["records"] if source["category"] == "talisman"}
    effects = game_texts(data, "AccessoryInfo")
    for source in data["equipment"]:
        if source["category"] != "talisman" or not source["name"] or source["id"] in known:
            continue
        stats = {"weight": float(source["weight"]), "effect": effects[str(source["id"])].strip()} | load_facts(source["name"])
        yield {"category": "talisman", "id": source["id"], "name": source["name"], "scope": "base_game",
               "evidence": URLS["worksheet"], "stat_evidence": URLS["texts"], "stats": stats}


def text_id(value):
    """Some sources have no numeric IDs, so RuneMind makes a stable one from the text ID."""
    return int(hashlib.sha256(value.encode()).hexdigest()[:7], 16) + 1


def spell_rows(data):
    for category, key in (("sorcery", "sorceries"), ("incantation", "incantations")):
        for spell in data[key]:
            if spell["name"] in REPEATED_SPELLS:
                continue
            stats = {"fp_cost": spell["cost"], "memory_slots": spell["slots"]}
            if spell["effects"]:
                stats["effect"] = spell["effects"].strip()
            needs = {row["name"].casefold(): row["amount"] for row in spell["requires"] or []}
            # Every spell needs some attribute, so a source row with only zeros means that the value is missing.
            if any(needs.values()):
                stats["requirements"] = needs
            else:
                stats["notes"] = ["The source does not record the attribute requirements."]
            yield {"category": category, "id": text_id(spell["id"]), "name": SPELL_NAMES.get(spell["name"], spell["name"]), "scope": "base_game",
                   "evidence": URLS["spells"], "stat_evidence": URLS["spells"], "stats": stats}


def extra_spell_rows(data):
    effects = game_texts(data, "GoodsInfo")
    for name, (cost, faith, number, url) in EXTRA_SPELLS.items():
        yield {"category": "incantation", "id": text_id(name), "name": name, "scope": "base_game", "evidence": url,
               "stat_evidence": url, "stats": {"fp_cost": cost, "memory_slots": 1, "effect": effects[number].strip(),
                                               "requirements": {"intelligence": 0, "faith": faith, "arcane": 0}}}


def boss_rows(data):
    for boss in data["bosses"]["bosses"]:
        if boss["dlc"]:
            continue
        negation = boss["negation"]
        status = {ours: boss["status"][theirs] for theirs, ours in BOSS_STATUS.items()}
        yield {"category": "boss", "id": text_id(boss["id"]), "name": boss["name"], "scope": "base_game",
               "evidence": URLS["bosses"], "stat_evidence": boss["wiki"], "stats": {
                   "encounter": {"location": boss["location"], "cycle": 1},
                   "health": boss["hp"], "flat_defense": boss["defense"],
                   "damage_negation": {"physical": negation["standard"], **{
                       kind: negation[kind] for kind in ("magic", "fire", "lightning", "holy", "strike", "slash", "pierce")}},
                   "status_response": {kind: "susceptible" if limits else "immune" for kind, limits in status.items()},
                   "status_threshold": {kind: limits[0] for kind, limits in status.items() if limits},
               }}


def build_catalog(folder, files=FILES):
    data = read_pinned(folder, files)
    manifest = {
        "schema": 1,
        "source": {
            "revision": REVISION, "url": URLS["worksheet"], "scope": "base_game", "patch": "1.17.3",
            "license": "Private research, not for publication", "license_url": URLS["worksheet"],
            "facts": FACTS, "inputs": {name: digest for name, digest in files.values()},
            "endurance_capacity": capacity_curve(data["worksheet"]["capacity_curve_lead"]),
            "capacity_evidence": URLS["capacity"],
            "weapon_tables": weapon_tables(data["weapons"]),
        },
        "items": [*item_rows(data), *extra_talisman_rows(data), *spell_rows(data), *extra_spell_rows(data), *boss_rows(data)],
    }
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    return validated_catalog(manifest, digest, "research")


def safe_database_url(name, configured=None):
    """Only a local database named runemind_test_* may receive private data, never the configured one."""
    configured = configured or get_database_url()
    if (not re.fullmatch(r"runemind_test_[a-z0-9_]{1,48}", name or "") or name == configured.database
            or configured.get_backend_name() != "postgresql" or configured.host not in {"127.0.0.1", "localhost", "::1"}):
        raise ValueError("Use a local PostgreSQL database named runemind_test_ followed by letters, digits or _.")
    return configured.set(database=name)


def create_database(url: URL):
    """Create the local database if needed and bring its tables up to date. Safe to repeat."""
    server = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT", hide_parameters=True)
    try:
        with server.connect() as connection:
            if not connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}):
                # safe_database_url() allows only lowercase letters, digits and underscores in the name.
                connection.exec_driver_sql(f'CREATE DATABASE "{url.database}"')
    finally:
        server.dispose()
    engine = create_engine(url, hide_parameters=True)
    try:
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    finally:
        engine.dispose()


def prepare_database(url: URL, folder):
    """Create the test database if needed, bring its tables up to date and load the catalog. Safe to repeat."""
    snapshot = build_catalog(folder)
    create_database(url)
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.begin() as connection:
            return write_catalog(connection, snapshot, mode="research")
    finally:
        engine.dispose()


def load_main(url: URL, folder, backups):
    """Load the catalog into the main database. Everything outside the catalog tables must stay the same."""
    snapshot = build_catalog(folder)
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            if revision_of(connection) != newest_revision():
                raise ValueError("Upgrade the main database first with python -m backend.upgrade_main.")
        print(f"Backup: {back_up(url, backups)}")
        # Repeatable read hides changes that other programs make meanwhile, so only our own can show up.
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection, connection.begin():
            tables = [name for name in inspect(connection).get_table_names()
                      if name not in CATALOG_TABLES | {"alembic_version"}]
            before = record_fingerprints(connection, tables)
            count = write_catalog(connection, snapshot, mode="research")
            if record_fingerprints(connection, tables) != before:
                raise ValueError("A record outside the catalog changed, so the import was undone.")
        return count, before
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("research", type=Path, help="The private RuneMind-Research folder")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--database", default="runemind_test_app")
    target.add_argument("--main", action="store_true", help="Load it into the local main database after a backup")
    parser.add_argument("--backups", default=BACKUPS, help="Backup folder outside the project, used with --main")
    args = parser.parse_args()
    try:
        if args.main:
            count, records = load_main(check_main(get_database_url()), args.research, args.backups)
            print(f"The main database now has {count} private catalog records. Every other record is unchanged:")
            for table, (rows, _, _) in records.items():
                print(f"  {table}: {rows}")
            return
        count = prepare_database(safe_database_url(args.database), args.research)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"{args.database} is ready with {count} private catalog records.")


if __name__ == "__main__":
    main()
