"""Open RuneMind with made-up items and bosses, so nobody needs the private item data.

python -m backend.local_demo --mailpit "path\\to\\mailpit.exe"

It creates its own database the first time. The main database is never opened.
"""

import argparse
import hashlib

from sqlalchemy import create_engine, select
from sqlalchemy.exc import SQLAlchemyError

from .config import PROJECT_ROOT
from .models.equipment import CatalogSource
from .research_catalog import create_database, safe_database_url
from .task3a_dev import development_app, find_mailpit, line_ending_digests, serve, verify_catalog
from .task3a_import import check_address
from .task3b_import import populate

DATABASE = "runemind_test_task5j_demo"
CATALOG = PROJECT_ROOT / "tests/fixtures/task5j-pilot.json"


def prepare_demo(url):
    """Create the database if needed and load the made-up items. Safe to repeat."""
    check_address(url, url.database, task="5j")  # Refuses every other database before anything is opened.
    create_database(url)
    engine = create_engine(url, hide_parameters=True)
    try:
        digest = hashlib.sha256(CATALOG.read_bytes()).hexdigest()
        with engine.connect() as connection:
            stored = set(connection.scalars(select(CatalogSource.digest)))
        if stored & (line_ending_digests(CATALOG) - {digest}):
            # An older demo was loaded with the other line endings. Its records must still match exactly.
            return verify_catalog(url, url.database)
        return populate(engine, url.database, CATALOG, digest, task="5j")["records_written"]
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mailpit", help="Path to the Mailpit executable")
    args = parser.parse_args()
    try:
        binary = find_mailpit(args.mailpit)
        url = safe_database_url(DATABASE)
        count = prepare_demo(url)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    except SQLAlchemyError as error:
        parser.error(f"PostgreSQL did not accept the connection or the change. {getattr(error, 'orig', error)}")
    serve(development_app, url, binary, f"{count} made-up items and bosses")


if __name__ == "__main__":
    main()
