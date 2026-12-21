"""The runes a character holds."""

import unittest

from boss_fixture import BossFixture

from backend.models.character import CHARACTER_ATTRIBUTES, MAX_RUNES


class Runes(BossFixture, unittest.TestCase):
    def edit(self, **values):
        data = {"name": "Tarnished", "starting_class": None, "level": None, **dict.fromkeys(CHARACTER_ATTRIBUTES, 10)} | values
        return self.client.put(f"/api/characters/{self.character}", json=data)

    def runes(self):
        return self.client.get("/api/characters").json["characters"][0]["runes"]

    def test_runes_are_saved_kept_and_cleared(self):
        self.assertIsNone(self.runes())
        self.assertEqual(self.edit(runes=MAX_RUNES).status_code, 200)
        self.edit(name="Renamed")
        self.assertEqual(self.runes(), MAX_RUNES)
        self.edit(runes=None)
        self.assertIsNone(self.runes())

    def test_invalid_runes_change_nothing(self):
        self.edit(runes=0)
        for value in (-1, MAX_RUNES + 1, 1.5, "10", True):
            with self.subTest(value=value):
                response = self.edit(runes=value)
                self.assertEqual(response.status_code, 400)
                self.assertIn("Runes must be a whole number", response.json["error"])
        self.assertEqual(self.runes(), 0)

    def test_pages_show_the_runes_and_the_field(self):
        self.edit(runes=12345)
        self.assertIn("12,345 runes", self.client.get("/characters").get_data(as_text=True))
        self.assertIn('name="runes" min="0" max="999999999" step="1" value="12345"',
                      self.client.get(f"/characters/{self.character}/edit").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
