"""Run RuneMind with equipment enabled against the prepared local PostgreSQL database."""

import secrets

from .app import create_app
from .config import get_database_url


def main():
    original = get_database_url()
    name = "runemind_equipment_task5"
    if (original.database == name or original.get_backend_name() != "postgresql"
            or original.host not in {"localhost", "127.0.0.1", "::1"}):
        raise RuntimeError("The configured project database must differ from the equipment development target.")
    app = create_app({
        "SQLALCHEMY_DATABASE_URI": original.set(database=name),
        "EQUIPMENT_ENABLED": True,
        "SECRET_KEY": secrets.token_hex(32),
        "SESSION_COOKIE_NAME": "runemind_equipment_session",
        "SESSION_COOKIE_SECURE": False,
        "MAIL_MODE": "smtp",
        "SMTP_HOST": "127.0.0.1",
        "SMTP_PORT": 1025,
        "SMTP_SECURITY": "local",
        "SMTP_USERNAME": None,
        "SMTP_PASSWORD": None,
        "SMTP_FROM": "runemind@example.invalid",
        "PUBLIC_BASE_URL": "http://127.0.0.1:5002",
    })
    app.run(host="127.0.0.1", port=5002)


if __name__ == "__main__":
    main()
