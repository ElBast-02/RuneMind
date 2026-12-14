# RuneMind physical schema - PostgreSQL rehearsal at 0009

Generated from PostgreSQL reflection of a restored and upgraded copy. The protected main database is at `0005_accounts_activity`. Schema definitions only.

## `active_characters`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `user_id` | `INTEGER` | No | ? |
| `character_id` | `INTEGER` | No | ? |

- Primary key: `user_id`.
- Foreign key `active_characters_character_id_fkey`: `(character_id)` ? `characters(id)`; delete CASCADE, update NO ACTION.
- Foreign key `active_characters_user_id_fkey`: `(user_id)` ? `users(id)`; delete CASCADE, update NO ACTION.
- Foreign key `fk_active_character_owner`: `(character_id, user_id)` ? `characters(id, user_id)`; delete CASCADE, update NO ACTION.

## `activity_events`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `id` | `INTEGER` | No | `nextval('activity_events_id_seq'::regclass)` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `actor_id` | `INTEGER` | Yes | ? |
| `subject_id` | `INTEGER` | Yes | ? |
| `event_type` | `VARCHAR(40)` | No | ? |
| `resource_type` | `VARCHAR(20)` | No | ? |
| `resource_id` | `INTEGER` | Yes | ? |
| `success` | `BOOLEAN` | No | ? |

- Primary key: `id`.
- Foreign key `activity_events_actor_id_fkey`: `(actor_id)` ? `users(id)`; delete SET NULL, update NO ACTION.
- Foreign key `activity_events_subject_id_fkey`: `(subject_id)` ? `users(id)`; delete SET NULL, update NO ACTION.
- Index `ix_activity_events_subject_id`: `subject_id` (non-unique).

## `alembic_version`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `version_num` | `VARCHAR(32)` | No | ? |

- Primary key: `version_num`.

## `auth_rate_limits`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `key` | `VARCHAR(64)` | No | ? |
| `expires_at` | `BIGINT` | No | ? |
| `count` | `INTEGER` | No | ? |

- Primary key: `key`.

## `builds`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `id` | `INTEGER` | No | `nextval('builds_id_seq'::regclass)` |
| `character_id` | `INTEGER` | No | ? |
| `position` | `INTEGER` | No | ? |
| `name` | `VARCHAR(80)` | No | ? |
| `focus` | `VARCHAR(80)` | Yes | ? |

- Primary key: `id`.
- Foreign key `builds_character_id_fkey`: `(character_id)` ? `characters(id)`; delete CASCADE, update NO ACTION.
- Unique `builds_character_id_position_key`: `character_id, position`.
- Check `ck_build_position`: `"position" >= 1 AND "position" <= 5`.

## `catalog_items`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `id` | `INTEGER` | No | `nextval('catalog_items_id_seq'::regclass)` |
| `category` | `VARCHAR(24)` | No | ? |
| `game_id` | `INTEGER` | No | ? |
| `name` | `VARCHAR(180)` | No | ? |
| `item_type` | `VARCHAR(60)` | Yes | ? |
| `reinforcement` | `VARCHAR(12)` | Yes | ? |
| `source_revision` | `VARCHAR(40)` | No | ? |
| `stats` | `JSON` | No | `'{}'::json` |

- Primary key: `id`.
- Foreign key `catalog_items_category_fkey`: `(category)` ? `item_categories(code)`; delete NO ACTION, update NO ACTION.
- Foreign key `catalog_items_source_revision_fkey`: `(source_revision)` ? `catalog_sources(revision)`; delete NO ACTION, update NO ACTION.
- Unique `catalog_items_category_game_id_key`: `category, game_id`.
- Unique `catalog_items_id_category_key`: `id, category`.
- Index `ix_catalog_search`: `category, name, id` (non-unique).

## `catalog_sources`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `revision` | `VARCHAR(40)` | No | ? |
| `url` | `VARCHAR(300)` | No | ? |
| `digest` | `VARCHAR(64)` | No | ? |
| `availability` | `VARCHAR(12)` | No | `'quarantined'::character varying` |
| `provenance` | `JSON` | No | `'{}'::json` |

- Primary key: `revision`.

## `characters`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `id` | `INTEGER` | No | `nextval('characters_id_seq'::regclass)` |
| `user_id` | `INTEGER` | No | ? |
| `name` | `VARCHAR(100)` | No | ? |
| `vigor` | `INTEGER` | No | ? |
| `mind` | `INTEGER` | No | `10` |
| `endurance` | `INTEGER` | No | `10` |
| `strength` | `INTEGER` | No | ? |
| `dexterity` | `INTEGER` | No | ? |
| `intelligence` | `INTEGER` | No | `10` |
| `faith` | `INTEGER` | No | `10` |
| `arcane` | `INTEGER` | No | `10` |
| `starting_class` | `VARCHAR(20)` | Yes | ? |
| `level` | `INTEGER` | Yes | ? |
| `talisman_slots` | `SMALLINT` | Yes | ? |

- Primary key: `id`.
- Foreign key `characters_user_id_fkey`: `(user_id)` ? `users(id)`; delete NO ACTION, update NO ACTION.
- Check `ck_character_talisman_slots`: `talisman_slots >= 1 AND talisman_slots <= 4`.
- Index `uq_characters_id_user_id`: `id, user_id` (unique).

## `equipment_assignments`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `build_id` | `INTEGER` | No | ? |
| `slot` | `VARCHAR(24)` | No | ? |
| `item_id` | `INTEGER` | No | ? |
| `category` | `VARCHAR(24)` | No | ? |
| `upgrade_level` | `SMALLINT` | Yes | ? |

- Primary key: `build_id, slot`.
- Foreign key `equipment_assignments_build_id_fkey`: `(build_id)` ? `builds(id)`; delete CASCADE, update NO ACTION.
- Foreign key `equipment_assignments_item_id_category_fkey`: `(item_id, category)` ? `catalog_items(id, category)`; delete NO ACTION, update NO ACTION.
- Foreign key `equipment_assignments_slot_category_fkey`: `(slot, category)` ? `equipment_slot_categories(slot, category)`; delete NO ACTION, update NO ACTION.
- Check `ck_assignment_upgrade`: `upgrade_level >= 0 AND upgrade_level <= 255`.

## `equipment_slot_categories`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `slot` | `VARCHAR(24)` | No | ? |
| `category` | `VARCHAR(24)` | No | ? |

- Primary key: `slot, category`.
- Foreign key `equipment_slot_categories_category_fkey`: `(category)` ? `item_categories(code)`; delete NO ACTION, update NO ACTION.

## `item_categories`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `code` | `VARCHAR(24)` | No | ? |
| `name` | `VARCHAR(40)` | No | ? |

- Primary key: `code`.

## `login_sessions`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `digest` | `VARCHAR(64)` | No | ? |
| `user_id` | `INTEGER` | No | ? |
| `expires_at` | `BIGINT` | No | ? |

- Primary key: `digest`.
- Foreign key `login_sessions_user_id_fkey`: `(user_id)` ? `users(id)`; delete CASCADE, update NO ACTION.
- Index `ix_login_sessions_user_id`: `user_id` (non-unique).

## `password_resets`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `user_id` | `INTEGER` | No | ? |
| `digest` | `VARCHAR(64)` | No | ? |
| `expires_at` | `BIGINT` | No | ? |

- Primary key: `user_id`.
- Foreign key `password_resets_user_id_fkey`: `(user_id)` ? `users(id)`; delete CASCADE, update NO ACTION.
- Unique `password_resets_digest_key`: `digest`.

## `users`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `id` | `INTEGER` | No | `nextval('users_id_seq'::regclass)` |
| `username` | `VARCHAR(50)` | No | ? |
| `email` | `VARCHAR(120)` | No | ? |
| `password_hash` | `VARCHAR(255)` | No | ? |
| `verification_status` | `VARCHAR(8)` | No | `'pending'::character varying` |
| `role` | `VARCHAR(8)` | No | `'user'::character varying` |
| `session_version` | `INTEGER` | No | `0` |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | Yes | ? |

- Primary key: `id`.
- Unique `users_email_key`: `email`.
- Unique `users_username_key`: `username`.
- Check `ck_users_role`: `role::text = ANY (ARRAY['user'::character varying::text, 'admin'::character varying::text])`.
- Check `ck_users_verification_status`: `verification_status::text = ANY (ARRAY['legacy'::character varying::text, 'pending'::character varying::text, 'verified'::character varying::text])`.

## `verification_challenges`

| Column | PostgreSQL type | Nullable | Default |
|---|---|---|---|
| `user_id` | `INTEGER` | No | ? |
| `digest` | `VARCHAR(64)` | No | ? |
| `issued_at` | `BIGINT` | No | ? |
| `attempts` | `INTEGER` | No | ? |

- Primary key: `user_id`.
- Foreign key `verification_challenges_user_id_fkey`: `(user_id)` ? `users(id)`; delete CASCADE, update NO ACTION.
