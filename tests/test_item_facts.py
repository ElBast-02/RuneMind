import unittest

from boss_fixture import BossFixture

from backend.extensions import db
from backend.models.equipment import CatalogItem, CatalogSource


class ItemFacts(BossFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.app.config["RESEARCH_CATALOG_ENABLED"] = True
        with self.app.app_context():
            source = db.session.get(CatalogSource, "test")
            source.availability = "research"
            source.provenance = {"patch": "9.9", "facts": [{"facts": "Weights", "from": "Test guide", "terms": "Private use only",
                                                            "url": "https://example.invalid/guide"}]}
            db.session.get(CatalogItem, self.sword).stats = {
                "weight": 5.5, "requirements": {"strength": 11, "faith": 0}, "base_damage": {"fire": 0, "physical": 115},
                "scaling": {"strength": "D", "faith": "-"}, "scaling_coefficients": {"strength": 0.36, "faith": 0},
                "status_buildup": {"blood_loss": 45, "poison": 0}, "upgrade_max": 25, "notes": ["Sources differ here."]}
            self.add_item("head", "Paper Hat", 601, {"weight": 1.0, "defenses": {"physical": 1.5, "poise": 3}})
            self.add_item("talisman", "Plain Ring", 602, {"weight": 0.5})
            db.session.get(CatalogItem, self.boss).stats = {
                "health": 9572, "encounter": {"location": "Test Hall", "cycle": 1},
                "damage_negation": {"physical": 0, "fire": -20, "holy": 40},
                "status_response": {"poison": "immune", "blood_loss": "susceptible"}, "status_threshold": {"blood_loss": 334}}
            db.session.commit()

    def test_weapon_facts_leave_out_zeros_and_show_notes(self):
        page = self.page("/equipment/catalog?category=weapon")
        for text in ("Strength 11 </dd>", "Physical 115 </dd>", "Strength D </dd>", "Blood Loss 45 </dd>", "up to +25", "Sources differ here."):
            self.assertIn(text, page)
        for text in ("Faith 0", "Poison 0", "0.36", "Paper Hat"):
            self.assertNotIn(text, page)

    def test_armor_talisman_and_missing_facts(self):
        self.assertIn("Physical 1.5, Poise 3", self.page("/equipment/catalog?category=head"))
        self.assertIn("<dt>Effect</dt><dd>Unavailable</dd>", self.page("/equipment/catalog?q=ring"))

    def test_private_data_is_labelled_with_its_sources(self):
        for url in ("/equipment/catalog", "/bosses", f"/bosses/{self.boss}"):
            page = self.page(url)
            self.assertIn("Private research data for game version 9.9", page)
            self.assertIn("Test guide", page)

    def test_item_cards_link_to_the_sources_box_only(self):
        with self.app.app_context():
            item = db.session.get(CatalogItem, self.sword)
            item.stats = item.stats | {"evidence": "https://example.invalid/item", "stat_evidence": "https://example.invalid/stat"}
            db.session.commit()
        cards, sources = self.page("/equipment/catalog?category=weapon").split('<div id="sources">')
        self.assertIn('<a href="#sources">See data sources</a>', cards)
        self.assertNotIn("https://example.invalid", cards)
        self.assertIn("These links open other websites.", sources)
        self.assertIn('href="https://example.invalid/guide"', sources)

    def test_boss_facts_are_grouped_by_what_they_mean(self):
        page = self.page(f"/bosses/{self.boss}")
        for text in ("9,572", "<dt>Weak to</dt><dd>Fire 20%", "<dt>No resistance to</dt><dd>Physical", "<dt>Resists</dt><dd>Holy 40%",
                     "Blood Loss (334 buildup)", "<dt>Immune to</dt><dd>Poison"):
            self.assertIn(text, page)


if __name__ == "__main__":
    unittest.main()
