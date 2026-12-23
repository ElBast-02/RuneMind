"""Private catalog rules, checked with made-up files only."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from sqlalchemy.engine import make_url

from backend.research_catalog import EXTRA_SPELLS, attribute_curve, build_catalog, capacity_curve, safe_database_url, scaling_grade
from boss_fixture import BossFixture

from backend.extensions import db
from backend.models.equipment import CatalogSource

TIERS = [[1.75, "S"], [1.4, "A"], [0.9, "B"], [0.6, "C"], [0.25, "D"], [0.01, "E"]]
KNOTS = {"knots": [{"stageMaxVal": "1", "stageMaxGrowVal": "10", "adjPt_maxGrowVal": "1"},
                   {"stageMaxVal": "9", "stageMaxGrowVal": "26", "adjPt_maxGrowVal": "1"},
                   {"stageMaxVal": "99", "stageMaxGrowVal": "100", "adjPt_maxGrowVal": "1"}]}


def upgrades(limit, step=0.1):
    """Made-up upgrade levels: every level adds the same share of damage."""
    return [{"attack": {str(kind): 1 + step * level for kind in range(5)},
             "attributeScaling": dict.fromkeys(("str", "dex", "int", "fai", "arc"), 1)} for level in range(limit + 1)]


# A curve that rises in a straight line from 0 at attribute 1 to 0.98 at 99.
SHARED_TABLES = {"calcCorrectGraphs": {"0": [{"maxVal": 1, "maxGrowVal": 0, "adjPt": 1}, {"maxVal": 99, "maxGrowVal": 0.98, "adjPt": 1}]},
                 "attackElementCorrects": {"1": {"0": {"str": True, "dex": True}}}}


def worksheet_item(category, number, name, **stats):
    return {"category": category, "identity": [category, number], "name": name, "verified_stats": stats}


def hand(number, name, **stats):
    base = {"weight": 3, "base_damage": dict(physical=90, magic=0, fire=0, lightning=0, holy=0),
            "scaling_coefficients": {"strength": 0.6, "dexterity": 0}, "requirements": {"strength": 5}}
    return worksheet_item("weapon", number, name, **base | stats)


def export(name, reinforce, attack=90):
    return {"weaponName": name, "affinityId": 0, "weaponType": 13, "reinforceTypeId": reinforce,
            "attack": [[0, attack]], "statusSpEffectParamIds": [7, 0, 0],
            "attackElementCorrectId": 1, "calcCorrectGraphIds": {}}


def boss(name, dlc=False):
    resist = dict.fromkeys(("standard", "slash", "strike", "pierce", "magic", "fire", "lightning", "holy"), 10)
    return {"id": name, "name": name, "location": "Test Hall", "dlc": dlc, "hp": 1000, "wiki": "https://example.invalid/boss",
            "defense": dict.fromkeys(("physical", "magic", "fire", "lightning", "holy"), 105), "negation": resist,
            "status": {"poison": None, "rot": [200, 300], "bleed": [150], "frost": None, "sleep": None, "madness": None}}


def spell(name, faith=0, requires=True, **values):
    needs = [{"name": key, "amount": amount} for key, amount in (("Intelligence", 0), ("Faith", faith), ("Arcane", 0))]
    return {"id": name, "name": name, "cost": 12, "slots": 1, "effects": "Glows ", "requires": needs if requires else None} | values


def write_research(folder, **changes):
    """Write made-up research files and return their pinned list."""
    content = {
        "worksheet": {"capacity_curve_lead": KNOTS, "records": [
            hand(1, "Paper Of Swords"), hand(2, "Odd Blade"), hand(3, "Lost Blade", base_damage=None),
            worksheet_item("talisman", 4, "Arsenal Charm", weight=1), worksheet_item("talisman", 5, "Plain Ring", weight=1),
            worksheet_item("head", 6, "Paper Hat", weight=1, defenses={"physical": 1.5})]},
        "weapons": SHARED_TABLES | {"scalingTiers": TIERS, "reinforceTypes": {"0": upgrades(25), "1": upgrades(10)},
                    "statusSpEffectParams": {"7": {"7": 40}},
                    "weapons": [export("Paper of Swords", 0), export("Odd Blade", 1, 95), export("Lost Blade", 0)]},
        "bosses": {"bosses": [boss("Paper Knight"), boss("Later Knight", dlc=True)]},
        "talismans": [{"name": "Arsenal Charm", "effect": "Raises load"}, {"name": "Plain Ring", "effect": "Shines"}],
        "sorceries": [spell("Paper Comet", requires=False, effects=None)],
        "incantations": [spell("Paper Prayer", 15), spell("Lost Prayer"), spell("Ezykes's Decay", 23)],
        "equipment": [{"category": "talisman", "id": number, "name": name, "weight": "1.5"} for number, name in
                      ((4, "Arsenal Charm"), (7, "Arsenal Charm +1"), (8, "Plain Ring +1"), (9, None))],
        "texts": {"C:\\AccessoryInfo.fmg": {"7": "Greatly raises load ", "8": "Shines more"},
                  "C:\\GoodsInfo.fmg": {number: "Glows" for _, _, number, _ in EXTRA_SPELLS.values()}},
    } | changes
    for record in content["worksheet"]["records"]:
        record["verified_stats"] = {key: value for key, value in record["verified_stats"].items() if value is not None}
    files = {}
    for key, value in content.items():
        raw = json.dumps(value)
        name = f"{key}.js" if key == "weapons" else f"{key}.json"
        raw = f"const data = {raw};" if key == "weapons" else raw
        (Path(folder) / name).write_text(raw, encoding="utf-8")
        files[key] = (name, hashlib.sha256(raw.encode()).hexdigest())
    return files


class ResearchCatalogRules(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.files = write_research(self.folder)

    def rows(self):
        return {row["name"]: row for row in build_catalog(self.folder, self.files)[1]}

    def test_facts_from_every_source_are_joined(self):
        rows = self.rows()
        self.assertEqual(len(rows), 12 + len(EXTRA_SPELLS))
        sword = rows["Paper of Swords"]
        self.assertEqual((sword["item_type"], sword["reinforcement"], sword["stats"]["upgrade_max"]), ("Katana", "standard", 25))
        self.assertEqual(sword["stats"]["status_buildup"]["blood_loss"], 40)
        self.assertEqual(sword["stats"]["status_buildup"]["poison"], 0)
        self.assertEqual(sword["stats"]["scaling"], {"strength": "C", "dexterity": "-"})
        self.assertNotIn("notes", sword["stats"])
        self.assertEqual(rows["Odd Blade"]["reinforcement"], "somber")
        self.assertEqual(rows["Plain Ring"]["stats"]["effect"], "Shines")
        self.assertEqual([rows[name]["stats"]["load_neutral"] for name in ("Arsenal Charm", "Plain Ring")], [False, True])
        self.assertEqual(rows["Arsenal Charm"]["stats"]["load_effect"], {"multiplier": 1.15})
        self.assertNotIn("load_effect", rows["Plain Ring"]["stats"])

    def test_items_missing_from_the_worksheet_are_added_once(self):
        rows = self.rows()
        self.assertEqual(rows["Arsenal Charm"]["stats"]["weight"], 1)
        charm, ring = rows["Arsenal Charm +1"], rows["Plain Ring +1"]
        self.assertEqual((charm["game_id"], charm["stats"]["effect"], charm["stats"]["load_effect"]),
                         (7, "Greatly raises load", {"multiplier": 1.17}))
        self.assertEqual((ring["stats"]["weight"], ring["stats"]["load_neutral"]), (1.5, True))
        self.assertEqual(rows["Flame Sling"]["stats"]["requirements"]["faith"], 10)
        self.assertNotIn("Ezykes's Decay", rows)

    def test_disputed_and_missing_values_are_labelled(self):
        rows = self.rows()
        self.assertIn("differs between sources", rows["Odd Blade"]["stats"]["notes"][0])
        self.assertEqual(rows["Odd Blade"]["stats"]["base_damage"]["physical"], 90)
        self.assertIn("sources disagree", rows["Lost Blade"]["stats"]["notes"][0])
        self.assertNotIn("base_damage", rows["Lost Blade"]["stats"])

    def test_spells_keep_unknown_requirements_unknown(self):
        rows = self.rows()
        prayer, lost, comet = (rows[name] for name in ("Paper Prayer", "Lost Prayer", "Paper Comet"))
        self.assertEqual((prayer["category"], comet["category"]), ("incantation", "sorcery"))
        self.assertEqual(prayer["stats"]["requirements"], {"intelligence": 0, "faith": 15, "arcane": 0})
        self.assertEqual([prayer["stats"][key] for key in ("fp_cost", "memory_slots", "effect")], [12, 1, "Glows"])
        for row in (lost, comet):
            self.assertNotIn("requirements", row["stats"])
            self.assertIn("does not record", row["stats"]["notes"][0])

    def test_only_base_game_bosses_are_kept(self):
        rows = self.rows()
        self.assertNotIn("Later Knight", rows)
        stats = rows["Paper Knight"]["stats"]
        self.assertEqual(stats["status_response"]["poison"], "immune")
        self.assertEqual(stats["status_threshold"], {"scarlet_rot": 200, "blood_loss": 150})
        self.assertEqual(stats["damage_negation"]["physical"], 10)

    def test_changed_files_are_refused(self):
        (self.folder / "talismans.json").write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not the reviewed file"):
            build_catalog(self.folder, self.files)

    def test_attribute_curves_bend_both_ways(self):
        points = [{"maxVal": 1, "maxGrowVal": 0, "adjPt": 2}, {"maxVal": 51, "maxGrowVal": 0.5, "adjPt": -2}, {"maxVal": 101, "maxGrowVal": 1, "adjPt": 1}]
        curve = attribute_curve(points)
        self.assertEqual((len(curve), curve[0], curve[25], curve[50], curve[75]), (99, 0, 0.125, 0.5, 0.875))

    def test_load_curve_and_grades(self):
        curve = capacity_curve(KNOTS)
        self.assertEqual((len(curve), curve["1"], curve["5"], curve["9"], curve["99"]), (99, 10, 18, 26, 100))
        self.assertEqual([scaling_grade(value, TIERS) for value in (0, 0.01, 0.25, 0.89, 1.75)], ["-", "E", "D", "C", "S"])

    def test_only_a_local_test_database_is_accepted(self):
        url = make_url("postgresql+psycopg://user@127.0.0.1/runemind")
        self.assertEqual(safe_database_url("runemind_test_app", url).database, "runemind_test_app")
        for name in ("runemind", "runemind_test_", 'runemind_test_a"b', "postgres", None):
            with self.assertRaises(ValueError):
                safe_database_url(name, url)
        with self.assertRaises(ValueError):
            safe_database_url("runemind_test_app", url.set(host="db.example.invalid"))
        with self.assertRaises(ValueError):
            safe_database_url("runemind_test_app", url.set(database="runemind_test_app"))


class ResearchVisibility(BossFixture, unittest.TestCase):
    def test_private_rows_need_their_own_setting(self):
        with self.app.app_context():
            db.session.get(CatalogSource, "test").availability = "research"
            db.session.commit()
        self.assertNotIn("Glass Knight", self.page("/bosses"))
        self.assertNotIn("Test Sword", self.page("/equipment/catalog"))
        self.app.config["RESEARCH_CATALOG_ENABLED"] = True
        self.assertIn("Glass Knight", self.page("/bosses"))
        self.assertIn("Test Sword", self.page("/equipment/catalog"))


if __name__ == "__main__":
    unittest.main()
