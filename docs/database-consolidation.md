# Canonical schema consolidation

On 15 December 2026, the authorized schema-only upgrade moved canonical
`runemind` from `0005_accounts_activity` to `0009_login_sessions`. Port 5000
was reopened with both Equipment flags disabled. The catalog remained empty.

The maintenance preflight paused the canonical Flask writer and found an idle
pgAdmin client. The retry verified that client was idle, obtained a fresh
full custom-format backup, restored it transactionally into a restricted
scratch database, and rehearsed the pinned migration. The live upgrade used
transaction-scoped advisory and table locks, a bounded lock timeout, and the
same row, sequence, and schema comparisons before commit and after reopening
a read-only database connection.

All 33 existing application records and 41 original column definitions used in
the preservation comparison were checked by primary key and value. The original
three owned sequence states matched; two new sequences support catalog items
and builds. Active-character owner mismatches were zero. The physical schema
and constraints matched Task 1A. The dedicated integration test suite exercises
destructive cases only on synthetic fixtures.

## Integrity and normalization

Accounts own characters. There is at most one optional active selection per
account. The composite FK from `active_characters(character_id,user_id)` to
`characters(id,user_id)` enforces ownership at the database layer. Characters
own builds, builds own slot assignments, and catalog items can be referenced
by many assignments. Cascading deletes remove dependent active selections,
builds, and assignments. Audit actor and subject references use SET NULL.
Catalog links restrict removal of referenced identities.

The operational character, account, build, and assignment facts use scalar
columns. For 2NF, facts in each bridge depend on its full key. For example,
the item assignment depends on both build and slot. For 3NF, category names
and source metadata live in their own relations. Assignment category is an
intentional duplicate of the item's category, constrained by the composite
FKs that enforce slot compatibility. Statistics and provenance use validated
JSON for variable optional fields. They are intentional exceptions to a fully
flattened relational representation. Audit resource types and IDs are generic
historical references. Recommended future indexes should follow measured query
plans. The current app uses a row lock for the ten-character rule and a
constrained build position for the five-build concurrency backstop.

## Recovery decisions

If a future migration fails before commit, keep canonical writers paused
and verify the revision and all preserved rows. A failed transaction should
roll back its DDL and revision update. If a committed change needs recovery,
restore the protected archive to a separate restricted database first and
compare it. Keep canonical writes paused while planning treatment of any
post-upgrade writes. Obtain approval before canonical recovery or downgrade.

The [live ER evidence](database-er.md) is separate from historical rehearsal
artifacts. Existing session cookies may require a fresh sign-in. Administrator
provisioning, catalog imports, and public release have separate approval gates.

## Upgrade to 0012 on 22 December 2026

The owner approved the move from `0009_login_sessions` to `0012_boss_assessments`. The command
`python -m backend.upgrade_main --apply` made a full backup outside the project, restored it into a separate
copy and upgraded that copy first. The main upgrade then ran in one transaction with writers locked out.
A checksum of every row in the 14 existing tables was the same before and after. The checksums of
96 columns, 63 constraints and 30 indexes matched the tested structure.

After another backup on the same day, `python -m backend.research_catalog FOLDER --main` loaded 1,075 private
catalog records: 1,016 items and 59 bosses. The checksums of all 13 other tables stayed the same.
The database structure did not change.

## Upgrade to 0013 on 22 December 2026

The owner approved the runes column and the spells. The same command made a backup, tested the upgrade on a restored
copy and moved the main database from `0012_boss_assessments` to `0013_character_runes`. A checksum of every row, over
the columns that existed before, was the same before and after. The database now has 97 columns, 64 constraints and 30 indexes.

After another backup, catalog revision `research-1.17.3-2` added 169 spells, so the catalog holds 1,244 private records:
1,016 items, 169 spells and 59 bosses. Every record outside the catalog tables stayed the same. The structure did not
change, because the four spell slots are rows in `equipment_slot_categories`.
