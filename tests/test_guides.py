import unittest
from unittest.mock import patch

from auth_fixture import AuthFixture

from backend.services import build_insight


class Guides(AuthFixture, unittest.TestCase):
    def page(self):
        response = self.client.get("/guides")
        self.assertEqual(response.status_code, 200)
        return " ".join(response.get_data(as_text=True).split())

    def test_visitors_can_read_the_real_limits(self):
        page = self.page()
        for text in ("Getting started", "<td>Leyndell</td><td>90</td><td>40</td><td>+15</td>", "<td>Well Prepared</td><td>85 or more</td>",
                     "100% or more gets through", "70% or less gets through", "<td>A+</td><td>95 or more</td>", "<td>Arcane</td><td>45</td>"):
            self.assertIn(text, page)

    def test_the_page_follows_a_changed_rule(self):
        with patch.object(build_insight, "WEAK_UP_TO", 0.6):
            self.assertIn("60% or less gets through", self.page())


if __name__ == "__main__":
    unittest.main()
