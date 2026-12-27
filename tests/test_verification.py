import re
import unittest
from unittest.mock import patch

from auth_fixture import AuthFixture

from backend.extensions import db
from backend.models import User
from backend.models.verification import VerificationChallenge
from backend.services import verification


class VerificationTests(AuthFixture, unittest.TestCase):
    def register(self, **changes):
        data = {
            "username": "RuneKeeper",
            "email": "rune@example.invalid",
            "password": "RuneKeeper1!",
            "confirm_password": "RuneKeeper1!",
        }
        return self.client.post("/api/register", json=data | changes)

    def login(self):
        return self.client.post("/api/login", json={
            "username": "RuneKeeper", "password": "RuneKeeper1!"
        })

    def test_password_policy_and_confirmation(self):
        for password in ("Aa1!", "rune1234!", "RUNE1234!", "RuneKeep!", "RuneKeep123",
                         "Aa1!" + "x" * 125):
            with self.subTest(password=password):
                self.assertEqual(
                    self.register(password=password, confirm_password=password).status_code, 400
                )
        for changes in ({"confirm_password": "Mismatched1!"},
                        {"confirm_password": None}, {"email": "invalid@"}):
            with self.subTest(changes=changes):
                self.assertEqual(self.register(**changes).status_code, 400)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 0)

    def test_username_and_email_are_each_unique(self):
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.register(email="different@example.invalid").status_code, 409)
        self.assertEqual(self.register(username="Other", email="RUNE@EXAMPLE.INVALID").status_code, 409)

    def test_code_storage_and_verified_username_login(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        delivered = self.app.extensions["mail_outbox"][-1]
        code = delivered["code"]
        self.assertEqual(delivered["email"], "rune@example.invalid")
        self.assertIsNotNone(re.fullmatch(r"[0-9]{6}", code))
        self.assertNotIn("code", response.json)
        self.assertNotIn("digest", response.json)
        with self.app.app_context():
            user = db.session.get(User, response.json["user_id"])
            challenge = db.session.get(VerificationChallenge, user.id)
            self.assertEqual(user.verification_status, "pending")
            self.assertNotEqual(challenge.digest, code)
            self.assertEqual(challenge.digest, verification.digest(user.id, user.email, code))
        self.assertEqual(self.login().status_code, 403)
        self.assertEqual(self.client.get("/api/profile").status_code, 401)
        self.assertEqual(self.client.get("/verify-email").status_code, 200)
        self.verify_latest()
        with self.app.app_context():
            self.assertEqual(User.query.one().verification_status, "verified")
            self.assertEqual(VerificationChallenge.query.count(), 0)
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.client.get("/api/profile").status_code, 200)

    def test_pending_account_can_resume_in_a_new_browser(self):
        self.assertEqual(self.register().status_code, 201)
        self.client = self.app.test_client()
        self.assertEqual(self.client.get("/verify-email").status_code, 302)
        self.assertEqual(self.login().status_code, 403)
        self.assertEqual(self.client.get("/verify-email").status_code, 200)
        self.verify_latest()

    def test_expiry_at_five_minutes_and_resend_cooldown(self):
        with patch.object(verification, "now", return_value=1000):
            self.assertEqual(self.register().status_code, 201)
        original = self.app.extensions["mail_outbox"][-1]["code"]
        with patch.object(verification, "now", return_value=1059):
            blocked = self.client.post("/api/resend-verification")
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.headers["Retry-After"], "1")
        with patch.object(verification, "now", return_value=1060):
            resend = self.client.post("/api/resend-verification")
        self.assertEqual(resend.status_code, 200)
        self.assertNotEqual(self.app.extensions["mail_outbox"][-1]["code"], original)
        with patch.object(verification, "now", return_value=1061):
            rejected = self.client.post("/api/verify-email", json={"code": original})
        self.assertIn("Incorrect", rejected.json["error"])
        with patch.object(verification, "now", return_value=1360):
            expired = self.client.post("/api/verify-email", json={
                "code": self.app.extensions["mail_outbox"][-1]["code"]
            })
        self.assertIn("expired", expired.json["error"])

    def test_wrong_attempt_limit_and_reset_after_resend(self):
        with patch.object(verification, "now", return_value=1000):
            self.assertEqual(self.register().status_code, 201)
            correct = self.app.extensions["mail_outbox"][-1]["code"]
            wrong = "000000" if correct != "000000" else "111111"
            for _ in range(4):
                self.assertEqual(self.client.post("/api/verify-email", json={"code": wrong}).status_code, 400)
            self.assertEqual(self.client.post("/api/verify-email", json={"code": wrong}).status_code, 429)
            self.assertEqual(self.client.post("/api/verify-email", json={"code": correct}).status_code, 429)
        with patch.object(verification, "now", return_value=1060):
            self.assertEqual(self.client.post("/api/resend-verification").status_code, 200)
            self.verify_latest()

    def test_email_failure_rolls_back_new_account_and_challenge(self):
        self.app.config["MAIL_MODE"] = "disabled"
        self.assertEqual(self.register().status_code, 503)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 0)
            self.assertEqual(VerificationChallenge.query.count(), 0)

    def test_email_failure_preserves_previous_code(self):
        with patch.object(verification, "now", return_value=1000):
            self.assertEqual(self.register().status_code, 201)
        self.app.config["MAIL_MODE"] = "disabled"
        with patch.object(verification, "now", return_value=1060):
            self.assertEqual(self.client.post("/api/resend-verification").status_code, 503)
            self.verify_latest()

    def test_csrf_is_session_bound(self):
        token = self.client.get("/api/csrf").json["csrf_token"]
        self.assertEqual(self.client.post("/api/register", json={}, headers={}).status_code, 400)
        other = self.app.test_client()
        response = other.post("/api/register", json={}, headers={"X-CSRF-Token": token})
        self.assertIn("session token", response.json["error"])

    def test_verification_and_resend_rate_limits_survive_new_sessions(self):
        for endpoint, threshold in (("/api/verify-email", 30), ("/api/resend-verification", 12)):
            for _ in range(threshold):
                client = self.app.test_client()
                self.assertEqual(client.post(endpoint, json={}).status_code, 400)
            limited = self.app.test_client().post(endpoint, json={})
            self.assertEqual(limited.status_code, 429)
            self.assertGreater(int(limited.headers["Retry-After"]), 0)
