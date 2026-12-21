"""Browser regression for the actual fictional Task 3A imported catalog."""

import hashlib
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

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from werkzeug.serving import make_server

from backend.app import create_app
from backend.extensions import db
from backend.task3a_import import SCHEMA_REVISION, check_address, populate

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.environ.get("RUNEMIND_TASK3A_BROWSER_DATABASE_URL")
INBOX = os.environ.get("RUNEMIND_BROWSER_MAILPIT")
PASSWORD = "PilotBrowserFixture123!"


class Task3ABrowserTests(unittest.TestCase):
    task = "3a"
    database_url = DATABASE_URL
    populate = staticmethod(populate)

    def test_imported_pilot_journey(self):
        if not self.database_url or not INBOX:
            self.skipTest("set the isolated pilot browser database and Mailpit inbox")
        from playwright.sync_api import expect, sync_playwright

        url = make_url(self.database_url)
        target = url.database
        check_address(url, target, task=self.task)
        inbox_url = urlsplit(INBOX)
        self.assertEqual(inbox_url.scheme, "http")
        self.assertIn(inbox_url.hostname, ("127.0.0.1", "localhost", "::1"))
        engine = create_engine(url, hide_parameters=True)
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT current_database()").scalar_one(), target)
            self.assertEqual(inspect(connection).get_table_names(), [])
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, SCHEMA_REVISION)

        pilot = ROOT / f"tests/fixtures/task{self.task}-pilot.json"
        report = self.populate(engine, target, pilot, hashlib.sha256(pilot.read_bytes()).hexdigest())
        self.assertEqual((report["equipment"], report["boss_encounters"], report["records_written"]), (14, 2, 16))
        logger = logging.getLogger("werkzeug")
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.ERROR)
        app = create_app({
            "SECRET_KEY": "pilot-browser-fixture-key", "SQLALCHEMY_DATABASE_URI": url,
            "CREATE_TEST_SCHEMA": False, "SESSION_COOKIE_SECURE": False,
            "MAIL_MODE": "smtp", "SMTP_HOST": "127.0.0.1", "SMTP_PORT": 1025, "SMTP_SECURITY": "local",
            "SMTP_FROM": "runemind@example.invalid", "SMTP_USERNAME": None, "SMTP_PASSWORD": None,
            "EQUIPMENT_ENABLED": True, "EQUIPMENT_PREVIEW_ENABLED": False, "CATALOG_TEST_FIXTURES": True,
        })
        server = make_server("127.0.0.1", 0, app, threaded=True)
        worker = Thread(target=server.serve_forever, daemon=True)
        root = f"http://127.0.0.1:{server.server_port}"
        app.config["PUBLIC_BASE_URL"] = root
        worker.start()

        def cleanup():
            server.shutdown()
            worker.join()
            server.server_close()
            with app.app_context():
                db.engine.dispose()

        self.addCleanup(cleanup)

        def verification_code(email):
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                with urlopen(f"{INBOX}/api/v1/messages", timeout=3) as response:
                    messages = json.load(response).get("messages") or []
                for message in messages:
                    if "verification code" in message["Subject"] and any(x["Address"] == email for x in message["To"]):
                        with urlopen(f"{INBOX}/api/v1/message/{message['ID']}", timeout=3) as response:
                            match = re.search(r"code is ([0-9]{6})", json.load(response)["Text"])
                        self.assertIsNotNone(match)
                        return match[1]
                time.sleep(0.2)
            self.fail("No synthetic verification email was delivered.")

        def login(page, username):
            page.goto(root + "/login")
            page.locator("#username").fill(username)
            page.locator("#password").fill(PASSWORD)
            page.get_by_role("button", name="Sign in", exact=True).click()
            expect(page).to_have_url(root + "/dashboard")

        def register(page):
            username = f"Pilot-{uuid4().hex[:8]}"
            email = f"{username.lower()}@example.invalid"
            page.goto(root + "/register")
            page.locator("#username").fill(username)
            page.locator("#email").fill(email)
            page.locator("#password").fill(PASSWORD)
            page.locator("#confirm-password").fill(PASSWORD)
            page.get_by_role("button", name="Register", exact=True).click()
            expect(page).to_have_url(root + "/verify-email")
            page.locator("#code").fill(verification_code(email))
            page.get_by_role("button", name="Verify email").click()
            page.get_by_role("link", name="Continue to sign in").click()
            login(page, username)
            return username

        def csrf(page):
            return {"X-CSRF-Token": page.locator('meta[name="csrf-token"]').get_attribute("content")}

        with sync_playwright() as pw:
            channel = os.environ.get("RUNEMIND_BROWSER_CHANNEL")
            browser = pw.chromium.launch(**({"channel": channel} if channel else {}))
            owner = browser.new_page()
            username = register(owner)
            owner.goto(root + "/characters/new")
            owner.locator("#name").fill("Pilot samurai")
            owner.locator("#starting-class").select_option("Samurai")
            owner.get_by_role("button", name="Use starting stats").click()
            owner.locator(".creation-actions").get_by_role("button", name="Create character").click()
            expect(owner.locator("#save-feedback")).to_contain_text("saved")
            owner.goto(root + "/characters")
            owner.locator("#character-detail").get_by_role("button", name="Set active").click()
            expect(owner.locator("#activation-message")).to_contain_text("updated")
            owner.goto(root + "/equipment")
            owner.locator("[data-open-build]").click()
            owner.locator("#build-name").fill("Pilot loadout")
            owner.get_by_role("button", name="Create build").click()
            expect(owner.get_by_role("heading", name="Pilot loadout")).to_be_visible()
            build = owner.url

            owner.locator("#right_1").get_by_role("link").click()
            if self.task in {"3b", "4"}:
                glass = owner.locator(".catalog-item").filter(has_text="Fictional Glass Blade")
                glass.get_by_text("All facts and source", exact=True).click()
                expect(glass.get_by_text("Acquisition", exact=True)).to_be_visible()
                expect(glass.locator("dl > div").filter(has_text="Acquisition")).to_contain_text("Unavailable")
            owner.get_by_role("searchbox", name="Search items").fill("Copper")
            owner.get_by_label("Category").select_option("weapon")
            owner.get_by_label("Reinforcement").select_option("standard")
            owner.get_by_role("button", name="Search", exact=True).click()
            expect(owner.locator(".catalog-item")).to_have_count(1)
            if self.task in {"3b", "4"}:
                expect(owner.locator(".catalog-item")).to_contain_text("Fictional Workshop")
                expect(owner.locator(".catalog-item")).to_contain_text("Synthetic test reward")
                expect(owner.locator(".catalog-item")).not_to_contain_text("Dexterity 0")
            item_id = owner.locator(".catalog-item input[name=item_id]").input_value()
            owner.get_by_role("button", name="Equip Fictional Copper Blade", exact=True).click()
            slot = owner.locator("#right_1")
            slot.get_by_text("Item details", exact=True).click()
            expect(slot.get_by_text("Strength 12 / 18 required")).to_be_visible()
            expect(owner.locator(".load-band")).to_have_text("Light")
            expect(owner.locator(".build-analysis")).to_contain_text("12 / 50")
            expect(owner.locator(".build-analysis")).to_contain_text(re.compile(r"24(?:\.0+)?%"))
            for width in (360, 768, 1080, 1366, 1920):
                owner.set_viewport_size({"width": width, "height": 900})
                details = slot.locator("details")
                for expanded in (False, True):
                    with self.subTest(width=width, expanded=expanded):
                        if (details.get_attribute("open") is not None) != expanded:
                            details.locator("summary").click()
                        heading = owner.locator(".build-analysis h3").first
                        expect(heading).to_have_text("Equipment load")
                        expect(heading).to_have_css("overflow-wrap", "normal")
                        expect(owner.locator(".load-band")).to_be_visible()
                        # Measure the rendered word itself. CSS declarations alone
                        # cannot establish whether glyphs wrap or overflow.
                        self.assertTrue(heading.evaluate("""element => {
                            const range = document.createRange();
                            const panel = element.closest('.build-analysis').getBoundingClientRect();
                            const text = element.lastChild;
                            range.setStart(text, 0);
                            range.setEnd(text, 'Equipment'.length);
                            const boxes = [...range.getClientRects()];
                            return boxes.length === 1 && boxes[0].left >= panel.left
                                && boxes[0].right <= panel.right;
                        }"""), "Equipment must occupy one line and fit in its panel")
                        self.assertTrue(owner.evaluate("""() => {
                            const panel = document.querySelector('.build-analysis');
                            const bounds = panel.getBoundingClientRect();
                            const contents = [...panel.querySelectorAll('h2, h3, p, a')];
                            // The decorative frame has intentional 2px corner
                            // overhangs. Check actual text and viewport instead.
                            return document.documentElement.scrollWidth <= innerWidth &&
                                contents.every(element => {
                                    const range = document.createRange();
                                    range.selectNodeContents(element);
                                    return [...range.getClientRects()].every(box =>
                                        box.left >= bounds.left && box.right <= bounds.right);
                                });
                        }"""), "Build and load panel must fit horizontally")
                        expect(owner.locator(".build-analysis")).to_contain_text("12 / 50")
                        expect(owner.locator(".build-analysis")).to_contain_text(re.compile(r"24(?:\.0+)?%"))
                        if screenshots := os.environ.get("RUNEMIND_BROWSER_SCREENSHOTS"):
                            destination = Path(screenshots)
                            destination.mkdir(parents=True, exist_ok=True)
                            state = "expanded" if expanded else "collapsed"
                            prefix = "" if self.task == "3a" else f"task{self.task}-"
                            heading.locator("..").screenshot(path=destination / f"{prefix}load-{width}-{state}.png")
            owner.set_viewport_size({"width": 1440, "height": 900})
            upgrade = slot.locator("input[name=upgrade_level]")
            upgrade.fill("25")
            slot.get_by_role("button", name="Save upgrade").click()
            expect(upgrade).to_have_value("25")
            self.assertEqual(owner.request.post(build + "/slots/right_1", headers=csrf(owner),
                                               form={"action": "upgrade", "upgrade_level": "26"}).status, 400)
            self.assertEqual(owner.request.post(build + "/slots/head", headers=csrf(owner),
                                               form={"item_id": item_id}).status, 400)
            owner.reload()
            expect(upgrade).to_have_value("25")

            owner.locator("#head").get_by_role("link").click()
            expect(owner.get_by_role("button", name="Equip Fictional Copper Blade", exact=True)).to_have_count(0)
            owner.get_by_role("searchbox", name="Search items").fill("Felt")
            owner.get_by_role("button", name="Search", exact=True).click()
            expect(owner.locator(".catalog-item")).to_have_count(1)
            owner.get_by_role("button", name="Equip Fictional Felt Hood", exact=True).click()
            expect(owner.locator("#head")).to_contain_text("Fictional Felt Hood")

            other = browser.new_page()
            register(other)
            self.assertEqual(other.request.get(build).status, 404)
            self.assertEqual(other.request.post(build + "/slots/right_1", headers=csrf(other),
                                               form={"action": "remove"}).status, 404)
            # A new browser context and login must re-read the saved build.
            owner.close()
            owner = browser.new_page()
            login(owner, username)
            owner.goto(build)
            expect(owner.locator("#right_1")).to_contain_text("Fictional Copper Blade")
            expect(owner.locator("#right_1 input[name=upgrade_level]")).to_have_value("25")
            expect(owner.locator("#head")).to_contain_text("Fictional Felt Hood")
            if self.task in {"3b", "4"}:
                # Promote only the disposable browser fixture, via the existing
                # audited command, to exercise the private analysis view.
                owner_id = owner.request.get(root + "/api/profile").json()["user_id"]
                result = app.test_cli_runner().invoke(args=["promote-admin", username, "--expect-id", str(owner_id)])
                self.assertEqual(result.exit_code, 0)
                login(owner, username)
                owner.goto(root + "/equipment/analysis?build=" + build.rsplit("/", 1)[-1])
                owner.locator("#analysis-boss").select_option(label="Fictional Quarry Sentinel (Quarry Gate, New Game)")
                owner.get_by_role("button", name="Compare build").click()
                expect(owner.get_by_text("Fictional Quarry Gate", exact=True)).to_be_visible()
                expect(owner.get_by_text("Health (journey 1)", exact=True)).to_be_visible()
                expect(owner.get_by_text("1,000", exact=True)).to_be_visible()
                # Every player can open their own analysis, but not one for somebody else's build.
                self.assertEqual(other.request.get(root + "/equipment/analysis").status, 200)
                self.assertEqual(other.request.get(root + "/equipment/analysis?build=" + build.rsplit("/", 1)[-1]).status, 404)
                if self.task == "4":
                    boss_group = owner.locator(".recommendation-group").last
                    expect(owner.get_by_role("heading", name="Boss-specific alternatives")).to_be_visible()
                    expect(boss_group.locator(".recommendation-option").first).to_contain_text("Fictional Glass Blade")
                    expect(boss_group.locator(".recommendation-option").first).to_contain_text("Recorded".lower(), ignore_case=True)
                    option = boss_group.locator(".recommendation-option").first
                    option.get_by_text("How the score adds up", exact=True).click()
                    expect(option.get_by_text(re.compile(r"^Damage:"))).to_be_visible()
                    for width in (360, 768, 1080, 1366, 1920):
                        owner.set_viewport_size({"width": width, "height": 900})
                        self.assertTrue(owner.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
                        expect(option.get_by_role("link", name=re.compile("Open .* in the catalog"))).to_be_visible()
                        if screenshots := os.environ.get("RUNEMIND_BROWSER_SCREENSHOTS"):
                            destination = Path(screenshots)
                            destination.mkdir(parents=True, exist_ok=True)
                            option.screenshot(path=destination / f"task4-recommendation-{width}.png")
                    option.get_by_role("link", name="Compare in simulator").click()
                    expect(owner.locator("#sim-alt option:checked")).to_have_text("Fictional Glass Blade")
                    expect(owner.locator("#sim-boss option:checked")).to_contain_text("Quarry Gate")
                    owner.go_back()
                    option.get_by_role("link", name=re.compile("Open .* in the catalog")).click()
                    expect(owner.locator(".catalog-item")).to_contain_text("Fictional Glass Blade")
                    owner.goto(build + "/simulation")
                    expect(owner.get_by_role("heading", name="Combat simulation")).to_be_visible()
                    if owner.locator("#sim-slot").input_value() != "right_1":
                        owner.locator("#sim-slot").select_option("right_1")
                    owner.locator("input[name=duration]").fill("17")
                    owner.locator("#sim-boss").select_option(index=1)
                    owner.wait_for_url("**refresh=1**")
                    expect(owner.locator("input[name=duration]")).to_have_value("17")
                    expect(owner.locator("#sim-alt")).to_have_value("all")
                    owner.locator("#sim-alt").select_option(label="Fictional Glass Blade")
                    owner.locator("input[name=duration]").fill("12")
                    owner.locator("input[name=trials]").fill("5")
                    owner.get_by_role("button", name="Run simulation").click()
                    expect(owner.locator(".simulation-result")).to_have_count(2)
                    expect(owner.locator("#combat-chart")).to_be_visible()
                    self.assertEqual(other.request.get(build + "/simulation").status, 404)
                    for width in (360, 768, 1080, 1366, 1920):
                        owner.set_viewport_size({"width": width, "height": 900})
                        self.assertTrue(owner.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
                        expect(owner.locator("#combat-chart")).to_be_visible()
                        # The original pilot has incomplete damage and requirement evidence.
                        expect(owner.locator(".duel-delta")).to_have_count(0)
                        expect(owner.locator(".simulation-result").first).to_contain_text("Partial evidence")
                        if screenshots:
                            owner.locator(".simulation-results").screenshot(path=destination / f"combat-{width}.png")
                    dashboard = browser.new_page(storage_state=owner.context.storage_state())
                    dashboard.goto(root + "/dashboard")
                    for width in (360, 768, 1080, 1366, 1920):
                        dashboard.set_viewport_size({"width": width, "height": 900})
                        self.assertTrue(dashboard.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
                        if screenshots:
                            dashboard.screenshot(path=destination / f"dashboard-{width}.png", full_page=True)
                    dashboard.goto(root + "/equipment")
                    expect(dashboard.locator(".build-card-name").first).to_be_visible()
                    for width in (360, 768, 1080, 1366, 1920):
                        dashboard.set_viewport_size({"width": width, "height": 900})
                        self.assertTrue(dashboard.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
                        if screenshots:
                            dashboard.screenshot(path=destination / f"builds-{width}.png", full_page=True)
                    dashboard.close()
                    owner.set_viewport_size({"width": 360, "height": 900})
                    toggle = owner.locator(".menu-toggle")
                    toggle.focus()
                    owner.keyboard.press("Space")
                    expect(toggle).to_have_attribute("aria-expanded", "true")
                    owner.keyboard.press("Escape")
                    expect(toggle).to_have_attribute("aria-expanded", "false")
                    expect(toggle).to_be_focused()
                    owner.goto(build)
                    expect(owner.locator("#right_1")).to_contain_text("Fictional Copper Blade")
                    expect(owner.locator("#right_1 input[name=upgrade_level]")).to_have_value("25")
                result = app.test_cli_runner().invoke(args=["revoke-admin", username, "--expect-id", str(owner_id)])
                self.assertEqual(result.exit_code, 0)
            if screenshots := os.environ.get("RUNEMIND_BROWSER_SCREENSHOTS"):
                destination = Path(screenshots)
                destination.mkdir(parents=True, exist_ok=True)
                owner.screenshot(path=destination / f"task{self.task}-imported-pilot.png", full_page=True)
            browser.close()
