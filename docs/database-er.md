# RuneMind database relationships

Canonical `runemind` was verified at `0012_boss_assessments` on 22 December 2026.
The first diagram records the historical pre-upgrade schema. The second is the
editable physical ER diagram for the current schema. Checksums of all columns,
constraints and indexes on the live PostgreSQL database matched the tested structure.

- [Canonical data dictionary](database-schema-live.md)
- [Canonical schema-only DDL](database-schema-live.sql)
- [Canonical physical diagram SVG](database-schema-live.svg)
- [Canonical physical diagram PNG](database-schema-live.png)

- [Physical schema and data dictionary](database-schema-rehearsal.md)
- [Schema-only PostgreSQL DDL](database-schema-rehearsal.sql)
- [Downloadable physical schema diagram](database-schema-rehearsal.svg)
- [Consolidation evidence and rollout procedure](database-consolidation.md)

## Historical physical schema before consolidation

The diagram reflects read-only inspection of the configured PostgreSQL database at `0005_accounts_activity`. Links show source foreign-key columns and delete behavior. The Alembic marker is included because it exists physically.

```mermaid
erDiagram
    CHARACTERS {
        integer id PK
        integer user_id FK
        varchar name
        integer vigor
        integer mind
        integer endurance
        integer strength
        integer dexterity
        integer intelligence
        integer faith
        integer arcane
        varchar starting_class
        integer level
    }
    ACTIVE_CHARACTERS {
        integer user_id PK,FK
        integer character_id FK
    }
    USERS {
        integer id PK
        varchar username
        varchar email
        varchar password_hash
        varchar verification_status
        varchar role
        integer session_version
        timestamp created_at
    }
    ALEMBIC_VERSION {
        varchar version_num PK
    }
    VERIFICATION_CHALLENGES {
        integer user_id PK,FK
        varchar digest
        bigint issued_at
        integer attempts
    }
    AUTH_RATE_LIMITS {
        varchar key PK
        bigint expires_at
        integer count
    }
    PASSWORD_RESETS {
        integer user_id PK,FK
        varchar digest
        bigint expires_at
    }
    ACTIVITY_EVENTS {
        integer id PK
        timestamp created_at
        integer actor_id FK
        integer subject_id FK
        varchar event_type
        varchar resource_type
        integer resource_id
        boolean success
    }
    USERS ||--o{ CHARACTERS : "user_id / NO ACTION"
    CHARACTERS ||--o{ ACTIVE_CHARACTERS : "character_id / CASCADE"
    USERS ||--o| ACTIVE_CHARACTERS : "user_id / CASCADE"
    USERS ||--o| VERIFICATION_CHALLENGES : "user_id / CASCADE"
    USERS ||--o| PASSWORD_RESETS : "user_id / CASCADE"
    USERS o|--o{ ACTIVITY_EVENTS : "actor_id / SET NULL"
    USERS o|--o{ ACTIVITY_EVENTS : "subject_id / SET NULL"
```

## Verified canonical physical schema

The live database is at `0012_boss_assessments`. The two character references jointly allow at most one active row for a given character. Its owner is fixed, and that owner has only one selection row. The historical schema above had no composite ownership check.

[Connected overview](database-relationships.svg) · [Presentation PNG](database-relationships.png) · [Graphviz source](database-relationships.dot)

The catalog tables of the local main database hold one private source since 22 December 2026. The equipment and boss pages stay off by default and must stay off on a public server.

```mermaid
erDiagram
    ALEMBIC_VERSION {
        varchar version_num PK
    }
    VERIFICATION_CHALLENGES {
        integer user_id PK,FK
        varchar digest
        bigint issued_at
        integer attempts
    }
    AUTH_RATE_LIMITS {
        varchar key PK
        bigint expires_at
        integer count
    }
    ACTIVE_CHARACTERS {
        integer user_id PK,FK
        integer character_id FK
    }
    USERS {
        integer id PK
        varchar username
        varchar email
        varchar password_hash
        varchar verification_status
        varchar role
        integer session_version
        timestamp created_at
    }
    PASSWORD_RESETS {
        integer user_id PK,FK
        varchar digest
        bigint expires_at
    }
    ACTIVITY_EVENTS {
        integer id PK
        timestamp created_at
        integer actor_id FK
        integer subject_id FK
        varchar event_type
        varchar resource_type
        integer resource_id
        boolean success
    }
    ITEM_CATEGORIES {
        varchar code PK
        varchar name
    }
    EQUIPMENT_SLOT_CATEGORIES {
        varchar slot PK
        varchar category PK,FK
    }
    CATALOG_SOURCES {
        varchar revision PK
        varchar url
        varchar digest
        varchar availability
        json provenance
    }
    CATALOG_ITEMS {
        integer id PK
        varchar category FK
        integer game_id
        varchar name
        varchar item_type
        varchar reinforcement
        varchar source_revision FK
        json stats
    }
    BUILDS {
        integer id PK
        integer character_id FK
        integer position
        varchar name
        varchar focus
    }
    EQUIPMENT_ASSIGNMENTS {
        integer build_id PK,FK
        varchar slot PK,FK
        integer item_id FK
        varchar category FK
        smallint upgrade_level
    }
    CHARACTERS {
        integer id PK
        integer user_id FK
        varchar name
        integer vigor
        integer mind
        integer endurance
        integer strength
        integer dexterity
        integer intelligence
        integer faith
        integer arcane
        varchar starting_class
        integer level
        smallint talisman_slots
    }
    LOGIN_SESSIONS {
        varchar digest PK
        integer user_id FK
        bigint expires_at
    }
    BOSS_ENCOUNTERS {
        integer id PK
        integer character_id FK
        integer boss_id FK
        smallint attempts
        boolean defeated
        date fought_on
        varchar note
    }
    BOSS_ASSESSMENTS {
        integer id PK
        integer character_id FK
        integer boss_id FK
        integer build_id FK
        varchar build_name
        integer character_level
        varchar rating
        smallint score
        varchar method
        timestamptz created_at
    }
    BOSS_ASSESSMENT_PARTS {
        integer assessment_id PK,FK
        smallint position PK
        varchar name
        smallint points
        smallint maximum
        text reason
    }
    USERS ||--o| VERIFICATION_CHALLENGES : "user_id / CASCADE"
    CHARACTERS ||--o| ACTIVE_CHARACTERS : "character_id / CASCADE"
    USERS ||--o| ACTIVE_CHARACTERS : "user_id / CASCADE"
    CHARACTERS ||--o| ACTIVE_CHARACTERS : "character_id+user_id / CASCADE"
    USERS ||--o| PASSWORD_RESETS : "user_id / CASCADE"
    USERS o|--o{ ACTIVITY_EVENTS : "actor_id / SET NULL"
    USERS o|--o{ ACTIVITY_EVENTS : "subject_id / SET NULL"
    ITEM_CATEGORIES ||--o{ EQUIPMENT_SLOT_CATEGORIES : "category / NO ACTION"
    ITEM_CATEGORIES ||--o{ CATALOG_ITEMS : "category / NO ACTION"
    CATALOG_SOURCES ||--o{ CATALOG_ITEMS : "source_revision / NO ACTION"
    CHARACTERS ||--o{ BUILDS : "character_id / CASCADE"
    BUILDS ||--o{ EQUIPMENT_ASSIGNMENTS : "build_id / CASCADE"
    CATALOG_ITEMS ||--o{ EQUIPMENT_ASSIGNMENTS : "item_id+category / NO ACTION"
    EQUIPMENT_SLOT_CATEGORIES ||--o{ EQUIPMENT_ASSIGNMENTS : "slot+category / NO ACTION"
    USERS ||--o{ CHARACTERS : "user_id / NO ACTION"
    USERS ||--o{ LOGIN_SESSIONS : "user_id / CASCADE"
    CHARACTERS ||--o{ BOSS_ASSESSMENTS : "character_id / CASCADE"
    CATALOG_ITEMS ||--o{ BOSS_ASSESSMENTS : "boss_id / NO ACTION"
    BUILDS o|--o{ BOSS_ASSESSMENTS : "build_id / SET NULL"
    BOSS_ASSESSMENTS ||--|{ BOSS_ASSESSMENT_PARTS : "assessment_id / CASCADE"
    CHARACTERS ||--o{ BOSS_ENCOUNTERS : "character_id / CASCADE"
    CATALOG_ITEMS ||--o{ BOSS_ENCOUNTERS : "boss_id / NO ACTION"
```

## Boss tables

Revision `0010_character_attributes` added only checks. Revision `0011_boss_encounters` added the fight log
and `0012_boss_assessments` added the saved readiness ratings.

- A boss is a catalog item with the category `boss`, so its name is stored once. The server checks the category before it saves a fight.
- Status, total attempts and first win date are calculated from the fight log. Storing them again would allow two answers to disagree, which breaks 3NF.
- `attempts` must be from 1 to 999. The index on `character_id, boss_id` serves the progress query.
- A rating is a record of one day, like a receipt. It keeps the build name, level, score and reasons used then, so renaming a build or changing the rules later does not rewrite the past. Deleting a build keeps its ratings and empties `build_id`.
- Each rating has several parts, so they have their own table instead of a list inside one column. An empty `points` value means the data was missing.

## Logical model and remaining data

```mermaid
erDiagram
    PLAYER_ACCOUNT ||--o{ CHARACTER : owns
    PLAYER_ACCOUNT ||--o| ACTIVE_CHARACTER_CHOICE : chooses
    CHARACTER ||--o| ACTIVE_CHARACTER_CHOICE : selected_as
    CHARACTER ||--o{ BUILD : saves
    BUILD ||--o{ EQUIPMENT_ASSIGNMENT : contains
    CATALOG_ITEM ||--o{ EQUIPMENT_ASSIGNMENT : selected_as
    CATALOG_SOURCE ||--o{ CATALOG_ITEM : documents
    ITEM_CATEGORY ||--o{ CATALOG_ITEM : classifies
    ITEM_CATEGORY ||--o{ SLOT_CATEGORY : permits
    PLAYER_ACCOUNT o|--o{ ACTIVITY_EVENT : actor
    PLAYER_ACCOUNT o|--o{ ACTIVITY_EVENT : subject
    SLOT_CATEGORY ||--o{ EQUIPMENT_ASSIGNMENT : permits
    PLAYER_ACCOUNT ||--o| VERIFICATION_CHALLENGE : receives
    PLAYER_ACCOUNT ||--o| PASSWORD_RESET : requests
    PLAYER_ACCOUNT ||--o{ LOGIN_SESSION : authenticates
```

- Characters have eight base attributes and optional class, level and talisman progression for legacy records. The new composite foreign key requires the same character and owner on every saved active preference. Character creation and build creation lock their owner rows before checking their independent caps.
- Build positions are constrained to one through five and unique per character. Equipment assignments use a build and slot key, an item/category foreign key and a slot/category foreign key. Deleting a character cascades to its builds and assignments. Catalog rows are retained separately.
- The catalog source and item models already hold approval state, patch provenance and optional statistics. Boss reference profiles use reviewed catalog fields and are not a separate speculative table. Verified game records, scaling coverage and boss-specific facts remain pending. Preview findings are derived on request and are not persisted as fictitious analysis records.
- Login sessions store only token digests and server-side expiration. Sign-out removes the active session. Password and role changes revoke the account's sessions.
- Credentials and verification/reset material are excluded from activity history. A user can read their own events, while administrators can read the filtered oversight view.

## Change waiting for approval

Revision `0013_character_runes` is in test databases only. It adds one column to `characters`, so the diagram above
stays correct for the live database until the owner approves the upgrade.

| Column | Type | Rule |
|---|---|---|
| `characters.runes` | integer, may be empty | From 0 to 999,999,999. The player types it in, so it depends only on the character. |
