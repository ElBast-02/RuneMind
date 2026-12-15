# Canonical PostgreSQL data dictionary

Verified against canonical schema public at 0009_login_sessions on 15 December 2026.

The keys in each section define cardinality. A unique FK allows at most one referencing row for the same target; otherwise multiple child rows can reference one parent. A nullable FK is optional. Unique constraints and primary keys are backed by PostgreSQL indexes.

## active_characters

One optional active character per user, bound to its owner.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;user_id&#96; | &#96;INTEGER&#96; | No | None |
| &#96;character_id&#96; | &#96;INTEGER&#96; | No | None |

- Primary key: user_id.
- FK active_characters_character_id_fkey: (character_id) → characters(id). On delete CASCADE. On update NO ACTION.
- FK active_characters_user_id_fkey: (user_id) → users(id). On delete CASCADE. On update NO ACTION.
- FK fk_active_character_owner: (character_id, user_id) → characters(id, user_id). On delete CASCADE. On update NO ACTION.

## activity_events

Historical audit outcomes with nullable actor and subject references.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;id&#96; | &#96;INTEGER&#96; | No | &#96;nextval('"public".activity_events_id_seq'::regclass)&#96; |
| &#96;created_at&#96; | &#96;TIMESTAMP WITH TIME ZONE&#96; | No | &#96;now()&#96; |
| &#96;actor_id&#96; | &#96;INTEGER&#96; | Yes | None |
| &#96;subject_id&#96; | &#96;INTEGER&#96; | Yes | None |
| &#96;event_type&#96; | &#96;VARCHAR(40)&#96; | No | None |
| &#96;resource_type&#96; | &#96;VARCHAR(20)&#96; | No | None |
| &#96;resource_id&#96; | &#96;INTEGER&#96; | Yes | None |
| &#96;success&#96; | &#96;BOOLEAN&#96; | No | None |

- Primary key: id.
- FK activity_events_actor_id_fkey: (actor_id) → users(id). On delete SET NULL. On update NO ACTION.
- FK activity_events_subject_id_fkey: (subject_id) → users(id). On delete SET NULL. On update NO ACTION.
- Index ix_activity_events_subject_id: subject_id (non-unique).

## alembic_version

Active migration revision marker.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;version_num&#96; | &#96;VARCHAR(32)&#96; | No | None |

- Primary key: version_num.

## auth_rate_limits

Operation-scoped rate-limit counters and expiration.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;key&#96; | &#96;VARCHAR(64)&#96; | No | None |
| &#96;expires_at&#96; | &#96;BIGINT&#96; | No | None |
| &#96;count&#96; | &#96;INTEGER&#96; | No | None |

- Primary key: key.

## builds

Named, ordered character loadouts, one per position.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;id&#96; | &#96;INTEGER&#96; | No | &#96;nextval('"public".builds_id_seq'::regclass)&#96; |
| &#96;character_id&#96; | &#96;INTEGER&#96; | No | None |
| &#96;position&#96; | &#96;INTEGER&#96; | No | None |
| &#96;name&#96; | &#96;VARCHAR(80)&#96; | No | None |
| &#96;focus&#96; | &#96;VARCHAR(80)&#96; | Yes | None |

- Primary key: id.
- FK builds_character_id_fkey: (character_id) → characters(id). On delete CASCADE. On update NO ACTION.
- Unique builds_character_id_position_key: character_id, position.
- CHECK ck_build_position: &#96;"position" >= 1 AND "position" <= 5&#96;.

## catalog_items

Shared equipment identity and validated optional statistics.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;id&#96; | &#96;INTEGER&#96; | No | &#96;nextval('"public".catalog_items_id_seq'::regclass)&#96; |
| &#96;category&#96; | &#96;VARCHAR(24)&#96; | No | None |
| &#96;game_id&#96; | &#96;INTEGER&#96; | No | None |
| &#96;name&#96; | &#96;VARCHAR(180)&#96; | No | None |
| &#96;item_type&#96; | &#96;VARCHAR(60)&#96; | Yes | None |
| &#96;reinforcement&#96; | &#96;VARCHAR(12)&#96; | Yes | None |
| &#96;source_revision&#96; | &#96;VARCHAR(40)&#96; | No | None |
| &#96;stats&#96; | &#96;JSON&#96; | No | &#96;'{}'::json&#96; |

- Primary key: id.
- FK catalog_items_category_fkey: (category) → item_categories(code). On delete NO ACTION. On update NO ACTION.
- FK catalog_items_source_revision_fkey: (source_revision) → catalog_sources(revision). On delete NO ACTION. On update NO ACTION.
- Unique catalog_items_category_game_id_key: category, game_id.
- Unique catalog_items_id_category_key: id, category.
- Index ix_catalog_search: category, name, id (non-unique).

## catalog_sources

Catalog revision identity, trust state and provenance.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;revision&#96; | &#96;VARCHAR(40)&#96; | No | None |
| &#96;url&#96; | &#96;VARCHAR(300)&#96; | No | None |
| &#96;digest&#96; | &#96;VARCHAR(64)&#96; | No | None |
| &#96;availability&#96; | &#96;VARCHAR(12)&#96; | No | &#96;'quarantined'::character varying&#96; |
| &#96;provenance&#96; | &#96;JSON&#96; | No | &#96;'{}'::json&#96; |

- Primary key: revision.

## characters

Owned character identity, attributes and progression.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;id&#96; | &#96;INTEGER&#96; | No | &#96;nextval('"public".characters_id_seq'::regclass)&#96; |
| &#96;user_id&#96; | &#96;INTEGER&#96; | No | None |
| &#96;name&#96; | &#96;VARCHAR(100)&#96; | No | None |
| &#96;vigor&#96; | &#96;INTEGER&#96; | No | None |
| &#96;mind&#96; | &#96;INTEGER&#96; | No | &#96;10&#96; |
| &#96;endurance&#96; | &#96;INTEGER&#96; | No | &#96;10&#96; |
| &#96;strength&#96; | &#96;INTEGER&#96; | No | None |
| &#96;dexterity&#96; | &#96;INTEGER&#96; | No | None |
| &#96;intelligence&#96; | &#96;INTEGER&#96; | No | &#96;10&#96; |
| &#96;faith&#96; | &#96;INTEGER&#96; | No | &#96;10&#96; |
| &#96;arcane&#96; | &#96;INTEGER&#96; | No | &#96;10&#96; |
| &#96;starting_class&#96; | &#96;VARCHAR(20)&#96; | Yes | None |
| &#96;level&#96; | &#96;INTEGER&#96; | Yes | None |
| &#96;talisman_slots&#96; | &#96;SMALLINT&#96; | Yes | None |

- Primary key: id.
- FK characters_user_id_fkey: (user_id) → users(id). On delete NO ACTION. On update NO ACTION.
- CHECK ck_character_talisman_slots: &#96;talisman_slots >= 1 AND talisman_slots <= 4&#96;.
- Index uq_characters_id_user_id: id, user_id (unique).

## equipment_assignments

One compatible item and optional upgrade per build slot.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;build_id&#96; | &#96;INTEGER&#96; | No | None |
| &#96;slot&#96; | &#96;VARCHAR(24)&#96; | No | None |
| &#96;item_id&#96; | &#96;INTEGER&#96; | No | None |
| &#96;category&#96; | &#96;VARCHAR(24)&#96; | No | None |
| &#96;upgrade_level&#96; | &#96;SMALLINT&#96; | Yes | None |

- Primary key: build_id, slot.
- FK equipment_assignments_build_id_fkey: (build_id) → builds(id). On delete CASCADE. On update NO ACTION.
- FK equipment_assignments_item_id_category_fkey: (item_id, category) → catalog_items(id, category). On delete NO ACTION. On update NO ACTION.
- FK equipment_assignments_slot_category_fkey: (slot, category) → equipment_slot_categories(slot, category). On delete NO ACTION. On update NO ACTION.
- CHECK ck_assignment_upgrade: &#96;upgrade_level >= 0 AND upgrade_level <= 255&#96;.

## equipment_slot_categories

Allowed slot and item-category combinations.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;slot&#96; | &#96;VARCHAR(24)&#96; | No | None |
| &#96;category&#96; | &#96;VARCHAR(24)&#96; | No | None |

- Primary key: slot, category.
- FK equipment_slot_categories_category_fkey: (category) → item_categories(code). On delete NO ACTION. On update NO ACTION.

## item_categories

Stable catalog category codes and labels.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;code&#96; | &#96;VARCHAR(24)&#96; | No | None |
| &#96;name&#96; | &#96;VARCHAR(40)&#96; | No | None |

- Primary key: code.

## login_sessions

Expiring per-device digests keyed to the authenticated account.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;digest&#96; | &#96;VARCHAR(64)&#96; | No | None |
| &#96;user_id&#96; | &#96;INTEGER&#96; | No | None |
| &#96;expires_at&#96; | &#96;BIGINT&#96; | No | None |

- Primary key: digest.
- FK login_sessions_user_id_fkey: (user_id) → users(id). On delete CASCADE. On update NO ACTION.
- Index ix_login_sessions_user_id: user_id (non-unique).

## password_resets

At most one expiring reset digest per user.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;user_id&#96; | &#96;INTEGER&#96; | No | None |
| &#96;digest&#96; | &#96;VARCHAR(64)&#96; | No | None |
| &#96;expires_at&#96; | &#96;BIGINT&#96; | No | None |

- Primary key: user_id.
- FK password_resets_user_id_fkey: (user_id) → users(id). On delete CASCADE. On update NO ACTION.
- Unique password_resets_digest_key: digest.

## users

Accounts, verification state, credential hash and roles.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;id&#96; | &#96;INTEGER&#96; | No | &#96;nextval('"public".users_id_seq'::regclass)&#96; |
| &#96;username&#96; | &#96;VARCHAR(50)&#96; | No | None |
| &#96;email&#96; | &#96;VARCHAR(120)&#96; | No | None |
| &#96;password_hash&#96; | &#96;VARCHAR(255)&#96; | No | None |
| &#96;verification_status&#96; | &#96;VARCHAR(8)&#96; | No | &#96;'pending'::character varying&#96; |
| &#96;role&#96; | &#96;VARCHAR(8)&#96; | No | &#96;'user'::character varying&#96; |
| &#96;session_version&#96; | &#96;INTEGER&#96; | No | &#96;0&#96; |
| &#96;created_at&#96; | &#96;TIMESTAMP WITH TIME ZONE&#96; | Yes | None |

- Primary key: id.
- Unique users_email_key: email.
- Unique users_username_key: username.
- CHECK ck_users_role: &#96;role::text = ANY (ARRAY['user'::character varying::text, 'admin'::character varying::text])&#96;.
- CHECK ck_users_verification_status: &#96;verification_status::text = ANY (ARRAY['legacy'::character varying::text, 'pending'::character varying::text, 'verified'::character varying::text])&#96;.

## verification_challenges

At most one expiring email verification challenge per user.

| Column | Type | Nullable | Default |
|---|---|---|---|
| &#96;user_id&#96; | &#96;INTEGER&#96; | No | None |
| &#96;digest&#96; | &#96;VARCHAR(64)&#96; | No | None |
| &#96;issued_at&#96; | &#96;BIGINT&#96; | No | None |
| &#96;attempts&#96; | &#96;INTEGER&#96; | No | None |

- Primary key: user_id.
- FK verification_challenges_user_id_fkey: (user_id) → users(id). On delete CASCADE. On update NO ACTION.
