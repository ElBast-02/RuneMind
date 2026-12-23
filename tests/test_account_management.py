import unittest
from urllib.parse import parse_qs, urlsplit

from auth_fixture import AuthFixture

from backend.extensions import db
from backend.models import Character, User
from backend.models.account import Activity, PasswordReset
from backend.models.character import STARTING_CLASSES


class AccountManagementTests(AuthFixture, unittest.TestCase):
    old_password = "Password123!"
    new_password = "Updated456!"

    def setUp(self):
        super().setUp()
        self.app.config["PUBLIC_BASE_URL"] = "http://127.0.0.1:5001"

    def register(self, name="Player"):
        email = f"{name.lower()}@example.invalid"
        response = self.client.post("/api/register", json={
            "username": name, "email": email,
            "password": self.old_password, "confirm_password": self.old_password,
        })
        self.assertEqual(response.status_code, 201)
        self.verify_latest()
        return response.json["user_id"], email

    def sign_in(self, name="Player", password=None, *, client=None):
        return (client or self.client).post("/api/login", json={
            "username": name, "password": password or self.old_password,
        })

    def issue_token(self, email):
        response = self.client.post("/api/password-reset/request", json={"email": email})
        self.assertEqual(response.status_code, 202)
        link = urlsplit(self.app.extensions["mail_outbox"][-1]["reset_link"])
        self.assertEqual(link.query, "")
        return response, parse_qs(link.fragment)["token"][0]

    def reset(self, token, password=None):
        password = password or self.new_password
        return self.client.post("/api/password-reset/complete", json={
            "token": token, "password": password, "confirm_password": password,
        })

    def test_reset_is_generic_single_use_and_revokes_other_sessions(self):
        _, email = self.register()
        other = self.app.test_client()
        self.assertEqual(self.sign_in(client=other).status_code, 200)
        known, token = self.issue_token(email)
        outbox_size = len(self.app.extensions["mail_outbox"])
        unknown = self.client.post("/api/password-reset/request", json={"email": "absent@example.invalid"})
        self.assertEqual((known.status_code, known.json), (unknown.status_code, unknown.json))
        self.assertEqual(len(self.app.extensions["mail_outbox"]), outbox_size)
        with self.app.app_context():
            self.assertNotEqual(PasswordReset.query.one().digest, token)
        self.assertEqual(self.reset(token, "weak").status_code, 400)
        self.assertEqual(self.reset("A" * 43).status_code, 400)
        self.assertEqual(other.get("/api/profile").status_code, 200)
        self.assertEqual(self.reset(token).status_code, 200)
        self.assertEqual(self.reset(token).status_code, 400)
        self.assertEqual(other.get("/api/profile").status_code, 401)
        self.assertEqual(self.sign_in().status_code, 401)
        self.assertEqual(self.sign_in(password=self.new_password).status_code, 200)
        self.assertEqual(self.client.get("/reset-password").headers["Referrer-Policy"], "no-referrer")

    def test_expired_and_replaced_reset_tokens(self):
        _, email = self.register()
        _, old = self.issue_token(email)
        _, current = self.issue_token(email)
        self.assertEqual(self.reset(old).status_code, 400)
        with self.app.app_context():
            PasswordReset.query.one().expires_at = 0
            db.session.commit()
        self.assertEqual(self.reset(current).status_code, 400)
        self.assertEqual(self.sign_in().status_code, 200)

    def test_unavailable_transport_does_not_claim_delivery(self):
        _, email = self.register()
        self.app.config["MAIL_MODE"] = "disabled"
        response = self.client.post("/api/password-reset/request", json={"email": email})
        self.assertEqual(response.status_code, 503)
        self.assertIn("unavailable", response.json["error"])
        with self.app.app_context():
            self.assertEqual(PasswordReset.query.count(), 0)

    def test_profile_wording_for_older_and_verified_accounts(self):
        user_id, _ = self.register()
        self.assertEqual(self.sign_in().status_code, 200)
        verified = self.client.get("/profile").get_data(as_text=True)
        for page in (verified, self.client.get("/settings").get_data(as_text=True)):
            self.assertRegex(page, r'class="email-status"><svg [^>]*><use href="[^"]*#verified"></use></svg> Verified</span>')
            self.assertNotIn("Not verified", page)
        self.assertRegex(verified, r"<dt>Account created</dt><dd>\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC</dd>")

        # Older accounts have the "legacy" status and no creation date.
        with self.app.app_context():
            user = db.session.get(User, user_id)
            user.verification_status = "legacy"
            user.created_at = None
            db.session.commit()
        older_client = self.app.test_client()
        self.assertEqual(self.sign_in(client=older_client).status_code, 200)
        older = older_client.get("/profile").get_data(as_text=True)
        for page in (older, older_client.get("/settings").get_data(as_text=True)):
            self.assertIn('<span class="email-status">Not verified</span>', page)
            self.assertNotIn("#verified", page)
        self.assertIn("<dt>Account created</dt><dd>Not recorded</dd>", older)
        with self.app.app_context():
            self.assertEqual(db.session.get(User, user_id).verification_status, "legacy")

    def test_settings_password_change_and_username(self):
        _, email = self.register()
        _, token = self.issue_token(email)
        self.assertEqual(self.sign_in().status_code, 200)
        profile = self.client.get("/profile").get_data(as_text=True)
        self.assertIn(email, profile)
        self.assertIn("Account Settings", profile)
        self.assertNotIn("Admin Dashboard", profile)
        self.assertNotIn("<dt>Role</dt>", profile)
        self.assertEqual(self.client.get("/settings").status_code, 200)
        self.assertEqual(self.client.post("/api/settings/username", json={"username": "Renamed"}).status_code, 200)
        updated = self.client.get("/api/profile").json
        self.assertEqual((updated["username"], updated["email"]), ("Renamed", email))
        payload = {"password": self.new_password, "confirm_password": self.new_password}
        route = "/api/settings/password"
        self.assertEqual(self.client.post(route, json=payload | {"current_password": "wrong"}).status_code, 400)
        self.assertEqual(self.client.post(route, json=payload | {"current_password": self.old_password}).status_code, 200)
        self.assertEqual(self.client.get("/api/profile").status_code, 401)
        self.assertEqual(self.reset(token).status_code, 400)
        self.assertEqual(self.sign_in("Renamed", self.new_password).status_code, 200)
        self.assertIn("Username updated", self.client.get("/activity").get_data(as_text=True))

    def test_settings_refuse_a_bad_new_password(self):
        self.register()
        self.sign_in()
        cases = [
            ("weak", "weak", "password"),
            ("nouppercase1!", "nouppercase1!", "password"),
            (self.new_password, "Different456!", "confirm_password"),
            (None, None, "confirm_password"),
        ]
        for password, confirmation, field in cases:
            with self.subTest(password=password):
                response = self.client.post("/api/settings/password", json={
                    "current_password": self.old_password,
                    "password": password, "confirm_password": confirmation,
                })
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json["field"], field)
        # Nothing changed: the player is still signed in and the old password still works.
        self.assertEqual(self.client.get("/api/profile").status_code, 200)
        self.assertEqual(self.sign_in().status_code, 200)

    def test_settings_refuse_a_bad_new_username(self):
        self.register("Other")
        self.register()
        self.sign_in()
        cases = [("", 400), ("   ", 400), ("a" * 51, 400), (123, 400), ("Other", 409)]
        for name, status in cases:
            with self.subTest(name=name):
                response = self.client.post("/api/settings/username", json={"username": name})
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json["field"], "username")
                self.assertEqual(self.client.get("/api/profile").json["username"], "Player")

    def test_admin_promotion_and_scoped_activity(self):
        admin_id, _ = self.register("Elbast")
        user_id, _ = self.register()
        self.assertEqual(self.sign_in().status_code, 200)
        self.assertEqual(self.client.get("/admin").status_code, 403)
        self.assertEqual(self.client.get("/admin?event=login&q=Elbast").status_code, 403)
        runner = self.app.test_cli_runner()
        self.assertNotEqual(runner.invoke(args=["promote-admin", "Elbas", "--expect-id", str(admin_id)]).exit_code, 0)
        self.assertNotEqual(runner.invoke(args=["promote-admin", "Elbast", "--expect-id", str(user_id)]).exit_code, 0)
        result = runner.invoke(args=["promote-admin", "Elbast", "--expect-id", str(admin_id)])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(runner.invoke(args=["promote-admin", "Elbast", "--expect-id", str(admin_id)]).exit_code, 0)
        with self.app.app_context():
            self.assertEqual(db.session.get(User, admin_id).role, "admin")
            self.assertEqual(db.session.get(User, user_id).role, "user")
            self.assertEqual(Activity.query.filter_by(event_type="admin_promote").count(), 1)
        activity = self.client.get("/activity?event=admin_promote").get_data(as_text=True)
        self.assertNotIn('value="admin_promote"', activity)
        self.assertNotIn('value="admin_revoke"', activity)
        self.assertNotIn("<strong>Administrator role granted", activity)
        self.assertIn("<strong>Sign-in attempt", activity)
        self.assertEqual(self.sign_in("Elbast").status_code, 200)
        self.assertIn("<dt>Role</dt><dd>Administrator</dd>", self.client.get("/profile").get_data(as_text=True))
        result = self.client.get("/admin?event=admin_promote&q=Elbast")
        self.assertEqual(result.status_code, 200)
        self.assertIn("<strong>Administrator role granted", result.get_data(as_text=True))
        self.assertNotIn("@example.invalid", result.get_data(as_text=True))
        revoked = runner.invoke(args=["revoke-admin", "Elbast", "--expect-id", str(admin_id)])
        self.assertEqual(revoked.exit_code, 0, revoked.output)
        self.assertEqual(self.client.get("/admin").status_code, 401)
        self.assertEqual(self.sign_in("Elbast").status_code, 200)
        self.assertEqual(self.client.get("/admin").status_code, 403)

    def test_character_edit_delete_ownership_and_audit(self):
        self.register()
        self.sign_in()
        values = dict(name="Twin", starting_class="Samurai", **STARTING_CLASSES["Samurai"])
        first = self.client.post("/api/characters", json=values).json["character_id"]
        second = self.client.post("/api/characters", json=values).json["character_id"]
        route = f"/api/characters/{first}"
        self.assertNotIn("<small>Roster slot", self.client.get("/dashboard").get_data(as_text=True))
        self.assertIn('value="Twin"', self.client.get(f"/characters/{first}/edit").get_data(as_text=True))
        self.assertEqual(self.client.put("/api/characters/active", json={"character_id": first}).status_code, 200)
        self.assertEqual(self.client.put(route, json=values | {"level": 10}).status_code, 400)
        self.assertEqual(self.client.put(route, json=values | {"name": "Changed"}).status_code, 200)
        self.assertIn("Changed", self.client.get("/dashboard").get_data(as_text=True))
        self.assertEqual(self.client.delete(route, json={}).status_code, 400)
        self.assertEqual(self.client.delete(route, json={"confirm": True}, headers={}).status_code, 400)
        self.client.post("/api/logout")
        self.register("Other")
        self.sign_in("Other")
        self.assertEqual(self.client.get(f"/characters/{first}/edit").status_code, 404)
        self.assertEqual(self.client.put(route, json=values).status_code, 404)
        self.assertEqual(self.client.delete(route, json={"confirm": True}).status_code, 404)
        self.assertNotIn("<strong>Character updated", self.client.get("/activity").get_data(as_text=True))
        self.sign_in()
        self.assertEqual(self.client.delete(route, json={"confirm": True}).status_code, 200)
        with self.app.app_context():
            self.assertIsNone(db.session.get(Character, first))
            self.assertIsNotNone(db.session.get(Character, second))
        page = self.client.get("/characters").get_data(as_text=True)
        self.assertIn("1 / 10 characters", page)
        self.assertNotIn("Changed", page)
        self.assertIn("Character deleted", self.client.get("/activity").get_data(as_text=True))

    def test_about_page_is_public_and_says_it_is_a_fan_project(self):
        page = self.client.get("/about")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Less tab-hopping. More boss-dropping.", page.get_data(as_text=True))
        self.assertIn("Next, we want to add gameplay analysis", page.get_data(as_text=True))
        self.assertIn("isn't affiliated with FromSoftware or Bandai Namco", page.get_data(as_text=True))
        self.assertIn('href="/about"', self.client.get("/login").get_data(as_text=True))

    def test_missing_page_answers_people_with_a_page_and_programs_with_json(self):
        page = self.client.get("/no-such-page", headers={"Accept": "text/html"})
        self.assertEqual(page.status_code, 404)
        self.assertIn("This page is lost", page.get_data(as_text=True))
        self.assertIn("Go to Sign in", page.get_data(as_text=True))
        for path, accept in (("/api/no-such-address", "text/html"), ("/no-such-page", "application/json")):
            answer = self.client.get(path, headers={"Accept": accept})
            self.assertEqual(answer.status_code, 404)
            self.assertEqual(answer.json, {"error": "Not found."})
