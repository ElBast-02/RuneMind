from time import time
import unittest

from auth_fixture import AuthFixture
from backend.extensions import db
from backend.models.account import LoginSession


class LoginSessionTests(AuthFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.credentials = {"username": "Fixture", "password": "Fixture123!"}
        response = self.client.post("/api/register", json={
            **self.credentials, "email": "fixture@example.invalid", "confirm_password": "Fixture123!",
        })
        self.assertEqual(response.status_code, 201)
        self.user_id = response.json["user_id"]

    def test_expiry_per_device_logout_and_revocation(self):
        self.verify_latest()
        regular, remembered, copied = (self.app.test_client() for _ in range(3))
        normal = regular.post("/api/login", json=self.credentials)
        self.assertEqual(normal.status_code, 200)
        self.assertNotIn("Expires=", normal.headers["Set-Cookie"])
        persistent = remembered.post("/api/login", json={**self.credentials, "remember": True})
        self.assertEqual(persistent.status_code, 200)
        self.assertIn("Expires=", persistent.headers["Set-Cookie"])
        self.assertIn("HttpOnly", persistent.headers["Set-Cookie"])
        self.assertIn("SameSite=Lax", persistent.headers["Set-Cookie"])
        cookie = remembered.get_cookie(self.app.config["SESSION_COOKIE_NAME"])
        copied.set_cookie(cookie.key, cookie.value)
        self.assertEqual(copied.get("/api/profile").status_code, 200)
        self.assertEqual(remembered.post("/api/logout").status_code, 200)
        self.assertEqual(copied.get("/api/profile").status_code, 401)
        self.assertEqual(regular.get("/api/profile").status_code, 200)
        with self.app.app_context():
            record = LoginSession.query.one()
            self.assertLess(record.expires_at - time(), 12 * 60 * 60 + 1)
            record.expires_at = int(time()) - 1
            db.session.commit()
        self.assertEqual(regular.get("/api/profile").status_code, 401)

    def test_sign_out_of_all_devices(self):
        self.verify_latest()
        route = "/api/settings/sign-out-everywhere"
        self.assertEqual(self.client.post(route).status_code, 401)
        self.client.post("/api/register", json={
            "username": "Other", "email": "other@example.invalid",
            "password": "Fixture123!", "confirm_password": "Fixture123!",
        })
        self.verify_latest()
        laptop, phone, other = (self.app.test_client() for _ in range(3))
        laptop.post("/api/login", json=self.credentials)
        phone.post("/api/login", json={**self.credentials, "remember": True})
        other.post("/api/login", json={"username": "Other", "password": "Fixture123!"})

        self.assertEqual(laptop.post(route, headers={}).status_code, 400)
        self.assertEqual(phone.get("/api/profile").status_code, 200)

        self.assertEqual(laptop.post(route).status_code, 200)
        self.assertEqual(laptop.get("/api/profile").status_code, 401)
        self.assertEqual(phone.get("/api/profile").status_code, 401)
        self.assertEqual(other.get("/api/profile").status_code, 200)

        self.assertEqual(laptop.post("/api/login", json=self.credentials).status_code, 200)
        self.assertIn("<strong>Signed out of all devices</strong>", laptop.get("/activity").get_data(as_text=True))

    def test_admin_prerequisites_do_not_disclose_email(self):
        cli = self.app.test_cli_runner()
        result = cli.invoke(args=["check-admin-candidate", "fIXTURE"], input="new@example.invalid\n")
        self.assertNotEqual(result.exit_code, 0)
        self.assertNotIn("new@example.invalid", result.output)
        self.assertNotEqual(cli.invoke(args=["promote-admin", "Fixture", "--expect-id", str(self.user_id)]).exit_code, 0)
        self.verify_latest()
        self.assertEqual(cli.invoke(args=["promote-admin", "Fixture", "--expect-id", str(self.user_id)]).exit_code, 0)
