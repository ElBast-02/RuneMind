# RuneMind

RuneMind is an Elden Ring companion website developed as a Computer Engineering graduation project.

The goal is to help players manage their characters, plan builds, and improve their gameplay.

## Academic references and provenance

- [IEEE-style references](docs/references.md) and [BibTeX bibliography](docs/references.bib)
- [Data provenance, sources, checksums and reproducibility](docs/data-provenance.md)
- [Recommendation engine](docs/recommendation-engine.md) and [combat simulation](docs/combat-simulation.md)
- [Audit history rules](docs/audit-history.md), [account settings, working and proposed](docs/account-settings.md) and [catalog schema gaps](docs/catalog-schema-gaps.md)

Maintain the reference and provenance registers when introducing new data, research or formula changes. Historical or community data requires independent permission review before activation or redistribution.

## Features

### User Authentication (Implemented)
- Register a new account with password confirmation and verify its email with a six-digit code.
- Sign in with a username or email. Sign out of one device or all of them.
- Change the username, password or email in Account Settings. A new email needs a code sent to it.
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

### Bosses and readiness (Implemented)
- Record fights for each character: attempts, date, result and note.
- See each boss as Not Attempted, In Progress or Defeated, with totals on the dashboard.
- Rate a build against a boss as Underprepared, Reasonably Prepared or Well Prepared, with a reason for every point.
- See the active character's five latest ratings on the dashboard.

### Build Advisor (Implemented)
- Attribute plan for the next levels.
- Better weapons, armor and talisman ideas for a saved build.
- Advice for a chosen boss, using its resistances and immunities.

The boss and build features need catalog data. The real item data is private and is not in this repository.
The [quick start](#quick-start-without-private-data) shows them with made-up items.
The [decisions and limits](docs/companion-decisions.md) page explains the design.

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
- PostgreSQL 19 on port 5432, with a local `runemind` database for the main website
- Git (for cloning and version control)

## Quick start without private data

These steps need only this repository. They open the full website with 23 made-up items and bosses,
so the boss, build, readiness and advice pages all work.

1. Install [Python 3.11 or newer](https://www.python.org/downloads/), [PostgreSQL](https://www.postgresql.org/download/) and [Git](https://git-scm.com/downloads). Remember the password you choose for PostgreSQL.
2. Get the code:

   ```cmd
   git clone https://github.com/ElBast-02/RuneMind.git
   cd RuneMind
   copy .env.example .env
   ```

3. Open `.env` and set `PGUSER` (usually `postgres`) and `PGPASSWORD`. The demo needs nothing else in this file.
4. Download [Mailpit](https://github.com/axllent/mailpit/releases/latest), a local inbox for the verification codes. On Windows, take `mailpit-windows-amd64.zip` and put `mailpit.exe` in the RuneMind folder.
5. Double-click `demo-runemind.cmd`. On macOS or Linux, run:

   ```sh
   python -m pip install -r requirements.txt
   python -m backend.local_demo --mailpit path/to/mailpit
   ```

6. Open the RuneMind address it prints and register with any email address. The six-digit code arrives at the printed Mailpit address.
7. Create a character, press **Set active**, create a build and equip a weapon. Then open **Bosses** to record a fight and rate your readiness, and follow **See build changes for this boss** for advice.

The demo creates its own database, `runemind_test_task5j_demo`, and never opens the main one. The PostgreSQL role
needs permission to create databases. Press Ctrl+C to stop. Your demo account stays for the next run.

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
  services/                        Verification and email delivery
  templates/                       Jinja pages
  static/css/                      Shared styles
  static/js/                       Browser scripts for the existing APIs
  static/images/                   Scenery made with ChatGPT, cropped from the designs, and free item icons
  item_pictures.py                 Downloads real game pictures to this computer for a private demo
  migrate_character_attributes.py  Explicit SQLite-to-PostgreSQL import utility
docs/
  architecture.md                  Request flow and database lifecycle
  screens/                         Screen designs
migrations/                        Alembic schema revisions
instance/                          Ignored local databases and backups
tests/                             Authentication and character integration tests
.github/workflows/                 CI checks
```

See [Architecture](docs/architecture.md) for module dependencies and database behavior.

## Migrate from SQLite

This one-time import is separate from Alembic. For a database still on SQLite, stop the app, back up the target database, and run these commands from the project root. Skip the import for a database that already contains the migrated records.

```cmd
python -m alembic upgrade 0009_login_sessions
python backend\migrate_character_attributes.py
python backend\migrate_character_attributes.py --verify
```

The default source is `instance/runemind.db`. Use `--sqlite-path PATH` for a different source or to verify against the backup path printed by the migration. The migration creates a consistent SQLite backup alongside the source and imports users, password hashes, character IDs, and ownership in one PostgreSQL transaction. Existing values are preserved and missing new attributes default to 10. If the destination already contains rows, the import only succeeds when those rows match the snapshot exactly. Verification compares each source record with its PostgreSQL counterpart and permits additional rows added after cutover. Keep the original SQLite file and the backup.

## Run the Application

From the RuneMind project folder, start the configured application. For an empty
local database, run `python -m alembic upgrade head` first. To upgrade a main database
that already holds accounts, use the command below. It makes a backup in `RuneMind-Backups`
in your user folder, tests the upgrade on a restored copy, and changes nothing without `--apply`.

```cmd
python -m backend.upgrade_main
```

The boss and item pages also need the private catalog. `--main` makes a backup and loads it. Then set
`EQUIPMENT_ENABLED=1` and `RESEARCH_CATALOG_ENABLED=1` in `.env`. Keep both off on a public server.

```cmd
python -m backend.research_catalog "%USERPROFILE%\RuneMind-Research" --main
```

Then double-click `start-runemind.cmd`, or type `start-runemind` in CMD. It opens the main website and a local
Mailpit inbox, and prints both addresses. Verification codes and password-reset links arrive in that inbox,
whatever email address an account has. Set `RUNEMIND_MAILPIT_EXE` when Mailpit is in another place.

To send real email instead, fill in the [mail settings](#email-delivery) and start `python backend/app.py`.

Open the following pages:

- Registration: http://127.0.0.1:5000/register
- Login: http://127.0.0.1:5000/login
- Dashboard: http://127.0.0.1:5000/dashboard
- Character Management: http://127.0.0.1:5000/characters
- Health-check API: http://127.0.0.1:5000/api/health

The dashboard and character management page require authentication.

### Test the full app with private data

Double-click `test-runemind.cmd` in the project folder, or type `test-runemind` there in CMD. It starts the normal
website on a separate test database, creates that database when needed and loads the private item data.
Your main database is not opened.

It expects the data in `%USERPROFILE%\RuneMind-Research`. Set `RUNEMIND_MAILPIT_EXE` when Mailpit is in another place.

Open the RuneMind address that it prints. Verification codes and password-reset links arrive at the printed Mailpit address.
Press Ctrl+C to stop. The PostgreSQL role in `.env` needs permission to create databases. Accounts and records stay for the next run.
Follow the [manual test checklist](docs/test-checklist.md).

### Show real item and boss pictures (optional)

The website shows free icons unless real pictures are saved on your computer. To download them once, run:

```cmd
python -m backend.item_pictures "%USERPROFILE%\RuneMind-Research"
```

They are copyrighted game art. They are saved in the ignored `instance/item-pictures` folder and appear only
with the private data above. Keep them out of GitHub, public servers and shared screenshots.
The icons come from game-icons.net under CC BY 3.0. See the [credits](backend/static/images/icons/CREDITS.md).

The background scenery was made with ChatGPT (OpenAI) for this project. It is cropped from designs 01, 03, 04 and 07
in [docs/screens](docs/screens/README.md).

### Start the existing fictional Task 3A website and Mailpit

For an already populated Task 3A database, run this from the project root in Windows CMD.
Substitute the exact isolated database name and Mailpit executable path:

```cmd
python -m backend.task3a_dev --database runemind_test_task3a_example --mailpit "%USERPROFILE%\OneDrive\Desktop\Mailtip\mailpit.exe"
```

The launcher verifies the existing database name, migration revision and pinned fictional catalog
on a read-only connection. It does not create, migrate or populate a database.
It starts a dedicated loopback Mailpit and prints the actual website and inbox URLs.
Preferred ports are 5000 (website), 8025 (inbox) and 1025 (SMTP).
Unavailable ports are replaced with available loopback ports; existing services are left running.
Press Ctrl+C to stop the launcher and its own Mailpit. Your isolated accounts and builds persist.
Use the printed URLs when registering or signing in. The fictional Equipment functionality is enabled only in this instance.
For Task 3B, pass the existing `runemind_test_task3b_*` fictional demo database name to the same launcher.
The launcher verifies the corresponding pinned fixture before serving.

## Authentication

New accounts require a username, email, a matching password confirmation, and email verification. Passwords use 8–128 characters with uppercase, lowercase, a digit, and a special character. Sign in with your username or email after verification. Existing accounts can sign in with their current password and carry a separate legacy status because their email ownership was never verified.

The six-digit code expires after five minutes. You can request a new code after 60 seconds. Five incorrect attempts lock a code until it is replaced.

### Email delivery

Set `MAIL_MODE=smtp`, `SMTP_HOST`, `SMTP_PORT`, and `SMTP_FROM` in `.env`. Set `SMTP_SECURITY=starttls` for STARTTLS or `tls` for implicit TLS. Add `SMTP_USERNAME` and `SMTP_PASSWORD` if the provider requires authentication. For a loopback SMTP sink used in development, set `SMTP_SECURITY=local` and leave both credentials blank. Tests use an in-memory outbox. With `MAIL_MODE=disabled`, registration returns a delivery error without creating an account. Set `SESSION_COOKIE_SECURE=1` for HTTPS deployments.

JSON clients obtain a session token from `GET /api/csrf`, retain the session cookie, and send the token in the `X-CSRF-Token` header on mutation requests. Fetch a fresh token after sign-in or sign-out. Registration accepts `confirm_password`. Code verification and resend use `POST /api/verify-email` and `POST /api/resend-verification`.

## Character Management

Players can create, inspect, select, edit and delete up to ten characters. Class minima and the level budget constrain the eight attributes.

## Automated Tests

```cmd
python -m unittest discover -s tests -v
python -m ruff check backend migrations tests --select E4,E7,E9,F
python -m compileall -q backend migrations tests
```

Tests use isolated SQLite databases and mock email. The migration test uses a temporary database file. Install Ruff with `python -m pip install ruff` to run the lint check locally. See the [milestone review](docs/integrated-milestone.md).

CI also checks that every new commit message contains an issue number, such as `#12`. Merge commits are ignored.


## Integrated development and review

For local verification and password recovery, start Mailpit with both ports bound to loopback:

```powershell
docker run --rm --name runemind-mailpit -p 127.0.0.1:1025:1025 -p 127.0.0.1:8025:8025 axllent/mailpit:v1.27.0
```

An installed Mailpit binary is equivalent when started with `mailpit --smtp 127.0.0.1:1025 --listen 127.0.0.1:8025`. Open the local inbox at `http://127.0.0.1:8025`. In another terminal:

```powershell
$env:RUNEMIND_DEV_DATABASE = 'runemind_dev_disposable'
$env:EQUIPMENT_ENABLED = '0'
$env:EQUIPMENT_PREVIEW_ENABLED = '1'
python -m backend.dev_mail
```

The development launcher creates or upgrades only the named local `runemind_dev_*` PostgreSQL database and serves `http://127.0.0.1:5001`. Mailpit's local sender and SMTP port can be overridden with `RUNEMIND_DEV_SMTP_FROM` and `RUNEMIND_DEV_SMTP_PORT`. The normal app uses the provider-oriented `MAIL_MODE`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_FROM`, optional credentials and `PUBLIC_BASE_URL` settings. Use encrypted SMTP and secure cookies for a live HTTPS deployment.

## Release status

The development administrator is separate from any canonical account. Check for conflicts and obtain explicit approval before provisioning a canonical administrator. Role changes revoke existing sessions.

Boss, equipment and recommendation pages run on the main local database and on test databases. Keep `EQUIPMENT_ENABLED` and `RESEARCH_CATALOG_ENABLED` off on a public server. See the [review](docs/integrated-milestone.md) and [database diagrams](docs/database-er.md). Use a fresh development database for setup. Upgrading an existing canonical database requires separate approval.
