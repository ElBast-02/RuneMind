"""Which picture a page shows, who may open a real one, and the download, checked with made-up files."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from boss_fixture import BossFixture

from backend import item_pictures
from backend.extensions import db
from backend.models.equipment import CATEGORIES
from backend.research_catalog import WEAPON_TYPES
from backend.services.pictures import file_name, icon

PNG = item_pictures.PNG_START + b"made up"
SWORD_PICTURE = "/equipment/pictures/weapon/test-sword.png"


class IconRules(unittest.TestCase):
    def test_every_weapon_type_has_its_own_icon(self):
        for name in WEAPON_TYPES.values():
            with self.subTest(name):
                self.assertEqual(icon("weapon", name), f"images/icons/{file_name(name)}.svg")

    def test_an_unknown_type_falls_back_to_the_category(self):
        self.assertEqual(icon("weapon", "Paper Fan"), "images/icons/weapon.svg")
        self.assertEqual(icon("head"), "images/icons/head.svg")
        self.assertIsNone(icon("consumable"))

    def test_every_icon_has_a_credit(self):
        folder = Path(item_pictures.PROJECT_ROOT) / "backend/static/images/icons"
        credits = (folder / "CREDITS.md").read_text(encoding="utf-8")
        for path in folder.glob("*.svg"):
            self.assertIn(f"| {path.stem} |", credits)

    def test_names_become_safe_file_names(self):
        self.assertEqual(file_name("Radagon's Soreseal"), file_name("Radagon\u2019s Soreseal"))
        self.assertEqual(file_name("../..\\Secret"), "secret")


class PicturePages(BossFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for path in ("weapon/test-sword.png", "boss/glass-knight.png"):
            target = Path(folder.name) / path
            target.parent.mkdir()
            target.write_bytes(PNG)
        (Path(folder.name).parent / "outside.png").write_bytes(PNG)
        self.addCleanup((Path(folder.name).parent / "outside.png").unlink)
        self.app.config.update(PICTURE_FOLDER=folder.name, RESEARCH_CATALOG_ENABLED=True)
        with self.app.app_context():
            self.add_item("weapon", "Other Blade", 504, {}, item_type="Katana")
            db.session.commit()

    def test_pages_show_the_real_picture_or_the_icon(self):
        catalog = self.page("/equipment/catalog")
        self.assertIn(SWORD_PICTURE, catalog)
        self.assertIn("images/icons/katana.svg", catalog)
        bosses = self.page("/bosses")
        self.assertIn("/equipment/pictures/boss/glass-knight.png", bosses)
        self.assertIn("images/icons/boss.svg", bosses)
        self.assertIn("/equipment/pictures/boss/glass-knight.png", self.page(f"/bosses/{self.boss}"))

    def test_a_signed_in_user_can_open_a_real_picture(self):
        with self.client.get(SWORD_PICTURE) as response:
            self.assertEqual((response.status_code, response.data), (200, PNG))
        self.assertEqual(self.client.get("/equipment/pictures/weapon/missing.png").status_code, 404)
        self.assertEqual(self.client.get("/equipment/pictures/..%2Foutside.png").status_code, 404)

    def test_a_visitor_cannot_open_a_real_picture(self):
        response = self.app.test_client().get(SWORD_PICTURE)
        self.assertNotEqual(response.status_code, 200)

    def test_real_pictures_stay_hidden_without_the_private_catalog(self):
        self.app.config["RESEARCH_CATALOG_ENABLED"] = False
        self.assertEqual(self.client.get(SWORD_PICTURE).status_code, 404)
        self.assertNotIn(SWORD_PICTURE, self.page("/equipment/catalog"))


class Download(unittest.TestCase):
    def test_every_group_is_a_known_category(self):
        self.assertLessEqual(set(item_pictures.GROUPS), set(CATEGORIES))

    def test_only_this_website_is_used(self):
        with self.assertRaises(ValueError):
            item_pictures.fetch("https://example.invalid/picture.png")

    def test_a_boss_form_uses_the_picture_of_its_boss(self):
        find = item_pictures.find_address
        addresses = {"glass-knight": "knight", "paper-duo": "duo", "erdtree-bow": "wrong"}
        self.assertEqual(find("boss", "Glass Knight (Shield)", addresses), "knight")
        self.assertEqual(find("boss", "Someone (Paper Duo)", addresses), "duo")
        self.assertIsNone(find("head", "Glass Knight (Altered)", addresses))
        self.assertIsNone(find("weapon", "Erdtree Bow", addresses))

    def test_pictures_are_saved_once_and_missing_ones_are_listed(self):
        site = item_pictures.SITE
        rows = [{"name": "Paper Sword", "image": site + "sword.png"}, {"name": "Odd Blade", "image": None},
                {"name": "Paper Photo", "image": site + "photo.png"}, {"name": "Broken Blade", "image": site + "broken.png"}]
        answers = {f"{site}api/weapons?limit=100&page=0": json.dumps({"data": rows}).encode(),
                   f"{site}api/weapons?limit=100&page=1": b'{"data": []}',
                   site + "sword.png": PNG, site + "broken.png": b"<html>",
                   site + "photo.png": item_pictures.JPEG_START}
        items = [("weapon", name) for name in ("Paper Sword", "Odd Blade", "Broken Blade", "Paper Photo")]
        with tempfile.TemporaryDirectory() as folder, patch.object(item_pictures, "fetch", side_effect=answers.__getitem__) as fetch:
            missing = item_pictures.download(items, folder, pause=0)
            self.assertEqual(missing, ["weapon: Odd Blade", "weapon: Broken Blade"])
            self.assertEqual((Path(folder) / "weapon/paper-sword.png").read_bytes(), PNG)
            self.assertTrue((Path(folder) / "weapon/paper-photo.jpg").is_file())
            fetch.reset_mock()
            self.assertEqual(item_pictures.download([items[0], items[3]], folder, pause=0), [])
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
