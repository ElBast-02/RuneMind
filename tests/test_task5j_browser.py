"""Follow one player through the simulator with the 23 made-up demo records, in a real browser.

The account is registered with a code from the Mailpit inbox. Everything in the database is made up.
"""

import json
import logging
import os
import re
import time
import unittest
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4

from sqlalchemy.engine import make_url
from werkzeug.serving import make_server

from backend.extensions import db
from backend.local_demo import prepare_demo
from backend.models.equipment import EquipmentAssignment
from backend.task3a_dev import development_app

DATABASE_URL = os.environ.get("RUNEMIND_TASK5J_BROWSER_DATABASE_URL")
INBOX = os.environ.get("RUNEMIND_BROWSER_MAILPIT")
PASSWORD = "DemoBrowserFixture123!"
WEAPON = "Fictional Ash Practice Sword"
QUARRY = "Fictional Quarry Sentinel (Quarry Gate, New Game)"
RIVER = "Fictional Quarry Sentinel (River Ford, New Game)"
NULL_WARDEN = "Fictional Null Warden (Abstention Arena, New Game)"


@unittest.skipUnless(DATABASE_URL and INBOX, "set the Task 5J browser database and the Mailpit inbox")
class Task5JBrowserTests(unittest.TestCase):
    def setUp(self):
        self.assertIn(urlsplit(INBOX).hostname, ("127.0.0.1", "localhost", "::1"))
        url = make_url(DATABASE_URL)
        self.assertEqual(prepare_demo(url), 23)
        logger = logging.getLogger("werkzeug")
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.ERROR)
        self.app = development_app(url, 0, 1025)
        server = make_server("127.0.0.1", 0, self.app, threaded=True)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.root = f"http://127.0.0.1:{server.server_port}"
        self.app.config["PUBLIC_BASE_URL"] = self.root

        def cleanup():
            server.shutdown()
            worker.join()
            server.server_close()
            with self.app.app_context():
                db.engine.dispose()

        self.addCleanup(cleanup)

    def verification_code(self, email):
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            with urlopen(f"{INBOX}/api/v1/messages", timeout=3) as response:
                messages = json.load(response).get("messages") or []
            for message in messages:
                if any(receiver["Address"] == email for receiver in message["To"]):
                    with urlopen(f"{INBOX}/api/v1/message/{message['ID']}", timeout=3) as response:
                        return re.search(r"code is ([0-9]{6})", json.load(response)["Text"])[1]
            time.sleep(0.2)
        self.fail("The verification email did not arrive.")

    def register(self, page, expect):
        name = f"Demo-{uuid4().hex[:8]}"
        email = f"{name.lower()}@example.invalid"
        page.goto(self.root + "/register")
        page.locator("#username").fill(name)
        page.locator("#email").fill(email)
        page.locator("#password").fill(PASSWORD)
        page.locator("#confirm-password").fill(PASSWORD)
        page.get_by_role("button", name="Register", exact=True).click()
        expect(page).to_have_url(self.root + "/verify-email")
        page.locator("#code").fill(self.verification_code(email))
        page.get_by_role("button", name="Verify email").click()
        page.get_by_role("link", name="Continue to sign in").click()
        page.locator("#username").fill(name)
        page.locator("#password").fill(PASSWORD)
        page.get_by_role("button", name="Sign in", exact=True).click()
        expect(page).to_have_url(self.root + "/dashboard")

    def saved_equipment(self):
        with self.app.app_context():
            return [tuple(row) for row in db.session.execute(db.select(EquipmentAssignment.__table__))]

    def test_simulator_follows_the_boss_and_keeps_the_build(self):
        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            self.register(page, expect)

            page.goto(self.root + "/characters/new")
            page.locator("#name").fill("Demo samurai")
            page.locator("#starting-class").select_option("Samurai")
            page.get_by_role("button", name="Use starting stats").click()
            page.locator(".creation-actions").get_by_role("button", name="Create character").click()
            expect(page.locator("#save-feedback")).to_contain_text("saved")
            page.goto(self.root + "/characters")
            page.locator("#character-detail").get_by_role("button", name="Set active").click()
            expect(page.locator("#activation-message")).to_contain_text("updated")
            page.goto(self.root + "/equipment")
            page.locator("[data-open-build]").click()
            page.locator("#build-name").fill("Demo loadout")
            page.get_by_role("button", name="Create build").click()
            expect(page.get_by_role("heading", name="Demo loadout")).to_be_visible()
            build = page.url
            page.locator("#right_1").get_by_role("link").click()
            page.get_by_role("searchbox", name="Search items").fill("Practice")
            page.get_by_role("button", name="Search", exact=True).click()
            page.get_by_role("button", name=f"Equip {WEAPON}", exact=True).click()
            expect(page.locator("#right_1")).to_contain_text(WEAPON)
            before = self.saved_equipment()
            self.assertTrue(before)

            page.goto(build + "/simulation")
            alternatives = page.locator("#sim-alt")
            results = page.locator(".simulation-result")

            def choose_boss(name):
                with page.expect_navigation():
                    page.locator("#sim-boss").select_option(label=name)
                expect(page.locator("#sim-boss option:checked")).to_have_text(name)

            def alternative_names():
                return [name for name in alternatives.locator("option").all_inner_texts() if name.startswith("Fictional")]

            # The current weapon and the three best alternatives fight, each with a rank.
            choose_boss(QUARRY)
            page.locator("input[name=duration]").fill("17")
            page.locator("input[name=trials]").fill("5")
            page.get_by_role("button", name="Run simulation").click()
            expect(results).to_have_count(4)
            expect(results.locator(".duel-label")).to_have_text(["Current", "Rank 1", "Rank 2", "Rank 3"])
            expect(results.first.get_by_role("heading")).to_have_text(WEAPON)
            compared = results.locator("h3").all_inner_texts()

            # A weapon after the best three can still be chosen by hand.
            others = [name for name in alternative_names() if name not in compared]
            self.assertGreaterEqual(len(others), 1)
            alternatives.select_option(label=others[0])
            page.get_by_role("button", name="Run simulation").click()
            expect(results).to_have_count(2)
            expect(results.locator("h3")).to_have_text([WEAPON, others[0]])

            # Another boss clears the old choice and results, and keeps the settings.
            choose_boss(RIVER)
            expect(results).to_have_count(0)
            expect(alternatives).to_have_value("all")
            self.assertNotIn("Fictional Glass Blade", alternative_names())
            expect(page.locator("input[name=duration]")).to_have_value("17")
            expect(page.locator("input[name=trials]")).to_have_value("5")

            # Nothing hurts the Null Warden, so RuneMind suggests nothing.
            choose_boss(NULL_WARDEN)
            self.assertEqual(alternative_names(), [])
            expect(alternatives).to_have_value("")
            expect(page.get_by_text("No other item that fits your build")).to_be_visible()
            expect(page.locator("input[name=duration]")).to_have_value("17")
            page.get_by_role("button", name="Run simulation").click()
            expect(results).to_have_count(1)
            expect(results.first).to_contain_text("Won 0 of 5 fights")
            if folder := os.environ.get("RUNEMIND_BROWSER_SCREENSHOTS"):
                Path(folder).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=Path(folder) / "task5j-null-warden.png", full_page=True)

            self.assertEqual(self.saved_equipment(), before)
            page.goto(build)
            expect(page.locator("#right_1")).to_contain_text(WEAPON)
            browser.close()


if __name__ == "__main__":
    unittest.main()
