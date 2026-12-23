# Catalog import: what the database cannot hold or check

Task 3A (#47) imports made-up items and bosses into a separate test database. This page lists what the tables do not cover.
It was checked against revision `0013_character_runes`. The tables are in the [ER diagram](database-er.md).

| Gap | What happens today |
|---|---|
| Weight, damage, requirements and similar facts share one JSON column, `catalog_items.stats` | PostgreSQL cannot check them. `validate_stats` in `backend/import_equipment.py` checks every field before writing |
| The highest upgrade of an item is inside that JSON | The database allows any upgrade from 0 to 255. `upgrade_valid` checks the real limit when a player saves |
| An ID is unique within one category, but the game shares IDs between some categories, such as weapons and shields | The importer checks the shared groups. The database alone would accept the duplicate |
| Two fights with the same boss are two separate rows with no link | The Task 3A bosses carry the place in their name. Later data can use `encounter` in the JSON for place and phase |
| Talisman effects are plain text | Only effects on equipment load can be calculated. An unknown effect makes the load limit unavailable |
| Builds have no place for Ashes of War, ammunition or weapon affinities | The first two exist as catalog categories but cannot be equipped. Affinities have no field |
| An item points to one source revision | A new import replaces the old values. The old source stays, marked `retired`, but old item values are not kept |
| The Endurance load curve is inside the JSON of its source | The importer checks it. It belongs to the source, not to an item |
| Import results are not saved in a table | The command prints the counts, the SHA-256 and the status. CI keeps them only in its log |

## Why the item facts are JSON

Each category has different facts. Separate columns would be mostly empty, and one table for each category would need
many more joins and migrations. The cost is that the importer, not PostgreSQL, protects these values, so all
catalog data must go through it.

Import counts for Task 3A: 14 items and two bosses. `tests/test_task3a_import.py` checks that a second import changes nothing.
No real game data and no change to the main database are part of this task.
