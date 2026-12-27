# Combat simulation

## Scope and integration

The page at /equipment/builds/<build_id>/simulation reads a saved build, its owner's character, and visible items from the same catalog revision. It offers a current hand item and alternatives produced by the existing ranker, then compares them using identical trial seeds and timing assumptions. The selected boss must come from that same visible revision. The route performs no database writes, and simulation results have no effect on recommendation scores or saved equipment.

The supplied combat prototype was unavailable. This independently implemented synthetic model is deliberately separated from game-specific formulas. The publisher confirms that attacks, stamina, guards and status effects exist and that these properties vary between patches. Existing private Task 5 evidence validates only specific parameter mappings. It does not validate exact motion values, damage defense curves, attack timings, stamina consumption, status thresholds, phase timings or real-world boss DPS for the target regulation.

- [Publisher starter guide](https://en.bandainamcoent.eu/elden-ring/news/elden-ring-starter-guide-tips-know-playing-the-game)
- [Publisher patch 1.07](https://en.bandainamcoent.eu/elden-ring/news/elden-ring-patch-notes-107)
- [Publisher patch 1.17.2](https://en.bandainamcoent.eu/elden-ring/news/elden-ring-patch-notes-version-1172)
- [Weapon calculator source](https://github.com/ThomasJClark/elden-ring-weapon-calculator)
- [Boss data extractor source](https://github.com/nex3/BossDataExtractor)

The pinned 1.17 calculator source already inspected during Task 5 relates base attack, reinforcement multipliers, attribute coefficients, attack-element correction and correction graphs. Weapons use those tables through their attack power. The model never converts letter grades to damage. The boss extractor distinguishes encounter variants, defenses, percentage negation and status responses; placement, phase and exact game-cycle evidence remain pending in the real catalog.

## What the player sees

The page uses plain words and keeps this document for the technical ones. The first view asks for the weapon, boss,
alternatives, fight length and number of fights. Timing, stamina, damage and status inputs are under "Advanced settings".
"How this is calculated" names the settings of the current run and what is left out. An estimate from partial data says so beside its numbers.

| Page | This document |
|---|---|
| Number of fights | Trials |
| Luck number | Random seed |
| Seconds you can attack, seconds you must wait | Opening, recovery |
| The big number in a result | Median of all trials |
| Status triggers | Procs |
| Multiply damage by | Damage multiplier U |

## Declared mathematical model

Let B_c be the damage of the item in channel c (physical, magic, fire, lightning or holy).

- For a weapon with upgrade data, B_c is its attack power from `services/attack_power.py`: the damage at the saved upgrade level with the character's attributes, held in one hand. An alternative counts at the same share of its own upgrade limit. [Recommendation engine](recommendation-engine.md#attack-power) explains the formula. Attack power already contains the scaling, so the page hides the manual scaling inputs and the route sets S to 0.
- For shields, spell tools and weapons without upgrade data, B_c is the recorded base damage at +0.

Let U be a damage multiplier the user can set, S an explicit scaling bonus fraction, N_c the recorded percentage negation, and F_c the recorded flat defense. For the optional illustrative flat-subtraction assumption, use F_c; otherwise omit flat defense entirely.

    A_c = B_c * U * (1 + S)
    P_c = A_c                         (flat model disabled)
    P_c = max(0, A_c - F_c)             (illustrative flat subtraction enabled)
    D_c = max(0, P_c * (1 - N_c/100))
    D_hit = sum(D_c over recorded channels)

Percentage negation is direct arithmetic, including recorded negative negation. The flat-subtraction switch is a scenario assumption, without a validated Elden Ring defense formula. Unknown damage channels are disclosed and omitted; an unavailable negation/required flat-defense value for a positive damage channel blocks that result. Known zeros remain legitimate.

For optional coefficient mode, offered only without attack power, S = sum(a_i * q_i), where a_i is a recorded numerical attribute coefficient and q_i is a user-entered synthetic correction fraction in [0,1]. A nonzero correction with no corresponding recorded coefficient blocks the result. A zero correction is an explicit decision to omit that attribute contribution. This is a single shared bonus across modeled channels, with no assertion that real Elden Ring applies identical scaling to all channels. Current and alternative manual bonuses and upgrade multipliers can be supplied independently.

Worked fictional example: physical 100, magic 50, physical negation 20%, magic negation -20%, U=1 and S=0. The modeled per-hit values are 80 and 60, total 140. With U=2, S=0.5 and optional fictional flat defenses of 10 and 5, the post-subtraction per-hit components are 232 and 174, total 406. These numbers describe the declared assumptions.

## Discrete trial model

The engine advances in 0.1-second steps. A repeating opening/recovery schedule determines whether a strike can be attempted. Attack interval, opening and recovery durations are quantized to the nearest step, with a minimum one-step interval and opening. Stamina starts at the scenario capacity, regenerates at the explicit rate across elapsed steps up to capacity, and is reduced by the explicit cost for each attempted attack. Attempts require sufficient stamina and a finished cooldown.

A seeded Python pseudo-random draw determines hit/miss for each attempted strike, with the explicit probability. A successful strike applies the modeled per-hit damage. For the optional single selected status, known susceptible responses permit recorded buildup to advance a counter. Immune responses contribute no status damage. Unknown response or buildup is disclosed and omitted. Each whole synthetic threshold crossing adds the explicit proc damage and removes that threshold from the counter. This model intentionally omits buildup decay, escalating thresholds, damage-over-time, multi-phase transitions, hit locations, buffs, motion values and AI behavior.

At each one-second sample, remaining health is clipped at zero. Defeat time is the end of the first step reaching zero. Damage dealt is initial health minus remaining health. DPS divides dealt damage by defeat time if completed or by selected duration otherwise. Trial counts range from 1 to 40 and duration from 1 to 180 seconds. The same seed plus trial index is used for both comparison profiles. Inputs are finite and bounded.

The result exposes median, minimum and maximum for DPS, total damage, attacks, procs and successful defeat times, plus a pointwise median health curve and min–max envelope. Defeat-time summaries are conditional on completed trials; trials unfinished at the horizon are explicitly counted as censored. Min–max ranges describe observed variation in the declared finite synthetic trials, not statistical confidence intervals or predicted player success.

## Safety and verification

No catalog schema migration or real import is needed. Flask uses the existing ownership and preview policy, and the simulation is deliberately orthogonal to the recommendation score. Regression coverage checks arithmetic, negation, immunity, missing fields, coefficient availability, stamina, seeded reproducibility, censoring, limits, foreign-build access and saved assignment preservation. Existing mandatory PostgreSQL/Mailpit browser tests exercise a real fictional current/alternative comparison and responsive chart/navigation.
