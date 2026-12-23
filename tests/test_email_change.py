import unittest
from unittest.mock import patch

from auth_fixture import AuthFixture

from backend.extensions import db
from backend.models import User
from backend.models.account import Activity, PasswordReset
from backend.models.verification import VerificationChallenge
from backend.services import verification
from backend.services.email import DeliveryError

PASSWORD = "Password123!"
OLD = "player@example.invalid"
NEW = "new@example.invalid"


class EmailChangeTests(AuthFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.app.config["PUBLIC_BASE_URL"] = "http://127.0.0.1:5001"
        self.register("Player", OLD)
        self.sign_in(self.client)
        self.outbox = self.app.extensions["mail_outbox"]

    def register(self, name, email):
        response = self.client.post("/api/register", json={
            "username": name, "email": email, "password": PASSWORD, "confirm_password": PASSWORD,
        })
        self.assertEqual(response.status_code, 201)
        self.verify_latest()

    def sign_in(self, client, name="Player"):
        response = client.post("/api/login", json={"username": name, "password": PASSWORD})
        self.assertEqual(response.status_code, 200)

    def ask(self, email=NEW, password=PASSWORD):
        return self.client.post("/api/settings/email", json={"email": email, "current_password": password})

    def confirm(self, code, email=NEW):
        return self.client.post("/api/settings/email/confirm", json={"email": email, "code": code})

    def current_email(self):
        return self.client.get("/api/profile").json["email"]

    def test_email_changes_only_after_the_code(self):
        self.client.post("/api/password-reset/request", json={"email": OLD})
        other_device = self.app.test_client()
        self.sign_in(other_device)

        self.assertEqual(self.ask(" New@Example.invalid ").status_code, 200)
        self.assertEqual(self.outbox[-1]["email"], NEW)
        self.assertEqual(self.current_email(), OLD)

        self.assertEqual(self.confirm(self.outbox[-1]["code"]).status_code, 200)
        self.assertEqual(self.current_email(), NEW)
        self.assertEqual(self.outbox[-1], {"email": OLD, "notice": "email_changed"})
        self.assertEqual(other_device.get("/api/profile").status_code, 401)
        with self.app.app_context():
            self.assertEqual(PasswordReset.query.count(), 0)
            self.assertEqual(VerificationChallenge.query.count(), 0)
        for email, status in ((OLD, 401), (NEW, 200)):
            response = self.app.test_client().post("/api/login", json={"email": email, "password": PASSWORD})
            self.assertEqual(response.status_code, status)
        activity = self.client.get("/activity").get_data(as_text=True)
        self.assertIn("<strong>Email address change</strong>", activity)
        self.assertNotIn(NEW, activity)

    def test_refused_requests_send_no_code(self):
        self.register("Other", "other@example.invalid")
        self.sign_in(self.client)
        sent = len(self.outbox)
        cases = [
            (NEW, "wrong", 400, "current_password"),
            (NEW, None, 400, "current_password"),
            ("not an email", PASSWORD, 400, "email"),
            (f"{'a' * 120}@example.invalid", PASSWORD, 400, "email"),
            (None, PASSWORD, 400, "email"),
            (OLD, PASSWORD, 400, "email"),
            ("other@example.invalid", PASSWORD, 409, "email"),
        ]
        for email, password, status, field in cases:
            with self.subTest(email=email, password=password):
                response = self.ask(email, password)
                self.assertEqual((response.status_code, response.json["field"]), (status, field))
        self.assertEqual(len(self.outbox), sent)
        self.assertEqual(self.current_email(), OLD)

    def test_visitors_and_missing_csrf_are_refused(self):
        visitor = self.app.test_client()
        for route in ("/api/settings/email", "/api/settings/email/confirm"):
            self.assertEqual(visitor.post(route, json={}).status_code, 401)
            self.assertEqual(self.client.post(route, json={}, headers={}).status_code, 400)

    def test_wrong_codes_lock_after_five_attempts(self):
        self.assertEqual(self.confirm("123456").status_code, 400)
        self.ask()
        code = self.outbox[-1]["code"]
        wrong = "000000" if code != "000000" else "111111"
        self.assertEqual([self.confirm(wrong).status_code for _ in range(5)], [400, 400, 400, 400, 429])
        self.assertEqual(self.confirm(code).status_code, 429)
        self.assertEqual(self.current_email(), OLD)

    def test_code_works_only_for_its_address_and_time(self):
        with patch.object(verification, "now", return_value=1000):
            self.ask("first@example.invalid")
            first = self.outbox[-1]["code"]
            self.assertEqual(self.confirm(first, "second@example.invalid").status_code, 400)
            self.ask()
            self.assertEqual(self.confirm(first, "first@example.invalid").status_code, 400)
        with patch.object(verification, "now", return_value=1300):
            expired = self.confirm(self.outbox[-1]["code"])
        self.assertEqual(expired.status_code, 400)
        self.assertIn("expired", expired.json["error"])
        self.assertEqual(self.current_email(), OLD)

    def test_address_taken_before_the_code_is_entered(self):
        self.ask()
        code = self.outbox[-1]["code"]
        with self.app.app_context():
            other = User(username="Other", email=NEW, verification_status="pending")
            other.set_password(PASSWORD)
            db.session.add(other)
            db.session.commit()
        self.assertEqual(self.confirm(code).status_code, 409)
        self.assertEqual(self.current_email(), OLD)

    def test_older_account_can_confirm_its_own_address(self):
        with self.app.app_context():
            User.query.one().verification_status = "legacy"
            db.session.commit()
        self.assertEqual(self.ask(OLD).status_code, 200)
        self.assertEqual(self.confirm(self.outbox[-1]["code"], OLD).status_code, 200)
        self.assertNotIn("notice", self.outbox[-1])
        with self.app.app_context():
            self.assertEqual(User.query.one().verification_status, "verified")

    def test_mail_failures(self):
        with patch("backend.services.verification.send_verification", side_effect=DeliveryError):
            self.assertEqual(self.ask().status_code, 503)
        with self.app.app_context():
            self.assertEqual(VerificationChallenge.query.count(), 0)
        self.ask()
        code = self.outbox[-1]["code"]
        # The change is saved even when the notice to the old address cannot be sent.
        with patch("backend.routes.account.send_email_changed", side_effect=DeliveryError):
            self.assertEqual(self.confirm(code).status_code, 200)
        self.assertEqual(self.current_email(), NEW)
        with self.app.app_context():
            self.assertTrue(Activity.query.filter_by(event_type="email_change", success=True).one())


if __name__ == "__main__":
    unittest.main()
