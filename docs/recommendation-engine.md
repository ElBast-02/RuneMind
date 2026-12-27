# RuneMind recommendation engine

The recommendation engine ranks recorded alternatives for an owned saved build. It runs
as a pure read-only calculation. It shares the compatibility and load functions used
by the build editor, while the Flask route enforces availability and ownership, collects
visible catalog records and passes the current assignment and upgrade metadata.

## Architecture

```mermaid
flowchart LR
    A[Owned build persisted in PostgreSQL] --> B[Private analysis route]
    C[Visible catalog and selected boss] --> B
    B --> D[Shared compatibility and load facts]
    D --> E[Rank alternatives]
    E --> F[Read-only score and comparison]
    F --> G[Existing catalog picker]
    G --> H[Explicit validated assignment POST]
```

No new database table or Alembic revision is necessary. Items already carry a source
revision and typed statistics. The current build and proposed replacement are
separate in memory; the engine never saves a recommendation. The user can inspect a
catalog option before choosing whether to equip it.

## Candidate eligibility and limitations

Only same-category items from the current visible source revision are considered.
The slot/category relationship and known talisman progression must permit the item.
Hand equipment must have recorded requirements that the saved base attributes meet.
When current load is known, the projected load must also be known. A replacement
must reduce weight for a heavy or overloaded limitation. A newly overloaded
build is excluded. A previously overloaded build can be improved but the remaining
overload is explicitly reported. Unknown requirements exclude a candidate.

The analysis identifies unmet requirements, heavy/overloaded load and saved upgrade
levels outside the recorded limit. It also identifies a known weaker scaling value
for an explicit focus (one of the five recognized attribute names), or the unique
strongest saved attribute. Only a recorded comparison is used. A boss-specific
alternative must improve the known damage or susceptible-status index and remove
any shared immune status that caused the original limitation. The engine keeps the
current category so suggestions cannot silently change the slot's equipment role.
A role check also keeps bows and torches from replacing melee weapons, and seals from replacing staves.

## Scoring

Each component is bounded to [0, 1], and unknown evidence contributes zero.
The weights are fixed by category/context rather than renormalized over available
fields. Therefore omission cannot increase a component's share of the score.
The score is the sum of component contributions, displayed on a 0–100 scale.

| Component | Weapon | Weapon, boss | Staff or seal | Other hand item | Other hand item, boss | Armor | Talisman |
|---|---:|---:|---:|---:|---:|---:|---:|
| Load | 25 | 15 | 15 | 25 | 15 | 55 | 100 |
| Scaling | — | — | — | 25 | 15 | — | — |
| Damage | 55 | 55 | — | 30 | 40 | — | — |
| Spell power | — | — | 85 | — | — | — | — |
| Status | 10 | 20 | — | 10 | 20 | — | — |
| Defense | 10 | 10 | — | 10 | 10 | 45 | — |

"Weapon" means a weapon whose upgrade data is in the catalog. Its damage is its attack power, which already
contains the scaling, so scaling earns no separate points. A staff or seal with that data
counts by its [spell power](#spell-power). Shields, and items without that data, use the "Other hand item" columns.

- Load is `clamp(1 - projected_load_percentage / 100)` using the existing
  capacity curve. Lower projected load receives greater headroom credit.
- Scaling is the sum of normalized coefficient/grade times attribute weight divided
  by the sum of all five attribute weights. A coefficient is divided by two and
  bounded; grades S/A/B/C/D/E/- map to 1/.8/.6/.4/.2/.1/0. An explicit single
  attribute focus doubles its weight. These are engineering heuristic conventions,
  with no claim about the in-game attack rating formula.
- Attack power is `clamp(sum(attack channels) / 1000)`. See [Attack power](#attack-power) below.
- Spell power is `clamp(spell power / 500)`. The spell decides the damage type, so a boss changes nothing here.
- For the other hand items, general damage is `clamp(sum(recorded base attack channels) / 300)`. With a boss,
  each known channel, of attack power or base damage, is weighted by `clamp((100 - negation) / 200)` before dividing
  the sum by 1000 or 300. The fixed denominator avoids increasing credit when a channel
  is absent.
- Status is recorded buildup divided by 100, capped at one. For a boss, only
  recorded susceptible channels contribute. Immune and unknown responses earn zero.
- Defense is the average of the five normalized recorded guard/armor damage
  channels, each divided by 100 and bounded. Missing channels contribute zero.
  Talisman effects are displayed by the catalog and are not numerically scored.

Alternatives with a lower upgrade limit disclose it.
Ties prefer fewer missing-evidence warnings, then case-insensitive name and stable
catalog ID. The output is capped at three recommendations per slot limitation group.

### Attack power

`services/attack_power.py` uses the game's own formula. For each damage type:

```text
base  = base damage x upgrade multiplier
bonus = base x sum over attributes (scaling x upgrade scaling x attribute curve)
attack = base + bonus, rounded down
```

The upgrade multipliers and attribute curves come from the pinned weapon calculator file and are stored
once with the catalog source (`provenance.weapon_tables`). Each weapon stores which of them it uses
(`stats.attack_model`). When a requirement is not met, that damage type loses 40% and its bonus, as in the game.

Example: Bloodhound's Fang +9 with Strength 32 and Dexterity 42 gives 325 + 292 = 617. The game shows the same numbers.

**Which upgrade level is compared.** The current weapon counts at the level saved in the build, or +0 when none
is saved. Some weapons stop at +10 and others at +25, so an alternative counts at the same share of its own limit:
+4 of 10 is compared with +10 of 25, and +9 of 10 with +22 of 25. The page shows the level beside each attack value.
An empty slot has nothing to compare with, so its options are shown at +0.

If the current weapon has upgrade data, an alternative without it is left out, because the two numbers
would not mean the same thing. If the current weapon has no upgrade data, both are compared by base values at +0.

Not counted: two-handing, attack speed, skills, buffs and attributes added by talismans. A fast light weapon can
therefore deal more damage over time than its attack value suggests. An option of another weapon type says so.

### Spell power

A staff or seal is a tool for casting, so `spell_power` in the same file uses the number that the game shows as
Sorc Scaling or Incant Scaling. Higher means that every spell cast with it is stronger.

```text
spell power = 100 + 100 x sum over attributes (scaling x upgrade scaling x attribute curve), rounded down
```

It uses the same tables as attack power, and the same rule for comparing upgrade levels. When a requirement is
not met, spell power is 60. The formula is the one in the pinned weapon calculator.

Example: Finger Seal +14 with Faith 17 gives 133. The game shows the same number.

Not counted: effects of a single staff or seal, such as stronger spells of one school or a higher FP cost, and the
damage of the spells themselves. The catalog does not record these. The simulator still uses a hit with the item.

### Worked fictional example

The fictional items have no upgrade data, so they use the older columns. The Task 4 browser fixture's Samurai has a saved +25 Copper Blade and head armor.
Total weight is 14/50. The proposed Glass Blade reduces it to 8/50 or 16%.
For the selected fictional boss, the contributions are:

- Load: (1 − .16) × 15 = 12.60.
- Scaling: (.60 × 15 / 52) × 15 ≈ 2.5962.
- Damage: (150 × .475 / 300) × 40 = 9.50.
- Status: (.80 × 20) = 16.00 because the recorded frost response is susceptible.
- Defense: zero available credit.

Total ≈ **40.70 / 100**. This is a ranking index, with base damage and an explicit
trade-off that the proposed item has a +10 rather than +25 upgrade limit.

## Pseudocode

```text
for each equipped slot with a recognized limitation:
    find visible same-category and same-revision items
    reject incompatible requirements, forbidden slots and unsafe projected load
    reject alternatives that do not improve the identified load/scaling/boss issue
    compute fixed weighted score from recorded facts
    attach the current and projected values, evidence, benefits and uncertainty
    order by score descending, missing-evidence count, name and ID
    return the first three
```

Complexity is O(S × C log C) for S affected slots and C catalog candidates.
The comparison preview computes a small in-memory projected loadout for each
candidate. Real-world performance will need measurement once the catalog expands.

## Evaluation and future ML

Run `python -m research.recommendation_evaluation --output <private-results.json>`.
The fictional corpus contains independently authored scenario intentions with explicit
valid and relevant item identifiers. The evaluation compares the preceding alphabetical
filter/order to the new ranker on the same presented candidate pools. For boss-only
requests this is a counterfactual alphabetical ordering because the preceding
interface did not provide boss-specific alternatives.

Top-1 relevance is measured across scenarios that have a relevant item. Precision@3
uses three as the denominator, even when fewer items are returned. Validity is the
fraction of returned items in the scenario's declared valid set; coverage is the
fraction of scenarios with any result. Abstention checks scenarios with no valid
alternative. Reversed input tests deterministic ordering. Timings are local
calculation times, independent of database or browser latency.

### Is the best weapon always among the three suggestions?

No, but nearly always in this test. `python -m research.shortlist_evaluation` simulates every weapon that a character
can use and checks whether the one with the most damage is among the three suggestions. It uses the 23 made-up
items and bosses, and builds that are not in the 17 scenarios above: ten starting classes at two attribute levels,
ten current weapons and three bosses.

| Result, 27 December 2026 | Builds |
|---|---:|
| Compared | 600 |
| A weapon with more damage exists | 346 |
| The best one is among the three suggestions | 334 (96.5%) |
| The best one is the first suggestion | 194 (56.1%) |
| The best one is missing | 12 (3.5%) |
| A suggested weapon that the character cannot use | 0 |

The 12 misses have two causes:

- **Six times the best weapon is fourth.** The score also counts status buildup, scaling and weight, so a weapon with less damage can score higher.
- **Six times it is left out on purpose.** The current weapon and the best one both rely on a status effect that the boss is immune to, and the rules ask for a weapon without that fault. They ignore that its plain damage is still the highest.

In the missed builds, the best suggestion deals 9.5% to 40.7% less damage than the best weapon. The simulator lists every weapon that passes the rules, so a player can still find a fourth-placed one there.

**Limits:** the weapons are made up, every attack hits and only base damage counts. The result describes the rules, not the real game.
Comparing the simulator with measured fights from the game has not been done.

For a future learning-to-rank model, collect independently reviewed pairwise
preferences, user-chosen alternatives, build goals, and measured performance
under known game patch and conditions. Encode requirements, weight, attributes,
scaling, damage channels, effects and encounter characteristics with missing-value
masks. Split by player/build family and encounter to avoid leakage. Measure ranking
quality on held-out human judgments, preserve constraint filters, compare with this
rule-based baseline and present evidence with the model output. The deterministic
scores are features or a baseline, not ground-truth labels. No ML model is trained.

## Level plan

`backend/services/level_plan.py` suggests how to spend 1 to 50 levels. It is a fixed list of
goals, and each goal takes only the points it needs:

1. Meet the attribute requirements of the held items.
2. Raise Vigor to the value expected for the chosen boss, or for the character's level. The values come from [Boss readiness](boss-readiness.md).
3. If the load is heavy or overloaded, raise Endurance when the planned levels are enough to reach a medium load. Otherwise say that lighter equipment is the better fix.
4. Raise the attribute the main weapon scales with. The build's focus goes first when the weapon uses it, then the highest scaling value. Each attribute stops where its growth slows: 60 for Strength and Dexterity, 50 for Intelligence and Faith, 45 for Arcane. These points come from the damage curves in the weapon calculator's game data. A staff or seal uses its own curve and only the attributes that raise its spell power. It stops at the first value from 20 on where one more level adds less than 0.7% (`SLOW_GAIN`): 80 for most of them, such as Finger Seal, and 43 for most that share their scaling between attributes, such as Clawmark Seal.
5. Put what is left into Vigor up to 60, then the other attributes.

The plan is calculated on request and never saved. No attribute passes 99. If a character has no
saved level, it is worked out from the attributes: every starting class has 79 more points than its level.

**Limits:** the order of the goals is a design choice, not a proven best build. The plan does not
include Mind for spells, spell requirements, talisman bonuses or two-handing.

## Equipment advice

`backend/services/build_advice.py` prepares the "Equipment changes" part of the recommendations
page. Every player sees it for their own builds. The older Build Analysis page still explains the
faults of a build. This page also helps when a build has no fault.

| Slot | What is suggested |
|---|---|
| Weapon, shield or catalyst | Usable items of the same role that score higher than the current item. An item the character cannot use scores zero. |
| Same, with a boss chosen | The score uses the boss's resistances. The item must also improve damage or a status the boss is open to. |
| Armor, light or medium load | More average defense at the same load class. |
| Armor, unknown load | More average defense from a piece that is not heavier. |
| Armor, heavy load or worse | Pieces that end the heavy load first, then the best defense. A piece that cannot end it must be at least a third lighter. |
| Empty armor slot | The best defense that fits. The weight left before a heavy load is shared between the empty armor slots. |
| Empty hands | Usable melee weapons, by score, without a heavy load. |

Average defense is the mean of the five recorded damage types. Armor does not use the 0 to 100
score: its load part is so large that the lightest rags always won when tested with real items.

Talisman ideas match a need of the build with words in the talisman's effect, for example a heavy
load with "raises maximum equipment load". There are at most two ideas for each need and four in total.

**Limits:** each change is judged alone, so check the load again after each one. The catalog does not record which
damage a boss deals, so armor advice is the same for every boss. Talisman effects are matched by
words and not by strength.
