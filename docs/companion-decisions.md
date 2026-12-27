# Boss, item and recommendation features: decisions and limits

These notes collect what was built in issues #55 to #63 for the thesis and the defense.
Linked pages hold the detail.

## What a player can do

1. Record fights against 59 bosses for each character, and see the status, attempts and first win.
2. Rate how ready a character and build are for a boss, with the reason for every point, and keep past ratings.
3. Equip real weapons, shields, armor and talismans, with their facts and sources.
4. Get advice for the next levels and for each equipment slot, in general or for one boss.

## Technical decisions

| Decision | Reason | Other option |
|---|---|---|
| Boss status is calculated from the fight log | One place holds the truth, so two values cannot disagree (3NF) | A status column that must be kept in step |
| A boss is a catalog item with category `boss` | Bosses share the source, search and permission rules of items | A separate boss table with the same rules copied |
| Ratings are saved with their reasons and method version | An old rating stays true after the build or the rules change | Calculate again each time and lose the history |
| Rules instead of machine learning | There is no labelled data to train on, and every result can be explained and tested | A model without evidence that it is right |
| Calculation is separate from routes | The rules are plain functions, so unit tests need no browser or database | Logic inside the page code |
| Private data has its own `research` label and is off by default | Two sources give no licence, so the data must not reach a public site | Mark the data as approved |
| Source files are pinned by SHA-256 | A changed file is refused, so results can be repeated | Trust whatever file is present |
| Missing data is shown and never guessed | A wrong number would look as certain as a right one | Fill gaps with estimates |
| The test website is the normal website on another database | The tested screens are the real ones, and the main database stays untouched | A separate preview application |

## Algorithms

| Feature | Rule in one line | Code | Detail |
|---|---|---|---|
| Boss progress | A win gives Defeated, a fight without a win gives In Progress, no fight gives Not Attempted | `services/boss_progress.py` | |
| Readiness | Six parts add up to 100. From 85 is Well Prepared and from 55 is Reasonably Prepared | `services/readiness.py` | [Boss readiness](boss-readiness.md) |
| Level plan | Requirements first, then Vigor, then load, then the main damage attribute | `services/level_plan.py` | [Level plan](recommendation-engine.md#level-plan) |
| Equipment advice | Drop items that do not fit, score the rest, keep those better than the current one | `services/build_advice.py`, `services/recommendations.py` | [Equipment advice](recommendation-engine.md#equipment-advice) |

For *n* fights, progress takes one pass over them, O(n). For *c* candidates in a slot, advice scores each
once and sorts them, O(c log c).

## Database changes

| Revision | Change |
|---|---|
| `0010_character_attributes` | Checks for attribute values |
| `0011_boss_encounters` | `boss_encounters`, the fight log |
| `0012_boss_assessments` | `boss_assessments` and `boss_assessment_parts`, the saved ratings |
| `0013_character_runes` | `characters.runes`, the runes a character holds. |

The columns, keys and 3NF reasoning are in the [ER diagram page](database-er.md#boss-tables).
The main database was upgraded on 22 December 2026 with `python -m backend.upgrade_main --apply`. The command makes a
backup, restores it into a copy, upgrades the copy first and then upgrades the main database in one transaction. It compares
every existing record before and after.

## Data sources

The sources, terms and cross-checks are in [Data provenance](data-provenance.md#private-catalog-for-the-test-database).
The data files are private and are not in this repository.

## Security

- Every page and form checks that the character, build or fight belongs to the signed-in player. Others get a 404 page.
- Every form that changes data needs a CSRF token, and the server checks each value again.
- `python -m backend.research_catalog FOLDER --main` is the only way to load private items into the main database. It needs the newest revision, makes a backup, and undoes the import if any record outside the catalog changes.
- `start-runemind.cmd` opens the main website and sends every email to a Mailpit inbox on the same computer, so no mail password is stored. It accepts only the local `runemind` database at the newest revision.
- The test start command accepts only a local database named `runemind_test_*` and refuses the configured main database.

## How it is tested

- Unit tests cover the rules, ownership and form errors.
- PostgreSQL tests import a made-up private catalog twice and check that nothing changes the second time.
- A browser test follows one player from a new character to recommendations at computer and phone size.
- GitHub Actions runs all of these on every push. The [manual checklist](test-checklist.md) covers what a person should judge.

## Limits

- Readiness targets, point weights and score limits are design choices. They have not been measured against real fights.
- Weapon recommendations use attack power at the saved upgrade level, and staff and seal recommendations use spell power. The spells themselves have no damage in the catalog. Readiness, grades and the playstyle still use base values at +0. Skills, spells, buffs, summons, attack speed and two-handing are not counted.
- The catalog does not record which damage a boss deals, so armor advice is the same for every boss.
- Boss facts come from one source family and describe the first playthrough. DLC bosses and items are left out.
- Talisman effects are matched by words. Only their effect on the load limit is calculated. RuneMind does not stop a build from holding two versions of one talisman, which the game forbids.
- Most items have no location in the data, so Acquisition reads Unavailable.
- Spells show how many memory slots they use, but RuneMind does not limit the total. It does not know how many Memory Stones a character has.

## Small changes to practise for the defense

| Change | Where |
|---|---|
| Raise the limit for Well Prepared | `WELL_FROM` near the top of `services/readiness.py` |
| Change the points of one readiness part | The part's maximum in `services/readiness.py`. Keep the total at 100 |
| Allow more attempts in one record | `ATTEMPT_LIMIT` in `models/boss.py`, plus a migration for its check |
| Suggest five items instead of three | `limit=3` in `services/build_advice.py` and `services/recommendations.py` |
| Let spell power count for less against weight | `score_weights` in `services/recommendations.py`. Keep the total at 1 |
| Expect more Vigor before a talisman idea appears | `LOW_VIGOR` in `services/build_advice.py` |
