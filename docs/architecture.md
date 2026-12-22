# RuneMind architecture

The Flask factory in `backend/app.py` loads configuration and binds SQLAlchemy and Flask-Login. Jinja renders the pages. Browser scripts submit changes to Flask routes and display validation errors.

## Access and ownership

The authentication routes handle registration, verification and sign-in. The account routes handle profile changes and recovery. Session records support device-specific logout and account-wide revocation. The server checks ownership even for administrators using preview pages.

## Characters and builds

A player may own ten characters and select one as active. A composite foreign key enforces ownership of that selection at revision 0008. Each character has up to five build positions. Equipment assignments link slots to compatible catalog entries. The analysis service explains known requirements and reports gaps in the available data.

## Storage and deployment

The application uses PostgreSQL with Psycopg. Alembic tracks schema changes. The [ER diagrams](database-er.md) distinguish the canonical snapshot from the upgraded rehearsal. SQLite provides isolated test storage. See the [review](integrated-milestone.md) for test boundaries.
## Build analysis and synthetic simulation

Build Analysis remains the read-only deterministic assessment and recommendation preview at the existing equipment analysis route. Gameplay video analysis is a planned separate capability. The simulation route, open to every player when the equipment pages are on, reads the owned build and same-revision visible encounter, offers ranked alternatives, and supplies bounded explicit parameters to the independent pure-Python combat module. The model returns aggregate trial metrics and time-series values. Jinja renders controls/results and a JavaScript canvas draws the median and empirical variation; an expandable numerical table is the accessible equivalent. No simulation persists results or feeds the ranker. See [combat mathematics](combat-simulation.md) and [Crimson UI reconstruction](ui-reconstruction.md).
