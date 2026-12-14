"""Run a disposable local RuneMind instance with a localhost SMTP capture."""

import os
import re
import secrets
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from .app import create_app
from .config import PROJECT_ROOT, get_database_url
from .extensions import db


@contextmanager
def local_mail_app(public_base="http://127.0.0.1:5001"):
    with TemporaryDirectory(prefix="runemind-dev-") as directory:
        url = URL.create("sqlite", database=str(Path(directory) / "runemind.sqlite"))
        engine = create_engine(url)
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        try:
            with engine.connect() as connection:
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
        finally:
            engine.dispose()
        app = create_app({
            "SECRET_KEY": secrets.token_hex(32),
            "SQLALCHEMY_DATABASE_URI": url,
            "SESSION_COOKIE_SECURE": False,
            "MAIL_MODE": "smtp",
            "PUBLIC_BASE_URL": public_base,
            "SMTP_HOST": "127.0.0.1",
            "SMTP_PORT": 1025,
            "SMTP_SECURITY": "local",
            "SMTP_FROM": "runemind@example.invalid",
            "SMTP_USERNAME": None,
            "SMTP_PASSWORD": None,
        })
        try:
            yield app
        finally:
            with app.app_context():
                db.engine.dispose()


def development_app():
    """Open a dedicated, local PostgreSQL database for persistent development."""
    name = os.environ.get("RUNEMIND_DEV_DATABASE", "")
    base = get_database_url()
    if (base.get_backend_name() != "postgresql" or base.host not in {"127.0.0.1", "localhost", "::1"}
            or name == base.database or not re.fullmatch(r"runemind_dev_[a-z0-9_]{1,40}", name)):
        raise RuntimeError("Set RUNEMIND_DEV_DATABASE to a dedicated local runemind_dev_* database.")
    maintenance = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT", hide_parameters=True)
    try:
        with maintenance.connect() as connection:
            exists = connection.exec_driver_sql("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).scalar()
            if not exists:
                connection.exec_driver_sql(f"CREATE DATABASE {name}")
    finally:
        maintenance.dispose()
    url = base.set(database=name)
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            config = Config(str(PROJECT_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    finally:
        engine.dispose()
    return create_app({
        "SECRET_KEY": secrets.token_hex(32), "SQLALCHEMY_DATABASE_URI": url,
        "SESSION_COOKIE_NAME": "runemind_development_session", "SESSION_COOKIE_SECURE": False,
        "MAIL_MODE": "smtp", "SMTP_HOST": "127.0.0.1",
        "SMTP_PORT": int(os.environ.get("RUNEMIND_DEV_SMTP_PORT", "1025")),
        "SMTP_SECURITY": "local", "SMTP_FROM": os.environ.get("RUNEMIND_DEV_SMTP_FROM", "runemind@example.invalid"),
        "SMTP_USERNAME": None, "SMTP_PASSWORD": None,
        "PUBLIC_BASE_URL": "http://127.0.0.1:5001",
    })


def main():
    if os.environ.get("RUNEMIND_DEV_DATABASE"):
        development_app().run(host="127.0.0.1", port=5001, debug=False)
    else:
        with local_mail_app() as app:
            app.run(host="127.0.0.1", port=5001, debug=False)


if __name__ == "__main__":
    main()
