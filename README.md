# RuneMind

RuneMind is an Elden Ring companion website developed as a Computer Engineering graduation project.

The goal is to help players manage their characters, plan builds, and improve their gameplay.

## Features

### User Authentication (Implemented)
- Register a new account.
- Log in and log out.
- Secure password hashing using Werkzeug.
- User sessions using Flask-Login.
- Protected dashboard for authenticated users.
- Registration input validation.

### Character Management (Implemented)
- Create and save Elden Ring characters.
- Store character names and all eight attributes: Vigor, Mind, Endurance, Strength, Dexterity, Intelligence, Faith, and Arcane.
- Retrieve saved characters from PostgreSQL.
- Preserve character information after logout and login.
- Validate character names and attribute values.
- Restrict character management to authenticated users.
- Ensure users can retrieve only their own characters.

### Build Advisor (Planned)
- Character attribute and leveling recommendations.
- Weapon and equipment recommendations.
- Boss preparation assistance.

### Gameplay Analyzer (Planned)
- Machine learning-based gameplay analysis.
- Combat classification based on available labeled data.

## Technologies

- **Frontend:** HTML, CSS, JavaScript, Jinja2
- **Backend:** Python, Flask
- **Database:** PostgreSQL 19 with Flask-SQLAlchemy and Psycopg 3
- **Authentication:** Flask-Login and Werkzeug password hashing
- **Testing:** Python unittest
- **Continuous Integration:** GitHub Actions
- **Machine Learning:** Model and libraries to be selected after dataset inspection

## Requirements

- Python 3.11 or newer
- PostgreSQL 19 with the local `runemind` database available on port 5432
- Git (for cloning and version control)

## Installation

Clone the repository:

```cmd
git clone https://github.com/ElBast-02/RuneMind.git
cd RuneMind
```

Install the required Python libraries:

```cmd
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` in the project root. Set `PGUSER` to your PostgreSQL role and provide the password through `PGPASSWORD` in the ignored `.env` file or through a PostgreSQL password file. On Windows the standard password file is `%APPDATA%\postgresql\pgpass.conf`. The role needs access to the existing `runemind` database and permission to create or alter the RuneMind tables for migration. Set `SECRET_KEY` to a stable secret before starting Flask. Generate a value with `python -c "import secrets; print(secrets.token_hex(32))"` if you do not already have one. An existing `DATABASE_URL` takes precedence over the individual connection settings. Shell environment variables take precedence over `.env`.

## Project Structure

```text
backend/
  app.py                           Flask factory and development entry point
  config.py                        Environment, database, and session settings
  extensions.py                    Shared SQLAlchemy and Flask-Login objects
  models/                          User and Character database models
  routes/                          Auth, character API, and page Blueprints
  templates/                       Jinja pages
  static/css/                      Shared styles
  static/js/                       Browser scripts for the existing APIs
  migrate_character_attributes.py  Explicit SQLite-to-PostgreSQL import utility
docs/
  architecture.md                  Request flow and database lifecycle
  screens/                         Screen designs
instance/                          Ignored local SQLite database and backups
tests/                             Authentication and character integration tests
.github/workflows/                 CI checks
```

See [Architecture](docs/architecture.md) for module dependencies and database behavior.

## Migrate from SQLite

Run the import only when intentionally migrating from SQLite. Stop any running RuneMind instance before migration so writes stay on the same side of the cutover. From the project root, with PostgreSQL running and credentials configured, run:

```cmd
python backend\migrate_character_attributes.py
python backend\migrate_character_attributes.py --verify
```

The default source is `instance/runemind.db`. Use `--sqlite-path PATH` for a different source or to verify against the backup path printed by the migration. The migration creates a consistent SQLite backup alongside the source and imports users, password hashes, character IDs, and ownership in one PostgreSQL transaction. Existing values are preserved and missing new attributes default to 10. If the destination already contains rows, the import only succeeds when those rows match the snapshot exactly. Verification compares each source record with its PostgreSQL counterpart and permits additional rows added after cutover. Keep the original SQLite file and the backup.

## Run the Application

From the RuneMind project folder:

```cmd
python backend/app.py
```

Open the following pages:

- Registration: http://127.0.0.1:5000/register
- Login: http://127.0.0.1:5000/login
- Dashboard: http://127.0.0.1:5000/dashboard
- Character Management: http://127.0.0.1:5000/characters
- Health-check API: http://127.0.0.1:5000/api/health

The dashboard and character management page require authentication.

## Authentication

Users can register using a username, email address, and password.

Passwords are stored as secure hashes rather than plaintext.

After registration, users can log in to access their dashboard and manage their characters. Logging out ends the authenticated session.

## Character Management

Authenticated users can create characters with values from 1 through 99 and view their saved characters. Clients that submit only Vigor, Strength, and Dexterity receive a default of 10 for each omitted new attribute.

## Automated Tests

```cmd
python -m unittest discover -s tests -v
python -m ruff check backend tests --select E4,E7,E9,F
python -m compileall -q backend tests
```

Each test uses its own in-memory SQLite database through the application factory. Install Ruff with `python -m pip install ruff` to run the lint check locally.
