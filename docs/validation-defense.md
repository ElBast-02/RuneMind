# RuneMind | Database validation and defense notes

## One-minute brief

RuneMind checks character attributes when a player submits the form. A separate write path, such as an older importer, could still store an invalid value. Revision 0010 proposes eight named database checks so every base attribute must be between 1 and 99. The migration locks out conflicting PostgreSQL writers, counts incompatible rows, and stops if any exist. Changing a saved character to fit a constraint would require an explicit decision from its owner. The existing application still enforces the character class and level budget.

The equipment workflow validates upgrades against the selected item's recorded maximum. The general database range spans 0 through 255. The application also rejects invalid types, missing limits and items explicitly marked non-reinforceable. Missing upgrade levels stay optional. The tests exercise boundary values, failed migrations, and recovery on disposable databases.

The connected diagram describes the verified 0009 structure. Revision 0010 changes constraints only. Its migration has been tested in isolation. Applying it to an existing installation and accepting the website remain separate decisions.

## Trace one character write

1. In backend/static/js/characters.js follow the form data into the JSON request. A new character uses POST /api/characters. An edit uses PUT /api/characters/<id>. Inspect the Network tab using a synthetic account.
2. In backend/routes/characters.py, validated_character checks the request type, name, level, class and eight values. Look for type(value) and the bounds. A JSON boolean must fail even though Python treats bool as a subclass of int. Invalid input should be rejected with 400 before persistence.
3. On creation the account row is locked before checking the ten-character limit. At READ COMMITTED a competing writer following the same protocol waits, then recounts committed characters. A direct SQL path can bypass that application limit. A range CHECK alone cannot count other rows.
4. The ORM sends INSERT or UPDATE. For each non-null integer, the proposed SQL condition is BETWEEN 1 AND 99, inclusive. NULL would produce unknown, which is why NOT NULL remains important. An invalid value raises a constraint error. Roll back the failed transaction before reusing the session.
5. Example from the starting Samurai preset in backend/models/character.py. At level 9 the eight values 12, 11, 13, 12, 15, 9, 8 and 8 sum to 88. One level and one Strength point make 89. A level-9 submission with the increased total fails the budget check even though every value independently passes the new database checks.

## Why the migration refuses to repair data

The PostgreSQL lock excludes conflicting writes during preflight. ALTER TABLE can need a stronger lock. A long reader may still cause a lock timeout. The migration relies on the existing Alembic transaction and bounded lock wait. A migration failure should leave 0009 and original records intact. Verify that, then investigate. Do not treat a successful backup as authorization to restore.

On an isolated 0009 copy, count rows with any out-of-range attribute. The OR condition counts a character once even if two fields fail. An unapproved repair could change a player's build or break its level budget. The migration scans existing data and may require multiple validation scans. Measure on representative data before scheduling downtime. No new column or table is required.

## Active-character cardinality

The historical 0005 schema checked existence independently. At 0009 the composite key requires the same character and owner. If character 101 belongs to user 7, every selection of 101 must be by 7. The primary key on active_characters.user_id permits that user only one row. Therefore 101 can appear zero or one time. The extra unique index on characters(id,user_id) is a reference target for PostgreSQL. The active selection route uses ON CONFLICT(user_id) DO UPDATE, so choosing a different character replaces the existing preference. A plain second INSERT would fail. During deletion the route explicitly removes the active selection first. Cascading foreign keys protect direct deletion and clean up dependent builds and assignments.

## Equipment write and normalization

In backend/routes/equipment.py, update_slot checks ownership and a compatible slot before saving. backend/services/equipment.py validates a supplied upgrade against a reviewed maximum. With synthetic maximum 5, levels 0 and 5 pass, 6 fails and leaving the field empty means unspecified. A maximum of true must not be interpreted as 1. The importer rejects contradictory non-reinforceable declarations. A direct database operation can still set 6 for this item within the general range. Enforcing the item-dependent rule at database level would also require a policy for catalog revisions and existing assignments. A simple row CHECK cannot safely consult the catalog. No game-specific maximum is assumed.

The candidate key (build_id, slot) identifies one assignment. Category follows from item_id, a non-key determinant in this table. This duplicates one fact and deliberately relaxes 3NF to enforce two composite references. Both the selected item and the slot must allow the same category. JSON alone does not establish a 3NF violation. Explain the actual functional dependencies, query patterns and validation trade-offs.

## Exercises and oral exam

- Predict what happens when two tabs attempt character ten. Identify both the lock and the second count.
- Explain why a second selection can replace the first through the API but a second INSERT fails.
- Walk through an invalid legacy row with vigor 100. Predict the revision, data and transaction state after rejection.
- Demonstrate why approved patch data and correct numeric types matter even if the upgrade range passes.
- Predict whether updating an item's category could invalidate an assignment. Identify both foreign keys.

For an extra test, write a disposable-only case with one invalid row and two invalid attributes. Assert that the preflight counts one character. Explain why simply comparing total row counts would miss an unintended repair.
