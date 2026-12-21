"""Guard the isolated launcher and its loopback port selection."""

import socket
import unittest
from unittest.mock import patch

from sqlalchemy.engine import make_url

from backend.local_main import main_app
from backend.local_test import local_app
from backend.task3a_dev import HOST, choose_ports, development_app, verify_catalog


class Task3AStartupTests(unittest.TestCase):
    def test_occupied_ports_produce_distinct_available_ports(self):
        with socket.socket() as listener:
            listener.bind((HOST, 0))
            listener.listen()
            occupied = listener.getsockname()[1]
            selected = choose_ports((occupied, 0, 0))
            self.assertNotIn(occupied, selected)
            self.assertEqual(len(set(selected)), 3)
            with socket.create_connection((HOST, occupied), timeout=1):
                client, _ = listener.accept()
                client.close()

    def test_protected_database_rejected_before_connect(self):
        for target in ("runemind", "runemind_dev_owner", "runemind_test_other"):
            url = make_url(f"postgresql://localhost/{target}")
            with self.subTest(target=target), patch("backend.task3a_dev.create_engine") as engine:
                with self.assertRaises(ValueError):
                    verify_catalog(url, target)
                engine.assert_not_called()
                with self.assertRaises(ValueError):
                    development_app(url, 5000, 1025)

    def test_explicit_isolated_configuration(self):
        url = make_url("postgresql://localhost/runemind_test_task3a_fixture")
        app = development_app(url, 5100, 1125)
        self.assertEqual(app.config["SQLALCHEMY_DATABASE_URI"], url)
        self.assertEqual(app.config["SMTP_HOST"], HOST)
        self.assertEqual(app.config["SMTP_PORT"], 1125)
        self.assertEqual(app.config["PUBLIC_BASE_URL"], "http://127.0.0.1:5100")
        self.assertTrue(app.config["CATALOG_TEST_FIXTURES"])
        self.assertFalse(app.config["CREATE_TEST_SCHEMA"])
        self.assertEqual(app.test_client().get("/api/health").status_code, 200)

    def test_the_test_website_uses_the_normal_app_with_private_data(self):
        url = make_url("postgresql://localhost/runemind_test_app")
        with patch.dict("os.environ", {"SECRET_KEY": "saved-key"}):
            app = local_app(url, 5100, 1125)
        self.assertEqual(app.config["SQLALCHEMY_DATABASE_URI"], url)
        self.assertEqual(app.config["SECRET_KEY"], "saved-key")
        self.assertTrue(app.config["RESEARCH_CATALOG_ENABLED"])
        self.assertFalse(app.config.get("CATALOG_TEST_FIXTURES"))

    def test_the_main_website_sends_mail_only_to_the_local_inbox(self):
        url = make_url("postgresql+psycopg://localhost/runemind")
        with patch.dict("os.environ", {"SECRET_KEY": "saved-key", "SMTP_HOST": "mail.example", "SMTP_PASSWORD": "x"}):
            app = main_app(url, 5100, 1125)
        self.assertEqual(app.config["SQLALCHEMY_DATABASE_URI"], url)
        self.assertEqual((app.config["MAIL_MODE"], app.config["SMTP_SECURITY"]), ("smtp", "local"))
        self.assertEqual((app.config["SMTP_HOST"], app.config["SMTP_PORT"]), (HOST, 1125))
        self.assertIsNone(app.config["SMTP_PASSWORD"])
        self.assertEqual(app.config["PUBLIC_BASE_URL"], "http://127.0.0.1:5100")
        self.assertFalse(app.config["CREATE_TEST_SCHEMA"])

    def test_the_main_website_refuses_every_other_database(self):
        for address in ("postgresql://localhost/runemind_test_app", "postgresql://db.example/runemind"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                main_app(make_url(address), 5100, 1125)
