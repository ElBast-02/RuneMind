# Boss readiness

RuneMind rates one character and one saved build against one boss. The code is
`backend/services/readiness.py`. It only calculates; `routes/bosses.py` checks ownership
and saves the result. The method version is `readiness-1` and is stored with each rating.

## How the score works

The score is out of 100 and is the sum of six parts.

| Part | Points | Rule |
|---|---:|---|
| Level | 20 | Character level divided by the expected level |
| Vigor | 20 | Vigor divided by the expected Vigor |
| Weapon upgrade | 20 | Saved upgrade divided by the expected upgrade |
| Weapon requirements | 15 | Full points when every requirement is met, otherwise zero |
| Damage matchup | 15 | Share of base damage left after the boss's resistances, plus 10% when a status effect works |
| Equipment load | 10 | Light 10, Medium 8, Heavy 3, Overloaded 0 |

No part can go above its maximum. When a build holds several weapons, the best one counts,
because a player fights with one at a time.

| Score | Rating |
|---|---|
| 80 to 100 | Well Prepared |
| 55 to 79 | Reasonably Prepared |
| 0 to 54 | Underprepared |

A weapon the character cannot use, or an overloaded build, prevents Well Prepared.

## Expected values

The game raises a boss's flat defense in later areas, so RuneMind uses that number to find the stage.

| Flat defense | Stage | Level | Vigor | Upgrade (+25 scale) |
|---|---|---:|---:|---:|
| up to 106 | Early game | 30 | 20 | +3 |
| 107 to 109 | Liurnia | 50 | 25 | +6 |
| 110 to 113 | Caelid and Altus Plateau | 65 | 35 | +10 |
| 114 to 115 | Leyndell | 90 | 40 | +15 |
| 116 to 118 | Mountaintops | 110 | 50 | +20 |
| above 118 | Final areas | 125 | 55 | +24 |

These are RuneMind's own guideline, not official numbers. Levels and upgrades were chosen from
the ranges in two community guides, [Twinfinite](https://twinfinite.net/guides/elden-ring-recommended-areas-by-level/)
and [Gamer Tweak](https://gamertweak.com/recommended-level-elden-ring). The two guides disagree on
upgrades for early areas, and RuneMind takes the lower range there. The Vigor targets, point weights and
rating limits are design choices. Weapons that stop at +10 use the same share of their own limit.

## Missing data

A missing value is shown as "No data". It is left out of the points earned and the points
possible, so it neither helps nor hurts. When less than 60 of the 100 points can be
checked, RuneMind explains what is missing and gives no rating.

## Limits

- The rating is a preparation guide. It does not predict a win and has not been measured against real fights.
- It uses base damage at +0 for the damage types. Skill, spells, Ashes of War, buffs, spirits and two-handing are not counted.
- Physical damage uses the boss's standard resistance, because the catalog does not record slash, strike or pierce for each weapon.
- Boss values are for the first playthrough.
