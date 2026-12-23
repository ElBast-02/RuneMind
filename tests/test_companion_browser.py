"""Follow one player through bosses, readiness and recommendations in a real browser.

The catalog is made up. The website is the same one that backend.local_test starts.
"""

import logging
import os
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from sqlalchemy.engine import make_url
from werkzeug.serving import make_server

from test_research_catalog import KNOTS, SHARED_TABLES, TIERS, export, hand, upgrades, worksheet_item, write_research

from backend import research_catalog
from backend.extensions import db
from backend.local_test import local_app
from backend.models import User

DATABASE_URL = os.environ.get("RUNEMIND_COMPANION_BROWSER_DATABASE_URL")
PASSWORD = "CompanionFixture123!"
WIDTHS = {"desktop": 1440, "mobile": 390}


def made_up_catalog():
    with tempfile.TemporaryDirectory() as folder:
        files = write_research(folder, worksheet={"capacity_curve_lead": KNOTS, "records": [
            hand(1, "Paper Sword"), hand(2, "Steel Sword", base_damage=dict(physical=140, magic=0, fire=0, lightning=0, holy=0)),
            worksheet_item("head", 6, "Paper Hat", weight=1, defenses={"physical": 1.5}),
        ]}, weapons=SHARED_TABLES | {"scalingTiers": TIERS, "reinforceTypes": {"0": upgrades(25)}, "statusSpEffectParams": {"7": {"7": 40}},
                     "weapons": [export("Paper Sword", 0), export("Steel Sword", 0, 140)]}, equipment=[])
        return research_catalog.build_catalog(folder, files)


@unittest.skipUnless(DATABASE_URL, "set RUNEMIND_COMPANION_BROWSER_DATABASE_URL to run the player journey")
class PlayerJourney(unittest.TestCase):
    def setUp(self):
        url = make_url(DATABASE_URL)
        self.assertRegex(url.database, r"^runemind_test_[a-z0-9_]+$")
        with patch.object(research_catalog, "build_catalog", return_value=made_up_catalog()):
            research_catalog.prepare_database(url, "unused")
        logger = logging.getLogger("werkzeug")
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.ERROR)
        app = local_app(url, 0, 1025)
        with app.app_context():
            for name in ("Companion", "Stranger"):
                if User.query.filter_by(username=name).first():
                    continue
                user = User(username=name, email=f"{name.lower()}@example.invalid", verification_status="verified")
                user.set_password(PASSWORD)
                db.session.add(user)
            db.session.commit()
        server = make_server("127.0.0.1", 0, app, threaded=True)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.root = f"http://127.0.0.1:{server.server_port}"

        def cleanup():
            server.shutdown()
            worker.join()
            server.server_close()
            with app.app_context():
                db.engine.dispose()

        self.addCleanup(cleanup)

    def login(self, page, name):
        page.goto(self.root + "/login")
        page.locator("#username").fill(name)
        page.locator("#password").fill(PASSWORD)
        page.get_by_role("button", name="Sign in", exact=True).click()
        page.wait_for_url(self.root + "/dashboard")

    def check_layout(self, page, name):
        """No sideways scrolling, and no text squeezed into a narrow column, on a computer and a phone."""
        for size, width in WIDTHS.items():
            with self.subTest(page=name, size=size):
                page.set_viewport_size({"width": width, "height": 900})
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
                self.assertEqual(page.evaluate("""() => [...document.querySelectorAll('main p, main h2, main h4')]
                    .filter(element => element.offsetWidth && element.offsetWidth < 60 && element.innerText.length > 15)
                    .map(element => element.innerText)"""), [])
                if folder := os.environ.get("RUNEMIND_BROWSER_SCREENSHOTS"):
                    Path(folder).mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=Path(folder) / f"companion-{name}-{size}.png", full_page=True)
        page.set_viewport_size({"width": WIDTHS["desktop"], "height": 900})

    def test_forms_show_that_they_are_working(self):
        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            held = []
            line = page.locator("#loading")

            # A request sent by JavaScript, answered with an error.
            page.route("**/api/login", lambda route: held.append(route))
            page.goto(self.root + "/login")
            page.locator("#username").fill("Companion")
            page.locator("#password").fill("Wrong password 1!")
            button = page.get_by_role("button", name="Sign in", exact=True)
            button.click()
            expect(button).to_have_attribute("aria-busy", "true")
            expect(line).to_have_text("Loading…")
            held.pop().continue_()
            expect(page.locator("#message")).to_have_class("status status-error")
            expect(button).not_to_have_attribute("aria-busy", "true")
            expect(line).to_be_empty()
            page.unroute("**/api/login")

            # A plain form, sent only once. Status 204 keeps the browser on the same page.
            self.login(page, "Companion")
            page.goto(self.root + "/bosses")
            sent = []

            def answer(route):
                sent.append(route.request.url)
                route.fulfill(status=204)

            page.route("**/bosses?*", answer)
            button = page.get_by_role("button", name="Filter", exact=True)
            button.click()
            expect(button).to_have_attribute("aria-busy", "true")
            expect(line).to_have_text("Loading…")
            button.press("Enter")
            page.wait_for_timeout(300)
            self.assertEqual(len(sent), 1)

    def test_from_a_new_character_to_recommendations(self):
        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            self.login(page, "Companion")

            page.goto(self.root + "/characters/new")
            page.locator("#name").fill("Paper Samurai")
            page.locator("#starting-class").select_option("Samurai")
            page.get_by_role("button", name="Use starting stats").click()
            page.locator(".creation-actions").get_by_role("button", name="Create character").click()
            expect(page.locator("#save-feedback")).to_contain_text("saved")
            page.goto(self.root + "/characters")
            page.locator("#character-detail").get_by_role("button", name="Set active").click()
            expect(page.locator("#activation-message")).to_contain_text("updated")

            page.goto(self.root + "/equipment")
            add_card = page.locator(".add-build-card")
            add_card.click()
            expect(page.locator("#build-name")).to_be_focused()
            # Closing the form and using the same card again must open it again.
            page.locator("[data-open-build]").click()
            expect(page.locator("#build-name")).to_be_hidden()
            add_card.click()
            page.locator("#build-name").fill("Paper build")
            page.get_by_role("button", name="Create build").click()
            expect(page.get_by_role("heading", name="Paper build")).to_be_visible()
            build = page.url
            page.locator("#right_1").get_by_role("link").click()
            page.get_by_role("button", name="Equip Paper Sword", exact=True).click()

            # "Item details" looks clickable under the mouse and when reached with the Tab key.
            details = page.locator("#right_1 summary")
            page.mouse.move(0, 0)
            expect(details).to_have_css("text-decoration-line", "none")
            details.hover()
            expect(details).to_have_css("text-decoration-line", "underline")
            page.mouse.move(0, 0)
            expect(details).to_have_css("text-decoration-line", "none")
            page.locator("#right_1 .slot-pick").focus()
            page.keyboard.press("Tab")
            expect(details).to_be_focused()
            expect(details).to_have_css("text-decoration-line", "underline")
            expect(details).to_have_css("outline-style", "solid")

            page.get_by_role("link", name="Bosses").first.click()
            expect(page.get_by_text("Not Attempted").first).to_be_visible()
            self.check_layout(page, "bosses")
            page.get_by_role("link", name="Paper Knight").first.click()
            boss = page.url
            page.get_by_label("Attempts").first.fill("3")
            page.get_by_role("button", name="Save record").click()
            expect(page.locator(".equipment-heading")).to_contain_text("In Progress")
            page.get_by_label("Result").first.select_option("defeated")
            page.get_by_role("button", name="Save record").click()
            expect(page.locator(".equipment-heading")).to_contain_text("Defeated")
            expect(page.locator("#records")).to_contain_text("4 attempts in total")

            page.get_by_role("button", name="Rate my readiness").click()
            expect(page.locator(".readiness-result")).to_contain_text("/ 100")
            expect(page.locator(".readiness-result")).to_contain_text("Underprepared")
            expect(page.locator("#readiness")).to_contain_text("Vigor")
            self.check_layout(page, "boss")

            page.get_by_role("link", name="See build changes for this boss").click()
            expect(page.get_by_role("heading", name="Build Recommendations")).to_be_visible()
            expect(page.locator("#advice-right_1")).to_contain_text("Steel Sword")
            expect(page.get_by_role("heading", name="Next 10 levels")).to_be_visible()
            page.locator("#advice-head summary").first.click()
            expect(page.locator("#advice-head")).to_contain_text("Paper Hat")
            self.check_layout(page, "recommendations")
            advice = page.url

            page.goto(self.root + "/dashboard")
            expect(page.locator("main")).to_contain_text("Defeated")
            expect(page.locator("[data-rating-preview]")).to_contain_text("Underprepared")
            self.check_layout(page, "dashboard")
            self.assertEqual(errors, [])

            stranger = browser.new_context().new_page()
            self.login(stranger, "Stranger")
            for address in (build, advice):
                self.assertEqual(stranger.goto(address).status, 404)
            stranger.goto(boss)
            expect(stranger.locator("main")).not_to_contain_text("Paper Samurai")
            browser.close()


if __name__ == "__main__":
    unittest.main()
