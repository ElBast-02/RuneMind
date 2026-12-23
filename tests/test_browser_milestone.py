"""Browser smoke test with dedicated PostgreSQL and loopback Mailpit."""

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
from backend.equipment_release import PREVIOUS, release
from backend.extensions import db
from backend.import_equipment import read_catalog
from backend.models.character import STARTING_CLASSES
from backend.models.equipment import CatalogItem

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.environ.get("RUNEMIND_BROWSER_DATABASE_URL")
INBOX = os.environ.get("RUNEMIND_BROWSER_MAILPIT")
OLD_PASSWORD = "FixtureStart123!"
NEW_PASSWORD = "FixtureUpdated456!"


@unittest.skipUnless(DATABASE_URL and INBOX, "set the isolated browser database and Mailpit inbox")
class BrowserMilestoneTests(unittest.TestCase):
    def test_integrated_journeys(self):
        from playwright.sync_api import expect, sync_playwright

        logger = logging.getLogger("werkzeug")
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.ERROR)

        url = make_url(DATABASE_URL)
        self.assertEqual(url.get_backend_name(), "postgresql")
        self.assertRegex(url.database or "", r"^runemind_test_[a-z0-9_]+$")
        self.assertIn(url.host, ("127.0.0.1", "localhost", "::1"))
        inbox_url = urlsplit(INBOX)
        self.assertEqual(inbox_url.scheme, "http")
        self.assertIn(inbox_url.hostname, ("127.0.0.1", "localhost", "::1"))
        engine = create_engine(url, hide_parameters=True)
        self.addCleanup(engine.dispose)
        cfg = Config(str(ROOT / "alembic.ini"))
        with engine.begin() as connection:
            self.assertEqual(inspect(connection).get_table_names(), [], "Use a fresh browser database.")
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, PREVIOUS)
        manifest = ROOT / "tests" / "fixtures" / "equipment-catalog.json"
        release(engine, read_catalog(manifest, hashlib.sha256(manifest.read_bytes()).hexdigest(), fixture=True),
                fixture=True)
        with engine.begin() as connection:
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, "head")
        app = create_app({
            "SECRET_KEY": "synthetic-browser-fixture-key", "SQLALCHEMY_DATABASE_URI": url,
            "CREATE_TEST_SCHEMA": False, "SESSION_COOKIE_SECURE": False,
            "MAIL_MODE": "smtp", "SMTP_HOST": "127.0.0.1", "SMTP_PORT": 1025, "SMTP_SECURITY": "local",
            "SMTP_FROM": "runemind@example.invalid", "SMTP_USERNAME": None, "SMTP_PASSWORD": None,
            "EQUIPMENT_ENABLED": False, "EQUIPMENT_PREVIEW_ENABLED": True, "CATALOG_TEST_FIXTURES": True,
        })
        with app.app_context():
            db.session.add(CatalogItem(
                category="boss", game_id=2100000050, name="Synthetic boss",
                source_revision="task6-fixtures-v1", stats={"damage_negation": {"physical": -10}},
            ))
            db.session.commit()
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

        def inbox(email, subject):
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                with urlopen(f"{INBOX}/api/v1/messages", timeout=3) as response:
                    messages = json.load(response).get("messages") or []
                for message in messages:
                    if subject in message["Subject"] and any(x["Address"] == email for x in message["To"]):
                        with urlopen(f"{INBOX}/api/v1/message/{message['ID']}", timeout=3) as response:
                            return json.load(response)["Text"]
                time.sleep(0.2)
            self.fail(f"Mailpit received no synthetic message for {subject}.")

        def register(page, name, email):
            page.goto(root + "/register")
            page.locator("#username").fill(name)
            page.locator("#email").fill(email)
            page.locator("#password").fill(OLD_PASSWORD)
            page.locator("#confirm-password").fill(OLD_PASSWORD)
            page.get_by_role("button", name="Register", exact=True).click()
            expect(page).to_have_url(root + "/verify-email")
            if name.startswith("Player-"):
                capture(page, "verification")
            match = re.search(r"code is ([0-9]{6})", inbox(email, "verification code"))
            self.assertIsNotNone(match)
            page.locator("#code").fill(match[1])
            page.get_by_role("button", name="Verify email").click()
            page.get_by_role("link", name="Continue to sign in").click()

        def sign_in(page, username, password, *, remember=False):
            page.goto(root + "/login")
            page.locator("#username").fill(username)
            page.locator("#password").fill(password)
            if remember:
                page.get_by_role("checkbox", name="Remember this device").check()
            page.get_by_role("button", name="Sign in", exact=True).click()

        def csrf(page):
            return {"X-CSRF-Token": page.locator('meta[name="csrf-token"]').get_attribute("content")}

        screenshots = os.environ.get("RUNEMIND_BROWSER_SCREENSHOTS")

        def capture(page, name):
            if screenshots:
                destination = Path(screenshots)
                destination.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=destination / f"integrated-{name}.png", full_page=True)

        suffix = uuid4().hex[:8]
        user_name, admin_name = f"Player-{suffix}", f"Steward-{suffix}"
        email = f"{user_name.lower()}@example.invalid"
        with sync_playwright() as pw:
            channel = os.environ.get("RUNEMIND_BROWSER_CHANNEL")
            browser = pw.chromium.launch(**({"channel": channel} if channel else {}))
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(root + "/login")
            page.keyboard.press("Tab")
            expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
            page.keyboard.press("Tab")
            capture(page, "login")
            page.goto(root + "/register")
            capture(page, "registration")
            register(page, user_name, email)
            sign_in(page, user_name, OLD_PASSWORD, remember=True)
            expect(page).to_have_url(root + "/dashboard")
            session_cookie = next(cookie for cookie in page.context.cookies() if cookie["name"] == "session")
            self.assertGreater(session_cookie["expires"], time.time())
            capture(page, "dashboard")
            self.assertEqual(page.request.get(root + "/admin").status, 403)
            self.assertEqual(page.request.get(root + "/equipment").status, 404)

            page.goto(root + "/characters/new")
            page.locator("#name").fill("Fixture wanderer")
            page.locator("#starting-class").select_option("Samurai")
            page.get_by_role("button", name="Use starting stats").click()
            page.locator(".creation-actions").get_by_role("button", name="Create character").click()
            expect(page.locator("#save-feedback")).to_contain_text("saved")
            page.get_by_role("link", name="Edit Character").click()
            page.locator("#name").fill("Edited fixture")
            page.get_by_role("button", name="Save changes").click()
            expect(page.locator("#detail-heading")).to_contain_text("Edited fixture")
            page.locator("#character-detail").get_by_role("button", name="Set active").click()
            expect(page.locator("#activation-message")).to_contain_text("updated")
            capture(page, "character")
            page.goto(root + "/dashboard")
            capture(page, "dashboard")
            character = page.request.get(root + "/api/characters").json()["characters"][0]
            self.assertEqual(page.request.put(root + f"/api/characters/{character['id']}", headers=csrf(page), data={
                "name": "Edited fixture", "starting_class": "Samurai",
                **(STARTING_CLASSES["Samurai"] | {"vigor": 100}),
            }).status, 400)

            steward = browser.new_page()
            register(steward, admin_name, f"{admin_name.lower()}@example.invalid")
            sign_in(steward, admin_name, OLD_PASSWORD)
            expect(steward).to_have_url(root + "/dashboard")
            admin_id = steward.request.get(root + "/api/profile").json()["user_id"]
            result = app.test_cli_runner().invoke(args=["promote-admin", admin_name, "--expect-id", str(admin_id)])
            self.assertEqual(result.exit_code, 0, result.output)
            sign_in(steward, admin_name, OLD_PASSWORD)
            expect(steward).to_have_url(root + "/dashboard")
            steward.goto(root + "/admin")
            expect(steward.get_by_role("heading", name="Admin Dashboard")).to_be_visible()
            capture(steward, "admin")
            self.assertEqual(steward.request.get(root + "/equipment").status, 200)
            self.assertEqual(steward.request.get(root + "/equipment/analysis").status, 200)
            self.assertEqual(steward.request.put(root + f"/api/characters/{character['id']}",
                                                data={}, headers=csrf(steward)).status, 404)

            created = steward.request.post(root + "/api/characters", headers=csrf(steward), data={
                "name": "Steward fixture", "starting_class": "Samurai", **STARTING_CLASSES["Samurai"],
            })
            self.assertEqual(created.status, 201)
            self.assertEqual(steward.request.put(root + "/api/characters/active", headers=csrf(steward), data={
                "character_id": created.json()["character_id"],
            }).status, 200)
            steward.goto(root + "/equipment")
            steward.locator("[data-open-build]").click()
            steward.locator("#build-name").fill("Preview fixture")
            steward.get_by_role("button", name="Create build").click()
            steward.locator("#right_1").get_by_role("link").click()
            steward.get_by_role("button", name="Equip Test weapon 1", exact=True).click()
            steward.goto(root + "/equipment/analysis")
            expect(steward.get_by_text("you don't meet its requirements", exact=False)).to_be_visible()
            steward.get_by_label("Search bosses").fill("Synthetic")
            steward.get_by_role("button", name="Search", exact=True).click()
            steward.locator("#analysis-boss").select_option(label="Synthetic boss")
            steward.get_by_role("button", name="Compare build").click()
            expect(steward.get_by_text("-10% resistance to physical damage", exact=False)).to_be_visible()
            capture(steward, "analysis")

            # Exercise the released policy in this isolated test without publishing fixtures.
            app.config["EQUIPMENT_ENABLED"] = True
            page.goto(root + "/equipment")
            page.locator("[data-open-build]").click()
            page.locator("#build-name").fill("Fixture build")
            page.get_by_role("button", name="Create build").click()
            expect(page.get_by_role("heading", name="Fixture build")).to_be_visible()
            build = page.url
            page.locator("#right_1").get_by_role("link").click()
            page.get_by_role("button", name="Equip Test weapon 1", exact=True).click()
            expect(page.locator("#right_1")).to_contain_text("Test weapon 1")
            page.locator("#right_1 summary").get_by_text("Item details", exact=True).click()
            upgrade = page.locator("#right_1 input[name=upgrade_level]")
            upgrade.fill("5")
            page.locator("#right_1").get_by_role("button", name="Save upgrade").click()
            expect(upgrade).to_have_value("5")
            self.assertEqual(page.request.post(build + "/slots/right_1", headers=csrf(page),
                                               form={"action": "upgrade", "upgrade_level": "6"}).status, 400)
            page.reload()
            expect(page.locator("#right_1")).to_contain_text("Test weapon 1")
            expect(upgrade).to_have_value("5")
            self.assertEqual(steward.request.get(build).status, 404)
            capture(page, "equipment")
            for width in (1440, 1024, 768, 390, 320):
                page.set_viewport_size({"width": width, "height": 900})
                for path in ("/dashboard", "/characters", "/profile", "/settings", "/equipment",
                             "/login", "/register", "/forgot-password"):
                    page.goto(root + path)
                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, path))
                if width == 390:
                    page.goto(root + "/equipment")
                    capture(page, "mobile")
                steward.set_viewport_size({"width": width, "height": 900})
                for path in ("/admin", "/equipment/analysis"):
                    steward.goto(root + path)
                    self.assertTrue(steward.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, path))
                if width == 390:
                    capture(steward, "mobile-analysis")

            page.set_viewport_size({"width": 1440, "height": 900})
            page.goto(root + "/profile")
            capture(page, "profile")
            page.goto(root + "/settings")
            capture(page, "settings")
            email = f"new-{email}"
            page.locator("#new_email").fill(email)
            page.locator("#email_current_password").fill(OLD_PASSWORD)
            page.get_by_role("button", name="Send code").click()
            expect(page.locator("#email_code")).to_be_visible()
            code = re.search(r"code is ([0-9]{6})", inbox(email, "verification code"))
            self.assertIsNotNone(code)
            page.locator("#email_code").fill(code[1])
            page.get_by_role("button", name="Confirm new email").click()
            expect(page).to_have_url(root + "/profile")
            expect(page.locator(".account-facts")).to_contain_text(email)
            recovery = browser.new_page()
            recovery.goto(root + "/forgot-password")
            capture(recovery, "recovery")
            recovery.locator("#email").fill(email)
            recovery.get_by_role("button", name="Request reset link").click()
            reset = re.search(r"http://127\.0\.0\.1:\d+/reset-password#token=[A-Za-z0-9_-]+",
                              inbox(email, "Reset your RuneMind password"))
            self.assertIsNotNone(reset)
            recovery.goto(reset[0])
            recovery.locator("#password").fill(NEW_PASSWORD)
            recovery.locator("#confirm_password").fill(NEW_PASSWORD)
            recovery.get_by_role("button", name="Reset password").click()
            expect(recovery.get_by_role("link", name="Continue to Sign In")).to_be_visible()
            self.assertEqual(page.request.get(root + "/api/profile").status, 401)
            sign_in(recovery, user_name, OLD_PASSWORD)
            expect(recovery.locator("#message")).to_contain_text("Invalid")
            sign_in(recovery, user_name, NEW_PASSWORD)
            expect(recovery).to_have_url(root + "/dashboard")
            recovery.goto(build)
            expect(recovery.locator("#right_1")).to_contain_text("Test weapon 1")
            recovery.locator(".account-menu summary").click()
            recovery.locator("#logout-button").click()
            expect(recovery).to_have_url(root + "/login")
            self.assertEqual(recovery.request.get(root + "/api/profile").status, 401)
            result = app.test_cli_runner().invoke(args=["revoke-admin", admin_name, "--expect-id", str(admin_id)])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn(steward.request.get(root + "/equipment/analysis").status, (401, 403, 404))
            self.assertEqual(errors, [])
            browser.close()
