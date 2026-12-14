import unittest

from auth_fixture import AuthFixture

from backend.models import User


class AuthenticationTests(AuthFixture, unittest.TestCase):

    def register_user(self):
        return self.client.post("/api/register", json={
            "username": "TestPlayer",
            "email": "test@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        })

    def test_health(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "ok")

    def test_registration(self):
        response = self.register_user()

        self.assertEqual(response.status_code, 201)

        with self.app.app_context():
            user = User.query.filter_by(
                email="test@example.com"
            ).first()

            self.assertIsNotNone(user)
            self.assertNotEqual(user.password_hash, "Password123!")
            self.assertTrue(user.check_password("Password123!"))

    def test_duplicate_registration(self):
        self.register_user()
        response = self.register_user()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(set(response.json["errors"]), {"username", "email"})

    def test_registration_reports_relevant_fields(self):
        valid = dict(
            username="TestPlayer", email="test@example.com",
            password="Password123!", confirm_password="Password123!",
        )
        for changes, field in (
            ({"username": " "}, "username"),
            ({"email": "bad-address"}, "email"),
            ({"confirm_password": "different"}, "confirm_password"),
            ({"password": "weak", "confirm_password": "weak"}, "password"),
        ):
            with self.subTest(field=field):
                result = self.client.post("/api/register", json=valid | changes)
                self.assertEqual(result.status_code, 400)
                self.assertEqual(result.json["field"], field)

    def test_login(self):
        self.register_user()
        self.verify_latest()

        response = self.client.post("/api/login", json={
            "email": "test@example.com",
            "password": "Password123!"
        })

        self.assertEqual(response.status_code, 200)

    def test_invalid_login(self):
        self.register_user()

        response = self.client.post("/api/login", json={
            "email": "test@example.com",
            "password": "wrongpassword"
        })

        self.assertEqual(response.status_code, 401)

    def test_protected_profile(self):
        response = self.client.get("/api/profile")

        self.assertEqual(response.status_code, 401)

    def test_browser_redirects_keep_api_unauthorized_response(self):
        headers = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
        for path in ("/", "/dashboard", "/characters", "/characters/new"):
            self.assertEqual(self.client.get(path, headers=headers).location, "/login")
        self.assertEqual(self.client.get("/api/profile", headers=headers).status_code, 401)
        self.assertEqual(self.client.get("/", headers={"Accept": "*/*"}).json["status"], "running")

    def test_logout(self):
        self.register_user()
        self.verify_latest()

        self.client.post("/api/login", json={
            "email": "test@example.com",
            "password": "Password123!"
        })

        response = self.client.post("/api/logout")

        self.assertEqual(response.status_code, 200)

        profile_response = self.client.get("/api/profile")

        self.assertEqual(profile_response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
