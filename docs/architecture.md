# RuneMind architecture

`backend.app.create_app()` constructs Flask, loads configuration, initializes SQLAlchemy and Flask-Login, and registers the `auth`, `characters`, and `pages` Blueprints. Extensions are created unbound in `backend.extensions` so models and routes can depend on them without importing the application. The factory accepts configuration overrides for isolated tests.

## Request flow

- The pages Blueprint handles browser routes and renders Jinja templates. The templates load CSS and JavaScript from Flask's static directory. JavaScript submits JSON to the existing API paths and renders responses in the browser.
- The auth Blueprint handles registration, login, logout, and profile access. The `User` model hashes and verifies passwords. Flask-Login restores the current user from the session and returns the existing JSON error for protected routes when authentication is required.
- The characters Blueprint validates names and all eight attributes, assigns ownership from the authenticated user, and filters retrieval by that user ID. The `Character` model defines the foreign key and relationship to `User`. Validation and serialization stay with the character routes while their callers are limited to that Blueprint. A service module can hold shared business logic once multiple callers need it.

## Database lifecycle

`backend.config` resolves `DATABASE_URL` or the `PG*` connection settings. SQLAlchemy uses Psycopg with PostgreSQL. The factory retains startup creation of missing tables using the existing model definitions. Existing tables and records remain in place. Test instances use in-memory SQLite with the same models and route registrations.

The standalone import utility is invoked explicitly. Its `--verify` mode reads a SQLite snapshot and compares its users and characters with PostgreSQL in a read-only transaction. The import path preserves IDs, hashes, and ownership. Application startup has no dependency on the utility.
