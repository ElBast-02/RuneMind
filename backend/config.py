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
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if overrides is not None:
        app.config.update(overrides)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Set SECRET_KEY before starting RuneMind.")
    if app.config.get("SQLALCHEMY_DATABASE_URI") is None:
        app.config["SQLALCHEMY_DATABASE_URI"] = get_database_url()
