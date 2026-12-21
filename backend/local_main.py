"""Open the main RuneMind website with a local inbox, so registration and password reset work.

python -m backend.local_main --mailpit "path\\to\\mailpit.exe"

It uses your main database and your .env settings. It never changes a table by itself.
"""

import argparse

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from .app import create_app
from .config import get_database_url
from .task3a_dev import find_mailpit, local_mail, serve
from .upgrade_main import check_main, newest_revision, revision_of


def main_app(url, app_port, smtp_port):
    return create_app(local_mail(app_port, smtp_port) | {
        "SQLALCHEMY_DATABASE_URI": check_main(url),
        "CREATE_TEST_SCHEMA": False,
    })


def check_revision(url):
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            if revision_of(connection) != newest_revision():
                raise ValueError("Upgrade the main database first with python -m backend.upgrade_main.")
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mailpit", help="Path to the Mailpit executable")
    args = parser.parse_args()
    try:
        binary = find_mailpit(args.mailpit)
        url = check_main(get_database_url())
        check_revision(url)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    except SQLAlchemyError as error:
        parser.error(f"PostgreSQL did not accept the connection. {getattr(error, 'orig', error)}")
    serve(main_app, url, binary, "your main database")


if __name__ == "__main__":
    main()
