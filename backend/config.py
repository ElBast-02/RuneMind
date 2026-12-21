import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env", override=False, interpolate=False)


def get_database_url():
    if database_url := os.environ.get("DATABASE_URL"):
        url = make_url(database_url)
        if url.drivername in {"postgres", "postgresql"}:
            return url.set(drivername="postgresql+psycopg")
        return url

    return URL.create(
        drivername="postgresql+psycopg",
        username=os.environ.get("PGUSER", "postgres"),
        password=os.environ.get("PGPASSWORD"),
        host=os.environ.get("PGHOST", "127.0.0.1"),
        port=int(os.environ.get("PGPORT", "5432")),
        database=os.environ.get("PGDATABASE", "runemind"),
    )


def configure_app(app, overrides=None):
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS={"hide_parameters": True},
        SESSION_COOKIE_HTTPONLY=True,
        PERMANENT_SESSION_LIFETIME=30 * 24 * 60 * 60,
        SESSION_REFRESH_EACH_REQUEST=False,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
        MAX_CONTENT_LENGTH=16 * 1024,
        MAIL_MODE=os.environ.get("MAIL_MODE", "disabled"),
        SMTP_HOST=os.environ.get("SMTP_HOST"),
        SMTP_PORT=int(os.environ.get("SMTP_PORT", "587")),
        SMTP_SECURITY=os.environ.get("SMTP_SECURITY", "starttls"),
        SMTP_FROM=os.environ.get("SMTP_FROM"),
        SMTP_USERNAME=os.environ.get("SMTP_USERNAME"),
        SMTP_PASSWORD=os.environ.get("SMTP_PASSWORD"),
        RESET_TOKEN_SECONDS=int(os.environ.get("RESET_TOKEN_SECONDS", "1800")),
        PUBLIC_BASE_URL=os.environ.get("PUBLIC_BASE_URL"),
        EQUIPMENT_ENABLED=os.environ.get("EQUIPMENT_ENABLED", "0") == "1",
        EQUIPMENT_PREVIEW_ENABLED=os.environ.get("EQUIPMENT_PREVIEW_ENABLED", "0") == "1",
        # Shows private, unapproved game data. Keep it off on any public server.
        RESEARCH_CATALOG_ENABLED=os.environ.get("RESEARCH_CATALOG_ENABLED", "0") == "1",
        # Real game pictures are copyrighted. This folder is ignored by Git.
        PICTURE_FOLDER=PROJECT_ROOT / "instance" / "item-pictures",
        CREATE_TEST_SCHEMA=True,
    )
    if overrides is not None:
        app.config.update(overrides)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Set SECRET_KEY before starting RuneMind.")
    if app.config["MAIL_MODE"] == "mock" and not app.testing:
        raise RuntimeError("Mock delivery requires a test application.")
    if not 1 <= app.config["RESET_TOKEN_SECONDS"] <= 86400:
        raise RuntimeError("RESET_TOKEN_SECONDS must be between 1 and 86400.")
    if app.config.get("SQLALCHEMY_DATABASE_URI") is None:
        app.config["SQLALCHEMY_DATABASE_URI"] = get_database_url()
