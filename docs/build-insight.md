# Build insight

The rules are in `backend/services/build_insight.py`. They read the saved build and the item catalog, and save nothing.

## Strong Against and Weak Against

Each boss gets a matchup for the build:

1. Take the weapon's base damage of each type.
2. Remove the part that the boss resists. 40% fire resistance removes 40% of the fire damage. A negative resistance adds damage.
3. Divide what is left by the total. 1 means that all damage gets through.
4. Add 0.1 when a status effect of the weapon works on the boss.

This is the same matchup that [boss readiness](boss-readiness.md) scores.

| List | Matchup |
|---|---|
| Strong Against | 1 or more |
| Neither | Between 0.7 and 1 |
| Weak Against | 0.7 or less |

Example: a katana deals only physical damage and causes blood loss. A boss resists 10% physical damage and can bleed.
0.9 + 0.1 = 1, so the build is strong against it. Against a boss with 35% resistance that cannot bleed it is 0.65, so weak.

- Only weapons whose attribute requirements are met count. With several weapons, the best one counts for each boss.
- Shields and spell tools are left out, because their own damage does not show what a spell does.
- The two limits and the 0.1 bonus are RuneMind's choices, not official numbers.
- Upgrades, scaling, skills, spells, buffs, poise and speed are not counted.

## Playstyle

The first weapon in slot order is the main one. Without a weapon, the first spell tool is.

| Tag | Rule |
|---|---|
| Dexterity, Faith and so on | The highest damage attribute. The second joins it when it is at least 80% of the first. |
| Katana, Bow and so on | The recorded type of the main weapon |
| Bleed, Frost and so on | Status effects of the main weapon |
| Magic, Fire, Lightning, Holy | Base damage of the main weapon that is not physical |
| Spells, Shield | A held spell tool or shield |
| Sorceries, Incantations | Spells saved in the build |

The short text is made of fixed sentences filled with the same facts, the equipment load and the Vigor that
[boss readiness](boss-readiness.md) expects at this level. No language model writes it.
Speed and poise are not recorded, so there are no tags such as "Fast Attacks".

## Grades

| Grade | A+ | A | B | C | D | E |
|---|---|---|---|---|---|---|
| Score from | 95 | 85 | 70 | 55 | 40 | 0 |

| Score | How it is worked out |
|---|---|
| Damage | 60 points for the main weapon's upgrade against the one expected at this level. 40 points for how close the attribute it scales best with is to the character's highest damage attribute. 0 when its requirements are not met. |
| Survivability | 60 points for Vigor against the expected value, 20 for filled armor slots, 20 for the equipment load |
| Versatility | 25 points for each way to fight: each damage type, each status effect, range, spells and a shield. At most 100. |
| Boss Performance | The average matchup with all recorded bosses, where one boss counts for at most 1 |

The overall grade is the average. It needs at least three scores.

- The expected Vigor and upgrade come from the stage table of [boss readiness](boss-readiness.md), chosen by the character's level.
- A part without data is left out and named. A score needs at least 60 of its 100 points to have data.
- The points and limits are RuneMind's own guideline, not official numbers. A grade describes the saved build, not the player.
- A specialised build gets a low Versatility grade. That is not a mistake in the build.
