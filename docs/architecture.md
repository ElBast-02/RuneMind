# RuneMind architecture

The Flask factory in `backend/app.py` loads configuration and binds SQLAlchemy and Flask-Login. Jinja renders the pages. Browser scripts submit changes to Flask routes and display validation errors.

## Access and ownership

The authentication routes handle registration, verification and sign-in. The account routes handle profile changes and recovery. Session records support device-specific logout and account-wide revocation. The server checks ownership even for administrators using preview pages.

## Characters and builds

A player may own ten characters and select one as active. A composite foreign key enforces ownership of that selection at revision 0008. Each character has up to five build positions. Equipment assignments link slots to compatible catalog entries. The analysis service explains known requirements and reports gaps in the available data.

## Storage and deployment

The application uses PostgreSQL with Psycopg. Alembic tracks schema changes. The [ER diagrams](database-er.md) distinguish the canonical snapshot from the upgraded rehearsal. SQLite provides isolated test storage. See the [review](integrated-milestone.md) for test boundaries.
