"""Prepare the private test database and open the normal RuneMind website with one command.

python -m backend.local_test --research "%USERPROFILE%\\RuneMind-Research" --mailpit "path\\to\\mailpit.exe"

The main database is never opened. Accounts and records in the test database are kept between runs.
"""

import argparse
import os
import secrets
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from .app import create_app
from .research_catalog import prepare_database, safe_database_url
from .task3a_dev import find_mailpit, local_settings, serve


def local_app(url, app_port, smtp_port):
    return create_app(local_settings(url, app_port, smtp_port) | {
        # A saved key keeps you signed in after a restart.
        "SECRET_KEY": os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        "SESSION_COOKIE_NAME": "runemind_local_test_session",
        "RESEARCH_CATALOG_ENABLED": True,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--research", type=Path, required=True, help="The private RuneMind-Research folder")
    parser.add_argument("--mailpit", help="Path to the Mailpit executable")
    parser.add_argument("--database", default="runemind_test_app")
    args = parser.parse_args()
    try:
        binary = find_mailpit(args.mailpit)
        url = safe_database_url(args.database)
        count = prepare_database(url, args.research)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    except SQLAlchemyError as error:
        parser.error(f"PostgreSQL did not accept the connection or the change. {getattr(error, 'orig', error)}")
    serve(local_app, url, binary, f"private test data, {count} catalog records")


if __name__ == "__main__":
    main()
