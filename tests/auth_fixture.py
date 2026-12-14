from flask.testing import FlaskClient

from backend.app import create_app
from backend.extensions import db


class CsrfClient(FlaskClient):
    def open(self, *args, **kwargs):
        if kwargs.get("method") in {"POST", "PATCH", "PUT", "DELETE"} and "headers" not in kwargs:
            token = self.get("/api/csrf").json["csrf_token"]
            kwargs["headers"] = {"X-CSRF-Token": token}
        return super().open(*args, **kwargs)


class AuthFixture:
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-only-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "MAIL_MODE": "mock",
        })
        self.app.test_client_class = CsrfClient
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.engine.dispose()

    def verify_latest(self):
        code = self.app.extensions["mail_outbox"][-1]["code"]
        response = self.client.post("/api/verify-email", json={"code": code})
        self.assertEqual(response.status_code, 200)
